import tempfile
import unittest
from pathlib import Path

from PIL import Image

from mapbot.thumbnail import _fit, make


class ThumbnailTests(unittest.TestCase):
    def test_long_thumbnail_words_are_wrapped_inside_text_area(self):
        max_width = 420
        font, lines, size = _fit(
            "EXTRAORDINARILY LONGWORD SHORTS FRAME",
            max_width,
            300,
            80,
            minimum=30,
        )

        self.assertTrue(lines)
        self.assertLessEqual(len(lines) * size * 1.15, 300)
        self.assertTrue(all(font.getlength(line) <= max_width for line in lines))

    def test_thumbnail_uses_vertical_shorts_dimensions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "hero.jpg"
            output = Path(temp_dir) / "thumb.jpg"
            Image.new("RGB", (1080, 1920), (40, 90, 130)).save(source)

            make(str(source), "Why Nepal was never colonised", str(output))

            with Image.open(output) as thumbnail:
                self.assertEqual(thumbnail.size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
