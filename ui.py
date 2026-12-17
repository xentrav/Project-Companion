"""Overlay window, settings dialog and system-tray icon."""
import math
import threading

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QMessageBox, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSlider, QSystemTrayIcon, QVBoxLayout, QWidget,
)

import automation
import branding
import config
import startup
import tts

STATE_COLORS = {
    "off": "#6b7280", "standby": "#3b82f6", "listening": "#22c55e",
    "busy": "#f59e0b", "speaking": "#a855f7",
}


class Badge(QWidget):
    """The logo with a coloured state ring around it (pulses while listening / speaking)."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(36, 36)
        self._color = QColor(STATE_COLORS["off"])
        self._pulse = False
        self._ring_alpha = 255
        self._phase = 0.0
        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(50)

    def set_state(self, color, pulse, ring_alpha=255):
        self._color = QColor(color)
        self._pulse = pulse
        self._ring_alpha = ring_alpha
        self.update()

    def _tick(self):
        if self._pulse:
            self._phase = (self._phase + 0.2) % (2 * math.pi)
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        ring = QColor(self._color)
        ring.setAlpha(int(165 + 90 * math.sin(self._phase)) if self._pulse else self._ring_alpha)
        p.setPen(QPen(ring, 2.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(center, 16, 16)
        branding.draw_logo(p, QRectF(center.x() - 12, center.y() - 12, 24, 24))


class Overlay(QWidget):
    """Small always-on-top status window (top-right). Clickable Stop/Start button, but never takes keyboard focus."""

    power_clicked = Signal()

    def __init__(self, cfg):
        flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.cfg = cfg
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(240, 102)   # 20% smaller than the first version (300 x 128)

        self.badge = Badge()
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#f3f4f6;")
        self.status.setFont(QFont("Segoe UI", 8, QFont.DemiBold))
        self.power = QPushButton("Start")
        self.power.setFocusPolicy(Qt.NoFocus)
        self.power.setCursor(Qt.PointingHandCursor)
        self.power.setFixedSize(44, 20)
        self.power.clicked.connect(self.power_clicked)
        self.heard = self._line()
        self.said = self._line()

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.badge)
        top.addWidget(self.status, 1)
        top.addWidget(self.power)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(2)
        layout.addLayout(top)
        layout.addWidget(self.heard)
        layout.addWidget(self.said)
        self.apply_config()
        self.set_powered(False)
        self.set_state("off")

    def _line(self):
        label = QLabel()
        label.setWordWrap(True)
        label.setFixedHeight(24)
        label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        font = QFont("Segoe UI")
        font.setPointSizeF(6.5)
        label.setFont(font)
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
        p.drawRoundedRect(self.rect(), 12, 12)

    def set_powered(self, on):
        """Button shows Stop while the companion is on, Start while it is off."""
        self.power.setText("Stop" if on else "Start")
        hover = "#ef4444" if on else "#22c55e"
        self.power.setStyleSheet(
            "QPushButton{background:#374151;color:#f9fafb;border:none;border-radius:10px;font-size:8pt;}"
            f"QPushButton:hover{{background:{hover};}}"
        )

    def set_state(self, state):
        wake = self.cfg.get("wake_phrase", "hey companion")
        text = {
            "off": "Off", "standby": f"Say \"{wake}\"", "listening": "Listening",
            "busy": "Working...", "speaking": "Speaking",
        }[state]
        self.status.setText(text)
        self.badge.set_state(STATE_COLORS[state], state in ("listening", "speaking"),
                             ring_alpha=130 if state == "standby" else 255)
        if state == "off":
            self.heard.setText("")
            self.said.setText("")

    def set_heard(self, text):
        self.heard.setText(("Heard: " + text[-70:]) if text else "")

    def set_said(self, text):
        self.said.setText(("Saying: " + text[:70]) if text else "")


class SettingsDialog(QDialog):
    saved = Signal()
    test_result = Signal(str, str)

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Project Companion - Settings")
        self.setMinimumWidth(460)
        form = QFormLayout()

        self.setWindowIcon(branding.logo_icon())
        self.wake = QLineEdit(cfg["wake_phrase"])
        form.addRow("Wake phrase", self.wake)
        self.shutdown = QLineEdit(", ".join(cfg.get("shutdown_phrases", ["shut down"])))
        self.shutdown.setToolTip("Say the wake phrase, then one of these (comma-separated) to switch fully off.")
        form.addRow("Shut-down phrase(s)", self.shutdown)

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
        self.sens.setToolTip("Noise filter used only while waiting for the wake phrase. It is never applied while dictating.")
        form.addRow("Wake-word noise filter", self.sens)
        self.gain = self._slider(100, 400, int(cfg.get("mic_gain", 1.0) * 100))
        self.gain.setToolTip("Boosts a quiet microphone (100% = no boost). Helps recognition accuracy.")
        form.addRow("Mic boost", self.gain)

        self.model = QComboBox()
        self.model.addItem("Automatic (best installed)", "auto")
        for name in config.list_models():
            self.model.addItem(name, f"models/{name}")
        idx = self.model.findData(cfg.get("model_path", "auto"))
        if idx < 0:
            self.model.addItem(str(cfg["model_path"]), cfg["model_path"])
            idx = self.model.count() - 1
        self.model.setCurrentIndex(idx)
        form.addRow("Speech model", self.model)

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
        self.silence.setRange(0.8, 10.0)
        self.silence.setSingleStep(0.2)
        self.silence.setValue(float(cfg["silence_timeout"]))
        self.silence.setSuffix(" s")
        self.silence.setToolTip("Fallback only: your message is also sent when you say one of the send phrases.")
        form.addRow("Send after silence", self.silence)
        self.send = QLineEdit(", ".join(cfg.get("send_phrases", ["send it"])))
        self.send.setToolTip("Say one of these (comma-separated) when your message is finished.")
        form.addRow("Send phrase(s)", self.send)

        self.opacity = self._slider(30, 100, int(cfg["overlay_opacity"] * 100))
        form.addRow("Overlay opacity", self.opacity)

        self.read = QCheckBox("Read replies aloud")
        self.read.setChecked(bool(cfg["read_responses"]))
        form.addRow("", self.read)

        self.uia = QCheckBox("If the copy shortcut captures nothing, read the reply from the app window (experimental)")
        self.uia.setChecked(bool(cfg.get("uia_fallback", True)))
        form.addRow("", self.uia)
        self.refocus = QCheckBox("Bring the app to the front to copy its reply (only after 3 s without keyboard/mouse use)")
        self.refocus.setChecked(bool(cfg.get("refocus_for_reply", True)))
        form.addRow("", self.refocus)

        self.tray_first = QCheckBox("Open Claude/ChatGPT from the system tray first, then fall back to launch/search")
        self.tray_first.setChecked(all(a.get("tray_first", True) for a in cfg["apps"].values()))
        form.addRow("", self.tray_first)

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
            test = QPushButton("Test")
            test.setToolTip("Opens the app, presses this shortcut and shows what was copied. Open a chat that already has a reply first.")
            test.clicked.connect(lambda _=False, k=key, f=copy: self._test_copy(k, f))
            crow = QHBoxLayout()
            crow.addWidget(copy, 1)
            crow.addWidget(test)
            form.addRow(f"{app['label']} copy-reply shortcut", crow)
            self.app_fields[key] = (launch, copy)

        self.test_result.connect(lambda title, msg: QMessageBox.information(self, title, msg))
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
        cfg["mic_gain"] = self.gain.value() / 100
        cfg["model_path"] = self.model.currentData()
        cfg["send_phrases"] = [p.strip().lower() for p in self.send.text().split(",") if p.strip()] or ["send it"]
        cfg["config_version"] = 4
        cfg["tts_voice_id"] = self.voice.currentData()
        cfg["tts_rate"] = self.rate.value()
        cfg["tts_volume"] = self.volume.value() / 100
        cfg["silence_timeout"] = self.silence.value()
        cfg["overlay_opacity"] = self.opacity.value() / 100
        cfg["read_responses"] = self.read.isChecked()
        cfg["uia_fallback"] = self.uia.isChecked()
        cfg["refocus_for_reply"] = self.refocus.isChecked()
        cfg["shutdown_phrases"] = [p.strip().lower() for p in self.shutdown.text().split(",") if p.strip()] or ["shut down"]
        for app in cfg["apps"].values():
            app["tray_first"] = self.tray_first.isChecked()
        for key, (launch, copy) in self.app_fields.items():
            cfg["apps"][key]["launch"] = launch.text().strip()
            cfg["apps"][key]["copy_keys"] = copy.text().strip().lower()

    def _test_copy(self, key, field):
        app = dict(self.cfg["apps"][key])
        app["copy_keys"] = field.text().strip().lower()
        label = app["label"]

        def work():
            self.test_result.emit(f"{label} copy test", automation.diagnose_copy(app))

        threading.Thread(target=work, daemon=True).start()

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
        self.tray = QSystemTrayIcon(branding.logo_icon(STATE_COLORS["off"]))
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
        self.tray.setIcon(branding.logo_icon(STATE_COLORS[state]))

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
