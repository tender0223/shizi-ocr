# -*- coding: utf-8 -*-
"""
拾字 POC 翻译模块（双模式）
· 在线模式：translators 库多引擎（bing / youdao / sogou），免费无密钥，接口适配由上游维护
· 离线模式：本地词典查词（支持 ECDICT CSV 格式词库，用户自行导入）
注意：仅"翻译"动作可能联网；截图与识别永远本地完成。
"""
import os
import csv
import re

# translators 首次 import 会发请求探测地区；预设区域可跳过该探测（避免 http2 依赖缺失问题）
os.environ.setdefault("translators_default_region", "CN")


class OfflineDict(object):
    """ECDICT CSV 离线词典（列：word, translation, ...）。懒加载，首次查询时读入。"""

    def __init__(self, dict_path):
        self.dict_path = dict_path
        self._data = None          # {word_lower: translation}
        self._count = 0

    def available(self):
        return os.path.isfile(self.dict_path)

    def _ensure_loaded(self):
        if self._data is not None:
            return
        self._data = {}
        if not self.available():
            return
        with open(self.dict_path, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f)
            for row in reader:
                w = (row.get("word") or "").strip().lower()
                tr = (row.get("translation") or "").strip()
                if w and tr and w not in self._data:
                    self._data[w] = tr
                    self._count += 1

    def count(self):
        self._ensure_loaded()
        return self._count

    def lookup(self, word):
        """查词；word 含空格/长文本时按最长单词切分尝试。返回 (释义 or None)"""
        self._ensure_loaded()
        if not self._data:
            return None
        word = word.strip()
        candidates = [word, word.lower()]
        for c in candidates:
            if c in self._data:
                return self._data[c]
        # 带标点的词：剥离前后标点再试
        stripped = word.strip('“”"\'()[]{}.,!?;:、，。！？；：')
        if stripped != word:
            for c in (stripped, stripped.lower()):
                if c in self._data:
                    return self._data[c]
        return None


_ONLINE_ENGINE_ORDER = ["bing", "youdao", "sogou"]
_HAS_TRANSLATORS = True
try:
    import translators as _ts
except Exception:
    _HAS_TRANSLATORS = False


def online_available():
    return _HAS_TRANSLATORS


def is_chinese(text):
    """中文占比 > 30% 视为中文文本（目标语言切到英文）"""
    if not text:
        return False
    cn = len(re.findall(r"[\u4e00-\u9fff]", text))
    return cn > len(text) * 0.3


def translate_online(text, engine="bing"):
    """在线翻译（translators 库）。返回 (结果文本, 实际引擎) 或抛异常。"""
    if not _HAS_TRANSLATORS:
        raise RuntimeError("translators 库未安装")
    text = text.strip()
    if not text:
        return "", engine
    if is_chinese(text):
        to_lang = "en"
    else:
        to_lang = "zh-CN"
    engines = [engine] + [e for e in _ONLINE_ENGINE_ORDER if e != engine]
    last_err = None
    for eng in engines[:3]:                      # 引擎自动降级：主选失败换备用
        try:
            r = _ts.translate_text(text, translator=eng, to_language=to_lang)
            return r, eng
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError("全部在线引擎失败：%s" % last_err)


def translate(text, mode, offline_dict, engine="bing"):
    """统一入口。mode: 'online' | 'offline'。返回 (结果, 说明标签)。"""
    if mode == "online":
        result, eng = translate_online(text, engine)
        return result, "在线翻译 · %s" % eng
    # 离线查词
    if not offline_dict.available():
        raise RuntimeError("离线词库未配置：请将 ECDICT CSV 词库放到 dict.csv 后重启")
    result = offline_dict.lookup(text)
    if result is None:
        # 文本较长时按空白分词，逐词查（最多前 8 个词）
        words = re.findall(r"[A-Za-z][A-Za-z'\-]+", text)[:8]
        parts = []
        for w in words:
            tr = offline_dict.lookup(w)
            if tr:
                first = tr.split("\n")[0].strip()
                parts.append("%s: %s" % (w, first))
        if parts:
            return "\n".join(parts), "离线词典 · %d 词" % len(parts)
        raise RuntimeError("离线词典中未找到匹配词条（%d 词条）" % offline_dict.count())
    return result, "离线词典"
