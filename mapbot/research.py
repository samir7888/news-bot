"""Grounding: fetch Wikipedia text so the script only uses facts that are actually in the notes."""
import re
import requests

API = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "MapStoriesBot/1.0 (educational shorts; contact: you@example.com)"}


def _get(params):
    r = requests.get(API, params={**params, "format": "json"}, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch(query, limit=2, chars=5000):
    """Returns (notes_text, [(title, url)])"""
    hits = _get({"action": "query", "list": "search", "srsearch": query, "srlimit": limit})["query"]["search"]
    notes, srcs = [], []
    for h in hits[:limit]:
        title = h["title"]
        d = _get({"action": "query", "prop": "extracts", "explaintext": 1, "exchars": chars, "titles": title})
        page = next(iter(d["query"]["pages"].values()))
        txt = re.sub(r"\n{2,}", "\n", page.get("extract", "")).strip()
        if txt:
            notes.append(f"## {title}\n{txt}")
            srcs.append((title, "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")))
    if not notes:
        raise RuntimeError("no Wikipedia notes found for: " + query)
    return "\n\n".join(notes), srcs
