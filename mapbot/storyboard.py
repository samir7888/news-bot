"""Script agent: Gemini writes narration + map direction (views, highlights, labels, arrows, distances,
true-scale overlays, stat cards, character scenes), grounded in Wikipedia notes."""
import math
import re
from . import llm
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
CAMERA_MOVES = ["hold", "drift", "push_in", "pull_out", "travel_west", "travel_east", "travel_north", "travel_south"]
_geo = None

PROMPT = """You are the writer-director of a YouTube Shorts channel that explains geography and history with animated maps. A rendering engine draws everything from your JSON using ONLY the options below.

TOPIC: {topic}

RESEARCH NOTES (your ONLY source of facts; every number, date and claim must come from these notes; if the notes do not say it, leave it out):
{notes}

Create a 60-75 second Short of 11 to 14 scenes.

NARRATION (English): 160-200 words in total, 10-18 words per scene, fast and conversational, short sentences, a confident storyteller voice.
- Scene 1 is the HOOK: a surprising question or claim of at most 12 words (never start with a greeting).
- Build curiosity step by step, include a twist in the last third, finish by answering the hook, and end with a very short line (max 8 words) inviting viewers to follow for more maps.
- Stay neutral on territorial disputes and politics; describe, do not take sides. No insults or stereotypes. Avoid certainty beyond the notes ("historians estimate", "according to...").

DIRECT THE MOTION FROM THE SCRIPT:
- Give every scene one clear visual action that illustrates the line being spoken; make the animation reveal, trace, compare, or focus on that idea rather than decorate the map.
- Build a visual argument: establish the place, move to the evidence, animate the evidence as it is named, then pull back or resolve the hook. Vary scale and motion; do not repeat the same zoom in every scene.
- On map scenes, choose a "camera_move" that fits the line. Use "hold" for measurements or dense labels, "push_in" to inspect a named place, "pull_out" for context, and travel_west/east/north/south to follow geography. When the destination is a specific place, use "view_end" to define it. The renderer eases these moves through the scene.
- Stagger map overlays to the narration clause that introduces them. Estimate speech at 2.7 words/second; leave at least 0.8 seconds for each important reveal to read. Do not reveal an item after the line has finished.
- Use a transition only when it supports the change in subject or scale. Prefer a dissolve for continuity; do not cycle through transitions just for variety.
- When the research supports people, decisions, daily life, or consequences, include 2-4 story scenes; map-only coverage misses those beats. Never invent named people or events.
- Give each story scene a concrete action and use 1-2 matching animated objects when the narration names a tangible item. Choose only objects supported by the line: clock for time, train for travel, calendar for a dated change, compass for direction/longitude. Do not add decorative or unrelated objects.
- Use a map scene for geographic evidence and story scenes for human-scale consequences; keep both in the same visual argument.
- Match the setting and character design to the script's era: use a city background and modern clothing for contemporary scenes; reserve historical costumes and palace backgrounds for facts that support them.

SCENE KINDS
1. "globe": a spinning 3D globe. Use for scene 1 only. Fields: "globe": {"from_lon": start longitude, "lon": end longitude, "lat": latitude to face}, "highlight": [{"country","color"}], "title": big on-screen question (max 6 words).
2. "map": a flat animated map. Most scenes. Add "camera_move": one of %CAMERA_MOVES%; use "view_end" when the camera needs a specific geographic destination.
3. "story": a short scene with animated cartoon characters on a painted background. Use for human actions, decisions, and consequences supported by the notes, not generic battles. Fields: "bg": {"type": one of %TYPES%, "time": dawn|day|dusk|night, "mood": one of %MOODS%}, "actors": 1-3 of {"id": name from characters, "x": 0-1, "facing": left|right, "action": one of %ACTIONS%, "emotion": one of %EMOTIONS%, "x_end": optional}, "objects": up to 2 of {"type": one of %OBJECTS%, "x": 0.1-0.9, "y": 0.15-0.75, "scale": 0.35-1, "start": seconds after scene begins}, "effects": up to 3 of %EFFECTS%, "camera": one of %CAMERAS%, "focus": [x,y], "shake": bool.

MAP SCENE FIELDS (all optional except view; every element has "start" = seconds after the scene begins, 0-5, stagger them along the narration):
- "style": modern (default) | dark (modern politics/conflict) | parchment (anything before 1800; add "year").
- "view": ONE of {"fit": [country names], "margin": 1.3-2.0} or {"fit_points": [place, place], "margin": 1.5} or {"center": place, "span": degrees of latitude visible: world 140, continent 50-70, region 20-40, country 10-25}. Optional "view_end" (same format) moves toward a specific destination during the scene. Vary views and use camera moves.
- "highlight": [{"country": name, "color": hex, "start": s, "reveal": "fade"|"wipe_ns"}]. Use colours like #E53935 red, #1E5BC6 blue, #2E9E5B green, #F28C28 orange, #8E44AD purple, #F4C430 yellow. Colour modern countries to show who controlled/owns an area (e.g. a colonial empire's former lands).
- "labels": [{"text": short, "at": place, "style": pill|tag|small|title|number, "flag": optional country name for a flag icon, "start": s}]
- "arrows": [{"from": place, "to": place, "color": hex, "start": s, "curve": -0.3..0.3}] for movements, expansions, pressure, invasions.
- "measure": [{"from": place, "to": place, "start": s}]: the engine draws a double arrow and computes the EXACT distance in miles and km (do not write numbers yourself).
- "compare": {"country": name, "at": place at the centre, "rotate": degrees clockwise (90 lays a north-south country west-east), "start": s}: shows the country's true-size shape laid over another region. Use it for size comparisons, together with a "measure" between two places the shape touches and a view that fits them.
- "features": any of andes, himalayas, alps, rockies, urals, caucasus, atlas, nile, amazon, ganges, indus, danube, mississippi, yangtze, silk road.
- "routes": [{"points": [place, place, ...], "color": hex, "start": s}] animated dashed route with a moving marker (voyages, trade routes, marches).
- "pulses": [place, ...] pulsing dots for cities or events.
- "stat": {"value": "4,270 km", "label": "long", "sub": "optional small line", "start": s}: a big fact card (use the notes' numbers; 2-4 per video). "year": "1541" badge. "title": big text at the top (use sparingly).
- "transition": entering this scene: one of %TRANS%.
A "place" is a country name, a city from this list, or [lat, lon]: %CITIES%.

CHARACTERS (only needed for story scenes; keep to at most 4): "characters" maps a name to a puppet spec with fields look (modern|traditional), gender (male|female), head (human), skin/hair/outfit/outfit2 (hex), crown (helmet|feathers|turban|kirita|jata|hair_bun|none), upper (bare|tunic|armor), lower (dhoti|skirt|pants|none), build (slim|normal|heavy), prop (none|sword|spear|musket|flag|bow|axe|shield|mace), extras (beard|moustache|tilak).

OUTPUT: JSON only with keys "title" (max 70 chars, curiosity-driven, may include one emoji), "thumb_text" (2-4 ALL CAPS words), "description" (2-3 sentences), "sources" (list of article names from the notes), "tags" (8-10 tags), "characters" (object, may be empty), "scenes" (list; each has "kind", "narration" and the fields above)."""


