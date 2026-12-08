import json
import os
from pathlib import Path
from . import topics, research, storyboard, voice, render, captions, thumbnail, uploader
from .stage import Stage

DRY = os.environ.get("DRY_RUN", "1") != "0"
CAPTIONS = os.environ.get("CAPTIONS", "1") == "1"


def _pick_hero(scenes):
    """Pick the frame that actually explains the topic, not a random map."""
    for ctype in ("counter", "ranking", "line", "bar", "donut"):
        for i, s in enumerate(scenes):
            if s.get("kind") == "chart" and (s.get("chart") or {}).get("type") == ctype:
                return i
    for key in ("compare", "highlight"):
        for i, s in enumerate(scenes):
            if s.get("kind") in ("map", "merge_split", "size_compare") and s.get(key):
                return i
    return 0


def _hero_subtitle(scene):
    ch = scene.get("chart") or {}
    return ch.get("title") or scene.get("title") or ""


def _thumbnail_country_code(storyboard_data):
    from .country_flag_renderer import country_code_from_text

    context = [str(storyboard_data.get("title", ""))]
    for scene in storyboard_data.get("scenes", []):
        if not isinstance(scene, dict):
            continue
        context.extend(str(scene.get(field, "")) for field in ("title", "narration"))
        context.extend(
            str(highlight.get("country", ""))
            for highlight in scene.get("highlight", [])
            if isinstance(highlight, dict)
        )
    return country_code_from_text(" ".join(context))


def load_storyboard():
    """Either reuse a validated storyboard JSON or generate a fresh one."""
    path = os.environ.get("STORYBOARD_JSON")
    if path:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if raw.get("scenes") and all("kind" in s for s in raw["scenes"]):
            return raw, "", []
        title = os.environ.get("TOPIC") or raw.get("title") or ""
        query = os.environ.get("TOPIC_QUERY") or raw.get("research_query") or title
        notes, srcs = research.fetch(query)
        return storyboard._validate(raw, topic=title, notes=notes), notes, srcs

    title, query = topics.pick_topic()
    notes, srcs = research.fetch(query)
    return storyboard.write(title, notes), notes, srcs


def main():
    work = Path("work")
    work.mkdir(exist_ok=True)

    sb, notes, srcs = load_storyboard()
    scenes = sb["scenes"]
    words = sum(len(s["narration"].split()) for s in scenes)
    kinds = {}
    for s in scenes:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    print(f"[story]   {sb['title']} | {len(scenes)} scenes {kinds}, {words} words")
    print(f"[hook]    {scenes[0]['narration']}")
    storyboard_path = work / "storyboard.json"
    storyboard_path.write_text(json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[json]    {storyboard_path}")

    auds, word_timings = voice.synthesize_scenes_with_boundaries(
        [s["narration"] for s in scenes], str(work / "aud"))
    storyboard.align_animation_timing(
        scenes, [voice.duration(path) for path in auds], word_timings, render.audio.PRE)
    stage = Stage(sb["characters"], scenes)

    durs, seg, starts, D, total = render.timeline(auds)
    ass = None
    if CAPTIONS:
        ass = (work / "captions.ass").as_posix()
        captions.build_ass(captions.scene_words(
            [s["narration"] for s in scenes], starts, durs, render.audio.PRE, word_timings), ass)

    final = str(work / "final.mp4")
    total, _ = render.render(stage, auds, scenes, final, ass_path=ass, workdir=str(work / "tmp"))
    print(f"[video]   {total:.1f}s -> {final}")

    hero_i = _pick_hero(scenes)
    hero_t = max(0.8, min(float(D[hero_i]) - 0.7, float(D[hero_i]) * 0.82))
    hero = str(work / "hero.jpg")
    stage.still(hero_i, hero_t, hero)
    thumb = str(work / "thumb.jpg")
    thumbnail.make(hero, sb["thumb_text"], thumb,
                   subtitle=_hero_subtitle(scenes[hero_i]),
                   title=sb.get("title", ""),
                   country_code=_thumbnail_country_code(sb))
    print(f"[thumb]   scene {hero_i + 1} ({scenes[hero_i].get('kind')}) -> {thumb}")

    if srcs:
        src = "\n".join(f"• {t}: {u}" for t, u in srcs)
    else:
        src = "\n".join(f"• {t}" for t in sb.get("sources", []))
    desc = (f"{sb['description']}\n\n📚 Sources:\n{src}\n"
            "Map data: Natural Earth (public domain).\n\n"
            "ℹ️ Animated maps are simplified illustrations and borders are approximate. "
            "Narration is a synthetic (text-to-speech) voice.\n\n"
            "#shorts #geography #history #maps #mapping #worldhistory")
    portrait_credits = {}
    for scene in scenes:
        asset = scene.get("_portrait_asset")
        if not asset or not asset.get("source_url"):
            continue
        credit = f"{asset['name']}: {asset['artist']} ({asset['license']}) — {asset['source_url']}"
        if asset.get("license_url"):
            credit += f" | License: {asset['license_url']}"
        portrait_credits[asset["source_url"]] = credit
    if portrait_credits:
        desc += "\n\nPortrait image credits:\n" + "\n".join(f"- {credit}" for credit in portrait_credits.values())
    tags = list(dict.fromkeys(["shorts", "geography", "history", "maps", "animated maps"] + sb["tags"]))

    if DRY:
        print("DRY_RUN: skipping upload")
        return
    uploader.upload(final, thumb, sb["title"] + " #shorts", desc, tags)
    topics.mark_used(sb["title"])


if __name__ == "__main__":
    main()
