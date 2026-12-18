"""First-run setup wizard: welcome, microphone test, wake-phrase test, voice, apps, finish.

Nothing is recorded or saved: the microphone tests only show a live level and what was recognised, on screen.
"""
import json
import queue
import threading

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

import audio
import automation
import branding
import commands
import config
import startup
import tts
from theme import QSS
from widgets import LabeledSlider, MicMeter, Switch, row

SAMPLE_RATE = 16000


class MicProbe(QThread):
    """Opens the microphone only to show a level and, if a speech model is installed, what was recognised."""

    level = Signal(float)
    text = Signal(str, bool)        # (text, is_final)
    error = Signal(str)

    def __init__(self, device=None, gain=1.0, model_path=None, grammar=None):
        super().__init__()
        self.device, self.gain, self.model_path, self.grammar = device, gain, model_path, grammar
        self._stop = False
        self._rec = None

    def stop(self):
        self._stop = True
        if not self.wait(3000):
            self.terminate()
            self.wait(500)

    def process(self, block):
        block = audio.apply_gain(block, self.gain)
        self.level.emit(min(1.0, audio.rms(block) / 4000.0))
        if self._rec is None:
            return
        if self._rec.AcceptWaveform(block):
            said = json.loads(self._rec.Result()).get("text", "")
            if said:
                self.text.emit(said, True)
        else:
            part = json.loads(self._rec.PartialResult()).get("partial", "")
            if part:
                self.text.emit(part, False)

    def run(self):
        try:
            import sounddevice as sd
        except Exception as exc:
            self.error.emit(f"Audio is not available: {exc}")
            return
        if self.model_path is not None:
            if not self.model_path.exists():
                self.error.emit("No speech model found yet (run Install.bat). The level meter still works.")
            else:
                try:
                    from vosk import KaldiRecognizer, Model
                    model = Model(str(self.model_path))
                    self._rec = KaldiRecognizer(model, SAMPLE_RATE, json.dumps(self.grammar)) if self.grammar \
                        else KaldiRecognizer(model, SAMPLE_RATE)
                except Exception as exc:
                    self.error.emit(f"Speech recognition could not start: {exc}")
        blocks = queue.Queue(maxsize=40)

        def callback(indata, frames, time_info, status):
            try:
                blocks.put_nowait(bytes(indata))
            except queue.Full:
                pass

        try:
            with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=2000, dtype="int16", channels=1,
                                   device=self.device, callback=callback):
                while not self._stop:
                    try:
                        self.process(blocks.get(timeout=0.2))
                    except queue.Empty:
                        continue
        except Exception as exc:
            self.error.emit(f"Could not open the microphone: {exc}")


def _real_probe(device, gain, model_path, grammar):
    return MicProbe(device, gain, model_path, grammar)


def _label(text, name=None, wrap=True):
    lab = QLabel(text)
    lab.setWordWrap(wrap)
    if name:
        lab.setObjectName(name)
    return lab


class Step(QWidget):
    title = ""
    subtitle = ""

    def __init__(self, wizard):
        super().__init__()
        self.wizard = wizard
        self.cfg = wizard.cfg
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(12)
        self.build()
        self.layout_.addStretch(1)

    def build(self):
        pass

    def enter(self):
        pass

    def leave(self):
        pass

    def collect(self, cfg):
        pass


class WelcomeStep(Step):
    title = "Welcome"
    subtitle = "A two-minute setup. You can change everything later."

    def build(self):
        self.layout_.addWidget(_label(
            "Project Companion lets you talk to the Claude and ChatGPT desktop apps hands-free.\n\n"
            "\u2022 Say your wake phrase, speak your message, then say \u201csend it\u201d.\n"
            "\u2022 It types your message into the app, waits for the reply and reads it aloud.\n"
            "\u2022 Everything runs on this PC. Speech recognition is offline, the app itself never uses the "
            "internet, and no audio or transcripts are saved.", "Muted"))
        self.layout_.addWidget(_label("Next, we will test your microphone, your wake phrase and the voice.", "Muted"))


