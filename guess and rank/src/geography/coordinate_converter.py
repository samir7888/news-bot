from __future__ import annotations
import math
from typing import Iterable

def latlon_to_xyz(lat: float, lon: float, radius: float = 1.0) -> tuple[float, float, float]:
    """Convert latitude/longitude in degrees to 3D Cartesian coordinates.
    Coordinate system (Blender-friendly):
      +X = lon 0 (equator, prime meridian)
      +Y = lon 90E (equator)
      +Z = north pole
    """
    lat_r = math.radians(lat)
    lon_r = math.radians(lon)
    x = radius * math.cos(lat_r) * math.cos(lon_r)
    y = radius * math.cos(lat_r) * math.sin(lon_r)
    z = radius * math.sin(lat_r)
    return x, y, z

def xyz_to_latlon(x: float, y: float, z: float) -> tuple[float, float]:
    r = math.sqrt(x*x + y*y + z*z)
    if r == 0:
        return 0.0, 0.0
    lat = math.degrees(math.asin(max(-1, min(1, z / r))))
    lon = math.degrees(math.atan2(y, x))
    return lat, lon

def polygon_to_xyz_coords(coords: Iterable[tuple[float, float]], radius: float = 1.0) -> list[tuple[float, float, float]]:
    out = []
    for lon, lat in coords:
        out.append(latlon_to_xyz(lat, lon, radius=radius))
    return out

def normalize_lon(lon: float) -> float:
    # keep in [-180, 180]
    while lon > 180:
        lon -= 360
    while lon < -180:
        lon += 360
    return lon
