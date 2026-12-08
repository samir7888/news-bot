import unittest

import skia

from mapbot.geo.places import FEATURES, mentioned_features
from mapbot.maps import H, W, MapRenderer
from mapbot.storyboard import _map_scene


class GeographicFeatureTests(unittest.TestCase):
    def test_named_features_in_narration_are_added_to_the_map(self):
        narration = "The Nile flows past the Himalayas toward the Amazon rainforest."
        scene = _map_scene(object(), {
            "narration": narration,
            "view": {"center": [20, 20], "span": 40},
        }, 0)

        self.assertEqual(scene["features"], ["nile", "himalayas", "amazon rainforest"])

    def test_river_and_forest_features_have_distinct_map_geometry(self):
        self.assertEqual(FEATURES["nile"][0], "river")
        self.assertEqual(FEATURES["amazon rainforest"][0], "forest")

    def test_map_renderer_prepares_and_draws_forest_and_river_features(self):
        renderer = MapRenderer()
        scene = renderer.prepare({
            "view": {"fit": ["Brazil"]},
            "features": ["amazon rainforest", "amazon"],
        })

        self.assertEqual([feature["kind"] for feature in scene["_r"]["feats"]], ["forest", "river"])
        renderer.draw(skia.Surface(W, H).getCanvas(), scene, 2.0, 5.0)

    def test_feature_aliases_resolve_without_matching_inside_other_words(self):
        self.assertEqual(mentioned_features("The Amazon River cuts through the Congo forest."),
                         ["amazon", "congo rainforest"])
        self.assertEqual(mentioned_features("The Nile flows nearby."), ["nile"])
        self.assertEqual(mentioned_features("denile is not a river name"), [])


if __name__ == "__main__":
    unittest.main()
