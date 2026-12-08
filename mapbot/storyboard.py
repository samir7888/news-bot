"""Script agent: Gemini writes narration + a visual intent for every scene.

Every narration line declares what kind of visual explains it.  The validator
then (a) checks the intent fits the sentence, (b) grounds charts in World Bank
data or the research notes, (c) enforces the puppet-character rules, and
(d) guarantees camera variety.  Everything is grounded in Wikipedia notes.
"""
import math
import re
from . import llm, worldbank as wb
from .geo.data import Geo
from .geo import places
from .anim.characters import normalize
from .anim.actions import ACTIONS
from .anim.characters import EMOTIONS
from .anim.world import TYPES, MOODS, EFFECTS, OBJECTS
from .anim.engine import CAMERAS

TRANS = ["fade", "fadeblack", "fadewhite", "wipeleft", "wiperight", "slideleft", "slideright", "slideup",
         "slidedown", "circleopen", "dissolve"]
STYLES = ["modern", "dark", "parchment"]
LABEL_STYLES = ["pill", "tag", "small", "title", "number"]
CAMERA_MOVES = ["drift", "push_in", "pull_out", "travel_west", "travel_east", "travel_north", "travel_south"]
CHART_TYPES = ["bar", "line", "donut", "counter", "ranking"]
INTENTS = ["map_story", "chart", "timeline", "merge_split", "flag_compare", "size_compare", "zoom_in", "story"]
MAX_STORY_SCENES = 2

# Lazily created, shared geometry engine. Tests replace this with a stub.
_geo = None

MERGE_RE = re.compile(r"\b(merg\w*|join\w*|unif\w*|federat\w*|independen\w*|separat\w*|split\w*|broke away|became part|handed over|expelled|withdr\w*)\b", re.I)
RANK_RE = re.compile(r"\b(top|rank\w*|highest|lowest|least|most|richest|poorest|best|worst|number one|#1)\b", re.I)
ECON_RE = re.compile(r"\b(gdp|grew|growth|econom\w*|income|trade|export\w*|import\w*|population|per capita|wealth\w*|corrupt\w*|open|competitive|business|manufactur\w*|industr\w*)\b", re.I)
SHARE_RE = re.compile(r"\b(share|percent|per cent|proportion|third|quarter|half|majority|%)\b", re.I)
TIME_RE = re.compile(r"\b(gdp|population|trade|exports?|imports?|income|growth|doubled|tripled|since|from 19|by 20|over time)\b", re.I)
SIZE_RE = re.compile(r"\b(size|small|large|big|tiny|compared|comparison|as big as|fits|times the)\b", re.I)
FLAG_RE = re.compile(r"\b(flag|organi[sz]ation|headquarters|company|holdings|sovereign fund|apec|asean|united nations|opec|temasek)\b", re.I)
STORY_EVENT_RE = re.compile(r"\b(sign\w*|treaty|battle|war|invad\w*|surrend\w*|sail\w*|voyage|landed|found\w*|speech|declar\w*|defeat\w*|attack\w*|revolt|uprising|coronation|assassinat\w*|negotiat\w*|crowned|elected)\b", re.I)
TIMELINE_RE = re.compile(r"\b(1[5-9]\d\d|20\d\d|centur\w*|timeline|history|sequence)\b", re.I)
STORY_BANNED = re.compile(r"\b(percent|%|gdp|rank\w*|richest|poorest|least|most|econom\w*|income|holdings?|portfolio|shares?|company|organi[sz]ation|headquarters|industr\w*|manufactur\w*|corrupt\w*|openness|competitiv\w*)\b", re.I)
PLACE_WORDS = ("Singapore", "Malaysia", "Indonesia", "China", "India", "Britain", "Japan", "United States",
               "Netherlands", "Portugal", "Thailand", "Vietnam", "Philippines", "Brunei", "Korea", "Taiwan")

STORY_BG = [
    (re.compile(r"treaty|sign\w*|negotiat\w*|speech|coronation|elected|declar\w*", re.I), "palace"),
    (re.compile(r"battle|war|invad\w*|surrend\w*|defeat\w*|attack\w*|revolt|uprising|assassinat\w*|crowned", re.I), "battlefield"),
    (re.compile(r"sail\w*|voyage|ship|landed|port|harbour|harbor|sea", re.I), "ocean"),
    (re.compile(r"found\w*|built|construct\w*|opened|elected", re.I), "city"),
]

