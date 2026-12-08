import os
import tempfile
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

import skia
from PIL import Image

from mapbot.maps import H, W
from mapbot.portraits import draw_person_card, fetch_person_portrait
from mapbot.storyboard import _finish_scene, align_animation_timing


class PortraitTests(unittest.TestCase):
    def test_portrait_needs_a_spoken_name_and_is_timed_to_its_cue(self):
        scene = _finish_scene(
            {"kind": "map"},
            {"portrait": {"name": "Donald Trump", "cue": "Donald Trump"}},
            0,
            "Donald Trump announced the policy.",
        )
        self.assertEqual(scene["portrait"]["name"], "Donald Trump")

        boundaries = [
            {"word": "Donald", "start": 0.4, "end": 0.6},
            {"word": "Trump", "start": 0.6, "end": 0.8},
        ]
        align_animation_timing([scene], [3.0], [boundaries], pre_roll=0.2)
        self.assertAlmostEqual(scene["portrait"]["start"], 0.6)

        ignored = _finish_scene(
            {"kind": "map"},
            {"portrait": {"name": "Adolf Hitler"}},
            0,
            "The dictator shaped the war.",
        )
        self.assertNotIn("portrait", ignored)

    def test_commons_fetch_rejects_unusable_licenses_and_caches_free_image(self):
        image_buffer = BytesIO()
        Image.new("RGB", (720, 900), (230, 30, 30)).save(image_buffer, format="JPEG")

        def metadata(license_name, artist=None):
            result = {
                "LicenseShortName": {"value": license_name},
                "ImageDescription": {"value": "Donald Trump portrait photograph"},
            }
            if artist:
                result["Artist"] = {"value": artist}
            return result

        pages = {
            "1": {
                "index": 1,
                "title": "File:Donald Trump portrait nonfree.jpg",
                "imageinfo": [{
                    "width": 720, "height": 900, "thumbwidth": 720, "thumbheight": 900,
                    "thumburl": "https://example.test/nonfree.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Nonfree.jpg",
                    "extmetadata": metadata("CC BY-NC 4.0", "Photographer"),
                }],
            },
            "2": {
                "index": 2,
                "title": "File:Donald Trump portrait missing attribution.jpg",
                "imageinfo": [{
                    "width": 720, "height": 900, "thumbwidth": 720, "thumbheight": 900,
                    "thumburl": "https://example.test/no-attribution.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:No_attribution.jpg",
                    "extmetadata": metadata("CC BY 4.0"),
                }],
            },
            "3": {
                "index": 3,
                "title": "File:Donald Trump portrait public domain.jpg",
                "imageinfo": [{
                    "width": 720, "height": 900, "thumbwidth": 720, "thumbheight": 900,
                    "thumburl": "https://example.test/free.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Free.jpg",
                    "extmetadata": metadata("Public domain", "Public photographer"),
                }],
            },
        }
        api_response = Mock()
        api_response.json.return_value = {"query": {"pages": pages}}
        api_response.raise_for_status.return_value = None
        image_response = Mock()
        image_response.content = image_buffer.getvalue()
        image_response.raise_for_status.return_value = None

        with tempfile.TemporaryDirectory() as cache:
            with patch("mapbot.portraits.requests.get", side_effect=[api_response, image_response]) as get:
                portrait = fetch_person_portrait("Donald Trump", cache)
                cached_portrait = fetch_person_portrait("Donald Trump", cache)

        self.assertEqual(portrait["license"], "Public domain")
        self.assertEqual(portrait["artist"], "Public photographer")
        self.assertEqual(cached_portrait, portrait)
        self.assertEqual(get.call_count, 2)

    def test_portrait_card_draws_image_in_animated_frame(self):
        with tempfile.TemporaryDirectory() as directory:
            image_path = os.path.join(directory, "portrait.png")
            Image.new("RGB", (500, 700), (230, 30, 30)).save(image_path)
            asset = {
                "name": "Donald Trump",
                "image_path": image_path,
                "artist": "Public photographer",
                "license": "Public domain",
            }

            surface = skia.Surface(W, H)
            draw_person_card(surface.getCanvas(), asset, 1.0, 3.0, start=0.2)
            pixels = surface.makeImageSnapshot().toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)

        self.assertGreater(int(pixels[300, 820, 0]), 180)


if __name__ == "__main__":
    unittest.main()
