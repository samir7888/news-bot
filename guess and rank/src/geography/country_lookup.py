from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
import geopandas as gpd
try:
    import pycountry
except Exception:
    pycountry = None

@dataclass
class CountryRecord:
    iso_a3: str
    iso_a2: str
    name: str
    geometry: object
    centroid_lat: float
    centroid_lon: float

class CountryLookup:
    def __init__(self, gdf: gpd.GeoDataFrame):
        self.gdf = gdf
        self.by_a3 = {}
        self.by_a2 = {}
        self.by_name = {}
        self._build()

    def _norm(self, s: str) -> str:
        return "".join(ch for ch in s.lower().strip() if ch.isalnum() or ch.isspace()).strip()

    def _build(self):
        for idx, row in self.gdf.iterrows():
            a3 = str(row.get("ISO_A3", "")).upper().strip()
            a2 = str(row.get("ISO_A2", "")).upper().strip()
            name = str(row.get("NAME", "")).strip()
            if a3 and a3 not in {"-99", "NAN", "NONE"}:
                self.by_a3[a3] = idx
            if a2 and a2 not in {"-99", "NAN", "NONE"}:
                self.by_a2[a2] = idx
            if name:
                self.by_name[self._norm(name)] = idx
        aliases = {
            "usa":"USA","united states":"USA","united states of america":"USA",
            "uk":"GBR","united kingdom":"GBR","great britain":"GBR",
            "russia":"RUS","south korea":"KOR","north korea":"PRK",
            "uae":"ARE","czech republic":"CZE","czechia":"CZE",
            "ivory coast":"CIV","cote divoire":"CIV","turkey":"TUR","turkiye":"TUR",
            "laos":"LAO","bolivia":"BOL","venezuela":"VEN","iran":"IRN","syria":"SYR",
            "tanzania":"TZA","vietnam":"VNM","moldova":"MDA","macedonia":"MKD",
            "republic of the congo":"COG","democratic republic of the congo":"COD","dr congo":"COD",
        }
        for k,v in aliases.items():
            if v in self.by_a3:
                self.by_name[self._norm(k)] = self.by_a3[v]

    def resolve_a3(self, code_or_name: str) -> Optional[str]:
        s = str(code_or_name).strip()
        if not s:
            return None
        su = s.upper()
        if su in self.by_a3:
            return su
        if su in self.by_a2:
            row = self.gdf.loc[self.by_a2[su]]
            return str(row.get("ISO_A3", "")).upper()
        if pycountry is not None:
            try:
                c = None
                if len(su) == 2:
                    c = pycountry.countries.get(alpha_2=su)
                elif len(su) == 3:
                    c = pycountry.countries.get(alpha_3=su)
                if c is None:
                    try:
                        c = pycountry.countries.lookup(s)
                    except Exception:
                        c = None
                if c and getattr(c, "alpha_3", "").upper() in self.by_a3:
                    return c.alpha_3.upper()
            except Exception:
                pass
        idx = self.by_name.get(self._norm(s))
        if idx is not None:
            return str(self.gdf.loc[idx].get("ISO_A3", "")).upper()
        return None

    def get(self, code_or_name: str) -> CountryRecord:
        a3 = self.resolve_a3(code_or_name)
        if not a3 or a3 not in self.by_a3:
            raise KeyError(f"Country not found: {code_or_name!r}")
        row = self.gdf.loc[self.by_a3[a3]]
        geom = row.geometry
        # representative point is better than centroid for concave/multipolygon countries
        rp = geom.representative_point()
        return CountryRecord(
            iso_a3=a3,
            iso_a2=str(row.get("ISO_A2", "")).upper(),
            name=str(row.get("NAME", a3)),
            geometry=geom,
            centroid_lat=float(rp.y),
            centroid_lon=float(rp.x),
        )
