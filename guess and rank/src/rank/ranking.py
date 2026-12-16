"""Build a "Countries ranked by X" video manifest from an LLM structured output."""
from __future__ import annotations

import datetime as dt
import json
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from src.geography.flag_manager import FlagManager
from src.rank import llm, topics
from src.rank.geo import CountryIndex, country_payload

DEFAULT_TIERS = ["STRONG", "POWERFUL", "MASSIVE", "INSANE", "UNBELIEVABLE", "GODLY"]

# ----------------------------------------------------------------------------
# Structured-output schema
# ----------------------------------------------------------------------------

RANKING_SCHEMA = {
    "type": "object",
    "properties": {
        "topic_id": {"type": "string", "description": "id of the chosen candidate topic, or a new snake_case id"},
        "topic": {"type": "string", "description": "Human topic name, e.g. 'Military Power'"},
        "heading_noun": {"type": "string", "description": "ONE short UPPERCASE word shown after the tier word, e.g. MILITARY"},
        "tier_words": {"type": "array", "items": {"type": "string"}, "minItems": 6, "maxItems": 6,
                       "description": "6 UPPERCASE hype adjectives, weakest tier first, strongest last"},
        "intro_line_1": {"type": "string", "description": "Hook line 1, max 22 chars, e.g. COUNTRIES RANKED BY"},
        "intro_line_2": {"type": "string", "description": "Hook line 2, max 18 chars, e.g. MILITARY POWER"},
        "source": {"type": "string", "description": "Data source + year, max 50 chars"},
        "ranking": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "rank": {"type": "integer", "description": "1 = best/highest"},
                    "country": {"type": "string", "description": "Common English country name"},
                    "iso_a3": {"type": "string", "description": "ISO 3166-1 alpha-3 code"},
                    "stat": {"type": "string", "description": "Short value shown on screen, max 22 chars, e.g. '1.43B people'"},
                    "surprise": {"type": "boolean", "description": "true ONLY if this placement would genuinely shock most viewers (a famous country far lower than expected, or a small/unexpected one very high). At most 2 in the whole list; usually 0-1. Default false."},
                },
                "required": ["rank", "country", "iso_a3", "stat"],
            },
        },
        "youtube_title": {"type": "string", "description": "Catchy title, max 80 chars, no hashtags"},
        "youtube_description": {"type": "string", "description": "2-4 short lines incl. a question for comments"},
        "tags": {"type": "array", "items": {"type": "string"}, "description": "10-15 search tags"},
    },
    "required": ["topic_id", "topic", "heading_noun", "tier_words", "intro_line_1", "intro_line_2",
                 "source", "ranking", "youtube_title", "youtube_description", "tags"],
}


class RankItem(BaseModel):
    rank: int
    country: str
    iso_a3: str = ""
    stat: str = ""
    surprise: bool = False

    @field_validator("stat")
    @classmethod
    def short_stat(cls, v):
        return v.strip()[:26]


class RankingOut(BaseModel):
    topic_id: str
    topic: str
    heading_noun: str
    tier_words: list[str] = Field(default_factory=lambda: list(DEFAULT_TIERS))
    intro_line_1: str = "COUNTRIES RANKED BY"
    intro_line_2: str = ""
    source: str = ""
    ranking: list[RankItem]
    youtube_title: str
    youtube_description: str = ""
    tags: list[str] = Field(default_factory=list)

    @field_validator("tier_words")
    @classmethod
    def six_tiers(cls, v):
        v = [w.strip().upper() for w in v if w and w.strip()][:6]
        return v if len(v) == 6 else list(DEFAULT_TIERS)

    @field_validator("heading_noun")
    @classmethod
    def noun(cls, v):
        return v.strip().upper()[:14] or "POWER"


