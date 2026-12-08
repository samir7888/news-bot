"""Render a country-shaped flag over locally stored Natural Earth geography."""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import re
import time
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import skia
from PIL import Image, ImageDraw, ImageFilter, ImageFont


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
FLAGS_DIR = _PROJECT_ROOT / "assets" / "flags"
GEOGRAPHY_DIR = _PROJECT_ROOT / "data"
_NE_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_{resolution}_admin_0_countries.geojson"
_FLAGS_API = "https://api.github.com/repos/lipis/flag-icons/contents/flags/4x3"
_FLAGS_RAW = "https://raw.githubusercontent.com/lipis/flag-icons/main/flags/4x3/{code}.svg"
_USER_AGENT = "mapbot-country-flag-renderer/1.0"
_RETRY_LIMIT = 4
_MAX_RETRY_DELAY = 30


def _valid_svg(content: bytes) -> bool:
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return False
    return root.tag.rsplit("}", 1)[-1].lower() == "svg"


def _request(url: str, *, api: bool = False) -> bytes:
    headers = {"User-Agent": _USER_AGENT}
    if api:
        headers["Accept"] = "application/vnd.github+json"
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"

    last_error: Exception | None = None
    for attempt in range(_RETRY_LIMIT):
        request = Request(url, headers=headers)
        try:
            with urlopen(request, timeout=30) as response:
                return response.read()
        except HTTPError as exc:
            last_error = exc
            body = exc.read().decode("utf-8", errors="replace").lower()
            remaining = exc.headers.get("X-RateLimit-Remaining")
            rate_limited = exc.code == 429 or (
                exc.code == 403 and (
                    remaining == "0" or "rate limit" in body or exc.headers.get("Retry-After")
                )
            )
            retryable = rate_limited or 500 <= exc.code < 600
            if not retryable:
                raise RuntimeError(f"Download failed with HTTP {exc.code}: {url}") from exc
            if exc.code == 403 and api and rate_limited:
                if remaining == "0":
                    reset = exc.headers.get("X-RateLimit-Reset")
                    retry_after = max(0, int(reset) - int(time.time())) if reset and reset.isdigit() else _MAX_RETRY_DELAY + 1
                else:
                    retry_after = 0
            else:
                raw_delay = exc.headers.get("Retry-After", "0")
                retry_after = int(raw_delay) if raw_delay.isdigit() else 0
        except (URLError, TimeoutError, OSError) as exc:
            last_error = exc
            retry_after = 0

        if attempt + 1 == _RETRY_LIMIT:
            break
        delay = retry_after or min(2**attempt, _MAX_RETRY_DELAY)
        if delay > _MAX_RETRY_DELAY:
            break
        time.sleep(delay)

    if isinstance(last_error, HTTPError) and last_error.code in (403, 429):
        raise RuntimeError(
            "GitHub rate limit prevented downloading flags. Try again later or "
            "set the GITHUB_TOKEN environment variable."
        ) from last_error
    raise RuntimeError(f"Could not download {url} after {_RETRY_LIMIT} attempts: {last_error}") from last_error


def download_country_flags(
    flags_dir: str | os.PathLike[str] = FLAGS_DIR,
) -> int:
    """Download missing, valid 4:3 SVGs from lipis/flag-icons; return the new-file count."""
    directory = Path(flags_dir)
    directory.mkdir(parents=True, exist_ok=True)
    try:
        listing = json.loads(_request(_FLAGS_API, api=True))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("GitHub returned an invalid flag listing.") from exc

    codes = sorted(
        entry["name"][:-4].lower()
        for entry in listing
        if entry.get("type") == "file"
        and re.fullmatch(r"[a-z]{2}\.svg", entry.get("name", ""))
    )
    if not codes:
        raise RuntimeError("The flag repository returned no ISO alpha-2 SVG files.")

    downloaded = 0
    failures: list[str] = []
    for code in codes:
        destination = directory / f"{code}.svg"
        if destination.is_file() and _valid_svg(destination.read_bytes()):
            continue
        try:
            content = _request(_FLAGS_RAW.format(code=code))
            if not _valid_svg(content):
                raise RuntimeError("response was not a valid SVG document")
            temporary = destination.with_suffix(".svg.tmp")
            temporary.write_bytes(content)
            temporary.replace(destination)
            downloaded += 1
        except (OSError, RuntimeError) as exc:
            failures.append(f"{code}: {exc}")

    if failures:
        sample = "; ".join(failures[:5])
        more = f" (+{len(failures) - 5} more)" if len(failures) > 5 else ""
        raise RuntimeError(
            f"Downloaded {downloaded} flags, but {len(failures)} failed: {sample}{more}"
        )
    return downloaded


