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
import unicodedata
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


# ----------------------------------------------------------------------------- verification
# Image search happily returns cats and random people for a query. Nothing is used unless
#   1. the result's title / URL really contains the person's (or thing's) name, and
#   2. for people: the picture contains a human face (1-2 faces: no crowds, no cats).
_NAME_STOP = {"jr", "sr", "junior", "senior", "the", "of", "de", "da", "do", "dos", "van", "von", "der", "el", "al", "bin",
              "ibn", "le", "la", "di", "del", "and", "ii", "iii"}


def _ascii(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def name_variants(item: dict) -> list[list[str]]:
    """Token lists that identify the item: its display name and its Wikipedia title."""
    out = []
    for raw in (item.get("name"), re.sub(r"\(.*?\)", "", item.get("wikipedia_title") or "")):
        toks = [t for t in _ascii(raw or "").split() if t not in _NAME_STOP and len(t) > 1]
        if toks and toks not in out:
            out.append(toks)
    return out


def title_matches(text: str, variants: list[list[str]]) -> bool:
    """True if `text` contains a whole identifying name: all tokens for 1-2 token names,
    first + last token for longer ones. 'Kane' alone does not match 'Harry Kane'."""
    words = set(_ascii(text).split())
    if not words:
        return False
    for toks in variants:
        need = toks if len(toks) <= 2 else [toks[0], toks[-1]]
        if all(t in words for t in need):
            return True
    return False


_CASC = None
_NET = None
FACE_CONF = float(os.environ.get("FACE_CONF", 0.70))
_MODEL_DIR = Path(os.environ.get("GEO_MODEL_DIR", Path.home() / ".cache" / "geoshorts"))
_MODEL_URLS = {
    "face.prototxt": "https://raw.githubusercontent.com/opencv/opencv/4.x/samples/dnn/face_detector/deploy.prototxt",
    "face.caffemodel": "https://raw.githubusercontent.com/opencv/opencv_3rdparty/dnn_samples_face_detector_20170830/"
                       "res10_300x300_ssd_iter_140000.caffemodel",
}


def _dnn():
    """OpenCV's ResNet-SSD face detector (10 MB, downloaded once). Far fewer false positives
    than Haar cascades: a portrait scores ~1.0, a cat ~0.4."""
    global _NET
    if _NET is None:
        _NET = False
        try:
            import cv2
            _MODEL_DIR.mkdir(parents=True, exist_ok=True)
            for name, url in _MODEL_URLS.items():
                f = _MODEL_DIR / name
                if not f.exists() or f.stat().st_size < 1000:
                    r = requests.get(url, timeout=90)
                    r.raise_for_status()
                    f.write_bytes(r.content)
            _NET = cv2.dnn.readNetFromCaffe(str(_MODEL_DIR / "face.prototxt"), str(_MODEL_DIR / "face.caffemodel"))
        except Exception as e:
            _log(f"DNN face detector unavailable ({str(e)[:100]}); using strict Haar fallback")
    return _NET or None


def _haar():
    global _CASC
    if _CASC is None:
        try:
            import cv2
            d = cv2.data.haarcascades
            _CASC = [cv2.CascadeClassifier(d + f) for f in
                     ("haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml")]
            if any(c.empty() for c in _CASC):
                _CASC = []
        except Exception as e:
            _log(f"face detection unavailable: {e}")
            _CASC = []
    return _CASC


def _flat_rgb(im: Image.Image):
    import numpy as np
    flat = Image.new("RGB", im.size, (128, 128, 128))
    base = im.convert("RGBA")
    flat.paste(base, mask=base.getchannel("A"))
    return np.asarray(flat)


def count_faces(im: Image.Image) -> int | None:
    """Number of human faces (None if no detector could be loaded). Scans the whole picture and
    its upper half, because full-body renders have small faces."""
    import cv2
    rgb = _flat_rgb(im)
    h = rgb.shape[0]
    views = [rgb, rgb[: int(h * 0.5)]]
    net = _dnn()
    if net is not None:
        best = 0
        for v in views:
            bgr = cv2.cvtColor(v, cv2.COLOR_RGB2BGR)
            blob = cv2.dnn.blobFromImage(cv2.resize(bgr, (300, 300)), 1.0, (300, 300), (104.0, 177.0, 123.0))
            net.setInput(blob)
            det = net.forward()[0, 0]
            best = max(best, int(sum(1 for d in det if d[2] >= FACE_CONF)))
        return best
    cas = _haar()
    if not cas:
        return None
    best = 0
    for v in views:
        g = cv2.equalizeHist(cv2.cvtColor(v, cv2.COLOR_RGB2GRAY))
        ms = (max(36, g.shape[1] // 16),) * 2
        # strict: both cascades must agree (single cascades fire on cats and textures)
        best = max(best, min(len(c.detectMultiScale(g, 1.1, 7, minSize=ms)) for c in cas))
    return best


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
    quoted = f'"{item["name"]}"'
    return [(f"{quoted} {tail}", "transparent"),
            (f"{base} {tail}", "transparent"),
            (f"{quoted} png", "transparent"),
            (f"{quoted} portrait" if kind == "person" else f"{quoted} photo", "photo")]


def _ddg_candidates(query: str, type_image: str | None):
    try:
        from ddgs import DDGS
        kw = dict(region="us-en", safesearch="on", max_results=MAX_CANDIDATES * 2, size="Large")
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
    return out


def _faces_ok(im: Image.Image, kind: str, lo: int, hi: int, what: str) -> bool:
    """People must show 1-2 human faces; other kinds are not checked."""
    if kind != "person":
        return True
    n = count_faces(im)
    if n is None:
        return True
    if not (lo <= n <= hi):
        _log(f"  reject {what}: {n} faces (need {lo}-{hi})")
        return False
    return True


def _from_ddg(item: dict, cat: dict) -> Image.Image | None:
    kind = cat["kind"]
    variants = name_variants(item)
    tried = 0
    for query, typ in _ddg_queries(item, cat):
        cands = _ddg_candidates(query, typ)
        good = []
        for r in cands:
            label = f"{r.get('title', '')} {r.get('url', '')} {r.get('image', '')}"
            if title_matches(label, variants):
                good.append(r)
        _log(f"  ddg {query!r} [{typ or 'any'}]: {len(cands)} results, {len(good)} name-verified")
        for r in good[:MAX_CANDIDATES]:
            tried += 1
            im = _download(r["image"])
            if im is None or not _good_size(im):
                continue
            if kind == "card":
                return card(im)
            if typ == "transparent" and transparent_ratio(im) > 0.12:
                rgba = im.convert("RGBA")
                if 0.06 < _subject_area(rgba) < 0.95 and _faces_ok(rgba, kind, 1, 2, str(r.get("title"))[:50]):
                    return sticker(rgba)
                continue
            if not _faces_ok(im, kind, 1, 2, str(r.get("title"))[:50]):
                continue
            cut = _rembg(im)
            if cut is not None and 0.08 < _subject_area(cut) < 0.9:
                return sticker(cut)
        time.sleep(0.6)  # be polite between queries
    return None


def _wiki_image(item: dict) -> tuple[str | None, str]:
    """Main image of the right article: the title must really match the item (no wrong namesakes)."""
    variants = name_variants(item)
    title = item.get("wikipedia_title") or item["name"]
    base = {"action": "query", "format": "json", "redirects": 1, "prop": "pageimages|description",
            "piprop": "original|thumbnail", "pithumbsize": 1400}
    attempts = [dict(base, titles=title), dict(base, generator="search", gsrsearch=title, gsrlimit=3)]
    for params in attempts:
        try:
            r = requests.get("https://en.wikipedia.org/w/api.php", headers=WIKI_UA, timeout=TIMEOUT, params=params)
            pages = list(((r.json().get("query") or {}).get("pages") or {}).values())
        except Exception as e:
            _log(f"  wikipedia lookup failed ({title!r}): {str(e)[:100]}")
            continue
        pages.sort(key=lambda p: p.get("index", 0))
        for p in pages:
            src = (p.get("original") or p.get("thumbnail") or {}).get("source")
            if not src or "disambiguation" in (p.get("description") or "").lower():
                continue
            if title_matches(p.get("title", ""), variants):
                return src, p.get("title", "")
            _log(f"  wikipedia: page {p.get('title')!r} does not match {item['name']!r} - skipped")
    return None, ""


def _from_wikipedia(item: dict, cat: dict) -> Image.Image | None:
    url, page = _wiki_image(item)
    im = _download(url, WIKI_UA) if url else None
    if im is None or not _good_size(im):
        return None
    if cat["kind"] == "card":
        return card(im)
    if transparent_ratio(im) > 0.12:
        rgba = im.convert("RGBA")
        return sticker(rgba) if _faces_ok(rgba, cat["kind"], 0, 3, page) else None
    if not _faces_ok(im, cat["kind"], 0, 3, page):     # trusted identity; only reject crowds / team photos
        return None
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
