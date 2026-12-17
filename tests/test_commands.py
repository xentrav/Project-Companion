import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from commands import contains_wake, is_phrase, parse  # noqa: E402

SLEEP = ["go to sleep", "stop listening"]
SHUT = ["shut down", "turn off"]


class ParseTests(unittest.TestCase):
    def p(self, text, buf=False):
        return parse(text, buf, SLEEP, SHUT)

    def test_open(self):
        self.assertEqual(self.p("open claude"), ("open", "claude"))
        self.assertEqual(self.p("open chat g p t"), ("open", "chatgpt"))
        self.assertEqual(self.p("switch to chat gpt"), ("open", "chatgpt"))

    def test_open_ignored_mid_message(self):
        self.assertEqual(self.p("open claude", buf=True), ("text", "open claude"))

    def test_sleep(self):
        self.assertEqual(self.p("okay go to sleep"), ("sleep", None))
        self.assertEqual(self.p("stop listening"), ("sleep", None))

    def test_read(self):
        self.assertEqual(self.p("read that again"), ("read", None))
        self.assertEqual(self.p("repeat that"), ("read", None))
        self.assertEqual(self.p("read it"), ("read", None))

    def test_read_is_text_when_part_of_a_message(self):
        self.assertEqual(self.p("read that again", buf=True), ("text", "read that again"))

    def test_ask(self):
        self.assertEqual(self.p("ask claude what is rhino"), ("ask", ("claude", "what is rhino")))
        self.assertEqual(self.p("ask chat gpt"), ("ask", ("chatgpt", "")))

    def test_plain_text(self):
        self.assertEqual(self.p("Write a story about a cat"), ("text", "write a story about a cat"))


class WakeAndShutdown(unittest.TestCase):
    def test_full_wake_phrase_required(self):
        self.assertTrue(contains_wake("hey companion", "hey companion"))
        self.assertTrue(contains_wake("[unk] hey companion [unk]", "hey companion"))
        self.assertFalse(contains_wake("hey", "hey companion"))
        self.assertFalse(contains_wake("hey comp", "hey companion"))
        self.assertFalse(contains_wake("companion hey", "hey companion"))
        self.assertFalse(contains_wake("[unk]", "hey companion"))

    def test_shutdown_whole_utterance_only(self):
        self.assertEqual(parse("shut down", False, SLEEP, SHUT), ("shutdown", None))
        self.assertEqual(parse("okay turn off please", False, SLEEP, SHUT), ("shutdown", None))
        self.assertEqual(parse("how do i shut down windows", False, SLEEP, SHUT)[0], "text")
        self.assertEqual(parse("why does my phone turn off at night", False, SLEEP, SHUT)[0], "text")

    def test_sleep_whole_utterance_only(self):
        self.assertTrue(is_phrase("Go to sleep.", SLEEP))
        self.assertFalse(is_phrase("i want to go to sleep early", SLEEP))

    def test_shutdown_beats_sleep(self):
        self.assertEqual(parse("shut down", True, ["shut down"], ["shut down"]), ("shutdown", None))


if __name__ == "__main__":
    unittest.main()