class MicStep(Step):
    title = "Microphone"
    subtitle = "Pick your microphone and say something. The bar should move."

    def build(self):
        self.device = QComboBox()
        self.device.addItem("System default", None)
        try:
            import sounddevice as sd
            for i, dev in enumerate(sd.query_devices()):
                if dev["max_input_channels"] > 0:
                    self.device.addItem(dev["name"], i)
        except Exception:
            pass
        self.device.setCurrentIndex(max(self.device.findData(self.cfg.get("mic_device")), 0))
        self.gain = LabeledSlider(100, 400, int(self.cfg.get("mic_gain", 1.0) * 100), "{}%")
        self.meter = MicMeter()
        self.heard = _label("", "Live")
        self.note = _label("", "Muted")
        self.layout_.addLayout(row("Microphone", self.device, label_width=120))
        self.layout_.addLayout(row("Boost", self.gain, "Raise it if the bar stays low", label_width=120))
        self.layout_.addLayout(row("Level", self.meter, label_width=120))
        self.layout_.addWidget(_label("What I hear:", "Muted"))
        self.layout_.addWidget(self.heard)
        self.layout_.addWidget(self.note)
        self.restart = QTimer(self)
        self.restart.setSingleShot(True)
        self.restart.timeout.connect(self.start_probe)
        self.device.activated.connect(lambda _=0: self.restart.start(300))
        self.gain.slider.valueChanged.connect(lambda _=0: self.restart.start(300))
        self.probe = None

    def start_probe(self):
        self.stop_probe()
        self.heard.setText("")
        self.note.setText("")
        self.probe = self.wizard.make_probe(self.device.currentData(), self.gain.value() / 100,
                                            config.resolve_model(self.cfg.get("model_path", "auto")), None)
        self.probe.level.connect(self.meter.set_level)
        self.probe.text.connect(lambda t, final: self.heard.setText(t))
        self.probe.error.connect(self.note.setText)
        self.probe.start()

    def stop_probe(self):
        if self.probe is not None:
            self.probe.stop()
            self.probe = None

    def enter(self):
        self.start_probe()

    def leave(self):
        self.stop_probe()

    def collect(self, cfg):
        cfg["mic_device"] = self.device.currentData()
        cfg["mic_gain"] = self.gain.value() / 100


class WakeStep(Step):
    title = "Wake phrase"
    subtitle = "Choose the phrase that wakes me, then say it to test."

    def build(self):
        self.phrase = QLineEdit(self.cfg.get("wake_phrase", "hey companion"))
        self.status = _label("Waiting for you to say it\u2026", "Chip", wrap=False)
        self.warn = _label("", "Muted")
        self.heard = _label("", "Muted")
        self.layout_.addLayout(row("Wake phrase", self.phrase, "Two or more words works best", label_width=120))
        self.layout_.addWidget(_label("Say your wake phrase now:", "Muted"))
        self.layout_.addWidget(self.status)
        self.layout_.addWidget(self.warn)
        self.layout_.addWidget(self.heard)
        self.restart = QTimer(self)
        self.restart.setSingleShot(True)
        self.restart.timeout.connect(self.start_probe)
        self.phrase.textEdited.connect(lambda _=None: self.restart.start(700))
        self.probe = None
        self.detected = False

    def current(self):
        return self.phrase.text().strip().lower()

    def _set_status(self, text, name):
        self.status.setText(text)
        self.status.setObjectName(name)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def start_probe(self):
        self.stop_probe()
        self.detected = False
        self._set_status("Waiting for you to say it\u2026", "Chip")
        wake = self.current()
        self.warn.setText("A single short word can be triggered by accident. Two or more words is safer."
                          if wake and len(wake.split()) < 2 else "")
        if not wake:
            return
        self.probe = self.wizard.make_probe(self.cfg.get("mic_device"), self.cfg.get("mic_gain", 1.0),
                                            config.resolve_model(self.cfg.get("model_path", "auto")), [wake, "[unk]"])
        self.probe.text.connect(self.on_text)
        self.probe.error.connect(self.heard.setText)
        self.probe.start()

    def on_text(self, text, final):
        if final and commands.contains_wake(text, self.current()):
            self.detected = True
            self._set_status("\u2713 Heard it! Your wake phrase works.", "ChipGood")
        elif final:
            shown = text.replace("[unk]", "\u2026")
            self.heard.setText(f"Heard: {shown}")

    def stop_probe(self):
        if self.probe is not None:
            self.probe.stop()
            self.probe = None

    def enter(self):
        self.start_probe()

    def leave(self):
        self.stop_probe()

    def collect(self, cfg):
        cfg["wake_phrase"] = self.current() or "hey companion"


