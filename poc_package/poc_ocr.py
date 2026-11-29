# -*- coding: utf-8 -*-
"""
拾字 OCR POC — onnxruntime 1.15.1 (win-x64) + PP-OCRv4 mobile 模型推理链验证
目标：验证 det/rec 两个 ONNX 模型能否正常加载与推理，并输出耗时 / 内存 / 准确率基线。
兼容 Python 3.8（Win7 目标）；仅依赖 onnxruntime + numpy；BMP 读取为纯标准库实现（零额外依赖）。

用法：
    python poc_ocr.py --dir testimages --warmup 1 --repeat 3
"""
import argparse
import ctypes
import json
import os
import struct
import sys
import time

import numpy as np
import onnxruntime as ort

# ---------------------------------------------------------------- 内存打点 ---
class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]

def peak_working_set_kb():
    """通过 GetProcessMemoryInfo 获取当前进程峰值工作集（KB）。"""
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p   # 伪句柄需按指针宽度返回
    handle = k32.GetCurrentProcess()
    psapi = ctypes.windll.psapi
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    if not psapi.GetProcessMemoryInfo(ctypes.c_void_p(handle), ctypes.byref(pmc), pmc.cb):
        return -1
    return int(pmc.PeakWorkingSetSize // 1024)

# ---------------------------------------------------------------- BMP 读取 ---
def read_bmp(path):
    """解析 24/32bit 未压缩 BMP 为 RGB numpy 数组 (H, W, 3)，支持正/负高度。"""
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"BM":
        raise ValueError("not a BMP: %s" % path)
    offset = struct.unpack("<I", data[10:14])[0]
    w, h = struct.unpack("<ii", data[18:26])
    bpp, comp = struct.unpack("<HH", data[28:32])
    if bpp not in (24, 32) or comp != 0:
        raise ValueError("only 24/32bit uncompressed BMP supported: %s" % path)
    top_down = h < 0
    h = abs(h)
    row_size = ((w * (bpp // 8) + 3) // 4) * 4  # 每行 4 字节对齐
    px = np.frombuffer(data, dtype=np.uint8, count=row_size * h, offset=offset)
    px = px.reshape(h, row_size)[:, : w * (bpp // 8)].reshape(h, w, bpp // 8)
    if not top_down:                            # BMP 默认自底向上
        px = px[::-1]
    return px[:, :, 2::-1].copy()               # BGRA/BGR -> RGB（丢 Alpha）

# ------------------------------------------------------------- det 预处理 ---
DET_LIMIT = 736           # RapidOCR 默认短边限制
DET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
DET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

def det_preprocess(img):
    h, w = img.shape[:2]
    ratio = DET_LIMIT / min(h, w) if min(h, w) < DET_LIMIT else 1.0
    nh, nw = int(round(h * ratio)), int(round(w * ratio))
    nh = max(32, (nh + 31) // 32 * 32)          # 32 对齐
    nw = max(32, (nw + 31) // 32 * 32)
    ri = (np.arange(nh) / nh * h).astype(np.int64).clip(0, h - 1)
    ci = (np.arange(nw) / nw * w).astype(np.int64).clip(0, w - 1)
    resized = img[ri][:, ci].astype(np.float32)
    x = resized / 255.0
    x = (x - DET_MEAN) / DET_STD
    x = x.transpose(2, 0, 1)[None]              # HWC -> 1CHW
    return np.ascontiguousarray(x), (nh, nw)

# ------------------------------------------------------------- rec 预处理 ---
REC_H, REC_MAXW, REC_MINW = 48, 320, 16

def rec_preprocess(line_img):
    h, w = line_img.shape[:2]
    nw = int(round(w * REC_H / h))
    nw = max(REC_MINW, min(REC_MAXW, nw))
    ri = (np.arange(REC_H) / REC_H * h).astype(np.int64).clip(0, h - 1)
    ci = (np.arange(nw) / nw * w).astype(np.int64).clip(0, w - 1)
    resized = line_img[ri][:, ci].astype(np.float32)
    x = resized / 127.5 - 1.0
    if nw < REC_MAXW:                           # 右侧补零
        pad = np.zeros((REC_H, REC_MAXW - nw, 3), dtype=np.float32)
        x = np.concatenate([x, pad], axis=1)
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None])

# --------------------------------------------------------------- 字典/CTC ---
def load_charset(dict_path):
    with open(dict_path, "r", encoding="utf-8") as f:
        chars = f.read().split("\n")
    if chars and chars[-1] == "":
        chars.pop()
    return chars                                # CTC: 0=blank, 1..N=chars, N+1=space

def ctc_decode(preds, charset):
    """preds: [1, T, C] -> 文本"""
    idxs = np.argmax(preds[0], axis=1)
    out, prev = [], -1
    space_idx = len(charset) + 1
    for i in idxs:
        i = int(i)
        if i != prev and i != 0:
            if i <= len(charset):
                out.append(charset[i - 1])
            elif i == space_idx:
                out.append(" ")
        prev = i
    return "".join(out)

# -------------------------------------------------------------- 编辑距离 ---
def edit_distance(a, b):
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    dp = list(range(lb + 1))
    for i in range(1, la + 1):
        prev, dp[0] = dp[0], i
        for j in range(1, lb + 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1,
                        prev + (0 if a[i - 1] == b[j - 1] else 1))
            prev = cur
    return dp[lb]

def char_acc(pred, expect):
    m = max(len(expect), 1)
    return max(0.0, 1.0 - edit_distance(pred, expect) / m)

# ------------------------------------------------------------------- 主流程 ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="testimages", help="测试图目录（含 metadata.json）")
    ap.add_argument("--models", default="models", help="模型目录")
    ap.add_argument("--warmup", type=int, default=1, help="预热次数（不计入统计）")
    ap.add_argument("--repeat", type=int, default=3, help="计时重复次数（取中位数）")
    args = ap.parse_args()

    det_path = os.path.join(args.models, "ch_PP-OCRv4_det_mobile.onnx")
    rec_path = os.path.join(args.models, "ch_PP-OCRv4_rec_mobile.onnx")
    dict_path = os.path.join(args.models, "ppocr_keys_v1.txt")

    print("[POC] onnxruntime:", ort.__version__)
    so = ort.SessionOptions()
    so.log_severity_level = 3
    t0 = time.perf_counter()
    sess_det = ort.InferenceSession(det_path, so, providers=["CPUExecutionProvider"])
    sess_rec = ort.InferenceSession(rec_path, so, providers=["CPUExecutionProvider"])
    print("[POC] 模型加载耗时: %.0f ms" % ((time.perf_counter() - t0) * 1000))
    charset = load_charset(dict_path)
    print("[POC] 字典字符数:", len(charset))

    meta_path = os.path.join(args.dir, "metadata.json")
    with open(meta_path, "r", encoding="utf-8") as f:
        items = json.load(f)

    # 预热（不计入统计）
    for _ in range(max(0, args.warmup)):
        for it in items:
            img = read_bmp(os.path.join(args.dir, it["file"]))
            x, _ = det_preprocess(img)
            sess_det.run(None, {sess_det.get_inputs()[0].name: x})

    results, det_ts, rec_ts, accs = [], [], [], []
    for it in items:
        img = read_bmp(os.path.join(args.dir, it["file"]))
        det_l, rec_l = [], []
        pred_best, acc_best = "", -1.0
        for _ in range(max(1, args.repeat)):
            t1 = time.perf_counter()
            x, _ = det_preprocess(img)
            prob = sess_det.run(None, {sess_det.get_inputs()[0].name: x})[0]
            prob = prob.squeeze()
            t2 = time.perf_counter()
            texts = []
            for ln in it.get("lines", []):
                x1, y1, x2, y2 = ln["box"]
                line_img = img[max(0, y1):max(1, y2), max(0, x1):max(1, x2)]
                if line_img.size == 0:
                    continue
                xr = rec_preprocess(line_img)
                r = sess_rec.run(None, {sess_rec.get_inputs()[0].name: xr})[0]
                texts.append(ctc_decode(r, charset))
            t3 = time.perf_counter()
            det_l.append((t2 - t1) * 1000)
            rec_l.append((t3 - t2) * 1000)
            pred = "".join(texts)
            expect = "".join(ln["text"] for ln in it.get("lines", []))
            acc = char_acc(pred, expect)
            if acc > acc_best:
                acc_best, pred_best = acc, pred
        det_l.sort(); rec_l.sort()
        det_ms, rec_ms = det_l[len(det_l) // 2], rec_l[len(rec_l) // 2]
        det_ts.append(det_ms); rec_ts.append(rec_ms); accs.append(acc_best)
        results.append((it["file"], det_ms, rec_ms, acc_best, pred_best))

    print("\n===== POC 结果 =====")
    print("%-22s %9s %9s %8s" % ("图片", "det(ms)", "rec(ms)", "准确率"))
    for name, d, r, a, p in results:
        print("%-22s %9.1f %9.1f %8.1f%%  -> %s" % (name, d, r, a * 100, p[:30]))
    print("-----")
    print("det 中位数: %.1f ms | rec 中位数: %.1f ms | 端到端(rec部分): %.1f ms"
          % (sorted(det_ts)[len(det_ts) // 2], sorted(rec_ts)[len(rec_ts) // 2],
             (sorted(det_ts)[len(det_ts) // 2] + sorted(rec_ts)[len(rec_ts) // 2])))
    print("平均字符准确率: %.1f%%" % (sum(accs) / max(1, len(accs)) * 100))
    print("进程峰值内存: %d MB" % (peak_working_set_kb() // 1024))
    det_in = sess_det.get_inputs()[0]; rec_in = sess_rec.get_inputs()[0]
    print("[模型输入] det: %s %s | rec: %s %s"
          % (det_in.name, det_in.shape, rec_in.name, rec_in.shape))
    print("[说明] rec 仅对已知行 bbox 裁行识别（POC 免实现 DB 后处理）；det 输出概率图验证模型可用性。")

if __name__ == "__main__":
    main()
