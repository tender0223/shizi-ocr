# -*- coding: utf-8 -*-
"""RegisterHotKey 独立验证：注册 alt+q，泵 WM_HOTKEY，配合外部 SendKeys"""
import ctypes
import time
import threading

user32 = ctypes.windll.user32
MOD_ALT = 0x0001
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_void_p), ("lParam", ctypes.c_void_p),
                ("time", ctypes.c_uint), ("pt_x", ctypes.c_long), ("pt_y", ctypes.c_long)]


hits = []
got_id = 1

ok = user32.RegisterHotKey(None, got_id, MOD_ALT | MOD_NOREPEAT, ord("Q"))
err = ctypes.windll.kernel32.GetLastError()
print("RegisterHotKey:", bool(ok), "err:", err, flush=True)

deadline = time.time() + 8
msg = MSG()
while time.time() < deadline:
    while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
        if msg.message == WM_HOTKEY:
            hits.append(int(msg.wParam or 0))
            print("WM_HOTKEY received id=", int(msg.wParam or 0), flush=True)
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    time.sleep(0.05)
print("RESULT:", "OK" if hits else "NO TRIGGER", flush=True)
