import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from commands import contains_wake, is_phrase, parse, tidy  # noqa: E402

SLEEP = ["go to sleep", "stop listening"]
SHUT = ["shut down", "turn off"]
SEND = ["send it", "send message"]
CANCEL = ["cancel that", "never mind"]


class ParseTests(unittest.TestCase):
    def p(self, text, buf=False):
        return parse(text, buf, SLEEP, SHUT, SEND, CANCEL)

    def test_open(self):
        self.assertEqual(self.p("open claude"), ("open", "claude"))
        self.assertEqual(self.p("open chat g p t"), ("open", "chatgpt"))
        self.assertEqual(self.p("switch to chat gpt"), ("open", "chatgpt"))

    def test_open_ignored_mid_message(self):
        self.assertEqual(self.p("open claude", buf=True), ("text", "open claude"))

    def test_sleep_phrases_switch_fully_off(self):
        self.assertEqual(self.p("okay go to sleep"), ("shutdown", None))
        self.assertEqual(self.p("stop listening"), ("shutdown", None))
        self.assertEqual(self.p("go to sleep", buf=True), ("shutdown", None))

    def test_sleep_phrase_tolerates_small_mishearing(self):
        self.assertEqual(self.p("go to sleeps"), ("shutdown", None))
        self.assertEqual(self.p("goes to sleep"), ("shutdown", None))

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
    def p(self, text, buf=False):
        return parse(text, buf, SLEEP, SHUT, SEND, CANCEL)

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
        self.assertFalse(is_phrase("how do i go to sleep faster", SLEEP))

    def test_shutdown_beats_sleep(self):
        self.assertEqual(parse("shut down", True, ["shut down"], ["shut down"]), ("shutdown", None))

    def test_send_phrase(self):
        self.assertEqual(self.p("send it", buf=True), ("send", ""))
        self.assertEqual(self.p("okay send it please", buf=True), ("send", ""))
        self.assertEqual(self.p("write a poem about rain send it"), ("send", "write a poem about rain"))

    def test_send_phrase_inside_a_sentence_is_text(self):
        self.assertEqual(self.p("please send it to the printer")[0], "text")

    def test_cancel_phrase(self):
        self.assertEqual(self.p("cancel that", buf=True), ("cancel", None))
        self.assertEqual(self.p("never mind", buf=True), ("cancel", None))

    def test_read_more_variants(self):
        for phrase in ("read more", "keep reading", "continue", "continue reading", "go on", "tell me more", "Read more."):
            self.assertEqual(self.p(phrase), ("more", None), phrase)

    def test_read_more_inside_a_message_is_just_text(self):
        self.assertEqual(self.p("read more", buf=True), ("text", "read more"))
        self.assertEqual(self.p("please read more books about rome")[0], "text")

    def test_tidy(self):
        self.assertEqual(tidy("write a poem"), "Write a poem.")
        self.assertEqual(tidy("what is the capital of france"), "What is the capital of france?")
        self.assertEqual(tidy("i think i can"), "I think I can.")
        self.assertEqual(tidy("already done."), "Already done.")
        self.assertEqual(tidy("  "), "")


if __name__ == "__main__":
    unittest.main()
