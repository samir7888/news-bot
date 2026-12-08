import unittest

import skia

from mapbot.country_flag_renderer import load_flag_svg_image
from mapbot.maps import (
    H,
    STYLES,
    TEXT_BOXES,
    W,
    MapRenderer,
    _draw_flag_fill,
    reset_text,
)


class MapFlagHighlightTests(unittest.TestCase):
    def test_first_country_highlight_uses_svg_and_later_highlights_use_color(self):
        renderer = MapRenderer()
        first = renderer.prepare({
            "view": {"fit": ["Brazil"]},
            "highlight": [{"country": "Brazil", "color": "#2E9E5B"}],
        })
        later = renderer.prepare({
            "view": {"fit": ["Brazil"]},
            "highlight": [{"country": "Brazil", "color": "#2E9E5B"}],
        })

        self.assertIsNotNone(first["_r"]["hl"][0]["flag"])
        self.assertIsNone(later["_r"]["hl"][0]["flag"])

    def test_svg_flag_is_clipped_to_the_country_path(self):
        surface = skia.Surface(120, 120)
        path = skia.Path()
        path.addRect(skia.Rect.MakeLTRB(10, 10, 110, 110))

        _draw_flag_fill(surface.getCanvas(), path, load_flag_svg_image("BR"), 255)
        pixels = surface.makeImageSnapshot().toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)

        self.assertEqual(int(pixels[60, 60, 3]), 255)
        self.assertGreater(int(pixels[60, 60, 2]), int(pixels[60, 60, 0]))
        self.assertEqual(int(pixels[60, 5, 3]), 0)

    def test_map_scene_title_is_not_rendered_as_an_overlay(self):
        renderer = MapRenderer()
        scene = renderer.prepare({
            "title": "THE AMAZON BASIN",
            "view": {"fit": ["Brazil"]},
        })
        reset_text()

        renderer._overlay(
            skia.Surface(W, H).getCanvas(),
            scene,
            scene["_r"],
            1.0,
            lambda x, y: (x, y),
            1.0,
            STYLES["modern"],
        )

        self.assertFalse(any(box["role"] == "title" for box in TEXT_BOXES))

    def test_globe_scene_uses_the_flag_and_hides_its_title(self):
        renderer = MapRenderer()
        scene = renderer.prepare({
            "title": "BRAZIL ON THE GLOBE",
            "globe": {"lon": -53, "lat": -10, "hl_start": 0.2},
            "highlight": [{"country": "Brazil", "color": "#2E9E5B"}],
        })
        reset_text()

        renderer.draw_globe(skia.Surface(W, H).getCanvas(), scene, 2.0, 5.0)

        self.assertIsNotNone(scene["_r"]["hl"][0]["flag"])
        self.assertFalse(any(box["role"] == "title" for box in TEXT_BOXES))


if __name__ == "__main__":
    unittest.main()