def build_prompt(count: int, forced: Optional[dict], cands: list[dict], used_ids: list[str]) -> str:
    today = dt.date.today().isoformat()
    if forced:
        topic_block = (f"Topic (fixed): {forced['topic']} - suggested heading noun: {forced.get('noun', '')}"
                       f" - data basis: {forced.get('hint', 'most reputable recent data')}. Use topic_id '{forced['id']}'.")
    else:
        lines = "\n".join(f"- id={c['id']}: {c['topic']} (noun {c['noun']}; data: {c['hint']})" for c in cands)
        topic_block = (
            "Pick the ONE topic below most likely to go viral on YouTube Shorts right now"
            f" (today is {today}; prefer what people currently argue about in comments).\n{lines}\n"
            "You may instead propose a NEW, currently trending, family-friendly country-ranking topic if it is clearly"
            f" more engaging (never one of these recently used ids: {', '.join(used_ids[-12:]) or 'none'})."
            " Never pick hateful, sexual, IQ/race or otherwise offensive comparisons."
        )
    return f"""You write data for a viral YouTube Short: "countries ranked by <topic>".
The video flies around a 3D globe from the lowest rank up to #1, showing each country's flag.

{topic_block}

Rules:
- Return the TOP {count} countries (rank 1 = highest/best). Exactly {count} items, ranks 1..{count}, no ties, no duplicates.
- Base it on the most recent reputable data you know (name it in "source"). Be factually careful; for
  subjective topics (beauty, food) follow well-known polls/indices.
- Only sovereign countries or Taiwan/Kosovo/Palestine. Give a correct ISO alpha-3 code for each.
- "surprise": almost always false. Set true for at most 2 entries whose placement would truly shock viewers
  (it triggers a "huh?!" sound effect), never for #1.
- "stat": a compact on-screen value (e.g. "1.43B people", "$27.7T", "Score 7.74", "PwrIndex 0.0744").
  If there is no meaningful number use a 2-3 word fact. Max 22 characters.
- heading_noun: ONE word that reads naturally after the tier words ("GODLY MILITARY", "HUGE POPULATION",
  "STUNNING BEAUTY"). tier_words: 6 escalating UPPERCASE adjectives that fit the noun, weakest first,
  e.g. STRONG, POWERFUL, MASSIVE, INSANE, UNBELIEVABLE, GODLY.
- intro_line_1/intro_line_2: punchy hook, e.g. "COUNTRIES RANKED BY" / "MILITARY POWER".
- youtube_title: curiosity-driven, max 80 chars, may use 1 emoji, no hashtags.
- youtube_description: 2-4 short lines, mention the source, end with a question that invites comments.
- tags: 10-15 lowercase search tags.
"""


def fetch_ranking(count: int, forced: Optional[dict], used_ids: list[str]) -> RankingOut:
    cands = topics.candidates(used_ids)
    prompt = build_prompt(count + 3, forced, cands, used_ids)  # 3 spare in case some can't be drawn
    raw = llm.structured(prompt, RANKING_SCHEMA)
    return RankingOut.model_validate(raw)


# ----------------------------------------------------------------------------
# Validation against real geometry + timeline
# ----------------------------------------------------------------------------

def tier_of(rank: int, n: int) -> int:
    """Same banding as the reference: 1-3, 4-6, 7-10, then the rest in 3 equal groups."""
    if rank <= 3:
        return 5
    if rank <= 6:
        return 4
    if rank <= 10:
        return 3
    rest = max(1, n - 10)
    pos = (rank - 11) / rest  # 0..1
    return 2 - min(2, int(pos * 3))


def shot_timing(rank: int) -> tuple[float, float]:
    """(travel, hold) seconds per country — top spots get more suspense."""
    if rank == 1:
        return 1.05, 2.6
    if rank <= 3:
        return 0.95, 1.85
    if rank <= 10:
        return 0.8, 1.35
    return 0.72, 1.22


INTRO_TRAVEL = 1.6   # zoom from space onto the first country while the hook is on screen
OUTRO = 2.4


def resolve_items(out: RankingOut, count: int, index: CountryIndex, flags: FlagManager) -> list[dict]:
    seen, items, dropped = set(), [], []
    for it in sorted(out.ranking, key=lambda r: r.rank):
        cg = index.resolve(it.iso_a3, it.country)
        if cg is None or cg.a3 in seen:
            dropped.append(it.country)
            continue
        seen.add(cg.a3)
        payload = country_payload(cg, flags)
        payload.update({"llm_rank": it.rank, "name": it.country.strip() or cg.name, "stat": it.stat,
                        "surprise": bool(it.surprise)})
        items.append(payload)
        if len(items) == count:
            break
    if dropped:
        print(f"[rank] skipped (unresolvable/duplicate): {dropped}")
    if len(items) < min(10, count):
        raise RuntimeError(f"Only {len(items)} usable countries in LLM ranking")
    # contiguous display ranks 1..n (only differs from llm_rank if something was skipped)
    for i, p in enumerate(items):
        p["rank"] = i + 1
    return items


