"""Decides whether a new long quiz is due (stdlib only, so the workflow can run it BEFORE installing anything).

    python3 tools/long_due.py --state state/long.json --min-hours 60 [--force]

Writes `due=true|false` to $GITHUB_OUTPUT (and prints the reason). The workflow runs every day; this keeps the
real cadence at one video every 3 days: a run at 07:30 UTC is due when the last video is >= 60 h old
(day 1 +22 h no, day 2 +46 h no, day 3 +70 h yes -> publishes ~72 h after the previous one).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path


def evaluate(state: dict, now: dt.datetime, min_hours: float, force: bool = False) -> tuple[bool, str]:
    if force:
        return True, "forced"
    last = state.get("last_published")
    if not last:
        return True, "no long video published yet"
    when = dt.datetime.fromisoformat(last)
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    hours = (now - when).total_seconds() / 3600
    if hours >= min_hours:
        return True, f"last video was {hours:.1f} h ago (>= {min_hours:g} h)"
    return False, f"last video was only {hours:.1f} h ago (< {min_hours:g} h): skipping today"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="state/long.json")
    ap.add_argument("--min-hours", type=float, default=60)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    p = Path(a.state)
    state = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    due, why = evaluate(state, dt.datetime.now(dt.timezone.utc), a.min_hours, a.force)
    print(f"[long-due] {'DUE' if due else 'not due'}: {why}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"due={'true' if due else 'false'}\n")


if __name__ == "__main__":
    main()
