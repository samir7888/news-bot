"""Quick render test: reuse cached storyboard + audio, render first 4 scenes only.

Run from the mapbot root:
    python render_test.py

Produces work/test_short.mp4  (~25 s, no LLM or TTS calls).
"""
import json, os, sys
from pathlib import Path

# ------------------------------------------------------------------ load storyboard
sb_path = Path("work/storyboard.json")
if not sb_path.exists():
    sys.exit("work/storyboard.json not found – run a full generation first")

sb = json.loads(sb_path.read_text(encoding="utf-8-sig"))
scenes = sb["scenes"][3:4]          # just the Raffles treaty signing scene

# ------------------------------------------------------------------ check audio
aud_dir = Path("work/aud")
auds = [str(aud_dir / f"voice{i:02d}.mp3") for i in range(3, 3 + len(scenes))]
missing = [p for p in auds if not Path(p).exists()]
if missing:
    sys.exit(f"Missing cached audio: {missing}\nRun a full generation to create them first.")

# ------------------------------------------------------------------ render
from mapbot.storyboard import align_animation_timing
from mapbot.stage import Stage
from mapbot import render, captions, audio

work = Path("work")
workdir = str(work / "tmp_test")
os.makedirs(workdir, exist_ok=True)

# Re-align animation timing to the actual voice durations for these 4 scenes
from mapbot.voice import duration as vdur
durs = [vdur(p) for p in auds]
align_animation_timing(scenes, durs)

stage = Stage(sb["characters"], scenes)

# Build timeline for just these 4 scenes
_, seg, starts, D, total = render.timeline(auds)
print(f"[test]  {len(scenes)} scenes, total {total:.1f}s")

# Captions
ass = str(work / "test_captions.ass").replace("\\", "/")
captions.build_ass(
    captions.scene_words([s["narration"] for s in scenes], starts, durs, audio.PRE),
    ass
)

out = str(work / "test_story.mp4")
render.render(stage, auds, scenes, out,
              ass_path=ass, workdir=workdir, music_dir="music")

print(f"\n[done]  {out}")
print(f"        {total:.1f}s  |  {Path(out).stat().st_size // 1024} KB")
