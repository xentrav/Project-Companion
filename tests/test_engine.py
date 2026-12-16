"""State-machine tests for VoiceEngine using fake recognizers and mocked automation/TTS."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QCoreApplication  # noqa: E402

import automation  # noqa: E402
import config  # noqa: E402
import engine as engine_mod  # noqa: E402
import tts  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


class FakeWake:
    def Reset(self):
        pass

    def AcceptWaveform(self, block):
        return False

    def PartialResult(self):
        return json.dumps({"partial": "hey companion"})


class FakeFull:
    def __init__(self, finals):
        self.finals = list(finals)

    def Reset(self):
        pass

    def AcceptWaveform(self, block):
        return bool(self.finals)

    def Result(self):
        return json.dumps({"text": self.finals.pop(0)})

    def PartialResult(self):
        return json.dumps({"partial": ""})


class EngineFlow(unittest.TestCase):
    def setUp(self):
        self.cfg = config.load()
        self.cfg["apps"]["chatgpt"]["copy_keys"] = "ctrl+shift+c"
        self.cfg["target"] = "chatgpt"
        self.e = engine_mod.VoiceEngine(self.cfg)
        self.states, self.errors, self.said = [], [], []
        self.e.state_changed.connect(self.states.append)
        self.e.error.connect(self.errors.append)
        self.e.said.connect(self.said.append)
        self.sent, self.spoken = [], []
        self._orig = (automation.grab_response, automation.send_message,
                      automation.wait_for_response, tts.speak)
        automation.grab_response = lambda app: ""
        automation.send_message = lambda app, text: self.sent.append(text)
        automation.wait_for_response = lambda *a, **k: "Here is **a poem**. It has `two` lines."
        tts.speak = lambda cfg, text, stop=None: self.spoken.append(text)

    def tearDown(self):
        (automation.grab_response, automation.send_message,
         automation.wait_for_response, tts.speak) = self._orig

    def test_full_flow(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["write a poem"])
        e._enter_standby()
        self.assertEqual(e.state, "standby")
        e._standby_step(b"\0" * 8000)                 # wake phrase heard
        self.assertEqual(e.state, "listening")
        e._listen_step(b"\0" * 8000)                  # dictation final result
        self.assertEqual(e._buf, ["write a poem"])
        e._last_activity -= 10                        # simulate silence
        e._listen_step(None)                          # -> dispatch
        self.assertEqual(self.sent, ["Write a poem"])
        self.assertEqual(self.spoken, ["Here is a poem. It has two lines."])
        self.assertIn("speaking", self.states)
        self.assertEqual(e.state, "listening")        # short follow-up window
        e._last_activity -= 100
        e._listen_step(None)
        self.assertEqual(e.state, "standby")          # then back to standby on its own
        self.assertEqual(self.errors, [])

    def test_sleep_phrase_returns_to_standby(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["go to sleep"])
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        self.assertEqual(e.state, "standby")
        self.assertEqual(self.sent, [])

    def test_no_copy_shortcut_still_sends(self):
        self.cfg["apps"]["chatgpt"]["copy_keys"] = ""
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull([])
        e._enter_listening()
        e._buf = ["hello"]
        e._dispatch_message()
        self.assertEqual(self.sent, ["Hello"])
        self.assertEqual(self.spoken, [])

    def test_fail_reports_off(self):
        self.e._fail("boom")
        self.assertEqual(self.errors, ["boom"])
        self.assertEqual(self.states[-1], "off")
        self.assertFalse(self.e._enabled)

    def test_missing_model_is_reported(self):
        self.cfg["model_path"] = "models/does-not-exist"
        with self.assertRaises(FileNotFoundError):
            self.e._build_recognizers()


class SpeechCleaning(unittest.TestCase):
    def test_clean(self):
        out = engine_mod.clean_for_speech("Hi ```x=1``` see https://a.b `c` **d**", 100)
        self.assertEqual(out, "Hi Code block skipped. see link c d")

    def test_limit(self):
        self.assertEqual(len(engine_mod.clean_for_speech("a" * 500, 50)), 50)


if __name__ == "__main__":
    unittest.main()
