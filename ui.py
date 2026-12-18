"""Overlay window, settings dialog and system-tray icon."""
import math
import threading

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QPushButton, QSystemTrayIcon, QVBoxLayout, QWidget

import automation
import branding
import startup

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


class Tray:
    def __init__(self, cfg, engine, overlay, window):
        self.cfg, self.engine, self.overlay, self.window = cfg, engine, overlay, window
        self.tray = QSystemTrayIcon(branding.logo_icon(STATE_COLORS["off"]))
        self.tray.setToolTip("Project Companion")
        menu = QMenu()

        open_window = QAction("Open Project Companion", menu)
        open_window.triggered.connect(self.show_window)
        menu.addAction(open_window)
        menu.addSeparator()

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
        settings.triggered.connect(lambda: self.show_window("voice"))
        menu.addAction(settings)
        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(QGuiApplication.quit)
        menu.addAction(quit_action)

        self.menu = menu
        self.tray.setContextMenu(menu)
        engine.target_changed.connect(lambda k: self.target_actions[k].setChecked(True))
        self.tray.activated.connect(self._activated)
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

    def show_window(self, page="home"):
        if not isinstance(page, str):
            page = "home"
        self.window.show_page(page)
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()
