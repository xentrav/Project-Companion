"""Overlay window, settings dialog and system-tray icon."""
import math
import threading

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSlider, QSystemTrayIcon, QVBoxLayout, QWidget,
)

import automation
import config
import startup
import tts

STATE_COLORS = {
    "off": "#6b7280", "standby": "#3b82f6", "listening": "#22c55e",
    "busy": "#f59e0b", "speaking": "#a855f7",
}


def make_icon(color):
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(8, 8, 48, 48)
    p.end()
    return QIcon(pix)


class Dot(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(40, 40)
        self._color = QColor(STATE_COLORS["off"])
        self._pulse = False
        self._phase = 0.0
        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(50)

    def set_state(self, color, pulse):
        self._color = QColor(color)
        self._pulse = pulse
        self.update()

    def _tick(self):
        if self._pulse:
            self._phase = (self._phase + 0.2) % (2 * math.pi)
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.rect().center())
        p.setPen(Qt.NoPen)
        if self._pulse:
            ring = QColor(self._color)
            ring.setAlpha(int(90 + 70 * math.sin(self._phase)))
            radius = 14 + 4 * math.sin(self._phase)
            p.setBrush(ring)
            p.drawEllipse(center, radius, radius)
        p.setBrush(self._color)
        p.drawEllipse(center, 10, 10)


class Overlay(QWidget):
    """Small transparent always-on-top window, top-right. Click-through and never takes focus."""

    def __init__(self, cfg):
        flags = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                 | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        super().__init__(None, flags)
        self.cfg = cfg
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(300, 128)

        self.dot = Dot()
        self.status = QLabel()
        self.status.setStyleSheet("color:#f3f4f6;")
        self.status.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
        self.heard = self._line()
        self.said = self._line()

        top = QHBoxLayout()
        top.addWidget(self.dot)
        top.addWidget(self.status, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)
        layout.addLayout(top)
        layout.addWidget(self.heard)
        layout.addWidget(self.said)
        self.apply_config()
        self.set_state("off")

    def _line(self):
        label = QLabel()
        label.setWordWrap(True)
        label.setFixedHeight(32)
        label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        label.setFont(QFont("Segoe UI", 8))
        label.setStyleSheet("color:#d1d5db;")
        return label

    def apply_config(self):
        self.setWindowOpacity(float(self.cfg.get("overlay_opacity", 0.9)))
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 16, geo.top() + 16)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(15, 17, 22, 215))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(self.rect(), 14, 14)

    def set_state(self, state):
        wake = self.cfg.get("wake_phrase", "hey companion")
        text = {
            "off": "Off", "standby": f"Standby - say \"{wake}\"", "listening": "Listening",
            "busy": "Working...", "speaking": "Speaking",
        }[state]
        self.status.setText(text)
        self.dot.set_state(STATE_COLORS[state], state in ("listening", "speaking"))
        if state == "off":
            self.heard.setText("")
            self.said.setText("")

    def set_heard(self, text):
        self.heard.setText(("Heard: " + text[-90:]) if text else "")

    def set_said(self, text):
        self.said.setText(("Saying: " + text[:90]) if text else "")