PROMPT = """You are the writer-director of a YouTube Shorts channel that explains geography and history with animated maps. A rendering engine draws everything from your JSON using ONLY the options below.

TOPIC: {topic}

RESEARCH NOTES (your ONLY source of facts; every number, date and claim must come from these notes unless a chart explicitly requests the World Bank; if the notes do not say it, leave it out):
{notes}

Create a 60-75 second Short of 11 to 14 scenes.

NARRATION (English): 160-200 words in total, 10-18 words per scene, fast and conversational, short sentences, a confident storyteller voice.
- Scene 1 is the HOOK: a surprising question or claim of at most 12 words (never start with a greeting).
- Build curiosity step by step, include a twist in the last third, finish by answering the hook, and end with a very short line (max 8 words) inviting viewers to follow for more maps.
- Stay neutral on territorial disputes and politics; describe, do not take sides. No insults or stereotypes. Avoid certainty beyond the notes ("historians estimate", "according to...").

VISUAL INTENT (REQUIRED on every scene; one of: %INTENTS%):
- "map_story": a place-based beat. Use a map, a camera move and a few labels/arrows.
- "chart": rankings, top/lowest/highest, GDP, growth, population, trade over time, shares/proportions. Give a real chart (see below).
- "timeline": a history sequence with dated events. Give 4-7 year ticks.
- "merge_split": countries merging, joining, splitting, becoming independent or leaving. Colour the regions, animate borders/flags, add the year badge.
- "flag_compare": a named country or organisation that should be introduced with a flag chip and a zoom to its location. Use for "X is a country/organisation", headquarters, membership.
- "size_compare": "X is small/large compared to Y". Place the country's true-scale shape over a well-known city or country.
- "zoom_in": push the camera from world -> region -> country -> city to inspect one named place.
- "story": a concrete person or event only (treaty signing, battle, voyage, founding, surrender). Never for statistics, rankings, ideologies, economies or organisations.
- Keep at least four different intents across the video. Every narration line must have the intent that actually explains it.

RULE A - PUPPET CHARACTERS (strict):
- Puppets may appear in at most 2 scenes in the whole video (MAX_STORY_SCENES = %MAXSTORY%).
- Only for a concrete person or event: a treaty signing, a battle, a voyage, a founding, a surrender, a speech. Never for statistics, rankings, corruption, economies, organisations, holdings, GDP, shares or "how rich" explanations.
- The background must match the event: treaty/palace, battle/battlefield, voyage/ocean or harbour, founding/period city. Never put a puppet on a generic modern street for a historical or statistical line.
- Add "story_event" (short concrete phrase, e.g. "1965 independence ceremony") and "story_people" (names from the notes, may be empty). If you cannot name a concrete event from the notes, do not use a story scene.

SCENE KINDS
1. "globe": spinning 3D globe, scene 1 only. Fields: "globe": {"from_lon","lon","lat"}, "highlight": [{"country","color"}], "visual_intent": "zoom_in". Do not add a scene title; map and globe title overlays are omitted.
2. "map": flat animated map. Most beats. Add "camera_move": one of %CAMERA_MOVES%; never "hold"; use "view_end" for a destination.
3. "story": 1-2 puppet actors on a painted event background. Fields: "bg": {"type": one of %TYPES%, "time": dawn|day|dusk|night, "mood": one of %MOODS%}, "actors": 1-2 of {"id","x","facing","action","emotion"}, "objects": up to 4 of {"type": one of %OBJECTS%, "start": seconds}. Object size and placement are fixed by the scene composition; never provide object coordinates or scale. Include only props that clearly fit the event, and leave the list empty when an appropriate composition is not available. Signing needs table+scroll+quill+candle+inkwell; coronation needs crown_box+candles; voyage needs map_scroll+compass. Use action "sign" for signing/writing, "present" for speeches, "kneel" for coronations.
4. "chart": a full-screen verified chart. Fields: "chart": {"type": one of %CHART_TYPES%, "title": max 7 words, "unit": "US$"|"%"|"people"|"years", "data": [{"label","value","flag","color"}], "start": seconds, "source": "World Bank, YEAR"|"Research notes, YEAR", "indicator": optional World Bank code/name, "iso": optional ISO3, "year_from": optional, "year_to": optional}.
   - If you set "indicator" and "iso", the renderer fetches the REAL World Bank series and replaces the values. Set every value to 0 - do NOT invent numbers.
   - For a ranking of countries, set "indicator" and give each data item a "flag" ISO3 code; values are replaced with real latest values.
   - Without World Bank, every value must appear in the research notes. Never estimate or invent a number.
   - Use "line" for change over time, "bar" for a few categories, "ranking" for top/lowest, "donut" only when the notes give shares that sum to about 100, "counter" for one headline number.
   - Add a short source line with a year. If you cannot ground the numbers, use a map instead.
5. "timeline": "timeline": {"title","events": [{"year","label"}], "source"}. 4-7 events, all years from the notes; the strip fills as time advances.
6. "merge_split": "merge_split": {"regions": [country, country], "mode": "merge"|"split", "year", "label", "start", optional "cue"}. Use for mergers, independence, joining/leaving.
7. "flag_compare": "flag_compare": {"title","items": [{"label","flag": ISO3, "value": optional}], "layout": "row"|"vs"}.
8. "size_compare": "size_compare": {"country": name, "at": country or city, "rotate": degrees, "label", optional "start" and "cue"}. Add the true-scale shape over a well-known place.

PERSON PORTRAITS: On a non-story scene, add "portrait": {"name": exact public-figure name spoken in the narration, "cue": exact spoken name} when a notable historical or public figure is mentioned and a portrait helps explain the beat. Use only a person named in the research notes; do not infer a person from a pronoun or organization. Puppets already depict people in story scenes.

MAP SCENE FIELDS (all optional except view; every timed element has "start" = seconds after the scene begins, 0-5. You may instead add "cue" with an exact spoken word or short phrase from that scene's narration; the renderer will time the reveal to the TTS word boundary. Add "camera_cue" to begin a camera move on an exact spoken word or phrase. Prefer cues for important reveals and camera moves.):
- "style": modern (default) | dark (modern politics/conflict) | parchment (anything before 1800; add "year").
- "view": ONE of {"fit": [country names], "margin": 1.3-2.0} | {"fit_points": [place, place], "margin": 1.5} | {"center": place, "span": degrees of latitude visible: world 140, continent 80-120, region 25-60, country 8-22, city 1-4}. Add "view_end" to move toward a destination.
- CAMERA TRAVEL RULE: whenever the narration moves from one country (or region) to another, you MUST set "view_end" to the destination so the camera visibly travels there. Set "view" to the origin and "view_end" to the destination. Use "camera_move": "push_in" when zooming into a city, "pull_out" when zooming back to a wider area, "travel_east"/"travel_west"/"travel_north"/"travel_south" only when no "view_end" is provided. Prefer "view_end" over "camera_move" whenever the destination differs from the origin.
- "highlight": [{"country","color","start","reveal":"fade"|"wipe_ns"}]. Country highlights use their local SVG flags when available; color remains as the outline and fallback. Colors #E53935 red, #1E5BC6 blue, #2E9E5B green, #F28C28 orange, #8E44AD purple, #F4C430 yellow.
- "labels": [{"text": max 5 words, "at": place, "style": pill|tag|small|title|number, "flag": optional country name or ISO code, "flag_only": optional boolean, "start": s}] (max 6). Text is auto-fitted and never clipped; keep it short.
- "arrows": [{"from","to","color","start","curve","flag": optional ISO code for a moving flag marker,"value": optional trade volume}] (max 5). Width grows with "value". Use an arrow only for movement or direction stated in the narration.
- "measure": [{"from","to","start"}] - engine computes the exact distance.
- "compare": {"country","at","rotate","start","cue": optional spoken phrase} for true-scale shapes.
- "features": any of andes, himalayas, alps, rockies, urals, caucasus, atlas, appalachians, pyrenees, carpathians, great dividing range, nile, amazon, ganges, indus, danube, mississippi, yangtze, congo, niger, mekong, volga, rhine, euphrates, tigris, colorado river, yellow river, amazon rainforest, congo rainforest, silk road. Include every named river, mountain range, or forest from the narration that is in this list. Rivers and ranges are drawn as geographic lines; forests as geographic areas. Do not invent a feature location or a direction not grounded in the script.
- "routes": [{"points":[place,place,...],"color","start","icon":"ship"|"plane","value": optional}] animated trade/voyage route with a moving ship or plane.
- "pulses": [place,...] pulsing city/event dots.
- "stat": {"value":"4,270 km","label":"max 4 words","sub":"optional short line","start":s,"pos":"top"|"bottom"} (2-4 per video).
- "year": "1541" badge (small top-left pill). Do not set a scene-level "title" for map or globe scenes; use concise map labels instead.
- "transition": entering this scene: one of %TRANS%.
A "place" is a country name, a city from this list, or [lat, lon]: %CITIES%.

TEXT RULES: every title/label/card is auto-fitted inside 6% side margins and wrapped to at most 2 lines. Minimum label 38 px and sub-line 30 px. Never write text that needs truncation. Fact card = a big number + a label of at most 4 words. Do not put a card where the captions sit (bottom of the frame).

CAMERA: every map scene must move (zoom, pan, or push). Never use the same view for more than 2 consecutive scenes. Use multi-level zooms world -> region -> country -> city. For tiny places such as Singapore use a city-level span (1-4 degrees) so the coastline is visible. When the narration is about a single country, use {"fit": ["CountryName"], "margin": 1.4} so that country fills the frame; never show a world-level view when talking about one country. When zooming into a city, use {"center": "city name", "span": 2-4} and set "view_end" to push in further so the city area is visible. For cross-country travel (e.g. from France to Russia), set "view" to the origin and "view_end" to the destination using {"fit": ["DestinationCountry"]} so the camera smoothly pans there.

CHARACTERS (only for valid story scenes, keep to at most 4): "characters" maps a name to a puppet spec with fields look (modern|traditional), gender (male|female), head (human), skin/hair/outfit/outfit2 (hex), crown (helmet|feathers|turban|kirita|jata|hair_bun|none), upper (bare|tunic|armor), lower (dhoti|skirt|pants|none), build (slim|normal|heavy), prop (none|sword|spear|musket|flag|bow|axe|shield|mace), extras (beard|moustache|tilak).

OUTPUT: JSON only with keys "title" (max 70 chars, curiosity-driven, may include one emoji), "thumb_text" (2-4 ALL CAPS words), "description" (2-3 sentences), "sources" (list of article names from the notes), "tags" (8-10 tags), "characters" (object, may be empty), "scenes" (list; each has "visual_intent" and "narration", plus the fields above)."""


