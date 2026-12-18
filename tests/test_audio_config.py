import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audio  # noqa: E402
import config  # noqa: E402


def block(level, n=4000):
    return (np.ones(n, dtype=np.int16) * level).tobytes()


class NoiseGateTests(unittest.TestCase):
    def test_quiet_audio_is_silenced_after_hold(self):
        g = audio.NoiseGate(hold_blocks=2)
        self.assertEqual(g.process(block(1000), 300), block(1000))      # loud passes
        self.assertEqual(g.process(block(50), 300), block(50))          # hold: word ending kept
        self.assertEqual(g.process(block(50), 300), block(50))
        self.assertEqual(g.process(block(50), 300), bytes(8000))        # then silenced

    def test_zero_threshold_passes_everything(self):
        self.assertEqual(audio.NoiseGate().process(block(5), 0), block(5))


class GainTests(unittest.TestCase):
    def test_gain_boosts_and_clips(self):
        self.assertEqual(np.frombuffer(audio.apply_gain(block(1000), 2.0), dtype=np.int16)[0], 2000)
        self.assertEqual(np.frombuffer(audio.apply_gain(block(30000), 4.0), dtype=np.int16)[0], 32767)

    def test_gain_one_is_untouched(self):
        b = block(123)
        self.assertIs(audio.apply_gain(b, 1.0), b)


class ConfigTests(unittest.TestCase):
    def _load_with(self, saved):
        with tempfile.TemporaryDirectory() as d:
            old = config.CONFIG_FILE
            config.CONFIG_FILE = Path(d) / "config.json"
            config.CONFIG_FILE.write_text(json.dumps(saved))
            try:
                return config.load()
            finally:
                config.CONFIG_FILE = old

    def test_old_config_is_migrated_once(self):
        cfg = self._load_with({"model_path": "models/vosk-model-small-en-us-0.15", "silence_timeout": 1.6})
        self.assertEqual(cfg["model_path"], "auto")
        self.assertEqual(cfg["silence_timeout"], 3.0)
        self.assertEqual(cfg["config_version"], config.CONFIG_VERSION)

    def test_user_choices_are_kept_after_migration(self):
        cfg = self._load_with({"config_version": 3, "model_path": "models/vosk-model-small-en-us-0.15", "silence_timeout": 1.6})
        self.assertEqual(cfg["model_path"], "models/vosk-model-small-en-us-0.15")
        self.assertEqual(cfg["silence_timeout"], 1.6)

    def test_claude_copy_shortcut_filled_in_for_old_configs(self):
        cfg = self._load_with({"config_version": 3, "apps": {"claude": {"copy_keys": ""}}})
        self.assertEqual(cfg["apps"]["claude"]["copy_keys"], "ctrl+shift+c")
        self.assertEqual(cfg["config_version"], config.CONFIG_VERSION)

    def test_users_own_claude_shortcut_is_kept(self):
        cfg = self._load_with({"config_version": 4, "apps": {"claude": {"copy_keys": "ctrl+alt+c"}}})
        self.assertEqual(cfg["apps"]["claude"]["copy_keys"], "ctrl+alt+c")

    def test_defaults_when_no_file(self):
        with tempfile.TemporaryDirectory() as d:
            old = config.CONFIG_FILE
            config.CONFIG_FILE = Path(d) / "missing.json"
            try:
                cfg = config.load()
            finally:
                config.CONFIG_FILE = old
        self.assertEqual(cfg["model_path"], "auto")
        self.assertIn("send it", cfg["send_phrases"])

    def test_auto_model_prefers_the_most_accurate_installed(self):
        with tempfile.TemporaryDirectory() as d:
            old = config.BASE_DIR
            config.BASE_DIR = Path(d)
            try:
                (Path(d) / "models" / "vosk-model-small-en-us-0.15").mkdir(parents=True)
                self.assertEqual(config.resolve_model("auto").name, "vosk-model-small-en-us-0.15")
                (Path(d) / "models" / "vosk-model-en-us-0.22-lgraph").mkdir()
                self.assertEqual(config.resolve_model("auto").name, "vosk-model-en-us-0.22-lgraph")
                self.assertEqual(config.resolve_model("models/x").name, "x")
                self.assertEqual(sorted(config.list_models()),
                                 ["vosk-model-en-us-0.22-lgraph", "vosk-model-small-en-us-0.15"])
            finally:
                config.BASE_DIR = old


if __name__ == "__main__":
    unittest.main()
