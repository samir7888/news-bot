"""Animated map renderer (flat Mercator map + spinning globe) with highlights, labels, arrows,
true-scale country overlays, measurements, stat cards, flags."""
import math, os, re
from pathlib import Path
from .country_flag_renderer import FLAGS_DIR, load_flag_svg_image
import numpy as np
import skia
from .geo.data import Geo, HighResGeo, WS, mercator, merc_point, haversine_km
from .geo import places
from .geo.flags import draw_flag
from .geo import satellite
from .anim.skx import fillp, strokep, lin_paint, rad_paint, mix, shade, col, ease, poly, OUT

W, H = 1080, 1920
YEL, WHITE = (255, 214, 0), (255, 255, 255)
SAFE_X, SAFE_Y = int(round(W * 0.06)), 96
CAPTION_TOP = 1520                      # ASS captions live below this line
MIN_LABEL, MIN_SUB, MIN_TITLE = 38, 30, 44
TEXT_BOXES = []                         # filled by text() for the QA script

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


def reset_text():
    TEXT_BOXES.clear()


def _record_text(c, s, x, y, size, w, align, role):
    try:
        # skia.Matrix is [scaleX, skewY, transX, skewX, scaleY, transY, ...].
        # Only record text drawn in screen space (no scale/skew); keep translations
        # so labels drawn under translate() still land at the right screen position.
        m = c.getTotalMatrix()
        if (abs(m[0] - 1) > 0.02 or abs(m[4] - 1) > 0.02
                or abs(m[1]) > 0.02 or abs(m[3]) > 0.02):
            return
        tx, ty = m[2], m[5]
    except Exception:
        return
    if align == "center":
        x0 = x - w / 2
    elif align == "right":
        x0 = x - w
    else:
        x0 = x
    TEXT_BOXES.append({"text": str(s), "role": role or "text", "size": int(round(size)),
                       "x0": float(x0 + tx), "x1": float(x0 + w + tx), "y0": float(y + ty - size * 0.92),
                       "y1": float(y + ty + size * 0.3)})


def text(c, s, x, y, size, fill=WHITE, outline=(0, 0, 0), ow=None, align="center", alpha=255, role=None, min_size=MIN_SUB):
    size = fit_size(s, W - 2 * SAFE_X, size, minimum=min_size)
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
    ax = x + w / 2 if align == "center" else x + w if align == "right" else x
    _record_text(c, s, ax, y, size, w, "center" if align == "center" else align, role)


def wrap(s, size, maxw):
    lines, cur = [], ""
    for w in s.split():
        if tw(w, size) > maxw:
            if cur:
                lines.append(cur)
                cur = ""
            part = ""
            for char in w:
                if part and tw(part + char, size) > maxw:
                    lines.append(part)
                    part = char
                else:
                    part += char
            cur = part
            continue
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


def fit_size(s, maxw, start, minimum=MIN_SUB):
    for size in range(int(start), minimum - 1, -2):
        if tw(s, size) <= maxw:
            return size
    return minimum


def fit_lines(s, maxw, start, minimum=MIN_SUB, max_lines=None):
    size = int(start)
    while size >= minimum:
        lines = wrap(s, size, maxw)
        if max_lines is None or len(lines) <= max_lines:
            return size, lines
        size -= 2
    return minimum, wrap(s, minimum, maxw)


def clamp_center(x, y, width, height):
    half_w, half_h = width / 2, height / 2
    min_x, max_x = SAFE_X + half_w, W - SAFE_X - half_w
    min_y, max_y = SAFE_Y + half_h, H - SAFE_Y - half_h
    return min(max(x, min_x), max_x), min(max(y, min_y), max_y)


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


def _country_alpha2(country):
    for key in ("ISO_A2_EH", "ISO_A2"):
        code = str(country.props.get(key, "")).upper()
        if re.fullmatch(r"[A-Z]{2}", code):
            return code
    return None


def _draw_flag_fill(canvas, path, flag_image, alpha):
    bounds = path.getBounds()
    if bounds.isEmpty():
        return
    canvas.save()
    canvas.clipPath(path, skia.ClipOp.kIntersect, True)
    canvas.drawImageRect(
        flag_image,
        skia.Rect.MakeWH(flag_image.width(), flag_image.height()),
        bounds,
        skia.SamplingOptions(),
        fillp(WHITE, alpha),
    )
    canvas.restore()


def _camera_endpoint(cam, move):
    cx, cy, k = cam
    if move == "hold":
        return cx, cy, k * 1.015
    if move == "push_in":
        return cx, cy, k * 1.42
    if move == "pull_out":
        return cx, cy, k / 1.45
    # Travel moves pan by 35% of the visible viewport so the motion is clearly
    # visible even at country-level zoom.  Previously 8% was nearly invisible.
    if move in ("travel_west", "travel_east"):
        cx += (-1 if move == "travel_west" else 1) * (W / k) * 0.35
    elif move in ("travel_north", "travel_south"):
        cy += (-1 if move == "travel_north" else 1) * (H / k) * 0.35
    else:
        return cx, cy, k * 1.08
    half_w, half_h = W / (2 * k), H / (2 * k)
    cx = min(max(cx, half_w), WS - half_w) if half_w < WS / 2 else WS / 2
    cy = min(max(cy, half_h), WS - half_h) if half_h < WS / 2 else WS / 2
    return cx, cy, k * 1.06


def count_up_text(s, p):
    """Animate the first number in a display string, preserving its format."""
    p = max(0.0, min(1.0, float(p)))
    if p >= 1.0:
        return s
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(s))
    if not m:
        return s
    raw = m.group(0)
    dec = len(raw.split(".")[1]) if "." in raw else 0
    try:
        target = float(raw.replace(",", ""))
    except Exception:
        return s
    val = target * ease(p)
    fmt = (f"{val:,.{dec}f}" if ("," in raw or target >= 1000) else f"{val:.{dec}f}")
    return s[:m.start()] + fmt + s[m.end():]


