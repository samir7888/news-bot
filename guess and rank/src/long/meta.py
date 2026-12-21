"""Title, description (chapters + answers + how to play), tags for the long quiz."""
from __future__ import annotations

from src.long import plan

TITLES = [
    "Guess the Country Quiz #{ep}: {n} Countries From EASY to IMPOSSIBLE 🌍",
    "Can You Guess {n} Countries? EASY to IMPOSSIBLE Geography Quiz #{ep}",
    "{n} Countries, 3 Seconds Each! Guess the Country Challenge #{ep} 🌍",
    "Geography Quiz #{ep}: Guess All {n} Countries (Easy to Impossible)",
]

TAGS = ["guess the country", "geography quiz", "country quiz", "guess the country quiz", "world map quiz",
        "flag quiz", "geography challenge", "can you guess the country", "countries of the world",
        "geography trivia", "easy to impossible", "map quiz", "quiz for all ages", "world geography",
        "guess the flag", "guess the country by shape", "50 countries quiz"]  # (generic, not count-specific)


def title(episode: int, n: int = 50) -> str:
    t = TITLES[(episode - 1) % len(TITLES)].format(ep=episode, n=n)
    return t if len(t) <= 100 else t[:99]


def description(m: dict) -> str:
    qs = m["questions"]
    by = {md["id"]: [q["name"] for q in qs if q["difficulty"] == md["id"]] for md in m["modes"]}
    chapters = "\n".join(f"{plan.format_time(t)} {name}" for t, name in plan.chapters(m))
    answers = "\n".join(f"{md['label'].title()}: {', '.join(by[md['id']])}" for md in m["modes"])
    counts = ", ".join(f"{md['label'].title()} __/{md['n']}" for md in m["modes"])
    n = len(qs)
    return f"""Can you name all {n} countries? You only get 3 SECONDS for each one! The quiz starts EASY (with the flag) and ends IMPOSSIBLE (tiny countries, shape only). 🌍

HOW IT WORKS
1. A country appears on the globe
2. You get 3 seconds to guess - say it out loud!
3. The answer appears, check yourself
4. EASY shows the flag. From MEDIUM it's the shape only!

CHAPTERS
{chapters}

HOW MANY DID YOU GET? Comment your score: {counts}
Think you can get all {n}? Tell us your best score below 👇

Subscribe for a brand new {n}-country quiz every 3 days - new countries every time!

ANSWERS (spoilers!)
{answers}

#geography #quiz #guessthecountry #countries #worldmap #geographyquiz"""


def tags() -> list[str]:
    return list(TAGS)
