"""Main window: a sidebar-and-cards dashboard (in the spirit of MSI Center / the NVIDIA app).

Pages: Home (power, live status, quick actions, recent activity), Voice & Microphone, Speech Output,
Apps & Replies, Security, General. Settings pages apply with an "Apply changes" bar; the Home controls
take effect immediately. Nothing typed or spoken is written to disk (recent activity lives in memory).
"""
import os
import threading
import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractButton, QAbstractSpinBox, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton, QScrollArea,
    QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

import automation
import branding
import config
import startup
import tts
import verify
from theme import QSS
from version import VERSION
from widgets import Card, LabeledSlider, MicMeter, PowerButton, Switch, row

STATE_COLORS = {
    "off": "#6b7280", "standby": "#3b82f6", "listening": "#22c55e",
    "busy": "#f59e0b", "speaking": "#a855f7",
}
STATE_NAMES = {"off": "Off", "standby": "Standby", "listening": "Listening", "busy": "Working", "speaking": "Speaking"}


def _title(text, sub=None):
    box = QVBoxLayout()
    box.setSpacing(2)
    t = QLabel(text)
    t.setObjectName("PageTitle")
    box.addWidget(t)
    if sub:
        s = QLabel(sub)
        s.setObjectName("PageSub")
        box.addWidget(s)
    return box


def _muted(text, wrap=True):
    label = QLabel(text)
    label.setObjectName("Muted")
    label.setWordWrap(wrap)
    return label


def _chip(text, kind=""):
    label = QLabel(text)
    label.setObjectName({"good": "ChipGood", "bad": "ChipBad", "warn": "ChipWarn"}.get(kind, "Chip"))
    return label


def _set_chip(label, text, kind=""):
    label.setText(text)
    label.setObjectName({"good": "ChipGood", "bad": "ChipBad", "warn": "ChipWarn"}.get(kind, "Chip"))
    label.style().unpolish(label)
    label.style().polish(label)