CHART_DEFAULTS = ["#F4C430", "#4A90E2", "#2E9E5B", "#F28C28", "#8E44AD", "#E53935"]


def _prompt(topic, notes):
    return (PROMPT.replace("{topic}", topic).replace("{notes}", notes[:9000])
            .replace("%TYPES%", "|".join(TYPES)).replace("%MOODS%", "|".join(MOODS))
            .replace("%ACTIONS%", "|".join(ACTIONS)).replace("%EMOTIONS%", "|".join(EMOTIONS))
            .replace("%EFFECTS%", "|".join(EFFECTS)).replace("%CAMERAS%", "|".join(CAMERAS))
            .replace("%TRANS%", "|".join(TRANS)).replace("%CAMERA_MOVES%", "|".join(CAMERA_MOVES))
            .replace("%OBJECTS%", "|".join(OBJECTS)).replace("%CHART_TYPES%", "|".join(CHART_TYPES))
            .replace("%INTENTS%", "|".join(INTENTS)).replace("%MAXSTORY%", str(MAX_STORY_SCENES))
            .replace("%CITIES%", ", ".join(sorted(places.CITIES))))


def _clean_text(s):
    s = re.sub(r"[*_#`\[\]{}]", "", str(s))
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", s).strip()


def _cue(item):
    cue = _clean_text(item.get("cue", ""))[:64]
    return {"cue": cue} if cue else {}


def _num(v, d, lo, hi):
    try:
        return max(lo, min(hi, float(v)))
    except Exception:
        return d


def _view(g, v):
    if not isinstance(v, dict):
        return None
    if v.get("fit"):
        names = [c.name for c in (g.find(n) for n in v["fit"]) if c]
        if names:
            return {"fit": names, "margin": _num(v.get("margin"), 1.45, 1.1, 3.0)}
    if v.get("fit_points"):
        pts = [q for q in v["fit_points"] if places.resolve(g, q)]
        if len(pts) >= 1:
            return {"fit_points": pts, "margin": _num(v.get("margin"), 1.6, 1.1, 3.0)}
    if v.get("center") is not None and places.resolve(g, v["center"]):
        return {"center": v["center"], "span": _num(v.get("span"), 40, 1.0, 150)}
    return None


# --------------------------------------------------------------------------- intent
def _infer_intent(narration, s):
    n = narration or ""
    if MERGE_RE.search(n):
        return "merge_split"
    if SIZE_RE.search(n) and re.search(r"compared|than|as big|fits|over|size", n, re.I):
        return "size_compare"
    if SHARE_RE.search(n) and not re.search(r"percent of the world", n, re.I):
        return "chart"
    if RANK_RE.search(n) and ECON_RE.search(n):
        return "chart"
    if TIME_RE.search(n) and ECON_RE.search(n):
        return "chart"
    if FLAG_RE.search(n):
        return "flag_compare"
    if STORY_EVENT_RE.search(n) and not STORY_BANNED.search(n):
        return "story"
    if TIMELINE_RE.search(n) and len(re.findall(r"\b(1[5-9]\d\d|20\d\d)\b", n)) >= 1:
        return "timeline"
    if re.search(r"\b(city|capital|downtown|port|harbour|harbor|coast|street)\b", n, re.I):
        return "zoom_in"
    return "map_story"


def _event_bg(event):
    for rx, bg in STORY_BG:
        if rx.search(event or ""):
            return bg
    return None


def _story_valid(g, s, narration):
    event = _clean_text(s.get("story_event", ""))
    if not event or len(event.split()) < 2:
        return False, None, None
    if not STORY_EVENT_RE.search(event):
        return False, None, None
    if STORY_BANNED.search(narration or ""):
        return False, None, None
    people = [_clean_text(x) for x in (s.get("story_people") or []) if _clean_text(x)]
    bg = _event_bg(event) or _event_bg(narration) or "palace"
    return True, bg, people


# --------------------------------------------------------------------------- numbers
def _note_numbers(notes):
    out = []
    for m in re.finditer(r"(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<suf>billion|million|trillion|bn|mn|%)?", notes or "", re.I):
        try:
            v = float(m.group("num").replace(",", ""))
        except Exception:
            continue
        out.append(v)
        out.append(v / 100.0)
        suf = (m.group("suf") or "").lower()
        mult = {"billion": 1e9, "bn": 1e9, "million": 1e6, "mn": 1e6, "trillion": 1e12}.get(suf)
        if mult:
            out.append(v * mult)
    return out


def _latest_year(text):
    years = [int(y) for y in re.findall(r"\b(1[5-9]\d\d|20\d\d)\b", text or "")]
    return max(years) if years else None


def _data_item(d, idx):
    label = _clean_text(d.get("label", ""))[:24]
    try:
        value = float(d.get("value", 0))
    except Exception:
        value = 0.0
    iso = str(d.get("flag", "") or "").upper()
    return {"label": label, "value": value, "flag": iso if re.fullmatch(r"[A-Z]{3}", iso) else "",
            "color": d.get("color") or CHART_DEFAULTS[idx % len(CHART_DEFAULTS)]}


