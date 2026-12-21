"""Meme/hype sounds: right clip in the right place, never random. Music selection and mix fitting."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from src.rank import audio

MEMES = set(audio.MEME_FOR.values())


def rank_manifest(n=25, surprises=()):
    items = []
    t = 0.0
    for k in range(n):
        rank = n - k
        tier = 0 if rank > 20 else 1 if rank > 15 else 2 if rank > 10 else 3 if rank > 6 else 4 if rank > 3 else 5
        items.append({"rank": rank, "tier": tier, "name": f"C{rank}", "travel_start": t, "arrive": t + 0.7,
                      "leave": t + 2.0, "surprise": rank in surprises})
        t += 2.0
    return {"items": items}


def memes_in(events):
    return [(round(t, 2), name) for t, name, *_ in events if name in MEMES]


class RankPlacementTests(unittest.TestCase):
    def test_default_has_exactly_one_meme_the_celebration_on_number_one(self):
        m = rank_manifest()
        memes = memes_in(audio.rank_sfx_events(m))
        self.assertEqual([n for _, n in memes], ["chin_tapak_dum_dum"])
        arrive1 = [i for i in m["items"] if i["rank"] == 1][0]["arrive"]
        self.assertGreater(memes[0][0], arrive1)                      # after the landing, not before

    def test_surprise_reaction_only_on_flagged_entries_max_two_never_number_one(self):
        m = rank_manifest(surprises={14, 9, 6, 1})                    # four flagged, one of them #1
        ev = audio.rank_sfx_events(m)
        react = [t for t, n, *_ in ev if n == MEME_FOR["surprise"]]
        self.assertEqual(len(react), audio.MAX_SURPRISES)
        arrivals = {i["rank"]: i["arrive"] for i in m["items"]}
        for t in react:
            self.assertTrue(any(abs(t - arrivals[r] - 0.14) < 1e-6 for r in (14, 9, 6)))   # only flagged, not #1
        self.assertEqual(len(memes_in(ev)), audio.MAX_SURPRISES + 1)  # + the #1 celebration

    def test_no_randomness(self):
        m = rank_manifest(surprises={14})
        self.assertEqual(audio.rank_sfx_events(m), audio.rank_sfx_events(m))
        self.assertNotIn("import random", Path("src/rank/audio.py").read_text().split("def pick_music")[0].split("def rank_sfx_events")[1])

    def test_boom_on_two_and_three_and_drop_lands_on_number_one(self):
        m = rank_manifest()
        ev = audio.rank_sfx_events(m)
        arrivals = {i["rank"]: i["arrive"] for i in m["items"]}
        booms = sorted(round(t, 2) for t, n, *_ in ev if n == "boom")
        self.assertEqual(booms, sorted([round(arrivals[3] - 0.02, 2), round(arrivals[2] - 0.02, 2)]))
        drop = [t for t, n, *_ in ev if n == "bassdrop"][0]
        self.assertAlmostEqual(drop + 0.70, arrivals[1], places=2)    # the drop (0.7 s into the clip) hits on arrival

    def test_chime_when_tier_steps_up(self):
        m = rank_manifest()
        dings = [t for t, n, *_ in audio.rank_sfx_events(m) if n == "ding"]
        steps = sum(1 for a, b in zip(m["items"], m["items"][1:]) if b["tier"] > a["tier"])
        self.assertEqual(len(dings), steps)


MEME_FOR = audio.MEME_FOR


class FamousAndGuessPlacementTests(unittest.TestCase):
    def test_famous_only_the_finale_gets_a_meme(self):
        items = [{"travel_start": k * 2.0, "arrive": k * 2.0 + 0.6, "people": [{}] * (3 if k == 2 else 1)} for k in range(8)]
        ev = audio.famous_sfx_events({"items": items})
        self.assertEqual([n for _, n in memes_in(ev)], ["chin_tapak_dum_dum"])
        self.assertGreater(memes_in(ev)[0][0], items[-1]["arrive"])
        self.assertEqual(sum(1 for _, n, *_ in ev if n == "ding"), 1)           # the 3-star country, not the finale

    def test_guess_sad_hook_only_on_impossible_reveal(self):
        qs = [{"difficulty": d} for d in ["easy"] * 4 + ["medium"] * 3 + ["hard"] * 2 + ["impossible"]]
        reveals = [3.0 + 4 * i for i in range(10)]
        ev = audio.guess_extra_events({"questions": qs}, reveals)
        memes = memes_in(ev)
        self.assertEqual([n for _, n in memes], ["moye_moye"])
        self.assertAlmostEqual(memes[0][0], reveals[9] + 0.45, places=2)

    def test_guess_without_impossible_question_has_no_meme(self):
        qs = [{"difficulty": "easy"}] * 5
        self.assertEqual(memes_in(audio.guess_extra_events({"questions": qs}, [1, 2, 3, 4, 5])), [])

    def test_every_sound_name_can_be_loaded(self):
        names = set()
        names |= {n for _, n, *_ in audio.rank_sfx_events(rank_manifest(surprises={14}))}
        names |= {n for _, n, *_ in audio.famous_sfx_events({"items": [{"travel_start": 0, "arrive": 1, "people": [{}] * 3}] * 3})}
        names |= {n for _, n, *_ in audio.guess_extra_events({"questions": [{"difficulty": "impossible"}]}, [1.0])}
        for n in names:
            self.assertTrue(audio._asset(n) is not None or n in audio.SFX_RECIPES, f"no sound for {n!r}")


class AssetTests(unittest.TestCase):
    def read(self, p):
        with wave.open(str(p)) as w:
            return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768, w.getframerate()

    def test_celebration_surprise_and_fail_clips_are_short_clean_and_loud_enough(self):
        for role, name in audio.MEME_FOR.items():
            x, sr = self.read(audio.ASSETS / "meme" / f"{name}.wav")
            self.assertEqual(sr, 48000)
            self.assertLessEqual(len(x) / sr, 3.6, name)                 # short clips only
            self.assertLess(float(np.abs(x).max()), 0.999, f"{name} clips")
            rms = 20 * np.log10(np.sqrt((x ** 2).mean()))
            self.assertTrue(-18 < rms < -9, f"{name} average level {rms:.1f} dBFS")

    def test_synth_effects_exist(self):
        for n in ("boom", "airhorn", "riser", "bassdrop", "ding"):
            self.assertTrue((audio.ASSETS / "synth" / f"{n}.wav").exists(), n)


class MusicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        for rel in ("famous/f1.m4a", "rank/r1.m4a", "shared/s1.mp3", "loose.mp3", "placeholder.mp3", "notes.txt"):
            (d / rel).parent.mkdir(exist_ok=True)
            (d / rel).write_bytes(b"x")
        self.d = d

    def tearDown(self):
        self.tmp.cleanup()

    def test_kind_folder_is_preferred_most_of_the_time(self):
        picks = [audio.pick_music(self.d, f"s{i}", "famous").name for i in range(300)]
        share = picks.count("f1.m4a") / len(picks)
        self.assertTrue(0.7 < share < 0.9, share)
        self.assertNotIn("placeholder.mp3", picks)
        self.assertNotIn("notes.txt", picks)

    def test_tracks_made_for_one_kind_are_never_used_for_another(self):
        for kind in ("guess", "famous", "rank"):
            picks = {audio.pick_music(self.d, f"s{i}", kind).name for i in range(300)}
            self.assertLessEqual(picks, {"s1.mp3", "loose.mp3", "f1.m4a" if kind == "famous" else "r1.m4a" if kind == "rank" else ""})
        self.assertNotIn("f1.m4a", {audio.pick_music(self.d, f"s{i}", "rank").name for i in range(300)})
        self.assertNotIn("r1.m4a", {audio.pick_music(self.d, f"s{i}", "guess").name for i in range(300)})

    def test_without_any_universal_track_a_kind_still_gets_music(self):
        with tempfile.TemporaryDirectory() as e:
            e = Path(e)
            (e / "rank").mkdir()
            (e / "rank" / "only.m4a").write_bytes(b"x")
            self.assertEqual(audio.pick_music(e, "x", "famous").name, "only.m4a")   # better than silence

    def test_deterministic_per_seed_and_empty_folder_is_none(self):
        self.assertEqual(audio.pick_music(self.d, "x", "rank"), audio.pick_music(self.d, "x", "rank"))
        with tempfile.TemporaryDirectory() as e:
            self.assertIsNone(audio.pick_music(Path(e), "x", "rank"))

    def test_real_music_folders(self):
        base = ROOT / "assets" / "music"
        self.assertTrue(audio._tracks(base / "shared"), "famous and guess videos need a shared track")
        self.assertTrue(audio._tracks(base / "rank"))
        self.assertTrue(audio._tracks(base / "famous"), "the famous videos keep their Chipi-Chipi background track")
        everything = audio._tracks(base) + audio._tracks(base / "shared") + audio._tracks(base / "rank")
        names = " ".join(p.name.lower() for p in everything)
        self.assertNotIn("lofi", names)
        self.assertNotIn("boba", names)
        self.assertNotIn("chipi", names)                                  # ...and it is never offered to other types
        for kind in ("famous", "guess", "rank"):                          # every kind always gets a track
            self.assertIsNotNone(audio.pick_music(base, "x", kind))
        for kind in ("guess", "rank", None):
            picks = {audio.pick_music(base, f"s{i}", kind).name for i in range(200)}
            self.assertFalse(any("chipi" in n.lower() for n in picks), kind)
        famous = [audio.pick_music(base, f"s{i}", "famous").name for i in range(300)]
        self.assertTrue(0.7 < sum("chipi" in n.lower() for n in famous) / len(famous) < 0.9)

    def test_fit_filter_slows_a_slightly_short_track_and_loops_the_rest(self):
        self.assertTrue(audio.music_fit_filter(54.0, 56.7).startswith("atempo=0.95"))
        self.assertEqual(audio.music_fit_filter(26.0, 26.0), "")          # already fits
        self.assertEqual(audio.music_fit_filter(20.0, 27.0), "")          # too short to stretch: loop
        self.assertEqual(audio.music_fit_filter(60.0, 40.0), "")          # longer: trimmed + faded


class MixTests(unittest.TestCase):
    def test_final_mix_with_two_sfx_tracks_and_a_shorter_music_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=180x320:d=8:r=10",
                            "-pix_fmt", "yuv420p", str(d / "v.mp4")], check=True)
            a = audio.build_sfx_wav([(1.0, "pop", 0.6), (3.0, "boom", 0.8)], 8.0, d / "a.wav", d / "c")
            b = audio.build_sfx_wav([(5.0, MEME_FOR["celebrate"], 1.0)], 8.0, d / "b.wav", d / "c")
            music = audio.pick_music(ROOT / "assets" / "music", "mix-test", "famous")
            out = audio.final_mix(d / "v.mp4", music, [a, b], d / "o.mp4", music_vol=0.5)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                       capture_output=True, text=True).stdout)
            self.assertAlmostEqual(dur, 8.0, delta=0.15)
            r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "ebur128", "-f", "null", "-"],
                               capture_output=True, text=True).stderr
            lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])
            self.assertTrue(-16 < lufs < -11, lufs)


if __name__ == "__main__":
    unittest.main()
