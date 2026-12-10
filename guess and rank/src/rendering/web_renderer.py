from __future__ import annotations
import contextlib
import functools
import http.server
import threading
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright

from src.utils.logger import get_logger

logger = get_logger(__name__)

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    str(Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


def find_browser() -> Optional[str]:
    for p in CHROME_CANDIDATES:
        if Path(p).exists():
            return p
    return None


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    # Ensure browsers load vector flags correctly (some Windows mimetype
    # registries do not know about .svg).
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".svg": "image/svg+xml",
        ".webp": "image/webp",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }

    def log_message(self, format, *args):
        pass


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

@contextlib.contextmanager
def serve_directory(directory: Path, port: int = 0):
    if port == 0:
        port = _free_port()
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        t.join(timeout=2)


def render_quiz_video(manifest_path: Path, frames_dir: Path, width: int, height: int, fps: int, duration: float, browser_path: Optional[str] = None) -> Path:
    frames_dir.mkdir(parents=True, exist_ok=True)
    # clean old frames
    for p in frames_dir.glob("frame_*.png"):
        try: p.unlink()
        except: pass

    browser_path = browser_path or find_browser()
    if not browser_path:
        raise RuntimeError("No Chrome/Edge browser found. Install Google Chrome or Microsoft Edge.")

    total_frames = int(round(duration * fps))
    root = Path.cwd()

    with serve_directory(root, port=0) as base_url:
        url = f"{base_url}/web/index.html"
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=browser_path, headless=True)
            context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
            page = context.new_page()
            logger.info(f"Opening renderer: {url}")
            page.goto(url, wait_until="load", timeout=120000)
            page.wait_for_function("() => window.__QUIZ_READY__ === true", timeout=180000)
            page.wait_for_timeout(500)

            for frame in range(total_frames):
                t = frame / fps
                page.evaluate("(t) => window.renderAtTime(t)", t)
                if frame == 0:
                    page.wait_for_timeout(300)
                out = frames_dir / f"frame_{frame+1:04d}.png"
                page.screenshot(path=str(out), clip={"x":0,"y":0,"width":width,"height":height})
                if frame % 30 == 0 or frame == total_frames - 1:
                    logger.info(f"Captured frame {frame+1}/{total_frames} (t={t:.2f}s)")

            context.close()
            browser.close()

    logger.info(f"Frames rendered: {total_frames} -> {frames_dir}")
    return frames_dir

