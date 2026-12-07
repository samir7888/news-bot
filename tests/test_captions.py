import re
import tempfile
import unittest
from pathlib import Path

from mapbot.captions import (
    CAPTION_MAX_WIDTH,
    _caption_layout,
    _text_width,
    build_ass,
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
        self.assertIn(r"\move(540,1670,540,1640,0,170)", dialogue[0])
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


if __name__ == "__main__":
    unittest.main()
