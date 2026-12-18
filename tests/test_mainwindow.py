import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication  # noqa: E402

import config  # noqa: E402
from engine import VoiceEngine  # noqa: E402
from mainwindow import MainWindow  # noqa: E402
from ui import Overlay, Tray  # noqa: E402

_app = QApplication.instance() or QApplication([])


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._cfg_file = config.CONFIG_FILE
        self._app_dir = config.APP_DIR
        config.APP_DIR = Path(self.tmp.name)
        config.CONFIG_FILE = Path(self.tmp.name) / "config.json"
        self.cfg = config.load()
        self.engine = VoiceEngine(self.cfg)
        self.win = MainWindow(self.cfg, self.engine)

    def tearDown(self):
        config.CONFIG_FILE, config.APP_DIR = self._cfg_file, self._app_dir
        self.tmp.cleanup()

    # ---- navigation and layout
    def test_all_pages_exist_and_navigation_works(self):
        keys = [k for k, _ in MainWindow.NAV]
        self.assertEqual(keys, ["home", "voice", "speech", "apps", "security", "general"])
        for i, key in enumerate(keys):
            self.win.nav_buttons[key].click()
            self.assertEqual(self.win.stack.currentIndex(), i)
            self.assertTrue(self.win.nav_buttons[key].isChecked())

    def test_ampersand_in_nav_label_is_shown_not_swallowed(self):
        self.assertEqual(self.win.nav_buttons["voice"].text(), "Voice && Microphone")   # '&&' renders as '&'

    # ---- home
    def test_power_button_emits(self):
        hits = []
        self.win.power_clicked.connect(lambda: hits.append(1))
        self.win.home.power.click()
        self.assertEqual(hits, [1])

    def test_state_updates_status_and_sidebar(self):
        for state, word in (("off", "Off"), ("standby", "Standby"), ("listening", "Listening"),
                            ("busy", "Working"), ("speaking", "Speaking")):
            self.win.on_state(state)
            self.assertEqual(self.win.home.status.text(), word)
            self.assertIn(word, self.win.pill.text())

    def test_standby_text_shows_the_wake_phrase(self):
        self.cfg["wake_phrase"] = "oblivion"
        self.win.on_state("standby")
        self.assertIn("oblivion", self.win.home.sub.text())

    def test_live_text_clears_when_turned_off(self):
        self.win.on_heard("hello")
        self.win.on_said("hi")
        self.assertEqual(self.win.home.heard.text(), "hello")
        self.win.on_state("off")
        self.assertEqual((self.win.home.heard.text(), self.win.home.said.text()), ("", ""))

    def test_activity_list_is_newest_first_capped_and_clearable(self):
        for i in range(40):
            self.win.on_exchange(f"message {i}", f"reply {i}")
        lst = self.win.home.list
        self.assertEqual(lst.count(), 30)
        self.assertIn("message 39", lst.item(0).text())
        lst.clear()
        self.assertEqual(lst.count(), 0)

    def test_missing_reply_is_labelled(self):
        self.win.on_exchange("hello", "")
        self.assertIn("(not captured)", self.win.home.list.item(0).text())

    def test_target_buttons_switch_the_app(self):
        self.win.home.seg_buttons["chatgpt"].click()
        self.assertEqual(self.cfg["target"], "chatgpt")
        self.engine.set_target("claude")
        self.win.on_target("claude")
        self.assertTrue(self.win.home.seg_buttons["claude"].isChecked())

    def test_read_replies_switch_saves(self):
        self.win.home.read_switch.click()
        self.assertFalse(self.cfg["read_responses"])
        self.assertIn('"read_responses": false', config.CONFIG_FILE.read_text())

    def test_mic_level_reaches_both_meters(self):
        self.win.on_level(0.8)
        self.assertGreater(self.win.home.meter._v, 0.7)
        self.assertGreater(self.win.voice_page.live_meter._v, 0.7)

    # ---- settings pages: apply / discard
    def test_apply_bar_starts_disabled_and_enables_on_change(self):
        page = self.win.voice_page
        self.assertFalse(page.apply_btn.isEnabled())
        page.wake.setText("oblivion")
        page.mark()
        self.assertTrue(page.apply_btn.isEnabled())
        self.assertIn("unsaved", page.note.text())

    def test_apply_writes_config_saves_file_and_signals(self):
        page = self.win.voice_page
        got = []
        self.win.applied.connect(lambda: got.append(1))
        page.wake.setText("  Oblivion ")
        page.send.setText("send now, go")
        page.gain.setValue(250)
        page.mark()
        page.apply_btn.click()
        self.assertEqual(self.cfg["wake_phrase"], "oblivion")
        self.assertEqual(self.cfg["send_phrases"], ["send now", "go"])
        self.assertEqual(self.cfg["mic_gain"], 2.5)
        self.assertEqual(got, [1])
        self.assertFalse(page.apply_btn.isEnabled())
        self.assertIn("oblivion", config.CONFIG_FILE.read_text())

    def test_discard_restores_saved_values(self):
        page = self.win.voice_page
        page.wake.setText("something else")
        page.mark()
        page.discard.click()
        self.assertEqual(page.wake.text(), "hey companion")
        self.assertFalse(page.apply_btn.isEnabled())

    def test_empty_phrases_fall_back_to_defaults(self):
        page = self.win.voice_page
        page.wake.setText("")
        page.shutdown.setText(" , ")
        page.mark()
        page.apply_btn.click()
        self.assertEqual(self.cfg["wake_phrase"], "hey companion")
        self.assertEqual(self.cfg["shutdown_phrases"], ["shut down"])

    def test_read_more_button_asks_the_engine(self):
        self.win.home.read_more_btn.click()
        self.assertTrue(self.engine._want_more)

    def test_chunk_size_setting_saves(self):
        page = self.win.speech_page
        page.chunk.setValue(1200)
        page.apply_btn.click()
        self.assertEqual(self.cfg["read_chunk_chars"], 1200)

    def test_speech_page_apply(self):
        page = self.win.speech_page
        page.rate.setValue(220)
        page.volume.setValue(40)
        page.read.setChecked(False)
        page.apply_btn.click()
        self.assertEqual((self.cfg["tts_rate"], self.cfg["tts_volume"], self.cfg["read_responses"]), (220, 0.4, False))
        self.assertFalse(self.win.home.read_switch.isChecked())    # Home switch follows

    def test_apps_page_apply(self):
        page = self.win.apps_page
        launch, copy, tray_first = page.fields["claude"]
        launch.setText(r"C:\Apps\Claude.exe")
        copy.setText("CTRL+ALT+C")
        tray_first.setChecked(False)
        page.mark()
        page.apply_btn.click()
        app = self.cfg["apps"]["claude"]
        self.assertEqual((app["launch"], app["copy_keys"], app["tray_first"]), (r"C:\Apps\Claude.exe", "ctrl+alt+c", False))

    def test_general_page_apply(self):
        page = self.win.general_page
        page.show_overlay.setChecked(False)
        page.opacity.setValue(60)
        page.apply_btn.click()
        self.assertEqual((self.cfg["overlay_visible"], self.cfg["overlay_opacity"]), (False, 0.6))

    # ---- security page
    def test_verify_result_display(self):
        sec = self.win.security_page
        sec._show_verify({"ok": True, "count": 3, "bad": [], "extra": [], "manifest_hash": "abc", "error": None})
        self.assertEqual(sec.verify_chip.text(), "All files match")
        sec._show_verify({"ok": False, "count": 3, "bad": ["MODIFIED  x.py"], "extra": [], "manifest_hash": "abc", "error": None})
        self.assertEqual(sec.verify_chip.text(), "Files do not match")
        self.assertIn("MODIFIED  x.py", sec.verify_detail.text())
        sec._show_verify({"ok": False, "count": 0, "bad": [], "extra": [], "manifest_hash": None, "error": "not found"})
        self.assertEqual(sec.verify_chip.text(), "Cannot verify")

    def test_firewall_chip_states(self):
        sec = self.win.security_page
        sec._show_firewall(True)
        self.assertEqual(sec.fw_chip.text(), "Active")
        sec._show_firewall(False)
        self.assertIn("Not found", sec.fw_chip.text())
        sec._show_firewall(None)
        self.assertIn("Can't check", sec.fw_chip.text())

    # ---- window behaviour
    def test_closing_hides_to_tray_and_tells_the_user_once(self):
        told = []
        self.win.closed_to_tray.connect(lambda: told.append(1))
        self.win.show()
        self.win.close()
        self.assertFalse(self.win.isVisible())
        self.win.show()
        self.win.close()
        self.assertEqual(told, [1])

    def test_tray_opens_the_window_on_a_page(self):
        overlay = Overlay(self.cfg)
        tray = Tray(self.cfg, self.engine, overlay, self.win)
        names = [a.text() for a in tray.menu.actions() if a.text()]
        self.assertEqual(names[0], "Open Project Companion")
        self.assertIn("Settings...", names)
        tray.show_window("security")
        self.assertEqual(self.win.stack.currentIndex(), self.win.page_index["security"])
        self.assertTrue(self.win.isVisible())
        tray.show_window(False)            # QAction.triggered passes a bool
        self.assertEqual(self.win.stack.currentIndex(), self.win.page_index["home"])


if __name__ == "__main__":
    unittest.main()