def _prompt(topic, notes):
    return (PROMPT.replace("{topic}", topic).replace("{notes}", notes[:9000])
            .replace("%TYPES%", "|".join(TYPES)).replace("%MOODS%", "|".join(MOODS))
            .replace("%ACTIONS%", "|".join(ACTIONS)).replace("%EMOTIONS%", "|".join(EMOTIONS))
            .replace("%EFFECTS%", "|".join(EFFECTS)).replace("%CAMERAS%", "|".join(CAMERAS))
            .replace("%TRANS%", "|".join(TRANS)).replace("%CAMERA_MOVES%", "|".join(CAMERA_MOVES))
            .replace("%OBJECTS%", "|".join(OBJECTS))
            .replace("%CITIES%", ", ".join(sorted(places.CITIES))))


def _clean_text(s):
    s = re.sub(r"[*_#`\[\]{}]", "", str(s))
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", s).strip()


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
        return {"center": v["center"], "span": _num(v.get("span"), 40, 4, 150)}
    return None


def _map_scene(g, s, i):
    P = lambda q: places.resolve(g, q) is not None
    out = {"style": s.get("style") if s.get("style") in STYLES else "modern"}
    out["camera_move"] = s.get("camera_move") if s.get("camera_move") in CAMERA_MOVES else "drift"
    out["highlight"] = [{"country": c.name, "color": h.get("color", "#E53935"), "start": _num(h.get("start"), 0.4 + 0.15 * k, 0, 6),
                         "reveal": "wipe_ns" if h.get("reveal") == "wipe_ns" else "fade"}
                        for k, h in enumerate(s.get("highlight") or []) if isinstance(h, dict) and (c := g.find(h.get("country")))][:14]
    out["labels"] = [{"text": _clean_text(l.get("text", ""))[:28], "at": l.get("at"), "style": l.get("style") if l.get("style") in LABEL_STYLES else "pill",
                      "flag": l.get("flag"), "start": _num(l.get("start"), 0.6, 0, 6)}
                     for l in (s.get("labels") or []) if isinstance(l, dict) and l.get("text") and P(l.get("at"))][:6]
    out["arrows"] = [{"from": a.get("from"), "to": a.get("to"), "color": a.get("color", "#FFFFFF"), "start": _num(a.get("start"), 0.6, 0, 6),
                      "curve": _num(a.get("curve"), 0.0, -0.4, 0.4)}
                     for a in (s.get("arrows") or []) if isinstance(a, dict) and P(a.get("from")) and P(a.get("to"))][:5]
    out["measure"] = [{"from": m.get("from"), "to": m.get("to"), "start": _num(m.get("start"), 1.0, 0, 6)}
                      for m in (s.get("measure") or []) if isinstance(m, dict) and P(m.get("from")) and P(m.get("to"))][:2]
    cm = s.get("compare")
    if isinstance(cm, dict) and g.find(cm.get("country")) and P(cm.get("at")):
        out["compare"] = {"country": g.find(cm["country"]).name, "at": cm.get("at"), "rotate": _num(cm.get("rotate"), 90, -360, 360),
                          "start": _num(cm.get("start"), 0.4, 0, 6)}
    out["features"] = [f.lower() for f in (s.get("features") or []) if isinstance(f, str) and f.lower() in places.FEATURES][:3]
    out["routes"] = [{"points": r.get("points"), "color": r.get("color", "#FFFFFF"), "start": _num(r.get("start"), 0.4, 0, 6)}
                     for r in (s.get("routes") or []) if isinstance(r, dict) and isinstance(r.get("points"), list)
                     and len(r["points"]) >= 2 and all(P(p) for p in r["points"])][:2]
    out["pulses"] = [p for p in (s.get("pulses") or []) if P(p)][:4]
    st = s.get("stat")
    if isinstance(st, dict) and st.get("value"):
        out["stat"] = {"value": _clean_text(st["value"])[:16], "label": _clean_text(st.get("label", ""))[:22],
                       "sub": _clean_text(st.get("sub", ""))[:44], "start": _num(st.get("start"), 0.8, 0, 6)}
    if s.get("year"):
        out["year"] = _clean_text(s["year"])[:12]
    if s.get("title"):
        out["title"] = _clean_text(s["title"])[:60]
    view = _view(g, s.get("view"))
    if not view:
        names = [h["country"] for h in out["highlight"]]
        view = {"fit": names[:3], "margin": 1.7} if names else {"center": [20, 10], "span": 110}
    out["view"] = view
    out["view_end"] = _view(g, s.get("view_end"))
    return out