def _wb_replace(chart, g):
    """Replace model numbers with real World Bank values. Returns chart or None."""
    ind = wb.normalize_indicator(chart.get("indicator"))
    if not ind:
        return None
    ctype = chart["type"]
    y_to = int(_num(chart.get("year_to"), 0, 1960, 2100)) or None
    y_from = int(_num(chart.get("year_from"), 1960, 1960, 2100))
    iso = str(chart.get("iso", "") or "").upper()
    items = chart.get("data") or []
    source_year = None

    if ctype in ("line", "bar") and re.fullmatch(r"[A-Z]{3}", iso):
        rows = wb.series(ind, iso, start=y_from, end=y_to or 2100)
        if len(rows) >= 2:
            if len(rows) > 9:
                idx = [round(i * (len(rows) - 1) / 8) for i in range(9)]
                rows = [rows[i] for i in sorted(set(idx))]
            chart["data"] = [{"label": str(y), "value": float(v), "flag": "", "color": CHART_DEFAULTS[i % len(CHART_DEFAULTS)]}
                             for i, (y, v) in enumerate(rows)]
            source_year = rows[-1][0]
            chart["source"] = f"World Bank, {source_year}"
            return chart
        return None

    if ctype in ("ranking", "donut") or (ctype == "bar" and items):
        out = []
        for i, d in enumerate(items):
            i_iso = str(d.get("flag", "") or iso).upper()
            if not re.fullmatch(r"[A-Z]{3}", i_iso):
                return None
            y, v = wb.latest(ind, i_iso, y_to)
            if y is None:
                return None
            out.append({**_data_item(d, i), "value": float(v), "flag": i_iso})
            source_year = max(source_year or 0, int(y))
        if len(out) >= 2 or (ctype == "counter" and out):
            chart["data"] = out
            chart["source"] = f"World Bank, {source_year}"
            return chart
        return None

    if ctype == "counter" and re.fullmatch(r"[A-Z]{3}", iso):
        y, v = wb.latest(ind, iso, y_to)
        if y is None:
            return None
        d = items[0] if items else {}
        chart["data"] = [{**_data_item(d, 0), "value": float(v)}]
        chart["source"] = f"World Bank, {y}"
        return chart
    return None


def _validate_chart(g, raw, notes, narration):
    if not isinstance(raw, dict):
        return None
    ctype = raw.get("type") if raw.get("type") in CHART_TYPES else "bar"
    title = _clean_text(raw.get("title", ""))
    if not title:
        return None
    unit = _clean_text(raw.get("unit", ""))[:28]
    data = [_data_item(d, i) for i, d in enumerate(raw.get("data") or []) if isinstance(d, dict)]
    chart = {"type": ctype, "title": title[:70], "unit": unit, "data": data,
             "start": _num(raw.get("start"), 0.4, 0, 6), "source": _clean_text(raw.get("source", ""))[:60],
             "indicator": raw.get("indicator"), "iso": raw.get("iso"),
             "year_from": raw.get("year_from"), "year_to": raw.get("year_to")}

    if chart.get("indicator") and (chart.get("iso") or any(d.get("flag") for d in data)):
        replaced = _wb_replace(chart, g)
        if not replaced:
            return None
        chart = replaced
        if not chart.get("unit"):
            chart["unit"] = wb.unit_for(chart.get("indicator"))
    else:
        nums = _note_numbers(notes)
        verified = []
        for d in data:
            v = d["value"]
            if any(abs(v - n) <= max(0.02 * abs(n), 0.51) for n in nums) and v != 0:
                verified.append(d)
        data = verified
        if len(data) < (1 if ctype == "counter" else 2):
            return None
        chart["data"] = data
        if not chart["source"]:
            yr = _latest_year(notes) or _latest_year(narration)
            chart["source"] = f"Research notes, {yr}" if yr else "Research notes"
        if chart.get("year_to") is None:
            chart["year_to"] = _latest_year(chart["source"])
    chart["data"] = chart["data"][:9 if ctype == "line" else 6]
    if ctype == "donut":
        total = sum(abs(d["value"]) for d in chart["data"]) or 1
        if not (80 <= total <= 120) and not chart.get("indicator"):
            return None
    return chart


def _auto_chart(g, topic, narrations, notes, start_idx):
    """If the model skipped charts on an economic topic, build one from real WB data."""
    country = None
    for w in re.findall(r"[A-Z][a-zA-Z]+", topic or ""):
        c = g.find(w)
        if c and c.name != "Antarctica":
            country = c
            break
    if not country or not getattr(country, "iso", None):
        return None
    ind = None
    for n in narrations:
        if re.search(r"per capita|income", n, re.I):
            ind = "gdp_per_capita"; break
        if re.search(r"trade|exports?|imports?", n, re.I):
            ind = "trade"; break
        if re.search(r"population|people", n, re.I):
            ind = "population"; break
        if re.search(r"gdp|econom\w*|rich|wealth|grew|growth", n, re.I):
            ind = "gdp"; break
    if not ind:
        return None
    rows = wb.series(ind, country.iso, start=1960)
    if len(rows) < 3:
        return None
    idx = [round(i * (len(rows) - 1) / 8) for i in range(9)]
    rows = [rows[i] for i in sorted(set(idx))]
    title = {"gdp": "GDP", "gdp_per_capita": "GDP PER CAPITA", "population": "POPULATION", "trade": "TRADE"}[ind]
    return {"type": "line", "title": f"{title}, {country.name.upper()}", "unit": wb.unit_for(ind),
            "data": [{"label": str(y), "value": float(v), "flag": "", "color": CHART_DEFAULTS[i % len(CHART_DEFAULTS)]}
                     for i, (y, v) in enumerate(rows)],
            "start": 0.4, "source": f"World Bank, {rows[-1][0]}"}


