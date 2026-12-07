"""Thumbnail: a purposeful hero frame (usually the economic chart) with a
short, readable hook burned over the top instead of a mystery map snapshot."""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance, ImageOps

TW, TH = 1080, 1920
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "fonts/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
YEL = (255, 214, 0)
WHITE = (255, 255, 255)


def _font(size):
    for p in FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap(text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        if font.getlength(word) > max_w:
            if cur:
                lines.append(cur)
                cur = ""
            part = ""
            for char in word:
                if part and font.getlength(part + char) > max_w:
                    lines.append(part)
                    part = char
                else:
                    part += char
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


def _fit(text, max_w, max_h, start, minimum=54, gap=1.14):
    for size in range(start, minimum - 1, -4):
        f = _font(size)
        lines = _wrap(text, f, max_w)
        if len(lines) * size * gap <= max_h and all(f.getlength(l) <= max_w for l in lines):
            return f, lines, size
    for size in range(minimum - 2, 19, -2):
        f = _font(size)
        lines = _wrap(text, f, max_w)
        if len(lines) * size * gap <= max_h and all(f.getlength(l) <= max_w for l in lines):
            return f, lines, size
    f = _font(20)
    return f, _wrap(text, f, max_w), 20


def _vertical_shade(canvas, start, end, a0, a1, power=1.0):
    shade = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    d = ImageDraw.Draw(shade)
    span = max(1, end - start)
    for row in range(max(0, start), min(TH, end)):
        t = (row - start) / span
        a = int(a0 + (a1 - a0) * (t ** power))
        d.line([(0, row), (TW, row)], fill=(0, 0, 0, max(0, min(255, a))))
    return Image.alpha_composite(canvas, shade)


def make(image_path, text, out_path, subtitle=None):
    src = Image.open(image_path).convert("RGB")
    canvas = ImageOps.fit(src, (TW, TH), method=Image.LANCZOS)
    canvas = ImageEnhance.Brightness(canvas).enhance(0.94).convert("RGBA")

    # Legibility gradient at the top; subtle vignette at the bottom.
    canvas = _vertical_shade(canvas, 0, 1000, 246, 0, power=1.35)
    canvas = _vertical_shade(canvas, 1480, TH, 0, 175, power=1.0)

    d = ImageDraw.Draw(canvas)
    d.rectangle((20, 20, TW - 20, TH - 20), outline=YEL, width=8)

    max_w = TW - 150
    f, lines, size = _fit(str(text).upper(), max_w, 430, 124, minimum=52)
    line_h = size * 1.14
    y = 104
    for i, ln in enumerate(lines):
        x = (TW - f.getlength(ln)) / 2
        d.text((x, y), ln, font=f, fill=YEL if i % 2 == 0 else WHITE,
               stroke_width=max(4, size // 16), stroke_fill=(0, 0, 0))
        y += line_h

    # Accent rule under the hook.
    ay = y + 24
    d.rectangle((TW / 2 - 150, ay, TW / 2 + 150, ay + 9), fill=YEL)

    if subtitle:
        sub = str(subtitle).upper()
        ssize = 46
        while ssize > 30 and _font(ssize).getlength(sub) > TW - 220:
            ssize -= 2
        sf = _font(ssize)
        sw = sf.getlength(sub)
        x0 = (TW - sw) / 2 - 34
        y0 = ay + 38
        d.rounded_rectangle((x0, y0, TW - x0, y0 + ssize + 34), radius=(ssize + 34) // 2,
                            fill=(7, 13, 29), outline=YEL, width=3)
        d.text(((TW - sw) / 2, y0 + 16), sub, font=sf, fill=WHITE)

    canvas.convert("RGB").save(out_path, "JPEG", quality=91)
