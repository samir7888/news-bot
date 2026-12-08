import unittest

import skia

from mapbot import storyboard
from mapbot.anim.characters import normalize
from mapbot.anim.world import OBJECTS, H, HZ, W, World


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
                {"type": "scroll", "x": 1.4, "y": -0.5, "scale": 3, "start": 9},
                {"type": "made_up_object", "x": 0.3},
            ] if i == 1 else [],
        } for i in range(9)]
        return {
            "title": "The Sale of Alaska",
            "characters": {"analyst": {"gender": "female"}},
            "scenes": scenes,
        }

    def test_story_objects_are_filtered_and_use_fixed_composition_placement(self):
        result = storyboard._validate(self._storyboard([{"id": "analyst"}]))

        self.assertIn("clock", OBJECTS)
        self.assertIn("scroll", OBJECTS)
        self.assertIn("quill", OBJECTS)
        self.assertIn("table", OBJECTS)

        story_objects = result["scenes"][1]["objects"]
        types = [o["type"] for o in story_objects]
        self.assertNotIn("clock", types)
        self.assertEqual(next(o for o in story_objects if o["type"] == "scroll")["start"], 6.0)
        self.assertTrue(all(not {"x", "y", "scale"}.intersection(obj) for obj in story_objects))
        self.assertIn("scroll", types)
        self.assertIn("quill", types)
        self.assertIn("table", types)
        self.assertIn("candle", types)
        self.assertIn("inkwell", types)

    def test_story_without_a_valid_actor_falls_back_to_a_map(self):
        result = storyboard._validate(self._storyboard([]))

        self.assertEqual(result["scenes"][1]["kind"], "map")
        self.assertNotIn("actors", result["scenes"][1])

    def test_story_props_follow_the_event_and_repeat_candles_for_coronation(self):
        existing = [{"type": "clock", "start": 0}, {"type": "candle", "start": 0}]
        objects = storyboard._story_objects("A royal coronation ceremony", existing)

        self.assertEqual([obj["type"] for obj in objects].count("crown_box"), 1)
        self.assertEqual([obj["type"] for obj in objects].count("candle"), 2)
        self.assertNotIn("clock", [obj["type"] for obj in objects])
        self.assertEqual(storyboard._story_objects("A decisive battle", [{"type": "scroll"}]), [])

    def test_map_scene_keeps_reveal_cues_and_camera_cue(self):
        scene = storyboard._map_scene(FakeGeo(), {
            "camera_move": "push_in",
            "camera_cue": "signed",
            "view": {"fit": ["Russia"]},
            "highlight": [{"country": "Russia", "cue": "Russia"}],
            "labels": [{"text": "Alaska", "at": "Russia", "cue": "Alaska"}],
            "compare": {"country": "Russia", "at": "Russia", "cue": "shape"},
        }, 1)
        scene["kind"] = "map"
        scene = storyboard._finish_scene(scene, {"camera_cue": "signed"}, 1, "Russia signed the treaty.")

        self.assertEqual(scene["highlight"][0]["cue"], "Russia")
        self.assertEqual(scene["labels"][0]["cue"], "Alaska")
        self.assertEqual(scene["compare"]["cue"], "shape")
        self.assertEqual(scene["camera_cue"], "signed")

    def test_each_supported_object_renders_with_fixed_placement(self):
        for kind in OBJECTS:
            with self.subTest(kind=kind):
                world = World({"type": "city", "time": "day", "mood": "calm"}, [],
                              objects=[{"type": kind, "start": 0}])
                surface = skia.Surface(W, H)
                canvas = surface.getCanvas()
                world.draw_objects_back(canvas, 0.8)
                world.draw_objects_tabletop(canvas, 0.8)
                world.draw_objects(canvas, 0.8)
                pixels = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)

                self.assertTrue(pixels[:, :, 3].any())

    def test_crown_box_is_placed_over_its_grounded_plinth(self):
        world = World({"type": "palace", "time": "day", "mood": "calm"}, [],
                      objects=[{"type": "crown_box", "start": 0}])
        surface = skia.Surface(W, H)
        canvas = surface.getCanvas()
        world.draw_objects_back(canvas, 1)
        world.draw_objects(canvas, 1)
        pixels = surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)
        ys, xs = pixels[:, :, 3].nonzero()

        self.assertGreater(ys.min(), HZ)
        self.assertLess(ys.max(), H)
        self.assertLess(xs.min(), W // 2)
        self.assertGreater(xs.max(), W // 2)

    def test_object_placement_ignores_legacy_coordinates_and_scale(self):
        def render(obj):
            world = World({"type": "city", "time": "day", "mood": "calm"}, [], objects=[obj])
            surface = skia.Surface(W, H)
            world.draw_objects(surface.getCanvas(), 0.8)
            return surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)

        fixed = render({"type": "clock", "start": 0})
        legacy = render({"type": "clock", "x": 0.1, "y": 0.9, "scale": 0.4, "start": 0})

        self.assertTrue((fixed == legacy).all())

    def test_modern_pants_are_a_supported_character_style(self):
        character = normalize({"look": "modern", "lower": "pants"})
        self.assertEqual(character["lower"], "pants")
        self.assertEqual(character["look"], "modern")


if __name__ == "__main__":
    unittest.main()
