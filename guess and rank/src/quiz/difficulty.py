from __future__ import annotations

DIFFICULTY_COLORS = {
    "easy": (0.20, 0.78, 0.35, 1.0),       # green
    "medium": (0.96, 0.78, 0.10, 1.0),     # yellow
    "hard": (0.96, 0.52, 0.10, 1.0),       # orange
    "impossible": (0.90, 0.18, 0.18, 1.0), # red
}

DIFFICULTY_LABELS = {
    "easy": "EASY",
    "medium": "MEDIUM",
    "hard": "HARD",
    "impossible": "IMPOSSIBLE",
}

def normalize_difficulty(d: str) -> str:
    d = (d or "easy").strip().lower()
    return d if d in DIFFICULTY_COLORS else "easy"

def difficulty_color(d: str) -> tuple[float,float,float,float]:
    return DIFFICULTY_COLORS[normalize_difficulty(d)]

def difficulty_label(d: str) -> str:
    return DIFFICULTY_LABELS[normalize_difficulty(d)]

def auto_difficulty(index: int, total: int) -> str:
    """0-based index."""
    if total <= 4:
        return ["easy","medium","hard","impossible"][min(index,3)]
    # default 10: 3 easy,3 medium,2 hard,2 impossible
    easy_n = max(1, round(total * 0.3))
    med_n = max(1, round(total * 0.3))
    hard_n = max(1, round(total * 0.2))
    # rest impossible
    if index < easy_n: return "easy"
    if index < easy_n + med_n: return "medium"
    if index < easy_n + med_n + hard_n: return "hard"
    return "impossible"
