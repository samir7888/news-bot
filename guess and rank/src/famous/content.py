"""Build a "Famous <things> from each country" Short (series: Part 1, Part 2 ...)."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from src.famous import images as imgs
from src.famous import topics
from src.geography.flag_manager import FlagManager
from src.rank import llm
from src.rank.geo import CountryIndex, country_payload

STATE_FILE = Path("state/famous.json")

SCHEMA = {
    "type": "object",
    "properties": {
        "countries": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "country": {"type": "string", "description": "Country name shown on screen. For the UK use the nation: England, Scotland or Wales (iso_a3 stays GBR)"},
                    "iso_a3": {"type": "string", "description": "ISO 3166-1 alpha-3 code"},
                    "items": {
                        "type": "array", "minItems": 1, "maxItems": 3,
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "description": "Name shown on screen, max 22 chars"},
                                "wikipedia_title": {"type": "string", "description": "Exact English Wikipedia article title"},
                                "search_query": {"type": "string",
                                                 "description": "Image-search query that finds a clear picture of exactly this (add club/team/film/year to disambiguate)"},
                            },
                            "required": ["name", "wikipedia_title", "search_query"],
                        },
                    },
                },
                "required": ["country", "iso_a3", "items"],
            },
        },
        "youtube_title": {"type": "string", "description": "Catchy title, max 80 chars, no hashtags"},
        "youtube_description": {"type": "string", "description": "2-3 short lines ending with a question for comments"},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["countries", "youtube_title", "youtube_description", "tags"],
}


class Item(BaseModel):
    name: str
    wikipedia_title: str = ""
    search_query: str = ""

    @field_validator("name")
    @classmethod
    def short(cls, v):
        return v.strip()[:26]


class CountryOut(BaseModel):
    country: str
    iso_a3: str = ""
    items: list[Item] = Field(min_length=1)


class FamousOut(BaseModel):
    countries: list[CountryOut]
    youtube_title: str
    youtube_description: str = ""
    tags: list[str] = Field(default_factory=list)


# ----------------------------------------------------------------------------- series memory
def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"order": [], "parts": {}, "used": {}}


def save_state(st: dict):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    st["order"] = st["order"][-30:]
    for k in st["used"]:
        st["used"][k] = st["used"][k][-120:]
    STATE_FILE.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")


def build_prompt(cat: dict, n_countries: int, used: list[str], part: int) -> str:
    return f"""You write the data for a viral YouTube Short in the series "Famous {cat['plural']} from each country"
(this is Part {part}). The video flies over a satellite map; on each country the famous {cat['label'].lower()}s
of that country pop out of it, with their names. Viewers love recognising their own country's stars
and arguing about who is missing in the comments.

Category: {cat['plural']} - {cat['hint']}.

Rules:
- Return exactly {n_countries} different countries, 1-3 items each (use 2-3 for the big, famous ones).
- Variety: mix continents; include some surprising countries. Start with a few smaller names and
  end with the most iconic countries (the finale: e.g. 2-3 mega-famous items each).
- Every item must be genuinely world-famous and correctly assigned to that country (nationality/origin).
  Never invent anything. Use each item's exact English Wikipedia title.
