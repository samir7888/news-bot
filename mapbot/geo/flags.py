"""Simple vector flags (rectangles) for common countries."""
import math
import skia
from ..anim.skx import fillp, strokep, poly

RED, WHITE, BLUE, GREEN, YEL, BLACK = (206, 17, 38), (255, 255, 255), (0, 40, 104), (0, 122, 61), (252, 209, 22), (20, 20, 20)
H3 = {"ESP": [(170, 21, 27), (241, 191, 0), (170, 21, 27)], "BOL": [(213, 43, 30), (249, 225, 0), (0, 122, 51)],
      "ARG": [(116, 172, 223), WHITE, (116, 172, 223)], "DEU": [BLACK, (221, 0, 0), (255, 206, 0)],
      "PRU": [BLACK, WHITE, BLACK],
      "RUS": [WHITE, (0, 57, 166), (213, 43, 30)], "EGY": [(206, 17, 38), WHITE, BLACK], "IRQ": [(206, 17, 38), WHITE, BLACK],
      "UKR": [(0, 87, 183), (255, 215, 0)], "NLD": [(174, 28, 40), WHITE, (33, 70, 139)], "COL": [YEL, YEL, (0, 56, 147), RED],
      "AUT": [(237, 41, 57), WHITE, (237, 41, 57)], "HUN": [(205, 42, 62), WHITE, (67, 111, 77)], "YEM": [RED, WHITE, BLACK],
      "IDN": [(206, 17, 38), WHITE], "MCO": [(206, 17, 38), WHITE], "SGP": [(206, 17, 38), WHITE],
      "POL": [WHITE, (220, 20, 60)], "LVA": [(158, 48, 57), WHITE, (158, 48, 57)], "LBN": [(206, 17, 38), WHITE, (206, 17, 38)],
      "SYR": [(206, 17, 38), WHITE, BLACK], "SDN": [(206, 17, 38), WHITE, BLACK], "BGR": [WHITE, (0, 122, 61), (214, 38, 46)],
      "LTU": [(253, 185, 19), (0, 106, 68), (193, 39, 45)], "GAB": [(0, 158, 96), YEL, (0, 71, 156)]}
