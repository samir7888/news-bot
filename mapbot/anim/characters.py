"""Parametric 2D puppet characters (flat vector style, bold outlines)."""
import math
import skia
from .skx import *

HIP_H, TL, UA, FA, TH, SH = 275, 185, 118, 112, 140, 140
GOLD = (236, 190, 62)
HEADS = ["human", "vanara", "demon", "lion", "elephant", "bird"]
CROWNS = ["kirita", "jata", "horns", "turban", "hair_bun", "helmet", "feathers", "none"]
PROPS = ["none", "sword", "mace", "bow", "trident", "chakra", "flute", "spear", "axe", "shield", "conch", "lotus", "mountain", "musket", "flag"]
EXTRAS = ["tail", "wings", "snake", "halo", "garland", "tilak", "third_eye", "moustache", "beard", "fangs", "ash", "crescent"]
EMOTIONS = ["neutral", "angry", "joy", "fear", "sad", "awe"]
BUILD = {"slim": 48, "normal": 58, "heavy": 74, "giant": 84}


def normalize(s):
    s = dict(s or {})
    pick = lambda v, allowed, d: v if v in allowed else d
    out = {
        "name": str(s.get("name", "hero")),
        "gender": pick(s.get("gender"), ["male", "female"], "male"),
        "look": pick(s.get("look"), ["modern", "traditional"], "traditional"),
        "head": pick(s.get("head"), HEADS, "human"),
        "skin": s.get("skin", "#D9A074"),
        "hair": s.get("hair", "#1E1620"),
        "outfit": s.get("outfit", "#E8A33D"),
        "outfit2": s.get("outfit2", "#F4E8D0"),
        "crown": pick(s.get("crown"), CROWNS, "none"),
        "upper": pick(s.get("upper"), ["bare", "tunic", "armor"], "bare"),
        "lower": pick(s.get("lower"), ["dhoti", "skirt", "pants", "none"], "dhoti"),
        "build": pick(s.get("build"), list(BUILD), "normal"),
        "prop": pick(s.get("prop"), PROPS, "none"),
        "aura": s.get("aura"),
        "extras": [e for e in (s.get("extras") or []) if e in EXTRAS],
    }
    try:
        out["heads"] = max(1, min(10, int(s.get("heads", 1))))
    except Exception:
        out["heads"] = 1
    try:
        a = int(s.get("arms", 2))
        out["arms"] = a if a in (2, 4, 6, 8, 10) else 2
    except Exception:
        out["arms"] = 2
    out["extra_props"] = [p for p in (s.get("extra_props") or []) if p in PROPS and p != "none"]
    try:
        out["size"] = max(0.6, min(1.8, float(s.get("size", 1.0))))
    except Exception:
        out["size"] = 1.0
    return out


