"""Project Companion - local, offline voice companion for Claude / ChatGPT desktop."""
import sys

import netguard

netguard.install()  # must run before anything else can open a connection

from PySide6.QtWidgets import QApplication  # noqa: E402

import config  # noqa: E402
from engine import VoiceEngine  # noqa: E402
from ui import Overlay, Tray  # noqa: E402


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    cfg = config.load()

    overlay = Overlay(cfg)
    engine = VoiceEngine(cfg)
    tray = Tray(cfg, engine, overlay)

    def on_state(state):
        overlay.set_state(state)
        tray.set_state(state)
        if state == "off":
            tray.toggle.blockSignals(True)
            tray.toggle.setChecked(False)
            tray.toggle.blockSignals(False)

    engine.state_changed.connect(on_state)
    engine.heard.connect(overlay.set_heard)
    engine.said.connect(overlay.set_said)
    engine.error.connect(lambda msg: (overlay.set_said(msg), tray.tray.showMessage("Project Companion", msg)))

    overlay.show()
    engine.start()
    app.aboutToQuit.connect(engine.stop)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
