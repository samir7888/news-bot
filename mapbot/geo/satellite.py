"""Satellite base layer: NASA Blue Marble reprojected once to mapbot's Mercator world.

The texture replaces the flat khaki land fill; vector country shapes are still
drawn on top (lightly tinted) so coastlines stay crisp at any zoom.
"""
from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
import skia
from PIL import Image

from .data import WS, mercator

CACHE = Path("data/cache")
SOURCES = [
    os.environ.get("MAP_TEXTURE", ""),
    "data/cache/earth_hd.jpg",
    "guess and rank/assets/earth/earth_hd.jpg",
    "guess and rank/assets/earth/earth_day.jpg",
]
HD_URLS = [
    "https://eoimages.gsfc.nasa.gov/images/imagerecords/73000/73909/world.topo.bathy.200412.3x5400x2700.jpg",
    "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/imagerecords/73000/73909/world.topo.bathy.200412.3x5400x2700.jpg",
]
LAT = 84.0  # mapbot clips Mercator at +-84


def _download_hd() -> Path | None:
    dest = CACHE / "earth_hd.jpg"
    if dest.exists() and dest.stat().st_size > 1_000_000:
        return dest
    try:
        import requests
        for url in HD_URLS:
            r = requests.get(url, timeout=120, headers={"User-Agent": "mapbot/1.0"})
            if r.ok and len(r.content) > 1_000_000:
                CACHE.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.content)
                print(f"[satellite] downloaded HD texture from {url}")
                return dest
    except Exception as e:
        print(f"[satellite] HD download failed: {e}")
    return None


def _source() -> Path | None:
    if os.environ.get("SATELLITE", "1") == "0":
        return None
    hd = _download_hd()
    if hd:
        return hd
    return next((Path(p) for p in SOURCES if p and Path(p).exists()), None)


def _reproject(src: Path) -> Image.Image:
    eq = np.asarray(Image.open(src).convert("RGB"), dtype=np.float32)
    h, w = eq.shape[:2]
    _, y_top = mercator(np.array([0.0]), np.array([LAT]))
    _, y_bot = mercator(np.array([0.0]), np.array([-LAT]))
    out_h = int(round(w * (y_bot[0] - y_top[0]) / WS))
    ys = y_top[0] + (np.arange(out_h) + 0.5) / out_h * (y_bot[0] - y_top[0])
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * ys / WS))))
    fy = np.clip((90 - lat) / 180 * h - 0.5, 0, h - 1)
    y0 = np.floor(fy).astype(int)
    y1 = np.minimum(y0 + 1, h - 1)
    t = (fy - y0)[:, None, None]
    img = eq[y0] * (1 - t) + eq[y1] * t
    # gentle grade: a touch more contrast/saturation so it reads on phones
    g = img.mean(axis=2, keepdims=True)
    img = np.clip((img - g) * 1.15 + g, 0, 255)
    img = np.clip((img - 128) * 1.06 + 128, 0, 255)
    return Image.fromarray(img.astype(np.uint8))


_STATE: dict = {}


def layer():
    """(skia.Image, dest rect in world units) or None when no texture is available."""
    if "img" in _STATE:
        return _STATE["img"]
    src = _source()
    if src is None:
        _STATE["img"] = None
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"merc_{src.stem}_{int(src.stat().st_size)}.jpg"
    if not cached.exists():
        _reproject(src).save(cached, quality=93)
        print(f"[satellite] reprojected {src} -> {cached}")
    pil = Image.open(cached).convert("RGBA")
    img = skia.Image.fromarray(np.asarray(pil), colorType=skia.kRGBA_8888_ColorType)
    _, y_top = mercator(np.array([0.0]), np.array([LAT]))
    _, y_bot = mercator(np.array([0.0]), np.array([-LAT]))
    rect = skia.Rect.MakeLTRB(0, float(y_top[0]), WS, float(y_bot[0]))
    _STATE["img"] = (img, rect)
    return _STATE["img"]


SAMPLING = skia.SamplingOptions(skia.FilterMode.kLinear, skia.MipmapMode.kLinear)


def draw(c: skia.Canvas, vr) -> bool:
    """Draw the visible part of the satellite world (and its wrap-around copies)."""
    lay = layer()
    if lay is None:
        return False
    img, rect = lay
    paint = skia.Paint(AntiAlias=True)
    for off in (-WS, 0.0, WS):
        if vr[2] < rect.left() + off or vr[0] > rect.right() + off:
            continue
        c.drawImageRect(img, rect.makeOffset(off, 0), SAMPLING, paint)
    return True


_EQ: dict = {}


def _equirect(max_w: int = 2700):
    if "a" not in _EQ:
        src = _source()
        if src is None:
            _EQ["a"] = None
        else:
            im = Image.open(src).convert("RGB")
            if im.width > max_w:
                im = im.resize((max_w, max_w // 2), Image.LANCZOS)
            _EQ["a"] = np.asarray(im)
    return _EQ["a"]


def globe_image(cx: float, cy: float, R: float, lat0: float, lon0: float, W: int, H: int, scale: float = 0.5):
    """Orthographic satellite render of the globe (half resolution, upscaled when drawn).
    Returns (skia.Image, dest rect) or None."""
    eq = _equirect()
    if eq is None:
        return None
    x0, x1 = max(0, int(cx - R)), min(W, int(cx + R) + 1)
    y0, y1 = max(0, int(cy - R)), min(H, int(cy + R) + 1)
    if x1 <= x0 or y1 <= y0:
        return None
    nw, nh = max(2, int((x1 - x0) * scale)), max(2, int((y1 - y0) * scale))
    px = x0 + (np.arange(nw) + 0.5) / nw * (x1 - x0)
    py = y0 + (np.arange(nh) + 0.5) / nh * (y1 - y0)
    X, Y = np.meshgrid((px - cx) / R, -(py - cy) / R)
    r2 = X * X + Y * Y
    inside = r2 <= 1.0
    Z = np.sqrt(np.clip(1 - r2, 0, 1))
    p0 = math.radians(lat0)
    lat = np.arcsin(np.clip(Z * math.sin(p0) + Y * math.cos(p0), -1, 1))
    lon = math.radians(lon0) + np.arctan2(X, Z * math.cos(p0) - Y * math.sin(p0))
    h, w = eq.shape[:2]
    u = ((np.degrees(lon) + 180) % 360) / 360 * (w - 1)
    v = (90 - np.degrees(lat)) / 180 * (h - 1)
    u0 = np.floor(u).astype(int); v0 = np.clip(np.floor(v).astype(int), 0, h - 1)
    u1 = (u0 + 1) % w; v1 = np.minimum(v0 + 1, h - 1)
    fu = (u - u0)[..., None]; fv = (v - v0)[..., None]
    e = eq.astype(np.float32)
    rgb = (e[v0, u0] * (1 - fu) + e[v0, u1] * fu) * (1 - fv) + (e[v1, u0] * (1 - fu) + e[v1, u1] * fu) * fv
    # limb darkening so it reads as a sphere
    shade = (0.55 + 0.45 * Z)[..., None]
    rgba = np.dstack([np.clip(rgb * shade, 0, 255).astype(np.uint8), (inside * 255).astype(np.uint8)])
    img = skia.Image.fromarray(np.ascontiguousarray(rgba), colorType=skia.kRGBA_8888_ColorType)
    return img, skia.Rect.MakeLTRB(x0, y0, x1, y1)
