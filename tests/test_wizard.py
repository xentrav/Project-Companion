import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import audio  # noqa: E402
import config  # noqa: E402
import wizard  # noqa: E402

_app = QApplication.instance() or QApplication([])


class FakeProbe(QObject):
    level = Signal(float)
    text = Signal(str, bool)
    error = Signal(str)
    instances = []

    def __init__(self, device, gain, model_path, grammar):
        super().__init__()
        self.args = (device, gain, model_path, grammar)
        self.running = False
        FakeProbe.instances.append(self)

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


class WizardTests(unittest.TestCase):
    def setUp(self):
        FakeProbe.instances = []
        self.tmp = tempfile.TemporaryDirectory()
        self._saved = (config.CONFIG_FILE, config.APP_DIR)
        config.APP_DIR = Path(self.tmp.name)
        config.CONFIG_FILE = Path(self.tmp.name) / "config.json"
        self.cfg = config.load()
        self.w = wizard.SetupWizard(self.cfg, None, None, probe_factory=FakeProbe)

    def tearDown(self):
        self.w.steps[1].leave()
        config.CONFIG_FILE, config.APP_DIR = self._saved
        self.tmp.cleanup()

    def next_to(self, name):
        names = ["Welcome", "Microphone", "Wake phrase", "Voice", "Your apps", "All set"]
        while self.w.steps[self.w.index].title != name:
            self.w.on_next()
            self.assertLess(self.w.index, len(names))

    def test_fresh_config_needs_the_wizard_but_old_config_does_not(self):
        self.assertFalse(self.cfg["first_run_done"])
        config.CONFIG_FILE.write_text(json.dumps({"config_version": 4, "wake_phrase": "oblivion"}))
        self.assertTrue(config.load()["first_run_done"])

    def test_steps_in_order_and_buttons(self):
        self.assertEqual([s.title for s in self.w.steps],
                         ["Welcome", "Microphone", "Wake phrase", "Voice", "Your apps", "All set"])
        self.assertFalse(self.w.back.isEnabled())
        self.assertEqual(self.w.next.text(), "Next")
        self.next_to("All set")
        self.assertEqual(self.w.next.text(), "Finish")
        self.assertEqual(self.w.counter.text(), "Step 6 of 6")

    def test_microphone_probe_runs_only_on_the_microphone_step(self):
        self.assertEqual(FakeProbe.instances, [])
        self.w.on_next()                                   # -> Microphone
        probe = FakeProbe.instances[-1]
        self.assertTrue(probe.running)
        self.assertIsNone(probe.args[3])                   # plain recognition, no grammar
        self.w.on_next()                                   # -> Wake phrase: mic probe stopped, wake probe started
        self.assertFalse(probe.running)
        self.assertEqual(FakeProbe.instances[-1].args[3], ["hey companion", "[unk]"])
        self.w.on_next()                                   # -> Voice
        self.assertFalse(any(p.running for p in FakeProbe.instances))

    def test_level_and_heard_text_reach_the_screen(self):
        self.w.on_next()
        probe = FakeProbe.instances[-1]
        probe.level.emit(0.7)
        probe.text.emit("testing one two", False)
        self.assertGreater(self.w.steps[1].meter._v, 0.6)
        self.assertEqual(self.w.steps[1].heard.text(), "testing one two")
        probe.error.emit("No speech model found yet")
        self.assertIn("No speech model", self.w.steps[1].note.text())

    def test_wake_phrase_test_needs_the_whole_phrase(self):
        self.next_to("Wake phrase")
        probe = FakeProbe.instances[-1]
        step = self.w.steps[2]
        probe.text.emit("hey comp", False)                 # partial: ignored
        probe.text.emit("hey [unk]", True)                 # incomplete final: not detected
        self.assertFalse(step.detected)
        probe.text.emit("hey companion", True)
        self.assertTrue(step.detected)
        self.assertIn("Heard it", step.status.text())

    def test_changing_the_wake_phrase_restarts_the_test_with_the_new_phrase(self):
        self.next_to("Wake phrase")
        step = self.w.steps[2]
        step.phrase.setText("oblivion rises")
        step.start_probe()                                 # (normally fired by the 700 ms timer)
        self.assertEqual(FakeProbe.instances[-1].args[3], ["oblivion rises", "[unk]"])
        self.assertFalse(step.detected)

    def test_single_word_wake_phrase_gets_a_warning(self):
        self.next_to("Wake phrase")
        step = self.w.steps[2]
        step.phrase.setText("oblivion")
        step.start_probe()
        self.assertIn("accident", step.warn.text())

    def test_finish_saves_everything_and_marks_first_run_done(self):
        self.next_to("Microphone")
        self.w.steps[1].gain.setValue(250)
        self.next_to("Wake phrase")
        self.w.steps[2].phrase.setText("  Oblivion Rises ")
        self.next_to("Voice")
        self.w.steps[3].rate.setValue(210)
        self.w.steps[3].volume.setValue(55)
        self.w.steps[3].read.setChecked(False)
        self.next_to("Your apps")
        self.w.steps[4].rows["claude"][1].setText("CTRL+ALT+C")
        self.next_to("All set")
        self.assertIn("oblivion rises", self.w.steps[5].summary.text())
        self.w.steps[5].autostart.setChecked(False)
        done = []
        self.w.finished_setup.connect(done.append)
        self.w.on_next()                                   # Finish
        c = self.cfg
        self.assertEqual((c["wake_phrase"], c["mic_gain"], c["tts_rate"], c["tts_volume"], c["read_responses"]),
                         ("oblivion rises", 2.5, 210, 0.55, False))
        self.assertEqual(c["apps"]["claude"]["copy_keys"], "ctrl+alt+c")
        self.assertTrue(c["first_run_done"])
        self.assertTrue(self.w.start_listening)
        self.assertEqual(done, [True])
        saved = json.loads(config.CONFIG_FILE.read_text())
        self.assertTrue(saved["first_run_done"])
        self.assertEqual(saved["wake_phrase"], "oblivion rises")

    def test_skip_marks_done_without_changing_settings(self):
        done = []
        self.w.finished_setup.connect(done.append)
        self.w.steps[0].wizard.cfg["wake_phrase"] = "hey companion"
        self.w.skip.click()
        self.assertEqual(done, [False])
        self.assertTrue(self.cfg["first_run_done"])
        self.assertEqual(self.cfg["wake_phrase"], "hey companion")

    def test_closing_the_window_counts_as_skipping(self):
        self.w.close()
        self.assertTrue(self.cfg["first_run_done"])

    def test_back_returns_and_restarts_the_right_test(self):
        self.next_to("Wake phrase")
        self.w.back.click()
        self.assertEqual(self.w.steps[self.w.index].title, "Microphone")
        self.assertTrue(FakeProbe.instances[-1].running)


class MicProbeLogic(unittest.TestCase):
    class Rec:
        def __init__(self):
            self.final = False

        def AcceptWaveform(self, block):
            return self.final

        def Result(self):
            return json.dumps({"text": "hello world"})

        def PartialResult(self):
            return json.dumps({"partial": "hello"})

    def test_process_emits_level_partial_and_final_text(self):
        probe = wizard.MicProbe(gain=2.0)
        probe._rec = self.Rec()
        got, levels = [], []
        probe.text.connect(lambda t, f: got.append((t, f)))
        probe.level.connect(levels.append)
        block = (b"\x10\x00" * 2000)
        probe.process(block)
        probe._rec.final = True
        probe.process(block)
        self.assertEqual(got, [("hello", False), ("hello world", True)])
        self.assertEqual(len(levels), 2)
        self.assertGreater(levels[0], 0)

    def test_without_a_model_only_the_level_is_reported(self):
        probe = wizard.MicProbe()
        levels = []
        probe.level.connect(levels.append)
        probe.process(audio.apply_gain(b"\x00\x10" * 2000, 1.0))
        self.assertEqual(len(levels), 1)


if __name__ == "__main__":
    unittest.main()
