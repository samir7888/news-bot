"""Render a few moments of the last built manifest as stills (ported idea from GeoStory check_frames).

    python check_frames.py rank 0.5 20 50 thumb
    python check_frames.py guess 3 12 thumb
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from src.rendering.capture import _launch, _open
from src.rendering.web_renderer import serve_directory

ROOT = Path(__file__).resolve().parent
kind, times = sys.argv[1], sys.argv[2:]
page_path = {"rank": "web/rank.html?manifest=/temp/rank_manifest.json",
             "guess": "web/index.html?manifest=/temp/render_manifest.json",
             "famous": "web/famous.html?manifest=/temp/famous_manifest.json",
             "long": "web/long.html?manifest=/temp/long_manifest.json"}[kind]
out = ROOT / "temp" / "check"; out.mkdir(parents=True, exist_ok=True)
import json
_mf = {"rank": "rank_manifest", "famous": "famous_manifest", "long": "long_manifest"}.get(kind)
VW, VH = 1080, 1920
if _mf and (ROOT / "temp" / f"{_mf}.json").exists():
    _v = json.loads((ROOT / "temp" / f"{_mf}.json").read_text())["video"]; VW, VH = int(_v["width"]), int(_v["height"])
with serve_directory(ROOT) as base, sync_playwright() as p:
    page = _launch(p).new_context(viewport={"width": VW, "height": VH}).new_page()
    _open(page, f"{base}/{page_path}")
    for t in times:
        if t == "thumb":
            page.evaluate("() => window.renderThumbnail()")
        else:
            page.evaluate("(t) => window.renderAtTime(t)", float(t))
        f = out / f"{kind}_{t}.jpg"
        page.screenshot(path=str(f), type="jpeg", quality=90)
        print(f)
