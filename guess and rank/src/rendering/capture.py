"""Deterministic frame capture for the web renderers (guess + rank).

* Works on Windows (installed Chrome/Edge) and Linux CI (Playwright's bundled
  Chromium with SwiftShader WebGL).
* Frames are streamed as high-quality JPEG straight into ffmpeg (no PNG dump).
* Every ``qa_every`` frames a copy is kept for the QA contact sheet.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from src.rendering.web_renderer import serve_directory, CHROME_CANDIDATES
from src.utils.logger import get_logger

logger = get_logger(__name__)

LINUX_CANDIDATES = ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser"]


def find_browser() -> str | None:
    env = os.environ.get("BROWSER_PATH")
    if env and Path(env).exists():
        return env
    if os.name == "nt":
        return next((p for p in CHROME_CANDIDATES if Path(p).exists()), None)
    return None  # Linux/macOS: Playwright's own Chromium is the most reliable for headless WebGL


def _launch(p):
    args = []
    if os.name != "nt":
        # no GPU on CI runners: force the SwiftShader WebGL backend
        args = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--enable-webgl"]
    exe = find_browser()
    return p.chromium.launch(executable_path=exe, headless=True, args=args) if exe else p.chromium.launch(headless=True, args=args)


def _open(page, url: str):
    page.goto(url, wait_until="load", timeout=120_000)
    page.wait_for_function("() => window.__QUIZ_READY__ === true || !!window.__QUIZ_ERROR__", timeout=240_000)
    err = page.evaluate("() => window.__QUIZ_ERROR__ || null")
    if err:
        raise RuntimeError(f"Renderer failed in browser: {err}")


def render_video(root: Path, page_path: str, width: int, height: int, fps: int, duration: float,
                 out_video: Path, qa_dir: Path | None = None, qa_every: int = 15, crf: int = 17,
                 thumb_path: Path | None = None) -> Path:
    out_video.parent.mkdir(parents=True, exist_ok=True)
    if qa_dir:
        shutil.rmtree(qa_dir, ignore_errors=True)
        qa_dir.mkdir(parents=True, exist_ok=True)
    total = int(round(duration * fps))
    ff = [shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error",
          "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-",
          "-c:v", "libx264", "-preset", os.environ.get("X264_PRESET", "slow"), "-crf", str(crf),
          "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart", str(out_video)]
    with serve_directory(root) as base, sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1).new_page()
        page.on("console", lambda m: m.type == "error" and logger.warning(f"[browser] {m.text}"))
        _open(page, f"{base}/{page_path}")
        if thumb_path:
            page.evaluate("() => window.renderThumbnail && window.renderThumbnail()")
            page.wait_for_timeout(200)
            page.screenshot(path=str(thumb_path), type="jpeg", quality=92, clip={"x": 0, "y": 0, "width": width, "height": height})
            page.reload(wait_until="load")
            _open(page, f"{base}/{page_path}")
        proc = subprocess.Popen(ff, stdin=subprocess.PIPE)
        t0 = time.time()
        try:
            for i in range(total):
                page.evaluate("(t) => window.renderAtTime(t)", i / fps)
                jpg = page.screenshot(type="jpeg", quality=95, clip={"x": 0, "y": 0, "width": width, "height": height})
                proc.stdin.write(jpg)
                if qa_dir and i % qa_every == 0:
                    (qa_dir / f"f_{i:05d}.jpg").write_bytes(jpg)
                if i % (fps * 5) == 0 or i == total - 1:
                    el = time.time() - t0
                    eta = el / (i + 1) * (total - i - 1)
                    logger.info(f"frame {i + 1}/{total}  ({el:.0f}s elapsed, ~{eta:.0f}s left)")
        finally:
            proc.stdin.close()
            rc = proc.wait()
            browser.close()
    if rc != 0:
        raise RuntimeError("ffmpeg encode failed")
    return out_video


def render_thumbnail(root: Path, page_path: str, width: int, height: int, out_jpg: Path) -> Path:
    with serve_directory(root) as base, sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1).new_page()
        _open(page, f"{base}/{page_path}")
        page.evaluate("() => window.renderThumbnail()")
        page.wait_for_timeout(250)
        page.screenshot(path=str(out_jpg), type="jpeg", quality=92, clip={"x": 0, "y": 0, "width": width, "height": height})
        browser.close()
    return out_jpg
