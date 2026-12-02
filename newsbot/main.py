import os
from pathlib import Path
from . import news, script_gen, voice, captions, video, thumbnail, uploader
from .visuals import Stage

CHANNEL = os.environ.get("CHANNEL_NAME", "Bolt News")
DRY = os.environ.get("DRY_RUN") == "1"


def main():
    work = Path("work")
    work.mkdir(exist_ok=True)

    story = news.pick_story()
    print(f"[news]    {story['topic']} | {story['source']} | {story['title']}")

    data = script_gen.write_script(story)
    print(f"[script]  {data['title']} ({len(data['script'].split())} words)")

    audio = str(work / "voice.mp3")
    voice.synthesize(data["script"], audio)
    words = voice.word_timings(audio, data["script"])
    print(f"[voice]   {len(words)} timed words")

    ass = str(work / "captions.ass")
    captions.build_ass(words, ass)

    stage = Stage(data["headline"], story["topic"], story["source"], CHANNEL)
    out = str(work / "final.mp4")
    states, sm = video.render(stage, audio, ass, out)
    print("[video]   rendered")

    thumb = str(work / "thumb.jpg")
    idx = thumbnail.make(stage, states, sm, data["thumb_text"], story["topic"], thumb)
    print(f"[thumb]   best frame #{idx}")

    desc = (data["description"] + "\n\n"
            f"Source: {story['source']} - {story['link']}\n\n"
            "Summary of public reporting. Narration is a synthetic (text-to-speech) voice "
            "and the presenter is an original animated character.\n\n"
            "#shorts #news #worldnews #" + story["topic"].replace("_", ""))
    tags = list(dict.fromkeys(["shorts", "news", "world news"] + data["tags"]))

    if DRY:
        print("DRY_RUN: skipping upload")
        return
    uploader.upload(out, thumb, data["title"] + " #shorts", desc, tags)
    news.mark_used(story)


if __name__ == "__main__":
    main()
