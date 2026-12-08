import unittest

import numpy as np

from mapbot.maps import MapRenderer, W, SAFE_X, SAFE_Y, CAPTION_TOP, _camera_endpoint
from mapbot.storyboard import _map_scene, align_animation_timing


class CoordinateOnlyGeo:
    pass


class SceneMotionTests(unittest.TestCase):
    def test_globe_fit_radius_makes_a_country_fill_the_safe_frame(self):
        country = type("CountryOutline", (), {
            "main_rings": [np.array([
                [-5.0, -4.0], [5.0, -4.0], [5.0, 4.0], [-5.0, 4.0],
            ])]
        })()

        radius = MapRenderer._globe_fit_radius(country, 0.0, 0.0)
        ring = country.main_rings[0]
        x = np.cos(np.radians(ring[:, 1])) * np.sin(np.radians(ring[:, 0]))
        y = np.sin(np.radians(ring[:, 1]))

        self.assertGreater(radius, 400)
        self.assertAlmostEqual(max(abs(x)) * radius, (W - 2 * SAFE_X) * 0.39, delta=1)
        self.assertLessEqual(max(abs(y)) * radius, min(930 - SAFE_Y, CAPTION_TOP - 930) * 0.82)

    def test_timed_reveals_stay_inside_their_voice_clips(self):
        scenes = [{
            "labels": [{"start": 1.0}, {"start": 5.0}],
            "stat": {"start": 6.0},
            "globe": {"hl_start": 4.0},
            "objects": [{"start": 5.0}],
        }]

        align_animation_timing(scenes, [4.0])

        self.assertEqual(scenes[0]["labels"][0]["start"], 1.0)
        self.assertEqual(scenes[0]["labels"][1]["start"], 3.2)
        self.assertEqual(scenes[0]["stat"]["start"], 3.2)
        self.assertEqual(scenes[0]["globe"]["hl_start"], 3.2)
        self.assertEqual(scenes[0]["objects"][0]["start"], 3.2)

    def test_voice_clip_count_must_match_scene_count(self):
        with self.assertRaisesRegex(ValueError, "counts do not match"):
            align_animation_timing([{}], [])

    def test_map_reveals_and_camera_follow_spoken_word_boundaries(self):
        boundaries = [
            {"word": "We", "start": 0.0, "end": 0.16},
            {"word": "reach", "start": 0.2, "end": 0.42},
            {"word": "Nepal,", "start": 0.45, "end": 0.72},
        ]
        scenes = [{
            "camera_cue": "reach",
            "highlight": [{"cue": "Nepal", "start": 0.1}],
        }]

        align_animation_timing(scenes, [2.4], [boundaries], pre_roll=0.3)

        self.assertAlmostEqual(scenes[0]["camera_start"], 0.5)
        self.assertAlmostEqual(scenes[0]["highlight"][0]["start"], 0.75)

    def test_camera_waits_for_cue_then_finishes_smoothly(self):
        renderer = object.__new__(MapRenderer)
        scene = {
            "_r": {"cam0": (500.0, 700.0, 2.0), "cam1": (800.0, 900.0, 3.0)},
            "camera_start": 2.0,
        }

        before = renderer.cam(scene, 1.9, 10.0)
        at_start = renderer.cam(scene, 2.0, 10.0)
        moving = renderer.cam(scene, 3.0, 10.0)
        at_end = renderer.cam(scene, 10.0, 10.0)

        self.assertEqual(before, scene["_r"]["cam0"])
        self.assertEqual(at_start, scene["_r"]["cam0"])
        self.assertNotEqual(moving, scene["_r"]["cam0"])
        self.assertEqual(at_end, scene["_r"]["cam1"])

    def test_camera_moves_match_their_direction(self):
        camera = (500.0, 700.0, 2.0)

        pushed = _camera_endpoint(camera, "push_in")
        pulled = _camera_endpoint(camera, "pull_out")
        west = _camera_endpoint(camera, "travel_west")
        held = _camera_endpoint(camera, "hold")

        self.assertEqual(pushed[:2], camera[:2])
        self.assertGreater(pushed[2], camera[2])
        self.assertLess(pulled[2], camera[2])
        self.assertLess(west[0], camera[0])
        self.assertGreater(held[2], camera[2])
        self.assertLess(held[2], pushed[2])

    def test_storyboard_camera_move_reaches_the_map_renderer(self):
        scene = _map_scene(CoordinateOnlyGeo(), {
            "camera_move": "push_in",
            "view": {"center": [27.7, 85.3], "span": 40},
        }, 0)
        renderer = object.__new__(MapRenderer)
        renderer.geo = CoordinateOnlyGeo()

        renderer.prepare(scene)

        cam0 = scene["_r"]["cam0"]
        cam1 = scene["_r"]["cam1"]
        self.assertEqual(scene["camera_move"], "push_in")
        self.assertEqual(cam0[:2], cam1[:2])
        self.assertGreater(cam1[2], cam0[2])

    def test_map_scene_preserves_arrow_flag_markers(self):
        scene = _map_scene(CoordinateOnlyGeo(), {
            "arrows": [{
                "from": "Berlin",
                "to": "Warsaw",
                "flag": "deu",
            }],
        }, 0)

        self.assertEqual(scene["arrows"][0]["flag"], "DEU")


if __name__ == "__main__":
    unittest.main()