V3 = {"PER": [(217, 16, 35), WHITE, (217, 16, 35)], "FRA": [(0, 85, 164), WHITE, (239, 65, 53)],
      "ITA": [(0, 146, 70), WHITE, (206, 43, 55)], "MEX": [(0, 104, 71), WHITE, (206, 17, 43)],
      "IRL": [(22, 155, 98), WHITE, (255, 136, 62)], "BEL": [BLACK, (253, 218, 36), (239, 51, 64)],
      "NGA": [(0, 135, 81), WHITE, (0, 135, 81)], "ROU": [(0, 43, 127), (252, 209, 22), (206, 17, 38)],
      "TCD": [(0, 38, 84), (252, 209, 22), (206, 17, 38)], "MLI": [(20, 181, 58), (252, 209, 22), (206, 17, 38)]}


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
    elif iso in ("SUN", "USSR"):
        R(0, 0, 1, 1, (218, 41, 28))
        c.drawArc(
            skia.Rect.MakeLTRB(x + 0.22 * w, y + 0.34 * h, x + 0.62 * w, y + 0.86 * h),
            35,
            285,
            False,
            strokep(YEL, h * 0.075, alpha),
        )
        c.drawLine(
            x + 0.34 * w,
            y + 0.72 * h,
            x + 0.56 * w,
            y + 0.40 * h,
            strokep(YEL, h * 0.075, alpha),
        )
        c.drawRect(
            skia.Rect.MakeLTRB(x + 0.48 * w, y + 0.32 * h, x + 0.69 * w, y + 0.43 * h),
            fillp(YEL, alpha),
        )
        star = []
        for i in range(10):
            angle = -math.pi / 2 + i * math.pi / 5
            radius = (0.105 if i % 2 == 0 else 0.045) * h
            star.append((x + 0.75 * w + math.cos(angle) * radius,
                         y + 0.24 * h + math.sin(angle) * radius))
        c.drawPath(poly(star), fillp(YEL, alpha))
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
    elif iso == "SGP":
        R(0, 0, 1, 0.5, (206, 17, 38)); R(0, 0.5, 1, 1, WHITE)
        C(0.22, 0.25, 0.2, WHITE); C(0.27, 0.25, 0.17, (206, 17, 38))
        for dx, dy in ((0.38, 0.17), (0.46, 0.24), (0.40, 0.32), (0.34, 0.24), (0.40, 0.25)):
            C(dx, dy, 0.035, WHITE)
    elif iso == "MYS":
        for i in range(14):
            R(0, i / 14, 1, (i + 1) / 14, (206, 17, 38) if i % 2 == 0 else WHITE)
        R(0, 0, 0.5, 0.5, (1, 31, 102)); C(0.24, 0.25, 0.14, YEL); C(0.29, 0.25, 0.115, (1, 31, 102)); C(0.36, 0.25, 0.05, YEL)
    elif iso == "THA":
        for i, col in enumerate([(165, 25, 49), WHITE, (43, 63, 132), WHITE, (165, 25, 49)]):
            R(0, i / 5, 1, (i + 1) / 5, col)
    elif iso == "VNM":
        R(0, 0, 1, 1, (218, 37, 29)); C(0.5, 0.5, 0.2, YEL)
    elif iso == "PHL":
        R(0, 0, 1, 0.5, (0, 56, 168)); R(0, 0.5, 1, 1, (206, 17, 38))
        c.drawPath(poly([(x, y), (x + 0.42 * w, y + 0.5 * h), (x, y + h)]), fillp(WHITE, alpha)); C(0.14, 0.5, 0.06, YEL)
    elif iso == "KHM":
        R(0, 0, 1, 0.25, (3, 46, 108)); R(0, 0.25, 1, 0.75, (224, 0, 37)); R(0, 0.75, 1, 1, (3, 46, 108))
        c.drawPath(poly([(x + 0.4 * w, y + 0.58 * h), (x + 0.5 * w, y + 0.34 * h), (x + 0.6 * w, y + 0.58 * h)]), fillp(WHITE, alpha))
    elif iso == "LAO":
        R(0, 0, 1, 0.25, (206, 17, 38)); R(0, 0.25, 1, 0.75, (0, 40, 104)); R(0, 0.75, 1, 1, (206, 17, 38)); C(0.5, 0.5, 0.2, WHITE)
    elif iso == "MMR":
        for i, col in enumerate([(254, 203, 0), (52, 178, 51), (234, 40, 57)]):
            R(0, i / 3, 1, (i + 1) / 3, col)
        c.drawPath(poly([(x + 0.5 * w, y + 0.25 * h), (x + 0.55 * w, y + 0.42 * h), (x + 0.68 * w, y + 0.42 * h),
                         (x + 0.57 * w, y + 0.5 * h), (x + 0.62 * w, y + 0.65 * h), (x + 0.5 * w, y + 0.55 * h),
                         (x + 0.38 * w, y + 0.65 * h), (x + 0.43 * w, y + 0.5 * h), (x + 0.32 * w, y + 0.42 * h),
                         (x + 0.45 * w, y + 0.42 * h)]), fillp(WHITE, alpha))
    elif iso == "BRN":
        R(0, 0, 1, 1, YEL); c.drawLine(x, y, x + w, y + h, strokep(WHITE, h * 0.22, alpha, cap=False))
        c.drawLine(x, y, x + w, y + h, strokep(BLACK, h * 0.11, alpha, cap=False))
    elif iso == "SAU":
        R(0, 0, 1, 1, (0, 122, 61)); R(0.18, 0.55, 0.82, 0.62, WHITE); R(0.22, 0.68, 0.72, 0.72, WHITE)
    elif iso == "ARE":
        R(0, 0, 0.28, 1, (206, 17, 38)); R(0.28, 0, 1, 1 / 3, (0, 122, 61)); R(0.28, 1 / 3, 1, 2 / 3, WHITE); R(0.28, 2 / 3, 1, 1, BLACK)
    elif iso == "QAT":
        R(0, 0, 1, 1, (138, 21, 56)); R(0, 0, 0.3, 1, WHITE)
    elif iso == "KWT":
        R(0, 0, 1, 1 / 3, (0, 122, 61)); R(0, 1 / 3, 1, 2 / 3, WHITE); R(0, 2 / 3, 1, 1, (206, 17, 38)); R(0, 0, 0.25, 1, BLACK)
    elif iso == "CHE":
        R(0, 0, 1, 1, (218, 41, 28)); R(0.4, 0.17, 0.6, 0.83, WHITE); R(0.18, 0.4, 0.82, 0.6, WHITE)
    elif iso in ("SWE", "NOR", "DNK", "FIN", "ISL"):
        base = (0, 106, 167) if iso == "SWE" else (186, 12, 47) if iso == "NOR" else (200, 16, 46) if iso == "DNK" else WHITE
        R(0, 0, 1, 1, base)
        line = (254, 204, 0) if iso == "SWE" else (255, 255, 255)
        if iso == "FIN":
            R(0.3, 0, 0.48, 1, (0, 47, 108)); R(0, 0.38, 1, 0.62, (0, 47, 108))
        else:
            R(0.3, 0, 0.44, 1, line); R(0, 0.38, 1, 0.62, line)
            if iso == "NOR":
                R(0.33, 0, 0.4, 1, (0, 32, 91)); R(0, 0.42, 1, 0.56, (0, 32, 91))
    elif iso == "CZE":
        R(0, 0, 1, 0.5, WHITE); R(0, 0.5, 1, 1, (215, 20, 26))
        c.drawPath(poly([(x, y), (x + 0.5 * w, y + 0.5 * h), (x, y + h)]), fillp((0, 44, 110), alpha))
    elif iso == "GRC":
        for i in range(9):
            R(0, i / 9, 1, (i + 1) / 9, (13, 94, 175) if i % 2 == 0 else WHITE)
        R(0, 0, 0.36, 5 / 9, (13, 94, 175)); R(0.11, 0, 0.25, 5 / 9, WHITE); R(0, 0.22, 0.36, 0.33, WHITE)
    elif iso == "ZAF":
        R(0, 0, 1, 0.5, (222, 56, 49)); R(0, 0.5, 1, 1, (0, 35, 149))
        c.drawPath(poly([(x, y + 0.5 * h), (x + 0.45 * w, y + 0.5 * h), (x + 0.2 * w, y + h), (x, y + h)]), fillp((0, 122, 61), alpha))
        c.drawPath(poly([(x, y), (x, y + h), (x + 0.2 * w, y + h), (x + 0.45 * w, y + 0.5 * h), (x + 0.2 * w, y)]), fillp(BLACK, alpha))
    elif iso == "KEN":
        for i, col in enumerate([BLACK, WHITE, (187, 0, 0), WHITE, (0, 102, 51)]):
            R(0, i / 5, 1, (i + 1) / 5, col)
    elif iso == "ETH":
        R(0, 0, 1, 1 / 3, (0, 122, 61)); R(0, 1 / 3, 1, 2 / 3, YEL); R(0, 2 / 3, 1, 1, (206, 17, 38)); C(0.5, 0.5, 0.18, (0, 40, 120))
    elif iso == "MAR":
        R(0, 0, 1, 1, (198, 39, 45)); C(0.5, 0.5, 0.22, (0, 98, 51))
    elif iso == "DZA":
        R(0, 0, 0.5, 1, (0, 98, 51)); R(0.5, 0, 1, 1, WHITE); C(0.5, 0.5, 0.2, (206, 17, 38)); C(0.56, 0.5, 0.19, WHITE)
    elif iso == "BGD":
        R(0, 0, 1, 1, (0, 106, 78)); C(0.45, 0.5, 0.24, (244, 42, 65))
    elif iso == "LKA":
        R(0, 0, 0.2, 1, (0, 122, 61)); R(0.2, 0, 0.8, 1, (255, 102, 0)); R(0.32, 0.1, 0.88, 0.9, (142, 21, 38))
    elif iso == "KOR":
        R(0, 0, 1, 1, WHITE); C(0.5, 0.5, 0.22, (205, 46, 58)); C(0.5, 0.5, 0.11, (0, 71, 160))
    elif iso == "PRK":
        R(0, 0, 1, 0.16, (2, 79, 162)); R(0, 0.16, 1, 0.84, WHITE); R(0, 0.84, 1, 1, (2, 79, 162))
        R(0, 0.22, 1, 0.78, (237, 28, 36)); C(0.36, 0.5, 0.16, WHITE)
    elif iso == "AUS":
        R(0, 0, 1, 1, (0, 36, 125)); R(0, 0, 0.48, 0.5, (1, 33, 105))
        c.drawLine(x, y, x + 0.48 * w, y + 0.5 * h, strokep(WHITE, h * 0.1, alpha, cap=False)); c.drawLine(x, y + 0.5 * h, x + 0.48 * w, y, strokep(WHITE, h * 0.1, alpha, cap=False))
        for dx, dy in ((0.72, 0.3), (0.82, 0.52), (0.68, 0.72), (0.9, 0.78), (0.78, 0.9)):
            C(dx, dy, 0.035, WHITE)
    elif iso == "NZL":
        R(0, 0, 1, 1, (0, 36, 125)); R(0, 0, 0.48, 0.5, (1, 33, 105)); C(0.78, 0.42, 0.04, (204, 0, 0)); C(0.7, 0.66, 0.035, (204, 0, 0))
    elif iso == "EU":
        R(0, 0, 1, 1, (0, 51, 153))
        for i in range(12):
            a = i * math.pi / 6
            C(0.5 + 0.22 * math.cos(a), 0.5 + 0.22 * math.sin(a), 0.035, YEL)
    elif iso == "TWN":
        R(0, 0, 1, 1, (206, 17, 38)); R(0, 0, 0.5, 0.5, (0, 41, 122)); C(0.25, 0.25, 0.1, WHITE)
    elif iso == "ISR":
        R(0, 0, 1, 1, WHITE); R(0, 0.12, 1, 0.2, (0, 56, 184)); R(0, 0.8, 1, 0.88, (0, 56, 184))
        c.drawPath(poly([(x + 0.5 * w, y + 0.28 * h), (x + 0.6 * w, y + 0.5 * h), (x + 0.4 * w, y + 0.5 * h)]), strokep((0, 56, 184), 3, alpha))
        c.drawPath(poly([(x + 0.5 * w, y + 0.72 * h), (x + 0.6 * w, y + 0.5 * h), (x + 0.4 * w, y + 0.5 * h)]), strokep((0, 56, 184), 3, alpha))
    elif iso in ("IRN", "TJK"):
        R(0, 0, 1, 1 / 3, (0, 122, 61)); R(0, 1 / 3, 1, 2 / 3, WHITE); R(0, 2 / 3, 1, 1, (206, 17, 38)); C(0.5, 0.5, 0.08, (206, 17, 38))
    else:
        h_ = sum(ord(ch) for ch in iso) % 360
        col = tuple(int(v * 255) for v in __import__("colorsys").hsv_to_rgb(h_ / 360, 0.55, 0.75))
        R(0, 0, 1, 1, col)
        R(0, 0.4, 1, 0.6, (255, 255, 255))
    c.restore()
    c.drawRRect(rr, strokep((255, 255, 255), 2.5, alpha))
