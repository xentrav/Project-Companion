"""Voice engine: offline wake word -> dictation -> send -> read reply aloud.

States
  off        microphone closed
  standby    microphone open, but ONLY the wake phrase is recognised; nothing else is
             transcribed, shown or stored
  listening  woken by the wake phrase; dictating
  busy       sending / waiting for the reply
  speaking   reading the reply (microphone ignored so it can't hear itself)
"""
import json
import queue
import re
import time

from PySide6.QtCore import QThread, Signal

import audio
import automation
import chunker
import commands
import config
import tts

SAMPLE_RATE = 16000
BLOCK = 4000  # 0.25 s of audio


def clean_for_speech(text, limit):
    text = re.sub(r"```.*?```", " Code block skipped. ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"https?://\S+", "link", text)
    text = re.sub(r"[*#_>|~]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


class VoiceEngine(QThread):
    state_changed = Signal(str)
    heard = Signal(str)
    said = Signal(str)
    error = Signal(str)
    target_changed = Signal(str)
    level = Signal(float)              # microphone level 0..1 (for the meter)
    exchange = Signal(str, str)        # (what you sent, the reply captured; '' if none) - kept in memory only

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.state = "off"
        self._enabled = False
        self._stop = False
        self._reload = True
        self._muted = False
        self._interrupt = False
        self._gate = audio.NoiseGate()
        self._q = queue.Queue(maxsize=60)
        self._buf = []
        self._last_partial = ""
        self._last_activity = 0.0
        self._last_reply = ""
        self._chunks = []              # the current reply, split into sentence-aligned chunks
        self._chunk_idx = 0            # how many chunks have been read so far
        self._want_more = False        # set by the UI's "Read more" button
        self._model = None
        self._model_path = None
        self._wake_rec = None
        self._full_rec = None

    # ---- public controls (called from the UI thread) ----
    def set_enabled(self, on):
        self._enabled = bool(on)

    def set_target(self, name):
        self.cfg["target"] = name
        self.target_changed.emit(name)

    def stop_speaking(self):
        self._interrupt = True

    def read_more(self):
        """Ask the engine thread to read the next part of the current reply (from the UI button)."""
        self._want_more = True

    def request_reload(self):
        self._reload = True

    def stop(self):
        self._stop = True
        self._enabled = False
        self._interrupt = True
        if not self.wait(5000):
            self.terminate()
            self.wait(1000)

    # ---- internals ----
    def _set_state(self, state):
        if state != self.state:
            self.state = state
            self.state_changed.emit(state)

    def _fail(self, message):
        """Fatal problem: report it, switch off, and make sure the UI shows 'off' (and unticks the toggle)."""
        self.error.emit(message)
        self._enabled = False
        self.state = "off"
        self.state_changed.emit("off")

    def _drain(self):
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass

    def _prep(self, block):
        """Mic boost for every block; the noise filter only in standby (wake-word detection).
        While dictating, audio is never gated, so quiet words and word endings are not cut off."""
        block = audio.apply_gain(block, float(self.cfg.get("mic_gain", 1.0)))
        self.level.emit(min(1.0, audio.rms(block) / 4000.0))
        if self.state == "standby":
            threshold = (1.0 - float(self.cfg.get("mic_sensitivity", 0.75))) * 400.0
            block = self._gate.process(block, threshold)
        return block

    def _open_stream(self):
        import sounddevice as sd

        def callback(indata, frames, time_info, status):
            if self._muted:
                return
            try:
                self._q.put_nowait(bytes(indata))
            except queue.Full:
                pass

        stream = sd.RawInputStream(
            samplerate=SAMPLE_RATE, blocksize=BLOCK, dtype="int16", channels=1,
            device=self.cfg.get("mic_device"), callback=callback,
        )
        stream.start()
        return stream

    def _build_recognizers(self):
        path = config.resolve_model(self.cfg["model_path"])
        if not path.exists():
            raise FileNotFoundError(
                f"Speech model not found at {path}. Run Install.bat, or see README.md to download it."
            )
        from vosk import Model, KaldiRecognizer
        if self._model is None or self._model_path != path:
            self._model = Model(str(path))
            self._model_path = path
        wake = self.cfg["wake_phrase"].lower().strip()
        self._wake_rec = KaldiRecognizer(self._model, SAMPLE_RATE, json.dumps([wake, "[unk]"]))
        self._full_rec = KaldiRecognizer(self._model, SAMPLE_RATE)
        try:  # wait longer before a pause ends a phrase (not available in every Vosk version)
            import vosk
            self._full_rec.SetEndpointerMode(vosk.EndpointerMode.LONG)
            self._full_rec.SetEndpointerDelays(5.0, float(self.cfg.get("endpoint_delay", 1.2)), 30.0)
        except Exception:
            pass

    def _enter_standby(self):
        self._buf = []
        if self._wake_rec:
            self._wake_rec.Reset()
        self._gate.reset()
        self._drain()
        self._set_state("standby")
        self.heard.emit("")

    def _enter_listening(self):
        self._full_rec.Reset()
        self._buf = []
        self._last_partial = ""
        self._last_activity = time.time()
        self._drain()
        self._set_state("listening")
        self.heard.emit("Listening... say \"send it\" when done")

    # ---- main loop ----
    def run(self):
        try:
            import vosk
            vosk.SetLogLevel(-1)
        except Exception as exc:
            self.error.emit(f"Vosk is not installed: {exc}")
            return
        stream = None
        while not self._stop:
            if self._reload:
                self._reload = False
                if stream:
                    stream.close()
                    stream = None
                self._wake_rec = self._full_rec = None
            if not self._enabled:
                if stream:
                    stream.close()
                    stream = None
                self._set_state("off")
                self.msleep(100)
                continue
            if self._wake_rec is None:
                try:
                    self._build_recognizers()
                except Exception as exc:
                    self._fail(str(exc))
                    continue
            if stream is None:
                try:
                    stream = self._open_stream()
                except Exception as exc:
                    self._fail(f"Could not open the microphone: {exc}")
                    continue
                self._enter_standby()
            if self._want_more and self.state in ("standby", "listening"):
                self._want_more = False
                self._read_next()
                self._enter_listening()
                continue
            try:
                block = self._q.get(timeout=0.2)
            except queue.Empty:
                block = None
            if self.state == "standby" and block is not None:
                self._standby_step(self._prep(block))
            elif self.state == "listening":
                self._listen_step(self._prep(block) if block is not None else None)
        if stream:
            stream.close()

    def _standby_step(self, block):
        """Only a FINAL recognition result containing the complete wake phrase wakes the app.
        Partial results are ignored on purpose, so half a word or the first syllables never trigger it."""
        rec = self._wake_rec
        if rec.AcceptWaveform(block):
            text = json.loads(rec.Result()).get("text", "")
            if commands.contains_wake(text, self.cfg["wake_phrase"]):
                self._enter_listening()

    def _listen_step(self, block):
        now = time.time()
        if block is not None:
            rec = self._full_rec
            if rec.AcceptWaveform(block):
                text = json.loads(rec.Result()).get("text", "").strip()
                self._last_partial = ""
                if text:
                    self._on_text(text)
                    if self.state != "listening":
                        return
            else:
                partial = json.loads(rec.PartialResult()).get("partial", "")
                if partial and partial != self._last_partial:
                    self._last_partial = partial
                    self._last_activity = now
                    self.heard.emit(" ".join(self._buf + [partial]))
        if self._buf and now - self._last_activity > float(self.cfg["silence_timeout"]):
            self._dispatch_message()
        elif not self._buf and now - self._last_activity > float(self.cfg["listen_timeout"]):
            self._enter_standby()

    # ---- voice commands and sending ----
    def _on_text(self, text):
        self._last_activity = time.time()
        kind, value = commands.parse(
            text, bool(self._buf), self.cfg.get("sleep_phrases", []), self.cfg.get("shutdown_phrases", []),
            self.cfg.get("send_phrases", []), self.cfg.get("cancel_phrases", []),
        )
        if kind == "shutdown":
            self._buf = []
            self.said.emit("Shutting down.")
            self._enabled = False   # the main loop closes the microphone and switches to Off
            return
        if kind == "cancel":
            self._buf = []
            self.heard.emit("")
            self.said.emit("Message cancelled.")
            return
        if kind == "send":
            if value:
                self._on_text(value)
            if self._enabled and self._buf:
                self._dispatch_message()
            return
        if kind == "open":
            self._open_app(value)
            return
        if kind == "read":
            self._read_last()
            return
        if kind == "more":
            self._read_next()
            self._enter_listening()
            return
        if kind == "ask":
            self.set_target(value[0])
            value = value[1]
            if not value:
                return
        self._buf.append(value)
        self.heard.emit(" ".join(self._buf))

    def _app(self):
        return self.cfg["apps"][self.cfg["target"]]

    def _open_app(self, name):
        self.set_target(name)
        self._set_state("busy")
        self.said.emit(f"Opening {self._app()['label']}")
        try:
            automation.activate(self._app())
        except Exception as exc:
            self.error.emit(str(exc))
        self._enter_listening()

    def _dispatch_message(self):
        text = " ".join(self._buf).strip()
        self._buf = []
        if not text:
            return
        if self.cfg.get("tidy_text", True):
            text = commands.tidy(text)
        app = self._app()
        self._interrupt = False   # a stale "stop speaking" must not cancel this reply
        self.heard.emit(text)
        self._set_state("busy")
        self.said.emit(f"Sending to {app['label']}...")
        reply = ""
        label = app["label"]
        abort = lambda: self._stop or not self._enabled or self._interrupt  # noqa: E731
        shortcut = bool((app.get("copy_keys") or "").strip())
        use_window = bool(self.cfg.get("uia_fallback", True))
        snapshot = {}
        try:
            refocus = bool(self.cfg.get("refocus_for_reply", True))
            before = (automation.grab_response(app, refocus) or "") if shortcut else ""
            automation.send_message(
                app, text,
                before_submit=(lambda: snapshot.update(
                    lines=automation.read_window_lines(app), copy_count=automation.count_copy_buttons(app)
                )) if use_window else None,
            )
            self.said.emit(f"Waiting for {label}...")
            if shortcut:
                reply = automation.wait_for_response(app, self.cfg, before, abort)
            if not reply and use_window and not abort() and (
                    snapshot.get("lines") is not None or snapshot.get("copy_count") is not None):
                self.said.emit(f"Reading {label}'s reply from the window...")
                reply = automation.wait_for_response_window(app, self.cfg, snapshot, text, abort)
            if not reply and not abort():
                self.said.emit("No reply captured. Check the copy-reply shortcut in Settings.")
        except Exception as exc:
            self.error.emit(str(exc))
        self._last_reply = reply or self._last_reply
        self.exchange.emit(text, reply or "")
        if reply and self.cfg.get("read_responses", True):
            self._speak_reply(reply)
        self._enter_listening()  # short follow-up window, then standby on its own

    def _read_last(self):
        """'Read that again': repeat the chunk that was read last."""
        if self._chunks:
            self._chunk_idx = max(0, self._chunk_idx - 1)
            self._read_next()
        else:
            self.said.emit("I don't have a reply to read yet.")
        self._enter_listening()

    def _speak_reply(self, reply):
        """Read the first part of a reply, then wait for 'read more' instead of reading a very long answer."""
        self._chunks = chunker.speech_chunks(reply, int(self.cfg.get("read_chunk_chars", 700)))
        self._chunk_idx = 0
        self._read_next()

    def _read_next(self):
        if not self._chunks:
            self.said.emit("I don't have a reply to read yet.")
            return
        if self._chunk_idx >= len(self._chunks):
            self.said.emit("That is the end of the reply.")
            return
        chunk = self._chunks[self._chunk_idx]
        self._chunk_idx += 1
        if self._chunk_idx < len(self._chunks):
            chunk += ' There is more. Say "read more" to continue.'
        self._speak_clean(chunk)

    def _speak(self, text):
        self._speak_clean(clean_for_speech(text, 20000))

    def _speak_clean(self, spoken):
        """Speak text that is already clean. The microphone is muted meanwhile so it cannot hear itself."""
        if not spoken:
            return
        self._interrupt = False
        self._set_state("speaking")
        self.said.emit(spoken)
        self._muted = True
        try:
            tts.speak(self.cfg, spoken, lambda: self._stop or not self._enabled or self._interrupt)
        except Exception as exc:
            self.error.emit(f"Speech failed: {exc}")
        finally:
            self._muted = False
            self._drain()
