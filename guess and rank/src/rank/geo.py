"""Country geometry for the ranking renderer.

Uses the Natural Earth 1:50m file (``data/ne_50m_countries.geojson``)
because 1:110m is missing many small states (Singapore, Bahrain, Malta ...)
that regularly show up in rankings. Falls back to the 110m file of the quiz.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from shapely.geometry import shape, Polygon, MultiPolygon

from src.geography.flag_manager import FlagManager

CANDIDATE_FILES = [
    Path("data/ne_50m_countries.geojson"),
    Path("../data/ne_50m_countries.geojson"),
    Path("data/countries/ne_110m_admin_0_countries.geojson"),
]

ALIASES = {
    "usa": "USA", "us": "USA", "united states": "USA", "united states of america": "USA", "america": "USA",
    "uk": "GBR", "united kingdom": "GBR", "great britain": "GBR", "britain": "GBR", "england": "GBR",
    "russia": "RUS", "russian federation": "RUS", "south korea": "KOR", "korea": "KOR",
    "republic of korea": "KOR", "north korea": "PRK", "uae": "ARE", "united arab emirates": "ARE",
    "czech republic": "CZE", "czechia": "CZE", "ivory coast": "CIV", "cote divoire": "CIV",
    "turkey": "TUR", "turkiye": "TUR", "laos": "LAO", "bolivia": "BOL", "venezuela": "VEN",
    "iran": "IRN", "syria": "SYR", "tanzania": "TZA", "vietnam": "VNM", "viet nam": "VNM",
    "moldova": "MDA", "north macedonia": "MKD", "macedonia": "MKD", "dr congo": "COD",
    "democratic republic of the congo": "COD", "drc": "COD", "republic of the congo": "COG",
    "congo": "COG", "taiwan": "TWN", "holland": "NLD", "the netherlands": "NLD",
    "eswatini": "SWZ", "swaziland": "SWZ", "burma": "MMR", "myanmar": "MMR",
    "cape verde": "CPV", "cabo verde": "CPV", "east timor": "TLS", "timor leste": "TLS",
    "vatican": "VAT", "vatican city": "VAT", "palestine": "PSE", "kosovo": "XKX",
    "bosnia": "BIH", "bosnia and herzegovina": "BIH", "brunei": "BRN", "saudi": "SAU",
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9 ]+", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip().removeprefix("the ")


def _good(code) -> bool:
    return bool(code) and str(code).upper() not in {"-99", "NAN", "NONE", ""}


@dataclass
class CountryGeo:
    a3: str
    a2: str
    name: str
    geom: object
    continent: str = ""


class CountryIndex:
    def __init__(self, path: Path | None = None):
        path = path or next((p for p in CANDIDATE_FILES if p.exists()), None)
        if path is None:
            raise FileNotFoundError("No Natural Earth country file found (looked for data/ne_50m_countries.geojson)")
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.by_a3: dict[str, CountryGeo] = {}
        self.by_name: dict[str, str] = {}
        for f in data["features"]:
            p = f["properties"]
            # ADM0_A3 is always filled (ISO_A3 is -99 for France/Norway in NE)
            a3 = next((str(p.get(k)).upper() for k in ("ADM0_A3", "ISO_A3_EH", "ISO_A3") if _good(p.get(k))), None)
            a2 = next((str(p.get(k)).upper() for k in ("ISO_A2_EH", "ISO_A2", "WB_A2") if _good(p.get(k))), "")
            if not a3 or not f.get("geometry"):
                continue
            if a3 == "KOS":
                a3 = "XKX"
            name = str(p.get("NAME") or p.get("ADMIN") or a3)
            g = shape(f["geometry"]).buffer(0)
            self.by_a3[a3] = CountryGeo(a3, a2, name, g, str(p.get("CONTINENT") or ""))
            for k in ("NAME", "NAME_LONG", "ADMIN", "FORMAL_EN", "NAME_SORT", "GEOUNIT", "BRK_NAME"):
                if p.get(k):
                    self.by_name.setdefault(_norm(p[k]), a3)
        for k, v in ALIASES.items():
            if v in self.by_a3:
                self.by_name[_norm(k)] = v
        self.source = str(path)

    def resolve(self, iso_a3: str | None, name: str | None) -> CountryGeo | None:
        if iso_a3 and iso_a3.upper() in self.by_a3:
            return self.by_a3[iso_a3.upper()]
        if name:
            a3 = self.by_name.get(_norm(name))
            if a3:
                return self.by_a3[a3]
        return None


def _polys(geom):
    if isinstance(geom, Polygon):
        yield geom
    elif isinstance(geom, MultiPolygon):
        yield from geom.geoms
    else:
        for g in getattr(geom, "geoms", []):
            yield from _polys(g)


def _ring(coords, max_pts=1400):
    pts = [[round(float(x), 4), round(float(y), 4)] for x, y in coords]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) > max_pts:
        step = math.ceil(len(pts) / max_pts)
        pts = pts[::step]
    return pts


def _angdist(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    c = math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(math.radians(lon2 - lon1))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def country_payload(cg: CountryGeo, flags: FlagManager) -> dict:
    """Render-ready dict: polygons (with holes), camera focus and fit radius."""
    geom = cg.geom.simplify(0.012, preserve_topology=True)
    parts = sorted((p for p in _polys(geom) if not p.is_empty), key=lambda p: -p.area)
    if not parts:
        raise ValueError(f"empty geometry for {cg.a3}")
    main = parts[0]
    # "Main cluster" = mainland + islands close to it. Far-off pieces
    # (Alaska/Hawaii, French Guiana, ...) are drawn but don't drive the camera
    # and get their own flag mapping.
    # Grow the cluster transitively: an island joins if it lies within `pad`
    # of the current cluster, so island chains (Indonesia, Japan) stay whole
    # while distant territories (Alaska, French Guiana) stay out.
    mw, mh = main.bounds[2] - main.bounds[0], main.bounds[3] - main.bounds[1]
    gap = max(1.5, min(3.5, 0.08 * max(mw, mh)))  # max sea gap (deg) between linked islands
    def true_area(p):
        return p.area * math.cos(math.radians(p.representative_point().y))
    big = true_area(main) * 0.3
    inside = {i for i, p in enumerate(parts) if i == 0 or true_area(p) >= big}
    changed = True
    while changed:
        changed = False
        for i, p in enumerate(parts):
            if i not in inside and any(p.distance(parts[j]) <= gap for j in inside):
                inside.add(i); changed = True
    polys, cluster = [], []
    for i, p in enumerate(parts):
        if p.area < main.area * 0.0004 and len(polys) > 40:
            continue  # drop specks for huge archipelagos
        polys.append({
            "outer": _ring(p.exterior.coords),
            "holes": [_ring(h.coords, 400) for h in p.interiors if Polygon(h).area > p.area * 0.002],
            "cluster": i in inside,
        })
        if i in inside:
            cluster.append(p)
    cx = sum(p.centroid.x * p.area for p in cluster) / sum(p.area for p in cluster)
    cy = sum(p.centroid.y * p.area for p in cluster) / sum(p.area for p in cluster)
    # angular radius of the main cluster around its focus point
    rad = 0.0
    for p in cluster:
        for x, y in p.exterior.coords[:: max(1, len(p.exterior.coords) // 300)]:
            rad = max(rad, _angdist(cy, cx, y, x))
    flag = flags.ensure_flag(cg.a2) if cg.a2 else None
    return {
        "iso_a3": cg.a3,
        "iso_a2": cg.a2,
        "geo_name": cg.name,
        "focus_lat": round(cy, 4),
        "focus_lon": round(cx, 4),
        "radius_deg": round(max(rad, 0.6), 3),
        "polygons": polys,
        "flag_path": str(flag) if flag else None,
    }