class SettingsDialog(QDialog):
    saved = Signal()

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Project Companion - Settings")
        self.setMinimumWidth(460)
        form = QFormLayout()

        self.wake = QLineEdit(cfg["wake_phrase"])
        form.addRow("Wake phrase", self.wake)

        self.mic = QComboBox()
        self.mic.addItem("System default", None)
        try:
            import sounddevice as sd
            for i, dev in enumerate(sd.query_devices()):
                if dev["max_input_channels"] > 0:
                    self.mic.addItem(dev["name"], i)
        except Exception:
            pass
        idx = self.mic.findData(cfg.get("mic_device"))
        self.mic.setCurrentIndex(max(idx, 0))
        form.addRow("Microphone", self.mic)

        self.sens = self._slider(0, 100, int(cfg["mic_sensitivity"] * 100))
        form.addRow("Mic sensitivity", self.sens)

        self.voice = QComboBox()
        self.voice.addItem("System default", None)
        try:
            for vid, name in tts.list_voices():
                self.voice.addItem(name, vid)
        except Exception:
            pass
        self.voice.setCurrentIndex(max(self.voice.findData(cfg.get("tts_voice_id")), 0))
        form.addRow("Voice", self.voice)

        self.rate = self._slider(80, 300, int(cfg["tts_rate"]))
        form.addRow("Speaking speed", self.rate)
        self.volume = self._slider(0, 100, int(cfg["tts_volume"] * 100))
        form.addRow("Speaking volume", self.volume)
        test = QPushButton("Test voice")
        test.clicked.connect(self._test_voice)
        form.addRow("", test)

        self.silence = QDoubleSpinBox()
        self.silence.setRange(0.8, 6.0)
        self.silence.setSingleStep(0.2)
        self.silence.setValue(float(cfg["silence_timeout"]))
        self.silence.setSuffix(" s")
        form.addRow("Send after silence", self.silence)

        self.opacity = self._slider(30, 100, int(cfg["overlay_opacity"] * 100))
        form.addRow("Overlay opacity", self.opacity)

        self.read = QCheckBox("Read replies aloud")
        self.read.setChecked(bool(cfg["read_responses"]))
        form.addRow("", self.read)

        self.app_fields = {}
        for key, app in cfg["apps"].items():
            launch = QLineEdit(app["launch"])
            browse = QPushButton("Browse")
            browse.clicked.connect(lambda _=False, f=launch: self._browse(f))
            row = QHBoxLayout()
            row.addWidget(launch, 1)
            row.addWidget(browse)
            form.addRow(f"{app['label']} launch path", row)
            copy = QLineEdit(app["copy_keys"])
            copy.setPlaceholderText("e.g. ctrl+shift+c")
            form.addRow(f"{app['label']} copy-reply shortcut", copy)
            self.app_fields[key] = (launch, copy)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    @staticmethod
    def _slider(lo, hi, value):
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setValue(value)
        return s

    def _browse(self, field):
        path, _ = QFileDialog.getOpenFileName(self, "Choose the app", "", "Programs (*.exe *.lnk);;All files (*)")
        if path:
            field.setText(path)

    def _apply(self, cfg):
        cfg["wake_phrase"] = self.wake.text().strip().lower() or "hey companion"
        cfg["mic_device"] = self.mic.currentData()
        cfg["mic_sensitivity"] = self.sens.value() / 100
        cfg["tts_voice_id"] = self.voice.currentData()
        cfg["tts_rate"] = self.rate.value()
        cfg["tts_volume"] = self.volume.value() / 100
        cfg["silence_timeout"] = self.silence.value()
        cfg["overlay_opacity"] = self.opacity.value() / 100
        cfg["read_responses"] = self.read.isChecked()
        for key, (launch, copy) in self.app_fields.items():
            cfg["apps"][key]["launch"] = launch.text().strip()
            cfg["apps"][key]["copy_keys"] = copy.text().strip().lower()

    def _test_voice(self):
        preview = dict(self.cfg)
        self._apply(preview)
        threading.Thread(target=tts.speak, args=(preview, "This is how I sound."), daemon=True).start()

    def _save(self):
        self._apply(self.cfg)
        config.save(self.cfg)
        self.saved.emit()
        self.accept()


class Tray:
    def __init__(self, cfg, engine, overlay):
        self.cfg, self.engine, self.overlay = cfg, engine, overlay
        self.tray = QSystemTrayIcon(make_icon(STATE_COLORS["off"]))
        self.tray.setToolTip("Project Companion")
        menu = QMenu()

        self.toggle = QAction("Listening enabled", menu, checkable=True)
        self.toggle.toggled.connect(engine.set_enabled)
        menu.addAction(self.toggle)
        menu.addSeparator()

        group = QActionGroup(menu)  # parented to the menu so it is not garbage-collected
        self.target_actions = {}
        for key, app in cfg["apps"].items():
            act = QAction(f"Send to {app['label']}", menu, checkable=True)
            act.setChecked(cfg["target"] == key)
            act.triggered.connect(lambda _=False, k=key: engine.set_target(k))
            group.addAction(act)
            menu.addAction(act)
            self.target_actions[key] = act
        menu.addSeparator()

        for key, app in cfg["apps"].items():
            act = QAction(f"Open {app['label']}", menu)
            act.triggered.connect(lambda _=False, k=key: self._open(k))
            menu.addAction(act)
        menu.addSeparator()

        stop = QAction("Stop speaking", menu)
        stop.triggered.connect(engine.stop_speaking)
        menu.addAction(stop)
        self.autostart = QAction("Start with Windows", menu, checkable=True)
        self.autostart.setChecked(startup.is_enabled())
        self.autostart.toggled.connect(self._set_autostart)
        menu.addAction(self.autostart)
        menu.addSeparator()

        settings = QAction("Settings...", menu)
        settings.triggered.connect(self._settings)
        menu.addAction(settings)
        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(QGuiApplication.quit)
        menu.addAction(quit_action)

        self.menu = menu
        self.tray.setContextMenu(menu)
        engine.target_changed.connect(lambda k: self.target_actions[k].setChecked(True))
        self.tray.show()

    def set_state(self, state):
        self.tray.setIcon(make_icon(STATE_COLORS[state]))

    def _open(self, key):
        threading.Thread(target=self._safe_open, args=(key,), daemon=True).start()

    def _safe_open(self, key):
        try:
            automation.activate(self.cfg["apps"][key])
        except Exception as exc:
            self.engine.error.emit(str(exc))

    def _set_autostart(self, on):
        try:
            startup.set_enabled(on)
        except Exception as exc:
            self.engine.error.emit(f"Could not change startup setting: {exc}")

    def _settings(self):
        dlg = SettingsDialog(self.cfg)
        dlg.saved.connect(self._on_saved)
        dlg.exec()

    def _on_saved(self):
        self.overlay.apply_config()
        self.overlay.set_state(self.engine.state)
        self.engine.request_reload()
