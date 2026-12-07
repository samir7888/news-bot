"""Animated map renderer (flat Mercator map + spinning globe) with highlights, labels, arrows,
true-scale country overlays, measurements, stat cards, flags."""
import math, os
import numpy as np
import skia
from .geo.data import Geo, WS, mercator, merc_point, haversine_km
from .geo import places
from .geo.flags import draw_flag
from .anim.skx import fillp, strokep, lin_paint, rad_paint, mix, shade, col, ease, poly, OUT

W, H = 1080, 1920
YEL, WHITE = (255, 214, 0), (255, 255, 255)

STYLES = {
    "modern": dict(top=(9, 38, 72), bot=(22, 88, 140), land=(188, 186, 148), border=(86, 92, 74), shelf=(90, 170, 220),
                   grat=(255, 255, 255), ink=(20, 30, 50), mount=(110, 96, 84), river=(90, 170, 235)),
    "dark": dict(top=(4, 8, 22), bot=(10, 26, 56), land=(34, 50, 82), border=(96, 140, 205), shelf=(40, 90, 170),
                 grat=(120, 170, 255), ink=(5, 8, 20), mount=(90, 110, 150), river=(90, 170, 255)),
    "parchment": dict(top=(224, 204, 166), bot=(200, 176, 134), land=(238, 224, 192), border=(120, 90, 56), shelf=(190, 160, 116),
                      grat=(110, 80, 50), ink=(70, 48, 26), mount=(120, 88, 58), river=(110, 140, 160)),
}

_FP = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "fonts/DejaVuSans-Bold.ttf",
       "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
_TF = None
_fonts = {}


def font(size):
    global _TF
    if _TF is None:
        for p in _FP:
            if os.path.exists(p):
                _TF = skia.Typeface.MakeFromFile(p)
                break
        else:
            _TF = skia.Typeface.MakeDefault()
    k = int(round(size))
    if k not in _fonts:
        _fonts[k] = skia.Font(_TF, k)
    return _fonts[k]


def tw(s, size):
    return font(size).measureText(s)


def text(c, s, x, y, size, fill=WHITE, outline=(0, 0, 0), ow=None, align="center", alpha=255):
    f = font(size)
    w = f.measureText(s)
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    if outline is not None:
        ow = ow if ow is not None else max(3.0, size * 0.13)
        p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=ow * 2, Color=col(outline, alpha))
        p.setStrokeJoin(skia.Paint.kRound_Join)
        c.drawString(s, x, y, f, p)
    c.drawString(s, x, y, f, fillp(fill, alpha))


def wrap(s, size, maxw):
    lines, cur = [], ""
    for w in s.split():
        t = (cur + " " + w).strip()
        if tw(t, size) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def back(p):
    p = max(0.0, min(1.0, p))
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2


def prefix(pts, p):
    """first fraction p of a polyline"""
    if p >= 1:
        return pts
    d = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    tot = sum(d) * max(p, 0.0)
    out, acc = [pts[0]], 0.0
    for i, seg in enumerate(d):
        if acc + seg >= tot:
            t = (tot - acc) / seg if seg else 0
            out.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t))
            return out
        out.append(pts[i + 1]); acc += seg
    return out


def hexc(h, d=(229, 57, 53)):
    try:
        h = str(h).lstrip("#")
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except Exception:
        return d


def _camera_endpoint(cam, move):
    cx, cy, k = cam
    if move == "hold":
        return cx, cy, k * 1.015
    if move == "push_in":
        return cx, cy, k * 1.32
    if move == "pull_out":
        return cx, cy, k / 1.25
    if move in ("travel_west", "travel_east"):
        cx += (-1 if move == "travel_west" else 1) * (W / k) * 0.08
    elif move in ("travel_north", "travel_south"):
        cy += (-1 if move == "travel_north" else 1) * (H / k) * 0.08
    else:
        return cx, cy, k * 1.06
    half_w, half_h = W / (2 * k), H / (2 * k)
    cx = min(max(cx, half_w), WS - half_w) if half_w < WS / 2 else WS / 2
    cy = min(max(cy, half_h), WS - half_h) if half_h < WS / 2 else WS / 2
    return cx, cy, k * 1.04