class MapRenderer:
    def __init__(self):
        self.geo = Geo("50m")
        self._ggeo = None
        self._cg = None
        self._hgeo = None
        self._hires_now = False
        self._last_exit_cam = None   # camera position at end of previous map scene
        self._flag_image_cache = {}
        for c in self.geo.countries:
            x0, y0 = merc_point(c.bbox[3], c.bbox[0])
            x1, y1 = merc_point(c.bbox[1], c.bbox[2])
            c.wb = (x0, y0, x1, y1)
            c.tone = 0.9 + 0.12 * ((sum(ord(ch) for ch in c.name) * 37) % 100) / 100

    # ------------------------------------------------------------ geodata
    def hires(self):
        """Natural Earth 10m, loaded lazily only when a scene is zoomed in."""
        if self._hgeo is None:
            try:
                self._hgeo = HighResGeo("10m")
            except Exception as e:
                print(f"[maps] 10m geodata unavailable, using 50m: {e}")
                self._hgeo = False
        return self._hgeo or None

    def path_for(self, ct, hires=None):
        hires = self._hires_now if hires is None else hires
        if hires:
            hg = self.hires()
            if hg is not None:
                hc = hg.find(ct.name)
                if hc is not None:
                    return hg.path(hc)
        return self.geo.path(ct)

    def geo_country(self, ct, hires=None):
        hires = self._hires_now if hires is None else hires
        if hires:
            hg = self.hires()
            if hg is not None:
                return hg.find(ct.name) or ct
        return ct


    # ------------------------------------------------------------ resolve
    def prepare(self, sc):
        g = self.geo
        P = lambda spec: places.resolve(g, spec)
        r = {"hl": [], "labels": [], "arrows": [], "measures": [], "routes": [], "feats": [], "pulses": []}
        for h in sc.get("highlight", []):
            c = g.find(h.get("country"))
            if c:
                alpha2 = _country_alpha2(c)
                flag_image = None
                if alpha2 and alpha2 not in self._flag_image_cache:
                    flag_path = FLAGS_DIR / f"{alpha2.lower()}.svg"
                    if flag_path.is_file():
                        self._flag_image_cache[alpha2] = load_flag_svg_image(alpha2)
                    else:
                        self._flag_image_cache[alpha2] = None
                        print(f"[maps] local flag unavailable for {c.name} ({alpha2}); using color highlight")
                if alpha2:
                    flag_image = self._flag_image_cache.get(alpha2)
                r["hl"].append(dict(c=c, color=hexc(h.get("color")), start=float(h.get("start", 0.4)), reveal=h.get("reveal", "fade"),
                                    label=h.get("label"), flag=flag_image))
        for l in sc.get("labels", []):
            pos = P(l.get("at"))
            if pos:
                raw_flag = l.get("flag")
                fl = g.find(raw_flag) if raw_flag else None
                if fl is None and raw_flag:
                    fl = g.by_iso.get(str(raw_flag).upper())
                iso = (fl.iso if fl else (str(raw_flag).upper() if raw_flag else None))
                r["labels"].append(dict(l, pos=pos, iso=iso, iso_name=(fl.name if fl else None)))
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
        ms = sc.get("merge_split")
        if isinstance(ms, dict):
            regions = []
            for name in ms.get("regions") or []:
                c = g.find(name)
                if c and all(c is not z["c"] for z in regions):
                    regions.append({"c": c, "name": c.name, "color": hexc(ms.get("colors", {}).get(c.name) if isinstance(ms.get("colors"), dict) else None,
                                                                            (229, 57, 53) if len(regions) % 2 == 0 else (30, 91, 198))})
            if regions:
                r["merge"] = {"regions": regions, "mode": "split" if ms.get("mode") == "split" else "merge",
                              "year": ms.get("year"), "label": ms.get("label", "")}
        v = sc.get("view") or {}
        cam0_desired = self._cam(v)
        cam1_desired = self._cam(sc.get("view_end")) if sc.get("view_end") else \
            _camera_endpoint(cam0_desired, sc.get("camera_move", "drift"))

        # Cross-scene continuity: if the previous map scene ended near where
        # this one starts, begin from that exit position so the camera flows
        # continuously rather than teleporting.  "Near" = centres within 25% of
        # the current viewport width, and zoom within 2× of each other.
        if getattr(self, '_last_exit_cam', None) is not None:
            ex, ey, ek = self._last_exit_cam
            dx = abs(ex - cam0_desired[0])
            dy = abs(ey - cam0_desired[1])
            vw = W / max(cam0_desired[2], ek)   # viewport width in map units
            zoom_ratio = max(cam0_desired[2], ek) / max(min(cam0_desired[2], ek), 1e-9)
            if dx < vw * 1.5 and dy < vw * 2.5 and zoom_ratio < 4.0:
                r["cam0"] = self._last_exit_cam
            else:
                r["cam0"] = cam0_desired
        else:
            r["cam0"] = cam0_desired
        r["cam1"] = cam1_desired
        # Record the exit cam for the next scene.
        self._last_exit_cam = r["cam1"]

        # Keep every animated object inside the visible frame at some point
        # during camera travel.  Use the UNION of cam0 and cam1 viewboxes so
        # labels/arrows on the destination are kept, not silently dropped.
        b0, b1 = self._view_box(r["cam0"]), self._view_box(r["cam1"])
        box = (min(b0[0], b1[0]), min(b0[1], b1[1]), max(b0[2], b1[2]), max(b0[3], b1[3]))
        drop = 0
        arrows = [a for a in r["arrows"] if self._inside(a["A"], box) and self._inside(a["B"], box)]
        drop += len(r["arrows"]) - len(arrows)
        routes = [rt for rt in r["routes"] if all(self._inside(p, box) for p in rt["pts"])]
        drop += len(r["routes"]) - len(routes)
        measures = [m for m in r["measures"] if self._inside(m["A"], box) and self._inside(m["B"], box)]
        drop += len(r["measures"]) - len(measures)
        labels = [l for l in r["labels"] if self._inside(l["pos"], box)]
        drop += len(r["labels"]) - len(labels)
        pulses = [p for p in r["pulses"] if self._inside(p, box)]
        drop += len(r["pulses"]) - len(pulses)
        r["arrows"], r["routes"], r["measures"], r["labels"], r["pulses"] = arrows, routes, measures, labels, pulses
        if drop:
            print(f"[maps] skipped {drop} off-screen route/arrow/label item(s)")

        sc["_r"] = r
        return sc

    def _view_box(self, cam):
        cx, cy, k = cam
        hw, hh = W / (2 * k), H / (2 * k)
        return (cx - hw, cy - hh, cx + hw, cy + hh)

    def _inside(self, p, box):
        x, y = merc_point(*p)
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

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
                # Use 70% of H so the country sits in the map band between the
                # year badge (top ~200 px) and caption strip (bottom ~400 px).
                k = min(W / ((x1 - x0) * m), H * 0.70 / ((y1 - y0) * m))
                # Shift centre upward slightly so the country is in the visual
                # midpoint of the safe map area (not the raw pixel centre).
                cy_shift = (y0 + y1) / 2 - float(v.get("shift", 0)) * (y1 - y0) * 0.08
                return ((x0 + x1) / 2, cy_shift, k)
        if v.get("fit_points"):
            pts = [places.resolve(g, q) for q in v["fit_points"]]
            pts = [q for q in pts if q]
            if pts:
                lats, lons = [q[0] for q in pts], [q[1] for q in pts]
                x0, y0 = merc_point(max(lats), min(lons)); x1, y1 = merc_point(min(lats), max(lons))
                m = float(v.get("margin", 1.5))
                w_, h_ = max(x1 - x0, WS * 0.01), max(y1 - y0, WS * 0.01)
                k = min(W / (w_ * m), H * 0.70 / (h_ * m))
                return ((x0 + x1) / 2, (y0 + y1) / 2, k)
        ctr = places.resolve(g, v.get("center")) or (20.0, 0.0)
        span = float(v.get("span", 60))
        cx, cy = merc_point(*ctr)
        k = H / (span * WS / 360 / max(0.2, math.cos(math.radians(ctr[0]))))
        return (cx, cy, k)

    def cam(self, sc, lt, D):
        r = sc["_r"]
        a = r["cam0"]
        b = r["cam1"]
        # Camera moves fast then settles, leaving time to read the map.
        TRAVEL_END = 0.55           # fraction of scene at which camera stops
        camera_start = max(0.0, min(float(sc.get("camera_start", 0.0)), max(0.0, D - 0.1)))
        travel_duration = max(0.1, (D - camera_start) * TRAVEL_END)
        raw = ease((lt - camera_start) / travel_duration)
        if raw >= 1.0:
            return b
        # Logarithmic zoom interpolation prevents the "zoom through the earth"
        # artifact when k changes by a large factor.
        k = math.exp(math.log(a[2]) + (math.log(b[2]) - math.log(a[2])) * raw)
        # Move the centre in proportion to the change in *view width*, not time:
        # on a big zoom-in a linear centre leaves the target off-screen mid-move
        # (camera deep-zoomed over empty sea). This keeps the target in frame.
        wa, wb = 1.0 / a[2], 1.0 / b[2]
        s_ = (wa - 1.0 / k) / (wa - wb) if abs(wa - wb) > 1e-9 * wa else raw
        s_ = max(0.0, min(1.0, s_))
        cx = a[0] + (b[0] - a[0]) * s_
        cy = a[1] + (b[1] - a[1]) * s_
        return cx, cy, k

    @staticmethod
    def _globe_fit_radius(country, lat0, lon0):
        """Return a globe scale that fits a country's visible outline above captions."""
        pl0, lo0 = math.radians(lat0), math.radians(lon0)
        max_x = max_y = 0.0
        for ring in country.main_rings:
            lo, la = np.radians(ring[:, 0]), np.radians(ring[:, 1])
            x = np.cos(la) * np.sin(lo - lo0)
            y = math.cos(pl0) * np.sin(la) - math.sin(pl0) * np.cos(la) * np.cos(lo - lo0)
            z = math.sin(pl0) * np.sin(la) + math.cos(pl0) * np.cos(la) * np.cos(lo - lo0)
            visible = z >= 0
            if visible.any():
                max_x = max(max_x, float(np.max(np.abs(x[visible]))))
                max_y = max(max_y, float(np.max(np.abs(y[visible]))))

        if max_x <= 0 or max_y <= 0:
            return 520.0
        half_width = (W - 2 * SAFE_X) * 0.39
        globe_cy = 930.0
        half_height = min(globe_cy - SAFE_Y, CAPTION_TOP - globe_cy) * 0.82
        return min(12000.0, max(520.0, min(half_width / max_x, half_height / max_y)))

    # ------------------------------------------------------------ draw
    def draw(self, c, sc, lt, D):
        st = STYLES.get(sc.get("style"), STYLES["modern"])
        r = sc["_r"]
        c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), lin_paint(0, 0, 0, H, [st["top"], st["bot"]]))
        cx, cy, k = self.cam(sc, lt, D)
        vr = (cx - W / 2 / k, cy - H / 2 / k, cx + W / 2 / k, cy + H / 2 / k)
        S = lambda x, y: (W / 2 + (x - cx) * k, H / 2 + (y - cy) * k)
        pxdeg = k * WS / 360
        self._hires_now = pxdeg > 16          # city/country-level zoom -> Natural Earth 10m
        c.save()
        c.translate(W / 2, H / 2); c.scale(k, k); c.translate(-cx, -cy)
        # satellite base for the default style (dark/parchment keep their look)
        sat = sc.get("style") in (None, "modern") and satellite.draw(c, vr)
        self._grat(c, st, k, vr)
        if not sat:
            self._waves(c, st, lt, k, vr)
        geo = self.geo if pxdeg > 3.6 else self.coarse()   # coarse shapes when zoomed far out
        vis = [ct for ct in geo.countries if not (ct.wb[2] < vr[0] or ct.wb[0] > vr[2] or ct.wb[3] < vr[1] or ct.wb[1] > vr[3])]
        if sat:
            # crisp vector coastlines over the (soft) imagery: the closer the zoom,
            # the more the natural-coloured vector land takes over from the texture
            tint = 25 + 140 * max(0.0, min(1.0, (pxdeg - 10) / 70))
            shelf = strokep((120, 205, 230), 10 / k, 45)
            bord = strokep((255, 255, 255), 1.2 / k, 115)
            land = (86, 120, 70)
        else:
            shelf, bord = strokep(st["shelf"], 16 / k, 55), strokep(st["border"], 1.3 / k, 170)
            land, tint = st["land"], 255
        for ct in vis:
            c.drawPath(self.path_for(ct), shelf)
        for ct in vis:
            pth = self.path_for(ct)
            c.drawPath(pth, fillp(shade(land, ct.tone), tint))
            c.drawPath(pth, bord)
        for f in r["feats"]:
            self._feature(c, st, f, lt, k)
        self._spotlight(c, r, lt, vr)
        for h in r["hl"]:
            self._highlight(c, h, lt, k, st)
        if "merge" in r:
            self._merge_map(c, r["merge"], lt, k, st)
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

    def _waves(self, c, st, lt, k, vr):
        """Animated sea swell under the land layer (only visible in water)."""
        sp = 150.0 / max(k, 0.35)
        n = 0
        y = math.floor(vr[1] / sp) * sp
        row = 0
        while y < vr[3] and n < 260:
            x = math.floor(vr[0] / sp) * sp + (sp * 0.5 if row % 2 else 0)
            while x < vr[2] and n < 260:
                ph = math.sin((x * 0.013 + y * 0.021) + lt * 1.5 + row * 0.7)
                ln = sp * 0.34
                amp = sp * 0.05
                p = skia.Path()
                p.moveTo(x, y + ph * amp)
                p.quadTo(x + ln * 0.5, y - amp * 1.5 + ph * amp, x + ln, y + ph * amp * 0.4)
                c.drawPath(p, strokep(mix(st["shelf"], (255, 255, 255), 0.55), max(1.0, 2.2 / max(k, 0.2)), 48 + 28 * (0.5 + 0.5 * ph)))
                n += 1
                x += sp
            y += sp * 0.62
            row += 1


    def _spotlight(self, c, r, lt, vr):
        """Dim everything except the highlighted countries (GeoStory spotlight)."""
        hls = r.get("hl") or []
        if not hls:
            return
        a = ease((lt - min(h["start"] for h in hls) + 0.1) / 0.6)
        if a <= 0:
            return
        p = skia.Path(); p.setFillType(skia.PathFillType.kEvenOdd)
        p.addRect(skia.Rect.MakeLTRB(vr[0] - 10, vr[1] - 10, vr[2] + 10, vr[3] + 10))
        for h in hls:
            if lt >= h["start"]:
                p.addPath(self.path_for(h["c"]))
        c.drawPath(p, fillp((4, 10, 24), 92 * a))

    def _highlight(self, c, h, lt, k, st):
        t = lt - h["start"]
        if t < 0:
            return
        a = ease(t / 0.7)
        path = self.path_for(h["c"])
        pulse = 0.9 + 0.1 * math.sin(lt * 3)
        col_ = h["color"]
        if h["reveal"] not in ("wipe_ns", "wipe_sn"):
            return self._build_up(c, h, path, t, lt, k, col_, pulse)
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
        if h.get("flag") is not None:
            _draw_flag_fill(c, path, h["flag"], 215 * a * pulse)
        else:
            c.drawPath(path, fillp(col_, 215 * a * pulse))
        c.drawPath(path, strokep((255, 255, 255), 2.6 / k, 210 * a))
        c.restore()

    def _build_up(self, c, h, path, t, lt, k, col_, pulse):
        """Border draws on -> colour floods out from the centre (lifted, with a
        shadow) -> ripple ring. Ported from the GeoStory highlight style."""
        b = path.getBounds()
        cx, cy = b.centerX(), b.centerY()
        reach = math.hypot(b.width(), b.height()) * 0.6 + 4 / k
        draw = ease(t / 0.55)
        flood = ease((t - 0.15) / 0.65)
        lift = 7.0 / k * flood
        # drop shadow under the lifted country
        if flood > 0:
            c.save(); c.translate(3.5 / k * flood, lift)
            c.drawPath(path, fillp((0, 0, 0), 120 * flood))
            c.restore()
        c.save(); c.translate(0, -lift * 0.35)
        for wdt, al in ((30, 26), (16, 46), (8, 80)):
            c.drawPath(path, strokep(col_, wdt / k, al * flood * pulse))
        if flood > 0:
            c.save()
            clip = skia.Path(); clip.addCircle(cx, cy, max(1e-3, reach * flood))
            c.clipPath(clip, doAntiAlias=True)
            if h.get("flag") is not None:
                _draw_flag_fill(c, path, h["flag"], 230 * pulse)
            else:
                c.drawPath(path, fillp(col_, 225 * pulse))
            c.restore()
        edge = strokep((255, 255, 255), 2.8 / k, 230)
        if draw < 1:
            edge.setPathEffect(skia.TrimPathEffect.Make(0.0, max(0.001, draw)))
        c.drawPath(path, edge)
        c.restore()
        # ripple ring once the colour has landed
        rp = (t - 0.55) / 1.1
        if 0 < rp < 1:
            ring = strokep((255, 255, 255), 3.2 / k, 170 * (1 - rp) ** 1.6)
            c.drawCircle(cx, cy, reach * (0.55 + 0.6 * ease(rp)), ring)

    def _compare(self, c, cm, lt, k):
        t = lt - cm["start"]
        if t < 0:
            return
        a = ease(t / 0.6)
        ang = cm["rot"] * (0.25 + 0.75 * ease(t / 1.2)) if t < 1.2 else cm["rot"]
        ct = self.geo_country(cm["c"])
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

    def _merge_map(self, c, m, lt, k, st):
        regs = m["regions"]
        if len(regs) < 2:
            return
        pts = [merc_point(*z["c"].center) for z in regs]
        ax = sum(p[0] for p in pts) / len(pts)
        ay = sum(p[1] for p in pts) / len(pts)
        a = ease((lt - 0.35) / 1.2)
        if a <= 0:
            return
        for z, (x, y) in zip(regs, pts):
            colr = z["color"]
            path = self.path_for(z["c"])
            c.drawPath(path, strokep(colr, 34 / k, 40 * a))
            c.drawPath(path, fillp(colr, 70 * a))
            dx, dy = ax - x, ay - y
            dist = math.hypot(dx, dy) or 1
            ux, uy = dx / dist, dy / dist
            if m["mode"] == "split":
                ux, uy = -ux, -uy
            for i in range(3):
                ph = ((lt * 0.55 + i / 3) % 1)
                px, py = x + dx * ph, y + dy * ph
                s = 26 / k
                ang = math.atan2(uy, ux)
                tip = (px + ux * s * 0.8, py + uy * s * 0.8)
                l = (px + math.cos(ang + 2.5) * s, py + math.sin(ang + 2.5) * s)
                r = (px + math.cos(ang - 2.5) * s, py + math.sin(ang - 2.5) * s)
                c.drawPath(poly([tip, l, r]), fillp(colr, 220 * a * (1 - 0.45 * ph)))
        if m["mode"] == "split":
            dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
            mx, my = (pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2
            d = math.hypot(dx, dy) or 1
            nx, ny = -dy / d, dx / d
            ln = d * 0.55 * a
            p = skia.Path()
            p.moveTo(mx - nx * ln, my - ny * ln); p.lineTo(mx + nx * ln, my + ny * ln)
            c.drawPath(p, strokep((255, 255, 255), 5 / k, 210 * a))


    def _feature(self, c, st, f, lt, k):
        pts = [merc_point(lat, lon) for lat, lon in f["pts"]]
        p = min(1.0, lt / 1.6)
        pp = prefix(pts, ease(p))
        if f["kind"] == "forest":
            if len(pts) < 3:
                return
            path = skia.Path()
            path.addPoly(pts, True)
            c.drawPath(path, fillp((30, 105, 54), 105 * ease(p)))
            c.drawPath(path, strokep((22, 75, 39), 2.5 / k, 210 * ease(p)))
        elif f["kind"] == "river":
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
        val = float(rt.get("value", 1.0) or 1.0)
        w = max(4.0, min(18.0, 5.0 + 4.5 * math.log1p(max(val, 0.1)))) / k
        path = skia.Path(); path.moveTo(*pp[0])
        for q in pp[1:]:
            path.lineTo(*q)
        dash = skia.DashPathEffect.Make([22 / k, 16 / k], -lt * 40 / k)
        pnt = strokep(color, w, 240)
        pnt.setPathEffect(dash)
        c.drawPath(path, strokep((0, 0, 0), w + 4 / k, 90)); c.drawPath(path, pnt)
        x, y = pp[-1]
        c.drawCircle(x, y, 15 / k, fillp(color)); c.drawCircle(x, y, 15 / k, strokep(OUT, 3 / k))
        if f < 1.0:
            ang = math.atan2(pp[-1][1] - pp[-2][1], pp[-1][0] - pp[-2][0]) if len(pp) > 1 else 0.0
            s = 22 / k
            for i in range(3):
                bx, by = x - math.cos(ang) * (18 + i * 12) / k, y - math.sin(ang) * (18 + i * 12) / k
                c.drawCircle(bx, by, (5 - i) / k, fillp((255, 255, 255), 150 - i * 40))
            c.save(); c.translate(x, y); c.rotate(math.degrees(ang))
            if rt.get("icon") == "plane":
                c.drawPath(poly([(s * 1.2, 0), (-s * 0.7, s * 0.62), (-s * 0.25, 0), (-s * 0.7, -s * 0.62)]), fillp(color))
                c.drawLine(-s * 0.2, 0, s * 0.5, 0, strokep((255, 255, 255), 3 / k))
            else:
                hull = skia.Path()
                hull.moveTo(-s * 0.9, -s * 0.18); hull.lineTo(s * 0.8, -s * 0.18)
                hull.lineTo(s * 0.55, s * 0.45); hull.lineTo(-s * 0.65, s * 0.45); hull.close()
                c.drawPath(hull, fillp((240, 240, 245)))
                c.drawPath(hull, strokep(OUT, 2.5 / k))
                c.drawLine(0, -s * 0.15, 0, -s * 1.25, strokep(OUT, 3 / k))
                c.drawPath(poly([(0, -s * 1.15), (s * 0.72, -s * 0.36), (0, -s * 0.36)]), fillp(color))
            c.restore()
        else:
            for i in range(2):
                ph = ((lt * 0.7 + i * 0.5) % 1)
                c.drawCircle(x, y, (18 + ph * 55) / k, strokep(color, (5 * (1 - ph) + 1) / k, 210 * (1 - ph)))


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
        try:
            val = float(a.get("value", 0) or 0)
        except Exception:
            val = 0.0
        w = float(a.get("width", 0) or (8.0 + min(18.0, 5.0 * math.log1p(max(val, 0.1))) if val else 11.0))
        c.drawPath(path, strokep((0, 0, 0), (w + 8) / k, 110)); c.drawPath(path, strokep(color, w / k))
        (x0, y0), (x1, y1) = pts[-2], pts[-1]
        ang = math.atan2(y1 - y0, x1 - x0)
        s = w * 2.6 / k
        tip = (x1 + math.cos(ang) * s * 0.6, y1 + math.sin(ang) * s * 0.6)
        l = (x1 + math.cos(ang + 2.5) * s, y1 + math.sin(ang + 2.5) * s)
        r = (x1 + math.cos(ang - 2.5) * s, y1 + math.sin(ang - 2.5) * s)
        c.drawPath(poly([tip, l, r]), fillp(color)); c.drawPath(poly([tip, l, r]), strokep((0, 0, 0), 3 / k, 150))
        flag = str(a.get("flag", "")).upper()
        if flag:
            fw, fh = 76 / k, 50 / k
            pole_x = x1
            pole_top = y1 - fh * 0.55
            pole_bottom = y1 + 13 / k
            c.drawLine(pole_x, pole_top, pole_x, pole_bottom, strokep((12, 18, 30), 4 / k, 230))
            c.drawCircle(pole_x, pole_bottom, 4 / k, fillp((255, 255, 255), 240))
            draw_flag(c, flag, pole_x + 3 / k, pole_top, fw, fh, int(255 * ease(t / 0.2)))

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
            l1 = m.get("text") or f"{km * 0.621371:,.0f} mi"
            l2 = "" if m.get("text") else f"{km:,.0f} km"
            s1 = fit_size(l1, W - 2 * SAFE_X - 80, 62)
            s2 = fit_size(l2, W - 2 * SAFE_X - 80, 48) if l2 else 0
            box_w = max(tw(l1, s1), tw(l2, s2) if l2 else 0) + 40
            box_h = 130 if l2 else 90
            rad = math.radians(ang)
            rot_w = abs(math.cos(rad)) * box_w + abs(math.sin(rad)) * box_h
            rot_h = abs(math.sin(rad)) * box_w + abs(math.cos(rad)) * box_h
            mx, my = clamp_center(mx, my, rot_w, rot_h)
            c.save(); c.translate(mx, my); c.rotate(ang); c.scale(a, a)
            text(c, l1, 0, -54 if l2 else -22, s1, YEL)
            if l2:
                text(c, l2, 0, -8, s2, WHITE)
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
        year_str = str(sc["year"]) if sc.get("year") else None
        if year_str:
            t = lt - 0.1
            a = ease(t / 0.4)
            size = fit_size(year_str, W - 2 * SAFE_X - 60, 92, 44)
            w = tw(year_str, size) + 60
            cx, cy = clamp_center(56 + w / 2, 184 + (1 - a) * -40, w, 100)
            c.save(); c.translate(cx, cy)
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-w / 2, -66, w, 100), 26, 26), fillp((15, 20, 40), 220 * a))
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-w / 2, -66, w, 100), 26, 26), strokep(YEL, 4, 255 * a))
            text(c, year_str, 0, 10, size, YEL, None, alpha=255 * a, role="year")
            c.restore()
        if "merge" in r:
            self._merge_overlay(c, r["merge"], lt)
        if sc.get("stat"):
            self._stat(c, sc["stat"], lt)

    def _merge_overlay(self, c, m, lt):
        regs = m["regions"][:2]
        if not regs:
            return
        a = ease((lt - 0.35) / 1.0)
        if a <= 0:
            return
        fw, fh = 210, 140
        cy = 1080
        if m["mode"] == "merge":
            xa0, xb0, xa1, xb1 = 250, 830, 340, 740
        else:
            xa0, xb0, xa1, xb1 = 340, 740, 250, 830
        xs = [xa0 + (xa1 - xa0) * a, xb0 + (xb1 - xb0) * a]
        for reg, x in zip(regs, xs):
            iso = reg["c"].iso
            c.save(); c.translate(x, cy); c.scale(0.8 + 0.2 * a, 0.8 + 0.2 * a)
            if iso:
                draw_flag(c, iso, -fw / 2, -fh / 2, fw, fh, 255)
            else:
                c.drawRect(skia.Rect.MakeXYWH(-fw / 2, -fh / 2, fw, fh), fillp(reg["color"]))
            c.restore()
            size, lines = fit_lines(str(reg["name"]).upper(), 330, 46, MIN_LABEL, 2)
            for j, ln in enumerate(lines):
                text(c, ln, x, cy + fh / 2 + 46 + j * size * 1.1, size, WHITE, role="label", min_size=MIN_LABEL)
        badge = f"{'MERGE' if m['mode'] == 'merge' else 'SPLIT'} {m.get('year') or ''}".strip()
        size = fit_size(badge, W - 2 * SAFE_X - 40, 54, MIN_LABEL)
        text(c, badge, W / 2, cy - fh / 2 - 60, size, YEL, role="label", min_size=MIN_LABEL)
        if m.get("label"):
            size, lines = fit_lines(m["label"], W - 2 * SAFE_X - 40, 46, MIN_LABEL, 2)
            for j, ln in enumerate(lines):
                text(c, ln, W / 2, 1400 + j * size * 1.1, size, WHITE, role="label", min_size=MIN_LABEL)

    def _label(self, c, l, x, y, a, st):
        s = str(l.get("text", ""))
        style = l.get("style", "pill")
        iso = l.get("iso")
        max_w = W - 2 * SAFE_X

        # A flag already names the country.  If the label repeats that name,
        # show the flag alone instead of flag + duplicate country text.
        if iso and style not in ("title", "number"):
            norm = s.strip().lower()
            names = {str(l.get("iso_name") or "").strip().lower(), str(iso).strip().lower()}
            if l.get("flag_only") or (norm and norm in names):
                fw2, fh2 = 104, 68
                x, y = clamp_center(x, y, fw2 + 18, fh2 + 18)
                c.save(); c.translate(x, y); c.scale(max(a, 0.01), max(a, 0.01))
                al = min(1.0, a) * 255
                c.drawRRect(skia.RRect.MakeRectXY(
                    skia.Rect.MakeXYWH(-fw2 / 2 - 7, -fh2 / 2 - 7, fw2 + 14, fh2 + 14), 14, 14),
                    fillp((10, 16, 34), 205 * min(1.0, a)))
                draw_flag(c, iso, -fw2 / 2, -fh2 / 2, fw2, fh2, al)
                c.restore()
                return

        if style == "title":
            size, lines = fit_lines(s.upper(), max_w - 24, min(int(l.get("size", 96)), 110), MIN_TITLE, 2)
            line_h = size * 1.12
            width = max((tw(line, size) for line in lines), default=0) + 24
            height = len(lines) * line_h
            x, y = clamp_center(x, y, width, height)
            c.save(); c.translate(x, y); c.scale(max(a, 0.01), max(a, 0.01))
            al = min(1.0, a) * 255
            baseline = -height / 2 + size
            for line in lines:
                text(c, line, 0, baseline, size, WHITE, alpha=al, role="title", min_size=MIN_TITLE)
                baseline += line_h
            c.restore()
            return
        if style == "number":
            size = fit_size(s, max_w - 24, min(int(l.get("size", 74)), 100), 44)
            width, height = tw(s, size) + 24, size + 28
            x, y = clamp_center(x, y, width, height)
            c.save(); c.translate(x, y); c.scale(max(a, 0.01), max(a, 0.01))
            text(c, s, 0, size * 0.36, size, YEL, alpha=min(1.0, a) * 255, role="label", min_size=MIN_LABEL)
            c.restore()
            return
        if style == "small":
            fw = 58 if iso else 0
            size, lines = fit_lines(s, max_w - fw - 24, 42, MIN_LABEL, 2)
            line_h = size * 1.08
            width = max((tw(line, size) for line in lines), default=0) + fw + 24
            height = max(len(lines) * line_h + 18, 50 if iso else 0)
            x, y = clamp_center(x, y, width, height)
            c.save(); c.translate(x, y); c.scale(max(a, 0.01), max(a, 0.01))
            al = min(1.0, a) * 255
            if iso:
                draw_flag(c, iso, -width / 2 + 8, -height / 2 + 6, 48, 32, al)
            baseline = -height / 2 + size * 0.72 + (6 if len(lines) == 1 else 0)
            for line in lines:
                text(c, line, fw / 2 + 6, baseline, size, WHITE, alpha=al, role="label", min_size=MIN_LABEL)
                baseline += line_h
            c.restore()
            return

        fw = 62 if iso else 0
        size, lines = fit_lines(s, max_w - 44 - fw, min(int(l.get("size", 46)), 64), MIN_LABEL, 2)
        line_h = size * 1.12
        width = max((tw(line, size) for line in lines), default=0) + 44 + fw
        hh = len(lines) * line_h + 28
        x, y = clamp_center(x, y, width, hh)
        c.save(); c.translate(x, y); c.scale(max(a, 0.01), max(a, 0.01))
        al = min(1.0, a) * 255
        fill = (255, 214, 0) if style == "tag" else (14, 20, 40)
        tc = (20, 20, 30) if style == "tag" else WHITE
        rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-width / 2, -hh / 2, width, hh), hh / 2, hh / 2)
        c.drawRRect(rr, fillp(fill, 225 * min(1.0, a))); c.drawRRect(rr, strokep((255, 255, 255), 3, 230 * min(1.0, a)))
        if iso:
            draw_flag(c, iso, -width / 2 + 16, -17, 52, 34, al)
        baseline = -len(lines) * line_h / 2 + size * 0.85
        for line in lines:
            text(c, line, fw / 2 + 6, baseline, size, tc, None, alpha=al, role="label", min_size=MIN_LABEL)
            baseline += line_h
        c.restore()

    def _title(self, c, s, lt):
        a = ease(lt / 0.5)
        size = 92 if len(s) < 22 else 76 if len(s) < 40 else 62
        size, lines = fit_lines(s.upper(), W - 2 * SAFE_X - 24, size, MIN_TITLE, 2)
        line_h = size * 1.12
        y = 250 + (1 - a) * -50
        y = min(max(y, SAFE_Y + size), CAPTION_TOP - (len(lines) - 1) * line_h - size * 0.2)
        for i, ln in enumerate(lines):
            text(c, ln, W / 2, y + i * line_h, size, YEL if i == 0 else WHITE, alpha=255 * a, role="title", min_size=MIN_TITLE)

    def _stat(self, c, stt, lt):
        t = lt - float(stt.get("start", 0.6))
        if t < 0:
            return
        a = back(t / 0.5)
        val, lab, sub = str(stt.get("value", "")), str(stt.get("label", "")), str(stt.get("sub", ""))
        max_w = W - 2 * SAFE_X - 64
        size, val_lines = fit_lines(val, max_w, 150 if len(val) < 8 else 112 if len(val) < 12 else 84, 44, 2)
        lab_size, lab_lines = fit_lines(lab.upper(), max_w, 56, MIN_LABEL, 2) if lab else (0, [])
        sub_size, sub_lines = fit_lines(sub, max_w, 40, MIN_SUB, 2) if sub else (0, [])
        sections = [
            {"lines": val_lines, "size": size, "color": YEL, "role": "card", "min": 44},
            {"lines": lab_lines, "size": lab_size, "color": WHITE, "role": "card-label", "min": MIN_LABEL},
            {"lines": sub_lines, "size": sub_size, "color": (190, 205, 235), "role": "sub", "min": MIN_SUB},
        ]
        sections = [s for s in sections if s["lines"]]
        gaps = 16 * max(0, len(sections) - 1)
        content_h = sum(len(s["lines"]) * s["size"] * 1.12 for s in sections) + gaps
        w = min(max(tw(line, s["size"]) for s in sections for line in s["lines"]) + 64, W - 2 * SAFE_X)
        hh = min(content_h + 56, CAPTION_TOP - SAFE_Y - 24)
        top = stt.get("pos", "top") == "top"
        cy = 340 if top else 1180
        half = hh / 2
        cy = max(SAFE_Y + half, min(CAPTION_TOP - half - 16, cy))
        c.save(); c.translate(W / 2, cy); c.scale(max(a, 0.01), max(a, 0.01))
        al = min(1.0, a) * 255
        rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-w / 2, -hh / 2, w, hh), 34, 34)
        c.drawRRect(rr, fillp((10, 16, 34), 232 * min(1.0, a))); c.drawRRect(rr, strokep(YEL, 5, al))
        y = -content_h / 2
        shown_lines = [count_up_text(val, t / 0.8)] if len(val_lines) == 1 else val_lines
        for s in sections:
            font_size = s["size"]
            y += font_size * 0.85
            use = shown_lines if s["role"] == "card" else s["lines"]
            for line in use:
                text(c, line, 0, y, font_size, s["color"], None if s["color"] != YEL else (0, 0, 0),
                     alpha=al, role=s["role"], min_size=s["min"])
                y += font_size * 1.12
            y += 16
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
            # 110m Natural Earth drops Singapore (and many small states), so the
            # hook globe appeared to highlight nothing.
            self._ggeo = self.geo
        g = self._ggeo
        gl = sc.get("globe") or {}
        rotation_duration = max(0.35, min(0.9, D * 0.2))
        e = ease(lt / rotation_duration)
        highlights = sc.get("_r", {}).get("hl", [])
        focus = highlights[0]["c"] if highlights else None
        focus_lat, focus_lon = focus.center if focus else (float(gl.get("lat", 10)), float(gl.get("lon", 0)))
        start_lat = float(gl.get("lat", focus_lat))
        lon_a = float(gl.get("from_lon", focus_lon - 110))
        lon_b = focus_lon
        lon0 = lon_a + (lon_b - lon_a) * e
        lat0 = start_lat + (focus_lat - start_lat) * e
        zoom_start = 0.15
        zoom_duration = min(1.25, max(0.7, D * 0.3))
        zoom = ease((lt - zoom_start) / zoom_duration)
        R = 400.0
        if highlights:
            target_radius = self._globe_fit_radius(focus, focus_lat, focus_lon)
            R *= (target_radius / R) ** zoom
        cx, cy = W / 2, 930
        c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), lin_paint(0, 0, 0, H, [(3, 6, 18), (10, 22, 50)]))
        rng = np.random.RandomState(4)
        for i in range(160):
            c.drawCircle(float(rng.rand() * W), float(rng.rand() * H), float(rng.rand() * 2 + 0.6), fillp((255, 255, 255), 80 + 150 * abs(math.sin(lt * 2 + i))))
        c.drawCircle(cx, cy, R * 1.18, rad_paint(cx, cy, R * 1.18, [(70, 140, 255, 140), (70, 140, 255, 0)], [0.8, 1.0]))
        c.drawCircle(cx, cy, R, lin_paint(cx - R, cy - R, cx + R, cy + R, [(18, 70, 130), (8, 32, 80)]))
        pl0, lo0 = math.radians(lat0), math.radians(lon0)

        def proj(ring):
            lo, la = np.radians(ring[:, 0]), np.radians(ring[:, 1])
            x = np.cos(la) * np.sin(lo - lo0)
            y = np.cos(pl0) * np.sin(la) - np.sin(pl0) * np.cos(la) * np.cos(lo - lo0)
            z = np.sin(pl0) * np.sin(la) + np.cos(pl0) * np.cos(la) * np.cos(lo - lo0)
            n = np.hypot(x, y) + 1e-9
            vis = z >= 0
            x = np.where(vis, x, x / n); y = np.where(vis, y, y / n)
            return cx + R * x, cy - R * y, vis

        def project_pt(lat, lon):
            lo, la = math.radians(lon), math.radians(lat)
            x = math.cos(la) * math.sin(lo - lo0)
            y = math.cos(pl0) * math.sin(la) - math.sin(pl0) * math.cos(la) * math.cos(lo - lo0)
            z = math.sin(pl0) * math.sin(la) + math.cos(pl0) * math.cos(la) * math.cos(lo - lo0)
            return cx + R * x, cy - R * y, z

        c.save()
        c.clipPath(skia.Path.Circle(cx, cy, R), skia.ClipOp.kIntersect, True)
        hlpaths, hmarks = [], []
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
            hit = next((h for h in highlights if h["c"] is ct), None)
            if hit:
                hlpaths.append((cp, hit))
                hmarks.append((ct, hit))
            else:
                land.addPath(cp)
        gimg = satellite.globe_image(cx, cy, R, lat0, lon0, W, H) if os.environ.get("SATELLITE", "1") != "0" else None
        if gimg is not None:
            c.drawImageRect(gimg[0], gimg[1], satellite.SAMPLING, skia.Paint(AntiAlias=True))
            # past the texture's resolution, crisp vector land takes over
            pxdeg_g = R * math.pi / 180
            tint = max(0.0, min(1.0, (pxdeg_g - 12) / 30))
            if tint > 0:
                c.drawPath(land, strokep((120, 205, 230), 10, 50 * tint))
                c.drawPath(land, fillp((86, 120, 70), 165 * tint))
            c.drawPath(land, strokep((255, 255, 255), 1.1, 90))
        else:
            c.drawPath(land, fillp((70, 128, 92)))
            c.drawPath(land, strokep((30, 60, 44), 1.4, 200))
        for cp, highlight in hlpaths:
            hit = highlight["color"]
            a = ease((lt - float(gl.get("hl_start", 0.8))) / 0.8)
            for w_, al in ((26, 40), (14, 70)):
                c.drawPath(cp, strokep(hit, w_, al * a))
            if highlight.get("flag") is not None:
                _draw_flag_fill(c, cp, highlight["flag"], 235 * a)
            else:
                c.drawPath(cp, fillp(hit, 235 * a))
            c.drawPath(cp, strokep((255, 255, 255), 2.4, 220 * a))
        c.drawCircle(cx, cy, R, rad_paint(cx - R * 0.35, cy - R * 0.4, R * 1.5, [(255, 255, 255, 40), (0, 0, 0, 0), (0, 0, 20, 150)], [0, 0.5, 1]))
        c.restore()

        # A small pulsing marker makes a tiny state visible at globe scale.
        for ct, highlight in hmarks[:2]:
            marker_alpha = 1.0 - zoom
            if marker_alpha <= 0:
                continue
            hit = highlight["color"]
            try:
                lat_c, lon_c = ct.center
            except Exception:
                continue
            px, py, z = project_pt(float(lat_c), float(lon_c))
            if z < 0.05:
                continue
            pulse = 0.5 + 0.5 * math.sin(lt * 4.2)
            c.drawCircle(px, py, 18 + 10 * pulse, strokep(hit, 4, 230 * marker_alpha))
            c.drawCircle(px, py, 9, fillp(hit, 255 * marker_alpha))
            c.drawCircle(px, py, 9, strokep(WHITE, 2.5, 240 * marker_alpha))
            lab = str(ct.name).upper()
            lsize, lines = fit_lines(lab, 300, 42, MIN_LABEL, 1)
            lw = max((tw(q, lsize) for q in lines), default=0)
            if px + 26 + lw <= W - SAFE_X:
                lx, align = px + 26, "left"
            else:
                lx, align = px - 26, "right"
            if align == "left":
                lx = min(max(lx, SAFE_X), W - SAFE_X - lw)
            else:
                lx = max(min(lx, W - SAFE_X), SAFE_X + lw)
            ly = min(max(py + 12, SAFE_Y + lsize), CAPTION_TOP - lsize)
            for j, ln in enumerate(lines):
                text(c, ln, lx, ly + j * lsize * 1.08, lsize, WHITE, align=align,
                     alpha=255 * marker_alpha, role="label", min_size=MIN_LABEL)

        if sc.get("stat"):
            self._stat(c, sc["stat"], lt)
