# -*- coding: utf-8 -*-
"""keyboard 库 press_and_release 触发 RegisterHotKey 测试"""
import ctypes
import time
import threading

import keyboard

user32 = ctypes.windll.user32
MOD_ALT = 0x0001
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("message", ctypes.c_uint),
                ("wParam", ctypes.c_void_p), ("lParam", ctypes.c_void_p),
                ("time", ctypes.c_uint), ("pt_x", ctypes.c_long), ("pt_y", ctypes.c_long)]


ok = user32.RegisterHotKey(None, 1, MOD_ALT | MOD_NOREPEAT, ord("Z"))
print("register alt+z:", bool(ok), flush=True)

deadline = time.time() + 6
msg = MSG()
hits = 0
sent = False
while time.time() < deadline:
    while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
        if msg.message == WM_HOTKEY:
            hits += 1
            print("WM_HOTKEY received!", flush=True)
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    if not sent and time.time() > deadline - 4.5:
        try:
            keyboard.press_and_release("alt+z")
            print("press_and_release sent", flush=True)
        except Exception as e:
            print("press err:", repr(e), flush=True)
        sent = True
    time.sleep(0.05)
print("RESULT:", "OK" if hits else "NO TRIGGER", flush=True)