# --------------------------------------------------------------------------- builders
def _map_scene(g, s, i, intent=None):
    P = lambda q: places.resolve(g, q) is not None
    out = {"style": s.get("style") if s.get("style") in STYLES else "modern"}
    out["visual_intent"] = intent or (s.get("visual_intent") if s.get("visual_intent") in INTENTS else "map_story")
    out["camera_move"] = s.get("camera_move") if s.get("camera_move") in CAMERA_MOVES else "drift"
    out["highlight"] = [{"country": c.name, "color": h.get("color", "#E53935"), "start": _num(h.get("start"), 0.4 + 0.15 * k, 0, 6),
                         "reveal": "wipe_ns" if h.get("reveal") == "wipe_ns" else "fade", **_cue(h)}
                        for k, h in enumerate(s.get("highlight") or []) if isinstance(h, dict) and (c := g.find(h.get("country")))][:14]
    labels = []
    for l in (s.get("labels") or []):
        if not isinstance(l, dict) or not l.get("text") or not P(l.get("at")):
            continue
        txt = _clean_text(l.get("text", ""))
        if not txt or len(txt) > 64:          # instructions say max 5 words; drop instead of clipping
            continue
        labels.append({"text": txt, "at": l.get("at"), "style": l.get("style") if l.get("style") in LABEL_STYLES else "pill",
                       "flag": l.get("flag"), "flag_only": bool(l.get("flag_only")),
                       "start": _num(l.get("start"), 0.6, 0, 6), **_cue(l)})
    out["labels"] = labels[:6]
    out["arrows"] = [{"from": a.get("from"), "to": a.get("to"), "color": a.get("color", "#FFFFFF"),
                      "flag": str(a.get("flag", "")).upper(),
                      "start": _num(a.get("start"), 0.6, 0, 6), "curve": _num(a.get("curve"), 0.0, -0.4, 0.4),
                      "value": _num(a.get("value"), 0, 0, 1e12), **_cue(a)}
                     for a in (s.get("arrows") or []) if isinstance(a, dict) and P(a.get("from")) and P(a.get("to"))][:5]
    out["measure"] = [{"from": m.get("from"), "to": m.get("to"), "start": _num(m.get("start"), 1.0, 0, 6), **_cue(m)}
                      for m in (s.get("measure") or []) if isinstance(m, dict) and P(m.get("from")) and P(m.get("to"))][:2]
    cm = s.get("compare")
    if isinstance(cm, dict) and g.find(cm.get("country")) and P(cm.get("at")):
        out["compare"] = {"country": g.find(cm["country"]).name, "at": cm.get("at"),
                          "rotate": _num(cm.get("rotate"), 90, -360, 360),
                          "start": _num(cm.get("start"), 0.4, 0, 6), **_cue(cm)}
    requested_features = [f.lower() for f in (s.get("features") or [])
                          if isinstance(f, str) and f.lower() in places.FEATURES]
    mentioned = places.mentioned_features(s.get("narration", ""))
    out["features"] = list(dict.fromkeys(mentioned + requested_features))[:3]
    out["routes"] = [{"points": r.get("points"), "color": r.get("color", "#FFFFFF"), "start": _num(r.get("start"), 0.4, 0, 6),
                      "icon": "plane" if r.get("icon") == "plane" else "ship", "value": _num(r.get("value"), 0, 0, 1e12),
                      **_cue(r)}
                     for r in (s.get("routes") or []) if isinstance(r, dict) and isinstance(r.get("points"), list)
                     and len(r["points"]) >= 2 and all(P(p) for p in r["points"])][:2]
    out["pulses"] = [p for p in (s.get("pulses") or []) if P(p)][:4]
    st = s.get("stat")
    if isinstance(st, dict) and st.get("value"):
        lab = " ".join(_clean_text(st.get("label", "")).split()[:4])
        out["stat"] = {"value": _clean_text(st["value"])[:26], "label": lab, "sub": _clean_text(st.get("sub", ""))[:64],
                       "start": _num(st.get("start"), 0.8, 0, 6), "pos": "bottom" if st.get("pos") == "bottom" else "top",
                       **_cue(st)}
    if s.get("year"):
        out["year"] = _clean_text(s["year"])[:12]
    if s.get("title"):
        out["title"] = _clean_text(s["title"])[:72]
    view = _view(g, s.get("view"))
    if not view:
        names = [h["country"] for h in out["highlight"]]
        view = {"fit": names[:3], "margin": 1.7} if names else {"center": [20, 10], "span": 110}
    out["view"] = view
    view_end = _view(g, s.get("view_end"))
    # Auto-generate view_end: if the scene has highlights but no explicit view_end,
    # and "view" is not already a fit of exactly those countries, animate into them.
    if view_end is None and out["highlight"]:
        hl_names = [h["country"] for h in out["highlight"]]
        view_fit_names = sorted(view.get("fit") or [])
        hl_sorted = sorted(hl_names[:3])
        if view_fit_names != hl_sorted:
            # Only auto-travel when the highlights are a tighter zoom than the view.
            cs = [g.find(n) for n in hl_names[:3] if g.find(n)]
            if cs:
                view_end = {"fit": [c.name for c in cs], "margin": 1.5}
    out["view_end"] = view_end
    return out


def _merge_scene(g, s, narration):
    ms = s.get("merge_split") or {}
    regions = []
    for q in ms.get("regions") or []:
        c = g.find(q)
        if c and c.name not in [r.name for r in regions]:
            regions.append(c)
    if len(regions) < 2:
        return None
    mode = "split" if str(ms.get("mode", "merge")).lower() == "split" else "merge"
    colors = {}
    palette = ["#E53935", "#1E5BC6", "#2E9E5B", "#F28C28"]
    for i, c in enumerate(regions[:4]):
        colors[c.name] = palette[i % len(palette)]
    out = {"kind": "merge_split", "visual_intent": "merge_split", "style": s.get("style") if s.get("style") in STYLES else "modern",
           "camera_move": s.get("camera_move") if s.get("camera_move") in CAMERA_MOVES else "push_in",
           "highlight": [{"country": c.name, "color": colors[c.name], "start": 0.4 + 0.2 * i, "reveal": "wipe_ns",
                          **_cue(ms)}
                         for i, c in enumerate(regions[:4])],
           "merge_split": {"regions": [c.name for c in regions[:4]], "mode": mode,
                           "year": _clean_text(ms.get("year", ""))[:12],
                           "label": _clean_text(ms.get("label", ""))[:60], "colors": colors,
                           "start": _num(ms.get("start"), 0.4, 0, 6), **_cue(ms)},
           "labels": [], "view": _view(g, s.get("view")) or {"fit": [c.name for c in regions[:4]], "margin": 1.35},
           "view_end": _view(g, s.get("view_end")),
           "year": _clean_text(ms.get("year", s.get("year", "")))[:12] or None,
           "title": _clean_text(ms.get("title", s.get("title", "")))[:60]}
    if not out["title"]:
        out.pop("title")
    return out


def _flag_scene(g, s):
    fc = s.get("flag_compare") or {}
    items = []
    for q in (fc.get("items") or s.get("items") or []):
        if isinstance(q, str):
            c = g.find(q)
            if c:
                items.append({"label": c.name, "flag": c.iso, "value": ""})
        elif isinstance(q, dict):
            c = g.find(q.get("label")) or g.find(q.get("country"))
            iso = str(q.get("flag", "") or (c.iso if c else "")).upper()
            label = _clean_text(q.get("label") or (c.name if c else ""))
            if label and re.fullmatch(r"[A-Z]{3}", iso):
                items.append({"label": label[:26], "flag": iso, "value": _clean_text(q.get("value", ""))[:16]})
    if not items:
        return None
    return {"kind": "flag_compare", "visual_intent": "flag_compare",
            "flag_compare": {"title": _clean_text(fc.get("title", s.get("title", "")))[:60],
                             "subtitle": _clean_text(fc.get("subtitle", ""))[:48],
                             "items": items[:4], "layout": "vs" if fc.get("layout") == "vs" else "row"}}


