"""Thumbnail generator with Gemini LLM-generated backgrounds.

Flow:
1. Use a Gemini text model to write a vivid Imagen prompt tailored to the topic.
2. Use a Gemini image model (gemini-3.1-flash-image or similar) to generate the
   background image.
3. Composite the hook text and subtitle over it with Impact-style typography,
   drop shadows, and a glowing accent bar — YouTube Shorts clickbait style.
4. If Gemini image generation fails (quota, key missing, etc.), fall back to a
   PIL-generated cinematic background (gradient sky + city silhouette).
"""

from __future__ import annotations
import base64
import hashlib
import io
import os
import re
import tempfile
import textwrap

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance, ImageOps

TW, TH = 1080, 1920

# ── Font resolution ──────────────────────────────────────────────────────────
_FONT_CANDIDATES = {
    "impact": [
        "C:/Windows/Fonts/impact.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "fonts/Impact.ttf",
    ],
    "black": [
        "C:/Windows/Fonts/ariblk.ttf",
        "C:/Windows/Fonts/ROCKEB.TTF",
        "C:/Windows/Fonts/seguibl.ttf",
        "/usr/share/fonts/truetype/msttcorefonts/Arial_Black.ttf",
        "fonts/ArialBlack.ttf",
    ],
    "regular": [
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "fonts/DejaVuSans-Bold.ttf",
    ],
}

_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _font(role: str, size: int) -> ImageFont.FreeTypeFont:
    key = (role, size)
    if key in _font_cache:
        return _font_cache[key]
    for path in _FONT_CANDIDATES.get(role, _FONT_CANDIDATES["regular"]):
        if os.path.exists(path):
            f = ImageFont.truetype(path, size)
            _font_cache[key] = f
            return f
    f = ImageFont.load_default()
    _font_cache[key] = f
    return f


# ── Text helpers ─────────────────────────────────────────────────────────────

