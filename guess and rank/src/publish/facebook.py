"""Publish the finished video as a Facebook Page Reel (Graph API ``/{page-id}/video_reels``).

Flow (Meta "Reels Publishing API"):
  1. start   POST /{page}/video_reels  upload_phase=start      -> video_id + upload_url
  2. upload  POST {upload_url}  (raw bytes, headers: Authorization: OAuth <token>, offset, file_size)
  3. finish  POST /{page}/video_reels  upload_phase=finish, video_state=PUBLISHED, description=<caption>
  4. poll    GET  /{video_id}?fields=status   until processing/publishing is complete

Secrets:  FB_PAGE_ID, FB_PAGE_ACCESS_TOKEN   (see README -> Facebook Reels, or run get_facebook_token.py)
Optional: FB_API_VERSION (default v23.0), FB_CTA (call-to-action line; "none" = no line), FB_ENABLED=0 to switch off.

Reels have no separate title field, so the *title becomes the first line of the caption*
(that line is what shows before "...more" and is what Facebook search indexes first).
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

import requests

GRAPH = "https://graph.facebook.com"
MAX_CAPTION = 2000            # Reels captions are limited (~2,200 chars); stay under it
MAX_HASHTAGS = 6              # a handful of relevant tags beats a wall of them
TIMEOUT = 120
DEFAULT_CTA = "Follow this page for new world-map videos every day!"

# Graph API error code -> what to do about it (shown in the log so it is obvious)
_HINTS = {
    190: "The Page access token is invalid or expired. Create a new one with get_facebook_token.py and update the FB_PAGE_ACCESS_TOKEN secret.",
    102: "The session expired. Create a new token with get_facebook_token.py.",
    10: "The token lacks a permission. It needs pages_show_list, pages_read_engagement, pages_manage_posts and publish_video.",
    200: "Missing permission or the token's user is not an admin of the Page (needs pages_manage_posts + publish_video).",
    283: "Missing permission (publish_video / pages_manage_posts).",
    368: "Facebook temporarily blocked posting from this Page (spam filter). Wait and post less often.",
    100: "Invalid parameter. Check FB_PAGE_ID is the numeric Page ID and the video is 9:16, 3-90 s, H.264/AAC.",
    4: "Rate limit reached. Try again later.",
    17: "Rate limit reached. Try again later.",
}


class FacebookError(RuntimeError):
    pass


def version() -> str:
    return os.environ.get("FB_API_VERSION", "v23.0").strip() or "v23.0"


def configured() -> bool:
    """True when both secrets are present and Facebook is not switched off."""
    if os.environ.get("FB_ENABLED", "1").strip().lower() in {"0", "false", "no", "off"}:
        return False
    return bool(os.environ.get("FB_PAGE_ID", "").strip() and os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip())


# ----------------------------------------------------------------------------- caption / SEO
_HASHTAG = re.compile(r"#\w+", re.UNICODE)


def _camel(tag: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", tag)
    return "".join(w[:1].upper() + w[1:] for w in words)


def hashtags(description: str, tags: list[str]) -> list[str]:
    """Curated hashtags from the description first, then the search tags; always ends with #Reels."""
    out, seen = [], set()

    def add(h: str):
        h = "#" + h.lstrip("#")
        key = h.lower()
        if len(h) > 2 and len(h) <= 30 and key not in seen and key not in {"#shorts", "#short", "#youtubeshorts", "#reels"}:
            seen.add(key)
            out.append(h)

    for h in _HASHTAG.findall(description or ""):
        add(h)
    for t in tags or []:
        if len(t.split()) <= 3:
            add(_camel(t))
    out = out[: MAX_HASHTAGS - 1]
    return out + ["#Reels"]


def _clean_title(title: str) -> str:
    t = re.sub(r"#shorts?\b", "", title or "", flags=re.I)
    t = _HASHTAG.sub("", t)
    return re.sub(r"\s{2,}", " ", t).strip(" -|")


def build_caption(title: str, description: str, tags: list[str], cta: str | None = None, max_len: int = MAX_CAPTION) -> str:
    """Hook line (the title) + readable body + call to action + a few hashtags."""
    hook = _clean_title(title)
    if cta is None:
        cta = os.environ.get("FB_CTA", "").strip()
        # unset/empty (GitHub passes unset variables as "") -> default; "none" switches the line off
        cta = DEFAULT_CTA if not cta else "" if cta.lower() in ("none", "off", "-") else cta
    cta = cta.strip()
    tags_line = " ".join(hashtags(description, tags))

    body_lines = []
    for line in (description or "").splitlines():
        line = _HASHTAG.sub("", line).strip()          # hashtags are re-added at the end
        if re.match(r"^(subscribe|like and subscribe|follow)", line, re.I):
            continue
        body_lines.append(line)
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(body_lines)).strip()

    fixed = f"{hook}\n\n" + (f"\n\n{cta}" if cta else "") + f"\n\n{tags_line}"
    room = max_len - len(fixed) - 2
    if len(body) > room:                                # cut at a line break, never mid-word
        cut = body[: max(0, room)]
        body = cut[: cut.rfind("\n")] if "\n" in cut else cut[: cut.rfind(" ")] if " " in cut else cut
        body = body.rstrip(" ,;:-")
    parts = [hook]
    if body:
        parts.append(body)
    if cta:
        parts.append(cta)
    parts.append(tags_line)
    return "\n\n".join(parts)[:max_len]


