"""Long-form quiz: planning, timeline, metadata, sounds, schedule guard, workflow, renderer wiring."""
import datetime as dt
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import geopandas as gpd
import yaml

from src.geography.flag_manager import FlagManager
from src.long import meta, plan
from src.quiz.country_pool import build_pool
from src.rank import audio
from src.rank.geo import CountryIndex
from src.rendering.capture import split_ranges

INDEX = CountryIndex()
FLAGS = FlagManager("assets/flags")
POOL = build_pool(gpd.read_file("data/countries/ne_110m_admin_0_countries.geojson"))
FULL = {m["id"]: m["n"] for m in plan.MODES}


def make(counts=FULL, seed=1, episode=1):
    tmp = Path(tempfile.mkdtemp()) / "q.json"
    chosen = plan.select_countries(POOL, INDEX, counts, tmp, random.Random(seed))
    return chosen, plan.build_manifest(chosen, INDEX, FLAGS, lambda p: p, episode=episode)


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chosen, cls.m = make()

    def test_fifty_unique_countries_in_four_levels(self):
        qs = self.m["questions"]
        self.assertEqual(len(qs), 50)
        self.assertEqual(len({q["a3"] if "a3" in q else q["iso_a3"] for q in qs}), 50)
        self.assertEqual([sum(q["difficulty"] == d for q in qs) for d in ("easy", "medium", "hard", "impossible")], [15, 15, 12, 8])
        order = [q["difficulty"] for q in qs]
        self.assertEqual(order, sorted(order, key=["easy", "medium", "hard", "impossible"].index))   # easy -> impossible

    def test_territories_and_non_countries_are_never_asked(self):
        for seed in range(25):
            chosen, _ = make(seed=seed)
            self.assertFalse({c["a3"] for c in chosen} & plan.EXCLUDE)

    def test_video_is_longer_than_five_minutes(self):
        self.assertGreaterEqual(self.m["video"]["duration"], 300)
        plan.check_length(self.m)
        _, short = make({"easy": 2, "medium": 2, "hard": 1, "impossible": 1})
        with self.assertRaises(RuntimeError):
            plan.check_length(short)

    def test_every_question_gives_exactly_three_seconds(self):
        for q in self.m["questions"]:
            self.assertAlmostEqual(q["reveal"] - q["arrive"], 3.0, places=2)
            self.assertAlmostEqual(q["end"] - q["reveal"], plan.REVEAL, places=2)
            self.assertLess(q["fly_start"], q["arrive"])

    def test_timeline_is_contiguous_and_ordered(self):
        segs = [s for s in self.m["segments"] if s["type"] != "questions"]
        self.assertEqual([s["type"] for s in segs],
                         ["hook", "title", "howto", "ready", "mode", "mode", "mode", "mode", "outro"])
        self.assertEqual(segs[0]["t0"], 0)
        self.assertAlmostEqual(segs[-1]["t1"], self.m["video"]["duration"], places=2)
        qs = self.m["questions"]
        for a, b in zip(qs, qs[1:]):
            gap = b["fly_start"] - a["end"]
            expected = plan.MODE_CARD if a["difficulty"] != b["difficulty"] else 0.0   # a level card between levels only
            self.assertAlmostEqual(gap, expected, places=2)
        for md in self.m["modes"]:
            first = [q for q in qs if q["difficulty"] == md["id"]][0]
            self.assertAlmostEqual(first["fly_start"], md["t0"] + plan.MODE_CARD, places=2)   # card, then questions
        self.assertAlmostEqual(qs[-1]["end"], self.m["outro_start"], places=2)

    def test_hook_uses_five_hard_or_impossible_silhouettes(self):
        qs = self.m["questions"]
        self.assertEqual(len(self.m["teasers"]), plan.TEASERS)
        self.assertTrue(all(qs[i]["difficulty"] in ("hard", "impossible") for i in self.m["teasers"]))

    def test_chapters_follow_youtube_rules(self):
        ch = plan.chapters(self.m)
        self.assertEqual(ch[0][0], 0)
        self.assertGreaterEqual(len(ch), 3)
        self.assertTrue(all(b[0] - a[0] >= 10 for a, b in zip(ch, ch[1:])))        # every chapter >= 10 s
        self.assertEqual(plan.format_time(125), "2:05")

    def test_rotation_is_least_recently_used(self):
        tmp = Path(tempfile.mkdtemp()) / "state.json"
        eps = []
        for ep in range(3):
            chosen = plan.select_countries(POOL, INDEX, FULL, tmp, random.Random(ep))
            plan.remember(chosen, POOL, tmp)
            eps.append({d: {c["a3"] for c in chosen if c["difficulty"] == d} for d in FULL})
        sizes = {d: len([a for a in POOL[d] if a in INDEX.by_a3 and a not in plan.EXCLUDE]) for d in FULL}
        for d in FULL:
            if 3 * FULL[d] <= sizes[d]:                              # pool big enough: no repeat at all in 3 episodes
                self.assertFalse(eps[0][d] & eps[1][d] or eps[0][d] & eps[2][d] or eps[1][d] & eps[2][d], d)
            else:                                                     # pool too small: never repeat the PREVIOUS episode
                self.assertFalse(eps[1][d] & eps[2][d], f"{d}: episode 3 repeated countries from episode 2")
                self.assertFalse(eps[0][d] & eps[1][d], d)

    def test_selection_is_pure_until_remember_is_called(self):
        tmp = Path(tempfile.mkdtemp()) / "state.json"
        plan.select_countries(POOL, INDEX, FULL, tmp, random.Random(1))
        self.assertFalse(tmp.exists())                                # dry run / failed upload burns nothing

    def test_a_tier_that_runs_dry_starts_a_new_cycle(self):
        tmp = Path(tempfile.mkdtemp()) / "state.json"
        for ep in range(8):                                          # far more than the pools hold
            chosen = plan.select_countries(POOL, INDEX, FULL, tmp, random.Random(ep))
            plan.remember(chosen, POOL, tmp)
            self.assertEqual(len(chosen), 50)


class MetaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.m = make(episode=3)

    def test_title_and_limits(self):
        for ep in range(1, 9):
            t = meta.title(ep, 50)
            self.assertLessEqual(len(t), 100)
            self.assertIn("50", t)
            self.assertIn(f"#{ep}", t)

    def test_description_has_chapters_howto_and_every_answer(self):
        d = meta.description(self.m)
        self.assertLessEqual(len(d), 5000)
        self.assertIn("\n0:00 Intro and how it works\n", d)
        self.assertIn("HOW IT WORKS", d)
        self.assertIn("Comment your score", d)
        for q in self.m["questions"]:
            self.assertIn(q["name"], d)
        self.assertEqual(sum(1 for line in d.splitlines() if re.match(r"^\d+:\d\d ", line)), len(plan.chapters(self.m)))

    def test_tags_fit_youtube_limit(self):
        self.assertLessEqual(sum(len(t) + 1 for t in meta.tags()), 500)


class SoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.m = make()
        cls.ev = audio.long_sfx_events(cls.m)

    def test_only_two_meme_clips_each_with_a_reason(self):
        memes = [(round(t, 1), n) for t, n, *_ in self.ev if n in audio.MEME_FOR.values()]
        self.assertEqual(sorted(n for _, n in memes), ["chin_tapak_dum_dum", "moye_moye"])
        impossible = [md for md in self.m["modes"] if md["id"] == "impossible"][0]
        fail = [t for t, n in memes if n == "moye_moye"][0]
        self.assertTrue(impossible["t0"] <= fail <= impossible["t0"] + plan.MODE_CARD)       # on the Impossible card
        celebrate = [t for t, n in memes if n == "chin_tapak_dum_dum"][0]
        self.assertGreaterEqual(celebrate, self.m["outro_start"])                            # only at the finish

    def test_three_ticks_and_a_chime_per_question(self):
        for q in self.m["questions"]:
            ticks = [t for t, n, *_ in self.ev if n == "tick" and q["arrive"] - 0.01 <= t < q["reveal"]]
            self.assertEqual(len(ticks), 3, q["name"])
            dings = [t for t, n, *_ in self.ev if n == "ding" and abs(t - q["reveal"]) < 0.01]
            self.assertEqual(len(dings), 1)

    def test_events_are_inside_the_video_and_loadable(self):
        d = self.m["video"]["duration"]
        for t, n, g in self.ev:
            self.assertTrue(0 <= t < d, (t, n))
            self.assertTrue(audio._asset(n) is not None or n in audio.SFX_RECIPES, n)
            self.assertTrue(0 < g <= 1.0)

    def test_deterministic(self):
        self.assertEqual(self.ev, audio.long_sfx_events(self.m))

    def test_long_music_is_its_own_smooth_folder_only(self):
        base = ROOT / "assets" / "music"
        self.assertTrue(audio._tracks(base / "long"), "put your smooth track in assets/music/long/")
        picks = {audio.pick_music(base, f"s{i}", "long", own_only=True).parent.name for i in range(50)}
        self.assertEqual(picks, {"long"})                              # never the energetic shared/rank tracks

    def test_mix_without_ducking_runs_and_matches_the_video_length(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=160x90:d=7:r=10",
                            "-pix_fmt", "yuv420p", str(d / "v.mp4")], check=True)
            sfx = audio.build_sfx_wav([(1.0, "tick", 0.7), (2.0, "ding", 0.6), (4.0, "boom", 0.8)], 7.0, d / "s.wav", d / "c")
            music = audio.pick_music(ROOT / "assets" / "music", "t", "long", own_only=True)
            out = audio.final_mix(d / "v.mp4", music, sfx, d / "o.mp4", music_vol=0.32, duck=False)
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                                       capture_output=True, text=True).stdout)
            self.assertAlmostEqual(dur, 7.0, delta=0.2)


class ScheduleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("long_due", ROOT / "tools" / "long_due.py")
        cls.due = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.due)

    def at(self, hours_ago, **kw):
        now = dt.datetime(2026, 12, 20, 7, 30, tzinfo=dt.timezone.utc)
        last = (now - dt.timedelta(hours=hours_ago)).isoformat()
        return self.due.evaluate({"last_published": last}, now, 60, **kw)[0]

    def test_one_video_every_three_days(self):
        # daily 07:30 checks after a video published at ~09:00: +22.5 h, +46.5 h, +70.5 h
        self.assertEqual([self.at(h) for h in (22.5, 46.5, 70.5)], [False, False, True])
        self.assertTrue(self.at(60.0))
        self.assertFalse(self.at(59.9))

    def test_first_run_and_force(self):
        now = dt.datetime.now(dt.timezone.utc)
        self.assertTrue(self.due.evaluate({}, now, 60)[0])
        self.assertTrue(self.at(1, force=True))

    def test_naive_timestamps_are_treated_as_utc(self):
        now = dt.datetime(2026, 12, 20, 7, 30, tzinfo=dt.timezone.utc)
        self.assertTrue(self.due.evaluate({"last_published": "2026-12-16T09:00:00"}, now, 60)[0])

    def test_script_writes_github_output_without_any_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            st, out = Path(d) / "long.json", Path(d) / "out.txt"
            st.write_text(json.dumps({"last_published": dt.datetime.now(dt.timezone.utc).isoformat()}))
            env = dict(os.environ, GITHUB_OUTPUT=str(out))
            subprocess.run([sys.executable, str(ROOT / "tools" / "long_due.py"), "--state", str(st)], env=env, check=True)
            self.assertIn("due=false", out.read_text())
            subprocess.run([sys.executable, str(ROOT / "tools" / "long_due.py"), "--state", str(st), "--force"], env=env, check=True)
            self.assertIn("due=true", out.read_text())

    def test_workflow_guard_runs_first_and_gates_the_heavy_steps(self):
        wf = yaml.safe_load((ROOT.parent / ".github" / "workflows" / "long.yml").read_text())
        on = wf.get("on") or wf.get(True)
        self.assertEqual(on["schedule"], [{"cron": "30 7 * * *"}])                   # daily check, 3-day cadence in code
        self.assertTrue({"force", "dry_run", "counts"} <= set(on["workflow_dispatch"]["inputs"]))
        steps = wf["jobs"]["quiz"]["steps"]
        names = [s.get("name", s.get("uses")) for s in steps]
        self.assertEqual(steps[0]["uses"].split("@")[0], "actions/checkout")
        self.assertEqual(steps[1]["id"], "due")
        heavy = [s for s in steps[2:] if "Save state" not in s.get("name", "")]
        self.assertTrue(all("steps.due.outputs.due" in s.get("if", "") for s in heavy), names)
        self.assertGreaterEqual(wf["jobs"]["quiz"]["timeout-minutes"], 240)


class RenderWiringTests(unittest.TestCase):
    def test_frame_ranges_cover_every_frame_once(self):
        for total, w in ((8832, 4), (8833, 3), (7, 4), (3, 8)):
            r = split_ranges(total, w)
            self.assertEqual((r[0][0], r[-1][1]), (0, total))
            self.assertTrue(all(a[1] == b[0] for a, b in zip(r, r[1:])))

    def test_every_element_id_used_by_the_page_script_exists(self):
        html = (ROOT / "web" / "long.html").read_text(encoding="utf-8")
        ids = set(re.findall(r'id="([A-Za-z0-9_]+)"', html))
        used = set(re.findall(r'\$\("([A-Za-z0-9_]+)"\)', html))
        used |= {"g_" + g for g in re.findall(r'only\("([a-z]+)"\)', html)}
        used |= {f"{p}{i}" for p in ("st", "lv", "sc", "o") for i in range(1, 5) if f'$("{p}" + i)' in html}
        self.assertEqual(sorted(used - ids), [], "page script uses ids that are not in the HTML")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_page_javascript_parses(self):
        html = (ROOT / "web" / "long.html").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "page.js"
            f.write_text(re.findall(r"<script>(.*?)</script>", html, re.S)[-1])
            r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_default_resolution_and_landscape(self):
        _, m = make({"easy": 1, "medium": 1, "hard": 1, "impossible": 1})
        self.assertEqual((m["video"]["width"], m["video"]["height"]), (1920, 1080))


if __name__ == "__main__":
    unittest.main()
