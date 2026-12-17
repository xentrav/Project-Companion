"""Regenerates assets/icon.png and assets/icon.ico from branding.py.  Run: python tools/make_icon.py"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import branding  # noqa: E402

app = QApplication([])
out = os.path.join(ROOT, "assets")
os.makedirs(out, exist_ok=True)
png = os.path.join(out, "icon.png")
branding.logo_pixmap(256).save(png)
Image.open(png).save(os.path.join(out, "icon.ico"), sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
print("wrote", png, "and icon.ico")