class MapRenderer:
    def __init__(self):
        self.geo = Geo("50m")
        self._ggeo = None
        self._cg = None
        for c in self.geo.countries:
            x0, y0 = merc_point(c.bbox[3], c.bbox[0])
            x1, y1 = merc_point(c.bbox[1], c.bbox[2])
            c.wb = (x0, y0, x1, y1)
            c.tone = 0.9 + 0.12 * ((sum(ord(ch) for ch in c.name) * 37) % 100) / 100

    # ------------------------------------------------------------ resolve
    def prepare(self, sc):
        g = self.geo
        P = lambda spec: places.resolve(g, spec)
        r = {"hl": [], "labels": [], "arrows": [], "measures": [], "routes": [], "feats": [], "pulses": []}
        for h in sc.get("highlight", []):
            c = g.find(h.get("country"))
            if c:
                r["hl"].append(dict(c=c, color=hexc(h.get("color")), start=float(h.get("start", 0.4)), reveal=h.get("reveal", "fade"),
                                    label=h.get("label")))
        for l in sc.get("labels", []):
            pos = P(l.get("at"))
            if pos:
                fl = g.find(l.get("flag")) if l.get("flag") else None
                r["labels"].append(dict(l, pos=pos, iso=(fl.iso if fl else None)))
        for a in sc.get("arrows", []):
            A, B = P(a.get("from")), P(a.get("to"))
            if A and B:
                r["arrows"].append(dict(a, A=A, B=B))
        for m in sc.get("measure", []):
            A, B = P(m.get("from")), P(m.get("to"))
            if A and B:
                r["measures"].append(dict(m, A=A, B=B, km=haversine_km(A, B)))
        for rt in sc.get("routes", []):
            pts = [P(p) for p in rt.get("points", [])]
            if all(pts) and len(pts) >= 2:
                r["routes"].append(dict(rt, pts=pts))
        for f in sc.get("features", []):
            if isinstance(f, str) and f.lower() in places.FEATURES:
                kind, pts = places.FEATURES[f.lower()]
                r["feats"].append(dict(kind=kind, pts=pts, name=f))
            elif isinstance(f, dict) and f.get("points"):
                r["feats"].append(dict(kind=f.get("kind", "route"), pts=[tuple(p) for p in f["points"]], name=f.get("name", "")))
        cm = sc.get("compare")
        if cm:
            c = g.find(cm.get("country")); at = P(cm.get("at"))
            if c and at:
                r["compare"] = dict(c=c, at=at, rot=float(cm.get("rotate", 90)), start=float(cm.get("start", 0.4)),
                                    color=hexc(cm.get("color"), (229, 57, 53)))
        for p in sc.get("pulses", []):
            pos = P(p)
            if pos:
                r["pulses"].append(pos)
        v = sc.get("view") or {}
        r["cam0"] = self._cam(v)
        r["cam1"] = self._cam(sc.get("view_end")) if sc.get("view_end") else \
            _camera_endpoint(r["cam0"], sc.get("camera_move", "drift"))
        sc["_r"] = r
        return sc

    def _cam(self, v):
        v = v or {}
        g = self.geo
        if v.get("fit"):
            cs = [g.find(n) for n in v["fit"] if g.find(n)]
            if cs:
                lon0 = min(c.mbbox[0] for c in cs); lon1 = max(c.mbbox[2] for c in cs)
                lat0 = min(c.mbbox[1] for c in cs); lat1 = max(c.mbbox[3] for c in cs)
                x0, y0 = merc_point(lat1, lon0); x1, y1 = merc_point(lat0, lon1)
                m = float(v.get("margin", 1.45))
                k = min(W / ((x1 - x0) * m), H * 0.8 / ((y1 - y0) * m))
                return ((x0 + x1) / 2, (y0 + y1) / 2 + float(v.get("shift", 0)) * (y1 - y0), k)
        if v.get("fit_points"):
            pts = [places.resolve(g, q) for q in v["fit_points"]]
            pts = [q for q in pts if q]
            if pts:
                lats, lons = [q[0] for q in pts], [q[1] for q in pts]
                x0, y0 = merc_point(max(lats), min(lons)); x1, y1 = merc_point(min(lats), max(lons))
                m = float(v.get("margin", 1.5))
                w_, h_ = max(x1 - x0, WS * 0.01), max(y1 - y0, WS * 0.01)
                k = min(W / (w_ * m), H * 0.8 / (h_ * m))
                return ((x0 + x1) / 2, (y0 + y1) / 2, k)
        ctr = places.resolve(g, v.get("center")) or (20.0, 0.0)
        span = float(v.get("span", 60))
        cx, cy = merc_point(*ctr)
        k = H / (span * WS / 360 / max(0.2, math.cos(math.radians(ctr[0]))))
        return (cx, cy, k)

    def cam(self, sc, lt, D):
        r = sc["_r"]
        e = ease(lt / max(0.1, D))
        a = r["cam0"]
        b = r["cam1"]
        k = math.exp(math.log(a[2]) + (math.log(b[2]) - math.log(a[2])) * e)
        return a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e, k

    # ------------------------------------------------------------ draw
    def draw(self, c, sc, lt, D):
        st = STYLES.get(sc.get("style"), STYLES["modern"])
        r = sc["_r"]
        c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), lin_paint(0, 0, 0, H, [st["top"], st["bot"]]))
        cx, cy, k = self.cam(sc, lt, D)
        vr = (cx - W / 2 / k, cy - H / 2 / k, cx + W / 2 / k, cy + H / 2 / k)
        S = lambda x, y: (W / 2 + (x - cx) * k, H / 2 + (y - cy) * k)
        c.save()
        c.translate(W / 2, H / 2); c.scale(k, k); c.translate(-cx, -cy)
        self._grat(c, st, k, vr)
        geo = self.geo if (k * WS / 360) > 14 else self.coarse()      # px per degree: coarse shapes when zoomed far out
        vis = [ct for ct in geo.countries if not (ct.wb[2] < vr[0] or ct.wb[0] > vr[2] or ct.wb[3] < vr[1] or ct.wb[1] > vr[3])]
        shelf, bord = strokep(st["shelf"], 16 / k, 55), strokep(st["border"], 1.3 / k, 170)
        for ct in vis:
            c.drawPath(geo.path(ct), shelf)
        for ct in vis:
            pth = geo.path(ct)
            c.drawPath(pth, fillp(shade(st["land"], ct.tone)))
            c.drawPath(pth, bord)
        for f in r["feats"]:
            self._feature(c, st, f, lt, k)
        for h in r["hl"]:
            self._highlight(c, h, lt, k, st)
        if "compare" in r:
            self._compare(c, r["compare"], lt, k)
        for rt in r["routes"]:
            self._route(c, rt, lt, k)
        for a in r["arrows"]:
            self._arrow(c, a, lt, k)
        for m in r["measures"]:
            self._measure_line(c, m, lt, k)
        c.restore()
        self._overlay(c, sc, r, lt, S, k, st)
        self._finish(c, sc, st)

    def coarse(self):
        if self._cg is None:
            self._cg = Geo("110m")
            for c_ in self._cg.countries:
                x0, y0 = merc_point(c_.bbox[3], c_.bbox[0]); x1, y1 = merc_point(c_.bbox[1], c_.bbox[2])
                c_.wb = (x0, y0, x1, y1)
                c_.tone = 0.9 + 0.12 * ((sum(ord(ch) for ch in c_.name) * 37) % 100) / 100
        return self._cg

    def _grat(self, c, st, k, vr):
        p = skia.Path()
        for lon in range(-180, 181, 10):
            x, _ = mercator(np.array([lon]), np.array([0]))
            p.moveTo(float(x[0]), 0); p.lineTo(float(x[0]), WS)
        for lat in range(-80, 81, 10):
            _, y = mercator(np.array([0]), np.array([lat]))
            p.moveTo(0, float(y[0])); p.lineTo(WS, float(y[0]))
        c.drawPath(p, strokep(st["grat"], 1.4 / k, 22, cap=False))

    def _highlight(self, c, h, lt, k, st):
        t = lt - h["start"]
        if t < 0:
            return
        a = ease(t / 0.7)
        path = self.geo.path(h["c"])
        pulse = 0.9 + 0.1 * math.sin(lt * 3)
        col_ = h["color"]
        c.save()
        if h["reveal"] in ("wipe_ns", "wipe_sn"):
            x0, y0, x1, y1 = h["c"].wb
            f = ease(t / 1.4)
            r = skia.Rect.MakeLTRB(x0 - 50, y0 - 50, x1 + 50, y0 + (y1 - y0) * f) if h["reveal"] == "wipe_ns" else \
                skia.Rect.MakeLTRB(x0 - 50, y1 - (y1 - y0) * f, x1 + 50, y1 + 50)
            c.clipRect(r)
            a = 1.0
        for wdt, al in ((30, 28), (18, 48), (9, 80)):
            c.drawPath(path, strokep(col_, wdt / k, al * a * pulse))
        c.drawPath(path, fillp(col_, 215 * a * pulse))
        c.drawPath(path, strokep((255, 255, 255), 2.6 / k, 210 * a))
        c.restore()

    def _compare(self, c, cm, lt, k):
        t = lt - cm["start"]
        if t < 0:
            return
        a = ease(t / 0.6)
        ang = cm["rot"] * (0.25 + 0.75 * ease(t / 1.2)) if t < 1.2 else cm["rot"]
        ct = cm["c"]
        lat0, lon0 = ct.center
        th = math.radians(ang)
        lat_t, lon_t = cm["at"]
        p = skia.Path()
        p.setFillType(skia.PathFillType.kEvenOdd)
        for ring in ct.main_rings:
            dx = (ring[:, 0] - lon0) * 111.32 * np.cos(np.radians(ring[:, 1]))
            dy = (ring[:, 1] - lat0) * 110.57
            rx = dx * math.cos(th) + dy * math.sin(th)       # clockwise rotation (north -> east for 90 deg)
            ry = -dx * math.sin(th) + dy * math.cos(th)
            lat = lat_t + ry / 110.57
            lon = lon_t + rx / (111.32 * np.cos(np.radians(lat)))
            x, y = mercator(lon, lat)
            p.addPoly([(float(u), float(v)) for u, v in zip(x, y)], True)
        for wdt, al in ((26, 30), (14, 55)):
            c.drawPath(p, strokep(cm["color"], wdt / k, al * a))
        c.drawPath(p, fillp(cm["color"], 200 * a))
        c.drawPath(p, strokep((255, 255, 255), 2.4 / k, 220 * a))

    def _feature(self, c, st, f, lt, k):
        pts = [merc_point(lat, lon) for lat, lon in f["pts"]]
        p = min(1.0, lt / 1.6)
        pp = prefix(pts, ease(p))
        if f["kind"] == "river":
            path = skia.Path(); path.moveTo(*pp[0])
            for q in pp[1:]:
                path.lineTo(*q)
            c.drawPath(path, strokep((10, 30, 60), 11 / k, 120)); c.drawPath(path, strokep(st["river"], 7 / k))
        elif f["kind"] == "route":
            path = skia.Path(); path.moveTo(*pp[0])
            for q in pp[1:]:
                path.lineTo(*q)
            c.drawPath(path, strokep((255, 255, 255), 5 / k, 230))
        else:   # mountains
            sp = 46 / k
            size = 30 / k
            for i in range(len(pp) - 1):
                (x0, y0), (x1, y1) = pp[i], pp[i + 1]
                seg = math.dist((x0, y0), (x1, y1))
                n = max(1, int(seg / sp))
                for j in range(n):
                    t = (j + 0.5) / n
                    x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + (j % 2) * 5 / k
                    s = size * (0.8 + 0.4 * ((i * 7 + j * 3) % 5) / 4)
                    c.drawPath(poly([(x - s * 0.9, y + s * 0.5), (x, y - s), (x + s * 0.9, y + s * 0.5)]), fillp(st["mount"]))
                    c.drawPath(poly([(x - s * 0.28, y - s * 0.45), (x, y - s), (x + s * 0.28, y - s * 0.45), (x, y - s * 0.3)]), fillp((246, 248, 252)))
                    c.drawPath(poly([(x - s * 0.9, y + s * 0.5), (x, y - s), (x + s * 0.9, y + s * 0.5)]), strokep(OUT, 1.6 / k, 160))

    def _route(self, c, rt, lt, k):
        t = lt - float(rt.get("start", 0.3))
        if t < 0:
            return
        pts = [merc_point(*p) for p in rt["pts"]]
        f = ease(t / float(rt.get("dur", 2.5)))
        pp = prefix(pts, f)
        color = hexc(rt.get("color"), (255, 255, 255))
        path = skia.Path(); path.moveTo(*pp[0])
        for q in pp[1:]:
            path.lineTo(*q)
        dash = skia.DashPathEffect.Make([22 / k, 16 / k], -lt * 40 / k)
        pnt = strokep(color, 6 / k, 240)
        pnt.setPathEffect(dash)
        c.drawPath(path, strokep((0, 0, 0), 10 / k, 90)); c.drawPath(path, pnt)
        x, y = pp[-1]
        c.drawCircle(x, y, 15 / k, fillp(color)); c.drawCircle(x, y, 15 / k, strokep(OUT, 3 / k))

    def _arrow(self, c, a, lt, k):
        t = lt - float(a.get("start", 0.5))
        if t < 0:
            return
        f = ease(t / float(a.get("dur", 1.1)))
        A, B = merc_point(*a["A"]), merc_point(*a["B"])
        curve = float(a.get("curve", 0.0))
        mx, my = (A[0] + B[0]) / 2, (A[1] + B[1]) / 2
        dx, dy = B[0] - A[0], B[1] - A[1]
        n = math.hypot(dx, dy) or 1
        Cx, Cy = mx - dy / n * n * curve, my + dx / n * n * curve
        pts = [((1 - u) ** 2 * A[0] + 2 * (1 - u) * u * Cx + u * u * B[0], (1 - u) ** 2 * A[1] + 2 * (1 - u) * u * Cy + u * u * B[1])
               for u in [i / 40 for i in range(0, int(40 * f) + 1)]]
        if len(pts) < 2:
            return
        color = hexc(a.get("color"), (255, 255, 255))
        path = skia.Path(); path.moveTo(*pts[0])
        for q in pts[1:]:
            path.lineTo(*q)
        w = float(a.get("width", 11))
        c.drawPath(path, strokep((0, 0, 0), (w + 8) / k, 110)); c.drawPath(path, strokep(color, w / k))
        (x0, y0), (x1, y1) = pts[-2], pts[-1]
        ang = math.atan2(y1 - y0, x1 - x0)
        s = w * 2.6 / k
        tip = (x1 + math.cos(ang) * s * 0.6, y1 + math.sin(ang) * s * 0.6)
        l = (x1 + math.cos(ang + 2.5) * s, y1 + math.sin(ang + 2.5) * s)
        r = (x1 + math.cos(ang - 2.5) * s, y1 + math.sin(ang - 2.5) * s)
        c.drawPath(poly([tip, l, r]), fillp(color)); c.drawPath(poly([tip, l, r]), strokep((0, 0, 0), 3 / k, 150))

    def _measure_line(self, c, m, lt, k):
        t = lt - float(m.get("start", 0.8))
        if t < 0:
            return
        f = ease(t / 0.9)
        A, B = merc_point(*m["A"]), merc_point(*m["B"])
        E = (A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f)
        c.drawLine(*A, *E, strokep((0, 0, 0), 12 / k, 130))
        c.drawLine(*A, *E, strokep((255, 255, 255), 6 / k))
        for P, Q in ((A, B), (B, A)):
            if (P is B and f < 1):
                continue
            ang = math.atan2(Q[1] - P[1], Q[0] - P[0])
            s = 22 / k
            tip = P
            l = (P[0] + math.cos(ang + 0.45) * s, P[1] + math.sin(ang + 0.45) * s)
            r = (P[0] + math.cos(ang - 0.45) * s, P[1] + math.sin(ang - 0.45) * s)
            c.drawPath(poly([tip, l, r]), fillp((255, 255, 255)))

    # ------------------------------------------------------------ overlays (screen space)
    def _overlay(self, c, sc, r, lt, S, k, st):
        for m in r["measures"]:
            t = lt - float(m.get("start", 0.8))
            if t < 0.5:
                continue
            a = back((t - 0.5) / 0.4)
            (ax, ay), (bx, by) = S(*merc_point(*m["A"])), S(*merc_point(*m["B"]))
            mx, my = (ax + bx) / 2, (ay + by) / 2
            ang = math.degrees(math.atan2(by - ay, bx - ax))
            if ang > 90: ang -= 180
            if ang < -90: ang += 180
            km = m["km"]
            c.save(); c.translate(mx, my); c.rotate(ang); c.scale(a, a)
            l1 = m.get("text") or f"{km * 0.621371:,.0f} mi"
            l2 = "" if m.get("text") else f"{km:,.0f} km"
            text(c, l1, 0, -54 if l2 else -22, 62, YEL)
            if l2:
                text(c, l2, 0, -8, 48, WHITE)
            c.restore()
        for l in r["labels"]:
            t = lt - float(l.get("start", 0.6))
            if t < 0:
                continue
            a = back(t / 0.45)
            x, y = S(*merc_point(*l["pos"]))
            x += float(l.get("dx", 0)); y += float(l.get("dy", 0))
            self._label(c, l, x, y, a, st)
        for pos in r["pulses"]:
            x, y = S(*merc_point(*pos))
            for j in range(2):
                ph = ((lt * 0.8 + j * 0.5) % 1)
                c.drawCircle(x, y, 20 + ph * 90, strokep((255, 255, 255), 6 * (1 - ph) + 1, 230 * (1 - ph)))
            c.drawCircle(x, y, 11, fillp((255, 80, 60))); c.drawCircle(x, y, 11, strokep((255, 255, 255), 3))
        if sc.get("year"):
            t = lt - 0.1
            a = ease(t / 0.4)
            s = str(sc["year"])
            w = tw(s, 92) + 60
            c.save(); c.translate(56 + w / 2, 168 + (1 - a) * -40)
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-w / 2, -66, w, 100), 26, 26), fillp((15, 20, 40), 220 * a))
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-w / 2, -66, w, 100), 26, 26), strokep(YEL, 4, 255 * a))
            text(c, s, 0, 10, 92, YEL, None, alpha=255 * a)
            c.restore()
        if sc.get("title"):
            self._title(c, sc["title"], lt)
        if sc.get("stat"):
            self._stat(c, sc["stat"], lt)

    def _label(self, c, l, x, y, a, st):
        s = str(l.get("text", ""))
        style = l.get("style", "pill")
        iso = l.get("iso")
        c.save(); c.translate(x, y); c.scale(max(a, 0.01), max(a, 0.01))
        al = min(1.0, a) * 255
        if style == "title":
            text(c, s.upper(), 0, 30, int(l.get("size", 96)), WHITE, alpha=al)
        elif style == "number":
            text(c, s, 0, 24, int(l.get("size", 74)), YEL, alpha=al)
        elif style == "small":
            w = tw(s, 38) + (50 if iso else 0)
            if iso:
                draw_flag(c, iso, -w / 2, -17, 44, 30, al)
            text(c, s, (22 if iso else 0), 10, 38, WHITE, alpha=al)
        else:   # pill
            size = int(l.get("size", 42))
            fw = 62 if iso else 0
            w = tw(s, size) + 44 + fw
            hh = size + 28
            fill = (255, 214, 0) if style == "tag" else (14, 20, 40)
            tc = (20, 20, 30) if style == "tag" else WHITE
            rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-w / 2, -hh / 2, w, hh), hh / 2, hh / 2)
            c.drawRRect(rr, fillp(fill, 225 * min(1.0, a))); c.drawRRect(rr, strokep((255, 255, 255), 3, 230 * min(1.0, a)))
            if iso:
                draw_flag(c, iso, -w / 2 + 16, -hh / 2 + (hh - 34) / 2, 52, 34, al)
            text(c, s, fw / 2 + 6, size * 0.36, size, tc, None, alpha=al)
        c.restore()

    def _title(self, c, s, lt):
        a = ease(lt / 0.5)
        size = 92 if len(s) < 22 else 76 if len(s) < 40 else 62
        lines = wrap(s.upper(), size, 960)[:3]
        y = 250 + (1 - a) * -50
        for i, ln in enumerate(lines):
            text(c, ln, W / 2, y + i * size * 1.12, size, YEL if i == 0 else WHITE, alpha=255 * a)

    def _stat(self, c, stt, lt):
        t = lt - float(stt.get("start", 0.6))
        if t < 0:
            return
        a = back(t / 0.5)
        val, lab, sub = str(stt.get("value", "")), str(stt.get("label", "")), str(stt.get("sub", ""))
        size = 150 if len(val) < 8 else 112 if len(val) < 12 else 84
        w = max(tw(val, size), tw(lab, 56) if lab else 0, tw(sub, 40) if sub else 0) + 90
        hh = size + (70 if lab else 0) + (62 if sub else 0) + 40
        c.save(); c.translate(W / 2, 330 if stt.get("pos", "top") == "top" else 1450); c.scale(max(a, 0.01), max(a, 0.01))
        al = min(1.0, a) * 255
        rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-w / 2, -hh / 2, w, hh), 34, 34)
        c.drawRRect(rr, fillp((10, 16, 34), 232 * min(1.0, a))); c.drawRRect(rr, strokep(YEL, 5, al))
        y = -hh / 2 + size * 0.95 + 14
        text(c, val, 0, y, size, YEL, alpha=al)
        if lab:
            y += 62; text(c, lab.upper(), 0, y, 52, WHITE, alpha=al)
        if sub:
            y += 56; text(c, sub, 0, y, 38, (190, 205, 235), None, alpha=al)
        c.restore()

    def _finish(self, c, sc, st):
        if sc.get("style") == "parchment":
            c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), rad_paint(W / 2, H / 2, 1250, [(120, 80, 40, 0), (120, 80, 40, 0), (70, 44, 20, 150)], [0, 0.55, 1]))
            for off, wd in ((26, 7), (44, 2.5)):
                c.drawRect(skia.Rect.MakeLTRB(off, off, W - off, H - off), strokep((90, 62, 34), wd, 200, cap=False))
        else:
            c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), rad_paint(W / 2, H / 2, 1250, [(0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 10, 120)], [0, 0.6, 1]))

    # ------------------------------------------------------------ globe
    def draw_globe(self, c, sc, lt, D):
        if self._ggeo is None:
            self._ggeo = Geo("110m")
        g = self._ggeo
        gl = sc.get("globe") or {}
        e = ease(lt / max(0.1, D))
        lon_a, lon_b = float(gl.get("from_lon", gl.get("lon", 0) - 90)), float(gl.get("lon", 0))
        lon0 = lon_a + (lon_b - lon_a) * e
        lat0 = float(gl.get("lat", 10))
        R = 400 + 120 * e
        cx, cy = W / 2, 930
        c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), lin_paint(0, 0, 0, H, [(3, 6, 18), (10, 22, 50)]))
        rng = np.random.RandomState(4)
        for i in range(160):
            c.drawCircle(float(rng.rand() * W), float(rng.rand() * H), float(rng.rand() * 2 + 0.6), fillp((255, 255, 255), 80 + 150 * abs(math.sin(lt * 2 + i))))
        c.drawCircle(cx, cy, R * 1.18, rad_paint(cx, cy, R * 1.18, [(70, 140, 255, 140), (70, 140, 255, 0)], [0.8, 1.0]))
        c.drawCircle(cx, cy, R, lin_paint(cx - R, cy - R, cx + R, cy + R, [(18, 70, 130), (8, 32, 80)]))
        pl0, lo0 = math.radians(lat0), math.radians(lon0)
        hl = {h["country"].lower(): hexc(h.get("color")) for h in sc.get("highlight", []) if h.get("country")}

        def proj(ring):
            lo, la = np.radians(ring[:, 0]), np.radians(ring[:, 1])
            x = np.cos(la) * np.sin(lo - lo0)
            y = np.cos(pl0) * np.sin(la) - np.sin(pl0) * np.cos(la) * np.cos(lo - lo0)
            z = np.sin(pl0) * np.sin(la) + np.cos(pl0) * np.cos(la) * np.cos(lo - lo0)
            n = np.hypot(x, y) + 1e-9
            vis = z >= 0
            x = np.where(vis, x, x / n); y = np.where(vis, y, y / n)
            return cx + R * x, cy - R * y, vis

        c.save()
        c.clipPath(skia.Path.Circle(cx, cy, R), skia.ClipOp.kIntersect, True)
        hlpaths = []
        land = skia.Path(); land.setFillType(skia.PathFillType.kEvenOdd)
        for ct in g.countries:
            lo_ok = True
            cp = skia.Path(); cp.setFillType(skia.PathFillType.kEvenOdd)
            anyvis = False
            for poly_ in ct.polys:
                for ring in poly_:
                    X, Y, vis = proj(ring)
                    if vis.any():
                        anyvis = True
                        cp.addPoly([(float(a), float(b)) for a, b in zip(X, Y)], True)
            if not anyvis:
                continue
            key = ct.name.lower()
            hit = next((v for kname, v in hl.items() if g.find(kname) is ct), None)
            if hit:
                hlpaths.append((cp, hit))
            else:
                land.addPath(cp)
        c.drawPath(land, fillp((70, 128, 92)))
        c.drawPath(land, strokep((30, 60, 44), 1.4, 200))
        for cp, hit in hlpaths:
            a = ease((lt - float(gl.get("hl_start", 0.8))) / 0.8)
            for w_, al in ((26, 40), (14, 70)):
                c.drawPath(cp, strokep(hit, w_, al * a))
            c.drawPath(cp, fillp(hit, 235 * a))
            c.drawPath(cp, strokep((255, 255, 255), 2.4, 220 * a))
        c.drawCircle(cx, cy, R, rad_paint(cx - R * 0.35, cy - R * 0.4, R * 1.5, [(255, 255, 255, 40), (0, 0, 0, 0), (0, 0, 20, 150)], [0, 0.5, 1]))
        c.restore()
        if sc.get("title"):
            self._title(c, sc["title"], lt)
        if sc.get("stat"):
            self._stat(c, sc["stat"], lt)
