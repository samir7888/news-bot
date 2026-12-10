from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.geography.country_loader import load_countries, iter_polygons
from src.geography.country_lookup import CountryLookup
from src.geography.flag_manager import FlagManager
from src.utils.logger import get_logger

logger = get_logger(__name__)

@dataclass
class QuizQuestion:
    index: int
    country_code: str
    iso_a2: str
    name: str
    difficulty: str
    centroid_lat: float
    centroid_lon: float
    polygons: list[list[list[float]]]  # [ [ [lon,lat], ... ] , ... ] outer rings
    flag_path: str | None

class QuizLoader:
    def __init__(self, data_dir: str = "data/countries", flags_dir: str = "assets/flags"):
        self.data_dir = data_dir
        self.flags_dir = flags_dir
        self._gdf = None
        self._lookup = None
        self.flags = FlagManager(flags_dir)

    def load(self):
        if self._gdf is None:
            self._gdf = load_countries(self.data_dir)
            self._lookup = CountryLookup(self._gdf)
            logger.info(f"Loaded {len(self._gdf)} countries")
        return self

    @property
    def lookup(self) -> CountryLookup:
        self.load()
        return self._lookup

    def _simplify_geom(self, geom, tolerance: float = 0.03):
        # simplify for 3D mesh performance while keeping shape recognizable
        try:
            s = geom.simplify(tolerance, preserve_topology=True)
            if s.is_empty:
                return geom
            return s
        except Exception:
            return geom

    def _geom_to_polygons(self, geom) -> list[list[list[float]]]:
        polys = []
        for poly in iter_polygons(geom):
            # exterior ring only (sufficient for silhouette/flag clip)
            coords = list(poly.exterior.coords)
            # downsample very dense rings
            if len(coords) > 800:
                step = max(1, len(coords) // 800)
                coords = coords[::step]
                if coords[0] != coords[-1]:
                    coords.append(coords[0])
            polys.append([[float(x), float(y)] for x, y in coords])
        # sort by area desc so main landmass first
        polys.sort(key=lambda r: -abs(_ring_area(r)))
        return polys

    def resolve_question(self, country_code: str, difficulty: str, index: int) -> QuizQuestion:
        rec = self.lookup.get(country_code)
        flag_path = self.flags.ensure_flag(rec.iso_a2)
        geom = self._simplify_geom(rec.geometry, 0.02)
        polygons = self._geom_to_polygons(geom)
        if not polygons:
            # fallback to unsimplified
            polygons = self._geom_to_polygons(rec.geometry)
        return QuizQuestion(
            index=index,
            country_code=rec.iso_a3,
            iso_a2=rec.iso_a2,
            name=rec.name,
            difficulty=difficulty,
            centroid_lat=rec.centroid_lat,
            centroid_lon=rec.centroid_lon,
            polygons=polygons,
            flag_path=str(flag_path) if flag_path else None,
        )

def _ring_area(ring: list[list[float]]) -> float:
    # shoelace in lon/lat units (for sorting only)
    area = 0.0
    for i in range(len(ring)-1):
        x1,y1 = ring[i]
        x2,y2 = ring[i+1]
        area += x1*y2 - x2*y1
    return area/2
