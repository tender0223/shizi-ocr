# -*- coding: utf-8 -*-
"""
拾字 OCR · POC 体验程序 v4（现代卡片式 UI）
· 视觉：图标蓝 #2270C7 主色，浅灰页面 + 白色卡片，扁平按钮 hover 交互
· 托盘常驻：最小化 / 关闭均进托盘，气泡反馈；任务栏 / 标题栏 / 托盘统一图标
· 全局热键可自定义（config.json）；识别后是否弹窗可配置（默认不弹）
· 翻译双模式：在线（translators 三引擎，默认关）+ 离线 ECDICT 词典
· 截图与识别永远本地完成，不联网。
"""
import os
import sys
import time
import ctypes
import threading
import json
import winreg

import numpy as np
import onnxruntime as ort

# 路径体系：PyInstaller 单文件（frozen）时，只读资源在 _MEIPASS 解压目录；
# 可写持久化文件（config.json / dict.csv）放在 exe 旁边，随 exe 移动而不丢失。
if getattr(sys, "frozen", False):
    RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    APP_DIR = os.path.dirname(sys.executable)
else:
    RESOURCE_DIR = os.path.dirname(os.path.abspath(__file__))
    APP_DIR = RESOURCE_DIR
SCRIPT_DIR = RESOURCE_DIR                     # 兼容既有引用
sys.path.insert(0, SCRIPT_DIR)


def _crash_hook(t, v, tb):
    """未捕获异常写入 exe 旁 crash.log（含子线程）。"""
    import traceback
    try:
        with open(os.path.join(APP_DIR, "crash.log"), "a", encoding="utf-8") as f:
            f.write("\n[%s] %s: %s\n%s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"), t.__name__, v,
                "".join(traceback.format_exception(t, v, tb))))
    except Exception:
        pass


sys.excepthook = _crash_hook
if hasattr(threading, "excepthook"):
    threading.excepthook = lambda a: _crash_hook(a.exc_type, a.exc_value, a.exc_traceback)
from poc_ocr import load_charset, ctc_decode  # noqa: E402
from translator import OfflineDict, translate  # noqa: E402

import tkinter as tk  # noqa: E402
from tkinter import ttk, filedialog, messagebox  # noqa: E402
from PIL import Image, ImageGrab, ImageTk  # noqa: E402

# 全局热键后端：ctypes RegisterHotKey（Windows 原生 API，Win7+ 支持，无第三方库依赖）
# 说明：keyboard 库的钩子方案在部分环境（安全软件干扰等）下会静默失效，故弃用。
HAS_KEYBOARD = True
try:
    import pystray
    HAS_TRAY = True
except Exception:
    pystray = None
    HAS_TRAY = False

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
_sp = os.path.join(SCRIPT_DIR, "runtime", "Lib", "site-packages")
_pw32 = os.path.join(_sp, "pywin32_system32")
if os.path.isdir(_pw32) and hasattr(os, "add_dll_directory"):
    try:
        os.add_dll_directory(_pw32)
        sys.path.insert(0, _pw32)
    except Exception:
        pass

DET_NAME = "ch_PP-OCRv4_det_mobile.onnx"
REC_NAME = "ch_PP-OCRv4_rec_mobile.onnx"
DICT_NAME = "ppocr_keys_v1.txt"
ICON_ICO = os.path.join(RESOURCE_DIR, "icon.ico")
ICON_PNG = os.path.join(RESOURCE_DIR, "tray_icon.png")

REC_H, REC_MAXW, REC_MINW = 48, 1280, 16

CONFIG_PATH = os.path.join(APP_DIR, "config.json")
DEFAULT_CONFIG = {
    "hotkey_snip": "alt+w",
    "hotkey_translate_clip": "alt+z",
    "translate_online": False,
    "translate_engine": "bing",
    "translate_copy_clipboard": False,
    "show_after_translate": False,
    "close_to_tray": True,
    "minimize_to_tray": True,
    "show_after_recognize": False,
    "autostart": False,
    "dict_path": "dict.csv",
}

# --------------------------------------------------------- 开机自启 ---
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APP_REG = "ShiZiOCR"


def set_autostart(enable):
    """写/删 HKCU Run 注册表项。自启命令含 --tray：开机静默运行于托盘。"""
    if getattr(sys, "frozen", False):
        cmd = '"%s" --tray' % sys.executable                 # 单文件 exe 自身
    else:
        cmd = '"%s" "%s" --tray' % (sys.executable, os.path.join(SCRIPT_DIR, "shizi_poc_app.py"))
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enable:
                winreg.SetValueEx(k, _APP_REG, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, _APP_REG)
                except FileNotFoundError:
                    pass
        return True, cmd
    except Exception as e:
        return False, str(e)

