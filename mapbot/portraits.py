"""Fetch freely licensed public-figure portraits and draw their scene cards."""
import hashlib
import html
import json
import re
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import requests
import skia
from PIL import Image

from .maps import MIN_LABEL, MIN_SUB, SAFE_X, SAFE_Y, W, WHITE, ease, fit_lines, text
from .anim.skx import fillp, strokep

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "MapbotVideoRenderer/1.0 (portrait images from Wikimedia Commons)"


def _plain(value):
    value = re.sub(r"<[^>]*>", " ", str(value or ""))
    return " ".join(html.unescape(value).split())


def _metadata_value(metadata, key):
    value = metadata.get(key, {})
    return _plain(value.get("value", "")) if isinstance(value, dict) else ""


def _free_license(name):
    normalized = _plain(name).casefold()
    return (
        "public domain" in normalized
        or normalized.startswith("cc0")
        or re.fullmatch(r"cc by(?:-sa)? \d+(?:\.\d+)?", normalized) is not None
    )


def _matches_person(name, title, metadata):
    terms = [term for term in re.sub(r"[^a-z0-9]+", " ", name.casefold()).split() if len(term) > 1]
    search_text = " ".join(
        [title, _metadata_value(metadata, "ObjectName"), _metadata_value(metadata, "ImageDescription"),
         _metadata_value(metadata, "Categories")]
    )
    words = set(re.sub(r"[^a-z0-9]+", " ", search_text.casefold()).split())
    return bool(terms) and all(term in words for term in terms)


def fetch_person_portrait(name, cache_dir="work/cache/portraits"):
    """Return a cached free-licensed Commons image and its attribution, or None."""
    digest = hashlib.sha256(name.casefold().encode("utf-8")).hexdigest()[:20]
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    image_path = cache / f"{digest}.image"
    metadata_path = cache / f"{digest}.json"
    if image_path.is_file() and metadata_path.is_file():
        return json.loads(metadata_path.read_text(encoding="utf-8"))

    response = requests.get(
        COMMONS_API,
        params={
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": f'filetype:bitmap "{name}"',
            "gsrnamespace": 6,
            "gsrlimit": 15,
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|size",
            "iiurlwidth": 900,
        },
        headers={"User-Agent": USER_AGENT},
        timeout=20,
    )
    response.raise_for_status()
    pages = response.json().get("query", {}).get("pages", {})
    candidates = sorted(pages.values(), key=lambda page: page.get("index", 999))

    for page in candidates:
        imageinfo = (page.get("imageinfo") or [{}])[0]
        metadata = imageinfo.get("extmetadata") or {}
        license_name = _metadata_value(metadata, "LicenseShortName")
        if not _free_license(license_name) or not _matches_person(name, page.get("title", ""), metadata):
            continue
        width, height = imageinfo.get("thumbwidth", imageinfo.get("width", 0)), imageinfo.get(
            "thumbheight", imageinfo.get("height", 0)
        )
        if width < 360 or height < 360 or not 0.45 <= width / height <= 1.4:
            continue
        image_url = imageinfo.get("thumburl") or imageinfo.get("url")
        source_url = imageinfo.get("descriptionurl")
        if not image_url or not source_url:
            continue

        artist = _metadata_value(metadata, "Attribution") or _metadata_value(metadata, "Artist")
        license_url = _metadata_value(metadata, "LicenseUrl")
        if not artist and not license_name.casefold().startswith(("public domain", "cc0")):
            continue
        if not license_url and not license_name.casefold().startswith(("public domain", "cc0")):
            continue

        image_response = requests.get(image_url, headers={"User-Agent": USER_AGENT}, timeout=30)
        image_response.raise_for_status()
        image_bytes = image_response.content
        with Image.open(BytesIO(image_bytes)) as image:
            image.verify()
        image_path.write_bytes(image_bytes)
        asset = {
            "name": name,
            "image_path": str(image_path),
            "artist": artist or "Unknown author",
            "license": license_name,
            "license_url": license_url,
            "source_url": source_url,
        }
        metadata_path.write_text(json.dumps(asset, ensure_ascii=False), encoding="utf-8")
        return asset
    return None


@lru_cache(maxsize=32)
def _load_image(path):
    data = skia.Data.MakeWithCopy(Path(path).read_bytes())
    image = skia.Image.MakeFromEncoded(data)
    if image is None:
        raise ValueError(f"Unable to decode portrait image: {path}")
    return image


def draw_person_card(canvas, asset, lt, duration, start=0.35):
    elapsed = lt - float(start)
    if elapsed < 0:
        return
    entrance = ease(elapsed / 0.5)
    exit_alpha = ease((duration - lt) / 0.35)
    alpha = entrance * exit_alpha
    if alpha <= 0:
        return

    card_w, card_h = 352.0, 620.0
    final_x, y = W - SAFE_X - card_w, SAFE_Y + 100.0
    x = final_x + (1.0 - entrance) * (card_w + 24)
    scale = 0.94 + 0.06 * entrance
    canvas.save()
    canvas.translate(x + card_w / 2, y + card_h / 2)
    canvas.scale(scale, scale)
    canvas.translate(-(x + card_w / 2), -(y + card_h / 2))

    card = skia.Path()
    card.addRoundRect(skia.Rect.MakeXYWH(x, y, card_w, card_h), 22, 22)
    canvas.drawPath(card, fillp((7, 17, 34), 238 * alpha))
    canvas.drawPath(card, strokep((190, 215, 245), 2.5, 220 * alpha))

    image = _load_image(asset["image_path"])
    image_rect = skia.Rect.MakeXYWH(x + 14, y + 14, card_w - 28, 368)
    image_path = skia.Path()
    image_path.addRoundRect(image_rect, 14, 14)
    source_ratio = image.width() / image.height()
    target_ratio = image_rect.width() / image_rect.height()
    if source_ratio > target_ratio:
        source_w = image.height() * target_ratio
        source = skia.Rect.MakeXYWH((image.width() - source_w) / 2, 0, source_w, image.height())
    else:
        source_h = image.width() / target_ratio
        source = skia.Rect.MakeXYWH(0, (image.height() - source_h) / 2, image.width(), source_h)
    canvas.save()
    canvas.clipPath(image_path, skia.ClipOp.kIntersect, True)
    canvas.drawImageRect(image, source, image_rect, skia.SamplingOptions(), fillp(WHITE, 255 * alpha))
    canvas.restore()

    name_size, name_lines = fit_lines(asset["name"], card_w - 28, 44, MIN_LABEL, 2)
    for index, line in enumerate(name_lines):
        text(canvas, line, x + card_w / 2, y + 425 + index * name_size * 1.08,
             name_size, WHITE, alpha=255 * alpha, role="label", min_size=MIN_LABEL)
    credit = f"Photo: {asset['artist']} | {asset['license']}"
    credit_size, credit_lines = fit_lines(credit, card_w - 28, MIN_SUB, MIN_SUB, 3)
    credit_y = y + 485 + max(0, len(name_lines) - 1) * name_size * 1.08
    for index, line in enumerate(credit_lines):
        text(canvas, line, x + card_w / 2, credit_y + index * credit_size * 1.08,
             credit_size, (185, 203, 226), alpha=230 * alpha, role="sub", min_size=MIN_SUB)
    canvas.restore()
