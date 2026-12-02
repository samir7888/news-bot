"""Original 2D mascot "BOLT" + news-studio scene. Same character in every video."""
import os
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1920
SPR_W, SPR_H = 800, 900
SPR_X, SPR_Y = 140, 480

SKIN, SKIN_D, OUT = (96, 178, 240), (70, 140, 205), (25, 30, 70)
JACKET, JACKET_D, YEL = (110, 60, 190), (80, 40, 150), (255, 214, 0)
GEAR, MOUTH = (45, 45, 60), (70, 15, 40)

FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]


def font(size):
    for p in FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def wrap(text, fnt, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if fnt.getlength(t) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit(text, max_w, max_h, start, minimum=28, line_gap=1.18):
    size = start
    while size >= minimum:
        f = font(size)
        lines = wrap(text, f, max_w)
        if len(lines) * size * line_gap <= max_h:
            return f, lines, size
        size -= 2
    f = font(minimum)
    return f, wrap(text, f, max_w), minimum


# ---------------------------------------------------------------- character
class _P:
    """Supersampled drawing helper (coordinates given at 1x)."""

    def __init__(self, k=2):
        self.k = k
        self.img = Image.new("RGBA", (SPR_W * k, SPR_H * k), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def _kw(self, kw):
        kw = dict(kw)
        if "width" in kw:
            kw["width"] *= self.k
        return kw

    def _b(self, box):
        return [v * self.k for v in box]

    def ell(self, box, **kw):
        self.d.ellipse(self._b(box), **self._kw(kw))

    def poly(self, pts, **kw):
        self.d.polygon([(x * self.k, y * self.k) for x, y in pts], **self._kw(kw))

    def rrect(self, box, r, **kw):
        self.d.rounded_rectangle(self._b(box), radius=r * self.k, **self._kw(kw))

    def arc(self, box, a, b, **kw):
        self.d.arc(self._b(box), a, b, **self._kw(kw))

    def line(self, pts, fill, width):
        k = self.k
        p = [(x * k, y * k) for x, y in pts]
        self.d.line(p, fill=fill, width=width * k, joint="curve")
        r = width * k / 2
        for x, y in (p[0], p[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def clipped(self, clip_box, shapes):
        layer = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        for kind, box, color in shapes:
            b = self._b(box)
            if kind == "rect":
                ld.rectangle(b, fill=color)
            else:
                ld.ellipse(b, fill=color)
        mask = Image.new("L", self.img.size, 0)
        ImageDraw.Draw(mask).ellipse(self._b(clip_box), fill=255)
        mask = ImageChops.multiply(mask, layer.split()[3])
        self.img.paste(layer, (0, 0), mask)


def draw_sprite(expr, mouth, blink):
    """expr: 0 neutral / 1 hype.  mouth: 0 closed .. 3 wide.  blink: bool."""
    p = _P()
    # neck + body
    p.rrect((345, 540, 455, 660), 20, fill=SKIN_D)
    p.poly([(60, 900), (120, 690), (250, 630), (550, 630), (680, 690), (740, 900)],
           fill=JACKET, outline=OUT, width=8)
    p.poly([(340, 632), (460, 632), (400, 765)], fill=(255, 255, 255), outline=OUT, width=5)
    p.poly([(340, 632), (400, 765), (320, 830), (250, 700)], fill=JACKET_D, outline=OUT, width=5)
    p.poly([(460, 632), (400, 765), (480, 830), (550, 700)], fill=JACKET_D, outline=OUT, width=5)
    p.poly([(388, 705), (412, 705), (426, 795), (400, 835), (374, 795)], fill=YEL, outline=OUT, width=4)
    # ears + head
    p.ell((120, 290, 185, 390), fill=SKIN, outline=OUT, width=7)
    p.ell((615, 290, 680, 390), fill=SKIN, outline=OUT, width=7)
    p.ell((150, 110, 650, 590), fill=SKIN, outline=OUT, width=8)
    # lightning-bolt hair
    p.poly([(250, 155), (295, 70), (335, 100), (385, 8), (422, 85), (485, 0), (505, 98),
            (548, 40), (560, 165), (400, 135)], fill=YEL, outline=OUT, width=7)
    # eyes
    for cx in (322, 478):
        cy = 290
        if blink:
            p.ell((cx - 60, cy - 68, cx + 60, cy + 68), fill=SKIN)
            p.arc((cx - 52, cy - 34, cx + 52, cy + 26), 10, 170, fill=OUT, width=9)
        else:
            p.ell((cx - 58, cy - 66, cx + 58, cy + 66), fill=(255, 255, 255), outline=OUT, width=6)
            pr = 27 if expr else 22
            p.ell((cx - pr, cy + 6 - pr, cx + pr, cy + 6 + pr), fill=(15, 20, 50))
            p.ell((cx - 9, cy - 6, cx + 3, cy + 6), fill=(255, 255, 255))
    # brows
    if expr:
        p.line([(255, 172), (322, 138), (388, 166)], OUT, 18)
        p.line([(412, 166), (478, 138), (545, 172)], OUT, 18)
    else:
        p.line([(262, 208), (322, 192), (382, 202)], OUT, 18)
        p.line([(418, 202), (478, 192), (538, 208)], OUT, 18)
    # nose + cheeks
    p.ell((383, 352, 417, 380), fill=SKIN_D)
    p.ell((222, 385, 285, 428), fill=(140, 205, 255))
    p.ell((515, 385, 578, 428), fill=(140, 205, 255))
    # mouth
    if mouth == 0:
        p.arc((345, 425, 455, 495), 15, 165, fill=OUT, width=9)
    elif mouth == 1:
        p.ell((368, 445, 432, 488), fill=MOUTH, outline=OUT, width=6)
    elif mouth == 2:
        box = (352, 435, 448, 508)
        p.ell(box, fill=MOUTH, outline=OUT, width=6)
        p.clipped(box, [("ell", (372, 480, 428, 530), (240, 100, 130, 255))])
    else:
        box = (332, 425, 468, 530)
        p.ell(box, fill=MOUTH, outline=OUT, width=7)
        p.clipped(box, [("rect", (340, 425, 460, 455), (255, 255, 255, 255)),
                        ("ell", (362, 488, 438, 548), (240, 100, 130, 255))])
    # headset + mic
    p.arc((128, 92, 672, 620), 195, 345, fill=GEAR, width=16)
    for x0 in (98, 642):
        p.rrect((x0, 285, x0 + 62, 398), 18, fill=GEAR, outline=OUT, width=5)
        p.ell((x0 + 21, 330, x0 + 41, 350), fill=(235, 60, 70))
    p.line([(128, 392), (138, 470), (225, 522), (305, 518)], GEAR, 10)
    p.ell((292, 498, 334, 540), fill=GEAR, outline=OUT, width=4)
    return p.img.resize((SPR_W, SPR_H), Image.LANCZOS)


# ---------------------------------------------------------------- scene
TOPIC_LABEL = {"war": "WORLD CONFLICT", "us_politics": "US POLITICS", "markets": "MARKETS",
               "india": "INDIA", "tech": "TECH", "world": "WORLD NEWS"}


def _gradient(top, bottom):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return img


def make_bg(headline, topic):
    img = _gradient((10, 16, 46), (44, 18, 74)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for i in range(-2, 9):  # diagonal stripes
        x = i * 220
        od.polygon([(x, 0), (x + 90, 0), (x - 500 + 90, H), (x - 500, H)], fill=(255, 255, 255, 12))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((110, 520, 970, 1380), fill=(70, 120, 255, 150))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    img = Image.alpha_composite(Image.alpha_composite(img, ov), glow)
    d = ImageDraw.Draw(img)
    # banner
    d.rectangle((0, 110, W, 205), fill=(215, 25, 40))
    d.text((50, 128), "BREAKING NEWS", font=font(58), fill=(255, 255, 255))
    chip = TOPIC_LABEL.get(topic, "WORLD NEWS")
    cf = font(32)
    cw = cf.getlength(chip) + 44
    d.rounded_rectangle((W - 40 - cw, 133, W - 40, 183), 25, fill=YEL)
    d.text((W - 40 - cw + 22, 140), chip, font=cf, fill=(20, 20, 40))
    # headline panel
    d.rounded_rectangle((40, 235, W - 40, 475), 22, fill=(8, 10, 30, 235))
    d.rounded_rectangle((40, 235, 56, 475), 8, fill=YEL)
    f, lines, size = fit(headline.upper(), W - 160, 205, 70, 36)
    y = 235 + (240 - len(lines) * size * 1.18) / 2
    for ln in lines:
        d.text((85, y), ln, font=f, fill=(255, 255, 255))
        y += size * 1.18
    return img.convert("RGB")


def make_front(source, channel):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 1235, W, 1440), fill=(26, 20, 58))
    d.rectangle((0, 1235, W, 1249), fill=YEL)
    pf = font(44)
    t = channel.upper()
    d.text(((W - pf.getlength(t)) / 2, 1315), t, font=pf, fill=(255, 255, 255))
    d.rectangle((0, 1745, W, 1850), fill=(215, 25, 40))
    d.rectangle((0, 1745, 230, 1850), fill=YEL)
    d.text((38, 1775), "LIVE", font=font(52), fill=(20, 20, 40))
    sf = font(40)
    s = f"SOURCE: {source}".upper()
    while sf.getlength(s) > W - 290 and len(s) > 12:
        s = s[:-2]
    d.text((260, 1782), s, font=sf, fill=(255, 255, 255))
    return img


class Stage:
    def __init__(self, headline, topic, source, channel="Bolt News"):
        self.bg = make_bg(headline, topic)
        self.front = make_front(source, channel)
        self._cache = {}

    def sprite(self, expr, mouth, blink):
        k = (expr, mouth, bool(blink))
        if k not in self._cache:
            self._cache[k] = draw_sprite(*k)
        return self._cache[k]

    def frame(self, st):
        """st = (mouth, expr, blink, dx, dy)"""
        mouth, expr, blink, dx, dy = st
        base = self.bg.copy()
        spr = self.sprite(expr, mouth, blink)
        base.paste(spr, (SPR_X + dx, SPR_Y + dy), spr)
        base.paste(self.front, (0, 0), self.front)
        return base
