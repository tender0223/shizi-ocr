# -*- coding: utf-8 -*-
"""验证：合成输入能否触发 RegisterHotKey（注册空闲键 alt+z）"""
import ctypes
import time

user32 = ctypes.windll.user32
MOD_ALT = 0x0001
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_void_p), ("lParam", ctypes.c_void_p),
                ("time", ctypes.c_uint), ("pt_x", ctypes.c_long), ("pt_y", ctypes.c_long)]


ok = user32.RegisterHotKey(None, 1, MOD_ALT | MOD_NOREPEAT, ord("Z"))
print("register alt+z:", bool(ok), "err:", user32.windll_kernel32 if False else ctypes.windll.kernel32.GetLastError(), flush=True)

deadline = time.time() + 8
msg = MSG()
hits = 0
while time.time() < deadline:
    while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
        if msg.message == WM_HOTKEY:
            hits += 1
            print("WM_HOTKEY!", flush=True)
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    time.sleep(0.05)
print("RESULT:", "OK" if hits else "NO TRIGGER", flush=True)
