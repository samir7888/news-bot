from __future__ import annotations
import zipfile
from pathlib import Path
import geopandas as gpd
import requests
from shapely.geometry import MultiPolygon, Polygon

from src.utils.logger import get_logger

logger = get_logger(__name__)

NATURAL_EARTH_URL = "https://naturalearth.s3.amazonaws.com/110m_cultural/ne_110m_admin_0_countries.zip"

# Some Natural Earth 110m entries use -99 for ISO codes
ISO_FIXES = {
    "France": ("FRA", "FR"),
    "Norway": ("NOR", "NO"),
    "Kosovo": ("XKX", "XK"),
    "Taiwan": ("TWN", "TW"),
    "N. Cyprus": ("CYN", "CY"),
    "Somaliland": ("SOL", "SO"),
}


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    logger.info(f"Downloading {url}")
    r = requests.get(url, timeout=120, headers={"User-Agent": "geoquiz/1.0"})
    r.raise_for_status()
    dest.write_bytes(r.content)


def load_countries(data_dir: str | Path = "data/countries") -> gpd.GeoDataFrame:
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    cache = data_dir / "ne_110m_admin_0_countries.geojson"
    if cache.exists():
        gdf = gpd.read_file(cache)
    else:
        zip_path = data_dir / "ne_110m_admin_0_countries.zip"
        if not zip_path.exists():
            _download(NATURAL_EARTH_URL, zip_path)
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(data_dir / "ne_110m_extracted")
        shp = list((data_dir / "ne_110m_extracted").glob("*.shp"))[0]
        gdf = gpd.read_file(shp)
        gdf = gdf.to_crs("EPSG:4326")
        gdf.to_file(cache, driver="GeoJSON")
        logger.info(f"Cached country boundaries to {cache}")

    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    else:
        gdf = gdf.to_crs("EPSG:4326")

    # normalize columns
    for col in ["ISO_A3", "ISO_A2", "NAME", "ADMIN", "NAME_LONG", "CONTINENT"]:
        if col not in gdf.columns:
            gdf[col] = ""

    gdf["ISO_A3"] = gdf["ISO_A3"].astype(str).str.upper().str.strip()
    gdf["ISO_A2"] = gdf["ISO_A2"].astype(str).str.upper().str.strip()
    gdf["NAME"] = gdf["NAME"].astype(str).str.strip()

    for idx, row in gdf.iterrows():
        name = str(row.get("NAME", ""))
        if name in ISO_FIXES:
            a3, a2 = ISO_FIXES[name]
            if row["ISO_A3"] in {"-99", "NAN", "NONE", ""}:
                gdf.at[idx, "ISO_A3"] = a3
            if row["ISO_A2"] in {"-99", "NAN", "NONE", ""}:
                gdf.at[idx, "ISO_A2"] = a2

    gdf = gdf[gdf.geometry.notna()].copy()
    gdf["geometry"] = gdf.geometry.buffer(0)
    return gdf


def iter_polygons(geometry):
    """Yield Polygon parts from Polygon/MultiPolygon, skipping empties."""
    if geometry is None or geometry.is_empty:
        return
    if isinstance(geometry, Polygon):
        yield geometry
    elif isinstance(geometry, MultiPolygon):
        for p in geometry.geoms:
            if not p.is_empty:
                yield p
    else:
        # GeometryCollection etc
        for g in getattr(geometry, "geoms", []):
            yield from iter_polygons(g)
