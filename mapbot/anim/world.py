"""Procedural backgrounds (parallax layers) and visual effects."""
import math, random
import skia
from .skx import *

W, H = 1080, 1920
GY, HZ = 1400, 1060
GOLD_ = (226, 178, 70)

TIME = {
    "dawn": dict(top=(60, 45, 120), bot=(255, 176, 128), far=(170, 120, 160), mid=(120, 80, 120), near=(70, 45, 85), ground=(105, 78, 96), sun=(255, 214, 150), sp=(0.72, 0.52)),
    "day": dict(top=(66, 150, 232), bot=(196, 232, 255), far=(150, 190, 222), mid=(98, 152, 150), near=(52, 112, 92), ground=(104, 156, 84), sun=(255, 244, 190), sp=(0.3, 0.22)),
    "dusk": dict(top=(48, 26, 98), bot=(255, 122, 76), far=(166, 84, 116), mid=(112, 48, 100), near=(62, 28, 72), ground=(88, 46, 80), sun=(255, 176, 96), sp=(0.28, 0.55)),
    "night": dict(top=(6, 9, 32), bot=(34, 50, 116), far=(40, 56, 112), mid=(26, 38, 84), near=(14, 22, 54), ground=(30, 40, 74), sun=(232, 236, 255), sp=(0.72, 0.2)),
}
TYPES = ["sky", "mountain", "forest", "ocean", "city", "palace", "temple", "battlefield", "cave", "cosmos", "river", "fire"]
MOODS = ["calm", "tense", "epic", "dark", "divine"]
EFFECTS = ["embers", "sparks", "smoke", "rain", "petals", "lightning", "rays", "shockwave", "fire", "stars", "mist", "shake", "ship"]
OBJECTS = ["clock", "train", "calendar", "compass"]
BEHIND = {"rays", "stars", "fire", "ship"}


def _adj(pal, typ, mood):
    p = {k: (v if isinstance(v, tuple) and k != "sp" else v) for k, v in pal.items()}
    cols = ["top", "bot", "far", "mid", "near", "ground"]
    if typ == "battlefield":
        p.update(top=(52, 12, 20), bot=(214, 82, 42), far=(110, 45, 44), mid=(80, 32, 34), near=(44, 20, 24), ground=(86, 46, 36))
    elif typ == "cosmos":
        p.update(top=(8, 4, 30), bot=(70, 26, 120), far=(40, 20, 90), mid=(30, 16, 70), near=(20, 10, 50), ground=(60, 40, 110))
    elif typ == "cave":
        p.update(top=(8, 6, 14), bot=(46, 28, 44), far=(30, 20, 34), mid=(22, 14, 26), near=(12, 8, 16), ground=(40, 28, 40))
    elif typ == "fire":
        p.update(top=(40, 10, 10), bot=(255, 140, 44), far=(130, 50, 30), mid=(90, 34, 26), near=(50, 20, 16), ground=(70, 36, 26))
    elif typ == "palace":
        p["mid"] = mix(p["mid"], (214, 170, 80), 0.45)
        p["near"] = mix(p["near"], (170, 120, 50), 0.35)
    elif typ == "city":
        p.update(mid=(91, 112, 132), near=(58, 76, 96), ground=(118, 125, 132))
    if mood == "dark":
        for k in cols: p[k] = shade(p[k], 0.62)
    elif mood == "tense":
        for k in cols: p[k] = mix(p[k], (150, 30, 30), 0.22)
    elif mood == "epic":
        p["top"] = shade(p["top"], 0.8); p["bot"] = mix(p["bot"], (255, 150, 70), 0.25)
    elif mood == "divine":
        p["bot"] = mix(p["bot"], (255, 225, 150), 0.4); p["top"] = mix(p["top"], (90, 80, 170), 0.3)
    return p


def ridge(rng, y, amp, step, jag=True):
    pts, x, i = [], -480, 0
    while x <= W + 480:
        hh = amp * (rng.uniform(0.45, 1.0) if i % 2 == 0 else rng.uniform(0.0, 0.4))
        pts.append((x, y - hh))
        x += step * rng.uniform(0.7, 1.3); i += 1
    return pts