# ----------------------------------------------------------------- 视觉规范 ---
PRIMARY = "#2270C7"          # 图标蓝
PRIMARY_HOVER = "#1B5DA6"
PRIMARY_DARK = "#174A87"
BG = "#F2F5F9"
CARD = "#FFFFFF"
BORDER = "#DFE6EF"
TEXT_C = "#1F2937"
SUB_C = "#6B7280"
GREEN = "#16A34A"
INPUT_BORDER = "#C9D4E3"
FONT = "Microsoft YaHei UI"


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            for k, v in json.load(f).items():
                cfg[k] = v
    except Exception:
        pass
    if not os.path.isabs(cfg["dict_path"]):
        cfg["dict_path"] = os.path.join(APP_DIR, cfg["dict_path"])
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def make_button(parent, text, cmd, kind="primary", width=None, font_size=10, pady=1):
    """扁平按钮：primary 蓝底白字 / secondary 白底描边，hover 反馈。"""
    if kind == "primary":
        normal, hover, active = PRIMARY, PRIMARY_HOVER, PRIMARY_DARK
        fg, fg_a = "#FFFFFF", "#FFFFFF"
        hl, hl_hover = BORDER, BORDER
    else:
        normal, hover, active = CARD, "#EAF2FC", "#DDEAF9"
        fg, fg_a = PRIMARY, PRIMARY_DARK
        hl, hl_hover = BORDER, PRIMARY
    b = tk.Button(parent, text=text, command=cmd, font=(FONT, font_size),
                  bg=normal, fg=fg, activebackground=hover, activeforeground=fg_a,
                  relief="flat", bd=0, cursor="hand2", padx=10, pady=pady,
                  highlightthickness=(1 if kind == "secondary" else 0),
                  highlightbackground=hl, highlightcolor=hl_hover)
    if width:
        b.config(width=width)

    def on_enter(_):
        b.config(bg=hover, fg=fg_a)
        if kind == "secondary":
            b.config(highlightbackground=hl_hover, highlightcolor=hl_hover)

    def on_leave(_):
        b.config(bg=normal, fg=fg)
        if kind == "secondary":
            b.config(highlightbackground=hl, highlightcolor=hl)
    b.bind("<Enter>", on_enter)
    b.bind("<Leave>", on_leave)
    return b


def card(parent, title, note="", side_note="", expand=True, pad_y=(6, 6)):
    """白色卡片：外层页底色（必须 pack 才可见！），内层白底细边框，标题左侧蓝色竖条 + 右侧备注。"""
    outer = tk.Frame(parent, bg=BG)
    outer.pack(fill="both", expand=expand, padx=14, pady=pad_y)
    inner = tk.Frame(outer, bg=CARD, highlightthickness=1,
                     highlightbackground=BORDER, highlightcolor=PRIMARY)
    inner.pack(fill="both", expand=True, padx=1, pady=1)
    head = tk.Frame(inner, bg=CARD)
    head.pack(fill="x", padx=12, pady=(10, 4))
    tk.Frame(head, bg=PRIMARY, width=3, height=16).pack(side="left", padx=(0, 8))
    tk.Label(head, text=title, bg=CARD, fg=TEXT_C,
             font=(FONT, 10, "bold")).pack(side="left")
    if note:
        tk.Label(head, text=note, bg=CARD, fg=SUB_C,
                 font=(FONT, 8)).pack(side="left", padx=(10, 0))
    if side_note:
        tk.Label(head, text=side_note, bg=CARD, fg=SUB_C,
                 font=(FONT, 8)).pack(side="right")
    body = tk.Frame(inner, bg=CARD)
    body.pack(fill="both", expand=True, padx=12, pady=(2, 10))
    return outer, body


def style_text(w):
    w.config(bg=CARD, fg=TEXT_C, relief="flat", bd=0,
             highlightthickness=1, highlightbackground=INPUT_BORDER,
             highlightcolor=PRIMARY, insertbackground=PRIMARY,
             selectbackground="#CFE2F8", selectforeground=TEXT_C,
             padx=10, pady=8)
    return w


def style_entry(w):
    w.config(bg=CARD, fg=TEXT_C, relief="flat", bd=0, font=(FONT, 10),
             highlightthickness=1, highlightbackground=INPUT_BORDER,
             highlightcolor=PRIMARY, insertbackground=PRIMARY)
    return w


# ------------------------------------------------------------- rec 推理 ---
def rec_run(sess, charset, in_name, img_np):
    h, w = img_np.shape[:2]
    nw = max(REC_MINW, min(REC_MAXW, int(round(w * REC_H / h))))
    ri = (np.arange(REC_H) / REC_H * h).astype(np.int64).clip(0, h - 1)
    pieces = []
    if nw <= REC_MAXW:
        pieces.append(img_np)
    else:
        n_chunks = int(round(w / REC_MAXW)) + 1
        step = int(round(w / n_chunks))
        for i in range(n_chunks):
            x0 = i * step
            x1 = min(w, x0 + step + 24)
            if x1 <= x0:
                continue
            pieces.append(img_np[:, x0:x1])
    texts = []
    for p in pieces:
        ph, pw = p.shape[:2]
        pw_out = max(REC_MINW, min(REC_MAXW, int(round(pw * REC_H / ph))))
        ci = (np.arange(pw_out) / pw_out * pw).astype(np.int64).clip(0, pw - 1)
        x = p[ri][:, ci].astype(np.float32) / 127.5 - 1.0
        if pw_out < REC_MINW:
            pad = np.zeros((REC_H, REC_MINW - pw_out, 3), dtype=np.float32)
            x = np.concatenate([x, pad], axis=1)
        xr = np.ascontiguousarray(x.transpose(2, 0, 1)[None])
        r = sess.run(None, {in_name: xr})[0]
        texts.append(ctc_decode(r, charset))
    return "".join(texts)


def split_lines(img_np):
    g = img_np.mean(axis=2)
    h, w = g.shape
    edge = np.concatenate([g[0, :], g[-1, :], g[:, 0], g[:, -1]])
    med = float(np.median(edge))
    mask = g < med - 30 if med >= 128 else g > med + 30
    row_ink = mask.sum(axis=1)
    thr = max(3, int(0.04 * w))
    segs, y = [], 0
    while y < h:
        if row_ink[y] > thr:
            y0 = y
            while y < h and row_ink[y] > thr:
                y += 1
            if y - y0 >= 8:
                segs.append((y0, y))
        else:
            y += 1
    out = []
    for (y0, y1) in segs:
        cols = np.where(mask[y0:y1].sum(axis=0) > 0)[0]
        if len(cols) == 0:
            continue
        out.append((max(0, int(cols[0]) - 2), max(0, y0 - 2),
                    min(w, int(cols[-1]) + 3), min(h, y1 + 2)))
    return out