# ----------------------------------------------------------------------------- Graph API plumbing
def _check(r: requests.Response, what: str) -> dict:
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.ok and "error" not in j:
        return j
    e = j.get("error", {}) if isinstance(j, dict) else {}
    code, sub = e.get("code"), e.get("error_subcode")
    msg = e.get("message") or r.text[:300]
    hint = _HINTS.get(code, "")
    raise FacebookError(f"{what} failed: HTTP {r.status_code}, code {code}/{sub}: {msg}" + (f"\n  -> {hint}" if hint else ""))


def _retry(fn, attempts: int = 3, what: str = "request"):
    """Retry only on network errors (never on an API error: re-posting could duplicate a Reel)."""
    for i in range(attempts):
        try:
            return fn()
        except (requests.ConnectionError, requests.Timeout) as e:
            if i == attempts - 1:
                raise FacebookError(f"{what}: network error: {e}") from e
            time.sleep(2 * (i + 1))


def video_seconds(path: Path) -> float | None:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        return float(out)
    except Exception:
        return None


def publish_reel(video, title: str, description: str, tags: list[str], thumb=None, wait: bool = True,
                 poll_seconds: int = 240) -> dict:
    """Upload `video` as a Reel on the configured Page. Returns {"video_id", "url", "status"}."""
    page = os.environ["FB_PAGE_ID"].strip()
    token = os.environ["FB_PAGE_ACCESS_TOKEN"].strip()
    video = Path(video)
    base = f"{GRAPH}/{version()}"
    size = video.stat().st_size
    secs = video_seconds(video)
    if secs is not None and not (3 <= secs <= 90):
        raise FacebookError(f"Reels must be 3-90 seconds long (this video is {secs:.1f}s)")
    caption = build_caption(title, description, tags)

    # 1) start
    j = _check(_retry(lambda: requests.post(f"{base}/{page}/video_reels", timeout=TIMEOUT,
                                            data={"upload_phase": "start", "access_token": token}), what="start"),
               "start upload")
    video_id, upload_url = j.get("video_id"), j.get("upload_url")
    if not video_id or not upload_url:
        raise FacebookError(f"start upload returned no video_id/upload_url: {j}")

    # 2) upload the bytes
    def _put():
        with open(video, "rb") as fh:
            return requests.post(upload_url, timeout=600, data=fh, headers={
                "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})

    j = _check(_retry(_put, what="upload"), "upload video")
    if j.get("success") is False:
        raise FacebookError(f"upload video was not successful: {j}")

    # 3) finish + publish (single attempt on API errors; retried only if the connection dropped)
    j = _check(_retry(lambda: requests.post(f"{base}/{page}/video_reels", timeout=TIMEOUT, data={
        "access_token": token, "video_id": video_id, "upload_phase": "finish",
        "video_state": "PUBLISHED", "description": caption}), what="finish"), "publish")
    if j.get("success") is False:
        raise FacebookError(f"publish was not successful: {j}")
    result = {"video_id": video_id, "url": f"https://www.facebook.com/reel/{video_id}", "status": "processing"}

    # 4) wait until Facebook finished processing / publishing
    if wait:
        result["status"] = _wait_ready(base, video_id, token, poll_seconds)

    # optional cover image (best effort: not every account/version accepts it)
    if thumb and Path(thumb).exists() and result["status"] != "error":
        try:
            with open(thumb, "rb") as fh:
                requests.post(f"{base}/{video_id}/thumbnails", timeout=TIMEOUT,
                              data={"access_token": token, "is_preferred": "true"}, files={"source": fh})
        except Exception as e:
            print(f"[facebook] cover image not set: {e}")
    print(f"[facebook] Reel {result['status']}: {result['url']}")
    return result


def _wait_ready(base: str, video_id: str, token: str, seconds: int) -> str:
    deadline = time.time() + seconds
    status = "processing"
    while time.time() < deadline:
        try:
            r = requests.get(f"{base}/{video_id}", params={"fields": "status", "access_token": token}, timeout=60)
            st = (_check(r, "status check").get("status") or {})
        except FacebookError as e:
            print(f"[facebook] status check: {e}")
            st = {}
        vs = (st.get("video_status") or "").lower()
        pub = ((st.get("publishing_phase") or {}).get("status") or "").lower()
        if vs == "error" or pub == "error":
            errs = (st.get("processing_phase") or {}).get("errors") or (st.get("publishing_phase") or {}).get("errors")
            raise FacebookError(f"Facebook rejected the Reel while processing: {errs or st}")
        if vs == "ready" or pub == "complete":
            return "published"
        time.sleep(8)
    return status   # still processing; it will normally publish on its own
