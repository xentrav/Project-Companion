"""Project Companion - local, offline voice companion for Claude / ChatGPT desktop."""
import sys

import netguard

netguard.install()  # must run before anything else can open a connection

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import branding  # noqa: E402
import config  # noqa: E402
from engine import VoiceEngine  # noqa: E402
from mainwindow import MainWindow  # noqa: E402
from ui import Overlay, Tray  # noqa: E402


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(branding.logo_icon())
    cfg = config.load()

    overlay = Overlay(cfg)
    engine = VoiceEngine(cfg)
    window = MainWindow(cfg, engine)
    tray = Tray(cfg, engine, overlay, window)

    def on_state(state):
        overlay.set_state(state)
        tray.set_state(state)
        window.on_state(state)
        if state == "off":
            tray.toggle.blockSignals(True)
            tray.toggle.setChecked(False)
            tray.toggle.blockSignals(False)
            overlay.set_powered(False)

    def on_applied():
        overlay.apply_config()
        overlay.setVisible(bool(cfg.get("overlay_visible", True)))
        overlay.set_state(engine.state)
        window.refresh_after_apply()
        engine.request_reload()

    # one source of truth for on/off: the tray toggle (the overlay button and the window button flip it)
    tray.toggle.toggled.connect(overlay.set_powered)
    overlay.power_clicked.connect(lambda: tray.toggle.setChecked(not tray.toggle.isChecked()))
    window.power_clicked.connect(lambda: tray.toggle.setChecked(not tray.toggle.isChecked()))
    window.applied.connect(on_applied)
    window.closed_to_tray.connect(lambda: tray.tray.showMessage(
        "Project Companion", "Still running in the system tray. Right-click the icon to quit."))

    engine.state_changed.connect(on_state)
    engine.heard.connect(lambda t: (overlay.set_heard(t), window.on_heard(t)))
    engine.said.connect(lambda t: (overlay.set_said(t), window.on_said(t)))
    engine.level.connect(window.on_level)
    engine.exchange.connect(window.on_exchange)
    engine.target_changed.connect(window.on_target)

    def on_error(msg):
        overlay.set_said(msg)
        window.on_said(msg)
        tray.tray.showMessage("Project Companion", msg)

    engine.error.connect(on_error)

    overlay.setVisible(bool(cfg.get("overlay_visible", True)))
    engine.start()
    if "--tray" not in sys.argv:      # started by hand: show the window; "--tray" (autostart) stays hidden
        window.show()
        if not cfg.get("first_run_done"):
            QTimer.singleShot(400, window.open_setup)   # first start: walk through the setup wizard
    app.aboutToQuit.connect(engine.stop)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
