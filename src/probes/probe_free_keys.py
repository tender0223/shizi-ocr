# -*- coding: utf-8 -*-
"""批量探测哪些组合键未被占用（探测后立即释放）"""
import ctypes

user32 = ctypes.windll.user32
k32 = ctypes.windll.kernel32
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000


def try_key(mods, vk):
    ok = user32.RegisterHotKey(None, 9999, mods | MOD_NOREPEAT, vk)
    if ok:
        user32.UnregisterHotKey(None, 9999)
    return bool(ok)


candidates = [
    ("alt+q", MOD_ALT, ord("Q")),
    ("ctrl+alt+q", MOD_CONTROL | MOD_ALT, ord("Q")),
    ("alt+w", MOD_ALT, ord("W")),
    ("alt+z", MOD_ALT, ord("Z")),
    ("alt+x", MOD_ALT, ord("X")),
    ("alt+c", MOD_ALT, ord("C")),
    ("alt+d", MOD_ALT, ord("D")),
    ("alt+e", MOD_ALT, ord("E")),
    ("alt+r", MOD_ALT, ord("R")),
    ("alt+f", MOD_ALT, ord("F")),
    ("alt+v", MOD_ALT, ord("V")),
    ("alt+b", MOD_ALT, ord("B")),
    ("ctrl+alt+z", MOD_CONTROL | MOD_ALT, ord("Z")),
    ("ctrl+alt+x", MOD_CONTROL | MOD_ALT, ord("X")),
    ("ctrl+alt+d", MOD_CONTROL | MOD_ALT, ord("D")),
    ("alt+1", MOD_ALT, ord("1")),
    ("alt+3", MOD_ALT, ord("3")),
]
for name, m, vk in candidates:
    print("%-14s => %s" % (name, "可用" if try_key(m, vk) else "已被占用"))
