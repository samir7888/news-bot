"""Natural Earth country shapes (public domain): loading, name lookup, projections, skia paths."""
import json, math, os, re
from difflib import get_close_matches
import numpy as np
import requests
import skia

WS = 10000.0          # world size (Mercator units) of the flat map
URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_{res}_admin_0_countries.geojson"
DATA_DIR = os.environ.get("GEO_DIR", "data")

ALIASES = {
    "usa": "united states of america", "us": "united states of america", "united states": "united states of america",
    "america": "united states of america", "uk": "united kingdom", "britain": "united kingdom",
    "great britain": "united kingdom", "england": "united kingdom", "uae": "united arab emirates",
    "burma": "myanmar", "holland": "netherlands", "persia": "iran", "turkiye": "turkey", "czech republic": "czechia",
    "ivory coast": "ivory coast", "cote d'ivoire": "ivory coast", "drc": "democratic republic of the congo",
    "dr congo": "democratic republic of the congo", "congo": "republic of the congo", "swaziland": "eswatini",
    "macedonia": "north macedonia", "east timor": "timor-leste", "soviet union": "russia", "ussr": "russia",
    "prussia": "germany", "siam": "thailand", "ceylon": "sri lanka", "formosa": "taiwan", "korea": "south korea",
    "bohemia": "czechia", "gaul": "france", "hispania": "spain", "mesopotamia": "iraq", "kingdom of nepal": "nepal",
}


def norm(s):
    return re.sub(r"[^a-z0-9' -]", "", str(s).lower()).strip()


def _area(ring):
    x, y = ring[:, 0], ring[:, 1]
    return abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


class Country:
    def __init__(self, props, geom):
        self.props = props
        self.name = props.get("NAME_EN") or props.get("NAME")
        self.iso = props.get("ISO_A3") if props.get("ISO_A3", "-99") != "-99" else props.get("ADM0_A3")
        self.polys = []
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        for p in polys:
            self.polys.append([np.array(r, dtype=np.float64)[:, :2] for r in p])
        ext = [(_area(p[0]), p[0]) for p in self.polys]
        self.main = max(ext, key=lambda t: t[0])[1]
        big = max(a for a, _ in ext)
        self.main_rings = [r for a, r in ext if a >= 0.03 * big]
        allpts = np.concatenate([p[0] for p in self.polys])
        self.bbox = (allpts[:, 0].min(), allpts[:, 1].min(), allpts[:, 0].max(), allpts[:, 1].max())
        mp = np.concatenate(self.main_rings)
        self.mbbox = (mp[:, 0].min(), mp[:, 1].min(), mp[:, 0].max(), mp[:, 1].max())
        mr = self.main
        self.center = ((mr[:, 1].min() + mr[:, 1].max()) / 2, (mr[:, 0].min() + mr[:, 0].max()) / 2)   # lat, lon of mainland
        self._path = None

    def keys(self):
        p = self.props
        ks = [p.get(k) for k in ("NAME", "NAME_LONG", "ADMIN", "NAME_EN", "BRK_NAME", "FORMAL_EN", "ABBREV", "ISO_A3", "ISO_A2", "ADM0_A3")]
        return {norm(k) for k in ks if k and k != "-99"}


def mercator(lon, lat):
    lat = np.clip(lat, -84.0, 84.0)
    x = (np.asarray(lon) + 180.0) / 360.0 * WS
    y = (0.5 - np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)) / (2 * np.pi)) * WS
    return x, y


def merc_point(lat, lon):
    x, y = mercator(np.array([lon]), np.array([lat]))
    return float(x[0]), float(y[0])


def haversine_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


class Geo:
    def __init__(self, res="50m"):
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, f"ne_{res}_countries.geojson")
        if not os.path.exists(path):
            r = requests.get(URL.format(res=res), timeout=120)
            r.raise_for_status()
            open(path, "wb").write(r.content)
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        self.countries = []
        for f in d["features"]:
            if f["properties"].get("ADMIN") == "Antarctica" or not f.get("geometry"):
                continue
            self.countries.append(Country(f["properties"], f["geometry"]))
        self.index = {}
        for c in self.countries:
            for k in c.keys():
                self.index.setdefault(k, c)
        self._land = None

    def find(self, name):
        if name is None:
            return None
        k = norm(name)
        k = ALIASES.get(k, k)
        c = self.index.get(k)
        if c:
            return c
        m = get_close_matches(k, list(self.index), n=1, cutoff=0.82)
        return self.index[m[0]] if m else None

    # ---- skia paths in world (mercator) coordinates
    def path(self, c):
        if c._path is None:
            p = skia.Path()
            p.setFillType(skia.PathFillType.kEvenOdd)
            for poly in c.polys:
                for ring in poly:
                    x, y = mercator(ring[:, 0], ring[:, 1])
                    p.addPoly([(float(a), float(b)) for a, b in zip(x, y)], True)
            c._path = p
        return c._path

    def land(self):
        if self._land is None:
            p = skia.Path()
            p.setFillType(skia.PathFillType.kEvenOdd)
            for c in self.countries:
                p.addPath(self.path(c))
            self._land = p
        return self._land
