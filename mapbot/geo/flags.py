"""Simple vector flags (rectangles) for common countries."""
import math
import skia
from ..anim.skx import fillp, strokep, poly

RED, WHITE, BLUE, GREEN, YEL, BLACK = (206, 17, 38), (255, 255, 255), (0, 40, 104), (0, 122, 61), (252, 209, 22), (20, 20, 20)
H3 = {"ESP": [(170, 21, 27), (241, 191, 0), (170, 21, 27)], "BOL": [(213, 43, 30), (249, 225, 0), (0, 122, 51)],
      "ARG": [(116, 172, 223), WHITE, (116, 172, 223)], "DEU": [BLACK, (221, 0, 0), (255, 206, 0)],
      "RUS": [WHITE, (0, 57, 166), (213, 43, 30)], "EGY": [(206, 17, 38), WHITE, BLACK], "IRQ": [(206, 17, 38), WHITE, BLACK],
      "UKR": [(0, 87, 183), (255, 215, 0)], "NLD": [(174, 28, 40), WHITE, (33, 70, 139)], "COL": [YEL, YEL, (0, 56, 147), RED],
      "AUT": [(237, 41, 57), WHITE, (237, 41, 57)], "HUN": [(205, 42, 62), WHITE, (67, 111, 77)], "YEM": [RED, WHITE, BLACK]}
V3 = {"PER": [(217, 16, 35), WHITE, (217, 16, 35)], "FRA": [(0, 85, 164), WHITE, (239, 65, 53)],
      "ITA": [(0, 146, 70), WHITE, (206, 43, 55)], "MEX": [(0, 104, 71), WHITE, (206, 17, 43)],
      "IRL": [(22, 155, 98), WHITE, (255, 136, 62)], "BEL": [BLACK, (253, 218, 36), (239, 51, 64)]}


def draw_flag(c, iso, x, y, w=64, h=42, alpha=255):
    """Draws flag with top-left at (x, y)."""
    c.save()
    rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, w, h), 5, 5)
    c.clipRRect(rr, True)
    R = lambda x0, y0, x1, y1, col: c.drawRect(skia.Rect.MakeLTRB(x + x0 * w, y + y0 * h, x + x1 * w, y + y1 * h), fillp(col, alpha))
    C = lambda cx, cy, r, col: c.drawCircle(x + cx * w, y + cy * h, r * h, fillp(col, alpha))
    if iso in H3:
        cols = H3[iso]
        n = len(cols)
        for i, col in enumerate(cols):
            R(0, i / n, 1, (i + 1) / n, col)
    elif iso in V3:
        for i, col in enumerate(V3[iso]):
            R(i / 3, 0, (i + 1) / 3, 1, col)
    elif iso == "CHL":
        R(0, 0, 1, 0.5, WHITE); R(0, 0.5, 1, 1, (213, 43, 30)); R(0, 0, 0.33, 0.5, (0, 57, 166)); C(0.165, 0.25, 0.12, WHITE)
    elif iso == "PRT":
        R(0, 0, 0.4, 1, (0, 102, 0)); R(0.4, 0, 1, 1, (255, 0, 0)); C(0.4, 0.5, 0.22, YEL)
    elif iso == "BRA":
        R(0, 0, 1, 1, (0, 155, 58)); c.drawPath(poly([(x + 0.5 * w, y + 0.12 * h), (x + 0.9 * w, y + 0.5 * h), (x + 0.5 * w, y + 0.88 * h), (x + 0.1 * w, y + 0.5 * h)]), fillp(YEL, alpha)); C(0.5, 0.5, 0.2, (0, 39, 118))
    elif iso == "USA":
        for i in range(7):
            R(0, i / 7, 1, (i + 1) / 7, (178, 34, 52) if i % 2 == 0 else WHITE)
        R(0, 0, 0.45, 4 / 7, (60, 59, 110))
    elif iso == "GBR":
        R(0, 0, 1, 1, (1, 33, 105))
        c.drawLine(x, y, x + w, y + h, strokep(WHITE, h * 0.22, alpha, cap=False)); c.drawLine(x, y + h, x + w, y, strokep(WHITE, h * 0.22, alpha, cap=False))
        R(0, 0.38, 1, 0.62, WHITE); R(0.4, 0, 0.6, 1, WHITE); R(0, 0.43, 1, 0.57, (200, 16, 46)); R(0.44, 0, 0.56, 1, (200, 16, 46))
    elif iso == "IND":
        R(0, 0, 1, 1 / 3, (255, 153, 51)); R(0, 1 / 3, 1, 2 / 3, WHITE); R(0, 2 / 3, 1, 1, (19, 136, 8)); C(0.5, 0.5, 0.11, (0, 0, 128))
    elif iso == "CHN":
        R(0, 0, 1, 1, (238, 28, 37)); C(0.18, 0.3, 0.17, YEL)
    elif iso == "JPN":
        R(0, 0, 1, 1, WHITE); C(0.5, 0.5, 0.27, (188, 0, 45))
    elif iso == "TUR":
        R(0, 0, 1, 1, (227, 10, 23)); C(0.4, 0.5, 0.27, WHITE); C(0.46, 0.5, 0.22, (227, 10, 23)); C(0.58, 0.5, 0.09, WHITE)
    elif iso == "PAK":
        R(0, 0, 1, 1, (1, 65, 28)); R(0, 0, 0.25, 1, WHITE); C(0.62, 0.5, 0.25, WHITE); C(0.68, 0.45, 0.22, (1, 65, 28))
    elif iso == "CAN":
        R(0, 0, 1, 1, WHITE); R(0, 0, 0.25, 1, (216, 6, 33)); R(0.75, 0, 1, 1, (216, 6, 33)); C(0.5, 0.5, 0.22, (216, 6, 33))
    elif iso == "NPL":
        c.drawPath(poly([(x + 0.18 * w, y), (x + 0.82 * w, y + 0.5 * h), (x + 0.42 * w, y + 0.5 * h), (x + 0.82 * w, y + h), (x + 0.18 * w, y + h)]), fillp((220, 20, 60), alpha))
        c.drawPath(poly([(x + 0.18 * w, y), (x + 0.82 * w, y + 0.5 * h), (x + 0.42 * w, y + 0.5 * h), (x + 0.82 * w, y + h), (x + 0.18 * w, y + h)]), strokep((0, 56, 147), 4, alpha))
    else:
        h_ = sum(ord(ch) for ch in iso) % 360
        col = tuple(int(v * 255) for v in __import__("colorsys").hsv_to_rgb(h_ / 360, 0.55, 0.75))
        R(0, 0, 1, 1, col)
        R(0, 0.4, 1, 0.6, (255, 255, 255))
    c.restore()
    c.drawRRect(rr, strokep((255, 255, 255), 2.5, alpha))