def _timeline_scene(s):
    tl = s.get("timeline") or {}
    events = []
    for e in (tl.get("events") or [])[:7]:
        if not isinstance(e, dict):
            continue
        year = _clean_text(e.get("year", ""))[:10]
        label = _clean_text(e.get("label", ""))[:48]
        if year and label:
            events.append({"year": year, "label": label})
    if len(events) < 3:
        return None
    return {"kind": "timeline", "visual_intent": "timeline",
            "timeline": {"title": _clean_text(tl.get("title", s.get("title", "Timeline")))[:60],
                         "events": events,
                         "source": _clean_text(tl.get("source", "Research notes"))[:60]}}


def _size_scene(g, s):
    cm = s.get("size_compare") or s.get("compare") or {}
    c = g.find(cm.get("country"))
    at_spec = cm.get("at") or cm.get("place")
    at = places.resolve(g, at_spec)
    if not c or not at:
        return None
    lat0, lat1, lon0, lon1 = c.mbbox[1], c.mbbox[3], c.mbbox[0], c.mbbox[2]
    h = max(0.2, lat1 - lat0)
    w = max(0.2, (lon1 - lon0) * max(0.2, math.cos(math.radians((lat0 + lat1) / 2))))
    span = max(2.2, min(80.0, 2.8 * max(h, w)))
    label = _clean_text(cm.get("label", f"{c.name} real size"))[:50]
    out = {"kind": "size_compare", "visual_intent": "size_compare", "style": s.get("style") if s.get("style") in STYLES else "modern",
           "camera_move": "push_in", "highlight": [],
           "compare": {"country": c.name, "at": [at[0], at[1]], "rotate": _num(cm.get("rotate"), 90, -360, 360),
                       "start": _num(cm.get("start"), 0.5, 0, 6), "color": cm.get("color", "#E53935"),
                       **_cue(cm)},
           "labels": [{"text": label, "at": [at[0], at[1]], "style": "tag",
                       "start": _num(cm.get("start"), 0.9, 0, 6), **_cue(cm)}],
           "pulses": [[at[0], at[1]]],
           "view": _view(g, s.get("view")) or {"center": [at[0], at[1]], "span": span},
           "view_end": _view(g, s.get("view_end")),
           "year": _clean_text(s.get("year", ""))[:12] or None,
           "title": _clean_text(cm.get("title", s.get("title", "")))[:60]}
    if not out["year"]:
        out.pop("year")
    if not out["title"]:
        out.pop("title")
    return out


def _story_objects(event, existing):
    """Keep event-appropriate props and fill in the fixed scene composition."""
    ev = (event or "").lower()
    inferred = []

    # Signing / treaty events
    if re.search(r"sign|treaty|agreement|charter|declar", ev):
        inferred = [
            {"type": "table",   "start": 0.0},
            {"type": "scroll",  "start": 0.2},
            {"type": "quill",   "start": 0.5},
            {"type": "candle",  "start": 0.1},
            {"type": "inkwell", "start": 0.1},
        ]
    # Coronation / crowning
    elif re.search(r"coronation|crown|throne|enthron", ev):
        inferred = [
            {"type": "crown_box", "start": 0.3},
            {"type": "candle",    "start": 0.1},
            {"type": "candle",    "start": 0.1},
        ]
    # Map / voyage / expedition
    elif re.search(r"voyage|sail|map|chart|navigat|explor|land", ev):
        inferred = [
            {"type": "map_scroll", "start": 0.2},
            {"type": "compass",    "start": 0.4},
        ]
    elif re.search(r"\b(train|railway|railroad|locomotive)\b", ev):
        inferred = [{"type": "train", "start": 0.2}]
    elif re.search(r"\b(clock|timepiece)\b", ev):
        inferred = [{"type": "clock", "start": 0.2}]
    elif re.search(r"\b(calendar|date)\b", ev):
        inferred = [{"type": "calendar", "start": 0.2}]

    # Keep only props matching the event, then add any missing composition props.
    existing_counts = {}
    for obj in existing:
        existing_counts[obj["type"]] = existing_counts.get(obj["type"], 0) + 1
    allowed_types = {obj["type"] for obj in inferred}
    existing = [obj for obj in existing if obj["type"] in allowed_types]
    existing_counts = {}
    for obj in existing:
        existing_counts[obj["type"]] = existing_counts.get(obj["type"], 0) + 1
    for obj in inferred:
        if existing_counts.get(obj["type"], 0) < sum(item["type"] == obj["type"] for item in inferred):
            existing.append(obj)
            existing_counts[obj["type"]] = existing_counts.get(obj["type"], 0) + 1
    return existing[:6]


def _story_action_for_event(event, llm_action):
    """Override or confirm the actor action based on the event keyword."""
    ev = (event or "").lower()
    if re.search(r"sign|treaty|agreement|charter|declar", ev):
        return "sign"
    if re.search(r"speech|announc|proclam|elected", ev):
        return "present"
    if re.search(r"coronation|crown|enthron", ev):
        return "kneel"
    if re.search(r"voyage|sail|navigat", ev):
        return "point"
    # keep what the LLM chose if it's reasonable
    return llm_action if llm_action in ACTIONS else "idle"


