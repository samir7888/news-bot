"""Thumbnail: the hook scene on a blurred cinematic backdrop + big Hindi title text."""
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

TW, TH = 1280, 720
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "fonts/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
YEL = (255, 214, 0)


def _font(size):
    for p in FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _fit(text, max_w, max_h, start, minimum=60, gap=1.15):
    size = start
    while size >= minimum:
        f = _font(size)
        lines, cur = [], ""
        for w in text.split():
            t = (cur + " " + w).strip()
            if f.getlength(t) <= max_w:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) * size * gap <= max_h and all(f.getlength(l) <= max_w for l in lines):
            return f, lines, size
        size -= 4
    f = _font(minimum)
    return f, text.split(), minimum


def make(image_path, text, out_path):
    src = Image.open(image_path).convert("RGB")
    # blurred backdrop
    bg = src.resize((TW, int(TW * src.height / src.width))).crop((0, 400, TW, 400 + TH)) \
        if src.height * TW / src.width >= TH + 400 else src.resize((TW, TH))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(28))).enhance(0.55)
    # sharp vertical hero image on the right
    hero_h = TH
    hero_w = int(src.width * hero_h / src.height)
    hero = src.resize((hero_w, hero_h), Image.LANCZOS)
    x = TW - hero_w - 40
    glow = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rectangle((x - 18, 0, x + hero_w + 18, TH), fill=(255, 190, 40, 120))
    canvas = Image.alpha_composite(bg.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(30)))
    canvas.paste(hero, (x, 0))
    d = ImageDraw.Draw(canvas)
    d.rectangle((x - 5, 0, x - 1, TH), fill=YEL)
    # left darkening for text legibility
    shade = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for i in range(x):
        sd.line([(i, 0), (i, TH)], fill=(0, 0, 0, int(150 * (1 - i / x))))
    canvas = Image.alpha_composite(canvas, shade)
    d = ImageDraw.Draw(canvas)
    f, lines, size = _fit(text, x - 90, 560, 190)
    y = (TH - len(lines) * size * 1.15) / 2
    for i, ln in enumerate(lines):
        d.text((45, y), ln, font=f, fill=YEL if i % 2 == 0 else (255, 255, 255),
               stroke_width=9, stroke_fill=(0, 0, 0))
        y += size * 1.15
    canvas.convert("RGB").save(out_path, "JPEG", quality=90)
