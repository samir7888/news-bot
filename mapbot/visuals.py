"""Full-screen visual intents: charts, timelines and flag comparisons.

All numbers arriving here have already been verified against World Bank series
or the research notes by storyboard.py.  The renderer only formats them.
"""
import math
import skia
from .maps import (W, H, SAFE_X, SAFE_Y, CAPTION_TOP, MIN_LABEL, MIN_SUB, MIN_TITLE,
                   YEL, WHITE, font, tw, wrap, fit_size, fit_lines, text, back, ease,
                   clamp_center, count_up_text, hexc)
from .anim.skx import fillp, strokep, lin_paint, rad_paint, poly, mix, shade


def _backdrop(c, accent=YEL, lt=0.0):
    c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), lin_paint(0, 0, 0, H, [(7, 15, 34), (12, 42, 76), (8, 24, 48)]))
    p = skia.Path()
    for x in range(-H, W + H, 90):
        p.moveTo(x, 0); p.lineTo(x + H, H)
    c.drawPath(p, strokep((120, 190, 255), 1.0, 14, cap=False))
    c.drawCircle(W * 0.82, 420, 520, rad_paint(W * 0.82, 420, 520, [(*accent, 40), (*accent, 0)]))
    c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), rad_paint(W / 2, H / 2, 1250, [(0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 18, 150)], [0, 0.6, 1]))


def _heading(c, title, subtitle="", lt=0.0, accent=YEL):
    a = ease(lt / 0.5)
    size, lines = fit_lines(str(title).upper(), W - 2 * SAFE_X, 86, MIN_TITLE, 2)
    line_h = size * 1.1
    y = 210 + (1 - a) * -36
    for i, ln in enumerate(lines):
        text(c, ln, W / 2, y + i * line_h, size, accent if i == 0 else WHITE, alpha=255 * a,
             role="title", min_size=MIN_TITLE)
    y2 = y + len(lines) * line_h + 18
    if subtitle:
        ssize = fit_size(str(subtitle), W - 2 * SAFE_X, 40, MIN_LABEL)
        text(c, subtitle, W / 2, y2, ssize, (170, 205, 245), alpha=255 * a, role="label", min_size=MIN_LABEL)
        y2 += 46
    return y2


def _source(c, source, lt=0.0):
    if not source:
        return
    a = ease(lt / 0.5)
    s = str(source)
    if not s.lower().startswith("source"):
        s = "Source: " + s
    size = fit_size(s, W - 2 * SAFE_X, MIN_SUB, MIN_SUB)
    text(c, s, W / 2, 1450, size, (158, 185, 220), alpha=210 * a, role="sub", min_size=MIN_SUB)


def _fmt(v, unit="", display=None):
    if display:
        return str(display)
    try:
        v = float(v)
    except Exception:
        return str(v)
    if unit in ("%", "% of GDP"):
        return f"{v:.1f}%"
    if unit in ("people",):
        if abs(v) >= 1e9:
            return f"{v / 1e9:.2f}B"
        if abs(v) >= 1e6:
            return f"{v / 1e6:.1f}M"
        return f"{v:,.0f}"
    if unit.startswith("US$"):
        if abs(v) >= 1e12:
            return f"${v / 1e12:.2f}T"
        if abs(v) >= 1e9:
            return f"${v / 1e9:.1f}B"
        if abs(v) >= 1e6:
            return f"${v / 1e6:.1f}M"
        return f"${v:,.0f}"
    if abs(v) >= 1e6:
        return f"{v / 1e6:.1f}M"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _axis_fmt(v, unit=""):
    """Compact axis ticks so left-side labels never leave the safe area."""
    if unit in ("%", "% of GDP"):
        return f"{v:.0f}%"
    sym = "$" if str(unit).startswith("US$") else ""
    a = abs(v)
    if a >= 1e9:
        return f"{sym}{v / 1e9:.1f}B"
    if a >= 1e6:
        return f"{sym}{v / 1e6:.1f}M"
    if a >= 1e3:
        return f"{sym}{v / 1e3:.0f}k"
    return _fmt(v, unit)


