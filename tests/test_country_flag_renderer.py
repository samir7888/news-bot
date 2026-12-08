import tempfile
import unittest
from pathlib import Path

from PIL import Image

from mapbot.country_flag_renderer import FLAGS_DIR, generate_country_flag_map


class CountryFlagRendererTests(unittest.TestCase):
    def test_renders_a_country_with_a_multipolygon_boundary(self):
        if not (FLAGS_DIR / "fr.svg").is_file():
            self.skipTest("Flag assets have not been downloaded.")
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "france.png"
            generate_country_flag_map(
                "FR",
                output,
                width=240,
                height=426,
                country_name="France",
                year="2026",
            )

            with Image.open(output) as image:
                self.assertEqual(image.size, (240, 426))
                self.assertGreater(len(image.getcolors(maxcolors=240 * 426) or []), 100)
                self.assertEqual(image.getpixel((0, 0)), (10, 28, 47))
                colors = image.getcolors(maxcolors=240 * 426) or []
                color_counts = {color: count for count, color in colors}
                self.assertGreater(color_counts.get((0, 0, 145), 0), 100)
                self.assertGreater(color_counts.get((225, 0, 15), 0), 100)

    def test_rejects_non_iso_alpha_two_codes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaisesRegex(ValueError, "two-letter ISO"):
                generate_country_flag_map("FRA", Path(temp_dir) / "bad.png")

    def test_renders_nepals_non_rectangular_flag_artwork(self):
        if not (FLAGS_DIR / "np.svg").is_file():
            self.skipTest("Flag assets have not been downloaded.")
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "nepal.png"
            generate_country_flag_map(
                "NP",
                output,
                width=240,
                height=426,
                background_map=False,
            )

            with Image.open(output) as image:
                self.assertEqual(image.size, (240, 426))
                colors = {
                    color: count
                    for count, color in image.convert("RGB").getcolors(240 * 426) or []
                }
                self.assertGreater(colors.get((0, 0, 99), 0), 100)


if __name__ == "__main__":
    unittest.main()
