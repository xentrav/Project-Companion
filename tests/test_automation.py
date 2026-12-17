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
    SIDEBAR = ["Claude", "Free plan", "navigation", "Pinned", "Chats", "Github Access check"]

    def test_reply_is_only_the_text_after_the_users_message(self):
        baseline = ["Claude", "Earlier message"]
        current = baseline + ["What is the capital of France?", "The capital of France is Paris."]
        out = automation.extract_new_text(baseline, current, "What is the capital of France?")
        self.assertEqual(out, "The capital of France is Paris.")

    def test_sidebar_text_is_never_read_REGRESSION(self):
        """Real failure: the companion read 'Claude Free plan navigation Pinned Chats Github Access check'."""
        sent = "Send this message as an exemplary sentence to see if the voice recognition is working."
        current = self.SIDEBAR + [sent, "Here is the actual reply."]
        out = automation.extract_new_text([], current, sent)       # sidebar missing from the baseline
        self.assertEqual(out, "Here is the actual reply.")
        for word in ("Free plan", "Pinned", "Github"):
            self.assertNotIn(word, out)

    def test_nothing_is_returned_if_our_message_is_not_found(self):
        self.assertEqual(automation.extract_new_text([], self.SIDEBAR, "hello there my friend"), "")

    def test_short_message_needs_an_exact_match(self):
        self.assertEqual(automation.extract_new_text([], ["This", "hi", "Hello! How can I help?"], "hi"),
                         "Hello! How can I help?")

    def test_lines_already_on_screen_before_sending_are_excluded(self):
        baseline = ["Claude is AI and can make mistakes.", "Reply to Claude"]
        current = baseline + ["Tell me a joke please", "Why did the chicken cross the road?",
                              "Claude is AI and can make mistakes."]
        self.assertEqual(automation.extract_new_text(baseline, current, "Tell me a joke please"),
                         "Why did the chicken cross the road?")

    def test_message_split_across_several_elements(self):
        sent = "write me a short story about a robot who learns to paint"
        current = ["Sidebar item", "write me a short story", "about a robot who learns to paint", "Once upon a time."]
        self.assertEqual(automation.extract_new_text([], current, sent), "Once upon a time.")

    def test_is_user_message(self):
        self.assertTrue(automation.is_user_message("Hello  there", "hello there"))
        self.assertFalse(automation.is_user_message("Hi! Here is my answer.", "hello there"))

    def test_unreadable_window_returns_none(self):
        self.assertIsNone(automation.read_window_lines(CLAUDE))     # pywinauto/Windows not available here
        self.assertIsNone(automation.count_copy_buttons(CLAUDE))

    def test_idle_seconds_is_safe_off_windows(self):
        self.assertGreater(automation.idle_seconds(), 0)


class SecondStageCapture(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self._saved = (automation.time, automation._copy_buttons, automation.copy_via_button,
                       automation.read_window_lines)
        automation.time = self.clock
        self.cfg = {"response_wait_max": 60, "poll_interval": 2.0, "stable_polls": 3}

    def tearDown(self):
        (automation.time, automation._copy_buttons, automation.copy_via_button,
         automation.read_window_lines) = self._saved

    def test_copy_button_gives_clean_reply(self):
        automation._copy_buttons = lambda app: ["b1", "b2"]            # one more than before
        automation.copy_via_button = lambda app: "The clean reply."
        automation.read_window_lines = lambda app: self.fail("window text should not be needed")
        out = automation.wait_for_response_window(CLAUDE, self.cfg, {"copy_count": 1, "lines": []}, "hello", lambda: False)
        self.assertEqual(out, "The clean reply.")

    def test_users_own_copy_button_is_not_mistaken_for_the_reply(self):
        automation._copy_buttons = lambda app: ["b1", "b2"]
        automation.copy_via_button = lambda app: "hello"               # copied the user's own message
        automation.read_window_lines = lambda app: ["hello"]           # reply never appears
        out = automation.wait_for_response_window(CLAUDE, self.cfg, {"copy_count": 1, "lines": []}, "hello", lambda: False)
        self.assertEqual(out, "")

    def test_falls_back_to_window_text_without_copy_buttons(self):
        automation._copy_buttons = lambda app: []
        automation.read_window_lines = lambda app: ["Sidebar", "hello there friend", "Here is a proper reply."]
        out = automation.wait_for_response_window(CLAUDE, self.cfg, {"copy_count": 0, "lines": ["Sidebar"]},
                                                  "hello there friend", lambda: False)
        self.assertEqual(out, "Here is a proper reply.")

    def test_one_word_noise_is_not_spoken(self):
        automation._copy_buttons = lambda app: []
        automation.read_window_lines = lambda app: ["hello there friend", "Stop"]
        out = automation.wait_for_response_window(CLAUDE, self.cfg, {"copy_count": 0, "lines": []},
                                                  "hello there friend", lambda: False)
        self.assertEqual(out, "")


class Diagnostics(unittest.TestCase):
    def setUp(self):
        self._saved = (automation.activate, automation.count_copy_buttons, automation.grab_response)
        automation.activate = lambda app: None
        automation.count_copy_buttons = lambda app: 3

    def tearDown(self):
        automation.activate, automation.count_copy_buttons, automation.grab_response = self._saved

    def app(self, keys="ctrl+shift+c"):
        return dict(CLAUDE, copy_keys=keys)

    def test_works(self):
        automation.grab_response = lambda app, refocus=False: "Hello from Claude"
        msg = automation.diagnose_copy(self.app())
        self.assertIn("Copied 17 characters", msg)
        self.assertIn("Copy buttons found in the Claude window: 3", msg)

    def test_nothing_copied(self):
        automation.grab_response = lambda app, refocus=False: ""
        self.assertIn("nothing was copied", automation.diagnose_copy(self.app()))

    def test_no_shortcut(self):
        self.assertIn("No copy shortcut is set", automation.diagnose_copy(self.app("")))

    def test_cannot_open_app(self):
        def boom(app):
            raise RuntimeError("no window")
        automation.activate = boom
        self.assertIn("Could not open Claude", automation.diagnose_copy(self.app()))


if __name__ == "__main__":
    unittest.main()
