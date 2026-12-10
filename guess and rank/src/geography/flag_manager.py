from __future__ import annotations
from pathlib import Path
from typing import Optional
import requests
from src.utils.logger import get_logger

logger = get_logger(__name__)

FLAGCDN_PNG = "https://flagcdn.com/w1280/{code}.png"
FLAGCDN_PNG_FALLBACK = "https://flagcdn.com/w640/{code}.png"

# Local flag files may come in several formats (the bundled set is SVG).
FLAG_EXTENSIONS = (".png", ".svg", ".webp", ".jpg", ".jpeg")


class FlagManager:
    def __init__(self, assets_dir: str | Path = "assets/flags"):
        self.assets_dir = Path(assets_dir)
        self.assets_dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, iso_a2: str, ext: str = ".png") -> Path:
        return self.assets_dir / f"{iso_a2.lower()}{ext}"

    def find_local(self, iso_a2: str) -> Optional[Path]:
        """Return an existing local flag file, whatever its format/case."""
        code = (iso_a2 or "").lower().strip()
        if not code:
            return None
        for ext in FLAG_EXTENSIONS:
            out = self.path_for(code, ext)
            if out.exists() and out.stat().st_size > 100:
                return out
        # Case-insensitive fallback (matters on case-sensitive filesystems).
        try:
            for p in self.assets_dir.iterdir():
                if not p.is_file():
                    continue
                if p.stem.lower() == code and p.suffix.lower() in FLAG_EXTENSIONS and p.stat().st_size > 100:
                    return p
        except OSError:
            pass
        return None

    def ensure_flag(self, iso_a2: str) -> Optional[Path]:
        code = (iso_a2 or "").lower().strip()
        if len(code) != 2 or not code.isalpha():
            return None

        # Prefer a flag that is already bundled locally (png, svg, ...).
        local = self.find_local(code)
        if local is not None:
            return local

        out = self.path_for(code)
        for url in [FLAGCDN_PNG.format(code=code), FLAGCDN_PNG_FALLBACK.format(code=code)]:
            try:
                r = requests.get(url, timeout=30, headers={"User-Agent": "geoquiz/1.0"})
                if r.status_code == 200 and len(r.content) > 100:
                    out.write_bytes(r.content)
                    logger.info(f"Downloaded flag: {code}")
                    return out
            except Exception as e:
                logger.warning(f"Flag download failed for {code}: {e}")
        return out if out.exists() else None
