"""Pool of ranking topics that do well as Shorts, plus least-recently-used rotation.

The LLM gets a handful of not-recently-used candidates and picks the one it
thinks is most viral right now (it may also propose a fresh trending one).
"""
from __future__ import annotations

TOPICS: list[dict] = [
    {"id": "military", "topic": "Military Power", "noun": "MILITARY", "hint": "Global Firepower index (latest year)"},
    {"id": "population", "topic": "Population", "noun": "POPULATION", "hint": "UN World Population Prospects, latest estimates"},
    {"id": "beauty", "topic": "Most Beautiful Countries (nature & scenery)", "noun": "BEAUTY", "hint": "popular travel polls / Rough Guides readers' votes"},
    {"id": "gdp", "topic": "Economy (GDP)", "noun": "ECONOMY", "hint": "IMF World Economic Outlook nominal GDP"},
    {"id": "gdp_pc", "topic": "Richest Countries (GDP per capita)", "noun": "WEALTH", "hint": "IMF GDP per capita (PPP)"},
    {"id": "happiness", "topic": "Happiest Countries", "noun": "HAPPINESS", "hint": "World Happiness Report (latest)"},
    {"id": "safety", "topic": "Safest Countries", "noun": "SAFETY", "hint": "Global Peace Index (latest)"},
    {"id": "tourism", "topic": "Most Visited Countries", "noun": "TOURISM", "hint": "UN Tourism international arrivals"},
    {"id": "food", "topic": "Best Food", "noun": "FOOD", "hint": "TasteAtlas best cuisines ranking"},
    {"id": "football", "topic": "Football Strength", "noun": "FOOTBALL", "hint": "FIFA men's world ranking (latest)"},
    {"id": "passport", "topic": "Strongest Passport", "noun": "PASSPORT", "hint": "Henley Passport Index (latest)"},
    {"id": "olympics", "topic": "All-time Olympic Medals", "noun": "OLYMPICS", "hint": "all-time Summer Olympics medal table"},
    {"id": "internet", "topic": "Fastest Internet", "noun": "INTERNET", "hint": "Ookla Speedtest Global Index fixed broadband"},
    {"id": "education", "topic": "Best Education", "noun": "EDUCATION", "hint": "PISA scores / education indices"},
    {"id": "healthcare", "topic": "Best Healthcare", "noun": "HEALTHCARE", "hint": "healthcare system rankings (e.g. Legatum, CEOWORLD)"},
    {"id": "life_exp", "topic": "Life Expectancy", "noun": "LIFESPAN", "hint": "UN / WHO life expectancy at birth"},
    {"id": "coffee", "topic": "Coffee Consumption per Person", "noun": "COFFEE", "hint": "per-capita coffee consumption estimates"},
    {"id": "billionaires", "topic": "Most Billionaires", "noun": "BILLIONAIRES", "hint": "Forbes billionaires list by country"},
    {"id": "oil", "topic": "Oil Reserves", "noun": "OIL", "hint": "proven crude oil reserves (OPEC / EIA)"},
    {"id": "gold", "topic": "Gold Reserves", "noun": "GOLD", "hint": "World Gold Council official gold reserves"},
    {"id": "nuclear", "topic": "Nuclear Power Plants", "noun": "NUCLEAR", "hint": "IAEA operating reactors by country"},
    {"id": "forest", "topic": "Forest Area", "noun": "FORESTS", "hint": "FAO forest area"},
    {"id": "height", "topic": "Tallest People", "noun": "HEIGHT", "hint": "NCD-RisC average adult height"},
    {"id": "chess", "topic": "Chess Strength", "noun": "CHESS", "hint": "FIDE federation ranking (top 10 average)"},
    {"id": "cricket", "topic": "Cricket Strength", "noun": "CRICKET", "hint": "ICC team rankings across formats", "min_count": 10},
    {"id": "innovation", "topic": "Most Innovative Countries", "noun": "INNOVATION", "hint": "WIPO Global Innovation Index"},
    {"id": "navy", "topic": "Naval Power", "noun": "NAVY", "hint": "Global Firepower naval strength / fleet tonnage"},
    {"id": "airforce", "topic": "Air Force Power", "noun": "AIR FORCE", "hint": "Global Firepower total aircraft"},
    {"id": "space", "topic": "Space Power", "noun": "SPACE", "hint": "satellites in orbit / launch capability"},
    {"id": "cost_of_living", "topic": "Most Expensive to Live", "noun": "PRICES", "hint": "Numbeo cost of living index"},
    {"id": "volcanoes", "topic": "Most Volcanoes", "noun": "VOLCANOES", "hint": "Smithsonian Global Volcanism Program"},
    {"id": "languages", "topic": "Most Languages Spoken", "noun": "LANGUAGES", "hint": "Ethnologue living languages by country"},
    {"id": "tea", "topic": "Tea Consumption per Person", "noun": "TEA", "hint": "per-capita tea consumption"},
    {"id": "soft_power", "topic": "Soft Power", "noun": "INFLUENCE", "hint": "Brand Finance Global Soft Power Index"},
    {"id": "manufacturing", "topic": "Manufacturing Power", "noun": "INDUSTRY", "hint": "UN manufacturing value added"},
    {"id": "electric_cars", "topic": "Electric Car Adoption", "noun": "EV", "hint": "IEA EV share of new car sales"},
]


def candidates(used: list[str], k: int = 8) -> list[dict]:
    """Least-recently-used first: never-used topics, then oldest used."""
    order = {tid: i for i, tid in enumerate(used)}  # later index = more recent
    return sorted(TOPICS, key=lambda t: order.get(t["id"], -1))[:k]


def find(topic_id_or_text: str) -> dict | None:
    s = (topic_id_or_text or "").strip().lower()
    for t in TOPICS:
        if s in (t["id"], t["topic"].lower(), t["noun"].lower()):
            return t
    return None
