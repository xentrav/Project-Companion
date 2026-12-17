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


if __name__ == "__main__":
    unittest.main()