class Engine(object):
    def __init__(self, models_dir):
        self.models_dir = models_dir
        self.charset = None
        self.sess_rec = None
        self.rec_in = None
        self.ready = False
        self.load_ms = -1

    def load(self):
        t0 = time.perf_counter()
        so = ort.SessionOptions()
        so.log_severity_level = 3
        self.charset = load_charset(os.path.join(self.models_dir, DICT_NAME))
        self.sess_rec = ort.InferenceSession(
            os.path.join(self.models_dir, REC_NAME), so, providers=["CPUExecutionProvider"])
        self.rec_in = self.sess_rec.get_inputs()[0].name
        self.load_ms = (time.perf_counter() - t0) * 1000
        self.ready = True

    def recognize(self, pil_img):
        t0 = time.perf_counter()
        img = np.asarray(pil_img.convert("RGB"))
        lines = split_lines(img)
        if not lines:
            return "", 0, (time.perf_counter() - t0) * 1000
        texts = []
        for (x0, y0, x1, y1) in lines:
            texts.append(rec_run(self.sess_rec, self.charset, self.rec_in, img[y0:y1, x0:x1]))
        return "".join(texts), len(lines), (time.perf_counter() - t0) * 1000


def _tray_image():
    try:
        return Image.open(ICON_PNG)
    except Exception:
        return Image.new("RGB", (64, 64), PRIMARY)


# ------------------------------------------------- 原生热键（RegisterHotKey）---
MOD_MAP = {"alt": 0x0001, "ctrl": 0x0002, "control": 0x0002,
           "shift": 0x0004, "win": 0x0008}
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312


class _MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_void_p), ("lParam", ctypes.c_void_p),
                ("time", ctypes.c_uint), ("pt_x", ctypes.c_long), ("pt_y", ctypes.c_long)]


def parse_hotkey(s):
    """'alt+q' -> (修饰键位 | MOD_NOREPEAT, 虚拟键码)。支持字母/数字/F1-F12/常用键。"""
    parts = [p for p in s.lower().replace(" ", "").split("+") if p]
    if not parts:
        raise ValueError("空热键")
    key = parts[-1]
    mods = 0
    for p in parts[:-1]:
        if p not in MOD_MAP:
            raise ValueError("未知修饰键 %s" % p)
        mods |= MOD_MAP[p]
    if key in MOD_MAP:
        raise ValueError("热键需包含非修饰键")
    named = {"space": 0x20, "enter": 0x0D, "return": 0x0D, "tab": 0x09,
             "esc": 0x1B, "escape": 0x1B, "up": 0x26, "down": 0x28,
             "left": 0x25, "right": 0x27, "home": 0x24, "end": 0x23,
             "ins": 0x2D, "del": 0x2E, "backspace": 0x08}
    if len(key) == 1:
        vk = ord(key.upper())
    elif key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        vk = 0x70 + int(key[1:]) - 1
    elif key in named:
        vk = named[key]
    else:
        raise ValueError("暂不支持按键 %s（可用：字母/数字/F1-F12 等）" % key)
    return mods | MOD_NOREPEAT, vk


class HotkeyManager(object):
    """RegisterHotKey 后端：独立消息泵线程；改键通过 request_reload 跨线程安全执行。"""

    def __init__(self, get_hotkeys, on_trigger):
        self._get = get_hotkeys          # 返回 [(name, combo), ...]
        self._on = on_trigger            # on_trigger(name)
        self._alive = False
        self._reload = True
        self.error = None                # 最近一次注册错误（主线程轮询读取）
        self._ids = {}
        self._next_id = 1
        self._thread = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._alive = True
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def request_reload(self):
        self._reload = True

    def clear(self):
        self._ids = {}
        self._reload = True

    def stop(self):
        self._alive = False

    def _pump(self):
        u32 = ctypes.windll.user32
        while self._alive:
            try:
                if self._reload:
                    self._reload = False
                    for hid in list(self._ids):
                        u32.UnregisterHotKey(None, hid)
                    self._ids = {}
                    self.error = None
                    for name, combo in self._get():
                        try:
                            mods, vk = parse_hotkey(combo)
                        except Exception as e:
                            self.error = "%s：%s" % (name, e)
                            continue
                        uid = self._next_id
                        if u32.RegisterHotKey(None, uid, mods, vk):
                            self._ids[uid] = name
                            self._next_id += 1
                        else:
                            self.error = ("%s（%s）注册失败，可能已被其他程序占用（错误码 %d），请换一个组合"
                                          % (name, combo.upper(), u32.GetLastError()))
                msg = _MSG()
                while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == WM_HOTKEY:
                        name = self._ids.get(int(msg.wParam or 0))
                        if name:
                            try:
                                self._on(name)
                            except Exception:
                                pass
                    ctypes.windll.user32.TranslateMessage(ctypes.byref(msg))
                    ctypes.windll.user32.DispatchMessageW(ctypes.byref(msg))
                time.sleep(0.05)
            except Exception as e:
                self.error = str(e)
                time.sleep(0.2)


