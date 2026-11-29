# -*- coding: utf-8 -*-
"""keyboard 库独立热键测试：挂 alt+q，等待外部 SendKeys 触发"""
import sys
import time
import keyboard

hits = []
keyboard.add_hotkey("alt+q", lambda: hits.append(1))
print("hook armed", flush=True)
deadline = time.time() + 6
while time.time() < deadline:
    if hits:
        break
    time.sleep(0.1)
print("RESULT:", "OK" if hits else "NO TRIGGER", flush=True)
