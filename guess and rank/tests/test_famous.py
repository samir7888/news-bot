"""Offline tests for the "famous from each country" video (no network, no browser)."""
import os, sys, tempfile, unittest
from pathlib import Path

os.environ["FAMOUS_FAKE_IMAGES"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.chdir(Path(__file__).resolve().parent.parent)

from PIL import Image, ImageDraw

from src.famous import content, images, topics
from src.geography.flag_manager import FlagManager
from src.rank.geo import CountryIndex


class TopicTests(unittest.TestCase):
    def test_least_recently_used_rotation(self):
        order = []
        seen = []
        for _ in topics.CATEGORIES:
            c = topics.pick(order)
            seen.append(c["id"])
            order.append(c["id"])
        self.assertEqual(sorted(seen), sorted(c["id"] for c in topics.CATEGORIES))
        self.assertEqual(topics.pick(order)["id"], seen[0])

    def test_forced_known_and_free_text(self):
        self.assertEqual(topics.pick([], "Singers")["id"], "singers")
        free = topics.pick([], "Best Beaches")
        self.assertEqual(free["label"], "BEST BEACHES")
        self.assertEqual(free["kind"], "person")


class ImageTests(unittest.TestCase):
    def test_transparent_detection(self):
        solid = Image.new("RGB", (400, 600), (10, 10, 10))
        cut = Image.new("RGBA", (400, 600), (0, 0, 0, 0))
        ImageDraw.Draw(cut).ellipse((100, 100, 300, 500), fill=(255, 0, 0, 255))
        self.assertEqual(images.transparent_ratio(solid), 0.0)
        self.assertGreater(images.transparent_ratio(cut), 0.4)

    def test_sticker_crops_and_adds_outline(self):
        cut = Image.new("RGBA", (800, 1200), (0, 0, 0, 0))
        ImageDraw.Draw(cut).rectangle((300, 200, 500, 900), fill=(200, 30, 30, 255))
        st = images.sticker(cut)
        self.assertLess(st.width, 400)                       # cropped to the subject (+ outline)
        self.assertGreater(st.height, 700)
        edge = st.getpixel((st.width // 2, 16))              # inside the outline ring: opaque white
        self.assertGreater(edge[3], 200)
        self.assertGreater(min(edge[:3]), 240)

    def test_card_is_rounded_with_fixed_ratio(self):
        c = images.card(Image.new("RGB", (900, 700), (30, 90, 160)))
        self.assertAlmostEqual((c.height - 24) / (c.width - 24), 1.5, places=1)
        self.assertEqual(c.getpixel((0, 0))[3], 0)           # transparent rounded corner

    def test_get_cutout_caches_and_names_file(self):
        with tempfile.TemporaryDirectory() as d:
            cat = topics.BY_ID["footballers"]
            p1 = images.get_cutout({"name": "Lionel Messi"}, cat, Path(d))
            p2 = images.get_cutout({"name": "Lionel Messi"}, cat, Path(d))
            self.assertTrue(p1.exists())
            self.assertEqual(p1, p2)
            self.assertEqual(Image.open(p1).mode, "RGBA")


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cat = topics.BY_ID["footballers"]

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, out, n=12):
        return content.build_manifest(out, self.cat, 3, n, CountryIndex(), FlagManager("assets/flags"),
                                      Path(self.tmp.name), lambda p: "/x/" + Path(p).name)

    def test_sample_manifest_and_timeline(self):
        m = self.build(content.sample())
        self.assertEqual(m["topic"]["part"], 3)
        items = m["items"]
        self.assertEqual(len(items), 12)
        self.assertEqual(items[1]["name"], "England")        # nation name kept for display, map = GBR
        self.assertEqual(items[1]["iso_a3"], "GBR")
        prev = 0.0
        for it in items:
            self.assertGreaterEqual(it["travel_start"], prev - 1e-6)
            self.assertLess(it["travel_start"], it["arrive"])
            self.assertLess(it["arrive"], it["leave"])
            prev = it["leave"]
            self.assertTrue(1 <= len(it["people"]) <= 3)
        self.assertAlmostEqual(m["outro_start"], items[-1]["leave"], places=2)
        self.assertLess(m["video"]["duration"], 60)

    def test_unknown_and_duplicate_countries_are_skipped(self):
        out = content.sample()
        out.countries.insert(0, content.CountryOut(country="Atlantis", iso_a3="ATL",
                                                   items=[content.Item(name="Nobody", search_query="x")]))
        out.countries.append(content.CountryOut(country="France", iso_a3="FRA",
                                                items=[content.Item(name="Zinedine Zidane", search_query="x")]))
        m = self.build(out)
        names = [i["name"] for i in m["items"]]
        self.assertNotIn("Atlantis", names)
        self.assertEqual(names.count("France"), 1)

    def test_too_few_usable_countries_fails_loudly(self):
        out = content.sample()
        out.countries = out.countries[:3]
        with self.assertRaises(RuntimeError):
            self.build(out)

    def test_series_state_roundtrip(self):
        old = content.STATE_FILE
        content.STATE_FILE = Path(self.tmp.name) / "famous.json"
        try:
            st = content.load_state()
            st["parts"]["footballers"] = 4
            st["used"]["footballers"] = ["A", "B"]
            content.save_state(st)
            again = content.load_state()
            self.assertEqual(again["parts"]["footballers"], 4)
            self.assertIn("NEVER repeat", content.build_prompt(self.cat, 14, again["used"]["footballers"], 5))
            self.assertIn("Part 5", content.build_prompt(self.cat, 14, [], 5))
        finally:
            content.STATE_FILE = old


class RoundRobinTests(unittest.TestCase):
    def test_three_way_rotation(self):
        import autopilot
        k = autopilot.KINDS
        seq, last = [], None
        for _ in range(6):
            last = k[(k.index(last) + 1) % len(k)] if last in k else k[0]
            seq.append(last)
        self.assertEqual(seq, ["guess", "rank", "famous", "guess", "rank", "famous"])


if __name__ == "__main__":
    unittest.main()
