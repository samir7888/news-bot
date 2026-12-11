"""
Assigns a difficulty tier to every country in the GeoDataFrame based on
population and GDP, then provides random sampling with no repeats across
consecutive runs (tracked via a simple shuffle-state file).
"""
from __future__ import annotations
import os
import json
import random
from pathlib import Path
from typing import Any

import geopandas as gpd

# persisted in state/ (committed by the workflow) so rotation survives CI runs
_STATE_FILE = Path(os.environ.get("QUIZ_STATE_FILE", "state/quiz_state.json"))

# ---------------------------------------------------------------------------
# Difficulty assignment
# ---------------------------------------------------------------------------

# Thresholds are tuned so the 177-country dataset splits roughly:
#   easy       ~25-30  (large, famous)
#   medium     ~45-55  (recognisable)
#   hard       ~50-60  (less familiar)
#   impossible ~40-50  (tiny / obscure)

def _assign_difficulty(pop: float, gdp: float) -> str:
    import math
    # Score blends log-population and log-GDP; range across 177 countries is ~1.8–5.9
    score = math.log10(max(pop, 1)) * 0.6 + math.log10(max(gdp, 1)) * 0.4
    # Thresholds calibrated to give roughly:
    #   easy       ~30  (p80+: large, famous)
    #   medium     ~50  (p55–p80)
    #   hard       ~60  (p30–p55)
    #   impossible ~37  (bottom p30: tiny / obscure)
    if score >= 6.7:
        return "easy"
    if score >= 6.1:
        return "medium"
    if score >= 5.5:
        return "hard"
    return "impossible"


def build_pool(gdf: gpd.GeoDataFrame) -> dict[str, list[str]]:
    """Return {difficulty: [iso_a3, ...]} for all 177 countries."""
    pool: dict[str, list[str]] = {"easy": [], "medium": [], "hard": [], "impossible": []}
    for _, row in gdf.iterrows():
        a3 = str(row.get("ISO_A3", "")).upper().strip()
        if not a3 or a3 in {"-99", "NAN", "NONE", ""}:
            continue
        pop = float(row.get("POP_EST", 0) or 0)
        gdp = float(row.get("GDP_MD", 0) or 0)
        diff = _assign_difficulty(pop, gdp)
        pool[diff].append(a3)
    return pool


# ---------------------------------------------------------------------------
# Shuffle-state: remember which countries were used recently so each run
# picks different ones.  We rotate through the full pool before repeating.
# ---------------------------------------------------------------------------

def _load_state() -> dict[str, Any]:
    if _STATE_FILE.exists():
        try:
            return json.loads(_STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"used": {"easy": [], "medium": [], "hard": [], "impossible": []}}


def _save_state(state: dict[str, Any]) -> None:
    _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    _STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def sample_questions(
    gdf: gpd.GeoDataFrame,
    counts: dict[str, int] | None = None,
) -> list[dict[str, str]]:
    """
    Return a list of {country, difficulty} dicts, freshly sampled each call.

    Default counts: easy=4, medium=3, hard=2, impossible=1
    Countries rotate: once a country is picked it goes to the back of the
    queue and won't appear again until every country in that tier has been
    used at least once.
    """
    if counts is None:
        counts = {"easy": 4, "medium": 3, "hard": 2, "impossible": 1}

    pool  = build_pool(gdf)
    state = _load_state()

    result: list[dict[str, str]] = []

    for diff, n in counts.items():
        available = pool.get(diff, [])
        used      = state["used"].get(diff, [])

        # remove used ones from the front of the queue
        remaining = [c for c in available if c not in used]

        # if we've exhausted the tier, reset and use the full pool
        if len(remaining) < n:
            used = []
            remaining = list(available)

        # shuffle remaining so order differs every run
        random.shuffle(remaining)
        chosen = remaining[:n]

        # append to used list
        used = used + chosen
        # only keep the last len(available) entries so the list doesn't grow forever
        state["used"][diff] = used[-len(available):]

        result.extend({"country": c, "difficulty": diff} for c in chosen)

    _save_state(state)

    # shuffle the final list so difficulties aren't always grouped the same way
    # but keep easy ones earlier (better UX: start accessible, end hard)
    order = {"easy": 0, "medium": 1, "hard": 2, "impossible": 3}
    result.sort(key=lambda q: order[q["difficulty"]])

    return result
