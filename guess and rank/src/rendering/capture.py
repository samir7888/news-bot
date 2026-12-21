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


# ----------------------------------------------------------------------------- parallel (long videos)
def split_ranges(total: int, workers: int) -> list[tuple[int, int]]:
    """Contiguous frame ranges [a, b) covering 0..total exactly, as even as possible."""
    workers = max(1, min(workers, total))
    base, extra = divmod(total, workers)
    out, a = [], 0
    for i in range(workers):
        b = a + base + (1 if i < extra else 0)
        out.append((a, b))
        a = b
    return out


def _render_chunk(args) -> str:
    """Runs in a child process: renders frames [f0, f1) into one mp4 part."""
    root, page_path, width, height, fps, f0, f1, part, qa_dir, qa_every, crf, tag = args
    ff = [shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error",
          "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-",
          "-c:v", "libx264", "-preset", os.environ.get("X264_PRESET", "medium"), "-crf", str(crf),
          "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(fps), "-g", str(fps * 2), str(part)]
    t0 = time.time()
    with serve_directory(Path(root)) as base, sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1).new_page()
        _open(page, f"{base}/{page_path}")
        proc = subprocess.Popen(ff, stdin=subprocess.PIPE)
        try:
            for i in range(f0, f1):
                page.evaluate("(t) => window.renderAtTime(t)", i / fps)
                jpg = page.screenshot(type="jpeg", quality=95, clip={"x": 0, "y": 0, "width": width, "height": height})
                proc.stdin.write(jpg)
                if qa_dir and i % qa_every == 0:
                    (Path(qa_dir) / f"f_{i:06d}.jpg").write_bytes(jpg)
                n = i - f0 + 1
                if n % 240 == 0 or i == f1 - 1:
                    el = time.time() - t0
                    print(f"[{tag}] frame {n}/{f1 - f0}  ({el:.0f}s, ~{el / n * (f1 - f0 - n):.0f}s left)", flush=True)
        finally:
            proc.stdin.close()
            rc = proc.wait()
            browser.close()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed for {tag}")
    return str(part)


def render_video_parallel(root: Path, page_path: str, width: int, height: int, fps: int, duration: float,
                          out_video: Path, workers: int = 1, qa_dir: Path | None = None, qa_every: int = 24,
                          crf: int = 18) -> Path:
    """Render a long video with several browser processes, then join the parts without re-encoding."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor

    out_video.parent.mkdir(parents=True, exist_ok=True)
    if qa_dir:
        shutil.rmtree(qa_dir, ignore_errors=True)
        qa_dir.mkdir(parents=True, exist_ok=True)
    total = int(round(duration * fps))
    ranges = split_ranges(total, workers)
    parts_dir = out_video.parent / (out_video.stem + "_parts")
    shutil.rmtree(parts_dir, ignore_errors=True)
    parts_dir.mkdir(parents=True)
    jobs = [(str(root), page_path, width, height, fps, a, b, str(parts_dir / f"part_{k:02d}.mp4"),
             str(qa_dir) if qa_dir else None, qa_every, crf, f"worker {k + 1}/{len(ranges)}")
            for k, (a, b) in enumerate(ranges)]
    logger.info(f"rendering {total} frames ({duration:.0f}s @ {fps}fps) with {len(jobs)} worker(s)")
    if len(jobs) == 1:
        parts = [_render_chunk(jobs[0])]
    else:
        with ProcessPoolExecutor(max_workers=len(jobs), mp_context=mp.get_context("spawn")) as ex:
            parts = list(ex.map(_render_chunk, jobs))
    lst = parts_dir / "list.txt"
    lst.write_text("".join(f"file '{Path(p).resolve()}'\n" for p in parts), encoding="utf-8")
    subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out_video)], check=True)
    shutil.rmtree(parts_dir, ignore_errors=True)
    return out_video