class ChartScene:
    def __init__(self, scene):
        self.scene = scene
        self.chart = scene.get("chart") or {}

    def draw(self, c, sc, lt, D):
        ch = sc.get("chart") or {}
        ctype = ch.get("type", "bar")
        accent = hexc(ch.get("accent"), YEL)
        _backdrop(c, accent, lt)
        _heading(c, ch.get("title", ""), ch.get("subtitle") or ch.get("unit", ""), lt, accent)
        data = [d for d in (ch.get("data") or []) if isinstance(d, dict)]
        if not data:
            _source(c, ch.get("source"), lt)
            return
        start = float(ch.get("start", 0.4))
        if ctype == "line":
            self._line(c, ch, data, lt, D, start, accent)
        elif ctype == "donut":
            self._donut(c, ch, data, lt, start, accent)
        elif ctype == "counter":
            self._counter(c, ch, data[0], lt, start, accent)
        elif ctype == "ranking":
            self._ranking(c, ch, data, lt, start, accent)
        else:
            self._bar(c, ch, data, lt, start, accent)
        _source(c, ch.get("source"), lt)

    # ------------------------------------------------------------------ bar
    def _bar(self, c, ch, data, lt, start, accent):
        data = data[:6]
        n = len(data)
        x0, x1, top, base = SAFE_X + 26, W - SAFE_X - 26, 610, 1240
        bw = (x1 - x0) / max(1, n)
        mx = max(abs(float(d.get("value", 0))) for d in data) or 1
        unit = ch.get("unit", "")
        for i, d in enumerate(data):
            v = float(d.get("value", 0))
            t = lt - start - i * 0.14
            if t < 0:
                continue
            f = ease(t / 0.7)
            h = (base - top) * (abs(v) / mx) * f
            col = hexc(d.get("color"), accent if i % 2 == 0 else (65, 145, 230))
            bx = x0 + bw * i + bw * 0.2
            wbar = bw * 0.6
            rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(bx, base - h, wbar, h), 16, 16)
            c.drawRRect(rr, fillp(col, 230))
            c.drawRRect(rr, strokep((255, 255, 255), 2.5, 170))
            val = count_up_text(_fmt(v, unit, d.get("display")), f)
            vsize = fit_size(val, bw - 8, 44, MIN_LABEL)
            text(c, val, bx + wbar / 2, base - h - 20, vsize, WHITE, role="label", min_size=MIN_LABEL)
            lab = str(d.get("label", ""))
            lsize, lines = fit_lines(lab, bw - 10, 42, MIN_LABEL, 2)
            yy = base + 44
            if d.get("flag"):
                sw = min(70, bw - 16)
                from .geo.flags import draw_flag
                draw_flag(c, d["flag"], bx + (wbar - sw) / 2, yy - 22, sw, sw * 0.67, 255)
                yy += sw * 0.67 + 22
            for ln in lines:
                text(c, ln, bx + wbar / 2, yy, lsize, WHITE, role="label", min_size=MIN_LABEL)
                yy += lsize * 1.08

    # --------------------------------------------------------------- ranking
    def _ranking(self, c, ch, data, lt, start, accent):
        data = sorted(data[:6], key=lambda d: float(d.get("value", 0)), reverse=True)
        n = len(data)
        top, bottom = 560, 1320
        row = min(118, (bottom - top) / max(1, n))
        mx = max(abs(float(d.get("value", 0))) for d in data) or 1
        unit = ch.get("unit", "")
        x_lab, x_bar0, x_bar1 = SAFE_X + 116, SAFE_X + 360, W - SAFE_X - 170
        from .geo.flags import draw_flag
        for i, d in enumerate(data):
            t = lt - start - i * 0.13
            if t < 0:
                continue
            f = ease(t / 0.65)
            y = top + row * i + row * 0.5
            col = hexc(d.get("color"), accent if i == 0 else (65, 145, 230))
            if d.get("flag"):
                draw_flag(c, d["flag"], SAFE_X + 10, y - 26, 72, 48, 255)
            lab = str(d.get("label", ""))
            lsize, lines = fit_lines(lab, x_bar0 - x_lab - 20, 44, MIN_LABEL, 2)
            for j, ln in enumerate(lines):
                text(c, ln, x_lab, y - (len(lines) - 1) * lsize * 0.55 + j * lsize * 1.08, lsize, WHITE,
                     align="left", role="label", min_size=MIN_LABEL)
            v = float(d.get("value", 0))
            bw = (x_bar1 - x_bar0) * (abs(v) / mx) * f
            rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x_bar0, y - 30, max(6, bw), 60), 30, 30)
            c.drawRRect(rr, fillp(col, 235))
            c.drawRRect(rr, strokep((255, 255, 255), 2.5, 160))
            val = count_up_text(_fmt(v, unit, d.get("display")), f)
            text(c, val, x_bar1 + 12, y + 8, fit_size(val, W - SAFE_X - x_bar1 - 18, 44, MIN_LABEL), WHITE,
                 align="left", role="label", min_size=MIN_LABEL)

    # ------------------------------------------------------------------ line
    def _line(self, c, ch, data, lt, D, start, accent):
        data = data[:9]
        vals = [float(d.get("value", 0)) for d in data]
        lo, hi = min(vals), max(vals)
        if hi == lo:
            hi = lo + 1
        pad = (hi - lo) * 0.12
        lo = max(0.0, lo - pad) if lo >= 0 else lo - pad
        hi += pad
        x0, x1, y0, y1 = 180, W - SAFE_X - 30, 620, 1200
        n = len(vals)
        pts = [(x0 + (x1 - x0) * (i / max(1, n - 1)), y1 - (y1 - y0) * ((v - lo) / (hi - lo))) for i, v in enumerate(vals)]
        for k in range(5):
            yy = y0 + (y1 - y0) * k / 4
            c.drawLine(x0, yy, x1, yy, strokep((130, 180, 240), 1.2, 34, cap=False))
            gv = hi - (hi - lo) * k / 4
            text(c, _axis_fmt(gv, ch.get("unit", "")), x0 - 16, yy + 10, 30, (150, 180, 220), align="right",
                 role="sub", min_size=MIN_SUB)
        f = ease((lt - start) / max(0.6, min(2.4, D - start - 0.2)))
        cut = max(1, int(round((n - 1) * f)) + 1)
        path = skia.Path(); path.moveTo(*pts[0])
        for p in pts[1:cut]:
            path.lineTo(*p)
        if cut >= 2:
            fill = skia.Path(); fill.moveTo(pts[0][0], y1)
            for p in pts[:cut]:
                fill.lineTo(*p)
            fill.lineTo(pts[cut - 1][0], y1); fill.close()
            c.drawPath(fill, fillp(accent, 45))
            c.drawPath(path, strokep(accent, 7))
        # x-axis labels: keep only those with room (last one always wins)
        lsize = 38
        spans = []
        for i, p in enumerate(pts):
            lab = str(data[i].get("label", ""))
            lw = tw(lab, lsize)
            lx = min(max(p[0], SAFE_X + lw / 2), W - SAFE_X - lw / 2)
            spans.append((i, lab, lx, lw))
        keep = []
        for sp in spans:
            if not keep or sp[2] - sp[3] / 2 >= keep[-1][2] + keep[-1][3] / 2 + 24:
                keep.append(sp)
        last = spans[-1]
        while keep and keep[-1][0] != last[0] and last[2] - last[3] / 2 < keep[-1][2] + keep[-1][3] / 2 + 24:
            keep.pop()
        if not keep or keep[-1][0] != last[0]:
            keep.append(last)
        show = {sp[0]: sp for sp in keep}
        for i, p in enumerate(pts):
            if i >= cut:
                break
            c.drawCircle(p[0], p[1], 10, fillp(WHITE)); c.drawCircle(p[0], p[1], 10, strokep(accent, 4))
            if i in show:
                _, lab, lx, _ = show[i]
                text(c, lab, lx, y1 + 46, lsize, WHITE, role="label", min_size=MIN_LABEL)
        if cut == n:
            last = pts[-1]
            val = _fmt(vals[-1], ch.get("unit", ""), data[-1].get("display"))
            vsize = fit_size(val, 300, 46, MIN_LABEL)
            vw = tw(val, vsize)
            vx = min(max(last[0], SAFE_X + vw / 2), W - SAFE_X - vw / 2)
            text(c, val, vx, last[1] - 34, vsize, YEL, role="label", min_size=MIN_LABEL)

    # ----------------------------------------------------------------- donut
    def _donut(self, c, ch, data, lt, start, accent):
        data = data[:5]
        total = sum(abs(float(d.get("value", 0))) for d in data) or 1
        cx, cy, R, ring = W / 2, 940, 300, 78
        f = ease((lt - start) / 1.2)
        ang = -90.0
        rect = skia.Rect.MakeLTRB(cx - R, cy - R, cx + R, cy + R)
        for i, d in enumerate(data):
            v = abs(float(d.get("value", 0)))
            sweep = 360.0 * v / total
            t = max(0.0, min(1.0, (f * 360 - (ang + 90)) / max(1e-6, sweep)))
            if t <= 0:
                ang += sweep
                continue
            col = hexc(d.get("color"), [YEL, (65, 145, 230), (46, 158, 91), (242, 140, 40), (142, 68, 173)][i % 5])
            c.drawArc(rect, ang + 1.2, max(0.1, (sweep - 2.4) * t), False, strokep(col, ring, 240))
            ang += sweep
        c.drawCircle(cx, cy, R - ring * 0.7, fillp((10, 22, 42), 245))
        big = data[0]
        share = 100.0 * abs(float(big.get("value", 0))) / total
        text(c, f"{share * f:.0f}%", cx, cy + 18, fit_size(f"{share:.0f}%", 320, 132, 80), WHITE,
             role="card", min_size=60)
        text(c, str(big.get("label", "")).upper(), cx, cy + 92, fit_size(str(big.get("label", "")), 380, 44, MIN_LABEL),
             YEL, role="label", min_size=MIN_LABEL)
        y = 1340
        from .geo.flags import draw_flag
        for i, d in enumerate(data):
            share = 100.0 * abs(float(d.get("value", 0))) / total
            x = SAFE_X + 14
            if d.get("flag"):
                draw_flag(c, d["flag"], x, y - 24, 56, 38, 255)
                x += 74
            lab = str(d.get("label", ""))
            text(c, lab, x, y, fit_size(lab, 520, 42, MIN_LABEL), WHITE, align="left", role="label", min_size=MIN_LABEL)
            text(c, f"{share:.1f}%", W - SAFE_X - 14, y, 42, YEL, align="right", role="label", min_size=MIN_LABEL)
            y += 66

    # --------------------------------------------------------------- counter
    def _counter(self, c, ch, d, lt, start, accent):
        t = lt - start
        if t < 0:
            return
        f = ease(t / 1.1)
        val = count_up_text(_fmt(d.get("value", 0), ch.get("unit", ""), d.get("display")), f)
        size = fit_size(val, W - 2 * SAFE_X - 40, 230, 90)
        text(c, val, W / 2, 960, size, YEL, role="card", min_size=90)
        lab = str(d.get("label", ""))
        lsize, lines = fit_lines(lab, W - 2 * SAFE_X - 40, 62, MIN_LABEL, 2)
        y = 1100
        for ln in lines:
            text(c, ln, W / 2, y, lsize, WHITE, role="label", min_size=MIN_LABEL)
            y += lsize * 1.1
        c.drawCircle(W / 2, 920, 300 + 18 * math.sin(lt * 3), strokep(accent, 3, 70))


