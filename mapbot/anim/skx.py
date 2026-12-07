"""Small skia helpers."""
import math
import skia

OUT = (24, 20, 38)


def hexrgb(h, default=(200, 160, 120)):
    try:
        h = str(h).lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except Exception:
        return default


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def col(c, a=255):
    return skia.Color(int(c[0]), int(c[1]), int(c[2]), int(max(0, min(255, a))))


def fillp(c, a=255):
    return skia.Paint(AntiAlias=True, Style=skia.Paint.kFill_Style, Color=col(c, a))


def strokep(c, w, a=255, cap=True):
    p = skia.Paint(AntiAlias=True, Style=skia.Paint.kStroke_Style, Color=col(c, a), StrokeWidth=w)
    if cap:
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def lin_paint(x0, y0, x1, y1, colors, pos=None):
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeLinear(
        [(x0, y0), (x1, y1)], [col(c[:3], c[3] if len(c) > 3 else 255) for c in colors], pos))
    return p


def rad_paint(cx, cy, r, colors, pos=None):
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeRadial(
        (cx, cy), r, [col(c[:3], c[3] if len(c) > 3 else 255) for c in colors], pos))
    return p


def blur_paint(c, sigma, a=255):
    p = fillp(c, a)
    p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, sigma))
    return p


def poly(points, close=True):
    p = skia.Path()
    p.moveTo(*points[0])
    for pt in points[1:]:
        p.lineTo(*pt)
    if close:
        p.close()
    return p


def smooth(points, close=True):
    """Closed smooth curve through points (quad midpoints)."""
    n = len(points)
    p = skia.Path()
    mid = lambda a, b: ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    m0 = mid(points[-1], points[0]) if close else points[0]
    p.moveTo(*m0)
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        if not close and i == n - 1:
            p.lineTo(*a)
            break
        m = mid(a, b)
        p.quadTo(a[0], a[1], m[0], m[1])
    if close:
        p.close()
    return p


def outlined(canvas, path, fill, ow=5, outline=OUT, alpha=255):
    canvas.drawPath(path, fillp(fill, alpha))
    if ow:
        canvas.drawPath(path, strokep(outline, ow, alpha))


def oval(canvas, cx, cy, rx, ry, fill, ow=4, outline=OUT, alpha=255):
    r = skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry)
    canvas.drawOval(r, fillp(fill, alpha))
    if ow:
        canvas.drawOval(r, strokep(outline, ow, alpha))


def rot(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


def ik(base, target, a, b, prefer="down"):
    """Two-bone IK in screen space (y down). Returns (joint, end)."""
    bx, by = base
    dx, dy = target[0] - bx, target[1] - by
    d = math.hypot(dx, dy)
    d = max(abs(a - b) + 1e-3, min(a + b - 1e-3, d))
    phi = math.atan2(dy, dx)
    cosA = max(-1, min(1, (a * a + d * d - b * b) / (2 * a * d)))
    A = math.acos(cosA)
    cands = []
    for s in (-1, 1):
        j = (bx + a * math.cos(phi + s * A), by + a * math.sin(phi + s * A))
        cands.append(j)
    if prefer == "forward":
        j = max(cands, key=lambda p: p[0])
    elif prefer == "back":
        j = min(cands, key=lambda p: p[0])
    elif prefer == "up":
        j = min(cands, key=lambda p: p[1])
    else:
        j = max(cands, key=lambda p: p[1])
    end = (bx + d * math.cos(phi), by + d * math.sin(phi))
    return j, end


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def kf(t, frames):
    """Keyframe interpolation. frames: [(time, value)] where value is float or tuple."""
    if t <= frames[0][0]:
        return frames[0][1]
    for (t0, v0), (t1, v1) in zip(frames, frames[1:]):
        if t <= t1:
            k = ease((t - t0) / max(1e-6, t1 - t0))
            if isinstance(v0, tuple):
                return tuple(a + (b - a) * k for a, b in zip(v0, v1))
            return v0 + (v1 - v0) * k
    return frames[-1][1]
