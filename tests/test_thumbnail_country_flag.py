import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from mapbot import thumbnail
from mapbot.main import _thumbnail_country_code


class ThumbnailCountryFlagTests(unittest.TestCase):
    def test_country_is_inferred_from_the_storyboard_title_or_scenes(self):
        storyboard = {
            "title": "How Brazil transformed its cities",
            "scenes": [{"narration": "A story about the Amazon."}],
        }
        self.assertEqual(_thumbnail_country_code(storyboard), "BR")

        storyboard["title"] = "A story about an unlikely transformation"
        storyboard["scenes"] = [{"narration": "Brazil's landscape changed."}]
        self.assertEqual(_thumbnail_country_code(storyboard), "BR")

    def test_country_inference_ignores_non_serializable_render_state(self):
        storyboard = {
            "title": "A story about an unlikely transformation",
            "scenes": [
                {
                    "narration": "A journey through the Amazon.",
                    "highlight": [{"country": "Brazil"}],
                    "_r": object(),
                }
            ],
        }

        self.assertEqual(_thumbnail_country_code(storyboard), "BR")

    def test_generated_image_prompt_requests_the_country_flag_map(self):
        with patch.object(thumbnail, "_gemini_text", return_value="generated prompt") as text_model:
            prompt = thumbnail._build_image_prompt(
                "Brazil's changing forests",
                "BRAZIL CHANGES",
                "",
                country_name="Brazil",
            )

        self.assertEqual(prompt, "generated prompt")
        model_prompt = text_model.call_args.args[0]
        self.assertIn("geographically recognizable map of Brazil", model_prompt)
        self.assertIn("national flag", model_prompt)

    def test_country_map_badge_is_composited_over_the_generated_background(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "thumbnail.jpg"
            badge = Image.new("RGBA", (500, 660), (10, 190, 40, 255))
            with (
                patch.object(thumbnail, "_gemini_text", return_value="generated prompt"),
                patch.object(
                    thumbnail,
                    "_gemini_generate_image",
                    return_value=Image.new("RGB", (200, 300), (20, 30, 40)),
                ),
                patch.object(thumbnail, "_make_country_map_badge", return_value=badge) as make_badge,
            ):
                thumbnail.make(
                    "unused.jpg",
                    "BRAZIL CHANGES",
                    str(output),
                    title="How Brazil transformed its cities",
                    country_code="BR",
                )

            make_badge.assert_called_once_with("BR")
            with Image.open(output) as image:
                self.assertEqual(image.size, (thumbnail.TW, thumbnail.TH))
                red, green, blue = image.convert("RGB").getpixel((thumbnail.TW // 2, 1160))
                self.assertLess(red, 80)
                self.assertGreater(green, 150)
                self.assertLess(blue, 100)

    def test_country_map_badge_is_composited_over_the_pil_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "thumbnail.jpg"
            badge = Image.new("RGBA", (500, 660), (10, 190, 40, 255))
            with (
                patch.object(thumbnail, "_build_image_prompt", return_value="generated prompt"),
                patch.object(thumbnail, "_gemini_generate_image", return_value=None),
                patch.object(
                    thumbnail,
                    "_make_pil_background",
                    return_value=Image.new("RGB", (200, 300), (20, 30, 40)),
                ),
                patch.object(thumbnail, "_make_country_map_badge", return_value=badge) as make_badge,
            ):
                thumbnail.make(
                    "unused.jpg",
                    "BRAZIL CHANGES",
                    str(output),
                    title="How Brazil transformed its cities",
                )

            make_badge.assert_called_once_with("BR")
            with Image.open(output) as image:
                red, green, blue = image.convert("RGB").getpixel((thumbnail.TW // 2, 1160))
                self.assertLess(red, 80)
                self.assertGreater(green, 150)
                self.assertLess(blue, 100)


if __name__ == "__main__":
    unittest.main()
