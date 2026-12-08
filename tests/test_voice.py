import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mapbot import voice


class FakeCommunicate:
    boundaries = []

    def __init__(self, text, voice_name, rate, pitch, boundary):
        self.text = text
        self.boundaries.append(boundary)

    async def stream(self):
        yield {"type": "audio", "data": b"a" * 2100}
        yield {
            "type": "WordBoundary",
            "text": "Nepal",
            "offset": 10_000_000,
            "duration": 2_500_000,
        }


class VoiceTimingTests(unittest.TestCase):
    def test_edge_tts_ticks_convert_to_seconds(self):
        timing = voice._word_timing({
            "text": "Nepal",
            "offset": 12_500_000,
            "duration": 3_000_000,
        })

        self.assertEqual(timing, {"word": "Nepal", "start": 1.25, "end": 1.55})

    def test_invalid_word_boundary_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid word boundary"):
            voice._word_timing({
                "text": "Nepal",
                "offset": 20_000_000,
                "duration": -1,
            })

    def test_scene_synthesis_returns_streamed_word_boundaries(self):
        FakeCommunicate.boundaries.clear()
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.object(voice.edge_tts, "Communicate", FakeCommunicate):
                paths, timings = voice.synthesize_scenes_with_boundaries(["Nepal"], temp_dir)

            self.assertTrue(Path(paths[0]).is_file())
            self.assertEqual(timings[0], [{"word": "Nepal", "start": 1.0, "end": 1.25}])
            self.assertEqual(FakeCommunicate.boundaries, ["WordBoundary"])


if __name__ == "__main__":
    unittest.main()
