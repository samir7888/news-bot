import unittest

from mapbot.maps import MapRenderer, _camera_endpoint
from mapbot.storyboard import _map_scene, align_animation_timing


class CoordinateOnlyGeo:
    pass


class SceneMotionTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
