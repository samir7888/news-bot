"""Auto thumbnail: picks the most expressive frame (loud, mouth wide, brows up, eyes open)
and adds big text overlays."""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from .visuals import font, fit, YEL, TOPIC_LABEL

TW, TH = 1280, 720


def pick_best(states, sm):
    n = len(states)
    lo, hi = 5, max(6, int(n * 0.7))
    best, best_score = lo, -1
    for i in range(lo, min(hi, n)):
        mouth, expr, blink, _, _ = states[i]
        if blink:
            continue
        score = float(sm[i]) + 0.5 * expr + 0.15 * mouth
        if score > best_score:
            best, best_score = i, score
    return best


def make(stage, states, sm, text, topic, out_path):
    idx = pick_best(states, sm)
    mouth, expr, blink, _, _ = states[idx]
    if mouth < 2:
        mouth = 3
    spr = stage.sprite(1, mouth, False)
    spr = spr.resize((int(800 * 0.95), int(900 * 0.95)), Image.LANCZOS)

    bg = Image.new("RGB", (TW, TH))
    d = ImageDraw.Draw(bg)
    for y in range(TH):
        t = y / TH
        d.line([(0, y), (TW, y)], fill=(int(12 + 40 * t), int(18 + 5 * t), int(60 + 30 * t)))
    glow = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((620, 40, 1260, 700), fill=(80, 130, 255, 160))
    bg = Image.alpha_composite(bg.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(70)))

    x, y = TW - spr.width + 90, -25
    alpha = spr.split()[3].filter(ImageFilter.MaxFilter(15))
    white = Image.new("RGBA", spr.size, (255, 255, 255, 255))
    bg.paste(white, (x, y), alpha)
    bg.paste(spr, (x, y), spr)

    d = ImageDraw.Draw(bg)
    tag = font(44)
    d.rounded_rectangle((40, 36, 40 + tag.getlength("BREAKING") + 40, 104), 12, fill=(215, 25, 40))
    d.text((60, 44), "BREAKING", font=tag, fill=(255, 255, 255))
    f, lines, size = fit(text.upper(), 580, 480, 150, 60, 1.05)
    ty = 150 + (480 - len(lines) * size * 1.05) / 2
    for i, ln in enumerate(lines):
        d.text((40, ty), ln, font=f, fill=YEL if i % 2 == 0 else (255, 255, 255),
               stroke_width=9, stroke_fill=(0, 0, 0))
        ty += size * 1.05
    chip = TOPIC_LABEL.get(topic, "WORLD NEWS")
    cf = font(34)
    d.rounded_rectangle((40, 650, 40 + cf.getlength(chip) + 40, 700), 25, fill=YEL)
    d.text((60, 656), chip, font=cf, fill=(20, 20, 40))
    bg.convert("RGB").save(out_path, "JPEG", quality=90)
    return idx
