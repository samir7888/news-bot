import re
import tempfile
import unittest
from pathlib import Path

from mapbot.captions import (
    CAPTION_MAX_WIDTH,
    _caption_layout,
    _text_width,
    build_ass,
    scene_words,
)


class CaptionTests(unittest.TestCase):
    def test_phrase_card_uses_one_timed_line_and_subtle_motion(self):
        words = [
            {"word": "Russia", "start": 0.3, "end": 0.55},
            {"word": "has", "start": 0.55, "end": 0.75},
            {"word": "eleven", "start": 0.75, "end": 1.05},
            {"word": "zones.", "start": 1.05, "end": 1.4},
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "captions.ass"
            build_ass(words, str(path))
            dialogue = [line for line in path.read_text(encoding="utf-8").splitlines()
                        if line.startswith("Dialogue:")]

        self.assertEqual(len(dialogue), 1)
        position = re.search(r"\\move\(\d+,(\d+),\d+,(\d+),", dialogue[0])
        self.assertIsNotNone(position)
        start_y, end_y = map(int, position.groups())
        self.assertGreater(end_y, 1920 // 2)
        self.assertLess(end_y, 1640)
        self.assertEqual(start_y, end_y + 30)
        self.assertIn(r"\fad(90,110)", dialogue[0])
        self.assertNotIn(r"\fscx122", dialogue[0])
        text = re.sub(r"\{[^}]*\}", "", dialogue[0].rsplit(",,", 1)[-1])
        self.assertEqual(text, "Russia has eleven zones.")

    def test_long_caption_is_scaled_inside_safe_width(self):
        chunk = [{"word": "supercalifragilisticexpialidocious"}]

        size, scale = _caption_layout(chunk)

        self.assertLessEqual(
            _text_width(chunk[0]["word"], size) * scale / 100,
            CAPTION_MAX_WIDTH,
        )

    def test_tts_word_boundaries_replace_estimated_caption_timing(self):
        words = scene_words(
            ["Nepal is mountainous."],
            [4.0],
            [1.5],
            0.3,
            [[
                {"word": "Nepal", "start": 0.12, "end": 0.42},
                {"word": "is", "start": 0.43, "end": 0.55},
                {"word": "mountainous.", "start": 0.56, "end": 1.1},
            ]],
        )

        self.assertEqual(words[0], {"word": "Nepal", "start": 4.42, "end": 4.72})
        self.assertEqual(words[-1]["word"], "mountainous.")
        self.assertAlmostEqual(words[-1]["start"], 4.86)
        self.assertAlmostEqual(words[-1]["end"], 5.4)


if __name__ == "__main__":
    unittest.main()