def _validate(d):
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
    for i, s in enumerate(scenes):
        nar = _clean_text(s.get("narration", ""))
        if len(nar.split()) < 5:
            raise ValueError(f"scene {i} narration too short")
        kind = s.get("kind") if s.get("kind") in ("map", "globe", "story") else "map"
        if i == 0:
            kind = "globe"
        if kind == "globe":
            gl = s.get("globe") or {}
            hl = [{"country": c.name, "color": h.get("color", "#E53935"), "start": 0.8}
                  for h in (s.get("highlight") or []) if isinstance(h, dict) and (c := g.find(h.get("country")))][:3]
            if not hl:
                raise ValueError("globe scene needs a valid highlighted country")
            c0 = g.find(hl[0]["country"])
            lon = _num(gl.get("lon"), c0.center[1], -180, 180)
            sc = {"kind": "globe", "globe": {"lon": lon, "lat": _num(gl.get("lat"), c0.center[0], -80, 80),
                                             "from_lon": _num(gl.get("from_lon"), lon - 110, -360, 360),
                                             "hl_start": _num(gl.get("hl_start"), 0.8, 0, 6)},
                  "highlight": hl, "title": _clean_text(s.get("title", ""))[:60]}
        elif kind == "story":
            actors = []
            for a in (s.get("actors") or [])[:3]:
                key = lower.get(str(a.get("id", "")).lower())
                if not key:
                    continue
                act = a.get("action") if a.get("action") in ACTIONS else "idle"
                fac = a.get("facing") if a.get("facing") in ("left", "right") else None
                x = _num(a.get("x"), 0.5, -0.3, 1.3)
                it = {"id": key, "x": x, "facing": (1 if fac == "right" else -1) if fac else 0, "action": act,
                      "emotion": a.get("emotion") if a.get("emotion") in EMOTIONS else "neutral", "depth": "front"}
                if a.get("x_end") is not None:
                    it["x_end"] = _num(a.get("x_end"), x, -0.3, 1.3)
                actors.append(it)
            if not actors:
                raise ValueError(f"scene {i} story needs at least one valid actor")
            for k, a in enumerate(actors):
                if a["facing"] == 0:
                    others = [b["x"] for j, b in enumerate(actors) if j != k]
                    a["facing"] = (1 if sum(others) / len(others) >= a["x"] else -1) if others else (1 if a["x"] < 0.5 else -1)
            bg = s.get("bg") or {}
            f = s.get("focus") or [0.5, 0.62]
            objects = []
            for obj in (s.get("objects") or [])[:2]:
                if isinstance(obj, dict) and obj.get("type") in OBJECTS:
                    objects.append({
                        "type": obj["type"],
                        "x": _num(obj.get("x"), 0.5, 0.1, 0.9),
                        "y": _num(obj.get("y"), 0.48, 0.15, 0.75),
                        "scale": _num(obj.get("scale"), 0.65, 0.35, 1.0),
                        "start": _num(obj.get("start"), 0.4, 0, 6),
                    })
            sc = {"kind": "story",
                  "bg": {"type": bg.get("type") if bg.get("type") in TYPES else "ocean",
                         "time": bg.get("time") if bg.get("time") in ("dawn", "day", "dusk", "night") else "day",
                         "mood": bg.get("mood") if bg.get("mood") in MOODS else "calm"},
                  "actors": actors, "objects": objects,
                  "effects": [e for e in (s.get("effects") or []) if e in EFFECTS][:3],
                  "camera": s.get("camera") if s.get("camera") in CAMERAS else "zoom_in",
                  "focus": [_num(f[0] if len(f) > 0 else 0.5, 0.5, 0.2, 0.8), _num(f[1] if len(f) > 1 else 0.62, 0.62, 0.3, 0.8)],
                  "shake": bool(s.get("shake"))}
        if kind == "map":
            sc = _map_scene(g, s, i)
            sc["kind"] = "map"
        sc["narration"] = nar
        sc["transition"] = s.get("transition") if s.get("transition") in TRANS else "dissolve"
        out.append(sc)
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