class World:
    def __init__(self, bg, effects, seed=1, objects=None):
        self.type = bg.get("type") if bg.get("type") in TYPES else "sky"
        self.time = bg.get("time") if bg.get("time") in TIME else "day"
        self.mood = bg.get("mood") if bg.get("mood") in MOODS else "calm"
        self.fx = [e for e in effects if e in EFFECTS]
        self.objects = objects or []
        self.p = _adj(TIME[self.time], self.type, self.mood)
        self.rng = random.Random(seed * 977 + 13)
        r = self.rng
        p = self.p
        self.far = ridge(r, HZ - 120, 340, 150)
        self.mid = ridge(r, HZ + 10, 230, 120)
        self.trees = [(r.uniform(-450, W + 450), r.uniform(0.75, 1.35)) for _ in range(16)]
        self.trees2 = [(r.uniform(-450, W + 450), r.uniform(0.9, 1.6)) for _ in range(9)]
        self.city = []
        x = -420
        while x < W + 450:
            w = r.uniform(90, 210)
            self.city.append((x, w, r.uniform(160, 480), r.choice(["dome", "flat", "spire", "dome"])))
            x += w * r.uniform(0.7, 1.0)
        self.spears = [(r.uniform(-450, W + 450), r.uniform(140, 300), r.uniform(-30, 30), r.random() < 0.3) for _ in range(46)]
        self.stars = [(r.random() * W, r.random() * (HZ - 80), r.random() * 6.28, r.uniform(1, 3.2)) for _ in range(150)]
        self.clouds = [(r.uniform(-300, W + 300), r.uniform(120, 760), r.uniform(0.7, 1.6), r.uniform(8, 22)) for _ in range(9)]
        self.parts = [(r.random(), r.random(), r.uniform(0.4, 1.3), r.random() * 6.28) for _ in range(90)]
        self.grass = [(r.uniform(-450, W + 450), r.uniform(0.7, 1.4)) for _ in range(34)]
        self.crystals = [(r.uniform(0, W), r.uniform(1100, 1380), r.uniform(26, 62)) for _ in range(7)]

    # ---------------------------------------------------------------- helpers
    def _poly_fill(self, c, pts, color, bottom=H + 60, par=0.0, camx=0.0, a=255):
        off = camx * (1 - par)
        path = skia.Path()
        path.moveTo(pts[0][0] + off, bottom)
        for x, y in pts:
            path.lineTo(x + off, y)
        path.lineTo(pts[-1][0] + off, bottom)
        path.close()
        c.drawPath(path, fillp(color, a))

    # ---------------------------------------------------------------- back
    def draw_back(self, c, t, camx=0.0):
        p, typ = self.p, self.type
        c.drawRect(skia.Rect.MakeLTRB(-200, -200, W + 200, H + 200),
                   lin_paint(0, 0, 0, HZ + 200, [p["top"], p["bot"]]))
        sx, sy = p["sp"]
        sun_c = p["sun"]
        if typ not in ("cave", "cosmos"):
            night = self.time == "night"
            R = 84 if not night else 62
            c.drawCircle(sx * W + camx * 0.9, sy * HZ, R * 3.4, rad_paint(sx * W + camx * 0.9, sy * HZ, R * 3.4, [(*sun_c, 150), (*sun_c, 0)]))
            c.drawCircle(sx * W + camx * 0.9, sy * HZ, R, fillp(sun_c))
            if night:
                c.drawCircle(sx * W + camx * 0.9 + 22, sy * HZ - 8, R * 0.92, fillp(p["top"]))
        if self.time == "night" or typ == "cosmos" or "stars" in self.fx:
            self._stars(c, t, camx)
        if typ == "cosmos":
            self._cosmos(c, t, camx)
        if "rays" in self.fx or self.mood == "divine":
            self._rays(c, t)
        if typ not in ("cave", "cosmos", "fire"):
            self._clouds(c, t, camx)
        if typ in ("mountain", "sky", "forest", "palace", "temple", "battlefield", "river", "ocean", "fire"):
            snow = typ == "mountain"
            self._poly_fill(c, self.far, mix(p["far"], (255, 255, 255), 0.25 if snow else 0.0), par=0.2, camx=camx)
            if snow:
                for x, y in self.far[::2]:
                    c.drawPath(poly([(x + camx * 0.8 - 40, y + 70), (x + camx * 0.8, y), (x + camx * 0.8 + 40, y + 70)]), fillp((248, 250, 255)))
        if typ in ("mountain", "forest", "river", "temple", "battlefield", "fire", "sky"):
            self._poly_fill(c, self.mid, p["mid"], par=0.4, camx=camx)
        if typ == "forest":
            self._forest(c, t, camx)
        elif typ == "palace":
            self._city(c, t, camx)
        elif typ == "city":
            self._modern_city(c, t, camx)
        elif typ == "temple":
            self._temple(c, t, camx)
        elif typ == "battlefield":
            self._army(c, t, camx)
        elif typ == "cave":
            self._cave_back(c, t, camx)
        elif typ == "fire":
            self._flames(c, t, camx)
        if "fire" in self.fx and typ != "fire":
            self._flames(c, t, camx)
        self._ground(c, t, camx)
        if "ship" in self.fx:
            self._ship(c, t, camx)

    def draw_objects(self, c, t):
        for obj in self.objects:
            age = t - obj["start"]
            if age < 0:
                continue
            enter = ease(age / 0.4)
            c.save()
            c.translate(obj["x"] * W, obj["y"] * H + (1 - enter) * 44)
            c.scale(obj["scale"] * enter, obj["scale"] * enter)
            getattr(self, "_object_" + obj["type"])(c, age)
            c.restore()

    def _object_clock(self, c, t):
        oval(c, 0, 0, 154, 154, (42, 52, 72), 10, (18, 22, 38))
        oval(c, 0, 0, 132, 132, (245, 239, 218), 5, (194, 164, 112))
        for i in range(12):
            a = i * math.pi / 6 - math.pi / 2
            inner, outer = (102, 120) if i % 3 == 0 else (110, 119)
            c.drawLine(inner * math.cos(a), inner * math.sin(a),
                       outer * math.cos(a), outer * math.sin(a),
                       strokep((48, 52, 64), 7 if i % 3 == 0 else 4))
        minute = t * 0.35 - math.pi / 2
        hour = t * 0.035 - math.pi / 2
        c.drawLine(0, 0, 78 * math.cos(hour), 78 * math.sin(hour), strokep((42, 54, 72), 13))
        c.drawLine(0, 0, 106 * math.cos(minute), 106 * math.sin(minute), strokep((185, 66, 54), 8))
        c.drawCircle(0, 0, 12, fillp((226, 178, 70)))

    def _object_train(self, c, t):
        bob = 3 * math.sin(t * 3)
        c.drawLine(-370, 145 + bob, 370, 145 + bob, strokep((30, 34, 48), 12))
        c.drawLine(-370, 165 + bob, 370, 165 + bob, strokep((210, 197, 166), 6))
        for x in (-255, -85, 85):
            outlined(c, poly([(x - 76, -56 + bob), (x + 72, -56 + bob),
                              (x + 72, 94 + bob), (x - 76, 94 + bob)]), (46, 94, 126), 8)
            for wx in (x - 42, x + 34):
                outlined(c, poly([(wx - 19, -31 + bob), (wx + 19, -31 + bob),
                                  (wx + 19, 12 + bob), (wx - 19, 12 + bob)]), (188, 218, 228), 4)
        outlined(c, poly([(152, 15 + bob), (185, -90 + bob), (252, -90 + bob),
                          (285, -20 + bob), (334, -20 + bob), (334, 95 + bob), (152, 95 + bob)]),
                 (180, 71, 54), 8)
        outlined(c, poly([(206, -85 + bob), (240, -85 + bob), (259, -34 + bob), (191, -34 + bob)]),
                 (196, 220, 226), 5)
        c.drawRect(skia.Rect.MakeLTRB(264, -18 + bob, 302, 70 + bob), fillp((238, 191, 89)))
        c.drawRect(skia.Rect.MakeLTRB(193, -125 + bob, 242, -89 + bob), fillp((43, 49, 60)))
        for x, r in ((-255, 34), (-85, 34), (85, 34), (225, 42), (310, 34)):
            cy = 105 + bob
            c.drawCircle(x, cy, r, fillp((35, 38, 48)))
            c.drawCircle(x, cy, r * 0.56, fillp((209, 175, 104)))
            angle = t * 2.8
            for arm in range(4):
                a = angle + arm * math.pi / 2
                c.drawLine(x, cy, x + r * 0.48 * math.cos(a), cy + r * 0.48 * math.sin(a),
                           strokep((65, 66, 70), 4))
        for i in range(3):
            r = 18 + i * 13 + 5 * math.sin(t * 2 + i)
            c.drawCircle(174 + i * 10, -166 - i * 17 + bob, r, fillp((226, 232, 238), 85 - i * 18))

    def _object_calendar(self, c, t):
        c.save()
        c.rotate(2 * math.sin(t * 0.7))
        outlined(c, poly([(-132, -160), (132, -160), (132, 160), (-132, 160)]), (247, 241, 220), 8)
        c.drawRect(skia.Rect.MakeLTRB(-132, -160, 132, -84), fillp((176, 55, 55)))
        c.drawLine(-72, -176, -72, -130, strokep((50, 54, 68), 12))
        c.drawLine(72, -176, 72, -130, strokep((50, 54, 68), 12))
        for row in range(4):
            for col in range(5):
                x, y = -82 + col * 40, -48 + row * 43
                color = (202, 68, 57) if (row, col) == (2, 3) else (103, 113, 122)
                c.drawCircle(x, y, 7 if (row, col) == (2, 3) else 5, fillp(color))
        c.restore()

    def _object_compass(self, c, t):
        oval(c, 0, 0, 142, 142, (225, 232, 226), 9, (50, 61, 71))
        oval(c, 0, 0, 116, 116, (248, 243, 220), 4, (177, 152, 102))
        for i in range(8):
            a = i * math.pi / 4
            c.drawLine(0, 0, 99 * math.cos(a), 99 * math.sin(a),
                       strokep((116, 125, 126), 4))
        a = 0.15 * math.sin(t * 0.8) - math.pi / 2
        tip = (88 * math.cos(a), 88 * math.sin(a))
        tail = (-43 * math.cos(a), -43 * math.sin(a))
        outlined(c, poly([(tip[0], tip[1]), (-18 * math.sin(a), 18 * math.cos(a)),
                          (tail[0], tail[1]), (18 * math.sin(a), -18 * math.cos(a))]),
                 (191, 57, 54), 4)
        c.drawCircle(0, 0, 10, fillp((54, 68, 81)))

    def _ship(self, c, t, camx):
        c.save()
        c.translate(800 + camx * 0.7, GY - 150 + 7 * math.sin(t * 1.3))
        c.rotate(1.6 * math.sin(t * 0.9))
        c.scale(1.25, 1.25)
        wood, dark = (126, 82, 44), (82, 52, 28)
        for mx, mh in ((-20, 330), (110, 260)):
            c.drawLine(mx, -10, mx, -mh, strokep(OUT, 14)); c.drawLine(mx, -10, mx, -mh, strokep((110, 74, 40), 8))
        for mx, top, wd in ((-20, -310, 120), (110, -245, 96)):
            sail = smooth([(mx - wd, top), (mx + wd, top), (mx + wd * 0.9 + 8, top + 150), (mx - wd * 0.9 + 8, top + 160)])
            outlined(c, sail, (244, 234, 208), 5)
            c.drawLine(mx, top + 20, mx + 6, top + 140, strokep((196, 36, 36), 16)); c.drawLine(mx - 52, top + 78, mx + 58, top + 82, strokep((196, 36, 36), 16))
        hull = smooth([(-190, -14), (-170, 62), (-70, 96), (130, 96), (200, 50), (222, -22), (150, -8), (-120, -10)])
        outlined(c, hull, wood, 6)
        c.drawRect(skia.Rect.MakeLTRB(-196, -52, -120, -10), fillp(dark)); c.drawRect(skia.Rect.MakeLTRB(-196, -52, -120, -10), strokep(OUT, 4))
        for i in range(5):
            c.drawCircle(-100 + i * 62, 40, 8, fillp((30, 24, 24)))
        c.drawPath(poly([(110, -260), (160, -248 + 6 * math.sin(t * 4)), (110, -236)]), fillp((200, 40, 40)))
        c.restore()

    def _stars(self, c, t, camx):
        for x, y, ph, r in self.stars:
            a = 150 + 100 * math.sin(t * 2 + ph)
            c.drawCircle(x + camx * 0.95, y, r, fillp((255, 255, 240), a))

    def _cosmos(self, c, t, camx):
        for i, (x, y, r, col_) in enumerate([(220, 520, 380, (150, 60, 220)), (860, 760, 330, (60, 110, 230)), (540, 300, 300, (230, 80, 150))]):
            c.drawCircle(x + camx * 0.6, y, r, rad_paint(x + camx * 0.6, y, r, [(*col_, 110), (*col_, 0)]))
        a = t * 0.12
        for k in range(180):
            ang = k * 0.2 + a
            rad = 14 + k * 2.4
            c.drawCircle(540 + camx * 0.5 + math.cos(ang) * rad * 1.5, 640 + math.sin(ang) * rad * 0.55, 2.2, fillp((255, 235, 255), 150))

    def _rays(self, c, t):
        ox, oy = W * 0.5, 120
        col_ = (255, 226, 150)
        for i in range(14):
            a = math.radians(i * 360 / 14 + t * 6)
            a2 = a + math.radians(7)
            c.drawPath(poly([(ox, oy), (ox + math.cos(a) * 2600, oy + math.sin(a) * 2600), (ox + math.cos(a2) * 2600, oy + math.sin(a2) * 2600)]), fillp(col_, 34))

    def _clouds(self, c, t, camx):
        col_ = mix(self.p["bot"], (255, 255, 255), 0.55)
        for i, (x, y, s, sp) in enumerate(self.clouds):
            xx = ((x + t * sp + 400) % (W + 800)) - 400 + camx * 0.15
            for dx, dy, r in ((0, 0, 60), (60, 14, 52), (-60, 16, 48), (22, -26, 50), (110, 24, 38), (-108, 26, 36)):
                c.drawCircle(xx + dx * s, y + dy * s, r * s, fillp(col_, 150))

    def _forest(self, c, t, camx):
        for lay, (trees, par, col_, hh) in enumerate(((self.trees, 0.55, mix(self.p["mid"], self.p["near"], 0.5), 520),
                                                       (self.trees2, 0.85, self.p["near"], 760))):
            for x, s in trees:
                X = x + camx * (1 - par)
                sway = 6 * math.sin(t * 0.9 + x)
                base = GY - 10 - lay * 10
                c.drawRect(skia.Rect.MakeLTRB(X - 14 * s, base - hh * 0.55 * s, X + 14 * s, base), fillp(shade(col_, 0.7)))
                for dx, dy, r in ((0, -hh * 0.62, 120), (-80, -hh * 0.5, 90), (80, -hh * 0.5, 90), (0, -hh * 0.82, 90)):
                    c.drawCircle(X + dx * s + sway, base + dy * s, r * s, fillp(col_))

    def _city(self, c, t, camx):
        base = GY - 20
        col_ = mix(self.p["mid"], (230, 190, 90), 0.35)
        win = (255, 226, 130)
        for x, w, h, kind in self.city:
            X = x + camx * 0.4
            c.drawRect(skia.Rect.MakeLTRB(X, base - h, X + w, base), fillp(col_))
            c.drawRect(skia.Rect.MakeLTRB(X, base - h, X + w, base - h + 12), fillp(GOLD_))
            if kind == "dome":
                c.drawOval(skia.Rect.MakeLTRB(X + w * 0.1, base - h - w * 0.55, X + w * 0.9, base - h + w * 0.2), fillp(GOLD_))
                c.drawLine(X + w / 2, base - h - w * 0.55, X + w / 2, base - h - w * 0.75, strokep(GOLD_, 5))
            elif kind == "spire":
                c.drawPath(poly([(X + w * 0.15, base - h), (X + w * 0.5, base - h - 190), (X + w * 0.85, base - h)]), fillp(GOLD_))
            for yy in range(int(base - h + 40), int(base - 40), 60):
                for k in range(1, int(w // 38)):
                    c.drawRect(skia.Rect.MakeXYWH(X + k * 34 - 5, yy, 14, 24), fillp(win, 200 if self.time in ("night", "dusk", "dawn") else 90))

    def _modern_city(self, c, t, camx):
        base = GY - 20
        facades = [(74, 91, 110), (103, 113, 123), (83, 105, 121)]
        for i, (x, w, h, _) in enumerate(self.city):
            X = x + camx * 0.4
            facade = facades[i % len(facades)]
            c.drawRect(skia.Rect.MakeLTRB(X, base - h, X + w, base), fillp(facade))
            c.drawRect(skia.Rect.MakeLTRB(X, base - h, X + w, base - h + 14), fillp((169, 178, 181)))
            for wx in range(int(X + 20), int(X + w - 12), 42):
                for wy in range(int(base - h + 48), int(base - 28), 58):
                    alpha = 150 + 70 * (0.5 + 0.5 * math.sin(t * 0.5 + i + wx * 0.01))
                    c.drawRect(skia.Rect.MakeLTRB(wx, wy, wx + 19, wy + 27),
                               fillp((236, 218, 164), alpha))
            c.drawLine(X, base - h, X + w, base - h, strokep((178, 188, 195), 4, 180))

    def _temple(self, c, t, camx):
        X = W * 0.5 + camx * 0.45
        col_ = mix(self.p["mid"], (226, 186, 120), 0.4)
        y = GY - 10
        for i in range(9):
            w = 560 - i * 56
            h = 70 - i * 2
            c.drawRect(skia.Rect.MakeLTRB(X - w / 2, y - h, X + w / 2, y), fillp(shade(col_, 1 - i * 0.02)))
            c.drawRect(skia.Rect.MakeLTRB(X - w / 2, y - h, X + w / 2, y - h + 6), fillp(GOLD_))
            y -= h
        c.drawPath(poly([(X - 40, y), (X, y - 110), (X + 40, y)]), fillp(GOLD_))
        c.drawLine(X, y - 110, X, y - 190, strokep(GOLD_, 6))
        c.drawPath(poly([(X, y - 190), (X + 56, y - 170), (X, y - 150)]), fillp((226, 80, 40)))
        for sx in (-1, 1):
            xx = X + sx * 420
            c.drawRect(skia.Rect.MakeLTRB(xx - 70, GY - 330, xx + 70, GY - 10), fillp(shade(col_, 0.92)))
            c.drawPath(poly([(xx - 80, GY - 330), (xx, GY - 480), (xx + 80, GY - 330)]), fillp(GOLD_))

    def _army(self, c, t, camx):
        col_ = shade(self.p["near"], 0.7)
        for x, h, lean, flag in self.spears:
            X = x + camx * 0.35
            base = GY - 30
            c.drawRect(skia.Rect.MakeLTRB(X - 16, base - 130, X + 16, base), fillp(col_))
            c.drawCircle(X, base - 150, 17, fillp(col_))
            c.drawLine(X + 18, base - 20, X + 18 + lean, base - h - 60, strokep(col_, 5))
            c.drawPath(poly([(X + 18 + lean - 8, base - h - 56), (X + 18 + lean, base - h - 96), (X + 18 + lean + 8, base - h - 56)]), fillp(col_))
            if flag:
                w = 8 * math.sin(t * 3 + x)
                c.drawPath(poly([(X + 18 + lean, base - h - 50), (X + 80 + lean + w, base - h - 28), (X + 18 + lean, base - h - 6)]), fillp((190, 40, 40)))

    def _cave_back(self, c, t, camx):
        for x, y, s in self.crystals:
            X = x + camx * 0.5
            c.drawCircle(X, y, s * 3.2, rad_paint(X, y, s * 3.2, [(120, 200, 255, 120), (120, 200, 255, 0)]))
            c.drawPath(poly([(X - s * 0.4, y + s), (X, y - s * 1.5), (X + s * 0.4, y + s)]), fillp((150, 220, 255)))

    def _flames(self, c, t, camx):
        for i in range(26):
            x = -60 + i * 46 + camx * 0.3
            h = 300 + 160 * (0.5 + 0.5 * math.sin(t * 6 + i * 1.7)) + (i % 3) * 60
            sw = 22 * math.sin(t * 4 + i)
            for k, col_ in enumerate(((235, 70, 30), (255, 150, 40), (255, 225, 110))):
                f = 1 - k * 0.28
                c.drawPath(smooth([(x - 40 * f, GY), (x - 22 * f + sw * 0.4, GY - h * f * 0.5), (x + sw * f, GY - h * f), (x + 22 * f + sw * 0.4, GY - h * f * 0.5), (x + 40 * f, GY)]), fillp(col_, 230))

    def _ground(self, c, t, camx):
        p, typ = self.p, self.type
        if typ in ("ocean", "river"):
            c.drawRect(skia.Rect.MakeLTRB(-200, HZ + 60, W + 200, GY),
                       lin_paint(0, HZ, 0, GY, [mix(p["bot"], (30, 110, 170), 0.55), mix(p["near"], (20, 70, 120), 0.5)]))
            sx = p["sp"][0] * W
            for i in range(26):
                y = HZ + 40 + i * 14
                amp = 4 + i * 0.7
                path = skia.Path(); path.moveTo(-100, y)
                for x in range(-100, W + 140, 40):
                    path.lineTo(x + camx * 0.2, y + amp * math.sin(x * 0.02 + t * 1.8 + i))
                c.drawPath(path, strokep(mix(p["sun"], (255, 255, 255), 0.4), 2.5 + i * 0.08, 90 if i % 3 == 0 else 40))
            c.drawRect(skia.Rect.MakeLTRB(-200, GY - 30, W + 200, H + 200), lin_paint(0, GY - 30, 0, H, [mix(p["ground"], (220, 195, 140), 0.55), shade(p["ground"], 0.75)]))
            c.drawRect(skia.Rect.MakeLTRB(-200, GY - 34, W + 200, GY - 18), fillp((250, 250, 255), 140))
        elif typ in ("cosmos", "sky"):
            for i in range(14):
                x = -100 + i * 110 + camx * 0.9
                y = GY + 20 + (i % 3) * 22
                c.drawCircle(x, y, 120, fillp(mix(p["bot"], (255, 255, 255), 0.6), 235))
            c.drawRect(skia.Rect.MakeLTRB(-200, GY + 70, W + 200, H + 200), fillp(mix(p["bot"], (255, 255, 255), 0.6), 235))
        elif typ == "city":
            c.drawRect(skia.Rect.MakeLTRB(-200, GY - 40, W + 200, GY + 120), fillp((148, 151, 148)))
            c.drawRect(skia.Rect.MakeLTRB(-200, GY + 120, W + 200, H + 200), fillp((61, 69, 78)))
            c.drawLine(-200, GY + 116, W + 200, GY + 116, strokep((224, 222, 207), 8))
            for i in range(-1, 8):
                x = i * 190 + camx * 0.2
                c.drawRect(skia.Rect.MakeLTRB(x, GY + 290, x + 88, GY + 306), fillp((232, 219, 175), 180))
        else:
            c.drawRect(skia.Rect.MakeLTRB(-200, GY - 40, W + 200, H + 200),
                       lin_paint(0, GY - 40, 0, H, [p["ground"], shade(p["ground"], 0.6)]))
            c.drawRect(skia.Rect.MakeLTRB(-200, GY - 44, W + 200, GY - 32), fillp(mix(p["ground"], (255, 255, 255), 0.2), 160))
        if typ == "city":
            return
        # ground texture
        for x, s in self.grass:
            X = x + camx * 0.05
            if typ in ("battlefield", "cave", "fire"):
                c.drawPath(poly([(X - 26 * s, H - 40), (X, H - 40 - 30 * s), (X + 26 * s, H - 40)]), fillp(shade(p["ground"], 0.8)))
            else:
                for k in (-1, 0, 1):
                    c.drawPath(poly([(X + k * 9 - 4, GY + 30 + 140 * (s - 0.7)), (X + k * 14, GY - 8 + 140 * (s - 0.7)), (X + k * 9 + 4, GY + 30 + 140 * (s - 0.7))]), fillp(shade(p["ground"], 0.78)))

    # ---------------------------------------------------------------- front
    def draw_front(self, c, t, camx=0.0):
        p, typ = self.p, self.type
        if typ == "cave":
            rock = (10, 7, 12)
            for i in range(14):
                x = -80 + i * 90 + camx * 1.2
                c.drawPath(poly([(x, -60), (x + 46, 240 + (i % 3) * 110 + 60 * math.sin(i)), (x + 92, -60)]), fillp(rock))
            c.drawPath(poly([(-200, -60), (-200, H + 60), (60 + camx, H + 60), (140 + camx, 900), (40 + camx, 500), (110 + camx, -60)]), fillp(rock))
            c.drawPath(poly([(W + 200, -60), (W + 200, H + 60), (W - 60 + camx, H + 60), (W - 140 + camx, 900), (W - 40 + camx, 500), (W - 110 + camx, -60)]), fillp(rock))
        elif typ == "forest":
            for sx in (-1, 1):
                X = (W / 2 + sx * 560) + camx * 1.3
                c.drawRect(skia.Rect.MakeLTRB(X - 40, -50, X + 40, H + 50), fillp(shade(p["near"], 0.55)))
                for k in range(6):
                    c.drawCircle(X - sx * 70, 160 + k * 260, 130, fillp(shade(p["near"], 0.6), 240))
        elif typ == "ocean" or typ == "river":
            pass
        for e in self.fx:
            f = getattr(self, "_fx_" + e, None)
            if f and e not in BEHIND:
                f(c, t, camx)
        if self.mood == "dark":
            c.drawRect(skia.Rect.MakeLTRB(-200, -200, W + 200, H + 200), fillp((0, 0, 15), 60))
        elif self.mood == "divine":
            c.drawRect(skia.Rect.MakeLTRB(-200, -200, W + 200, H + 200), rad_paint(W / 2, H * 0.45, 1100, [(255, 235, 170, 0), (255, 235, 170, 0), (255, 225, 150, 70)], [0, 0.55, 1]))

    # ---------------------------------------------------------------- effects
    def _fx_embers(self, c, t, camx):
        for u, v, sp, ph in self.parts:
            y = H + 40 - ((t * 150 * sp + v * (H + 200)) % (H + 200))
            x = u * W + 38 * math.sin(t * 1.3 + ph)
            a = 230 * max(0.0, min(1.0, y / (H * 0.6)))
            r = 2.6 + 3 * sp
            c.drawCircle(x, y, r * 2.6, fillp((255, 120, 30), a * 0.25))
            c.drawCircle(x, y, r, fillp((255, 214, 120), a))

    def _fx_smoke(self, c, t, camx):
        for i in range(14):
            ph = ((t * 0.22 + i / 14) % 1)
            x = 80 + (i * 83) % (W - 100) + 30 * math.sin(t + i)
            y = GY - ph * 620
            r = 50 + ph * 130
            c.drawCircle(x, y, r, fillp((70, 62, 70), 150 * (1 - ph)))

    def _fx_rain(self, c, t, camx):
        pa = strokep((200, 220, 255), 2.2, 130, cap=False)
        for i in range(150):
            u, v, sp, ph = self.parts[i % len(self.parts)]
            x0 = ((i * 97.3) % (W + 300)) - 100
            y = ((t * 1500 * (0.8 + sp * 0.3) + i * 211) % (H + 200)) - 100
            c.drawLine(x0 + y * 0.18, y, x0 + y * 0.18 - 16, y + 52, pa)
        c.drawRect(skia.Rect.MakeLTRB(-200, -200, W + 200, H + 200), fillp((20, 30, 60), 50))

    def _fx_petals(self, c, t, camx):
        cols = [(255, 170, 200), (255, 230, 240), (255, 205, 110)]
        for i, (u, v, sp, ph) in enumerate(self.parts[:45]):
            y = ((t * 110 * sp + v * (H + 160)) % (H + 160)) - 80
            x = u * W + 60 * math.sin(t * 0.9 + ph)
            c.save(); c.translate(x, y); c.rotate(math.degrees(t * 1.2 + ph) % 360)
            c.drawOval(skia.Rect.MakeXYWH(-10, -5, 20, 10), fillp(cols[i % 3], 220))
            c.restore()

    def _fx_lightning(self, c, t, camx):
        cyc = 2.4
        k = int(t // cyc)
        lt = t - k * cyc
        if lt < 0.45:
            rng = random.Random(k * 31 + 7)
            a = max(0.0, 1 - lt / 0.45)
            c.drawRect(skia.Rect.MakeLTRB(-200, -200, W + 200, H + 200), fillp((255, 255, 255), 140 * a * a))
            x, y = rng.uniform(160, W - 160), -20
            pts = [(x, y)]
            while y < GY - 40:
                y += rng.uniform(70, 130); x += rng.uniform(-60, 60); pts.append((x, y))
            path = skia.Path(); path.moveTo(*pts[0])
            for q in pts[1:]:
                path.lineTo(*q)
            c.drawPath(path, strokep((140, 170, 255), 26, 160 * a))
            c.drawPath(path, strokep((255, 255, 255), 8, 255 * a))

    def _fx_sparks(self, c, t, camx):
        cx, cy = getattr(self, 'fp', (W / 2, GY - 330))
        ph = (t * 2.2) % 1
        rng = random.Random(int(t * 2.2) * 13 + 5)
        for i in range(16):
            a = rng.uniform(0, 6.28); r0 = 30 + ph * rng.uniform(120, 300)
            x, y = cx + math.cos(a) * r0, cy + math.sin(a) * r0 * 0.8
            c.drawLine(x, y, x + math.cos(a) * 28, y + math.sin(a) * 28, strokep((255, 230, 120), 4, 255 * (1 - ph)))
        c.drawCircle(cx, cy, 60 * (1 - ph) + 10, fillp((255, 240, 190), 200 * (1 - ph)))

    def _fx_shockwave(self, c, t, camx):
        cx, cy = getattr(self, 'fp', (W / 2, GY - 330))[0], GY - 20
        for k in range(2):
            ph = ((t * 0.9 + k * 0.5) % 1)
            c.drawOval(skia.Rect.MakeLTRB(cx - ph * 700, cy - ph * 150, cx + ph * 700, cy + ph * 150), strokep((255, 255, 255), 10 * (1 - ph) + 2, 200 * (1 - ph)))

    def _fx_mist(self, c, t, camx):
        for i in range(6):
            x = ((t * (14 + i * 5) + i * 300) % (W + 900)) - 450
            y = GY - 60 - i * 70
            c.drawOval(skia.Rect.MakeXYWH(x, y, 900, 120), blur_paint((255, 255, 255), 30, 60))

    def _fx_fire(self, c, t, camx):
        pass
