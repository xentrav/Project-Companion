"""Regenerates assets/screenshot-home.png (example data, rendered off-screen).  Run: python tools/make_screenshot.py"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication  # noqa: E402

import config  # noqa: E402
from engine import VoiceEngine  # noqa: E402
from mainwindow import MainWindow  # noqa: E402

app = QApplication([])
cfg = config.load()
win = MainWindow(cfg, VoiceEngine(cfg))
win.show()
win.on_state("listening")
win.on_level(0.55)
win.on_heard("write me a short story about a robot who learns to paint")
win.on_said("Waiting for Claude...")
win.on_exchange("What is the capital of France?", "The capital of France is Paris.")
app.processEvents()
out = os.path.join(ROOT, "assets", "screenshot-home.png")
win.grab().save(out)
print("wrote", out)