def align_animation_timing(scenes, voice_durations):
    """Keep timed reveals inside their scene's spoken line, with time left to read."""
    if len(scenes) != len(voice_durations):
        raise ValueError("scene and voice-duration counts do not match")
    timed_fields = ("highlight", "labels", "arrows", "measure", "routes", "objects")
    for scene, duration in zip(scenes, voice_durations):
        try:
            duration = float(duration)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"invalid voice duration: {duration!r}") from exc
        if not math.isfinite(duration) or duration < 0:
            raise ValueError(f"invalid voice duration: {duration!r}")
        latest_start = max(0.0, duration - min(0.8, duration * 0.25))
        for field in timed_fields:
            elements = scene.get(field) or []
            if isinstance(elements, list):
                for element in elements:
                    if isinstance(element, dict) and "start" in element:
                        element["start"] = min(max(0.0, float(element["start"])), latest_start)
        for element in (scene.get("compare"), scene.get("stat")):
            if isinstance(element, dict) and "start" in element:
                element["start"] = min(max(0.0, float(element["start"])), latest_start)
        globe = scene.get("globe")
        if isinstance(globe, dict) and "hl_start" in globe:
            globe["hl_start"] = min(max(0.0, float(globe["hl_start"])), latest_start)


def write(topic, notes):
    prompt = _prompt(topic, notes)
    err = None
    for attempt in range(3):
        try:
            return _validate(llm.generate_json(prompt))
        except Exception as e:
            err = e
            print(f"storyboard attempt {attempt + 1} failed: {e}")
    raise RuntimeError(f"storyboard failed: {err}")
