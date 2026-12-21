"""Long-form quiz: pick 50 countries over 4 levels and lay out the whole timeline.

Video structure (seconds):  hook 4 | title 3.5 | how-it-works 13 | get-ready 4 |
  4 x [ level card 3.6 | questions x (0.8 fly + 3.0 guess + 2.2 reveal) ] | outro 27
With 15/15/12/8 questions that is ~366 s (6:06); the planner refuses anything under 5 minutes.
"""
from __future__ import annotations

import json
import os
import random
from pathlib import Path

from src.geography.flag_manager import FlagManager
from src.rank.geo import CountryIndex, country_payload

MODES = [
    {"id": "easy", "label": "EASY", "n": 15, "color": "#2ee67a",
     "rule": "The flag is on the map", "tag": "Use the flag AND the location"},
    {"id": "medium", "label": "MEDIUM", "n": 15, "color": "#ffd23a",
     "rule": "No more flags - shape only", "tag": "Guess from the shape and where it sits"},
    {"id": "hard", "label": "HARD", "n": 12, "color": "#ff8a2a",
     "rule": "Smaller, trickier countries", "tag": "No spotlight, wider view"},
    {"id": "impossible", "label": "IMPOSSIBLE", "n": 8, "color": "#ff3b3b",
     "rule": "Tiny countries. Experts only", "tag": "Most people fail here"},
]

# not countries (territories / disputed areas that appear in the difficulty pool)
EXCLUDE = {"ATA", "ATF", "FLK", "GRL", "PRI", "NCL", "ESH"}

HOOK, TITLE, HOWTO, READY = 4.0, 3.5, 13.0, 4.0
MODE_CARD, FLY, FLY_FIRST, GUESS, REVEAL, OUTRO = 3.6, 0.8, 1.3, 3.0, 2.2, 27.0
MIN_SECONDS = 300.0
TEASERS = 5

STATE_FILE = Path("state/long.json")
QUIZ_STATE_FILE = Path("state/long_quiz_state.json")


def counts_from_env() -> dict:
    """LONG_COUNTS="2,2,1,1" shortens the video (demos/tests); default is the real 15/15/12/8."""
    raw = os.environ.get("LONG_COUNTS", "").strip()
    if not raw:
        return {m["id"]: m["n"] for m in MODES}
    nums = [int(x) for x in raw.split(",")]
    return {m["id"]: n for m, n in zip(MODES, nums)}


def load_state(path: Path = STATE_FILE) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"episode": 0, "last_published": None, "history": []}


def save_state(st: dict, path: Path = STATE_FILE):
    path.parent.mkdir(parents=True, exist_ok=True)
    st["history"] = st["history"][-30:]
    path.write_text(json.dumps(st, indent=1), encoding="utf-8")


def _read_quiz_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"used": {}}


def select_countries(pool: dict, index: CountryIndex, counts: dict, state_path: Path = QUIZ_STATE_FILE,
                     rng: random.Random | None = None) -> list[dict]:
    """[{a3, difficulty}] ordered easy -> impossible. Each tier rotates through its whole pool before any
    country repeats. Pure: nothing is saved until remember() is called after a successful upload, so a
    dry run or a failed upload never uses up countries."""
    rng = rng or random.Random()
    state = _read_quiz_state(state_path)
    chosen, taken = [], set()
    for mode in MODES:
        diff, n = mode["id"], counts.get(mode["id"], 0)
        usable = [a for a in pool.get(diff, []) if a in index.by_a3 and a not in EXCLUDE]
        used = [a for a in state["used"].get(diff, []) if a in usable]
        fresh = [a for a in usable if a not in used and a not in taken]
        rng.shuffle(fresh)
        pick = fresh[:n]
        if len(pick) < n:                           # pool nearly used up: top up with the LEAST recently used
            pick += [a for a in used if a not in taken and a not in pick][: n - len(pick)]
        if len(pick) < n:
            raise RuntimeError(f"not enough {diff} countries ({len(pick)} < {n})")
        taken.update(pick)
        chosen += [{"a3": a, "difficulty": diff} for a in pick]
    return chosen


