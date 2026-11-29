# -*- coding: utf-8 -*-
"""把生成的图标图处理为多尺寸 ico + 托盘 png，放入 poc_package"""
import os
import shutil
from PIL import Image

SRC = r"D:\agent\项目\fne支持库\generated-images\2563eb-1795885542910-1.png"
PKG = r"D:\agent\项目\shizi-ocr-poc\poc_package"

img = Image.open(SRC).convert("RGBA")
print("原图:", img.size)

# 居中裁正方形（防御非方形）
w, h = img.size
side = min(w, h)
img = img.crop(((w - side) // 2, (h - side) // 2, (w - side) // 2 + side, (h - side) // 2 + side))

# icon.ico（多尺寸）
ico_path = os.path.join(PKG, "icon.ico")
img.save(ico_path, format="ICO",
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon.ico OK:", os.path.getsize(ico_path) // 1024, "KB")

# 托盘用 png（128）
tray_path = os.path.join(PKG, "tray_icon.png")
img.resize((128, 128), Image.LANCZOS).save(tray_path)
print("tray_icon.png OK")

# 预览图（开发机目录留档）
shutil.copy(SRC, os.path.join(PKG, "icon_source.png"))
print("全部完成")
