import unittest

from mapbot.maps import SAFE_X, SAFE_Y, W, H, clamp_center, fit_lines, tw


class TextSafeAreaTests(unittest.TestCase):
    def test_long_map_text_wraps_within_safe_width(self):
        size, lines = fit_lines(
            "A surprisinglylongwordthatmustnotoverflow the vertical Shorts frame",
            W - 2 * SAFE_X - 24,
            96,
            minimum=30,
            max_lines=3,
        )

        self.assertLessEqual(len(lines), 3)
        self.assertTrue(all(tw(line, size) <= W - 2 * SAFE_X - 24 for line in lines))

    def test_overlay_anchor_is_clamped_inside_safe_area(self):
        x, y = clamp_center(-100, -100, 300, 200)

        self.assertGreaterEqual(x - 150, SAFE_X)
        self.assertGreaterEqual(y - 100, SAFE_Y)
        self.assertLessEqual(x + 150, W - SAFE_X)
        self.assertLessEqual(y + 100, H - SAFE_Y)


if __name__ == "__main__":
    unittest.main()
