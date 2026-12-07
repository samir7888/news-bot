import os
from pathlib import Path
from . import topics, research, storyboard, voice, render, captions, thumbnail, uploader
from .stage import Stage

DRY = os.environ.get("DRY_RUN", "1") != "0"
CAPTIONS = os.environ.get("CAPTIONS", "1") == "1"


def main():
    work = Path("work")
    work.mkdir(exist_ok=True)

    title, query = topics.pick_topic()
    print(f"[topic]   {title}")
    notes, srcs = research.fetch(query)
    print(f"[notes]   {len(notes)} chars from {', '.join(t for t, _ in srcs)}")

    sb = storyboard.write(title, notes)
    scenes = sb["scenes"]
    words = sum(len(s["narration"].split()) for s in scenes)
    kinds = {k: sum(1 for s in scenes if s["kind"] == k) for k in ("globe", "map", "story")}
    print(f"[story]   {sb['title']} | {len(scenes)} scenes {kinds}, {words} words")
    print(f"[hook]    {scenes[0]['narration']}")

    auds = voice.synthesize_scenes([s["narration"] for s in scenes], str(work / "aud"))
    storyboard.align_animation_timing(scenes, [voice.duration(path) for path in auds])
    stage = Stage(sb["characters"], scenes)

    ass = None
    if CAPTIONS:
        durs, seg, starts, D, total = render.timeline(auds)
        ass = (work / "captions.ass").as_posix()
        captions.build_ass(captions.scene_words([s["narration"] for s in scenes], starts, durs, render.audio.PRE), ass)

    final = str(work / "final.mp4")
    total, _ = render.render(stage, auds, scenes, final, ass_path=ass, workdir=str(work / "tmp"))
    print(f"[video]   {total:.1f}s -> {final}")

    hero_i = next((i for i, s in enumerate(scenes) if s["kind"] == "map" and (s.get("highlight") or s.get("compare"))), 1)
    hero = str(work / "hero.jpg")
    stage.still(hero_i, 2.4, hero)
    thumb = str(work / "thumb.jpg")
    thumbnail.make(hero, sb["thumb_text"], thumb)

    src = "\n".join(f"• {t}: {u}" for t, u in srcs)
    desc = (f"{sb['description']}\n\n📚 Sources:\n{src}\n"
            "Map data: Natural Earth (public domain).\n\n"
            "ℹ️ Animated maps are simplified illustrations and borders are approximate. "
            "Narration is a synthetic (text-to-speech) voice.\n\n"
            "#shorts #geography #history #maps #mapping #worldhistory")
    tags = list(dict.fromkeys(["shorts", "geography", "history", "maps", "animated maps"] + sb["tags"]))

    if DRY:
        print("DRY_RUN: skipping upload")
        return
    uploader.upload(final, thumb, sb["title"] + " #shorts", desc, tags)
    topics.mark_used(title)


if __name__ == "__main__":
    main()