class TimelineScene:
    def __init__(self, scene):
        self.scene = scene
        self.timeline = scene.get("timeline") or {}

    def draw(self, c, sc, lt, D):
        tl = sc.get("timeline") or {}
        _backdrop(c, (255, 200, 80), lt)
        _heading(c, tl.get("title", "Timeline"), "", lt, (255, 214, 0))
        events = tl.get("events") or []
        if not events:
            return
        events = events[:7]
        x = 228
        y0, y1 = 500, 1350
        n = len(events)
        step = (y1 - y0) / max(1, n - 1)
        f = ease((lt - 0.2) / max(0.8, min(3.0, D - 0.4)))
        c.drawLine(x, y0, x, y1, strokep((90, 120, 160), 10, 120))
        c.drawLine(x, y0, x, y0 + (y1 - y0) * f, strokep((255, 214, 0), 10))
        for i, ev in enumerate(events):
            y = y0 + step * i
            shown = f >= (i / max(1, n - 1)) * 0.98
            if not shown:
                continue
            a = ease((f - i / max(1, n - 1)) / 0.18)
            c.drawCircle(x, y, 18, fillp((255, 214, 0), 255 * a))
            c.drawCircle(x, y, 34, strokep((255, 214, 0), 3, 170 * a))
            yr = str(ev.get("year", ""))
            ysize = fit_size(yr, 118, 50, MIN_LABEL)
            text(c, yr, x - 52, y + 12, ysize, (255, 214, 0), align="right", alpha=255 * a,
                 role="label", min_size=MIN_LABEL)
            lab = str(ev.get("label", ""))
            lsize, lines = fit_lines(lab, W - SAFE_X - (x + 54), 44, MIN_LABEL, 2)
            for j, ln in enumerate(lines):
                text(c, ln, x + 54, y - (len(lines) - 1) * lsize * 0.55 + j * lsize * 1.1 + 8,
                     lsize, WHITE, align="left", alpha=255 * a, role="label", min_size=MIN_LABEL)
        _source(c, tl.get("source", "Research notes"), lt)