def _story_scene(g, s, i, valid, bg_type, people):
    actors = []
    lower = s.get("_lower", {})
    event = _clean_text(s.get("story_event", ""))
    for a in (s.get("actors") or [])[:2]:
        key = lower.get(str(a.get("id", "")).lower())
        if not key:
            continue
        llm_act = a.get("action") if a.get("action") in ACTIONS else "idle"
        act = _story_action_for_event(event, llm_act)
        fac = a.get("facing") if a.get("facing") in ("left", "right") else None
        x = _num(a.get("x"), 0.5, -0.3, 1.3)
        it = {"id": key, "x": x, "facing": (1 if fac == "right" else -1) if fac else 0, "action": act,
              "emotion": a.get("emotion") if a.get("emotion") in EMOTIONS else "neutral", "depth": "front"}
        if a.get("x_end") is not None:
            it["x_end"] = _num(a.get("x_end"), x, -0.3, 1.3)
        actors.append(it)
    if not actors:
        return None
    for k, a in enumerate(actors):
        if a["facing"] == 0:
            others = [b["x"] for j, b in enumerate(actors) if j != k]
            a["facing"] = (1 if sum(others) / len(others) >= a["x"] else -1) if others else (1 if a["x"] < 0.5 else -1)
    bg = s.get("bg") or {}
    f = s.get("focus") or [0.5, 0.62]
    # Build objects: start from what the LLM provided, then fill in from event keywords
    objects = []
    for obj in (s.get("objects") or [])[:4]:
        if isinstance(obj, dict) and obj.get("type") in OBJECTS:
            objects.append({"type": obj["type"], "start": _num(obj.get("start"), 0.0, 0, 6)})
    objects = _story_objects(event, objects)
    return {"kind": "story", "visual_intent": "story",
            "bg": {"type": bg_type if bg_type in TYPES else (bg.get("type") if bg.get("type") in TYPES else "palace"),
                   "time": bg.get("time") if bg.get("time") in ("dawn", "day", "dusk", "night") else "day",
                   "mood": bg.get("mood") if bg.get("mood") in MOODS else "calm"},
            "actors": actors, "objects": objects,
            "effects": [e for e in (s.get("effects") or []) if e in EFFECTS][:3],
            "camera": s.get("camera") if s.get("camera") in CAMERAS else "zoom_in",
            "focus": [_num(f[0] if len(f) > 0 else 0.5, 0.5, 0.2, 0.8), _num(f[1] if len(f) > 1 else 0.62, 0.62, 0.3, 0.8)],
            "shake": bool(s.get("shake")), "story_event": event,
            "story_people": people, "story_bg": bg_type}


# --------------------------------------------------------------------------- camera variety
def _view_sig(sc):
    v = sc.get("view") or {}
    if v.get("fit"):
        return ("fit", tuple(sorted(v["fit"])), round(float(v.get("margin", 1.5)), 1))
    if v.get("fit_points"):
        return ("pts", tuple(map(str, v["fit_points"])), round(float(v.get("margin", 1.5)), 1))
    if v.get("center") is not None:
        return ("c", str(v["center"]), round(float(v.get("span", 40)) / 5))
    return ("none",)


def _camera_variety(scenes):
    last = None
    run = 0
    moves = ["push_in", "travel_east", "pull_out", "travel_west", "travel_north", "travel_south"]
    for i, sc in enumerate(scenes):
        if sc["kind"] not in ("map", "merge_split", "size_compare"):
            last, run = None, 0
            continue
        mv = sc.get("camera_move")
        if mv not in CAMERA_MOVES or mv == "hold":
            sc["camera_move"] = moves[i % len(moves)]
        if sc.get("view_end") == sc.get("view"):
            sc.pop("view_end", None)
            if sc.get("camera_move") in ("drift", None):
                sc["camera_move"] = moves[i % len(moves)]
        sig = _view_sig(sc)
        if sig == last:
            run += 1
        else:
            run = 1
        if run >= 3:
            sc["camera_move"] = moves[i % len(moves)]
            sc.pop("view_end", None)
            v = sc.get("view") or {}
            if v.get("fit"):
                v["margin"] = round(min(2.5, float(v.get("margin", 1.5)) + 0.18), 2)
            elif v.get("center") is not None:
                span = float(v.get("span", 40))
                v["span"] = round(span * 1.22, 1)
            sig = _view_sig(sc)
            run = 1
        last = sig


# --------------------------------------------------------------------------- validate
def _validate(d, topic="", notes=""):
    global _geo
    if _geo is None:
        _geo = Geo("50m")
    g = _geo
    scenes = d.get("scenes") or []
    if not 9 <= len(scenes) <= 16:
        raise ValueError(f"bad scene count {len(scenes)}")
    chars = {}
    for k, v in list((d.get("characters") or {}).items())[:5]:
        if isinstance(v, dict):
            chars[str(k)] = normalize(dict(v, name=str(k)))
    lower = {k.lower(): k for k in chars}
    out = []
    story_count = 0
    for i, s in enumerate(scenes):
        nar = _clean_text(s.get("narration", ""))
        if len(nar.split()) < 5:
            raise ValueError(f"scene {i} narration too short")
        declared = s.get("visual_intent") if s.get("visual_intent") in INTENTS else None
        declared_kind = s.get("kind") if s.get("kind") in ("map", "globe", "story", "chart", "timeline",
                                                           "merge_split", "flag_compare", "size_compare") else None
        fit = _infer_intent(nar, s)
        intent = declared or fit
        if i == 0:
            intent = "zoom_in"
        if intent == "story":
            valid, bg_type, people = _story_valid(g, s, nar)
            if not valid or story_count >= MAX_STORY_SCENES:
                intent = fit if fit != "story" else ("timeline" if TIMELINE_RE.search(nar) else "map_story")
            else:
                s["_lower"] = lower
                sc = _story_scene(g, s, i, valid, bg_type, people)
                if sc:
                    story_count += 1
                    out.append(_finish_scene(sc, s, i, nar))
                    continue
                intent = "map_story"
        if i == 0 or declared_kind == "globe":
            intent = "zoom_in"
            gl = s.get("globe") or {}
            hl = [{"country": c.name, "color": h.get("color", "#E53935"), "start": 0.8}
                  for h in (s.get("highlight") or []) if isinstance(h, dict) and (c := g.find(h.get("country")))][:3]
            if not hl:
                hl = [{"country": c.name, "color": "#F4C430", "start": 0.8}
                      for c in (g.find(w) for w in PLACE_WORDS) if c][:1]
            if not hl:
                raise ValueError("globe scene needs a valid highlighted country")
            c0 = g.find(hl[0]["country"])
            lon = _num(gl.get("lon"), c0.center[1], -180, 180)
            sc = {"kind": "globe", "visual_intent": "zoom_in",
                  "globe": {"lon": lon, "lat": _num(gl.get("lat"), c0.center[0], -80, 80),
                            "from_lon": _num(gl.get("from_lon"), lon - 110, -360, 360),
                            "hl_start": _num(gl.get("hl_start"), 0.8, 0, 6)},
                  "highlight": hl, "title": _clean_text(s.get("title", ""))[:60]}
            out.append(_finish_scene(sc, s, i, nar))
            continue

        sc = None
        if intent in ("chart", "merge_split", "timeline", "flag_compare", "size_compare"):
            if intent == "chart":
                chart = _validate_chart(g, s.get("chart"), notes, nar)
                if chart:
                    sc = {"kind": "chart", "visual_intent": "chart", "chart": chart,
                          "title": chart["title"]}
            elif intent == "merge_split":
                sc = _merge_scene(g, s, nar)
            elif intent == "timeline":
                sc = _timeline_scene(s)
            elif intent == "flag_compare":
                sc = _flag_scene(g, s)
            elif intent == "size_compare":
                sc = _size_scene(g, s)
            if sc is None:
                intent = "map_story"

        if sc is None:
            sc = _map_scene(g, s, i, intent)
            sc["kind"] = "map"
            if intent == "merge_split":
                intent = "map_story"
            if sc["visual_intent"] != "story":
                sc["visual_intent"] = intent if intent in INTENTS else "map_story"
        out.append(_finish_scene(sc, s, i, nar))

    # If an economic topic ended up with no chart at all, add one from real data.
    if not any(sc["kind"] == "chart" for sc in out) and topic:
        auto = _auto_chart(g, topic, [sc["narration"] for sc in out], notes, 0)
        if auto:
            target = next((k for k, sc in enumerate(out)
                           if sc["kind"] == "map" and TIME_RE.search(sc["narration"]) and ECON_RE.search(sc["narration"])), None)
            if target is not None:
                sc = {"kind": "chart", "visual_intent": "chart", "chart": auto, "title": auto["title"]}
                out[target] = _finish_scene(sc, {"transition": out[target].get("transition", "dissolve")}, target, out[target]["narration"])

    _camera_variety(out)
    words = sum(len(s["narration"].split()) for s in out)
    if not 120 <= words <= 240:
        raise ValueError(f"narration length {words} words")
    d["scenes"], d["characters"] = out, chars
    d["title"] = _clean_text(d.get("title", ""))[:95]
    d["thumb_text"] = _clean_text(d.get("thumb_text", "")).upper() or d["title"][:20].upper()
    d["description"] = _clean_text(d.get("description", ""))
    d["sources"] = [_clean_text(x) for x in (d.get("sources") or [])][:5]
    d["tags"] = [_clean_text(t) for t in (d.get("tags") or [])][:10]
    if not d["title"]:
        raise ValueError("missing title")
    return d


