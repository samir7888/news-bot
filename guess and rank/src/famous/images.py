"""Get a good photo of a person / thing and turn it into a sticker cut-out.

Source order (env FAMOUS_IMAGE_SOURCES, default "ddg,wikipedia"):
  ddg        image search. First "transparent" PNGs (already cut out, like the renders
             creators use), then ordinary photos (background removed with rembg)
  wikipedia  the article's main image

Everything is best-effort: a failed download/cut-out returns None and the caller drops that
item; one bad photo never fails the run. Results are cached by name.
"""
from __future__ import annotations

import hashlib
import io
import os
import re
import time
from pathlib import Path
from urllib.parse import quote

import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
WIKI_UA = {"User-Agent": "geo-shorts-bot/1.0 (https://github.com/samir7888/news-bot)"}
SOURCES = [s.strip() for s in os.environ.get("FAMOUS_IMAGE_SOURCES", "ddg,wikipedia").split(",") if s.strip()]
MIN_SHORT_SIDE = 380
MAX_CANDIDATES = 8
TIMEOUT = 18

_session = None


def _log(msg):
    print(f"[images] {msg}")


# ----------------------------------------------------------------------------- download
def _download(url: str, headers=None) -> Image.Image | None:
    if not url or url.lower().split("?")[0].endswith((".svg", ".gif")):
        return None
    try:
        r = requests.get(url, headers=headers or UA, timeout=TIMEOUT)
        if not r.ok or len(r.content) < 8_000:
            return None
        im = Image.open(io.BytesIO(r.content))
        im.load()
        im = ImageOps.exif_transpose(im)
        return im
    except Exception:
        return None


def _good_size(im: Image.Image) -> bool:
    return min(im.size) >= MIN_SHORT_SIDE


def transparent_ratio(im: Image.Image) -> float:
    if im.mode not in ("RGBA", "LA", "P"):
        return 0.0
    a = im.convert("RGBA").getchannel("A").resize((96, 96))
    px = a.tobytes()
    return sum(1 for v in px if v < 20) / len(px)


def _subject_area(rgba: Image.Image) -> float:
    a = rgba.getchannel("A").resize((96, 96)).tobytes()
    return sum(1 for v in a if v > 40) / len(a)


# ----------------------------------------------------------------------------- cut-out
def _rembg(im: Image.Image) -> Image.Image | None:
    global _session
    try:
        from rembg import new_session, remove
        if _session is None:
            _session = new_session(os.environ.get("REMBG_MODEL", "u2net"))
        big = im.convert("RGB")
        if max(big.size) > 1400:
            big.thumbnail((1400, 1400))
        return remove(big, session=_session)
    except Exception as e:
        _log(f"rembg failed: {e}")
        return None


def _bbox_crop(rgba: Image.Image, pad: int = 4) -> Image.Image:
    a = rgba.getchannel("A").point(lambda v: 255 if v > 24 else 0)
    box = a.getbbox()
    if not box:
        return rgba
    l, t, r, b = box
    return rgba.crop((max(0, l - pad), max(0, t - pad), min(rgba.width, r + pad), min(rgba.height, b + pad)))


def sticker(rgba: Image.Image, max_h: int = 1300, max_w: int = 900, outline: int = 11) -> Image.Image:
    """Crop to the subject, clean the edge and add a white sticker outline."""
    rgba = _bbox_crop(rgba.convert("RGBA"))
    s = min(max_h / rgba.height, max_w / rgba.width, 1.6)
    rgba = rgba.resize((max(2, int(rgba.width * s)), max(2, int(rgba.height * s))), Image.LANCZOS)
    # slightly erode + feather the alpha so no dark halo from the old background remains
    a = rgba.getchannel("A").filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
    rgba.putalpha(a)
    pad = outline + 4
    canvas = Image.new("RGBA", (rgba.width + pad * 2, rgba.height + pad * 2), (0, 0, 0, 0))
    canvas.paste(rgba, (pad, pad), rgba)
    alpha = canvas.getchannel("A").point(lambda v: 255 if v > 40 else 0)
    grown = alpha.filter(ImageFilter.MaxFilter(outline * 2 + 1)).filter(ImageFilter.GaussianBlur(1.2))
    white = Image.new("RGBA", canvas.size, (255, 255, 255, 255))
    white.putalpha(grown)
    return Image.alpha_composite(white, canvas)


def card(im: Image.Image, ratio: float = 1.5, h: int = 1100, radius: float = 0.05, border: int = 12) -> Image.Image:
    """Poster / thumbnail as a rounded white-bordered card (centre-cropped to `ratio` = h/w)."""
    im = im.convert("RGB")
    w = int(h / ratio)
    im = ImageOps.fit(im, (w, h), Image.LANCZOS, centering=(0.5, 0.35))
    out = Image.new("RGBA", (w + border * 2, h + border * 2), (255, 255, 255, 0))
    r = int(w * radius)
    mask = Image.new("L", out.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, out.width - 1, out.height - 1), r + border, fill=255)
    out.paste((255, 255, 255, 255), (0, 0), mask)
    inner = Image.new("L", im.size, 0)
    ImageDraw.Draw(inner).rounded_rectangle((0, 0, im.width - 1, im.height - 1), r, fill=255)
    out.paste(im, (border, border), inner)
    return out


