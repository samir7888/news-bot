"""Facebook Reels upload: the Graph API is mocked (no network)."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import autopilot
from src.publish import facebook


class Resp:
    def __init__(self, data=None, status=200):
        self._d, self.status_code = data if data is not None else {}, status
        self.ok = status < 400
        self.text = str(self._d)

    def json(self):
        return self._d


def err(code, msg="boom", status=400, sub=None):
    return Resp({"error": {"message": msg, "code": code, "error_subcode": sub}}, status)


class FakeGraph:
    """Records calls and plays back scripted responses."""

    def __init__(self, post_script, get_script=None):
        self.posts, self.gets = [], []
        self.post_script, self.get_script = list(post_script), list(get_script or [])

    def post(self, url, **kw):
        body = kw.get("data")
        if hasattr(body, "read"):
            kw = dict(kw, data=body.read())      # consume the upload stream like requests would
        self.posts.append((url, kw))
        r = self.post_script.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def get(self, url, **kw):
        self.gets.append((url, kw))
        return self.get_script.pop(0)


class FacebookCase(unittest.TestCase):
    def setUp(self):
        self.env = {k: os.environ.get(k) for k in ("FB_PAGE_ID", "FB_PAGE_ACCESS_TOKEN", "FB_ENABLED", "FB_CTA", "FB_API_VERSION")}
        os.environ.update(FB_PAGE_ID="123456789", FB_PAGE_ACCESS_TOKEN="PAGE_TOKEN")
        os.environ.pop("FB_ENABLED", None)
        os.environ.pop("FB_API_VERSION", None)
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "v.mp4"
        self.video.write_bytes(b"\x00" * 4096 + b"VIDEO")
        self.saved = (requests.post, requests.get, facebook.time.sleep, facebook.video_seconds)
        facebook.time.sleep = lambda s: None
        facebook.video_seconds = lambda p: 30.0

    def tearDown(self):
        requests.post, requests.get, facebook.time.sleep, facebook.video_seconds = self.saved
        for k, v in self.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.tmp.cleanup()

    def install(self, g):
        requests.post, requests.get = g.post, g.get
        return g

    OK_POSTS = lambda self: [Resp({"video_id": "9001", "upload_url": "https://rupload.facebook.com/video-upload/v23.0/9001"}),
                             Resp({"success": True}), Resp({"success": True, "post_id": "1_2"})]


class CaptionTests(FacebookCase):
    def test_title_becomes_hook_and_shorts_tag_is_removed(self):
        c = facebook.build_caption("Famous Footballers From Each Country (Part 2) #shorts",
                                   "Which country has the best?\n\nIn this video:\nFrance: Mbappe\n\n#shorts #geography #football",
                                   ["world cup", "football players"])
        self.assertTrue(c.startswith("Famous Footballers From Each Country (Part 2)\n\n"))
        self.assertNotIn("#shorts", c.lower())
        self.assertIn("France: Mbappe", c)
        self.assertTrue(c.rstrip().endswith("#Reels"))

    def test_hashtags_are_few_unique_and_camelcased(self):
        tags = facebook.hashtags("#geography #Geography #countries", ["world cup", "football", "a b c d e", "x" * 40])
        self.assertLessEqual(len(tags), facebook.MAX_HASHTAGS)
        self.assertEqual(len({t.lower() for t in tags}), len(tags))
        self.assertIn("#WorldCup", tags)
        self.assertNotIn("#shorts", [t.lower() for t in tags])
        self.assertEqual(tags[-1], "#Reels")

    def test_long_description_is_trimmed_cleanly_under_the_limit(self):
        desc = "\n".join(f"Country {i}: Some Famous Person Number {i}" for i in range(400))
        c = facebook.build_caption("Title #shorts", desc, ["geography"])
        self.assertLessEqual(len(c), facebook.MAX_CAPTION)
        self.assertTrue(c.rstrip().endswith("#Reels"))                  # hashtags survive trimming
        self.assertIn("Follow this page", c)                            # CTA survives trimming

    def test_cta_default_custom_and_off(self):
        os.environ["FB_CTA"] = ""                       # GitHub passes an unset variable as "" -> default
        self.assertIn("Follow this page", facebook.build_caption("T", "d", []))
        os.environ["FB_CTA"] = "Join us!"
        self.assertIn("Join us!", facebook.build_caption("T", "d", []))
        os.environ["FB_CTA"] = "none"
        self.assertNotIn("Follow this page", facebook.build_caption("T", "d", []))

    def test_subscribe_lines_from_youtube_are_dropped(self):
        c = facebook.build_caption("T", "Nice video\nSubscribe for more!\nLike and subscribe", [])
        self.assertNotIn("ubscribe", c)


class ConfigTests(FacebookCase):
    def test_configured_needs_both_secrets_and_respects_off_switch(self):
        self.assertTrue(facebook.configured())
        os.environ["FB_PAGE_ID"] = ""
        self.assertFalse(facebook.configured())
        os.environ["FB_PAGE_ID"] = "1"
        os.environ["FB_ENABLED"] = "0"
        self.assertFalse(facebook.configured())


class PublishFlowTests(FacebookCase):
    def test_three_phase_flow_with_correct_requests(self):
        g = self.install(FakeGraph(self.OK_POSTS(), [Resp({"status": {"video_status": "processing"}}),
                                                     Resp({"status": {"video_status": "ready",
                                                                      "publishing_phase": {"status": "complete"}}})]))
        out = facebook.publish_reel(self.video, "Title #shorts", "Body text\n#geography", ["maps"])
        self.assertEqual(out, {"video_id": "9001", "url": "https://www.facebook.com/reel/9001", "status": "published"})
        start, upload, finish = g.posts
        self.assertEqual(start[0], "https://graph.facebook.com/v23.0/123456789/video_reels")
        self.assertEqual(start[1]["data"], {"upload_phase": "start", "access_token": "PAGE_TOKEN"})
        self.assertEqual(upload[0], "https://rupload.facebook.com/video-upload/v23.0/9001")
        self.assertEqual(upload[1]["headers"], {"Authorization": "OAuth PAGE_TOKEN", "offset": "0",
                                                "file_size": str(self.video.stat().st_size)})
        self.assertEqual(upload[1]["data"], self.video.read_bytes())          # the real file bytes are sent
        d = finish[1]["data"]
        self.assertEqual((d["upload_phase"], d["video_state"], d["video_id"]), ("finish", "PUBLISHED", "9001"))
        self.assertTrue(d["description"].startswith("Title\n\n"))
        self.assertEqual(len(g.gets), 2)                                     # polled until ready

    def test_api_version_is_configurable(self):
        os.environ["FB_API_VERSION"] = "v25.0"
        g = self.install(FakeGraph(self.OK_POSTS(), [Resp({"status": {"video_status": "ready"}})]))
        facebook.publish_reel(self.video, "T", "d", [])
        self.assertIn("/v25.0/", g.posts[0][0])

    def test_expired_token_gives_a_helpful_message_and_is_not_retried(self):
        g = self.install(FakeGraph([err(190, "Error validating access token: Session has expired", 401)]))
        with self.assertRaises(facebook.FacebookError) as cm:
            facebook.publish_reel(self.video, "T", "d", [])
        self.assertIn("get_facebook_token.py", str(cm.exception))
        self.assertEqual(len(g.posts), 1)                                    # no blind retry on API errors

    def test_missing_permission_hint(self):
        self.install(FakeGraph([err(200, "(#200) permissions error", 403)]))
        with self.assertRaises(facebook.FacebookError) as cm:
            facebook.publish_reel(self.video, "T", "d", [])
        self.assertIn("publish_video", str(cm.exception))

    def test_network_errors_on_start_are_retried(self):
        g = self.install(FakeGraph([requests.ConnectionError("down"), requests.Timeout("slow")] + self.OK_POSTS(),
                                   [Resp({"status": {"video_status": "ready"}})]))
        out = facebook.publish_reel(self.video, "T", "d", [])
        self.assertEqual(out["status"], "published")
        self.assertEqual(len(g.posts), 5)

    def test_publish_error_is_not_retried_to_avoid_duplicate_reels(self):
        g = self.install(FakeGraph(self.OK_POSTS()[:2] + [err(100, "Invalid parameter")]))
        with self.assertRaises(facebook.FacebookError):
            facebook.publish_reel(self.video, "T", "d", [])
        self.assertEqual(len(g.posts), 3)

    def test_too_long_video_is_refused_before_any_request(self):
        facebook.video_seconds = lambda p: 120.0
        g = self.install(FakeGraph([]))
        with self.assertRaises(facebook.FacebookError):
            facebook.publish_reel(self.video, "T", "d", [])
        self.assertEqual(g.posts, [])

    def test_processing_error_is_reported(self):
        self.install(FakeGraph(self.OK_POSTS(), [Resp({"status": {"video_status": "error",
                                                                  "processing_phase": {"errors": [{"message": "bad codec"}]}}})]))
        with self.assertRaises(facebook.FacebookError) as cm:
            facebook.publish_reel(self.video, "T", "d", [])
        self.assertIn("bad codec", str(cm.exception))

    def test_cover_image_failure_never_breaks_the_upload(self):
        thumb = Path(self.tmp.name) / "t.jpg"
        thumb.write_bytes(b"jpg")
        g = self.install(FakeGraph(self.OK_POSTS() + [requests.ConnectionError("x")],
                                   [Resp({"status": {"video_status": "ready"}})]))
        out = facebook.publish_reel(self.video, "T", "d", [], thumb)
        self.assertEqual(out["status"], "published")


class PublishEverywhereTests(FacebookCase):
    RES = {"video": "v.mp4", "thumb": "t.jpg", "title": "T", "description": "d", "tags": ["x"]}

    def setUp(self):
        super().setUp()
        import src.publish.uploader as up
        self.up = up
        self.saved_up, self.saved_fb = up.upload, facebook.publish_reel
        self.calls = []
        up.upload = lambda *a, **k: self.calls.append("yt") or "YT123"
        facebook.publish_reel = lambda *a, **k: self.calls.append("fb") or {"video_id": "FB456"}

    def tearDown(self):
        self.up.upload, facebook.publish_reel = self.saved_up, self.saved_fb
        super().tearDown()

    def test_both_platforms(self):
        out = autopilot.publish_everywhere(self.RES, {"youtube", "facebook"})
        self.assertEqual((out["youtube"], out["facebook"], out["errors"]), ("YT123", "FB456", {}))
        self.assertEqual(self.calls, ["yt", "fb"])

    def test_facebook_still_posts_when_youtube_fails(self):
        def boom(*a, **k):
            raise RuntimeError("quotaExceeded")
        self.up.upload = boom
        out = autopilot.publish_everywhere(self.RES, {"youtube", "facebook"})
        self.assertIsNone(out["youtube"])
        self.assertEqual(out["facebook"], "FB456")
        self.assertIn("quotaExceeded", out["errors"]["youtube"])

    def test_youtube_still_posts_when_facebook_fails(self):
        def boom(*a, **k):
            raise facebook.FacebookError("token expired")
        facebook.publish_reel = boom
        out = autopilot.publish_everywhere(self.RES, {"youtube", "facebook"})
        self.assertEqual(out["youtube"], "YT123")
        self.assertIn("token expired", out["errors"]["facebook"])

    def test_raises_only_when_nothing_was_published(self):
        def boom(*a, **k):
            raise RuntimeError("down")
        self.up.upload, facebook.publish_reel = boom, boom
        with self.assertRaises(RuntimeError):
            autopilot.publish_everywhere(self.RES, {"youtube", "facebook"})

    def test_facebook_is_skipped_quietly_without_secrets(self):
        os.environ["FB_PAGE_ID"] = ""
        out = autopilot.publish_everywhere(self.RES, {"youtube", "facebook"})
        self.assertEqual(self.calls, ["yt"])
        self.assertIsNone(out["facebook"])

    def test_facebook_only_mode_does_not_touch_youtube(self):
        out = autopilot.publish_everywhere(self.RES, {"facebook"})
        self.assertEqual(self.calls, ["fb"])
        self.assertIsNone(out["youtube"])

    def test_platform_parsing(self):
        self.assertEqual(autopilot.parse_platforms("both"), {"youtube", "facebook"})
        self.assertEqual(autopilot.parse_platforms(""), {"youtube", "facebook"})
        self.assertEqual(autopilot.parse_platforms("Facebook"), {"facebook"})
        self.assertEqual(autopilot.parse_platforms("youtube+facebook"), {"youtube", "facebook"})
        with self.assertRaises(SystemExit):
            autopilot.parse_platforms("tiktok")


class MainIntegrationTests(FacebookCase):
    """autopilot.main(): rotation state must advance when at least one platform worked."""

    def run_main(self, published, argv=("autopilot.py", "--kind", "guess")):
        import json
        st = Path(self.tmp.name) / "rotation.json"
        saved = (autopilot.STATE, autopilot.make_guess, autopilot.publish_everywhere, sys.argv)
        autopilot.STATE = st
        autopilot.make_guess = lambda a, s: {"video": "v.mp4", "thumb": "t.jpg", "title": "T", "description": "d", "tags": []}
        autopilot.publish_everywhere = lambda res, platforms: published
        sys.argv = list(argv)
        code = None
        try:
            autopilot.main()
        except SystemExit as e:
            code = e.code
        finally:
            autopilot.STATE, autopilot.make_guess, autopilot.publish_everywhere, sys.argv = saved
        return code, json.loads(st.read_text()) if st.exists() else None

    def test_success_on_both_advances_rotation_and_exits_cleanly(self):
        code, state = self.run_main({"youtube": "YT1", "facebook": "FB1", "errors": {}})
        self.assertIsNone(code)
        self.assertEqual(state["last_kind"], "guess")
        self.assertEqual((state["history"][-1]["video_id"], state["history"][-1]["facebook_id"]), ("YT1", "FB1"))

    def test_partial_failure_still_saves_state_but_fails_the_run(self):
        code, state = self.run_main({"youtube": None, "facebook": "FB1", "errors": {"youtube": "quotaExceeded"}})
        self.assertEqual(code, 1)                                  # visible in GitHub
        self.assertEqual(state["last_kind"], "guess")              # but the same video type is not repeated
        self.assertEqual(state["history"][-1]["facebook_id"], "FB1")

    def test_dry_run_publishes_nothing_and_keeps_rotation(self):
        called = []
        saved = autopilot.publish_everywhere
        code, state = self.run_main({"youtube": None, "facebook": None, "errors": {}},
                                    ("autopilot.py", "--kind", "guess", "--dry-run"))
        self.assertIsNone(code)
        self.assertIsNone(state)                                   # nothing saved on a dry run


class TokenHelperTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("gft", ROOT.parent / "get_facebook_token.py")
        self.gft = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.gft)
        self.saved = requests.get

    def tearDown(self):
        requests.get = self.saved

    def test_exchange_pages_and_debug(self):
        seen = []

        def fake_get(url, params=None, **kw):
            seen.append((url, dict(params or {})))
            if url.endswith("/oauth/access_token"):
                return Resp({"access_token": "LONG"})
            if url.endswith("/me/accounts"):
                return Resp({"data": [{"id": "55", "name": "My Page", "access_token": "PAGETOK"}], "paging": {}})
            if url.endswith("/debug_token"):
                return Resp({"data": {"expires_at": 0, "scopes": ["pages_manage_posts", "publish_video"]}})
            raise AssertionError(url)

        requests.get = fake_get
        self.assertEqual(self.gft.exchange_token("APP", "SECRET", "SHORT"), "LONG")
        self.assertEqual(seen[0][1]["grant_type"], "fb_exchange_token")
        self.assertEqual(seen[0][1]["fb_exchange_token"], "SHORT")
        pages = self.gft.list_pages("LONG")
        self.assertEqual(pages[0]["id"], "55")
        self.assertEqual(seen[1][1]["access_token"], "LONG")
        info = self.gft.debug_token("APP", "SECRET", "PAGETOK")
        self.assertEqual(self.gft.describe_expiry(info), "NEVER expires")
        self.assertEqual(seen[2][1]["access_token"], "APP|SECRET")

    def test_error_response_exits_with_facebook_message(self):
        requests.get = lambda url, params=None, **kw: err(190, "Invalid OAuth access token.", 400)
        with self.assertRaises(SystemExit) as cm:
            self.gft.exchange_token("APP", "SECRET", "BAD")
        self.assertIn("Invalid OAuth", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
