"""Topic agent for geography/history map stories."""
import json, os, random
from . import llm

STATE = "state/used_topics.json"

TOPICS = [
    ("Why Chile is so long and thin", "Chile geography history"),
    ("Why Russia has 11 time zones", "Time in Russia"),
    ("Why Egypt lives along one thin green strip", "Geography of Egypt Nile"),
    ("Why Bangladesh is almost surrounded by India", "Bangladesh history partition 1947"),
    ("Why Nepal was never colonised", "Nepal Anglo-Nepalese War Sugauli Treaty"),
    ("How Spain's empire spanned the world", "Spanish Empire"),
    ("Why Canada's people live along the US border", "Demographics of Canada"),
    ("Why Italy is shaped like a boot", "Geography of Italy"),
    ("Why Turkey sits on two continents", "Geography of Turkey Bosphorus"),
    ("Why Africa's borders are so straight", "Berlin Conference scramble for Africa"),
    ("Why Mongolia is landlocked between giants", "Mongolia geography history"),
    ("Why Panama is a country and Canal", "History of Panama Canal independence"),
    ("Why Japan has so many earthquakes", "Geography of Japan earthquakes"),
    ("How the Mughal Empire expanded across India", "Mughal Empire"),
    ("How the Maurya Empire united India", "Maurya Empire"),
    ("How the Chola dynasty ruled the seas", "Chola dynasty"),
    ("How the Maratha Empire grew", "Maratha Empire"),
    ("How the Mongol Empire became the largest land empire", "Mongol Empire"),
    ("How the Roman Empire grew and fell", "Roman Empire territorial extent"),
    ("How the Ottoman Empire shrank", "Ottoman Empire decline"),
    ("How the British Empire spread across the globe", "British Empire"),
    ("Why Singapore became so rich", "Singapore history economy"),
    ("Why the Silk Road shaped the world", "Silk Road"),
    ("Why Switzerland stayed neutral", "Swiss neutrality history"),
    ("Why Vatican City is the smallest country", "Vatican City history"),
    ("Why Australia's people live on the coast", "Geography of Australia population"),
    ("Why Greenland is not as big as it looks", "Greenland geography Mercator projection"),
    ("Why Indonesia has thousands of islands", "Geography of Indonesia"),
    ("How the Inca built an empire in the Andes", "Inca Empire"),
    ("Why Brazil speaks Portuguese", "Treaty of Tordesillas Brazil colonisation"),
    ("Why the Netherlands fights the sea", "Geography of the Netherlands polders"),
    ("Why Finland has so many lakes", "Geography of Finland lakes"),
    ("Why Iceland is on fire and ice", "Geology of Iceland"),
    ("Why Afghanistan is called the graveyard of empires", "Afghanistan history empires"),
    ("Why Korea was divided", "Division of Korea 38th parallel"),
    ("Why Vietnam is shaped like an S", "Geography of Vietnam"),
    ("Why Pakistan's Indus valley matters", "Indus Valley Civilisation geography"),
    ("Why Sri Lanka is called the pearl of the Indian Ocean", "Sri Lanka geography history"),
    ("Why Bhutan measures happiness", "Bhutan history geography"),
    ("Why Lake Baikal is so special", "Lake Baikal"),
    ("Why the Sahara keeps growing", "Sahara geography"),
    ("Why Poland's borders keep moving", "Territorial changes of Poland"),
    ("Why Cyprus is split in two", "Cyprus dispute history"),
    ("Why Haiti and the Dominican Republic share an island", "Hispaniola history"),
    ("Why Madagascar is so unique", "Madagascar geography biodiversity"),
    ("Why Kazakhstan is the biggest landlocked country", "Kazakhstan geography"),
    ("Why the Mediterranean shaped civilisation", "Mediterranean Sea history"),
    ("Why the Himalayas formed", "Himalayas formation geology"),
    ("Why Argentina's Patagonia is so empty", "Patagonia geography"),
    ("How the Viking Age spread across Europe", "Viking Age expansion"),
    ("How Alexander the Great built his empire", "Alexander the Great conquests"),
]


def _load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def _save(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(s, open(STATE, "w"), indent=1, ensure_ascii=False)


def pick_topic():
    """Returns (title, wikipedia_search_query)"""
    if os.environ.get("TOPIC"):
        title = os.environ["TOPIC"]
        query = os.environ.get("TOPIC_QUERY")
        if not query:
            pairs = {t: q for t, q in TOPICS}
            query = pairs.get(title, title)
        return title, query
    used = _load().get("used", [])
    pool = [t for t in TOPICS if t[0] not in used]
    if pool:
        return random.choice(pool)
    d = llm.generate_json(
        "Suggest ONE fascinating geography or history question that is best explained with animated maps "
        "(why a country has its shape, how an empire grew or shrank, why borders are where they are). "
        "Avoid current territorial disputes. Do NOT repeat: " + "; ".join(used[-80:]) +
        '\nReturn JSON: {"title": "Why ... / How ...", "wiki": "a Wikipedia search query"}')
    return d["title"], d.get("wiki", d["title"])


def mark_used(title):
    s = _load()
    s["used"] = (s.get("used", []) + [title])[-400:]
    _save(s)
