"""Categories for "Famous <things> from each country" Shorts, with least-recently-used rotation.

kind:
  person  - photo -> background removed -> sticker cut-out standing on the country
  object  - landmark / food / logo: same cut-out treatment
  card    - posters, thumbnails, album covers: a rounded card (no cut-out)
"""
from __future__ import annotations

CATEGORIES: list[dict] = [
    {"id": "footballers", "label": "FOOTBALLER", "plural": "Footballers", "kind": "person",
     "hint": "the most famous footballers (current stars and legends), men and women",
     "img": "football player render png"},
    {"id": "actors", "label": "ACTOR", "plural": "Actors & Actresses", "kind": "person",
     "hint": "world-famous film actors and actresses", "img": "actor png"},
    {"id": "singers", "label": "SINGER", "plural": "Singers & Musicians", "kind": "person",
     "hint": "world-famous singers, rappers and bands' frontmen", "img": "singer png"},
    {"id": "richest", "label": "BILLIONAIRE", "plural": "Richest People", "kind": "person",
     "hint": "the richest people (Forbes billionaires) of each country", "img": "billionaire png"},
    {"id": "leaders", "label": "LEADER", "plural": "Famous Leaders", "kind": "person",
     "hint": "the most famous political leaders in history, presidents and prime ministers (any era)",
     "img": "portrait png"},
    {"id": "athletes", "label": "ATHLETE", "plural": "Athletes", "kind": "person",
     "hint": "famous athletes from any sport (cricket, tennis, F1, Olympics, boxing, NBA ...)", "img": "athlete png"},
    {"id": "cricketers", "label": "CRICKETER", "plural": "Cricketers", "kind": "person",
     "hint": "famous cricketers (only cricket-playing countries)", "img": "cricketer png", "min_countries": 8},
    {"id": "youtubers", "label": "YOUTUBER", "plural": "YouTubers", "kind": "person",
     "hint": "the biggest YouTubers/creators of each country", "img": "youtuber png"},
    {"id": "scientists", "label": "GENIUS", "plural": "Scientists & Inventors", "kind": "person",
     "hint": "world-famous scientists, inventors and thinkers (any era)", "img": "portrait png"},
    {"id": "movies", "label": "MOVIE", "plural": "Movies", "kind": "card",
     "hint": "world-famous movies and where they come from (country of production)", "img": "movie poster"},
    {"id": "songs", "label": "SONG", "plural": "Songs & Music Videos", "kind": "card",
     "hint": "the most-watched / most famous songs and music videos by country of the artist",
     "img": "official single cover art"},
    {"id": "landmarks", "label": "PLACE", "plural": "Landmarks", "kind": "object",
     "hint": "the most famous landmarks / places to visit", "img": "landmark png transparent"},
    {"id": "foods", "label": "FOOD", "plural": "Foods", "kind": "object",
     "hint": "the most famous national dishes and foods", "img": "dish png transparent"},
    {"id": "brands", "label": "BRAND", "plural": "Brands", "kind": "object",
     "hint": "world-famous brands/companies and their country of origin", "img": "logo png transparent"},
    {"id": "famous_person", "label": "PERSON", "plural": "Famous People", "kind": "person",
     "hint": "THE most famous person of each country of any field, known worldwide", "img": "portrait png"},
    {"id": "anime", "label": "CHARACTER", "plural": "Cartoon & Anime Characters", "kind": "object",
     "hint": "famous cartoon/anime/game characters and the country that created them", "img": "character png transparent"},
]
BY_ID = {c["id"]: c for c in CATEGORIES}


def pick(used_order: list[str], forced: str | None = None) -> dict:
    """Forced id/label/free text wins; otherwise the least recently used category."""
    if forced:
        f = forced.strip().lower()
        for c in CATEGORIES:
            if f in (c["id"], c["label"].lower(), c["plural"].lower()):
                return c
        # free text: treat as a person-style category
        return {"id": "".join(ch if ch.isalnum() else "_" for ch in f)[:24], "label": forced.strip().upper()[:16],
                "plural": forced.strip().title(), "kind": "person", "hint": forced.strip(), "img": f"{forced} png"}
    order = {cid: i for i, cid in enumerate(used_order)}
    return sorted(CATEGORIES, key=lambda c: (order.get(c["id"], -1), CATEGORIES.index(c)))[0]