# --------------------------------------------------------------------------- Home
class HomePage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        cfg = win.cfg
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(16)
        v.addLayout(_title("Home", "Talk to Claude or ChatGPT hands-free. Everything stays on this PC."))

        hero = Card()
        h = QHBoxLayout()
        h.setSpacing(24)
        self.power = PowerButton(150)
        self.power.clicked.connect(win.power_clicked)
        h.addWidget(self.power, 0, Qt.AlignVCenter)
        info = QVBoxLayout()
        info.setSpacing(4)
        self.status = QLabel("Off")
        self.status.setObjectName("Big")
        self.sub = _muted("")
        info.addWidget(self.status)
        info.addWidget(self.sub)
        info.addSpacing(8)
        info.addWidget(_muted("Microphone level"))
        self.meter = MicMeter()
        info.addWidget(self.meter)
        info.addSpacing(6)
        info.addWidget(_muted("Heard"))
        self.heard = QLabel("")
        self.heard.setObjectName("Live")
        self.heard.setWordWrap(True)
        self.heard.setMinimumHeight(24)
        info.addWidget(self.heard)
        info.addWidget(_muted("Saying"))
        self.said = QLabel("")
        self.said.setObjectName("Live")
        self.said.setWordWrap(True)
        self.said.setMinimumHeight(24)
        info.addWidget(self.said)
        h.addLayout(info, 1)
        hero.body.addLayout(h)
        v.addWidget(hero)

        cards = QHBoxLayout()
        cards.setSpacing(16)

        target = Card("Send messages to")
        seg = QHBoxLayout()
        self.seg_group = QButtonGroup(self)
        self.seg_buttons = {}
        for key, app in cfg["apps"].items():
            b = QPushButton(app["label"])
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setChecked(cfg["target"] == key)
            b.clicked.connect(lambda _=False, k=key: win.set_target(k))
            self.seg_group.addButton(b)
            self.seg_buttons[key] = b
            seg.addWidget(b)
        seg.addStretch(1)
        target.body.addLayout(seg)
        cards.addWidget(target, 1)

        reading = Card("Read replies aloud")
        rr = QHBoxLayout()
        self.read_switch = Switch(bool(cfg.get("read_responses", True)))
        self.read_switch.toggled.connect(win.set_read_replies)
        self.read_label = _muted("On" if self.read_switch.isChecked() else "Off")
        self.read_switch.toggled.connect(lambda on: self.read_label.setText("On" if on else "Off"))
        rr.addWidget(self.read_switch)
        rr.addWidget(self.read_label, 1)
        reading.body.addLayout(rr)
        cards.addWidget(reading, 1)

        quick = Card("Quick actions")
        qa = QGridLayout()
        qa.setSpacing(8)
        for i, (key, app) in enumerate(cfg["apps"].items()):
            b = QPushButton(f"Open {app['label']}")
            b.clicked.connect(lambda _=False, k=key: win.open_app(k))
            qa.addWidget(b, 0, i)
        stop = QPushButton("Stop speaking")
        stop.clicked.connect(win.engine.stop_speaking)
        qa.addWidget(stop, 1, 0)
        more = QPushButton("Read more")
        more.setToolTip("Continue reading the current reply")
        more.clicked.connect(win.engine.read_more)
        qa.addWidget(more, 1, 1)
        self.read_more_btn = more
        quick.body.addLayout(qa)
        cards.addWidget(quick, 2)
        v.addLayout(cards)

        activity = Card("Recent activity")
        top = QHBoxLayout()
        top.addWidget(_muted("Kept in memory only and cleared when you quit."), 1)
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: self.list.clear())
        top.addWidget(clear)
        activity.body.addLayout(top)
        self.list = QListWidget()
        self.list.setMinimumHeight(110)
        activity.body.addWidget(self.list)
        v.addWidget(activity, 1)
        self.refresh()

    def refresh(self):
        self.on_state(self.win.engine.state)

    def on_state(self, state):
        wake = self.win.cfg.get("wake_phrase", "hey companion")
        self.power.set_state(STATE_COLORS[state], state in ("listening", "speaking"))
        self.status.setText(STATE_NAMES[state])
        self.sub.setText({
            "off": "Press the power button to start listening for your wake phrase.",
            "standby": f"Say \u201c{wake}\u201d to wake me.",
            "listening": "Speak your message, then say \u201csend it\u201d.",
            "busy": "Sending and waiting for the reply\u2026",
            "speaking": "Reading the reply aloud.",
        }[state])
        if state == "off":
            self.heard.setText("")
            self.said.setText("")

    def on_exchange(self, sent, reply):
        stamp = time.strftime("%H:%M")
        shown = (reply[:140] + "\u2026") if len(reply) > 140 else (reply or "(not captured)")
        text = f"{stamp}   You: {sent}\n          Reply: {shown}"
        self.list.insertItem(0, QListWidgetItem(text))
        while self.list.count() > 30:
            self.list.takeItem(self.list.count() - 1)

    def on_target(self, key):
        if key in self.seg_buttons:
            self.seg_buttons[key].setChecked(True)