def remember(chosen: list[dict], pool: dict, state_path: Path = QUIZ_STATE_FILE):
    """Mark the countries as used (call after the video was published)."""
    state = _read_quiz_state(state_path)
    for mode in MODES:
        diff = mode["id"]
        picked = [c["a3"] for c in chosen if c["difficulty"] == diff]
        if not picked:
            continue
        # `used` is ordered oldest -> newest (least-recently-used rotation)
        used = [a for a in state["used"].get(diff, []) if a not in picked]
        state["used"][diff] = used + picked
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")


def build_manifest(chosen: list[dict], index: CountryIndex, flags: FlagManager, web=lambda p: p,
                   width: int = 1920, height: int = 1080, fps: int = 24, episode: int = 1) -> dict:
    mode_by_id = {m["id"]: m for m in MODES}
    questions = []
    for i, c in enumerate(chosen):
        cg = index.by_a3[c["a3"]]
        payload = country_payload(cg, flags)
        payload.update({"i": i, "name": cg.name, "continent": cg.continent, "difficulty": c["difficulty"],
                        "flag_path_web": web(payload.get("flag_path"))})
        questions.append(payload)

    segments, t = [], 0.0

    def seg(kind, dur, **kw):
        nonlocal t
        segments.append({"type": kind, "t0": round(t, 3), "t1": round(t + dur, 3), **kw})
        t += dur

    seg("hook", HOOK)
    seg("title", TITLE)
    seg("howto", HOWTO)
    seg("ready", READY)
    modes_out = []
    total_q = len(questions)
    n_so_far = 0
    for m in MODES:
        qs = [q for q in questions if q["difficulty"] == m["id"]]
        if not qs:
            continue
        seg("mode", MODE_CARD, mode=m["id"])
        m_out = {**m, "n": len(qs), "t0": segments[-1]["t0"], "first_q": n_so_far}
        for k, q in enumerate(qs):
            fly = FLY_FIRST if k == 0 else FLY
            q["fly_start"] = round(t, 3)
            q["arrive"] = round(t + fly, 3)
            q["reveal"] = round(t + fly + GUESS, 3)
            q["end"] = round(t + fly + GUESS + REVEAL, 3)
            q["first_in_mode"] = k == 0
            q["number"] = n_so_far + 1
            q["total"] = total_q
            t = q["end"]
            n_so_far += 1
        m_out["t1"] = round(t, 3)
        modes_out.append(m_out)
        segments.append({"type": "questions", "t0": m_out["t0"] + MODE_CARD, "t1": round(t, 3), "mode": m["id"]})
    outro_start = t
    seg("outro", OUTRO)

    hard_ish = [q["i"] for q in questions if q["difficulty"] in ("hard", "impossible")] or [q["i"] for q in questions]
    teasers = random.Random(episode).sample(hard_ish, min(TEASERS, len(hard_ish)))
    duration = round(t, 3)
    return {
        "kind": "long", "episode": episode,
        "video": {"width": width, "height": height, "fps": fps, "duration": duration, "ssaa": 1.0},
        "modes": modes_out, "segments": segments, "questions": questions, "teasers": teasers,
        "outro_start": round(outro_start, 3),
        "timing": {"guess": GUESS, "reveal": REVEAL, "hook": HOOK, "title": TITLE, "howto": HOWTO, "ready": READY,
                   "mode_card": MODE_CARD, "outro": OUTRO},
    }


def check_length(manifest: dict, minimum: float = MIN_SECONDS):
    d = manifest["video"]["duration"]
    if d < minimum:
        raise RuntimeError(f"long video is only {d:.0f}s - needs at least {minimum:.0f}s (use the full 50 questions)")


def format_time(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def chapters(manifest: dict) -> list[tuple[float, str]]:
    ch = [(0.0, "Intro and how it works")]
    for m in manifest["modes"]:
        num = [x["id"] for x in MODES].index(m["id"]) + 1
        ch.append((m["t0"], f"Level {num}: {m['label']} ({m['n']} {'country' if m['n'] == 1 else 'countries'})"))
    ch.append((manifest["outro_start"], "Your score and what's next"))
    return ch
