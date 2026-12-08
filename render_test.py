"""Render a 20-25 second preview from the cached storyboard and voice clips.

Run from the mapbot root:
    python render_test.py

No LLM or TTS calls are made. Existing preview files are never overwritten.
"""
import argparse
import json
import os
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--min-duration", type=float, default=20.0)
parser.add_argument("--max-duration", type=float, default=25.0)
parser.add_argument("--out", default="work/cache_preview_20_25s.mp4")
args = parser.parse_args()

if args.min_duration < 0 or args.max_duration < args.min_duration:
    sys.exit("Invalid duration range")

# ------------------------------------------------------------------ load storyboard
sb_path = Path("work/storyboard.json")
if not sb_path.exists():
    sys.exit("work/storyboard.json not found – run a full generation first")

sb = json.loads(sb_path.read_text(encoding="utf-8-sig"))
all_scenes = sb["scenes"]

# ------------------------------------------------------------------ check audio
aud_dir = Path("work/aud")
from mapbot import render, audio
from mapbot.voice import duration as voice_duration

cached_auds = []
for i in range(len(all_scenes)):
    path = aud_dir / f"voice{i:02d}.mp3"
    if not path.exists():
        break
    cached_auds.append(str(path))
if not cached_auds:
    sys.exit("No cached scene audio found in work/aud")

# ------------------------------------------------------------------ render
from mapbot.storyboard import align_animation_timing
from mapbot.stage import Stage
from mapbot import captions

durations = [voice_duration(path) for path in cached_auds]
candidates = []
for count in range(1, min(len(all_scenes), len(durations)) + 1):
    total = sum(d + audio.PRE + audio.POST for d in durations[:count]) + render.TAIL
    if args.min_duration <= total <= args.max_duration:
        candidates.append((abs(total - (args.min_duration + args.max_duration) / 2), count, total))
if not candidates:
    available = sum(d + audio.PRE + audio.POST for d in durations) + render.TAIL
    sys.exit(f"No cached scene prefix fits {args.min_duration:g}-{args.max_duration:g}s "
             f"(available total: {available:.1f}s)")

_, count, target_total = min(candidates)
scenes = all_scenes[:count]
auds = cached_auds[:count]
durs = durations[:count]

out_path = Path(args.out)
ass_path = out_path.with_suffix(".ass")
workdir_path = out_path.with_name(out_path.stem + "_tmp")
for path in (out_path, ass_path, workdir_path):
    if path.exists():
        sys.exit(f"Refusing to overwrite existing preview output: {path}")
out_path.parent.mkdir(parents=True, exist_ok=True)

align_animation_timing(scenes, durs)

stage = Stage(sb["characters"], scenes)

# Build timeline for the selected cached scenes
_, seg, starts, D, total = render.timeline(auds)
print(f"[test]  {len(scenes)} cached scenes, total {total:.1f}s "
      f"(target selection {target_total:.1f}s)")

# Captions
ass = str(ass_path).replace("\\", "/")
captions.build_ass(
    captions.scene_words([s["narration"] for s in scenes], starts, durs, audio.PRE),
    ass
)

render.render(stage, auds, scenes, str(out_path),
              ass_path=ass, workdir=str(workdir_path), music_dir="music")

print(f"\n[done]  {out_path}")
print(f"        {total:.1f}s  |  {out_path.stat().st_size // 1024} KB")
