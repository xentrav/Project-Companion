import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import automation  # noqa: E402

CLAUDE = {"label": "Claude", "window_title": "Claude"}


class TrayMatching(unittest.TestCase):
    def test_tray_icon_names_match(self):
        self.assertTrue(automation.tray_button_matches("Claude", CLAUDE))
        self.assertTrue(automation.tray_button_matches("claude - Anthropic", CLAUDE))

    def test_taskbar_buttons_do_not_count_as_tray_icons(self):
        self.assertFalse(automation.tray_button_matches("Claude - 1 running window", CLAUDE))
        self.assertFalse(automation.tray_button_matches("Claude pinned", CLAUDE))

    def test_other_apps_do_not_match(self):
        self.assertFalse(automation.tray_button_matches("Volume", CLAUDE))
        self.assertFalse(automation.tray_button_matches(None, CLAUDE))

    def test_browser_windows_are_never_targets(self):
        self.assertFalse(automation._is_target("Claude - Google Chrome", CLAUDE))
        self.assertTrue(automation._is_target("Claude", CLAUDE))


class OpenOrder(unittest.TestCase):
    """Order must be: existing window -> system tray -> launch/search."""

    def setUp(self):
        self.calls = []
        self._orig = (automation.find_windows, automation.open_from_tray, automation.launch,
                      automation.is_active, automation._pg)
        self.state = {"visible": False}

        class Win:
            isMinimized = False
            def restore(self): pass
            def activate(self): pass

        automation.find_windows = lambda app: [Win()] if self.state["visible"] else []
        automation.is_active = lambda app: True
        automation._pg = lambda: type("PG", (), {"press": staticmethod(lambda k: None)})()

        def tray(app):
            self.calls.append("tray")
            return self.tray_result

        def launch(app):
            self.calls.append("launch")
            self.state["visible"] = True

        automation.open_from_tray = tray
        automation.launch = launch

    def tearDown(self):
        (automation.find_windows, automation.open_from_tray, automation.launch,
         automation.is_active, automation._pg) = self._orig

    def test_already_open_does_nothing_else(self):
        self.state["visible"] = True
        self.tray_result = True
        automation.activate(dict(CLAUDE, tray_first=True))
        self.assertEqual(self.calls, [])

    def test_tray_used_before_search(self):
        self.tray_result = True
        orig_wait = automation._wait_for_windows
        automation._wait_for_windows = lambda app, s: (self.state.update(visible=True), orig_wait(app, 0))[1]
        try:
            automation.activate(dict(CLAUDE, tray_first=True))
        finally:
            automation._wait_for_windows = orig_wait
        self.assertEqual(self.calls, ["tray"])

    def test_falls_back_to_launch_when_not_in_tray(self):
        self.tray_result = False
        automation.activate(dict(CLAUDE, tray_first=True))
        self.assertEqual(self.calls, ["tray", "launch"])

    def test_tray_can_be_disabled(self):
        self.tray_result = True
        automation.activate(dict(CLAUDE, tray_first=False))
        self.assertEqual(self.calls, ["launch"])


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def time(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


class ReplyCapture(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self._time, self._grab = automation.time, automation.grab_response
        automation.time = self.clock
        self.cfg = {"response_wait_max": 120, "poll_interval": 2.0, "stable_polls": 3, "first_text_timeout": 30}

    def tearDown(self):
        automation.time, automation.grab_response = self._time, self._grab

    def test_streaming_reply_is_returned_once_it_stops_changing(self):
        texts = iter(["Hel", "Hello wor", "Hello world", "Hello world", "Hello world", "Hello world"] + ["Hello world"] * 20)
        automation.grab_response = lambda app, refocus=False: next(texts)
        self.assertEqual(automation.wait_for_response(CLAUDE, self.cfg, "", lambda: False), "Hello world")

    def test_old_reply_is_ignored(self):
        automation.grab_response = lambda app, refocus=False: "previous answer"
        self.assertEqual(automation.wait_for_response(CLAUDE, self.cfg, "previous answer", lambda: False), "")
        self.assertLess(self.clock.t, 60)      # gave up after ~30 s, not the full 120 s

    def test_broken_shortcut_gives_up_early(self):
        automation.grab_response = lambda app, refocus=False: ""
        self.assertEqual(automation.wait_for_response(CLAUDE, self.cfg, "", lambda: False), "")
        self.assertLess(self.clock.t, 60)

    def test_abort_stops_waiting(self):
        automation.grab_response = lambda app, refocus=False: ""
        self.assertEqual(automation.wait_for_response(CLAUDE, self.cfg, "", lambda: True), "")


class WindowTextFallback(unittest.TestCase):
    def test_new_text_excludes_old_lines_and_the_users_own_message(self):
        baseline = ["Claude", "New chat", "Earlier message"]
        current = baseline + ["What is the capital of France?", "The capital of France is Paris.", "Copy", "x"]
        out = automation.extract_new_text(baseline, current, "What is the capital of France?")
        self.assertEqual(out, "The capital of France is Paris.\nCopy")

    def test_duplicates_removed_and_order_kept(self):
        out = automation.extract_new_text([], ["Line one here", "Line two here", "Line one here"], "zzz")
        self.assertEqual(out, "Line one here\nLine two here")

    def test_unreadable_window_returns_none(self):
        self.assertIsNone(automation.read_window_lines(CLAUDE))     # pywinauto/Windows not available here

    def test_idle_seconds_is_safe_off_windows(self):
        self.assertGreater(automation.idle_seconds(), 0)


if __name__ == "__main__":
    unittest.main()