# ----------------------------------------------------------------------------- sources
def _ddg_queries(item: dict, cat: dict) -> list[tuple[str, str | None]]:
    base = item.get("search_query") or item["name"]
    kind = cat["kind"]
    if kind == "card":
        return [(f"{item['name']} {cat['img']}", None)]
    tail = cat.get("img", "png")
    return [(f"{base} {tail}", "transparent"),
            (f"{item['name']} png", "transparent"),
            (f"{base} portrait" if kind == "person" else f"{base} photo", "photo")]


def _ddg_candidates(query: str, type_image: str | None):
    try:
        from ddgs import DDGS
        kw = dict(region="us-en", safesearch="off", max_results=MAX_CANDIDATES * 2, size="Large")
        if type_image:
            kw["type_image"] = type_image
        res = DDGS().images(query, **kw) or []
    except Exception as e:
        _log(f"ddg search failed ({query!r}): {str(e)[:120]}")
        return []
    out = []
    for r in res:
        url, w, h = r.get("image"), int(r.get("width") or 0), int(r.get("height") or 0)
        if url and min(w, h) >= MIN_SHORT_SIDE:
            out.append(r)
    out.sort(key=lambda r: -min(int(r.get("width") or 0), int(r.get("height") or 0)))
    return out[:MAX_CANDIDATES]


def _from_ddg(item: dict, cat: dict) -> Image.Image | None:
    kind = cat["kind"]
    for query, typ in _ddg_queries(item, cat):
        for r in _ddg_candidates(query, typ):
            im = _download(r["image"])
            if im is None or not _good_size(im):
                continue
            if kind == "card":
                return card(im)
            if typ == "transparent" and transparent_ratio(im) > 0.12:
                rgba = im.convert("RGBA")
                if 0.06 < _subject_area(rgba) < 0.95:
                    return sticker(rgba)
                continue
            cut = _rembg(im)
            if cut is not None and 0.08 < _subject_area(cut) < 0.9:
                return sticker(cut)
        time.sleep(0.6)  # be polite between queries
    return None


def _wiki_image_url(title: str) -> str | None:
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=WIKI_UA, timeout=TIMEOUT, params={
            "action": "query", "format": "json", "redirects": 1, "prop": "pageimages",
            "piprop": "original|thumbnail", "pithumbsize": 1400, "titles": title})
        pages = (r.json().get("query") or {}).get("pages") or {}
        for p in pages.values():
            src = (p.get("original") or p.get("thumbnail") or {}).get("source")
            if src:
                return src
        # fall back to search when the exact title is off
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=WIKI_UA, timeout=TIMEOUT, params={
            "action": "query", "format": "json", "redirects": 1, "prop": "pageimages", "piprop": "original|thumbnail",
            "pithumbsize": 1400, "generator": "search", "gsrsearch": title, "gsrlimit": 1})
        pages = (r.json().get("query") or {}).get("pages") or {}
        for p in pages.values():
            src = (p.get("original") or p.get("thumbnail") or {}).get("source")
            if src:
                return src
    except Exception as e:
        _log(f"wikipedia lookup failed ({title!r}): {str(e)[:100]}")
    return None


def _from_wikipedia(item: dict, cat: dict) -> Image.Image | None:
    url = _wiki_image_url(item.get("wikipedia_title") or item["name"])
    im = _download(url, WIKI_UA) if url else None
    if im is None or not _good_size(im):
        return None
    if cat["kind"] == "card":
        return card(im)
    if transparent_ratio(im) > 0.12:
        return sticker(im.convert("RGBA"))
    cut = _rembg(im)
    if cut is not None and 0.05 < _subject_area(cut) < 0.92:
        return sticker(cut)
    return None


# ----------------------------------------------------------------------------- offline test helper
def _fake(item: dict, cat: dict) -> Image.Image:
    """Deterministic placeholder (tests only: FAMOUS_FAKE_IMAGES=1)."""
    h = int(hashlib.sha1(item["name"].encode()).hexdigest()[:6], 16)
    col = ((h >> 16) & 255, (h >> 8) & 255, h & 255)
    if cat["kind"] == "card":
        im = Image.new("RGB", (800, 1200), col)
        d = ImageDraw.Draw(im)
        d.rectangle((60, 700, 740, 1100), fill=(20, 20, 30))
        d.text((90, 760), item["name"][:22], fill=(255, 255, 255))
        return card(im)
    im = Image.new("RGBA", (700, 1200), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((235, 90, 465, 340), fill=(226, 178, 146, 255))
    d.rounded_rectangle((130, 330, 570, 900), 90, fill=col + (255,))
    d.rectangle((190, 880, 330, 1180), fill=(30, 30, 60, 255))
    d.rectangle((370, 880, 510, 1180), fill=(30, 30, 60, 255))
    return sticker(im)


# ----------------------------------------------------------------------------- public API
def get_cutout(item: dict, cat: dict, outdir: Path) -> Path | None:
    outdir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{item['name']}|{cat['kind']}".encode()).hexdigest()[:12]
    path = outdir / f"{re.sub(r'[^a-z0-9]+', '_', item['name'].lower())[:28]}_{key}.png"
    if path.exists():
        return path
    img = None
    if os.environ.get("FAMOUS_FAKE_IMAGES") == "1":
        img = _fake(item, cat)
    else:
        for src in SOURCES:
            try:
                img = {"ddg": _from_ddg, "wikipedia": _from_wikipedia}[src](item, cat)
            except Exception as e:
                _log(f"{src} failed for {item['name']}: {e}")
                img = None
            if img is not None:
                _log(f"{item['name']}: ok via {src}")
                break
    if img is None:
        _log(f"{item['name']}: NO IMAGE (dropped)")
        return None
    img.save(path)
    return path
