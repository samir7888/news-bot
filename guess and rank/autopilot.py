"""Autopilot for the Guess & Rank Shorts channel.

Alternates (round robin) between:
  * guess - "Guess the country" by its shape on the globe
  * rank  - "Countries ranked by <trending topic>" (LLM structured output)

Each run: build video -> thumbnail -> QA gate -> YouTube upload -> save state.

    python autopilot.py                     # next kind in the rotation
    python autopilot.py --kind rank --topic population --dry-run
    python autopilot.py --kind rank --sample --dry-run   # offline test, no LLM
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

STATE = ROOT / "state" / "rotation.json"
KINDS = ["guess", "rank", "famous"]   # round-robin order
OUT = ROOT / "output"
TEMP = ROOT / "temp"

HD_TEXTURE_URLS = [
    "https://eoimages.gsfc.nasa.gov/images/imagerecords/73000/73909/world.topo.bathy.200412.3x5400x2700.jpg",
    "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/imagerecords/73000/73909/world.topo.bathy.200412.3x5400x2700.jpg",
    "https://unpkg.com/three-globe@2.31.0/example/img/earth-blue-marble.jpg",
]


# --------------------------------------------------------------------------- utils
def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"last_kind": None, "used_rank_topics": [], "history": []}


def save_state(st: dict):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    st["history"] = st["history"][-60:]
    st["used_rank_topics"] = st["used_rank_topics"][-40:]
    STATE.write_text(json.dumps(st, indent=2), encoding="utf-8")


def web(p: Path | str | None) -> str | None:
    if not p:
        return None
    p = Path(p).resolve()
    return "/" + p.relative_to(ROOT).as_posix()


def ensure_hd_texture() -> Path:
    """5400x2700 Blue Marble (much sharper close-ups); falls back to the bundled 2k map."""
    hd = ROOT / "assets" / "earth" / "earth_hd.jpg"
    if hd.exists() and hd.stat().st_size > 1_000_000:
        return hd
    import requests
    from PIL import Image
    for url in HD_TEXTURE_URLS:
        try:
            r = requests.get(url, timeout=120, headers={"User-Agent": "geoshorts/1.0"})
            if r.ok and len(r.content) > 1_000_000:
                hd.write_bytes(r.content)
                w, h = Image.open(hd).size
                if w >= 4000 and abs(w / h - 2) < 0.05:
                    print(f"[texture] HD earth {w}x{h} from {url}")
                    return hd
                hd.unlink()
        except Exception as e:
            print(f"[texture] {url}: {e}")
    print("[texture] using bundled 2k earth texture")
    return ROOT / "assets" / "earth" / "earth_day.jpg"


# --------------------------------------------------------------------------- rank
def make_rank(args, st) -> dict:
    from src.geography.flag_manager import FlagManager
    from src.rank import ranking, topics, audio
    from src.rank.geo import CountryIndex
    from src.rendering.capture import render_video
    from src.publish.qa import run_qa

    count = int(os.environ.get("RANK_COUNT", args.count))
    forced = None
    if args.topic:
        forced = topics.find(args.topic) or {
            "id": re.sub(r"[^a-z0-9]+", "_", args.topic.lower()).strip("_")[:30],
            "topic": args.topic, "noun": args.topic.split()[0].upper(), "hint": "most reputable recent data"}
    if forced and forced.get("min_count"):
        count = min(count, forced["min_count"])
    out = ranking.sample_ranking() if args.sample else ranking.fetch_ranking(count, forced, st["used_rank_topics"])
    print(f"[rank] topic: {out.topic} ({out.topic_id}) - {len(out.ranking)} entries")

    index = CountryIndex()
    flags = FlagManager("assets/flags")
    fps = int(os.environ.get("RENDER_FPS", 30))
    m = ranking.build_rank_manifest(out, count, index, flags, fps=fps)
    m["video"]["ssaa"] = float(os.environ.get("RENDER_SSAA", 1.0))
    m["earth_texture_web"] = web(ensure_hd_texture())
    for it in m["items"]:
        it["flag_path_web"] = web(it.get("flag_path"))
    TEMP.mkdir(exist_ok=True)
    (TEMP / "rank_manifest.json").write_text(json.dumps(m), encoding="utf-8")
    print(f"[rank] {len(m['items'])} countries, {m['video']['duration']:.1f}s")

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M")
    silent = TEMP / "rank_silent.mp4"
    thumb = OUT / f"rank_{stamp}_thumb.jpg"
    OUT.mkdir(exist_ok=True)
    dur = m["video"]["duration"]
    if args.preview:
        dur = min(dur, args.preview)
    render_video(ROOT, "web/rank.html?manifest=/temp/rank_manifest.json", 1080, 1920, fps, dur,
                 silent, qa_dir=TEMP / "qa_rank", thumb_path=thumb)
    sfx = audio.build_sfx_wav(audio.rank_sfx_events(m), dur, TEMP / "rank_sfx.wav", TEMP / "sfx")
    music = audio.pick_music(ROOT / "assets" / "music", stamp, "rank")
    final = OUT / f"rank_{out.topic_id}_{stamp}.mp4"
    audio.final_mix(silent, music, sfx, final, music_vol=float(os.environ.get("MUSIC_VOL", 0.5)))
    qa = run_qa(final, TEMP / "qa_rank", dur)

    n = len(m["items"])
    title = out.youtube_title.strip()
    if "#shorts" not in title.lower() and len(title) < 90:
        title += " #shorts"
    tags = list(dict.fromkeys([t.lower().strip() for t in out.tags if t.strip()] +
                              ["geography", "countries", "ranking", "shorts", "world map"]))
    top3 = " | ".join(f"#{it['rank']} {it['name']}" for it in sorted(m["items"], key=lambda x: x["rank"])[:3])
    desc = (f"{out.youtube_description.strip()}\n\nTop 3: {top3}\n"
            f"{('Source: ' + out.source) if out.source else ''}\n\n"
            f"#shorts #geography #countries #{re.sub(r'[^a-z0-9]', '', out.topic_id.lower())} #ranking")
    return {"kind": "rank", "video": final, "thumb": thumb, "title": title, "description": desc,
            "tags": tags, "topic_id": out.topic_id, "qa": qa, "count": n}


# --------------------------------------------------------------------------- famous
def make_famous(args, st) -> dict:
    from src.famous import content, topics
    from src.geography.flag_manager import FlagManager
    from src.rank import audio
    from src.rank.geo import CountryIndex
    from src.rendering.capture import render_video
    from src.publish.qa import run_qa

    fs = content.load_state()
    cat = topics.pick(fs["order"], args.category)
    part = fs["parts"].get(cat["id"], 0) + 1
    n_countries = int(os.environ.get("FAMOUS_COUNTRIES", args.count if args.count != 25 else 14))
    print(f"[famous] category: {cat['plural']} ({cat['id']}), part {part}, {n_countries} countries")
    out = content.sample() if args.sample else content.fetch(cat, n_countries, fs)

    TEMP.mkdir(exist_ok=True)
    img_dir = TEMP / "famous_img"
    m = content.build_manifest(out, cat, part, n_countries, CountryIndex(), FlagManager("assets/flags"), img_dir, web,
                               fps=int(os.environ.get("RENDER_FPS", 30)))
    m["video"]["ssaa"] = float(os.environ.get("RENDER_SSAA", 1.0))
    m["earth_texture_web"] = web(ensure_hd_texture())
    for it in m["items"]:
        it["flag_path_web"] = web(it.get("flag_path"))
    (TEMP / "famous_manifest.json").write_text(json.dumps(m), encoding="utf-8")
    print(f"[famous] {len(m['items'])} countries, {sum(len(i['people']) for i in m['items'])} photos, "
          f"{m['video']['duration']:.1f}s")

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M")
    silent, thumb = TEMP / "famous_silent.mp4", OUT / f"famous_{stamp}_thumb.jpg"
    OUT.mkdir(exist_ok=True)
    dur = min(m["video"]["duration"], args.preview) if args.preview else m["video"]["duration"]
    render_video(ROOT, "web/famous.html?manifest=/temp/famous_manifest.json", 1080, 1920, m["video"]["fps"], dur,
                 silent, qa_dir=TEMP / "qa_famous", thumb_path=thumb)
    sfx = audio.build_sfx_wav(audio.famous_sfx_events(m), dur, TEMP / "famous_sfx.wav", TEMP / "sfx")
    music = audio.pick_music(ROOT / "assets" / "music", stamp, "famous")
    final = OUT / f"famous_{cat['id']}_p{part}_{stamp}.mp4"
    audio.final_mix(silent, music, sfx, final, music_vol=float(os.environ.get("MUSIC_VOL", 0.5)))
    qa = run_qa(final, TEMP / "qa_famous", dur)

    shown = [(it["name"], [p["name"] for p in it["people"]]) for it in m["items"]]
    lines = "\n".join(f"{c}: {', '.join(ps)}" for c, ps in shown)
    title = content.title_for(out, cat, part)
    desc = (f"{out.youtube_description.strip()}\n\nIn this video:\n{lines}\n\n"
            f"Who did we miss? Comment your country's famous {cat['label'].lower()}!\n\n"
            f"#shorts #geography #{cat['id'].replace('_', '')} #countries #famous")
    tags = list(dict.fromkeys([t.lower().strip() for t in out.tags if t.strip()] +
                              ["shorts", "geography", "countries", "famous", cat["plural"].lower(), "world map"]))
    used = fs["used"].setdefault(cat["id"], [])
    used += [p["name"] for it in m["items"] for p in it["people"]]
    return {"kind": "famous", "video": final, "thumb": thumb, "title": title, "description": desc, "tags": tags,
            "qa": qa, "count": len(m["items"]), "_famous": (fs, cat["id"], part)}


# --------------------------------------------------------------------------- guess
GUESS_TITLES = [
    "Guess the Country by Its Shape 🌍 Can You Get {n}/{n}?",
    "Only Geography Experts Get {n}/{n} 🌍 Guess the Country",
    "Can You Name These {n} Countries From Their Shape? 🗺️",
    "Guess the Country Challenge 🌍 Easy to IMPOSSIBLE",
    "How Good Is Your Geography? Guess {n} Countries 🌍",
    "Guess the Country in 3 Seconds 🌍 Easy → Impossible",
]


def make_guess(args, st) -> dict:
    import main as quiz_main
    from src.audio.audio_mixer import compute_sfx_timestamps, build_sfx_track
    from src.rank import audio
    from src.rendering.capture import render_video
    from src.publish.qa import run_qa

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M")
    cfg = json.loads((ROOT / "config/quizzes/sample_quiz.json").read_text(encoding="utf-8-sig"))
    fps = int(os.environ.get("RENDER_FPS", 30))
    cfg["video"]["fps"] = fps
    cfg["output"] = {"directory": "output", "filename": f"guess_{stamp}.mp4"}
    TEMP.mkdir(exist_ok=True)
    (TEMP / "auto_quiz.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    mpath = quiz_main.build_manifest(str(TEMP / "auto_quiz.json"))
    m = json.loads(Path(mpath).read_text(encoding="utf-8"))
    m["earth_texture_web"] = web(ensure_hd_texture())
    Path(mpath).write_text(json.dumps(m), encoding="utf-8")
    v = m["config"]["video"]
    dur = float(v["duration"])
    if args.preview:
        dur = min(dur, args.preview)
    silent = TEMP / "guess_silent.mp4"
    thumb = OUT / f"guess_{stamp}_thumb.jpg"
    OUT.mkdir(exist_ok=True)
    render_video(ROOT, "web/index.html?manifest=/temp/render_manifest.json", int(v["width"]), int(v["height"]),
                 fps, dur, silent, qa_dir=TEMP / "qa_guess", thumb_path=thumb)
    sfx = []
    try:
        stamps = compute_sfx_timestamps(m)
        sfx.append(build_sfx_track(stamps, dur, TEMP / "sfx", TEMP / "guess_sfx.wav"))
        # meme / hype extras only where they fit (impossible-question reveal, last answer)
        sfx.append(audio.build_sfx_wav(audio.guess_extra_events(m, stamps["reveals"]), dur,
                                       TEMP / "guess_extra.wav", TEMP / "sfx2"))
    except Exception as e:
        print(f"[guess] sfx skipped: {e}")
    cfg_music = str(m["config"]["audio"].get("background_music") or "").strip()
    music = Path(cfg_music) if cfg_music and Path(cfg_music).is_file() else None
    music = music or audio.pick_music(ROOT / "assets" / "music", stamp, "guess")
    final = OUT / f"guess_{stamp}.mp4"
    audio.final_mix(silent, music, [x for x in sfx if x], final, music_vol=float(os.environ.get("MUSIC_VOL", 0.5)))
    qa = run_qa(final, TEMP / "qa_guess", dur)

    qs = m["questions"]
    n = len(qs)
    title = random.Random(stamp).choice(GUESS_TITLES).format(n=n) + " #shorts"
    answers = "\n".join(f"{i + 1}. {q['name']} ({q.get('difficulty', '').title()})" for i, q in enumerate(qs))
    desc = (f"Guess the country from its shape before the timer runs out! How many did you get? Comment your score 👇\n\n"
            f"Answers (spoilers!):\n{answers}\n\n#shorts #geography #guessthecountry #quiz #maps")
    tags = ["guess the country", "geography quiz", "country quiz", "map quiz", "geography", "shorts",
            "flags", "countries", "quiz", "world map"] + [q["name"].lower() for q in qs][:10]
    return {"kind": "guess", "video": final, "thumb": thumb, "title": title, "description": desc,
            "tags": tags, "qa": qa, "count": n}


# --------------------------------------------------------------------------- publishing
ALL_PLATFORMS = ("youtube", "facebook")


def parse_platforms(value: str | None) -> set:
    v = (value or "").strip().lower()
    if v in ("", "both", "all"):
        return set(ALL_PLATFORMS)
    got = {p.strip() for p in v.replace("+", ",").split(",") if p.strip()}
    unknown = got - set(ALL_PLATFORMS)
    if unknown:
        raise SystemExit(f"unknown platform(s): {sorted(unknown)} (use youtube, facebook or both)")
    return got


def publish_everywhere(res: dict, platforms: set) -> dict:
    """Upload to each platform independently: one failing (YouTube quota, expired Facebook token)
    never blocks the other. Raises only when nothing at all was published."""
    out = {"youtube": None, "facebook": None, "errors": {}}
    if "youtube" in platforms:
        try:
            from src.publish.uploader import upload
            out["youtube"] = upload(res["video"], res["thumb"], res["title"], res["description"], res["tags"])
        except Exception as e:
            out["errors"]["youtube"] = f"{type(e).__name__}: {e}"
            print(f"::error title=YouTube upload failed::{e}")
    if "facebook" in platforms:
        from src.publish import facebook
        if not facebook.configured():
            print("[facebook] FB_PAGE_ID / FB_PAGE_ACCESS_TOKEN not set -> skipping Facebook")
        else:
            try:
                r = facebook.publish_reel(res["video"], res["title"], res["description"], res["tags"], res.get("thumb"))
                out["facebook"] = r["video_id"]
            except Exception as e:
                out["errors"]["facebook"] = f"{type(e).__name__}: {e}"
                print(f"::error title=Facebook upload failed::{e}")
    if not (out["youtube"] or out["facebook"]):
        raise RuntimeError("Nothing was published. " + "; ".join(f"{k}: {v}" for k, v in out["errors"].items()))
    return out


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default=os.environ.get("KIND", "auto"), choices=["auto", "guess", "rank", "famous"])
    ap.add_argument("--category", default=os.environ.get("FAMOUS_CATEGORY") or None,
                    help="force a 'famous' category (footballers, actors, singers, movies, landmarks, ... or free text)")
    ap.add_argument("--topic", default=os.environ.get("RANK_TOPIC") or None, help="force a ranking topic (id or text)")
    ap.add_argument("--count", type=int, default=25)
    ap.add_argument("--sample", action="store_true", help="offline built-in military ranking (no LLM)")
    ap.add_argument("--preview", type=float, default=0, help="render only the first N seconds")
    ap.add_argument("--platforms", default=os.environ.get("PLATFORMS") or "both",
                    help="where to post: youtube, facebook or both (default). Use 'facebook' to test Facebook alone")
    ap.add_argument("--dry-run", action="store_true", default=os.environ.get("DRY_RUN", "").lower() in {"1", "true", "yes"})
    args = ap.parse_args()

    st = load_state()
    kind = args.kind
    if kind == "auto":
        kind = KINDS[(KINDS.index(st["last_kind"]) + 1) % len(KINDS)] if st.get("last_kind") in KINDS else KINDS[0]
    print(f"[autopilot] kind={kind} (last={st.get('last_kind')}) dry_run={args.dry_run}")

    res = {"rank": make_rank, "famous": make_famous, "guess": make_guess}[kind](args, st)
    print(f"[autopilot] video: {res['video']}\n[autopilot] thumb: {res['thumb']}\n[autopilot] title: {res['title']}")

    published = {"youtube": None, "facebook": None, "errors": {}}
    if args.dry_run or args.preview:
        print("[autopilot] dry run / preview: not uploading")
    else:
        published = publish_everywhere(res, parse_platforms(args.platforms))

    if not args.preview and not args.dry_run:
        st["last_kind"] = kind
        if kind == "rank":
            st["used_rank_topics"] = [t for t in st["used_rank_topics"] if t != res["topic_id"]] + [res["topic_id"]]
        if kind == "famous":
            from src.famous import content
            fs, cid, part = res["_famous"]
            fs["parts"][cid] = part
            fs["order"] = [c for c in fs["order"] if c != cid] + [cid]
            content.save_state(fs)
        st["history"].append({"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kind": kind,
                              "title": res["title"], "video_id": published["youtube"],
                              "facebook_id": published["facebook"], "dry_run": bool(args.dry_run)})
        save_state(st)
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if gh_out:
        with open(gh_out, "a") as f:
            f.write(f"video={res['video']}\nthumb={res['thumb']}\nkind={kind}\n")
    if published["errors"]:   # published somewhere (state saved above) but make the failure visible
        print("[autopilot] FINISHED WITH ERRORS: " + "; ".join(f"{k}: {v}" for k, v in published["errors"].items()))
        sys.exit(1)


if __name__ == "__main__":
    main()
