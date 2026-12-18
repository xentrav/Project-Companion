"""State-machine tests for VoiceEngine using fake recognizers and mocked automation/TTS."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import automation  # noqa: E402
import config  # noqa: E402
import engine as engine_mod  # noqa: E402
import tts  # noqa: E402

_app = QApplication.instance() or QApplication([])


class FakeWake:
    """Final result contains the whole wake phrase."""

    def Reset(self):
        pass

    def AcceptWaveform(self, block):
        return True

    def Result(self):
        return json.dumps({"text": "hey companion"})

    def PartialResult(self):
        return json.dumps({"partial": ""})


class FakeWakePartialOnly:
    """Never finishes a result; only reports a partial that already looks like the phrase (the old bug)."""

    def Reset(self):
        pass

    def AcceptWaveform(self, block):
        return False

    def Result(self):
        return json.dumps({"text": ""})

    def PartialResult(self):
        return json.dumps({"partial": "hey companion"})


class FakeWakeIncomplete(FakeWakePartialOnly):
    def AcceptWaveform(self, block):
        return True

    def Result(self):
        return json.dumps({"text": "hey [unk]"})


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
        self._orig = (automation.grab_response, automation.send_message, automation.wait_for_response,
                      automation.read_window_lines, automation.count_copy_buttons, automation.wait_for_response_window, tts.speak)
        automation.grab_response = lambda app, refocus=False: ""
        automation.send_message = lambda app, text, before_submit=None: self.sent.append(text)
        automation.wait_for_response = lambda *a, **k: "Here is **a poem**. It has `two` lines."
        automation.read_window_lines = lambda app: None
        automation.count_copy_buttons = lambda app: None
        automation.wait_for_response_window = lambda *a, **k: ""
        tts.speak = lambda cfg, text, stop=None: self.spoken.append(text)

    def tearDown(self):
        (automation.grab_response, automation.send_message, automation.wait_for_response,
         automation.read_window_lines, automation.count_copy_buttons, automation.wait_for_response_window, tts.speak) = self._orig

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
        self.assertEqual(self.sent, ["Write a poem."])
        self.assertEqual(self.spoken, ["Here is a poem. It has two lines."])
        self.assertIn("speaking", self.states)
        self.assertEqual(e.state, "listening")        # short follow-up window
        e._last_activity -= 100
        e._listen_step(None)
        self.assertEqual(e.state, "standby")          # then back to standby on its own
        self.assertEqual(self.errors, [])

    def test_partial_result_never_wakes(self):
        e = self.e
        e._wake_rec = FakeWakePartialOnly()
        e._full_rec = FakeFull([])
        e._enter_standby()
        for _ in range(5):
            e._standby_step(b"\0" * 8000)
        self.assertEqual(e.state, "standby")

    def test_incomplete_phrase_never_wakes(self):
        e = self.e
        e._wake_rec = FakeWakeIncomplete()
        e._full_rec = FakeFull([])
        e._enter_standby()
        e._standby_step(b"\0" * 8000)
        self.assertEqual(e.state, "standby")

    def test_shutdown_phrase_turns_it_off(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["shut down"])
        e._enabled = True
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        self.assertFalse(e._enabled)
        self.assertEqual(self.sent, [])
        self.assertIn("Shutting down.", self.said)

    def test_shutdown_inside_a_sentence_is_dictation(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["how do i shut down windows"])
        e._enabled = True
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        self.assertTrue(e._enabled)
        self.assertEqual(e._buf, ["how do i shut down windows"])

    def test_sleep_phrase_turns_it_off(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["go to sleep"])
        e._enabled = True
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        self.assertFalse(e._enabled)
        self.assertEqual(self.sent, [])

    def test_message_waits_for_send_phrase_across_fragments(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["write a story", "about a robot", "send it"])
        e._enabled = True
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        e._listen_step(b"\0" * 8000)
        self.assertEqual(self.sent, [])                      # fragments alone are not sent
        e._last_activity -= 2.0                              # a 2 s pause is shorter than the 3 s default
        e._listen_step(None)
        self.assertEqual(self.sent, [])
        e._listen_step(b"\0" * 8000)                         # "send it"
        self.assertEqual(self.sent, ["Write a story about a robot."])

    def test_send_phrase_at_end_of_sentence(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["what is the capital of france send it"])
        e._enabled = True
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        self.assertEqual(self.sent, ["What is the capital of france?"])

    def test_cancel_clears_the_message(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["write a story", "never mind"])
        e._enabled = True
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        e._listen_step(b"\0" * 8000)
        self.assertEqual(e._buf, [])
        self.assertEqual(self.sent, [])

    def test_long_silence_still_sends_as_fallback(self):
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull(["hello there"])
        e._enabled = True
        e._enter_listening()
        e._listen_step(b"\0" * 8000)
        e._last_activity -= 4.0
        e._listen_step(None)
        self.assertEqual(self.sent, ["Hello there."])

    def test_no_copy_shortcut_still_sends(self):
        self.cfg["apps"]["chatgpt"]["copy_keys"] = ""
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull([])
        e._enter_listening()
        e._buf = ["hello"]
        e._dispatch_message()
        self.assertEqual(self.sent, ["Hello."])
        self.assertEqual(self.spoken, [])

    def test_no_reply_captured_is_reported_not_silent(self):
        automation.wait_for_response = lambda *a, **k: ""
        e = self.e
        e._enabled = True
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull([])
        e._enter_listening()
        e._buf = ["hello"]
        e._dispatch_message()
        self.assertEqual(self.spoken, [])
        self.assertTrue(any("No reply captured" in m for m in self.said))

    def test_window_text_fallback_is_used_when_shortcut_fails(self):
        automation.wait_for_response = lambda *a, **k: ""
        automation.send_message = lambda app, text, before_submit=None: (
            self.sent.append(text), before_submit and before_submit())
        automation.read_window_lines = lambda app: ["old line"]
        automation.wait_for_response_window = lambda *a, **k: "A reply read from the window."
        e = self.e
        e._enabled = True
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull([])
        e._enter_listening()
        e._buf = ["hello"]
        e._dispatch_message()
        self.assertEqual(self.spoken, ["A reply read from the window."])
        self.assertFalse(any("No reply captured" in m for m in self.said))

    def test_stale_stop_speaking_does_not_cancel_next_reply(self):
        e = self.e
        e._enabled = True
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull([])
        e.stop_speaking()
        e._enter_listening()
        e._buf = ["hello"]
        e._dispatch_message()
        self.assertEqual(len(self.spoken), 1)

    LONG = " ".join(f"Sentence number {i} of the reply." for i in range(1, 31))

    def _ready(self, chunk=150):
        self.cfg["read_chunk_chars"] = chunk
        e = self.e
        e._wake_rec = FakeWake()
        e._full_rec = FakeFull([])
        e._enabled = True
        e._enter_listening()
        return e

    def test_long_reply_reads_only_the_first_part_then_offers_more(self):
        automation.wait_for_response = lambda *a, **k: self.LONG
        e = self._ready()
        e._buf = ["tell me a lot"]
        e._dispatch_message()
        self.assertEqual(len(self.spoken), 1)
        self.assertTrue(self.spoken[0].startswith("Sentence number 1 of the reply."))
        self.assertIn('Say "read more" to continue.', self.spoken[0])
        self.assertNotIn("Sentence number 30", self.spoken[0])
        self.assertGreater(len(e._chunks), 3)
        self.assertEqual(e._chunk_idx, 1)

    def test_read_more_continues_and_the_last_part_has_no_more_cue(self):
        automation.wait_for_response = lambda *a, **k: self.LONG
        e = self._ready()
        e._buf = ["tell me a lot"]
        e._dispatch_message()
        total = len(e._chunks)
        for _ in range(total - 1):
            e._full_rec = FakeFull(["read more"])
            e._listen_step(b"\0" * 8000)
        self.assertEqual(len(self.spoken), total)
        self.assertNotIn("read more", self.spoken[-1])              # final part: no cue
        joined = " ".join(s.replace(' There is more. Say "read more" to continue.', "") for s in self.spoken)
        self.assertEqual(joined, self.LONG)                          # every sentence read exactly once, in order

    def test_read_more_at_the_end_says_so(self):
        automation.wait_for_response = lambda *a, **k: "Just one short reply."
        e = self._ready()
        e._buf = ["hi"]
        e._dispatch_message()
        e._full_rec = FakeFull(["read more"])
        e._listen_step(b"\0" * 8000)
        self.assertEqual(len(self.spoken), 1)
        self.assertIn("end of the reply", self.said[-1])

    def test_read_that_again_repeats_the_last_part(self):
        automation.wait_for_response = lambda *a, **k: self.LONG
        e = self._ready()
        e._buf = ["x"]
        e._dispatch_message()
        e._full_rec = FakeFull(["read more"])
        e._listen_step(b"\0" * 8000)
        e._full_rec = FakeFull(["read that again"])
        e._listen_step(b"\0" * 8000)
        self.assertEqual(len(self.spoken), 3)
        self.assertEqual(self.spoken[2], self.spoken[1])

    def test_a_new_reply_replaces_the_old_one(self):
        replies = iter([self.LONG, "A different short answer."])
        automation.wait_for_response = lambda *a, **k: next(replies)
        e = self._ready()
        e._buf = ["first"]
        e._dispatch_message()
        e._buf = ["second"]
        e._dispatch_message()
        self.assertEqual(e._chunks, ["A different short answer."])
        self.assertEqual(self.spoken[-1], "A different short answer.")

    def test_read_more_button_request_is_handled_by_the_engine_loop_flag(self):
        e = self._ready()
        e.read_more()
        self.assertTrue(e._want_more)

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