def _geometry_polygons(geometry: dict) -> list[list[list[list[float]]]]:
    if geometry.get("type") == "Polygon":
        return [geometry["coordinates"]]
    if geometry.get("type") == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError(f"Unsupported country geometry: {geometry.get('type')!r}")


def _ring_area(ring: list[list[float]]) -> float:
    unwrapped = [float(ring[0][0])]
    for point in ring[1:]:
        lon = float(point[0])
        while lon - unwrapped[-1] > 180:
            lon -= 360
        while lon - unwrapped[-1] < -180:
            lon += 360
        unwrapped.append(lon)
    area = 0.0
    for i, point in enumerate(ring):
        j = (i + 1) % len(ring)
        area += unwrapped[i] * float(ring[j][1]) - unwrapped[j] * float(point[1])
    return abs(area) / 2


@lru_cache(maxsize=2)
def _load_features(path: str) -> tuple[dict, ...]:
    with open(path, encoding="utf-8") as data_file:
        contents = json.load(data_file)
    return tuple(
        feature for feature in contents.get("features", [])
        if feature.get("geometry") and feature["geometry"].get("type") in ("Polygon", "MultiPolygon")
    )


def _iso_a2(properties: dict) -> str | None:
    for key in ("ISO_A2_EH", "ISO_A2"):
        code = str(properties.get(key, "")).upper()
        if re.fullmatch(r"[A-Z]{2}", code):
            return code
    return None


def country_code_from_text(
    text: str,
    geography_dir: str | os.PathLike[str] = GEOGRAPHY_DIR,
) -> str | None:
    """Return the earliest Natural Earth country mentioned in a title or script."""
    from .geo.data import ALIASES

    geography_path = Path(geography_dir)
    data_path = next(
        (geography_path / f"ne_{resolution}_countries.geojson"
         for resolution in ("10m", "50m", "110m")
         if (geography_path / f"ne_{resolution}_countries.geojson").is_file()),
        None,
    )
    if data_path is None:
        return None

    normalize = lambda value: re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()
    country_names: dict[str, str] = {}
    for feature in _load_features(str(data_path)):
        properties = feature.get("properties", {})
        code = _iso_a2(properties)
        if not code or properties.get("ADMIN") == "Antarctica":
            continue
        for key in ("NAME_EN", "NAME", "NAME_LONG", "ADMIN", "FORMAL_EN", "ABBREV"):
            name = normalize(properties.get(key, ""))
            if name:
                country_names.setdefault(name, code)

    for alias, canonical in ALIASES.items():
        alias_name = normalize(alias)
        canonical_name = normalize(canonical)
        if alias_name and canonical_name in country_names:
            country_names.setdefault(alias_name, country_names[canonical_name])

    normalized_text = f" {normalize(text)} "
    matches = [
        (position, -len(name), code)
        for name, code in country_names.items()
        if (position := normalized_text.find(f" {name} ")) >= 0
    ]
    return min(matches)[2] if matches else None


def country_name_for_code(
    country_code: str,
    geography_dir: str | os.PathLike[str] = GEOGRAPHY_DIR,
) -> str:
    feature, _ = _find_country(country_code.strip().upper(), Path(geography_dir))
    properties = feature["properties"]
    return str(properties.get("NAME_EN") or properties.get("NAME") or country_code.upper())


def _find_country(code: str, geography_dir: Path) -> tuple[dict, str]:
    for resolution in ("10m", "50m", "110m"):
        path = geography_dir / f"ne_{resolution}_countries.geojson"
        if not path.is_file():
            continue
        matches = [
            feature for feature in _load_features(str(path))
            if _iso_a2(feature.get("properties", {})) == code
        ]
        if matches:
            return max(
                matches,
                key=lambda feature: sum(
                    _ring_area(polygon[0]) for polygon in _geometry_polygons(feature["geometry"])
                ),
            ), resolution
    raise ValueError(
        f"No Natural Earth boundary found for ISO alpha-2 code {code!r} in {geography_dir}."
    )


def _mercator_y(latitude: float) -> float:
    latitude = max(-84.0, min(84.0, latitude))
    radians = math.radians(latitude)
    return math.asinh(math.tan(radians))


def _unwrap_longitude(longitude: float, center_longitude: float) -> float:
    return center_longitude + ((longitude - center_longitude + 180) % 360) - 180


def _project(longitude: float, latitude: float, center_longitude: float) -> tuple[float, float]:
    longitude = _unwrap_longitude(longitude, center_longitude)
    return math.radians(longitude), _mercator_y(latitude)