def _wrap(text: str, font, max_w: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        if font.getlength(word) > max_w:
            if cur:
                lines.append(cur)
                cur = ""
            part = ""
            for ch in word:
                if part and font.getlength(part + ch) > max_w:
                    lines.append(part)
                    part = ch
                else:
                    part += ch
            cur = part
            continue
        line = (cur + " " + word).strip()
        if font.getlength(line) <= max_w:
            cur = line
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _fit(text: str, role: str, max_w: float, max_h: float,
         start: int, minimum: int = 48, gap: float = 1.18):
    for size in range(start, minimum - 1, -4):
        f = _font(role, size)
        lines = _wrap(text, f, max_w)
        if (len(lines) * size * gap <= max_h
                and all(f.getlength(ln) <= max_w for ln in lines)):
            return f, lines, size
    f = _font(role, minimum)
    return f, _wrap(text, f, max_w), minimum


# ── PIL background generator ─────────────────────────────────────────────────

def _lerp_color(c0, c1, t):
    return tuple(int(c0[i] + (c1[i] - c0[i]) * t) for i in range(3))


def _make_pil_background(seed: int = 0) -> Image.Image:
    """Generate a vivid cinematic gradient + skyline background entirely in PIL.

    Uses `seed` (derived from the topic) to vary the colour palette so each
    video gets a distinct look.
    """
    palettes = [
        # (sky_top, sky_mid, sky_bottom, glow, building_dark, building_lit, accent)
        ((5, 5, 30),    (20, 10, 80),   (60, 20, 120),  (255, 140, 0),   (10, 8, 25),   (255, 180, 50),  (255, 214, 0)),   # purple-orange dusk
        ((0, 10, 40),   (0, 40, 100),   (0, 80, 160),   (0, 220, 255),   (5, 15, 40),   (0, 180, 220),   (0, 220, 255)),   # deep ocean blue
        ((30, 0, 10),   (80, 10, 30),   (160, 30, 60),  (255, 60, 100),  (25, 5, 15),   (220, 60, 80),   (255, 80, 120)),  # crimson drama
        ((5, 20, 10),   (10, 50, 30),   (20, 100, 60),  (80, 255, 150),  (5, 20, 10),   (60, 200, 100),  (100, 255, 160)), # emerald city
        ((20, 15, 0),   (60, 40, 0),    (120, 80, 0),   (255, 200, 0),   (20, 15, 0),   (200, 150, 0),   (255, 214, 0)),   # golden hour
    ]
    sky_top, sky_mid, sky_bot, glow_c, bld_dark, bld_lit, accent = palettes[seed % len(palettes)]

    img = Image.new("RGB", (TW, TH))
    px = img.load()

    # Sky gradient: three-stop vertical
    for y in range(TH):
        t = y / TH
        if t < 0.45:
            c = _lerp_color(sky_top, sky_mid, t / 0.45)
        else:
            c = _lerp_color(sky_mid, sky_bot, (t - 0.45) / 0.55)
        for x in range(TW):
            px[x, y] = c

    d = ImageDraw.Draw(img)

    # Horizon glow — soft additive ellipses drawn directly onto img
    horizon_y = int(TH * 0.76)   # matches ground_y
    for step in range(22, 0, -1):
        t = step / 22
        band_h = int(300 * t)
        band_w = int((TW + 400) * t)
        ex = (TW - band_w) // 2
        ey = horizon_y - band_h // 2
        r = min(255, int(glow_c[0] * t * 0.55))
        g = min(255, int(glow_c[1] * t * 0.55))
        b = min(255, int(glow_c[2] * t * 0.55))
        d.ellipse((ex, ey, ex + band_w, ey + band_h), fill=(r, g, b))

    # City skyline silhouette — procedural buildings (d is still valid)
    rng_seed = seed * 7919 + 13
    def _rng(lo, hi):
        nonlocal rng_seed
        rng_seed = (rng_seed * 1664525 + 1013904223) & 0xFFFFFFFF
        return lo + (rng_seed % (hi - lo + 1))

    # Push skyline LOW — occupies roughly bottom 42% of frame
    ground_y = int(TH * 0.76)   # waterline
    floor_y  = int(TH * 0.73)   # building base
    # No side margin — buildings run edge-to-edge; the gold border covers any bleed

    # ── Far background row: low, dim ─────────────────────────────────────────
    bx = 0
    while bx < TW:
        bw = _rng(70, 150)
        bh = _rng(80, 260)
        by = floor_y - bh
        d.rectangle((bx, by, min(bx + bw, TW), ground_y),
                     fill=_lerp_color(bld_dark, sky_bot, 0.25))
        bx += bw + _rng(2, 16)

    # ── Dominant landmark tower in centre ────────────────────────────────────
    tower_w = _rng(90, 115)
    tower_h = _rng(580, 700)
    tower_x = TW // 2 - tower_w // 2 + _rng(-40, 40)
    tower_y = floor_y - tower_h
    d.rectangle((tower_x, tower_y, tower_x + tower_w, ground_y),
                 fill=_lerp_color(bld_dark, (0, 0, 0), 0.5))
    taper = tower_w // 4
    d.polygon([
        (tower_x + taper,           tower_y),
        (tower_x + tower_w - taper, tower_y),
        (tower_x + tower_w,         tower_y + 100),
        (tower_x,                   tower_y + 100),
    ], fill=_lerp_color(bld_lit, (0, 0, 0), 0.4))
    spire_x = tower_x + tower_w // 2
    d.line([(spire_x, tower_y), (spire_x, tower_y - 100)], fill=bld_lit, width=5)
    d.ellipse((spire_x - 6, tower_y - 108, spire_x + 6, tower_y - 96),
               fill=(255, 80, 80))
    for wr in range(tower_h // 28):
        for wc in range(tower_w // 20):
            if _rng(0, 4) > 0:
                wx = tower_x + 6 + wc * 20
                wy = tower_y + 110 + wr * 28
                if wy < ground_y - 10:
                    br = _rng(70, 100) / 100
                    wc_rgb = tuple(int(bld_lit[i] * br) for i in range(3))
                    d.rectangle((wx, wy, wx + 12, wy + 18), fill=wc_rgb)

    # ── Main front row ────────────────────────────────────────────────────────
    bx = 0
    while bx < TW:
        if tower_x - 15 < bx < tower_x + tower_w + 15:
            bx += _rng(8, 22)
            continue
        bw = _rng(44, 112)
        bh = _rng(200, 520)
        by = floor_y - bh + _rng(-20, 30)
        col = _lerp_color(bld_dark, (0, 0, 0), 0.45)
        d.rectangle((bx, by, min(bx + bw, TW), ground_y + 6), fill=col)
        wcols = max(1, (bw - 10) // 22)
        wrows = max(1, (ground_y - by - 10) // 30)
        for wr in range(wrows):
            for wc in range(wcols):
                if _rng(0, 3) > 0:
                    wx = bx + 5 + wc * 22
                    wy = by + 10 + wr * 30
                    if wy < ground_y - 8:
                        br = _rng(55, 100) / 100
                        wc_rgb = tuple(int(bld_lit[i] * br) for i in range(3))
                        d.rectangle((wx, wy, wx + 13, wy + 18), fill=wc_rgb)
        if _rng(0, 5) == 0:
            ax = bx + bw // 2
            d.line([(ax, by), (ax, by - _rng(25, 65))], fill=bld_lit, width=2)
        bx += bw + _rng(1, 10)

    # ── Water / reflection — stays visible, never goes pure black ────────────
    water_top = _lerp_color(sky_bot, (0, 0, 0), 0.40)   # still has sky colour
    water_bot = _lerp_color(sky_bot, (0, 0, 0), 0.80)   # dark but not black
    for y in range(ground_y, TH):
        t = (y - ground_y) / max(1, TH - ground_y)
        c = _lerp_color(water_top, water_bot, min(1.0, t))
        d.line([(0, y), (TW, y)], fill=c)

    # Wavy vertical light streaks
    for _ in range(28):
        rx = _rng(40, TW - 40)
        ry_start = ground_y + _rng(4, 50)
        ry_end   = ry_start + _rng(30, 140)
        rw = _rng(1, 3)
        br = _rng(35, 90) / 255
        rc = tuple(min(255, int(bld_lit[i] * br)) for i in range(3))
        d.line([(rx, ry_start), (rx + _rng(-6, 6), ry_end)], fill=rc, width=rw)

    # Horizontal shimmer ripples
    for _ in range(16):
        ry = ground_y + _rng(8, int((TH - ground_y) * 0.70))
        rlen = _rng(40, 180)
        rx = _rng(20, TW - 20 - rlen)
        rc = tuple(min(255, int(glow_c[i] * 0.35)) for i in range(3))
        d.line([(rx, ry), (rx + rlen, ry)], fill=rc, width=1)

    # ── Stars ─────────────────────────────────────────────────────────────────
    for _ in range(90):
        sx = _rng(0, TW)
        sy = _rng(0, int(TH * 0.42))
        br = _rng(120, 255)
        r  = _rng(0, 2)
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(br, br, br))

    # Soft blur to blend everything
    img = img.filter(ImageFilter.GaussianBlur(radius=2))

    return img


# ── Overlay helpers ──────────────────────────────────────────────────────────

def _vertical_shade(canvas: Image.Image, start: int, end: int,
                    a0: int, a1: int, power: float = 1.0) -> Image.Image:
    shade = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    d = ImageDraw.Draw(shade)
    span = max(1, end - start)
    for row in range(max(0, start), min(TH, end)):
        t = (row - start) / span
        a = int(a0 + (a1 - a0) * (t ** power))
        d.line([(0, row), (TW, row)], fill=(0, 0, 0, max(0, min(255, a))))
    return Image.alpha_composite(canvas, shade)


def _glow_text(draw: ImageDraw.ImageDraw, xy: tuple, text: str, font,
               fill, glow_color=(255, 220, 0), glow_r: int = 18, stroke: int = 6):
    """Text with a tight drop-shadow + heavy black stroke. No blob halo."""
    x, y = xy
    # Drop shadow — offset down-right
    shadow_off = max(4, stroke // 2)
    draw.text((x + shadow_off, y + shadow_off), text, font=font,
              fill=(0, 0, 0, 180), stroke_width=stroke + 2, stroke_fill=(0, 0, 0, 180))
    # Main text with thick black stroke
    draw.text(xy, text, font=font, fill=fill,
              stroke_width=stroke, stroke_fill=(0, 0, 0))


def _accent_bar(draw: ImageDraw.ImageDraw, cy: float, color=(255, 214, 0)):
    w, h = 360, 10
    x0 = (TW - w) / 2
    draw.rounded_rectangle((x0, cy, x0 + w, cy + h), radius=5, fill=color)
    draw.line([(x0 + 24, cy + h // 2), (x0 + w - 24, cy + h // 2)],
              fill=(255, 255, 255, 180), width=2)


# ── Gemini helpers ───────────────────────────────────────────────────────────

_GEM = "https://generativelanguage.googleapis.com/v1beta"


def _gemini_key() -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not set")
    return key


def _gemini_headers() -> dict:
    return {"x-goog-api-key": _gemini_key(), "Content-Type": "application/json"}


def _list_image_models() -> list[str]:
    try:
        r = requests.get(f"{_GEM}/models?pageSize=200",
                         headers=_gemini_headers(), timeout=20)
        r.raise_for_status()
        models = r.json().get("models", [])
    except Exception:
        return []

    preferred = [
        "gemini-3.1-flash-image", "gemini-3-pro-image", "gemini-2.5-flash-image",
        "gemini-3.1-flash-image-preview", "gemini-3-pro-image-preview",
        "gemini-3.1-flash-lite-image",
    ]
    available = {
        m["name"].replace("models/", "") for m in models
        if "generateContent" in m.get("supportedGenerationMethods", [])
    }
    ordered = [m for m in preferred if m in available]
    ordered += sorted(m for m in available if "image" in m and m not in ordered)
    return ordered


def _gemini_text(prompt: str) -> str:
    for model in ["gemini-2.5-flash", "gemini-flash-latest", "gemini-2.5-pro"]:
        try:
            r = requests.post(
                f"{_GEM}/models/{model}:generateContent",
                headers=_gemini_headers(),
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"temperature": 0.95, "maxOutputTokens": 512}},
                timeout=30,
            )
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            print(f"[thumb] text model {model} failed: {e}")
    raise RuntimeError("All Gemini text models failed")


def _build_image_prompt(title: str, thumb_text: str, subtitle: str,
                        country_name: str | None = None) -> str:
    country_direction = (
        f"- Include a geographically recognizable map of {country_name}, with its national flag "
        "shown inside the country's outline. Use the correct flag design and no unrelated flags."
        if country_name else ""
    )
    system = textwrap.dedent(f"""\
        You are a professional YouTube thumbnail art director. Write ONE short image-generation
        prompt (max 120 words) for a dramatic, cinematic background image for a YouTube Shorts
        thumbnail. The video topic is: "{title}". The hook text that will be burned over the
        image is: "{thumb_text}". Subtitle: "{subtitle}".

        Rules:
        - Portrait orientation, 9:16 aspect ratio.
        - Ultra-vivid, high contrast, cinematic lighting. Rich colours that pop on mobile.
        - DO NOT include any text or typography in the image itself.
        - Focus on the most emotionally or visually striking single scene that represents the topic.
        {country_direction}
        - End with: "No text, no typography, photorealistic cinematic, 9:16 portrait."
        Return only the prompt text, nothing else.
    """)
    return _gemini_text(system)


def _gemini_generate_image(image_prompt: str) -> Image.Image | None:
    models = _list_image_models()
    if not models:
        print("[thumb] No Gemini image models found")
        return None

    payload = {
        "contents": [{"parts": [{"text": image_prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }

    for model in models[:3]:
        try:
            print(f"[thumb] Trying image model: {model}")
            r = requests.post(
                f"{_GEM}/models/{model}:generateContent",
                headers=_gemini_headers(),
                json=payload,
                timeout=90,
            )
            r.raise_for_status()
            parts = r.json()["candidates"][0]["content"]["parts"]
            for part in parts:
                if "inlineData" in part:
                    img_bytes = base64.b64decode(part["inlineData"]["data"])
                    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
                    print(f"[thumb] Gemini image OK via {model}: {img.size}")
                    return img
        except Exception as e:
            print(f"[thumb] Image model {model} failed: {e}")

    return None


# ── Main compositor ──────────────────────────────────────────────────────────

GOLD = (255, 214, 0)
WHITE = (255, 255, 255)
DARK = (8, 10, 22)


def _make_country_map_badge(country_code: str) -> Image.Image:
    from .country_flag_renderer import generate_country_flag_map

    with tempfile.TemporaryDirectory(prefix="mapbot-thumbnail-map-") as temp_dir:
        image_path = os.path.join(temp_dir, "country-map.png")
        generate_country_flag_map(
            country_code,
            image_path,
            width=640,
            height=900,
            background_map=True,
        )
        with Image.open(image_path) as country_map:
            return country_map.convert("RGBA")


def _place_country_map(canvas: Image.Image, country_map: Image.Image) -> None:
    card_w, card_h = 500, 660
    x, y = (TW - card_w) // 2, 830
    panel = Image.new("RGBA", (card_w, card_h), (*DARK, 245))
    map_image = ImageOps.fit(
        country_map.convert("RGB"),
        (card_w - 32, card_h - 32),
        method=Image.LANCZOS,
    ).convert("RGBA")
    map_mask = Image.new("L", map_image.size, 0)
    ImageDraw.Draw(map_mask).rounded_rectangle(
        (0, 0, map_image.width - 1, map_image.height - 1),
        radius=22,
        fill=255,
    )
    map_image.putalpha(map_mask)
    panel.alpha_composite(map_image, (16, 16))

    shadow = Image.new("RGBA", (card_w + 32, card_h + 32), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (16, 16, card_w + 16, card_h + 16),
        radius=34,
        fill=(0, 0, 0, 190),
    )
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(12)), (x - 16, y - 4))
    canvas.alpha_composite(panel, (x, y))
    ImageDraw.Draw(canvas).rounded_rectangle(
        (x, y, x + card_w, y + card_h),
        radius=30,
        outline=(*GOLD, 235),
        width=5,
    )


def _composite(bg: Image.Image, hook: str, subtitle: str | None,
               seed: int = 0, country_map: Image.Image | None = None) -> Image.Image:
    canvas = ImageOps.fit(bg, (TW, TH), method=Image.LANCZOS).convert("RGBA")

    # Light darkening only — keep the background visible
    canvas = ImageEnhance.Brightness(canvas.convert("RGB")).enhance(0.88).convert("RGBA")

    # Narrow dark band only at the very top so text is readable
    canvas = _vertical_shade(canvas, 0, 580, 200, 0, power=2.0)

    if country_map is not None:
        _place_country_map(canvas, country_map)

    d = ImageDraw.Draw(canvas)

    # ── Hook text ────────────────────────────────────────────────────────────
    hook_up = hook.upper().strip()
    max_w = TW - 90
    max_h = 560
    f_hook, lines_hook, sz_hook = _fit(hook_up, "impact", max_w, max_h,
                                       start=170, minimum=72)
    line_h = sz_hook * 1.22
    colours = [GOLD, WHITE, GOLD, WHITE]

    y = 72
    for i, ln in enumerate(lines_hook):
        lw = f_hook.getlength(ln)
        x = (TW - lw) / 2
        fill = colours[i % len(colours)]
        glow = (255, 255, 160) if fill == GOLD else GOLD
        _glow_text(d, (x, y), ln, f_hook, fill=fill,
                   glow_color=glow,
                   glow_r=max(14, sz_hook // 6),
                   stroke=max(6, sz_hook // 16))
        y += line_h

    # ── Accent bar ───────────────────────────────────────────────────────────
    bar_y = y + 32
    _accent_bar(d, bar_y, color=GOLD)

    # ── Subtitle pill ────────────────────────────────────────────────────────
    if subtitle:
        sub = subtitle.upper().strip()
        if len(sub) > 42:
            sub = sub[:40].rsplit(" ", 1)[0] + "…"
        sz_sub = 54
        while sz_sub > 30 and _font("regular", sz_sub).getlength(sub) > TW - 160:
            sz_sub -= 2
        sf = _font("regular", sz_sub)
        sw = sf.getlength(sub)
        px, py = 48, 22
        pill_w = sw + px * 2
        pill_h = sz_sub + py * 2
        x0 = (TW - pill_w) / 2
        y0 = bar_y + 38
        d.rounded_rectangle(
            (x0, y0, x0 + pill_w, y0 + pill_h),
            radius=pill_h // 2,
            fill=(*DARK, 220),
            outline=GOLD,
            width=4,
        )
        d.text(((TW - sw) / 2, y0 + py), sub, font=sf, fill=WHITE,
               stroke_width=2, stroke_fill=(0, 0, 0))

    # ── Gold border frame ─────────────────────────────────────────────────────
    d.rectangle((14, 14, TW - 14, TH - 14), outline=(*GOLD, 200), width=6)

    return canvas.convert("RGB")


# ── Public API ───────────────────────────────────────────────────────────────

def make(image_path: str, text: str, out_path: str,
         subtitle: str | None = None, title: str = "",
         country_code: str | None = None) -> None:
    """Generate a YouTube Shorts thumbnail.

    Tries Gemini image generation first. Falls back to a PIL-generated
    cinematic background (gradient sky + city silhouette) if Gemini is
    unavailable — never uses the raw hero frame, which is always a dark chart.

    Args:
        image_path: Path to the hero frame (unused in normal flow).
        text: Hook text (e.g. "TINY ISLAND HUGE WEALTH").
        out_path: Where to save the JPEG thumbnail.
        subtitle: Optional short subtitle shown in a pill.
        title: Full video title used to prompt Gemini.
        country_code: ISO alpha-2 code for the main country, if known.
    """
    hook = str(text).strip()
    sub = str(subtitle).strip() if subtitle else ""
    video_title = title.strip() or hook
    from .country_flag_renderer import country_code_from_text, country_name_for_code

    if country_code is None:
        country_code = country_code_from_text(f"{video_title} {hook} {sub}")
    else:
        country_code = str(country_code).strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", country_code):
            raise ValueError("country_code must be a two-letter ISO 3166-1 alpha-2 code.")
    country_name = country_name_for_code(country_code) if country_code else None

    # Seed palette from topic so each video gets a different colour scheme
    seed = int(hashlib.md5(video_title.encode()).hexdigest(), 16) % 5

    bg: Image.Image | None = None

    # ── Try Gemini image generation ──────────────────────────────────────────
    try:
        image_prompt = _build_image_prompt(video_title, hook, sub, country_name)
        print(f"[thumb] Image prompt: {image_prompt[:100]}…")
        bg = _gemini_generate_image(image_prompt)
    except Exception as e:
        print(f"[thumb] Gemini path failed ({e})")

    # ── Fallback: PIL cinematic background ───────────────────────────────────
    if bg is None:
        print(f"[thumb] Building PIL background (palette {seed})")
        bg = _make_pil_background(seed=seed)

    country_map = _make_country_map_badge(country_code) if country_code else None
    result = _composite(bg, hook, sub or None, seed=seed, country_map=country_map)
    result.save(out_path, "JPEG", quality=92)
    print(f"[thumb] Saved: {out_path}")