class VoiceStep(Step):
    title = "Voice"
    subtitle = "How replies should sound when they are read aloud."

    def build(self):
        self.voice = QComboBox()
        self.voice.addItem("System default", None)
        try:
            for vid, name in tts.list_voices():
                self.voice.addItem(name, vid)
        except Exception:
            pass
        self.voice.setCurrentIndex(max(self.voice.findData(self.cfg.get("tts_voice_id")), 0))
        self.rate = LabeledSlider(80, 300, int(self.cfg.get("tts_rate", 175)), "{} wpm")
        self.volume = LabeledSlider(0, 100, int(self.cfg.get("tts_volume", 1.0) * 100), "{}%")
        self.read = Switch(bool(self.cfg.get("read_responses", True)))
        test = QPushButton("Test voice")
        test.clicked.connect(self.test)
        self.layout_.addLayout(row("Voice", self.voice, label_width=120))
        self.layout_.addLayout(row("Speed", self.rate, label_width=120))
        self.layout_.addLayout(row("Volume", self.volume, label_width=120))
        self.layout_.addLayout(row("Read replies aloud", self.read, label_width=120))
        box = QHBoxLayout()
        box.addWidget(test)
        box.addStretch(1)
        self.layout_.addLayout(box)

    def collect(self, cfg):
        cfg["tts_voice_id"] = self.voice.currentData()
        cfg["tts_rate"] = self.rate.value()
        cfg["tts_volume"] = self.volume.value() / 100
        cfg["read_responses"] = self.read.isChecked()

    def test(self):
        preview = dict(self.cfg)
        self.collect(preview)
        threading.Thread(target=tts.speak, args=(preview, "Hello! This is how I will sound."), daemon=True).start()


class AppsStep(Step):
    title = "Your apps"
    subtitle = "Check that Claude and ChatGPT can be found and that replies can be copied."

    def build(self):
        self.rows = {}
        for key, app in self.cfg["apps"].items():
            box = QFrame()
            box.setObjectName("Card")
            v = QVBoxLayout(box)
            v.setContentsMargins(14, 10, 14, 10)
            top = QHBoxLayout()
            top.addWidget(_label(app["label"], "CardTitle", wrap=False), 1)
            chip = _label("Not checked", "Chip", wrap=False)
            top.addWidget(chip)
            open_btn = QPushButton("Open")
            open_btn.clicked.connect(lambda _=False, k=key: self.wizard.open_app(k))
            top.addWidget(open_btn)
            v.addLayout(top)
            copy = QLineEdit(app.get("copy_keys", ""))
            test = QPushButton("Test copy shortcut")
            test.clicked.connect(lambda _=False, k=key, f=copy: self.wizard.test_copy(k, f))
            line = QHBoxLayout()
            line.addWidget(_label("Copy-reply shortcut", "Muted", wrap=False))
            line.addWidget(copy, 1)
            line.addWidget(test)
            v.addLayout(line)
            self.layout_.addWidget(box)
            self.rows[key] = (chip, copy)
        self.layout_.addWidget(_label(
            "To test the copy shortcut, open a chat that already has a reply first. You can skip this and use the "
            "Apps & Replies page later.", "Muted"))

    def enter(self):
        for key, (chip, _copy) in self.rows.items():
            found = bool(automation.find_windows(self.cfg["apps"][key]))
            chip.setText("Open" if found else "Not open")
            chip.setObjectName("ChipGood" if found else "Chip")
            chip.style().unpolish(chip)
            chip.style().polish(chip)

    def collect(self, cfg):
        for key, (_chip, copy) in self.rows.items():
            cfg["apps"][key]["copy_keys"] = copy.text().strip().lower()


class DoneStep(Step):
    title = "All set"
    subtitle = "Here is what will be saved."

    def build(self):
        self.summary = _label("", "Live")
        self.start_now = Switch(True)
        self.autostart = Switch(startup.is_enabled())
        self.layout_.addWidget(self.summary)
        self.layout_.addLayout(row("Start listening now", self.start_now, label_width=170))
        self.layout_.addLayout(row("Start with Windows", self.autostart, "Opens hidden in the tray", label_width=170))

    def enter(self):
        preview = json.loads(json.dumps(self.cfg))
        self.wizard.collect_into(preview)
        mic = "system default" if preview.get("mic_device") is None else f"device {preview['mic_device']}"
        self.summary.setText(
            f"Wake phrase: \u201c{preview['wake_phrase']}\u201d\n"
            f"Microphone: {mic}, boost {int(preview.get('mic_gain', 1.0) * 100)}%\n"
            f"Voice: {preview.get('tts_rate', 175)} wpm, volume {int(preview.get('tts_volume', 1.0) * 100)}%, "
            f"replies {'read aloud' if preview.get('read_responses', True) else 'not read'}\n"
            f"Send with: \u201c{(preview.get('send_phrases') or ['send it'])[0]}\u201d    "
            f"Shut down with: \u201c{(preview.get('shutdown_phrases') or ['shut down'])[0]}\u201d")