def _country_center(feature: dict) -> tuple[float, float]:
    polygons = _geometry_polygons(feature["geometry"])
    main = max(polygons, key=lambda polygon: _ring_area(polygon[0]))
    ring = main[0]
    longitudes = [float(point[0]) for point in ring]
    anchor = longitudes[0]
    longitudes = [_unwrap_longitude(lon, anchor) for lon in longitudes]
    return (min(longitudes) + max(longitudes)) / 2, (
        min(float(point[1]) for point in ring) + max(float(point[1]) for point in ring)
    ) / 2


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold else
        [r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for candidate in candidates:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def _svg_flag_layer(path: Path, size: tuple[int, int], box: tuple[int, int, int, int]) -> Image.Image:
    content = path.read_bytes()
    if not _valid_svg(content):
        raise ValueError(f"Flag file is not valid SVG: {path}")
    try:
        document = skia.SVGDOM.MakeFromStream(skia.MemoryStream(content))
        svg_root = ET.fromstring(content)
    except Exception as exc:
        raise ValueError(f"Could not parse flag SVG: {path}") from exc
    if document is None:
        raise ValueError(f"Could not parse flag SVG: {path}")

    view_box = svg_root.get("viewBox", "").replace(",", " ").split()
    if len(view_box) != 4:
        raise ValueError(f"Flag SVG must define a four-value viewBox: {path}")
    try:
        view_width, view_height = float(view_box[2]), float(view_box[3])
    except ValueError as exc:
        raise ValueError(f"Flag SVG has an invalid viewBox: {path}") from exc
    if not math.isfinite(view_width) or not math.isfinite(view_height) or view_width <= 0 or view_height <= 0:
        raise ValueError(f"Flag SVG has an invalid viewBox: {path}")
    document.setContainerSize(skia.Size(view_width, view_height))

    left, top, right, bottom = box
    flag_width, flag_height = max(1, right - left), max(1, bottom - top)
    surface = skia.Surface(*size)
    canvas = surface.getCanvas()
    canvas.save()
    canvas.translate(left, top)
    canvas.scale(flag_width / view_width, flag_height / view_height)
    document.render(canvas)
    canvas.restore()
    flag_layer = Image.fromarray(
        surface.makeImageSnapshot().toarray(colorType=skia.ColorType.kRGBA_8888_ColorType)
    )

    alpha = flag_layer.getchannel("A").crop((left, top, right, bottom))
    if alpha.getextrema()[0] < 255:
        stroke = next(
            (element.get("stroke") for element in svg_root.iter() if element.get("stroke")),
            None,
        )
        if stroke and re.fullmatch(r"#[0-9a-fA-F]{6}", stroke):
            background = Image.new("RGBA", size, (0, 0, 0, 0))
            ImageDraw.Draw(background).rectangle(box, fill=(*bytes.fromhex(stroke[1:]), 255))
            flag_layer = Image.alpha_composite(background, flag_layer)
    return flag_layer


@lru_cache(maxsize=32)
def load_flag_svg_image(country_code: str) -> skia.Image:
    """Load a cached raster image from a local ISO alpha-2 flag SVG."""
    code = str(country_code).strip().lower()
    if not re.fullmatch(r"[a-z]{2}", code):
        raise ValueError("country_code must be a two-letter ISO 3166-1 alpha-2 code.")
    flag_path = FLAGS_DIR / f"{code}.svg"
    if not flag_path.is_file():
        raise FileNotFoundError(f"Missing local flag SVG: {flag_path}")

    layer = _svg_flag_layer(flag_path, (640, 480), (0, 0, 640, 480))
    encoded = io.BytesIO()
    layer.save(encoded, format="PNG")
    image = skia.Image.MakeFromEncoded(skia.Data.MakeWithCopy(encoded.getvalue()))
    if image is None:
        raise ValueError(f"Could not decode rasterized flag SVG: {flag_path}")
    return image


def _draw_geometry(
    draw: ImageDraw.ImageDraw,
    polygons: list[list[list[list[float]]]],
    *,
    center_longitude: float,
    center_x: float,
    center_y: float,
    scale: float,
    width: int,
    height: int,
    fill: int | tuple[int, ...],
    outline: tuple[int, ...] | None = None,
    line_width: int = 1,
    hole_fill: int | tuple[int, ...] = (14, 29, 43),
    skip_large_polygons: bool = False,
) -> None:
    def pixels(ring: list[list[float]]) -> list[tuple[float, float]]:
        result = []
        for longitude, latitude, *_ in ring:
            x, y = _project(float(longitude), float(latitude), center_longitude)
            px = (x - center_x) * scale + width / 2
            py = height / 2 - (y - center_y) * scale
            result.append((px, py))
        return result

    for polygon in polygons:
        exterior = pixels(polygon[0])
        xs = [point[0] for point in exterior]
        ys = [point[1] for point in exterior]
        if max(xs) < 0 or min(xs) > width or max(ys) < 0 or min(ys) > height:
            continue
        if skip_large_polygons and (
            max(xs) - min(xs) > width * 1.5
            or max(ys) - min(ys) > height * 1.5
        ):
            continue
        draw.polygon(exterior, fill=fill)
        if outline is not None:
            draw.line(exterior + [exterior[0]], fill=outline, width=line_width, joint="curve")
        for interior in polygon[1:]:
            hole = pixels(interior)
            draw.polygon(hole, fill=hole_fill)
            if outline is not None:
                draw.line(hole + [hole[0]], fill=outline, width=line_width, joint="curve")


def generate_country_flag_map(
    country_code: str,
    output_path: str | os.PathLike[str],
    width: int = 1080,
    height: int = 1920,
    background_map: bool = True,
    country_name: str | None = None,
    year: str | int | None = None,
    zoom: float = 1.0,
    extent: tuple[float, float, float, float] | None = None,
    flags_dir: str | os.PathLike[str] = FLAGS_DIR,
    geography_dir: str | os.PathLike[str] = GEOGRAPHY_DIR,
) -> Path:
    """Generate a vertical country map using a local SVG flag and Natural Earth boundary."""
    code = str(country_code).strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", code):
        raise ValueError("country_code must be a two-letter ISO 3166-1 alpha-2 code.")
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive integers.")
    if not math.isfinite(float(zoom)) or float(zoom) <= 0:
        raise ValueError("zoom must be a positive finite number.")

    geography_path = Path(geography_dir)
    selected, _ = _find_country(code, geography_path)
    flag_path = Path(flags_dir) / f"{code.lower()}.svg"
    if not flag_path.is_file():
        raise FileNotFoundError(
            f"Missing local flag SVG: {flag_path}. Download the flag assets with "
            "`python -m mapbot.country_flag_renderer --download-flags`."
        )
    if not _valid_svg(flag_path.read_bytes()):
        raise ValueError(f"Flag file is not valid SVG: {flag_path}")

    center_longitude, _ = _country_center(selected)
    country_polygons = _geometry_polygons(selected["geometry"])
    main_polygon = max(country_polygons, key=lambda polygon: _ring_area(polygon[0]))

    if extent is not None:
        if len(extent) != 4:
            raise ValueError("extent must be (west, south, east, north) in degrees.")
        west, south, east, north = map(float, extent)
        if (
            not all(math.isfinite(value) for value in (west, south, east, north))
            or north <= south
            or south < -84
            or north > 84
        ):
            raise ValueError("extent must contain finite coordinates between latitudes -84 and 84.")
        if east <= west:
            east += 360
        center_longitude = (west + east) / 2
        main_points = [
            _project(float(point[0]), float(point[1]), center_longitude)
            for point in main_polygon[0]
        ]
        x0, y0 = _project(west, south, center_longitude)
        x1, y1 = _project(east, north, center_longitude)
        center_x, center_y = (x0 + x1) / 2, (y0 + y1) / 2
        scale = min(width / (x1 - x0), height / (y1 - y0)) * float(zoom)
    else:
        main_points = [
            _project(float(point[0]), float(point[1]), center_longitude)
            for point in main_polygon[0]
        ]
        xs = [point[0] for point in main_points]
        ys = [point[1] for point in main_points]
        center_x, center_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        scale = min(
            width * 0.68 / max(max(xs) - min(xs), 1e-8),
            height * 0.46 / max(max(ys) - min(ys), 1e-8),
        ) * float(zoom)

    image = Image.new("RGB", (width, height), (14, 29, 43))
    gradient = ImageDraw.Draw(image)
    for y in range(height):
        blend = y / max(1, height - 1)
        color = tuple(round(top * (1 - blend) + bottom * blend) for top, bottom in zip((10, 28, 47), (18, 39, 56)))
        gradient.line((0, y, width, y), fill=color)

    background_path = next(
        (geography_path / f"ne_{resolution}_countries.geojson" for resolution in ("50m", "10m", "110m")
         if (geography_path / f"ne_{resolution}_countries.geojson").is_file()),
        None,
    )
    if background_map and background_path is not None:
        background_features = _load_features(str(background_path))
        draw = ImageDraw.Draw(image)
        for feature in background_features:
            if feature.get("properties", {}).get("ADMIN") == "Antarctica":
                continue
            _draw_geometry(
                draw,
                _geometry_polygons(feature["geometry"]),
                center_longitude=center_longitude,
                center_x=center_x,
                center_y=center_y,
                scale=scale,
                width=width,
                height=height,
                fill=(43, 69, 68),
                outline=(74, 101, 100),
                line_width=max(1, round(width / 1080)),
                skip_large_polygons=True,
            )
    elif background_map:
        raise FileNotFoundError(
            f"No local Natural Earth country dataset found in {geography_path}."
        )

    # Keep every island and disconnected region in the actual-country mask.
    mask = Image.new("L", (width, height), 0)
    _draw_geometry(
        ImageDraw.Draw(mask),
        country_polygons,
        center_longitude=center_longitude,
        center_x=center_x,
        center_y=center_y,
        scale=scale,
        width=width,
        height=height,
        fill=255,
        hole_fill=0,
    )
    shadow = mask.filter(ImageFilter.GaussianBlur(max(2, round(width / 180))))
    shadow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shadow_layer.putalpha(shadow.point(lambda value: round(value * 0.48)))
    shifted = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shifted.alpha_composite(shadow_layer, (0, max(2, round(height / 600))))
    underlay = Image.alpha_composite(image.convert("RGBA"), shifted).convert("RGB")

    main_xs = [point[0] for point in main_points]
    main_ys = [point[1] for point in main_points]
    flag_box = (
        round((min(main_xs) - center_x) * scale + width / 2),
        round(height / 2 - (max(main_ys) - center_y) * scale),
        round((max(main_xs) - center_x) * scale + width / 2),
        round(height / 2 - (min(main_ys) - center_y) * scale),
    )
    flag_layer = _svg_flag_layer(flag_path, (width, height), flag_box)
    flagged = Image.alpha_composite(underlay.convert("RGBA"), flag_layer).convert("RGB")
    image = Image.composite(flagged, underlay, mask)

    boundary_draw = ImageDraw.Draw(image)
    boundary_color = (246, 249, 250)

    def outline_ring(ring: list[list[float]]) -> list[tuple[float, float]]:
        result = []
        for longitude, latitude, *_ in ring:
            x, y = _project(float(longitude), float(latitude), center_longitude)
            result.append(((x - center_x) * scale + width / 2, height / 2 - (y - center_y) * scale))
        return result

    for polygon in country_polygons:
        for ring in polygon:
            coordinates = outline_ring(ring)
            if coordinates:
                boundary_draw.line(
                    coordinates + [coordinates[0]],
                    fill=boundary_color,
                    width=max(2, round(width / 540)),
                    joint="curve",
                )

    overlay = ImageDraw.Draw(image, "RGBA")
    if country_name:
        label = str(country_name).strip().upper()
        font = _font(max(24, round(width * 0.062)), bold=True)
        bounds = overlay.textbbox((0, 0), label, font=font, stroke_width=1)
        label_width = bounds[2] - bounds[0]
        if label_width > width * 0.86:
            font = _font(max(20, round(font.size * width * 0.86 / label_width)), bold=True)
        overlay.text(
            (width / 2, height * 0.075),
            label,
            anchor="mm",
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=max(1, width // 360),
            stroke_fill=(5, 14, 24, 220),
        )
    if year is not None:
        year_label = str(year).strip()
        font = _font(max(20, round(width * 0.045)), bold=True)
        overlay.text(
            (width / 2, height * 0.92),
            year_label,
            anchor="mm",
            font=font,
            fill=(242, 210, 111, 255),
            stroke_width=max(1, width // 540),
            stroke_fill=(5, 14, 24, 220),
        )

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    image_formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}
    image_format = image_formats.get(target.suffix.lower())
    if image_format is None:
        raise ValueError("output_path must end in .png, .jpg, or .jpeg.")
    if image_format == "JPEG":
        image.save(target, format=image_format, quality=95)
    else:
        image.save(target, format=image_format)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download-flags",
        action="store_true",
        help="download missing lipis/flag-icons SVGs to assets/flags",
    )
    args = parser.parse_args()
    if not args.download_flags:
        parser.error("Use --download-flags to download local SVG flag assets.")
    downloaded = download_country_flags()
    total = sum(1 for path in FLAGS_DIR.glob("*.svg") if _valid_svg(path.read_bytes()))
    print(f"Downloaded {downloaded} SVG flag(s); {total} valid SVG flag(s) are now available.")


if __name__ == "__main__":
    main()