def _finish_scene(sc, s, i, nar):
    sc["narration"] = nar
    sc["transition"] = s.get("transition") if s.get("transition") in TRANS else "dissolve"
    if sc["kind"] in ("map", "merge_split", "size_compare"):
        camera_cue = _clean_text(s.get("camera_cue", ""))[:64]
        if camera_cue:
            sc["camera_cue"] = camera_cue
    if sc["kind"] != "story":
        sc.setdefault("visual_intent", s.get("visual_intent") if s.get("visual_intent") in INTENTS else "map_story")
        portrait = s.get("portrait")
        if isinstance(portrait, dict):
            name = _clean_text(portrait.get("name", ""))[:100]
            if name and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", nar, re.I):
                cue = _clean_text(portrait.get("cue") or name)[:64]
                sc["portrait"] = {
                    "name": name,
                    "start": _num(portrait.get("start"), 0.35, 0, 6),
                    "cue": cue,
                }
    return sc


# --------------------------------------------------------------------------- timing
def _cue_start(cue, word_timings):
    wanted = re.findall(r"[\w]+(?:['’][\w]+)*", str(cue).casefold())
    if not wanted:
        return None
    spoken = []
    for boundary in word_timings:
        tokens = re.findall(r"[\w]+(?:['’][\w]+)*", str(boundary["word"]).casefold())
        spoken.extend((token, float(boundary["start"])) for token in tokens)
    for i in range(len(spoken) - len(wanted) + 1):
        if [token for token, _ in spoken[i:i + len(wanted)]] == wanted:
            return spoken[i][1]
    return None


def align_animation_timing(scenes, voice_durations, word_timings=None, pre_roll=0.0):
    """Keep timed reveals inside their scene's spoken line, with time left to read."""
    if len(scenes) != len(voice_durations):
        raise ValueError("scene and voice-duration counts do not match")
    if word_timings is not None and len(scenes) != len(word_timings):
        raise ValueError("scene and word-timing counts do not match")
    pre_roll = float(pre_roll)
    if not math.isfinite(pre_roll) or pre_roll < 0:
        raise ValueError(f"invalid pre-roll: {pre_roll!r}")
    timed_fields = ("highlight", "labels", "arrows", "measure", "routes", "objects", "pulses")
    for index, (scene, duration) in enumerate(zip(scenes, voice_durations)):
        try:
            duration = float(duration)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid voice duration: {duration!r}") from exc
        if not math.isfinite(duration) or duration < 0:
            raise ValueError(f"invalid voice duration: {duration!r}")
        latest_start = max(0.0, duration - min(0.8, duration * 0.25))
        latest_scene_start = pre_roll + latest_start
        boundaries = word_timings[index] if word_timings is not None else []
        for field in timed_fields:
            elements = scene.get(field) or []
            if isinstance(elements, list):
                for element in elements:
                    if not isinstance(element, dict):
                        continue
                    cue = element.get("cue")
                    if cue:
                        cue_time = _cue_start(cue, boundaries)
                        if cue_time is not None:
                            element["start"] = min(cue_time + pre_roll, latest_scene_start)
                            continue
                        print(f"[timing] scene {index + 1}: cue {cue!r} not found; keeping planned start")
                    if "start" in element:
                        element["start"] = min(max(0.0, float(element["start"])), latest_start)
        for element in (scene.get("compare"), scene.get("stat"), scene.get("chart"), scene.get("timeline"),
                        scene.get("merge_split"), scene.get("portrait")):
            if not isinstance(element, dict):
                continue
            cue = element.get("cue")
            if cue:
                cue_time = _cue_start(cue, boundaries)
                if cue_time is not None:
                    element["start"] = min(cue_time + pre_roll, latest_scene_start)
                    continue
                print(f"[timing] scene {index + 1}: cue {cue!r} not found; keeping planned start")
            if "start" in element:
                element["start"] = min(max(0.0, float(element["start"])), latest_start)
        camera_cue = scene.get("camera_cue")
        if camera_cue:
            cue_time = _cue_start(camera_cue, boundaries)
            if cue_time is not None:
                scene["camera_start"] = min(cue_time + pre_roll, latest_scene_start)
            else:
                print(f"[timing] scene {index + 1}: camera cue {camera_cue!r} not found; using scene-start motion")
        globe = scene.get("globe")
        if isinstance(globe, dict) and "hl_start" in globe:
            globe["hl_start"] = min(max(0.0, float(globe["hl_start"])), latest_start)


def write(topic, notes):
    prompt = _prompt(topic, notes)
    err = None
    for attempt in range(3):
        try:
            p = prompt if not err else prompt + f"\n\nYour previous JSON was rejected by the validator: {err}. Return a corrected, complete JSON object only."
            return _validate(llm.generate_json(p), topic=topic, notes=notes)
        except Exception as e:
            err = e
            print(f"storyboard attempt {attempt + 1} failed: {e}")
    raise RuntimeError(f"storyboard failed: {err}")