class SetupWizard(QDialog):
    finished_setup = Signal(bool)     # True = completed, False = skipped

    def __init__(self, cfg, engine=None, parent=None, probe_factory=_real_probe):
        super().__init__(parent)
        self.cfg, self.engine = cfg, engine
        self.make_probe = probe_factory
        self.start_listening = False
        self.completed = False
        self.setWindowTitle("Project Companion - Setup")
        self.setWindowIcon(branding.logo_icon())
        self.setStyleSheet(QSS)
        self.setMinimumSize(660, 560)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 18)
        outer.setSpacing(10)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(branding.logo_pixmap(40))
        head.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.title = QLabel()
        self.title.setObjectName("PageTitle")
        self.sub = QLabel()
        self.sub.setObjectName("PageSub")
        titles.addWidget(self.title)
        titles.addWidget(self.sub)
        head.addLayout(titles, 1)
        self.counter = QLabel()
        self.counter.setObjectName("Muted")
        head.addWidget(self.counter)
        outer.addLayout(head)

        self.stack = QStackedWidget()
        self.steps = [WelcomeStep(self), MicStep(self), WakeStep(self), VoiceStep(self), AppsStep(self), DoneStep(self)]
        for step in self.steps:
            self.stack.addWidget(step)
        outer.addWidget(self.stack, 1)

        foot = QHBoxLayout()
        self.skip = QPushButton("Skip setup")
        self.skip.clicked.connect(self.skip_setup)
        self.back = QPushButton("Back")
        self.back.clicked.connect(lambda: self.go(self.index - 1))
        self.next = QPushButton("Next")
        self.next.setObjectName("Primary")
        self.next.clicked.connect(self.on_next)
        foot.addWidget(self.skip)
        foot.addStretch(1)
        foot.addWidget(self.back)
        foot.addWidget(self.next)
        outer.addLayout(foot)

        self.copy_result.connect(lambda title, msg: QMessageBox.information(self, title, msg))
        self.index = -1
        self.go(0)

    # ----- navigation
    def go(self, index):
        index = max(0, min(index, len(self.steps) - 1))
        if 0 <= self.index < len(self.steps):
            self.steps[self.index].leave()
        self.index = index
        step = self.steps[index]
        self.stack.setCurrentIndex(index)
        self.title.setText(step.title)
        self.sub.setText(step.subtitle)
        self.counter.setText(f"Step {index + 1} of {len(self.steps)}")
        self.back.setEnabled(index > 0)
        self.next.setText("Finish" if index == len(self.steps) - 1 else "Next")
        step.enter()

    def on_next(self):
        if self.index == len(self.steps) - 1:
            self.finish()
        else:
            self.go(self.index + 1)

    # ----- helpers used by steps
    def open_app(self, key):
        def work():
            try:
                automation.activate(self.cfg["apps"][key])
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def test_copy(self, key, field):
        app = dict(self.cfg["apps"][key])
        app["copy_keys"] = field.text().strip().lower()
        label = app["label"]
        threading.Thread(target=lambda: self.copy_result.emit(f"{label} copy test", automation.diagnose_copy(app)),
                         daemon=True).start()

    copy_result = Signal(str, str)

    def collect_into(self, cfg):
        for step in self.steps:
            step.collect(cfg)

    # ----- finishing
    def finish(self):
        for step in self.steps:
            step.leave()
        self.collect_into(self.cfg)
        done = self.steps[-1]
        self.start_listening = done.start_now.isChecked()
        try:
            if done.autostart.isChecked() != startup.is_enabled():
                startup.set_enabled(done.autostart.isChecked())
        except Exception:
            pass
        self.cfg["first_run_done"] = True
        self.cfg["config_version"] = config.CONFIG_VERSION
        config.save(self.cfg)
        self.completed = True
        self.finished_setup.emit(True)
        self.accept()

    def skip_setup(self):
        for step in self.steps:
            step.leave()
        self.cfg["first_run_done"] = True
        config.save(self.cfg)
        self.finished_setup.emit(False)
        self.reject()

    def closeEvent(self, event):
        for step in self.steps:
            step.leave()
        if not self.completed and not self.cfg.get("first_run_done"):
            self.cfg["first_run_done"] = True      # closing the window counts as skipping; re-run from General
            config.save(self.cfg)
        super().closeEvent(event)

