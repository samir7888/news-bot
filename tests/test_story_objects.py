import unittest

import skia

from mapbot import storyboard
from mapbot.anim.characters import normalize
from mapbot.anim.world import OBJECTS, H, W, World


class FakeCountry:
    name = "Russia"
    center = (60.0, 100.0)


class FakeGeo:
    def find(self, name):
        return FakeCountry() if str(name).lower() == "russia" else None


class StoryObjectTests(unittest.TestCase):
    def setUp(self):
        self.previous_geo = storyboard._geo
        storyboard._geo = FakeGeo()

    def tearDown(self):
        storyboard._geo = self.previous_geo

    def _storyboard(self, actors=None):
        narration = "In 1867 Russia signed a treaty to sell Alaska to the United States for 7.2 million dollars."
        scenes = [{
            "kind": "globe" if i == 0 else ("story" if i == 1 else "map"),
            "visual_intent": "zoom_in" if i == 0 else ("story" if i == 1 else "map_story"),
            "narration": narration,
            "story_event": "1867 Alaska treaty signing" if i == 1 else "",
            "highlight": [{"country": "Russia"}] if i == 0 else [],
            "actors": actors if i == 1 else [],
            "objects": [
                {"type": "clock", "x": 1.4, "y": -0.5, "scale": 3, "start": 9},
                {"type": "made_up_object", "x": 0.3},
            ] if i == 1 else [],
        } for i in range(9)]
        return {
            "title": "The Sale of Alaska",
            "characters": {"analyst": {"gender": "female"}},
            "scenes": scenes,
        }

    def test_story_objects_are_filtered_and_clamped(self):
        result = storyboard._validate(self._storyboard([{"id": "analyst"}]))

        # OBJECTS list now includes prop types for story scenes
        self.assertIn("clock", OBJECTS)
        self.assertIn("scroll", OBJECTS)
        self.assertIn("quill", OBJECTS)
        self.assertIn("table", OBJECTS)

        # The clock from the LLM (out-of-range values clamped) should be present
        story_objects = result["scenes"][1]["objects"]
        types = [o["type"] for o in story_objects]
        self.assertIn("clock", types)
        # clamped values
        clock = next(o for o in story_objects if o["type"] == "clock")
        self.assertEqual(clock["x"], 0.9)
        self.assertEqual(clock["y"], 0.15)
        self.assertEqual(clock["scale"], 1.0)
        self.assertEqual(clock["start"], 6.0)
        # treaty-signing objects should be auto-injected
        self.assertIn("scroll", types)
        self.assertIn("quill", types)

    def test_story_without_a_valid_actor_falls_back_to_a_map(self):
        result = storyboard._validate(self._storyboard([]))

        self.assertEqual(result["scenes"][1]["kind"], "map")
        self.assertNotIn("actors", result["scenes"][1])

    def test_all_supported_objects_render_on_a_story_canvas(self):
        objects = [
            {"type": kind, "x": 0.2 + i * 0.2, "y": 0.4, "scale": 0.35, "start": 0}
            for i, kind in enumerate(OBJECTS)
        ]
        world = World({"type": "city", "time": "day", "mood": "calm"}, [], objects=objects)
        surface = skia.Surface(W, H)

        world.draw_back(surface.getCanvas(), 0.8)
        world.draw_objects(surface.getCanvas(), 0.8)
        pixels = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)

        self.assertTrue(pixels[:, :, 3].any())

    def test_modern_pants_are_a_supported_character_style(self):
        character = normalize({"look": "modern", "lower": "pants"})
        self.assertEqual(character["lower"], "pants")
        self.assertEqual(character["look"], "modern")


if __name__ == "__main__":
    unittest.main()