- NEVER repeat anything from this "already used" list (previous parts): {', '.join(used[-80:]) or 'none yet'}.
- name: how it appears on screen (e.g. "Kylian Mbappe", "Taj Mahal"), max 22 characters.
- search_query: a precise image-search query (add team/film/year so we get the right picture).
- youtube_title: curiosity/pride driven, max 80 chars, include "Part {part}", may use 1 emoji, no hashtags.
- youtube_description: 2-3 short lines, end with a question that makes viewers comment their country.
- tags: 10-15 lowercase tags."""


def fetch(cat: dict, n_countries: int, st: dict) -> FamousOut:
    part = st["parts"].get(cat["id"], 0) + 1
    used = st["used"].get(cat["id"], [])
    raw = llm.structured(build_prompt(cat, n_countries + 3, used, part), SCHEMA, temperature=0.7)
    return FamousOut.model_validate(raw)


SAMPLE = [("France", "FRA", ["Kylian Mbappe"]), ("England", "GBR", ["Harry Kane", "Jude Bellingham"]),
          ("Colombia", "COL", ["Luis Diaz", "James Rodriguez"]), ("Mexico", "MEX", ["Hirving Lozano"]),
          ("Japan", "JPN", ["Takefusa Kubo"]), ("Brazil", "BRA", ["Neymar", "Ronaldinho", "Vinicius Junior"]),
          ("Uruguay", "URY", ["Federico Valverde"]), ("Morocco", "MAR", ["Achraf Hakimi"]),
          ("Belgium", "BEL", ["Kevin De Bruyne"]), ("Indonesia", "IDN", ["Jay Idzes"]),
          ("Argentina", "ARG", ["Lionel Messi", "Julian Alvarez", "Emiliano Martinez"]),
          ("Portugal", "PRT", ["Cristiano Ronaldo"])]


def sample() -> FamousOut:
    """Offline sample for tests / --sample (footballers)."""
    return FamousOut(
        countries=[CountryOut(country=c, iso_a3=a, items=[Item(name=n, wikipedia_title=n, search_query=n + " footballer")
                                                          for n in names]) for c, a, names in SAMPLE],
        youtube_title="Famous Footballers From Each Country", tags=["football", "footballers", "world cup"])


# ----------------------------------------------------------------------------- timeline
INTRO_TRAVEL = 1.25
OUTRO = 1.7


def shot_timing(n_items: int, last: bool) -> tuple[float, float]:
    travel = 0.62
    hold = 0.95 + 0.17 * (n_items - 1)
    if last:
        hold += 0.5
    return travel, hold


def build_manifest(out: FamousOut, cat: dict, part: int, n_countries: int, index: CountryIndex,
                   flags: FlagManager, img_dir: Path, web, width=1080, height=1920, fps=30) -> dict:
    countries, seen = [], set()
    for c in out.countries:
        cg = index.resolve(c.iso_a3, c.country)
        if cg is None or cg.a3 in seen:
            print(f"[famous] skip country {c.country!r} (unknown/duplicate)")
            continue
        people = []
        for it in c.items[:3]:
            p = imgs.get_cutout(it.model_dump(), cat, img_dir)
            if p is not None:
                people.append({"name": it.name, "img": web(p)})
        if not people:
            print(f"[famous] skip {c.country}: no usable photo")
            continue
        seen.add(cg.a3)
        payload = country_payload(cg, flags)
        payload["name"] = c.country.strip()
        payload["people"] = people
        countries.append(payload)
        if len(countries) == n_countries:
            break
    if len(countries) < min(6, n_countries):
        raise RuntimeError(f"only {len(countries)} countries with photos - not enough for a video")
    t = 0.0
    for k, p in enumerate(countries):
        travel, hold = shot_timing(len(p["people"]), k == len(countries) - 1)
        if k == 0:
            travel = INTRO_TRAVEL
        p["travel_start"], p["arrive"], p["leave"] = round(t, 3), round(t + travel, 3), round(t + travel + hold, 3)
        t += travel + hold
    return {
        "kind": "famous",
        "video": {"width": width, "height": height, "fps": fps, "duration": round(t + OUTRO, 3)},
        "topic": {"id": cat["id"], "label": cat["label"], "plural": cat["plural"], "part": part,
                  "kind": cat["kind"]},
        "items": countries,
        "outro_start": round(t, 3),
    }


def title_for(out: FamousOut, cat: dict, part: int) -> str:
    t = out.youtube_title.strip() or f"Famous {cat['plural']} From Each Country - Part {part}"
    if f"part {part}" not in t.lower():
        t = f"{t} (Part {part})" if len(t) < 70 else t
    if "#shorts" not in t.lower() and len(t) < 90:
        t += " #shorts"
    return t