class Character:
    def __init__(self, spec):
        self.s = normalize(spec)
        s = self.s
        self.skin = hexrgb(s["skin"])
        self.hair = hexrgb(s["hair"], (30, 22, 30))
        self.outfit = hexrgb(s["outfit"])
        self.outfit2 = hexrgb(s["outfit2"], (244, 232, 208))
        self.SX = BUILD[s["build"]] * (0.88 if s["gender"] == "female" else 1.0)
        self.HX = self.SX * 0.55

    # ------------------------------------------------------------------ main
    def draw(self, c, cx, gy, scale, facing, pose, t, emotion="neutral", shadow=True):
        s = self.s
        k = scale * pose["scale"] * s["size"]
        if shadow:
            c.drawOval(skia.Rect.MakeXYWH(cx - 150 * k, gy - 14 * k, 300 * k, 30 * k), blur_paint((0, 0, 0), 9 * k, 90))
        c.save()
        c.translate(cx, gy)
        c.scale(facing * k, k)
        c.translate(0, pose["dy"])
        if pose["pivot"] == "feet" and pose["rot"]:
            c.rotate(pose["rot"])
        sit = pose["sit"]
        P = (pose["dx"], -42 + pose["bob"] if sit else -HIP_H + pose["crouch"] + pose["bob"])
        if pose["pivot"] == "pelvis" and pose["rot"]:
            c.translate(P[0], P[1])
            c.rotate(pose["rot"])
            c.translate(-P[0], -P[1])
        lean = pose["lean"]
        TLs = TL * (0.86 if sit else 1.0)
        Sc = (P[0] + rot(0, -TLs, lean)[0], P[1] + rot(0, -TLs, lean)[1])
        sh_r = (Sc[0] + rot(self.SX * 0.88, 0, lean)[0], Sc[1] + rot(self.SX * 0.88, 0, lean)[1])
        sh_l = (Sc[0] - rot(self.SX * 0.88, 0, lean)[0], Sc[1] - rot(self.SX * 0.88, 0, lean)[1])
        hc_off = rot(0, -(24 + 62), lean + pose["tilt"])
        Hc = (Sc[0] + hc_off[0], Sc[1] + hc_off[1])

        aura = pose["aura"] or s["aura"]
        if aura:
            ac = hexrgb(s["aura"], (255, 205, 90)) if s["aura"] else (255, 205, 90)
            pulse = 1 + 0.06 * math.sin(t * 3.1)
            c.drawCircle(Sc[0], Sc[1] - 60, 330 * pulse, rad_paint(Sc[0], Sc[1] - 60, 330 * pulse,
                                                                    [(*ac, 190), (*ac, 70), (*ac, 0)], [0, 0.5, 1]))
        if "halo" in s["extras"]:
            c.drawCircle(Hc[0], Hc[1], 104, strokep(GOLD, 9, 230))
            c.drawCircle(Hc[0], Hc[1], 104, strokep((255, 240, 180), 22, 70))
        if "wings" in s["extras"]:
            self._wings(c, Sc, t)
        if "tail" in s["extras"]:
            self._tail(c, P, t)
        if s["arms"] > 2:
            self._extra_arms(c, sh_r, sh_l, lean, t)

        if s["gender"] == "female":   # long hair falls behind the body
            c.save(); c.translate(Hc[0], Hc[1]); c.rotate(lean + pose["tilt"])
            back = smooth([(-62, -30), (-70, 60), (-80, 190), (-30, 250), (30, 250), (80, 190), (70, 60), (62, -30), (0, -70)])
            outlined(c, back, self.hair, 4)
            c.restore()
        # far arm (left)
        lj, le = ik(sh_l, (sh_l[0] + pose["lh"][0], sh_l[1] + pose["lh"][1]), UA, FA, "down")
        self._arm(c, sh_l, lj, le, far=True)
        # legs
        feet = {}
        if sit:
            self._crossed_legs(c)
        else:
            for side, key in ((-1, "lf"), (1, "rf")):
                hip = (P[0] + side * self.HX * 0.55, P[1] + 8)
                tgt = (P[0] * 0 + side * self.HX * 0.6 + pose[key][0], -pose[key][1])
                j, e = ik(hip, tgt, TH, SH, "forward")
                self._leg(c, hip, j, e, far=(side == -1))
        self._lower(c, P, pose, t, sit)
        self._torso(c, P, lean, TLs)
        # heads
        c.save()
        c.translate(Hc[0], Hc[1])
        c.rotate(lean + pose["tilt"])
        self._heads(c, emotion, t)
        c.restore()
        # near arm (right)
        rj, re = ik(sh_r, (sh_r[0] + pose["rh"][0], sh_r[1] + pose["rh"][1]), UA, FA, "down")
        self._arm(c, sh_r, rj, re, far=False)
        self._props(c, pose, le, re, t)
        c.restore()
        return {"head": Hc, "hand": re}

    # ------------------------------------------------------------------ body
    def _limb(self, c, a, j, e, w1, w2, color, color2=None):
        for p, q, w in ((a, j, w1), (j, e, w2)):
            c.drawLine(p[0], p[1], q[0], q[1], strokep(OUT, w + 8))
        c.drawLine(a[0], a[1], j[0], j[1], strokep(color2 or color, w1))
        c.drawLine(j[0], j[1], e[0], e[1], strokep(color, w2))

    def _arm(self, c, a, j, e, far):
        f = 0.82 if far else 1.0
        skin = shade(self.skin, f)
        sleeve = shade(self.outfit, f) if self.s["upper"] != "bare" else None
        w = 30 if self.SX < 70 else 38
        self._limb(c, a, j, e, w, w - 5, skin, sleeve)
        if self.s["upper"] == "bare":
            mx, my = (a[0] + j[0]) / 2, (a[1] + j[1]) / 2
            c.drawCircle(mx, my, w / 2 + 1, strokep(GOLD, 6))      # armlet
        elif self.s["upper"] == "armor":
            c.drawCircle(a[0], a[1], w * 0.75, fillp(shade(GOLD, f)))
            c.drawCircle(a[0], a[1], w * 0.75, strokep(OUT, 4))
        c.drawCircle(e[0], e[1], 16, fillp(skin))
        c.drawCircle(e[0], e[1], 16, strokep(OUT, 4))

    def _leg(self, c, a, j, e, far):
        f = 0.82 if far else 1.0
        skin = shade(self.skin, f)
        w = 40 if self.SX < 70 else 50
        self._limb(c, a, j, e, w, w - 8, skin)
        oval(c, e[0] + 12, e[1] - 4, 30, 14, shade(self.outfit2, 0.9) if self.s["lower"] == "none" else skin, 4)

    def _crossed_legs(self, c):
        oval(c, 0, -32, 142 * self.SX / 58, 36, self.cloth_color(), 5)
        oval(c, -52, -36, 26, 15, self.skin, 4)
        oval(c, 52, -36, 26, 15, self.skin, 4)
        c.drawLine(-80, -22, 80, -22, strokep(shade(self.cloth_color(), 0.75), 4))

    def cloth_color(self):
        return self.outfit2 if self.s["lower"] == "dhoti" else self.outfit

    def _lower(self, c, P, pose, t, sit):
        low = self.s["lower"]
        if low == "pants" and not sit:
            for side, key in ((-1, "lf"), (1, "rf")):
                hip = (P[0] + side * self.HX * 0.55, P[1] + 8)
                tgt = (side * self.HX * 0.6 + pose[key][0], -pose[key][1])
                joint, end = ik(hip, tgt, TH, SH, "forward")
                self._limb(c, hip, joint, end, 50, 42, self.outfit, shade(self.outfit, 0.82))
                oval(c, end[0] + 12, end[1] - 4, 30, 14, self.outfit2, 4)
            return
        if low == "none" or sit:
            return
        hx = self.HX
        top = P[1] - 4
        long = low == "skirt" or self.s["gender"] == "female"
        bottom = (-16) if long else P[1] + 135
        sway = 6 * math.sin(t * 2.2) + (pose["rf"][0] + pose["lf"][0]) * 0.2
        flare = 1.9 if long else 1.45
        path = skia.Path()
        path.moveTo(P[0] - hx * 1.25, top)
        path.lineTo(P[0] + hx * 1.25, top)
        path.quadTo(P[0] + hx * flare + sway * 0.4, (top + bottom) / 2, P[0] + hx * flare + sway, bottom)
        path.quadTo(P[0] + sway * 0.6, bottom + 14, P[0] - hx * flare + sway, bottom)
        path.quadTo(P[0] - hx * flare + sway * 0.4, (top + bottom) / 2, P[0] - hx * 1.25, top)
        path.close()
        col_ = self.cloth_color() if not long else self.outfit
        outlined(c, path, col_, 5)
        c.drawLine(P[0] - hx * flare + sway, bottom - 4, P[0] + hx * flare + sway, bottom - 4, strokep(GOLD, 8))
        for k in (-0.4, 0.1, 0.55):
            c.drawLine(P[0] + hx * k, top + 24, P[0] + hx * k * 1.3 + sway * 0.7, bottom - 18,
                       strokep(shade(col_, 0.8), 3))

    def _torso(self, c, P, lean, TLs):
        s = self.s
        SX, HX = self.SX, self.HX
        fem = s["gender"] == "female"
        waist = 0.66 if fem else 0.8
        pts = [(-HX * 1.15, 0), (-SX * waist, -TLs * 0.42), (-SX * 1.0, -TLs * 0.8), (-SX * 0.98, -TLs),
               (SX * 0.98, -TLs), (SX * 1.0, -TLs * 0.8), (SX * waist, -TLs * 0.42), (HX * 1.15, 0)]
        c.save()
        c.translate(P[0], P[1])
        c.rotate(lean)
        path = smooth(pts)
        base = self.skin if s["upper"] == "bare" else (self.outfit if s["upper"] == "tunic" else (66, 76, 98))
        outlined(c, path, base, 5)
        if s["upper"] == "bare":
            c.drawLine(-SX * 0.5, -TLs * 0.86, -8, -TLs * 0.8, strokep(shade(self.skin, 0.82), 3))
            c.drawLine(SX * 0.5, -TLs * 0.86, 8, -TLs * 0.8, strokep(shade(self.skin, 0.82), 3))
            if not fem:
                c.drawCircle(0, -TLs * 0.3, 3, fillp(shade(self.skin, 0.8)))
            # sacred thread / sash
            sash = skia.Path()
            sash.moveTo(-SX * 0.85, -TLs + 6); sash.lineTo(-SX * 0.55, -TLs + 4)
            sash.lineTo(SX * 0.85, -TLs * 0.25); sash.lineTo(SX * 0.6, -TLs * 0.18); sash.close()
            outlined(c, sash, self.outfit2, 3)
        elif s["upper"] == "tunic":
            c.drawLine(0, -TLs + 4, 0, -TLs * 0.55, strokep(self.outfit2, 6))
            c.drawLine(-SX * 0.98, -TLs * 0.85, SX * 0.98, -TLs * 0.85, strokep(shade(self.outfit, 0.8), 3))
        else:
            plate = smooth([(-SX * 0.7, -TLs * 0.96), (SX * 0.7, -TLs * 0.96), (SX * 0.6, -TLs * 0.45), (0, -TLs * 0.32), (-SX * 0.6, -TLs * 0.45)])
            outlined(c, plate, GOLD, 4)
            c.drawLine(0, -TLs * 0.96, 0, -TLs * 0.35, strokep(shade(GOLD, 0.7), 3))
        if "garland" in s["extras"] or s["upper"] == "bare":
            g = skia.Path()
            g.moveTo(-SX * 0.55, -TLs + 4)
            g.quadTo(0, -TLs * 0.45, SX * 0.55, -TLs + 4)
            c.drawPath(g, strokep(GOLD, 9))
            c.drawPath(g, strokep((255, 235, 150), 3))
            if "garland" in s["extras"]:
                c.drawPath(g, strokep((240, 90, 130), 6, 200))
        if "snake" in s["extras"]:
            sn = skia.Path()
            sn.moveTo(-SX * 0.7, -TLs + 2)
            sn.cubicTo(-SX * 0.4, -TLs * 0.55, SX * 0.5, -TLs * 0.9, SX * 0.8, -TLs * 0.55)
            c.drawPath(sn, strokep(OUT, 17))
            c.drawPath(sn, strokep((80, 160, 110), 11))
            oval(c, SX * 0.82, -TLs * 0.5, 13, 9, (80, 160, 110), 3)
        c.drawRect(skia.Rect.MakeLTRB(-HX * 1.15, -14, HX * 1.15, 2), fillp(GOLD))   # belt
        c.drawRect(skia.Rect.MakeLTRB(-HX * 1.15, -14, HX * 1.15, 2), strokep(OUT, 3))
        c.restore()

    def _tail(self, c, P, t):
        w = 8 * math.sin(t * 2.4)
        tail = skia.Path()
        tail.moveTo(P[0] - 14, P[1] - 10)
        tail.cubicTo(P[0] - 130, P[1] + 30, P[0] - 190 + w, P[1] - 90, P[0] - 120 + w * 1.5, P[1] - 210)
        c.drawPath(tail, strokep(OUT, 30))
        c.drawPath(tail, strokep(shade(self.skin, 0.9), 22))

    def _wings(self, c, Sc, t):
        flap = 1 + 0.06 * math.sin(t * 3.0)
        col_ = hexrgb(self.s["outfit"])
        for side in (-1, 1):
            w = skia.Path()
            w.moveTo(Sc[0] + side * 30, Sc[1] + 10)
            w.cubicTo(Sc[0] + side * 160, Sc[1] - 220 * flap, Sc[0] + side * 330, Sc[1] - 190 * flap, Sc[0] + side * 400, Sc[1] - 60)
            for i in range(5):
                x = Sc[0] + side * (400 - i * 70)
                w.quadTo(x - side * 20, Sc[1] + 70 + i * 4, x - side * 70, Sc[1] + 30 + i * 6)
            w.close()
            outlined(c, w, col_, 5)

    def _extra_arms(self, c, sh_r, sh_l, lean, t):
        n = (self.s["arms"] - 2) // 2
        props = self.s["extra_props"] or ["sword", "trident", "mace", "chakra"]
        for k in range(n):
            ang = 62 + k * 28
            for side, sh in ((1, sh_r), (-1, sh_l)):
                sw = 6 * math.sin(t * 1.9 + k * 1.3 + side)
                a = math.radians(ang + sw)
                tgt = (sh[0] + side * 215 * math.sin(a), sh[1] - 215 * math.cos(a) * 0.9 - 10)
                j, e = ik(sh, tgt, UA, FA, "down")
                self._arm(c, sh, j, e, far=True)
                pr = props[(k * 2 + (side > 0)) % len(props)]
                self._prop(c, pr, e, math.degrees(math.atan2(tgt[1] - sh[1], tgt[0] - sh[0])) , t)

    # ------------------------------------------------------------------ heads
    def _heads(self, c, emotion, t):
        n = self.s["heads"]
        if n > 1:
            slots = [(64, -22), (124, -52), (178, -88), (222, -128)]
            order = []
            for i in range(min(4, (n - 1) // 2)):
                order += [(-slots[i][0], slots[i][1]), (slots[i][0], slots[i][1])]
            if (n - 1) % 2 == 1:
                order.append((0, -150))
            for (dx, dy) in reversed(order):
                c.save()
                c.translate(dx, dy)
                c.scale(0.86, 0.86)
                self._head(c, emotion, t, dark=0.82)
                c.restore()
        self._head(c, emotion, t, dark=1.0)

    def _head(self, c, emotion, t, dark=1.0):
        s, kind = self.s, self.s["head"]
        skin = shade(self.skin, dark)
        if kind == "human":
            self._h_human(c, skin, emotion, t, demon=False)
        elif kind == "demon":
            self._h_human(c, skin, emotion, t, demon=True)
        elif kind == "vanara":
            self._h_vanara(c, skin, emotion, t)
        elif kind == "lion":
            self._h_lion(c, skin, emotion, t)
        elif kind == "elephant":
            self._h_elephant(c, skin, emotion, t)
        else:
            self._h_bird(c, skin, emotion, t)
        self._crown(c, dark)

    def _eyes(self, c, t, emo, ex=21, ey=-4, turn=7, sz=1.0, iris=(35, 22, 20), glow=None, brow=6, bcol=None):
        blink = (t % 3.7) < 0.11
        k = {"neutral": 1, "angry": 0.72, "joy": 0, "fear": 1.35, "sad": 0.82, "awe": 1.25}.get(emo, 1)
        bcol = bcol or self.hair
        for sx in (-1, 1):
            x = sx * ex + turn
            if blink or emo == "joy":
                p = skia.Path(); p.moveTo(x - 11 * sz, ey + 2); p.quadTo(x, ey - 9 * sz, x + 11 * sz, ey + 2)
                c.drawPath(p, strokep(OUT, 4))
            else:
                oval(c, x, ey, 11.5 * sz, 9.5 * sz * k, glow or (250, 250, 248), 3)
                c.drawCircle(x + 2.5, ey, 5.4 * sz, fillp(iris))
                c.drawCircle(x + 4.5, ey - 2, 1.8 * sz, fillp((255, 255, 255)))
            inner, outer = x - sx * 12 * sz, x + sx * 15 * sz
            by = ey - 19 * sz
            tilt = {"angry": (8, -5), "sad": (-8, 3), "fear": (-10, -6), "awe": (-8, -5), "joy": (-4, -3)}.get(emo, (-1, 0))
            c.drawLine(inner, by + tilt[0], outer, by + tilt[1], strokep(bcol, brow))

    def _mouth(self, c, emo, y=34, turn=4, fem=False):
        lip = (170, 60, 70) if fem else (110, 40, 45)
        x = turn
        if emo in ("neutral",):
            p = skia.Path(); p.moveTo(x - 10, y); p.quadTo(x, y + 4, x + 10, y)
            c.drawPath(p, strokep(lip, 4))
        elif emo == "angry":
            p = skia.Path(); p.moveTo(x - 15, y + 5); p.quadTo(x, y - 8, x + 15, y + 5); p.quadTo(x, y + 14, x - 15, y + 5)
            outlined(c, p, (70, 20, 30), 3)
            c.drawRect(skia.Rect.MakeLTRB(x - 10, y + 1, x + 10, y + 5), fillp((250, 250, 245)))
        elif emo == "joy":
            p = skia.Path(); p.moveTo(x - 17, y - 3); p.quadTo(x, y + 28, x + 17, y - 3); p.close()
            outlined(c, p, (90, 25, 35), 3)
            c.drawRect(skia.Rect.MakeLTRB(x - 12, y - 2, x + 12, y + 4), fillp((250, 250, 245)))
        elif emo == "sad":
            p = skia.Path(); p.moveTo(x - 10, y + 6); p.quadTo(x, y - 4, x + 10, y + 6)
            c.drawPath(p, strokep(lip, 4))
        else:
            oval(c, x, y + 3, 7 if emo == "fear" else 9, 8 if emo == "fear" else 11, (80, 25, 35), 3)

    def _h_human(self, c, skin, emo, t, demon):
        s = self.s
        fem = s["gender"] == "female"
        hair = self.hair
        ear = (14, 17)
        if demon:
            for sx in (-1, 1):
                outlined(c, poly([(sx * 48, -14), (sx * 96, -40), (sx * 56, 22)]), skin, 4)
        else:
            oval(c, -52, 2, 9, 15, skin, 3)
            oval(c, 52, 2, 9, 15, skin, 3)
        face = smooth([(-54, -8), (-49, -48), (0, -66), (49, -48), (54, -8), (42, 40 if not fem else 36), (0, 62 if not fem else 56), (-42, 40 if not fem else 36)])
        outlined(c, face, skin, 5)
        if s["crown"] not in ("turban",):
            cap = smooth([(-57, -6), (-58, -44), (-30, -71), (0, -77), (30, -71), (58, -44), (57, -6), (44, -30), (20, -43), (0, -40), (-20, -43), (-44, -30)])
            outlined(c, cap, hair, 4)
        ex = 21
        self._eyes(c, t, emo, ex=ex, glow=(255, 220, 90) if demon else None, iris=(160, 20, 20) if demon else (35, 22, 20),
                   brow=10 if demon else 6, sz=1.05 if fem else 1.0)
        nose = skia.Path(); nose.moveTo(7, 2); nose.quadTo(13, 14, 5, 18)
        c.drawPath(nose, strokep(shade(skin, 0.7), 3.5))
        if "moustache" in s["extras"] or demon:
            m = smooth([(-24, 26), (-12, 20), (0, 24), (12, 20), (24, 26), (12, 31), (0, 27), (-12, 31)])
            outlined(c, m, hair, 3)
        self._mouth(c, emo, y=37 if not (demon or "moustache" in s["extras"]) else 40, fem=fem)
        if fem and s["look"] != "modern":
            c.drawCircle(4, -30, 4.5, fillp((200, 30, 50)))
            for sx in (-1, 1):
                c.drawCircle(sx * 54, 24, 6, fillp(GOLD))
        if demon or "fangs" in s["extras"]:
            for sx in (-1, 1):
                c.drawPath(poly([(sx * 11 + 4, 37), (sx * 5 + 4, 37), (sx * 8 + 4, 52)]), fillp((250, 250, 245)))
        if "beard" in s["extras"]:
            b = smooth([(-40, 22), (-30, 60), (0, 92), (30, 60), (40, 22), (0, 40)])
            outlined(c, b, hair, 4)
        if "tilak" in s["extras"]:
            c.drawLine(4, -46, 4, -30, strokep((220, 40, 50), 5))
        if "ash" in s["extras"]:
            for dy in (-44, -38, -32):
                c.drawLine(-20, dy, 28, dy, strokep((240, 240, 235), 3.5))
        if "third_eye" in s["extras"]:
            oval(c, 4, -40, 4.5, 10, (200, 40, 40), 2)
        if "crescent" in s["extras"]:
            pass

    def _h_vanara(self, c, skin, emo, t):
        s = self.s
        face = mix(skin, (255, 232, 205), 0.55)
        for sx in (-1, 1):
            oval(c, sx * 58, -2, 14, 18, skin, 4)
            oval(c, sx * 58, -2, 7, 10, face, 0)
        for i, x in enumerate((-22, 0, 22)):
            c.drawPath(poly([(x - 10, -50), (x, -84 + abs(x) * 0.4), (x + 10, -50)]), fillp(self.hair))
        oval(c, 0, -4, 58, 60, skin, 5)
        oval(c, -21, -6, 24, 19, face, 0)
        oval(c, 21, -6, 24, 19, face, 0)
        oval(c, 4, 26, 36, 30, face, 4)
        self._eyes(c, t, emo, ex=19, ey=-6, turn=6, sz=0.95, bcol=shade(skin, 0.55), brow=8)
        for sx in (-1, 1):
            c.drawOval(skia.Rect.MakeXYWH(4 + sx * 6 - 3, 14, 6, 8), fillp((60, 30, 30)))
        self._mouth(c, emo, y=36, turn=4)
        if "fangs" in s["extras"]:
            for sx in (-1, 1):
                c.drawPath(poly([(sx * 12 + 4, 38), (sx * 6 + 4, 38), (sx * 9 + 4, 50)]), fillp((250, 250, 245)))
        if "tilak" in s["extras"]:
            c.drawLine(4, -52, 4, -38, strokep((230, 60, 40), 5))

    def _h_lion(self, c, skin, emo, t):
        mane = self.hair
        for i in range(16):
            a = i * (2 * math.pi / 16)
            r1, r2 = 70, 112
            pts = [(math.cos(a - 0.2) * r1, math.sin(a - 0.2) * r1), (math.cos(a) * r2, math.sin(a) * r2),
                   (math.cos(a + 0.2) * r1, math.sin(a + 0.2) * r1)]
            outlined(c, poly(pts), mane, 4)
        oval(c, 0, 0, 84, 84, mane, 4)
        oval(c, 0, 2, 56, 60, skin, 5)
        oval(c, 4, 26, 34, 28, mix(skin, (255, 235, 200), 0.5), 3)
        self._eyes(c, t, "angry" if emo == "neutral" else emo, ex=22, ey=-8, sz=1.0, glow=(255, 215, 70), iris=(120, 20, 10), brow=9)
        c.drawPath(poly([(-9, 10), (9, 10), (0, 22)]), fillp((70, 30, 40)))
        p = skia.Path(); p.moveTo(-22, 36); p.quadTo(0, 62, 26, 36); p.close()
        outlined(c, p, (90, 25, 35), 3)
        for sx in (-1, 1):
            c.drawPath(poly([(sx * 18 + 2, 38), (sx * 8 + 2, 38), (sx * 13 + 2, 58)]), fillp((250, 250, 245)))

    def _h_elephant(self, c, skin, emo, t):
        ear = shade(skin, 0.88)
        for sx in (-1, 1):
            oval(c, sx * 78, 0, 44, 58, ear, 5)
            oval(c, sx * 78, 6, 28, 40, mix(ear, (255, 190, 190), 0.4), 0)
        oval(c, 0, -2, 52, 60, skin, 5)
        trunk = skia.Path(); trunk.moveTo(0, 8); trunk.cubicTo(4, 60, 6, 110, 40, 118)
        c.drawPath(trunk, strokep(OUT, 44)); c.drawPath(trunk, strokep(skin, 36))
        for sx in (-1, 1):
            p = skia.Path(); p.moveTo(sx * 26, 30); p.quadTo(sx * 40, 80, sx * 58, 78)
            c.drawPath(p, strokep(OUT, 14)); c.drawPath(p, strokep((250, 245, 230), 8))
        self._eyes(c, t, emo, ex=26, ey=-14, sz=0.75, brow=5, bcol=shade(skin, 0.5))

    def _h_bird(self, c, skin, emo, t):
        oval(c, 0, -2, 54, 58, skin, 5)
        for i, x in enumerate((-26, -10, 8, 24)):
            c.drawPath(poly([(x - 8, -48), (x + 4, -92 + i % 2 * 12), (x + 14, -48)]), fillp(self.outfit))
        self._eyes(c, t, "angry" if emo == "neutral" else emo, ex=25, ey=-10, sz=0.9, glow=(255, 220, 70), iris=(40, 20, 10), brow=7)
        outlined(c, poly([(-16, 6), (16, 6), (4, 56)]), (250, 190, 50), 4)

    def _crown(self, c, dark=1.0):
        k = self.s["crown"]
        gold = shade(GOLD, dark)
        if k == "kirita":
            band = poly([(-47, -48), (47, -48), (46, -66), (-46, -66)])
            tier = poly([(-42, -66), (-30, -112), (-16, -104), (0, -168), (16, -104), (30, -112), (42, -66)])
            outlined(c, tier, gold, 5)
            outlined(c, band, shade(GOLD, 0.9 * dark), 4)
            c.drawCircle(0, -112, 9, fillp((200, 40, 60)))
            c.drawCircle(0, -112, 9, strokep(OUT, 3))
            for x in (-26, 26):
                c.drawCircle(x, -77, 5, fillp((60, 140, 220)))
            c.drawCircle(0, -146, 6, fillp((60, 180, 120)))
        elif k == "jata":
            oval(c, 0, -96, 36, 44, self.hair, 5)
            for x in (-18, 0, 18):
                c.drawLine(x, -62, x * 0.6, -128, strokep(shade(self.hair, 1.5), 3))
            moon = skia.Path(); moon.addArc(skia.Rect.MakeLTRB(2, -134, 54, -82), 110, 200)
            c.drawPath(moon, strokep(OUT, 14)); c.drawPath(moon, strokep((245, 245, 225), 8))
        elif k == "horns":
            for sx in (-1, 1):
                h = skia.Path(); h.moveTo(sx * 30, -58); h.cubicTo(sx * 66, -64, sx * 84, -110, sx * 62, -150)
                h.cubicTo(sx * 70, -100, sx * 46, -84, sx * 18, -66); h.close()
                outlined(c, h, (232, 218, 188), 4)
        elif k == "turban":
            oval(c, 0, -62, 62, 28, self.outfit, 5)
            oval(c, 0, -84, 44, 34, shade(self.outfit, 1.1), 5)
            c.drawCircle(0, -66, 8, fillp((200, 40, 60)))
        elif k == "hair_bun":
            oval(c, 0, -90, 26, 28, self.hair, 4)
        elif k == "helmet":
            steel = shade((176, 182, 194), dark)
            plume = skia.Path(); plume.moveTo(0, -100); plume.cubicTo(30, -150, 62, -140, 70, -108); plume.cubicTo(44, -122, 20, -116, 0, -100)
            outlined(c, plume, (200, 36, 40), 4)
            outlined(c, smooth([(-54, -34), (-52, -80), (0, -108), (52, -80), (54, -34)]), steel, 5)
            c.drawLine(0, -106, 0, -40, strokep(shade(steel, 0.7), 4))
            oval(c, 0, -36, 66, 12, shade(steel, 0.85), 5)
        elif k == "feathers":
            oval(c, 0, -54, 56, 12, self.outfit2, 4)
            cols = [(220, 60, 50), (255, 200, 60), (250, 250, 250), (60, 160, 120), (220, 60, 50), (255, 200, 60), (250, 250, 250)]
            for i, a in enumerate(range(-66, 67, 22)):
                c.save(); c.translate(0, -58); c.rotate(a)
                oval(c, 0, -52, 13, 50 + (i % 2) * 12, cols[i], 3)
                c.restore()

    # ------------------------------------------------------------------ props
    def _props(self, c, pose, le, re, t):
        pr = self.s["prop"]
        if pr == "none":
            return
        if pr == "bow":
            self._bow(c, le, re, pose, t)
            return
        if pr == "mountain":
            mid = ((le[0] + re[0]) / 2, min(le[1], re[1]) - 8)
            m = poly([(mid[0] - 190, mid[1]), (mid[0] - 60, mid[1] - 210), (mid[0] - 10, mid[1] - 150), (mid[0] + 70, mid[1] - 260), (mid[0] + 200, mid[1])])
            outlined(c, m, (110, 130, 100), 6)
            c.drawPath(poly([(mid[0] + 70, mid[1] - 260), (mid[0] + 20, mid[1] - 190), (mid[0] + 60, mid[1] - 180), (mid[0] + 100, mid[1] - 200)]), fillp((245, 248, 250)))
            return
        hand = le if pose["prop_hand"] == "l" else re
        self._prop(c, pr, hand, pose["prop_dir"], t)

    def _prop(self, c, kind, hand, ang, t):
        c.save()
        c.translate(hand[0], hand[1])
        c.rotate(ang)
        if kind == "sword":
            outlined(c, poly([(26, -7), (230, -5), (250, 0), (230, 5), (26, 7)]), (220, 226, 236), 4)
            c.drawLine(40, 0, 225, 0, strokep((255, 255, 255), 2))
            outlined(c, poly([(14, -22), (26, -22), (26, 22), (14, 22)]), GOLD, 4)
            c.drawLine(-22, 0, 14, 0, strokep((90, 50, 30), 9))
        elif kind == "mace":
            c.drawLine(-30, 0, 160, 0, strokep(OUT, 16)); c.drawLine(-30, 0, 160, 0, strokep((130, 85, 45), 10))
            for i in range(8):
                a = i * math.pi / 4
                c.drawPath(poly([(190 + math.cos(a - .25) * 40, math.sin(a - .25) * 40), (190 + math.cos(a) * 58, math.sin(a) * 58), (190 + math.cos(a + .25) * 40, math.sin(a + .25) * 40)]), fillp(GOLD))
            oval(c, 190, 0, 42, 42, GOLD, 5)
            oval(c, 180, -10, 10, 10, (255, 245, 190), 0)
        elif kind == "trident":
            c.drawLine(-60, 0, 300, 0, strokep(OUT, 14)); c.drawLine(-60, 0, 300, 0, strokep(GOLD, 8))
            for dy in (-34, 0, 34):
                c.drawLine(296, dy * 0.2, 372 + (0 if dy else 24), dy, strokep(OUT, 11))
                c.drawLine(296, dy * 0.2, 372 + (0 if dy else 24), dy, strokep((225, 230, 240), 6))
            c.drawLine(296, -34, 296, 34, strokep((225, 230, 240), 6))
        elif kind == "spear":
            c.drawLine(-60, 0, 320, 0, strokep(OUT, 14)); c.drawLine(-60, 0, 320, 0, strokep((130, 85, 45), 8))
            outlined(c, poly([(310, -20), (400, 0), (310, 20), (330, 0)]), (225, 230, 240), 4)
        elif kind == "axe":
            c.drawLine(-40, 0, 230, 0, strokep(OUT, 14)); c.drawLine(-40, 0, 230, 0, strokep((130, 85, 45), 8))
            outlined(c, smooth([(190, -20), (240, -78), (290, -60), (270, 0), (290, 60), (240, 78), (190, 20)]), (210, 218, 230), 4)
        elif kind == "chakra":
            sp = t * 400
            c.save(); c.translate(40, 0); c.rotate(sp)
            for i in range(12):
                a = i * math.pi / 6
                c.drawPath(poly([(math.cos(a - .14) * 46, math.sin(a - .14) * 46), (math.cos(a) * 64, math.sin(a) * 64), (math.cos(a + .14) * 46, math.sin(a + .14) * 46)]), fillp((255, 215, 90)))
            c.drawCircle(0, 0, 48, strokep(GOLD, 10)); c.drawCircle(0, 0, 48, strokep((255, 245, 200), 3))
            c.drawCircle(0, 0, 10, fillp((120, 210, 255)))
            c.restore()
            c.drawCircle(40, 0, 80, rad_paint(40, 0, 80, [(255, 230, 120, 120), (255, 230, 120, 0)]))
        elif kind == "flute":
            c.drawLine(0, 0, 170, 0, strokep(OUT, 14)); c.drawLine(0, 0, 170, 0, strokep((160, 110, 50), 8))
        elif kind == "musket":
            c.drawLine(-50, 0, 40, 0, strokep(OUT, 22)); c.drawLine(-50, 0, 40, 0, strokep((120, 78, 40), 15))
            c.drawLine(30, 0, 330, 0, strokep(OUT, 14)); c.drawLine(30, 0, 330, 0, strokep((90, 96, 108), 8))
        elif kind == "flag":
            c.drawLine(-60, 0, 340, 0, strokep(OUT, 12)); c.drawLine(-60, 0, 340, 0, strokep((140, 96, 56), 7))
            wv = 8 * math.sin(t * 4)
            fl = poly([(180, -4), (340, -4 + wv), (340, -86 + wv), (180, -86)])
            outlined(c, fl, self.outfit, 4)
            c.drawRect(skia.Rect.MakeLTRB(180, -48 + wv * 0.5, 340, -40 + wv * 0.5), fillp(self.outfit2))
        elif kind == "shield":
            oval(c, 40, 0, 62, 62, (190, 60, 50), 6); oval(c, 40, 0, 20, 20, GOLD, 4)
        elif kind == "conch":
            outlined(c, smooth([(0, -18), (40, -30), (74, 0), (40, 28), (0, 16)]), (250, 235, 215), 4)
        elif kind == "lotus":
            for i in range(-2, 3):
                c.save(); c.rotate(i * 26 - 90)
                oval(c, 30, 0, 32, 12, (250, 150, 190), 3)
                c.restore()
        c.restore()

    def _bow(self, c, le, re, pose, t):
        top, bot = (le[0] + 10, le[1] - 130), (le[0] + 10, le[1] + 130)
        b = skia.Path(); b.moveTo(*top); b.quadTo(le[0] + 95, le[1], *bot)
        c.drawPath(b, strokep(OUT, 16)); c.drawPath(b, strokep((150, 95, 50), 9))
        pull = pose["pull"]
        s = skia.Path(); s.moveTo(*top)
        if pull > 0.02:
            s.lineTo(re[0], re[1])
        s.lineTo(*bot)
        c.drawPath(s, strokep((245, 240, 230), 2.5))
        if pull > 0.05:
            c.drawLine(re[0], re[1], le[0] + 90, le[1], strokep(OUT, 8))
            c.drawLine(re[0], re[1], le[0] + 90, le[1], strokep((200, 160, 100), 4))
            c.drawPath(poly([(le[0] + 86, le[1] - 9), (le[0] + 120, le[1]), (le[0] + 86, le[1] + 9)]), fillp((225, 230, 240)))
        if pose["arrow"] is not None:
            x = le[0] + 60 + pose["arrow"] * 1100
            c.drawLine(x - 90, le[1], x, le[1], strokep(OUT, 8)); c.drawLine(x - 90, le[1], x, le[1], strokep((200, 160, 100), 4))
            c.drawPath(poly([(x, le[1] - 9), (x + 34, le[1]), (x, le[1] + 9)]), fillp((225, 230, 240)))
            c.drawLine(x - 160, le[1], x - 90, le[1], strokep((255, 255, 255), 3, 90))