def build_timeline(items_best_first: list[dict]) -> tuple[list[dict], float]:
    n = len(items_best_first)
    order = list(reversed(items_best_first))  # lowest rank first
    t = 0.0
    for k, p in enumerate(order):
        travel, hold = shot_timing(p["rank"])
        if k == 0:
            travel = INTRO_TRAVEL
        p["tier"] = tier_of(p["rank"], n)
        p["travel_start"] = round(t, 3)
        p["arrive"] = round(t + travel, 3)
        p["leave"] = round(t + travel + hold, 3)
        t += travel + hold
    return order, round(t + OUTRO, 3)


def build_rank_manifest(out: RankingOut, count: int, index: CountryIndex, flags: FlagManager,
                        width=1080, height=1920, fps=30) -> dict:
    items = resolve_items(out, count, index, flags)
    order, total = build_timeline(items)
    return {
        "kind": "rank",
        "video": {"width": width, "height": height, "fps": fps, "duration": total},
        "topic": {"id": out.topic_id, "name": out.topic, "noun": out.heading_noun,
                  "tiers": out.tier_words, "intro1": out.intro_line_1.upper(),
                  "intro2": (out.intro_line_2 or out.topic).upper(), "source": out.source},
        "items": order,  # lowest rank first == play order
        "outro_start": order[-1]["leave"],
    }


SAMPLE_MILITARY = {
    "topic_id": "military", "topic": "Military Power", "heading_noun": "MILITARY",
    "tier_words": DEFAULT_TIERS, "intro_line_1": "COUNTRIES RANKED BY", "intro_line_2": "MILITARY POWER",
    "source": "Global Firepower 2025",
    "ranking": [{"rank": i + 1, "country": c, "iso_a3": a3, "stat": s} for i, (c, a3, s) in enumerate([
        ("United States", "USA", "PwrIndex 0.0744"), ("Russia", "RUS", "PwrIndex 0.0788"),
        ("China", "CHN", "PwrIndex 0.0788"), ("India", "IND", "PwrIndex 0.1184"),
        ("South Korea", "KOR", "PwrIndex 0.1656"), ("United Kingdom", "GBR", "PwrIndex 0.1785"),
        ("France", "FRA", "PwrIndex 0.1878"), ("Japan", "JPN", "PwrIndex 0.1839"),
        ("Turkey", "TUR", "PwrIndex 0.1902"), ("Italy", "ITA", "PwrIndex 0.2164"),
        ("Brazil", "BRA", "PwrIndex 0.2415"), ("Pakistan", "PAK", "PwrIndex 0.2513"),
        ("Indonesia", "IDN", "PwrIndex 0.2557"), ("Germany", "DEU", "PwrIndex 0.2601"),
        ("Israel", "ISR", "PwrIndex 0.2661"), ("Iran", "IRN", "PwrIndex 0.3048"),
        ("Spain", "ESP", "PwrIndex 0.3242"), ("Australia", "AUS", "PwrIndex 0.3298"),
        ("Egypt", "EGY", "PwrIndex 0.3427"), ("Ukraine", "UKR", "PwrIndex 0.3755"),
        ("Poland", "POL", "PwrIndex 0.3776"), ("Taiwan", "TWN", "PwrIndex 0.3988"),
        ("Vietnam", "VNM", "PwrIndex 0.4024"), ("Saudi Arabia", "SAU", "PwrIndex 0.4201"),
        ("Thailand", "THA", "PwrIndex 0.4536")])],
    "youtube_title": "Countries Ranked by Military Power 🌍 Who's #1?",
    "youtube_description": "Top 25 militaries in the world.\nSource: Global Firepower 2025\nWhere does your country rank?",
    "tags": ["military power", "strongest countries", "geography", "ranking", "global firepower"],
}


def sample_ranking() -> RankingOut:
    return RankingOut.model_validate(json.loads(json.dumps(SAMPLE_MILITARY)))
