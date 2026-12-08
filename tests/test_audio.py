import os
import tempfile
import unittest
from unittest.mock import patch

from mapbot.audio import pick_music


class AudioTests(unittest.TestCase):
    def test_music_path_is_project_relative_and_missing_music_is_reported(self):
        with tempfile.TemporaryDirectory() as project:
            package = os.path.join(project, "mapbot")
            music_dir = os.path.join(project, "music")
            os.makedirs(package)
            os.makedirs(music_dir)
            track = os.path.join(music_dir, "background.MP3")
            with open(track, "wb") as stream:
                stream.write(b"track")

            with tempfile.TemporaryDirectory() as elsewhere:
                old_cwd = os.getcwd()
                try:
                    os.chdir(elsewhere)
                    with patch("mapbot.audio.__file__", os.path.join(package, "audio.py")):
                        with patch("mapbot.audio.random.choice", side_effect=lambda paths: paths[0]):
                            self.assertEqual(pick_music(), track)
                finally:
                    os.chdir(old_cwd)

            empty = os.path.join(project, "empty")
            os.makedirs(empty)
            with self.assertRaisesRegex(FileNotFoundError, "No supported background music"):
                pick_music(empty)


if __name__ == "__main__":
    unittest.main()
