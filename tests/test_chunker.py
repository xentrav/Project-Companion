import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import chunker  # noqa: E402


class Chunking(unittest.TestCase):
    def test_short_reply_is_one_chunk(self):
        self.assertEqual(chunker.speech_chunks("Hello there. How are you?", 700), ["Hello there. How are you?"])

    def test_long_reply_splits_at_sentence_ends(self):
        text = " ".join(f"This is sentence number {i}." for i in range(1, 21))
        chunks = chunker.speech_chunks(text, 120)
        self.assertGreater(len(chunks), 3)
        for c in chunks:
            self.assertTrue(c.endswith("."), c)
            self.assertLessEqual(len(c), 120)
        self.assertEqual(" ".join(chunks), text)          # nothing lost, nothing repeated

    def test_never_returns_an_empty_chunk(self):
        self.assertEqual(chunker.speech_chunks("   \n\n  ", 100), [])
        self.assertEqual(chunker.speech_chunks("", 100), [])

    def test_a_run_on_sentence_without_punctuation_is_still_cut(self):
        text = "word " * 400
        chunks = chunker.speech_chunks(text, 200)
        self.assertGreater(len(chunks), 5)
        self.assertTrue(all(len(c) <= 300 for c in chunks))

    def test_markdown_is_cleaned(self):
        text = "# Title\n\n- **First** point\n- Second `code` point\n\nSee https://example.com now."
        out = " ".join(chunker.speech_chunks(text, 700))
        self.assertEqual(out, "Title First point Second code point See link now.")

    def test_code_blocks_are_skipped(self):
        out = " ".join(chunker.speech_chunks("Before.\n```python\nprint(1)\nx = 2\n```\nAfter.", 700))
        self.assertEqual(out, "Before. Code block skipped. After.")

    def test_list_items_stay_separate_sentences(self):
        sentences = chunker.split_sentences("1. Apples\n2. Oranges\n3. Pears")
        self.assertEqual(sentences, ["1. Apples", "2. Oranges", "3. Pears"])

    def test_tiny_chunk_size_is_clamped(self):
        self.assertTrue(chunker.speech_chunks("A sentence here. Another sentence here.", 1))


if __name__ == "__main__":
    unittest.main()