def _tray_image():
    try:
        return Image.open(ICON_PNG)
    except Exception:
        return Image.new("RGB", (64, 64), PRIMARY)


class App(object):
    def __init__(self, root, start_minimized=False):
        self.root = root
        self.start_minimized = start_minimized
        self.cfg = load_config()
        self.engine = Engine(os.path.join(RESOURCE_DIR, "models"))
        self.offline_dict = OfflineDict(self.cfg["dict_path"])
        self.last_text = ""
        self.tray_icon = None
        self._hotkey_handles = []
        self._minimized_handled = False
        self._settings_win = None
        self._mount_error = None
        # 跨线程事件标志：keyboard / pystray 回调线程只置标志，
        # 所有 UI 动作由主线程 _poll 轮询执行（Tkinter 非线程安全，禁止跨线程调用）
        self._req_show = False
        self._req_snip = False
        self._req_trclip = False
        self._req_exit = False
        self._tr_done = False
        self._tr_pending = None
        self._engine_ready_flag = False
        self._record_pending = None

        root.title("拾字 OCR · POC 体验版 v4")
        root.geometry("700x660")
        root.minsize(620, 560)
        root.configure(bg=BG)
        try:
            root.iconbitmap(ICON_ICO)
        except Exception:
            pass
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<Unmap>", self._on_unmap)

        # ---------------- 页头（蓝色横幅：图标 + 标题 + 引擎状态） ----------------
        header = tk.Frame(root, bg=PRIMARY, height=64)
        header.pack(fill="x")
        header.pack_propagate(False)
        try:
            icon_img = Image.open(ICON_PNG).resize((36, 36), Image.LANCZOS)
            self._hdr_icon_tk = ImageTk.PhotoImage(icon_img)
            tk.Label(header, image=self._hdr_icon_tk, bg=PRIMARY).pack(side="left", padx=(16, 10))
        except Exception:
            pass
        tcol = tk.Frame(header, bg=PRIMARY)
        tcol.pack(side="left", pady=8)
        tk.Label(tcol, text="拾字 OCR", bg=PRIMARY, fg="#FFFFFF",
                 font=(FONT, 15, "bold")).pack(anchor="w")
        tk.Label(tcol, text="POC 体验版 v4 · 纯离线识别 · 双模式翻译", bg=PRIMARY,
                 fg="#CFE2F8", font=(FONT, 8)).pack(anchor="w")
        self.hdr_status = tk.Label(header, text="● 模型加载中…", bg=PRIMARY, fg="#FFFFFF",
                                   font=(FONT, 9))
        self.hdr_status.pack(side="right", padx=16)

        # ---------------- 操作按钮行 ----------------
        btnrow = tk.Frame(root, bg=BG)
        btnrow.pack(fill="x", padx=16, pady=(12, 6))
        self.btn_snip = make_button(btnrow, "📷  截屏框选识别", self.on_snip,
                                    "primary", width=18, font_size=11)
        self.btn_snip.pack(side="left")
        self.btn_img = make_button(btnrow, "📂  选择图片识别", self.on_pick,
                                   "secondary", width=18, font_size=11)
        self.btn_img.pack(side="left", padx=(10, 0))
        self.btn_img.config(state="disabled")
        self.btn_snip.config(state="disabled")

        # ---------------- 识别结果卡片 ----------------
        _, body1 = card(root, "识别结果", note="识别完成自动复制到剪贴板")
        self.result = style_text(tk.Text(body1, height=6, font=(FONT, 11), wrap="word"))
        self.result.pack(fill="both", expand=True)

        # ---------------- 翻译卡片（独立编辑框） ----------------
        _, body2 = card(root, "翻译结果", note="可编辑 · 双模式：离线词典 / 在线引擎")
        wrap = tk.Frame(body2, bg=CARD)
        wrap.pack(fill="both", expand=True)
        self.trans = style_text(tk.Text(wrap, height=5, font=(FONT, 11), wrap="word"))
        self.trans.pack(side="left", fill="both", expand=True)
        tbtns = tk.Frame(wrap, bg=CARD)
        tbtns.pack(side="left", fill="y", padx=(8, 0))
        self.btn_tr = make_button(tbtns, "翻译\n识别结果", self.on_translate_last, "secondary",
                                  width=10, font_size=9, pady=4)
        self.btn_tr.pack(pady=(0, 6))
        self.btn_tr.config(state="disabled")
        self.btn_tclip = make_button(tbtns, "翻译\n剪贴板", self.on_translate_clipboard, "secondary",
                                     width=10, font_size=9, pady=4)
        self.btn_tclip.pack(pady=(0, 6))
        self.btn_tcopy = make_button(tbtns, "复制\n翻译", self.on_copy_trans, "secondary",
                                     width=10, font_size=9, pady=4)
        self.btn_tcopy.pack()

        # ---------------- 底部状态栏 ----------------
        status = tk.Frame(root, bg=BG)
        status.pack(fill="x", side="bottom", padx=16, pady=(2, 10))
        self.time_lbl = tk.Label(status, text="——", bg=BG, fg=SUB_C, font=(FONT, 9))
        self.time_lbl.pack(side="left")
        self.btn_set = make_button(status, "⚙  设置", self.open_settings, "secondary",
                                   width=10, font_size=9)
        self.btn_set.pack(side="right")
        self.tip = tk.Label(status, text="", bg=BG, fg=SUB_C, font=(FONT, 9))
        self.tip.pack(side="right", padx=(0, 12))
        self._update_tip()

        self.hotkeys = HotkeyManager(self._current_hotkeys, self._on_hotkey)
        self.hotkeys.start()
        self._start_tray()
        self.root.after(80, self._poll)
        threading.Thread(target=self._load_engine, daemon=True).start()

    # ------------------------------------------------------- UI 辅助 ---
    def _update_tip(self):
        self.tip.config(text="热键 %s 框选 · %s 翻译剪贴板"
                        % (self.cfg["hotkey_snip"].upper(), self.cfg["hotkey_translate_clip"].upper()))

    def _set_status(self, text, ok=None):
        self.hdr_status.config(text="● " + text,
                               fg="#FFFFFF" if ok is None else ("#A7F3D0" if ok else "#FDE68A"))

    # ------------------------------------------------- 最小化 -> 托盘 ---
    def _on_unmap(self, event):
        if event.widget is not self.root:
            return
        if not (self.cfg.get("minimize_to_tray") and self.tray_icon):
            self._minimized_handled = False
            return
        try:
            if self.root.state() == "iconic" and not self._minimized_handled:
                self._minimized_handled = True
                self.root.withdraw()
                self._notify("拾字 OCR 在后台运行", "Alt+Q 框选识别 · Alt+T 翻译剪贴板")
        except Exception:
            pass

    def _deiconify_reset(self):
        self._minimized_handled = False

    def _notify(self, title, msg):
        try:
            if self.tray_icon:
                self.tray_icon.notify(msg, title)
        except Exception:
            pass

    # ------------------------------------------------------- 模型加载 ---
    def _load_engine(self):
        self.engine.load()
        self._engine_ready_flag = True      # 置标志，由主线程轮询渲染

    def _on_engine_ready(self):
        self._set_status("引擎就绪 · 模型加载 %.0f ms · 常驻内存" % self.engine.load_ms, ok=True)
        self.btn_img.config(state="normal")
        self.btn_snip.config(state="normal")
        self.btn_tr.config(state="normal")
        if self.start_minimized:
            self.root.withdraw()
            self._notify("拾字 OCR 已随系统启动", "托盘后台运行 · Alt+Q 框选识别")
            self.start_minimized = False

    # ------------------------------------------------------- 全局热键 ---
    def _current_hotkeys(self):
        return [("snip", self.cfg["hotkey_snip"]),
                ("trclip", self.cfg["hotkey_translate_clip"])]

    def _on_hotkey(self, name):
        if name == "snip":
            self._req_snip = True
        elif name == "trclip":
            self._req_trclip = True

    def _mount_hotkeys(self):
        self.hotkeys.request_reload()

    def _unmount_hotkeys(self):
        self.hotkeys.clear()

    def _poll(self):
        """主线程轮询：消费跨线程标志，执行 UI 动作。"""
        try:
            if self.hotkeys.error is not None:
                self.time_lbl.config(text="热键问题：%s" % self.hotkeys.error)
                self.hotkeys.error = None
            if self._req_show:
                self._req_show = False
                self._show_window()
            if self._req_exit:
                self._req_exit = False
                self.exit_app()
                return
            if self._req_snip:
                self._req_snip = False
                if self.engine.ready:
                    self.on_snip()
                else:
                    self.time_lbl.config(text="模型尚未加载完成，请稍候")
            if self._req_trclip:
                self._req_trclip = False
                self.on_translate_clipboard()
            if self._engine_ready_flag:
                self._engine_ready_flag = False
                self._on_engine_ready()
            if self._record_pending is not None:
                entry, hk, k = self._record_pending
                self._record_pending = None
                if hk and hk != "esc":
                    entry.delete(0, "end")
                    entry.insert(0, hk)
                else:
                    entry.delete(0, "end")
                    entry.insert(0, self.cfg[k].upper())
            if self._tr_done:
                self._tr_done = False
                self._apply_translation(self._tr_pending)
        finally:
            try:
                self.root.after(80, self._poll)
            except Exception:
                pass

    # --------------------------------------------------------- 托盘 ---
    def _start_tray(self):
        if not HAS_TRAY:
            return
        try:
            menu = pystray.Menu(
                pystray.MenuItem("显示窗口", lambda: setattr(self, "_req_show", True), default=True),
                pystray.MenuItem("框选识别", lambda: setattr(self, "_req_snip", True)),
                pystray.MenuItem("翻译剪贴板", lambda: setattr(self, "_req_trclip", True)),
                pystray.MenuItem("退出", lambda: setattr(self, "_req_exit", True)),
            )
            self.tray_icon = pystray.Icon("shizi", _tray_image(), "拾字 OCR POC", menu)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception as e:
            self.tray_icon = None
            self.time_lbl.config(text="托盘不可用：%s" % e)

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()
        self._deiconify_reset()
        try:
            self.root.focus_force()
        except Exception:
            pass

    def on_close(self):
        if self.cfg.get("close_to_tray") and self.tray_icon:
            self.root.withdraw()
            self._notify("拾字 OCR 仍在运行", "托盘右键可退出；Alt+Q 随时框选识别")
        else:
            self.exit_app()

    def exit_app(self):
        try:
            self.hotkeys.stop()
        except Exception:
            pass
        try:
            if self.tray_icon:
                self.tray_icon.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        finally:
            os._exit(0)

    # ---------------------------------------------------- ① 选图识别 ---
    def on_pick(self):
        path = filedialog.askopenfilename(title="选择图片",
                                          filetypes=[("图片", "*.bmp *.png *.jpg *.jpeg"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            img = Image.open(path).convert("RGB")
        except Exception as e:
            self._show_result("打开失败：%s" % e)
            return
        self._recognize(img)

    # ---------------------------------------------------- ② 截屏框选 ---
    def on_snip(self):
        self.root.withdraw()
        self.root.update()
        try:
            shot = ImageGrab.grab()
        except Exception as e:
            self._after_recognize_ui()
            self._show_result("截屏失败：%s" % e)
            return
        sw, sh = shot.size
        dark = Image.blend(shot, Image.new("RGB", shot.size, (0, 0, 0)), 0.55)
        win = tk.Toplevel(self.root)
        win.title("框选")
        win.geometry("%dx%d+0+0" % (sw, sh))
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.config(cursor="crosshair", bg=PRIMARY)
        canvas = tk.Canvas(win, width=sw, height=sh, highlightthickness=0, bg=PRIMARY)
        canvas.pack()
        self._shot_img_tk = ImageTk.PhotoImage(dark)
        canvas.create_image(0, 0, anchor="nw", image=self._shot_img_tk)
        state = {"x0": 0, "y0": 0, "rect": None}

        def on_press(e):
            state["x0"], state["y0"] = e.x, e.y
            if state["rect"]:
                canvas.delete(state["rect"])
            state["rect"] = canvas.create_rectangle(
                e.x, e.y, e.x, e.y, outline="#FF6B6B", width=2)

        def on_drag(e):
            if state["rect"]:
                canvas.coords(state["rect"], state["x0"], state["y0"], e.x, e.y)

        def finish(e):
            x0, y0 = min(state["x0"], e.x), min(state["y0"], e.y)
            x1, y1 = max(state["x0"], e.x), max(state["y0"], e.y)
            win.destroy()
            if x1 - x0 < 4 or y1 - y0 < 4:
                self._after_recognize_ui()
                self._notify("未识别", "选区太小")
                return
            self._recognize(shot.crop((x0, y0, x1, y1)))

        def cancel(e=None):
            win.destroy()
            self._after_recognize_ui()

        canvas.bind("<ButtonPress-1>", on_press)
        canvas.bind("<B1-Motion>", on_drag)
        canvas.bind("<ButtonRelease-1>", finish)
        win.bind("<Escape>", cancel)
        win.focus_force()

    def _after_recognize_ui(self):
        self._deiconify_reset()
        if self.cfg.get("show_after_recognize"):
            self._show_window()

    def _recognize(self, pil_img):
        if not self.engine.ready:
            return
        try:
            text, nlines, ms = self.engine.recognize(pil_img)
        except Exception as e:
            self._after_recognize_ui()
            self._show_result("识别异常：%s" % e)
            return
        if text:
            self.last_text = text
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        self._after_recognize_ui()
        self._show_result(text if text else "（未识别到文字）")
        if nlines:
            self.time_lbl.config(text="%d 行 · 识别 %.0f ms · 已自动复制" % (nlines, ms))
            self._notify("识别完成", "%d 行 %d 字，已复制到剪贴板" % (nlines, len(text)))
        else:
            self._notify("未识别到文字", "试试扩大选区或换个区域")

    def _show_result(self, text):
        self.result.delete("1.0", "end")
        self.result.insert("1.0", text)

    def on_copy(self):
        text = self.result.get("1.0", "end").strip()
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.time_lbl.config(text="识别结果已复制")

    # -------------------------------------------------------- 翻译 ---
    def on_translate_last(self):
        self._translate_async(self.last_text or self.result.get("1.0", "end").strip())

    def on_translate_clipboard(self):
        try:
            text = self.root.clipboard_get().strip()
        except Exception:
            text = ""
        if not text:
            self._notify("翻译", "剪贴板没有文本")
            return
        self._translate_async(text)

    def _translate_async(self, text):
        if not text:
            return
        mode = "online" if self.cfg.get("translate_online") else "offline"
        engine = self.cfg.get("translate_engine", "bing")
        self.time_lbl.config(text="翻译中（%s）…" % mode)

        def work():
            try:
                result, tag = translate(text, mode, self.offline_dict, engine)
                self._tr_pending = (result, tag, None)
            except Exception as e:
                self._tr_pending = ("", "", e)
            self._tr_done = True        # 置标志，由主线程轮询渲染结果
        threading.Thread(target=work, daemon=True).start()

    def _apply_translation(self, pending):
        result, tag, err = pending
        if err:
            self.trans.delete("1.0", "end")
            self.trans.insert("1.0", "翻译失败：%s" % err)
            self.time_lbl.config(text="翻译失败：%s" % err)
            self._notify("翻译失败", str(err)[:80])
            return
        self.trans.delete("1.0", "end")
        self.trans.insert("1.0", result)
        copied = False
        if self.cfg.get("translate_copy_clipboard"):
            self.root.clipboard_clear()
            self.root.clipboard_append(result)
            copied = True
        msg = "翻译完成（%s）· 已在翻译框展示" % tag
        if copied:
            msg += " · 译文已复制"
        self.time_lbl.config(text=msg)
        if self.cfg.get("show_after_translate"):
            self._show_window()
        note = "翻译完成 · %s" % tag + (" · 译文已复制" if copied else "")
        self._notify(note, result[:120])

    def on_copy_trans(self):
        text = self.trans.get("1.0", "end").strip()
        if text:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.time_lbl.config(text="翻译结果已复制")

    def _instant_flag(self, var, key):
        """开关即时保存：勾选即写盘，不依赖保存按钮。var 可为 BooleanVar 或 Combobox。"""
        self.cfg[key] = var.get()
        save_config(self.cfg)

    def _apply_autostart(self, var):
        v = bool(var.get())
        self.cfg["autostart"] = v
        ok, info = set_autostart(v)
        save_config(self.cfg)
        if not ok:
            self.time_lbl.config(text="开机自启写入失败：%s" % info)
        else:
            self.time_lbl.config(text="开机自启已%s ✓" % ("开启" if v else "关闭"))

    # --------------------------------------------------------- 设置 ---
    def open_settings(self):
        # 单例：重复点击只把已有设置窗口置顶，不再新开
        try:
            if self._settings_win is not None and self._settings_win.winfo_exists():
                self._settings_win.deiconify()
                self._settings_win.lift()
                try:
                    self._settings_win.focus_force()
                except Exception:
                    pass
                return
        except Exception:
            self._settings_win = None
        # 以磁盘最新配置为准（防止内存态与磁盘不一致）
        self.cfg = load_config()
        self.offline_dict = OfflineDict(self.cfg["dict_path"])
        w = tk.Toplevel(self.root)
        self._settings_win = w
        w.title("设置")
        w.geometry("640x840")
        w.minsize(640, 800)
        w.configure(bg=BG)
        w.transient(self.root)
        try:
            w.iconbitmap(ICON_ICO)
        except Exception:
            pass

        head = tk.Frame(w, bg=PRIMARY, height=52)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text="设置", bg=PRIMARY, fg="#FFFFFF",
                 font=(FONT, 13, "bold")).pack(side="left", padx=16)
        tk.Label(head, text="修改后点击底部保存，即时生效", bg=PRIMARY, fg="#CFE2F8",
                 font=(FONT, 9)).pack(side="left", padx=(4, 0))

        body = tk.Frame(w, bg=BG)
        body.pack(fill="both", expand=True, padx=16, pady=12)

        # ---- 卡片：全局热键 ----
        _, b1 = card(body, "全局热键", note="点击「录制」后按下新组合，ESC 取消", expand=False)
        for row, (label, key) in enumerate([("框选识别", "hotkey_snip"),
                                            ("翻译剪贴板", "hotkey_translate_clip")]):
            tk.Label(b1, text=label, bg=CARD, fg=TEXT_C, font=(FONT, 10)).grid(
                row=row, column=0, sticky="w", pady=8)
            e = style_entry(tk.Entry(b1, width=22, justify="center"))
            e.insert(0, self.cfg[key].upper())
            e.grid(row=row, column=1, padx=12)

            def record(entry=e, k=key):
                # 卸载系统热键（防止录制组合被注册热键拦截），改用 tkinter 本地捕获
                self.hotkeys.clear()
                entry.delete(0, "end")
                entry.insert(0, "请按下组合键…（ESC 取消）")

                def on_key(e):
                    ks = e.keysym.lower()
                    if ks in ("shift_l", "shift_r", "control_l", "control_r", "alt_l", "alt_r",
                              "win_l", "win_r", "meta_l", "meta_r", "caps_lock", "num_lock"):
                        return                      # 纯修饰键先等待，直到按下实际按键
                    try:
                        self.root.unbind_all("<KeyPress>")
                    except Exception:
                        pass
                    if ks in ("escape", "esc"):
                        entry.delete(0, "end")
                        entry.insert(0, self.cfg[k].upper())
                        self.hotkeys.request_reload()
                        return
                    st = int(e.state)
                    mods = []
                    if st & 0x0004:
                        mods.append("ctrl")
                    if st & 0x0001:
                        mods.append("shift")
                    if st & 0x0008:
                        mods.append("alt")
                    if st & 0x0040:
                        mods.append("win")
                    combo = "+".join(mods + [ks])
                    entry.delete(0, "end")
                    entry.insert(0, combo.upper())
                    self.hotkeys.request_reload()   # 立即恢复系统热键
                self.root.bind_all("<KeyPress>", on_key)
            make_button(b1, "录制", lambda: record(e, key), "secondary", width=8, font_size=9).grid(
                row=row, column=2, padx=(4, 0))
        b1.columnconfigure(1, weight=1)

        # ---- 卡片：翻译 ----
        _, b2 = card(body, "翻译 · 双模式", expand=False)
        var_online = tk.BooleanVar(value=bool(self.cfg.get("translate_online")))
        tk.Checkbutton(b2, text="启用在线翻译（开启后翻译动作才联网；截图与识别永远不出网）",
                       variable=var_online, bg=CARD, fg=TEXT_C, activebackground=CARD,
                       font=(FONT, 10), anchor="w",
                       command=lambda: self._instant_flag(var_online, "translate_online")).pack(fill="x", pady=(0, 8))
        engrow = tk.Frame(b2, bg=CARD)
        engrow.pack(fill="x")
        tk.Label(engrow, text="在线引擎", bg=CARD, fg=TEXT_C, font=(FONT, 10)).pack(side="left")
        cb = ttk.Combobox(engrow, values=["bing", "youdao", "sogou"], width=12, state="readonly")
        cb.set(self.cfg.get("translate_engine", "bing"))
        cb.pack(side="left", padx=10)
        cb.bind("<<ComboboxSelected>>", lambda e: self._instant_flag(cb, "translate_engine"))
        tk.Label(engrow, text="主引擎失败自动切换备用引擎", bg=CARD, fg=SUB_C,
                 font=(FONT, 8)).pack(side="left", padx=(4, 0))
        var_tcopy = tk.BooleanVar(value=bool(self.cfg.get("translate_copy_clipboard")))
        var_tshow = tk.BooleanVar(value=bool(self.cfg.get("show_after_translate")))
        tk.Checkbutton(b2, text="翻译完成后自动复制译文到剪贴板",
                       variable=var_tcopy, bg=CARD, fg=TEXT_C, activebackground=CARD,
                       font=(FONT, 10), anchor="w",
                       command=lambda: self._instant_flag(var_tcopy, "translate_copy_clipboard")).pack(fill="x", pady=(8, 3))
        tk.Checkbutton(b2, text="翻译完成后自动弹出主窗口（关闭则仅托盘气泡提示）",
                       variable=var_tshow, bg=CARD, fg=TEXT_C, activebackground=CARD,
                       font=(FONT, 10), anchor="w",
                       command=lambda: self._instant_flag(var_tshow, "show_after_translate")).pack(fill="x", pady=3)
        tk.Label(b2, text="离线词典（ECDICT CSV）路径：", bg=CARD, fg=TEXT_C,
                 font=(FONT, 10)).pack(anchor="w", pady=(12, 2))
        prow = tk.Frame(b2, bg=CARD)
        prow.pack(fill="x")
        e3 = style_entry(tk.Entry(prow))
        e3.insert(0, self.cfg["dict_path"])
        e3.pack(side="left", fill="x", expand=True)
        make_button(prow, "浏览…", lambda: self._browse_dict(e3), "secondary", width=7,
                    font_size=9).pack(side="left", padx=(8, 0))
        dinfo = "离线词典状态：%s" % ("已加载 %d 词条" % self.offline_dict.count()
                                     if self.offline_dict.available()
                                     else "未找到词库文件（ECDICT csv 重命名 dict.csv 放入程序目录即可）")
        tk.Label(b2, text=dinfo, bg=CARD, fg=SUB_C, font=(FONT, 8)).pack(anchor="w", pady=(4, 0))

        # ---- 卡片：窗口行为 ----
        _, b3 = card(body, "窗口行为", expand=False)
        var_tray = tk.BooleanVar(value=bool(self.cfg.get("close_to_tray")))
        var_min = tk.BooleanVar(value=bool(self.cfg.get("minimize_to_tray")))
        var_show = tk.BooleanVar(value=bool(self.cfg.get("show_after_recognize")))
        var_auto = tk.BooleanVar(value=bool(self.cfg.get("autostart")))
        for text, var, cmd in [
            ("关闭窗口时最小化到托盘", var_tray,
             lambda: self._instant_flag(var_tray, "close_to_tray")),
            ("最小化窗口时进入托盘（保持后台运行）", var_min,
             lambda: self._instant_flag(var_min, "minimize_to_tray")),
            ("识别结束后自动弹出主窗口（关闭则仅托盘气泡提示 + 自动复制）", var_show,
             lambda: self._instant_flag(var_show, "show_after_recognize")),
            ("开机自动启动（静默运行于托盘）", var_auto, lambda: self._apply_autostart(var_auto)),
        ]:
            tk.Checkbutton(b3, text=text, variable=var, bg=CARD, fg=TEXT_C,
                           activebackground=CARD, font=(FONT, 10), anchor="w",
                           command=cmd).pack(fill="x", pady=3)

        # ---- 底部保存 ----
        brow = tk.Frame(body, bg=BG)
        brow.pack(fill="x", pady=(14, 2))

        def do_save():
            # 开关类（翻译模式/行为/自启）已改为勾选即时保存，此处只处理文本输入类
            hk1, hk2 = e1.get().strip(), e2.get().strip()
            if hk1:
                self.cfg["hotkey_snip"] = hk1.lower()
            if hk2:
                self.cfg["hotkey_translate_clip"] = hk2.lower()
            dp = e3.get().strip()
            self.cfg["dict_path"] = dp if os.path.isabs(dp) else os.path.join(APP_DIR, dp)
            self.offline_dict = OfflineDict(self.cfg["dict_path"])
            save_config(self.cfg)
            self._mount_hotkeys()
            self._update_tip()
            w.destroy()
            self._settings_win = None
            self.time_lbl.config(text="设置已保存 ✓")

        make_button(brow, "保  存", do_save, "primary", width=14, font_size=11, pady=4).pack(side="right")
        make_button(brow, "取  消", w.destroy, "secondary", width=10, font_size=11, pady=4).pack(side="right", padx=(0, 10))

    def _browse_dict(self, entry):
        path = filedialog.askopenfilename(title="选择 ECDICT 词库 CSV",
                                          filetypes=[("CSV", "*.csv"), ("所有文件", "*.*")])
        if path:
            entry.delete(0, "end")
            entry.insert(0, path)


def main():
    # 单实例互斥：已有实例运行时，唤回其主窗口而非再开一个进程
    # 句柄必须全局保活——被 GC 回收会导致互斥失效、旧实例复活覆写配置
    global _MUTEX_HANDLE
    _MUTEX_HANDLE = ctypes.windll.kernel32.CreateMutexW(None, False, "ShiZiOCR_POC_SingleInstance")
    if ctypes.windll.kernel32.GetLastError() == 183:      # ERROR_ALREADY_EXISTS
        hwnd = ctypes.windll.user32.FindWindowW(None, "拾字 OCR · POC 体验版 v4")
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 9)      # SW_RESTORE
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        else:
            ctypes.windll.user32.MessageBoxW(
                None, "拾字 OCR 已在后台运行（请查看任务栏托盘图标）", "提示", 0x40)
        return
    root = tk.Tk()
    App(root, start_minimized=("--tray" in sys.argv))
    root.mainloop()


if __name__ == "__main__":
    main()