class FlagCompareScene:
    def __init__(self, scene):
        self.scene = scene
        self.flag_compare = scene.get("flag_compare") or {}

    def draw(self, c, sc, lt, D):
        fc = sc.get("flag_compare") or {}
        _backdrop(c, (80, 150, 245), lt)
        _heading(c, fc.get("title", ""), fc.get("subtitle", ""), lt, (120, 190, 255))
        items = [q for q in (fc.get("items") or []) if isinstance(q, dict)][:4]
        if not items:
            return
        from .geo.flags import draw_flag
        layout = fc.get("layout", "row")
        if layout == "vs" and len(items) >= 2:
            items = items[:2]
            for i, item in enumerate(items):
                a = back((lt - 0.15 - i * 0.12) / 0.6)
                x = (W * 0.28 if i == 0 else W * 0.72)
                sx = (-1 if i == 0 else 1) * (1 - a) * 240
                y = 880
                c.save(); c.translate(x + sx, y); c.scale(max(a, 0.01), max(a, 0.01))
                draw_flag(c, item.get("flag"), -170, -118, 340, 236, 255)
                c.restore()
                lab = str(item.get("label", ""))
                lsize, lines = fit_lines(lab, 400, 52, MIN_LABEL, 2)
                for j, ln in enumerate(lines):
                    text(c, ln, x + sx, 1060 + j * lsize * 1.1, lsize, WHITE, role="label", min_size=MIN_LABEL)
                if item.get("value"):
                    v = str(item["value"])
                    text(c, v, x + sx, 1200, fit_size(v, 380, 58, MIN_LABEL), YEL, role="label", min_size=MIN_LABEL)
            text(c, "VS", W / 2, 900, 88, YEL, role="title", min_size=64)
        else:
            n = len(items)
            cw = (W - 2 * SAFE_X) / n
            for i, item in enumerate(items):
                a = back((lt - 0.12 - i * 0.1) / 0.55)
                cx = SAFE_X + cw * (i + 0.5)
                c.save(); c.translate(cx, 820 - (1 - a) * 70); c.scale(max(a, 0.01), max(a, 0.01))
                fw = min(cw - 24, 230)
                draw_flag(c, item.get("flag"), -fw / 2, -fw * 0.34, fw, fw * 0.68, 255)
                c.restore()
                lab = str(item.get("label", ""))
                lsize, lines = fit_lines(lab, cw - 16, 44, MIN_LABEL, 2)
                for j, ln in enumerate(lines):
                    text(c, ln, cx, 1010 + j * lsize * 1.1, lsize, WHITE, role="label", min_size=MIN_LABEL)
                if item.get("value"):
                    v = str(item["value"])
                    text(c, v, cx, 1160, fit_size(v, cw - 16, 52, MIN_LABEL), YEL, role="label", min_size=MIN_LABEL)