# --------------------------------------------------------------------------- settings pages
class FormPage(QWidget):
    """Scrollable settings page with an 'Apply changes' bar."""

    def __init__(self, win, title, sub):
        super().__init__()
        self.win = win
        self._loading = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        head = QWidget()
        hv = QVBoxLayout(head)
        hv.setContentsMargins(28, 24, 28, 6)
        hv.addLayout(_title(title, sub))
        outer.addWidget(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(28, 10, 28, 20)
        self.body.setSpacing(16)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        self.footer = QFrame()
        self.footer.setObjectName("Footer")
        fl = QHBoxLayout(self.footer)
        fl.setContentsMargins(28, 12, 28, 12)
        self.note = _muted("")
        fl.addWidget(self.note, 1)
        self.discard = QPushButton("Discard")
        self.discard.clicked.connect(self._discard)
        self.apply_btn = QPushButton("Apply changes")
        self.apply_btn.setObjectName("Primary")
        self.apply_btn.clicked.connect(self._apply)
        fl.addWidget(self.discard)
        fl.addWidget(self.apply_btn)
        outer.addWidget(self.footer)
        self.build()
        self.watch_all()
        self.reload()

    # subclasses implement build(), load(), apply(cfg)
    def build(self):
        raise NotImplementedError

    def load(self):
        raise NotImplementedError

    def apply(self, cfg):
        raise NotImplementedError

    def watchables(self):
        return []

    def watch_all(self):
        for w in self.watchables():
            if isinstance(w, QLineEdit):
                w.textEdited.connect(self.mark)
            elif isinstance(w, QComboBox):
                w.activated.connect(self.mark)
            elif isinstance(w, QAbstractSpinBox):
                w.valueChanged.connect(self.mark)
            elif isinstance(w, LabeledSlider):
                w.slider.valueChanged.connect(self.mark)
            elif isinstance(w, QAbstractButton):
                w.toggled.connect(self.mark)

    def mark(self, *_):
        if self._loading:
            return
        self.apply_btn.setEnabled(True)
        self.discard.setEnabled(True)
        self.note.setText("You have unsaved changes.")

    def clean(self):
        self.apply_btn.setEnabled(False)
        self.discard.setEnabled(False)
        self.note.setText("")

    def reload(self):
        self._loading = True
        try:
            self.load()
        finally:
            self._loading = False
        self.clean()

    def _discard(self):
        self.reload()

    def _apply(self):
        self.apply(self.win.cfg)
        self.win.cfg["config_version"] = config.CONFIG_VERSION
        config.save(self.win.cfg)
        self.clean()
        self.win.applied.emit()


def _phrases(text, default):
    return [p.strip().lower() for p in text.split(",") if p.strip()] or default


class VoicePage(FormPage):
    def __init__(self, win):
        super().__init__(win, "Voice & Microphone", "Wake phrase, commands, microphone and speech recognition.")

    def build(self):
        phrases = Card("Phrases", "Say the wake phrase first, then speak. Separate several phrases with commas.")
        self.wake = QLineEdit()
        self.shutdown = QLineEdit()
        self.send = QLineEdit()
        self.cancel = QLineEdit()
        phrases.body.addLayout(row("Wake phrase", self.wake, "Wakes the companion"))
        phrases.body.addLayout(row("Send phrase(s)", self.send, "Sends your message"))
        phrases.body.addLayout(row("Cancel phrase(s)", self.cancel, "Discards your message"))
        phrases.body.addLayout(row("Shut-down phrase(s)", self.shutdown, "Turns everything off"))
        self.body.addWidget(phrases)

        mic = Card("Microphone")
        self.mic = QComboBox()
        self.mic.addItem("System default", None)
        try:
            import sounddevice as sd
            for i, dev in enumerate(sd.query_devices()):
                if dev["max_input_channels"] > 0:
                    self.mic.addItem(dev["name"], i)
        except Exception:
            pass
        self.gain = LabeledSlider(100, 400, 100, "{}%")
        self.gate = LabeledSlider(0, 100, 75, "{}%")
        mic.body.addLayout(row("Input device", self.mic))
        mic.body.addLayout(row("Mic boost", self.gain, "For quiet microphones"))
        mic.body.addLayout(row("Wake-word noise filter", self.gate, "Only while waiting for the wake phrase"))
        self.live_meter = MicMeter()
        mic.body.addLayout(row("Live level", self.live_meter, "Turn listening on to see it"))
        self.body.addWidget(mic)

        rec = Card("Recognition")
        self.model = QComboBox()
        self.silence_spin = QSpinBox()
        self.silence_spin.setRange(1, 10)
        self.silence_spin.setSuffix(" s")
        rec.body.addLayout(row("Speech model", self.model, "Larger models are more accurate"))
        rec.body.addLayout(row("Send after silence", self.silence_spin, "Fallback if you never say the send phrase"))
        self.model_note = _muted("")
        rec.body.addWidget(self.model_note)
        self.body.addWidget(rec)
        self.body.addStretch(1)

    def watchables(self):
        return [self.wake, self.shutdown, self.send, self.cancel, self.mic, self.gain, self.gate,
                self.model, self.silence_spin]

    def load(self):
        c = self.win.cfg
        self.wake.setText(c["wake_phrase"])
        self.shutdown.setText(", ".join(c.get("shutdown_phrases", ["shut down"])))
        self.send.setText(", ".join(c.get("send_phrases", ["send it"])))
        self.cancel.setText(", ".join(c.get("cancel_phrases", ["cancel that"])))
        self.mic.setCurrentIndex(max(self.mic.findData(c.get("mic_device")), 0))
        self.gain.setValue(int(c.get("mic_gain", 1.0) * 100))
        self.gate.setValue(int(c.get("mic_sensitivity", 0.75) * 100))
        self.silence_spin.setValue(int(round(float(c.get("silence_timeout", 3.0)))))
        self.model.clear()
        self.model.addItem("Automatic (best installed)", "auto")
        for name in config.list_models():
            self.model.addItem(name, f"models/{name}")
        idx = self.model.findData(c.get("model_path", "auto"))
        if idx < 0:
            self.model.addItem(str(c["model_path"]), c["model_path"])
            idx = self.model.count() - 1
        self.model.setCurrentIndex(idx)
        installed = config.list_models()
        self.model_note.setText(
            "Installed: " + (", ".join(installed) if installed else "none found. Run Install.bat.")
            + "  \u00b7  Currently used: " + config.resolve_model(c.get("model_path", "auto")).name)

    def apply(self, cfg):
        cfg["wake_phrase"] = self.wake.text().strip().lower() or "hey companion"
        cfg["shutdown_phrases"] = _phrases(self.shutdown.text(), ["shut down"])
        cfg["send_phrases"] = _phrases(self.send.text(), ["send it"])
        cfg["cancel_phrases"] = _phrases(self.cancel.text(), ["cancel that"])
        cfg["mic_device"] = self.mic.currentData()
        cfg["mic_gain"] = self.gain.value() / 100
        cfg["mic_sensitivity"] = self.gate.value() / 100
        cfg["silence_timeout"] = float(self.silence_spin.value())
        cfg["model_path"] = self.model.currentData()


class SpeechPage(FormPage):
    def __init__(self, win):
        super().__init__(win, "Speech Output", "How replies sound when they are read aloud.")

    def build(self):
        card = Card("Voice")
        self.voice = QComboBox()
        self.voice.addItem("System default", None)
        try:
            for vid, name in tts.list_voices():
                self.voice.addItem(name, vid)
        except Exception:
            pass
        self.rate = LabeledSlider(80, 300, 175, "{} wpm")
        self.volume = LabeledSlider(0, 100, 100, "{}%")
        self.test = QPushButton("Test voice")
        self.test.clicked.connect(self._test)
        card.body.addLayout(row("Voice", self.voice))
        card.body.addLayout(row("Speaking speed", self.rate))
        card.body.addLayout(row("Volume", self.volume))
        tl = QHBoxLayout()
        tl.addWidget(self.test)
        tl.addStretch(1)
        card.body.addLayout(tl)
        self.body.addWidget(card)

        reading = Card("Replies")
        self.read = Switch()
        self.chunk = QSpinBox()
        self.chunk.setRange(200, 3000)
        self.chunk.setSingleStep(100)
        self.chunk.setSuffix(" characters")
        reading.body.addLayout(row("Read replies aloud", self.read))
        reading.body.addLayout(row("Read this much at a time", self.chunk,
                                   "Long replies are read in parts. Say \u201cread more\u201d to continue."))
        self.body.addWidget(reading)
        self.body.addStretch(1)

    def watchables(self):
        return [self.voice, self.rate, self.volume, self.read, self.chunk]

    def load(self):
        c = self.win.cfg
        self.voice.setCurrentIndex(max(self.voice.findData(c.get("tts_voice_id")), 0))
        self.rate.setValue(int(c["tts_rate"]))
        self.volume.setValue(int(c["tts_volume"] * 100))
        self.read.setChecked(bool(c.get("read_responses", True)))
        self.chunk.setValue(int(c.get("read_chunk_chars", 700)))

    def apply(self, cfg):
        cfg["tts_voice_id"] = self.voice.currentData()
        cfg["tts_rate"] = self.rate.value()
        cfg["tts_volume"] = self.volume.value() / 100
        cfg["read_responses"] = self.read.isChecked()
        cfg["read_chunk_chars"] = self.chunk.value()
        self.win.home.read_switch.blockSignals(True)
        self.win.home.read_switch.setChecked(cfg["read_responses"])
        self.win.home.read_switch.blockSignals(False)

    def _test(self):
        preview = dict(self.win.cfg)
        self.apply(preview)
        threading.Thread(target=tts.speak, args=(preview, "This is how I sound."), daemon=True).start()


class AppsPage(FormPage):
    def __init__(self, win):
        super().__init__(win, "Apps & Replies", "How Claude and ChatGPT are opened, and how their replies are captured.")

    def build(self):
        self.fields = {}
        for key, app in self.win.cfg["apps"].items():
            card = Card(app["label"])
            launch = QLineEdit()
            launch.setPlaceholderText("Optional: path to the app (blank = use the tray, then search)")
            browse = QPushButton("Browse")
            browse.clicked.connect(lambda _=False, f=launch: self._browse(f))
            lrow = QHBoxLayout()
            lrow.addWidget(launch, 1)
            lrow.addWidget(browse)
            copy = QLineEdit()
            copy.setPlaceholderText("e.g. ctrl+shift+c")
            test = QPushButton("Test")
            test.setToolTip("Opens the app and presses this shortcut. Open a chat that already has a reply first.")
            test.clicked.connect(lambda _=False, k=key, f=copy: self._test_copy(k, f))
            crow = QHBoxLayout()
            crow.addWidget(copy, 1)
            crow.addWidget(test)
            tray_first = Switch()
            open_btn = QPushButton(f"Open {app['label']} now")
            open_btn.clicked.connect(lambda _=False, k=key: self.win.open_app(k))
            card.body.addLayout(row("Launch path", lrow))
            card.body.addLayout(row("Copy-reply shortcut", crow, "Copies the latest reply"))
            card.body.addLayout(row("Open from tray first", tray_first, "Then launch / search"))
            ob = QHBoxLayout()
            ob.addWidget(open_btn)
            ob.addStretch(1)
            card.body.addLayout(ob)
            self.body.addWidget(card)
            self.fields[key] = (launch, copy, tray_first)

        capture = Card("Reply capture", "If the shortcut captures nothing, these fallbacks read the reply from the app window.")
        self.uia = Switch()
        self.refocus = Switch()
        capture.body.addLayout(row("Read from the window", self.uia, "Copy button, then text after your message"))
        capture.body.addLayout(row("Bring app to the front", self.refocus, "Only after 3 s without keyboard or mouse use"))
        self.body.addWidget(capture)
        self.body.addStretch(1)

    def watchables(self):
        out = [self.uia, self.refocus]
        for launch, copy, tray_first in self.fields.values():
            out += [launch, copy, tray_first]
        return out

    def load(self):
        c = self.win.cfg
        for key, (launch, copy, tray_first) in self.fields.items():
            app = c["apps"][key]
            launch.setText(app["launch"])
            copy.setText(app["copy_keys"])
            tray_first.setChecked(bool(app.get("tray_first", True)))
        self.uia.setChecked(bool(c.get("uia_fallback", True)))
        self.refocus.setChecked(bool(c.get("refocus_for_reply", True)))

    def apply(self, cfg):
        for key, (launch, copy, tray_first) in self.fields.items():
            cfg["apps"][key]["launch"] = launch.text().strip()
            cfg["apps"][key]["copy_keys"] = copy.text().strip().lower()
            cfg["apps"][key]["tray_first"] = tray_first.isChecked()
        cfg["uia_fallback"] = self.uia.isChecked()
        cfg["refocus_for_reply"] = self.refocus.isChecked()

    def _browse(self, field):
        path, _ = QFileDialog.getOpenFileName(self, "Choose the app", "", "Programs (*.exe *.lnk);;All files (*)")
        if path:
            field.setText(path)
            self.mark()

    def _test_copy(self, key, field):
        app = dict(self.win.cfg["apps"][key])
        app["copy_keys"] = field.text().strip().lower()
        label = app["label"]
        threading.Thread(
            target=lambda: self.win.notify.emit(f"{label} copy test", automation.diagnose_copy(app)), daemon=True
        ).start()


class GeneralPage(FormPage):
    def __init__(self, win):
        super().__init__(win, "General", "Overlay, startup and about.")

    def build(self):
        card = Card("Appearance")
        self.show_overlay = Switch()
        self.opacity = LabeledSlider(30, 100, 90, "{}%")
        card.body.addLayout(row("Show the status overlay", self.show_overlay, "Small window at the top right"))
        card.body.addLayout(row("Overlay opacity", self.opacity))
        self.body.addWidget(card)

        sys_card = Card("System")
        self.autostart = Switch()
        sys_card.body.addLayout(row("Start with Windows", self.autostart, "Starts hidden in the system tray"))
        folder = QPushButton("Open settings folder")
        folder.clicked.connect(self._open_folder)
        setup = QPushButton("Run setup again")
        setup.clicked.connect(self.win.open_setup)
        fl = QHBoxLayout()
        fl.addWidget(setup)
        fl.addWidget(folder)
        fl.addStretch(1)
        sys_card.body.addLayout(fl)
        self.body.addWidget(sys_card)

        about = Card("About")
        about.body.addWidget(_muted(
            f"Project Companion {VERSION}\nA local, offline voice companion for the Claude and ChatGPT desktop apps.\n"
            f"Install folder: {os.path.dirname(os.path.abspath(__file__))}"))
        self.body.addWidget(about)
        self.body.addStretch(1)

    def watchables(self):
        return [self.show_overlay, self.opacity, self.autostart]

    def load(self):
        c = self.win.cfg
        self.show_overlay.setChecked(bool(c.get("overlay_visible", True)))
        self.opacity.setValue(int(c.get("overlay_opacity", 0.9) * 100))
        self.autostart.setChecked(startup.is_enabled())

    def apply(self, cfg):
        cfg["overlay_visible"] = self.show_overlay.isChecked()
        cfg["overlay_opacity"] = self.opacity.value() / 100
        try:
            if self.autostart.isChecked() != startup.is_enabled():
                startup.set_enabled(self.autostart.isChecked())
        except Exception as exc:
            self.win.notify.emit("Start with Windows", f"Could not change the startup setting: {exc}")

    def _open_folder(self):
        try:
            config.APP_DIR.mkdir(parents=True, exist_ok=True)
            os.startfile(str(config.APP_DIR))  # Windows only
        except Exception as exc:
            self.win.notify.emit("Settings folder", f"{config.APP_DIR}\n\n({exc})")


# --------------------------------------------------------------------------- security
class SecurityPage(QWidget):
    verified = Signal(dict)
    firewall_checked = Signal(object)

    def __init__(self, win):
        super().__init__()
        self.win = win
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        head = QWidget()
        hv = QVBoxLayout(head)
        hv.setContentsMargins(28, 24, 28, 6)
        hv.addLayout(_title("Security", "What this app can and cannot do with your voice and your network."))
        v.addWidget(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        body = QVBoxLayout(inner)
        body.setContentsMargins(28, 10, 28, 20)
        body.setSpacing(16)
        scroll.setWidget(inner)
        v.addWidget(scroll, 1)

        net = Card("Internet access")
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Blocked inside the app"), 1)
        r1.addWidget(_chip("Always on", "good"))
        net.body.addLayout(r1)
        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Windows Firewall block"), 1)
        self.fw_chip = _chip("Not checked")
        r2.addWidget(self.fw_chip)
        check = QPushButton("Check")
        check.clicked.connect(self.check_firewall)
        r2.addWidget(check)
        net.body.addLayout(r2)
        net.body.addWidget(_muted("The app refuses to connect to anything except this computer. The firewall rule (added by "
                                  "the installer) enforces the same thing from outside the app."))
        body.addWidget(net)

        priv = Card("Your voice stays on this PC")
        priv.body.addWidget(_muted(
            "\u2022 Speech recognition runs offline on this computer.\n"
            "\u2022 While on standby, only your wake phrase is recognised. Nothing else is transcribed or shown.\n"
            "\u2022 No audio and no transcripts are saved. Recent activity is kept in memory only.\n"
            "\u2022 Say the shut-down phrase, or press the power button, to close the microphone completely."))
        body.addWidget(priv)

        files = Card("App files", "Checks every file against SHA256SUMS.txt (the same check as Verify.bat).")
        fr = QHBoxLayout()
        self.verify_btn = QPushButton("Verify files now")
        self.verify_btn.setObjectName("Primary")
        self.verify_btn.clicked.connect(self.run_verify)
        fr.addWidget(self.verify_btn)
        self.verify_chip = _chip("Not checked")
        fr.addWidget(self.verify_chip)
        fr.addStretch(1)
        files.body.addLayout(fr)
        self.verify_detail = _muted("")
        self.verify_detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        files.body.addWidget(self.verify_detail)
        body.addWidget(files)
        body.addStretch(1)

        self.verified.connect(self._show_verify)
        self.firewall_checked.connect(self._show_firewall)

    def check_firewall(self):
        _set_chip(self.fw_chip, "Checking\u2026")
        threading.Thread(target=lambda: self.firewall_checked.emit(verify.firewall_rule_active()), daemon=True).start()

    def _show_firewall(self, state):
        if state is None:
            _set_chip(self.fw_chip, "Can't check here", "warn")
        elif state:
            _set_chip(self.fw_chip, "Active", "good")
        else:
            _set_chip(self.fw_chip, "Not found \u2013 run Install.bat to add it", "warn")

    def run_verify(self):
        self.verify_btn.setEnabled(False)
        _set_chip(self.verify_chip, "Checking\u2026")
        root = os.path.dirname(os.path.abspath(__file__))
        threading.Thread(target=lambda: self.verified.emit(verify.verify_manifest(root)), daemon=True).start()

    def _show_verify(self, result):
        self.verify_btn.setEnabled(True)
        if result["error"]:
            _set_chip(self.verify_chip, "Cannot verify", "warn")
            self.verify_detail.setText(result["error"])
            return
        lines = [f"Checked {result['count']} files.  Manifest SHA-256: {result['manifest_hash']}"]
        if result["ok"]:
            _set_chip(self.verify_chip, "All files match", "good")
        else:
            _set_chip(self.verify_chip, "Files do not match", "bad")
            lines += result["bad"]
        lines += result["extra"][:8]
        self.verify_detail.setText("\n".join(lines))


# --------------------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    applied = Signal()
    power_clicked = Signal()
    notify = Signal(str, str)
    closed_to_tray = Signal()

    NAV = [("home", "Home"), ("voice", "Voice & Microphone"), ("speech", "Speech Output"),
           ("apps", "Apps & Replies"), ("security", "Security"), ("general", "General")]

    def __init__(self, cfg, engine):
        super().__init__()
        self.cfg, self.engine = cfg, engine
        self._told_tray = False
        self.setWindowTitle("Project Companion")
        self.setWindowIcon(branding.logo_icon())
        self.setStyleSheet(QSS)
        self.resize(1020, 700)
        self.setMinimumSize(900, 600)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(224)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 14)
        sl.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(branding.logo_pixmap(36))
        brand.addWidget(logo)
        name = QLabel("Project\nCompanion")
        name.setObjectName("Brand")
        brand.addWidget(name, 1)
        sl.addLayout(brand)
        sl.addSpacing(18)

        self.stack = QStackedWidget()
        self.nav_group = QButtonGroup(self)
        self.nav_buttons = {}
        self.home = HomePage(self)
        self.voice_page = VoicePage(self)
        self.speech_page = SpeechPage(self)
        self.apps_page = AppsPage(self)
        self.security_page = SecurityPage(self)
        self.general_page = GeneralPage(self)
        pages = {"home": self.home, "voice": self.voice_page, "speech": self.speech_page,
                 "apps": self.apps_page, "security": self.security_page, "general": self.general_page}
        self.page_index = {}
        for i, (key, label) in enumerate(self.NAV):
            b = QPushButton(label.replace("&", "&&"))   # '&' would otherwise become a keyboard-shortcut marker
            b.setObjectName("NavButton")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.show_page(k))
            self.nav_group.addButton(b)
            self.nav_buttons[key] = b
            sl.addWidget(b)
            self.stack.addWidget(pages[key])
            self.page_index[key] = i
        sl.addStretch(1)
        self.pill = QLabel()
        self.pill.setTextFormat(Qt.RichText)
        sl.addWidget(self.pill)
        ver = QLabel(f"Version {VERSION}")
        ver.setObjectName("Version")
        sl.addWidget(ver)

        layout.addWidget(side)
        layout.addWidget(self.stack, 1)
        self.notify.connect(lambda title, msg: QMessageBox.information(self, title, msg))
        self.show_page("home")
        self.on_state(engine.state)

    # ----- navigation
    def show_page(self, key):
        self.stack.setCurrentIndex(self.page_index[key])
        self.nav_buttons[key].setChecked(True)

    # ----- actions
    def set_target(self, key):
        self.engine.set_target(key)
        config.save(self.cfg)

    def set_read_replies(self, on):
        self.cfg["read_responses"] = bool(on)
        config.save(self.cfg)
        self.speech_page.reload()

    def open_app(self, key):
        def work():
            try:
                automation.activate(self.cfg["apps"][key])
            except Exception as exc:
                self.engine.error.emit(str(exc))
        threading.Thread(target=work, daemon=True).start()

    def open_setup(self):
        from wizard import SetupWizard
        wizard = SetupWizard(self.cfg, self.engine, self)
        wizard.finished_setup.connect(lambda done: self._after_setup(wizard, done))
        wizard.exec()

    def _after_setup(self, wizard, completed):
        for page in (self.voice_page, self.speech_page, self.apps_page, self.general_page):
            page.reload()
        self.refresh_after_apply()
        if completed:
            self.applied.emit()
            if wizard.start_listening and self.engine.state == "off":
                self.power_clicked.emit()

    # ----- engine -> UI
    def on_state(self, state):
        color = STATE_COLORS[state]
        self.pill.setText(f'<span style="color:{color}; font-size:14pt;">\u25cf</span> '
                          f'<span style="color:#e5e7eb;">{STATE_NAMES[state]}</span>')
        self.home.on_state(state)

    def on_heard(self, text):
        self.home.heard.setText(text)

    def on_said(self, text):
        self.home.said.setText(text)

    def on_level(self, value):
        self.home.meter.set_level(value)
        self.voice_page.live_meter.set_level(value)

    def on_exchange(self, sent, reply):
        self.home.on_exchange(sent, reply)

    def on_target(self, key):
        self.home.on_target(key)

    def refresh_after_apply(self):
        self.home.refresh()
        self.home.read_switch.blockSignals(True)
        self.home.read_switch.setChecked(bool(self.cfg.get("read_responses", True)))
        self.home.read_switch.blockSignals(False)

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        if not self._told_tray:
            self._told_tray = True
            self.closed_to_tray.emit()

