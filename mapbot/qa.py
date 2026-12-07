"""Quality gate: contact sheet + storyboard/layout checks.

Usage:
    py -3.12 -m mapbot.qa --storyboard work/storyboard.json --video work/final.mp4 \
        --audio-dir work/aud --out work/qa
"""
import argparse
import json
import math
import os
import re
import subprocess
from pathlib import Path

from . import storyboard
from .maps import (W, H, SAFE_X, SAFE_Y, CAPTION_TOP, MIN_LABEL, MIN_SUB, MIN_TITLE,
                   reset_text, TEXT_BOXES)
from .stage import Stage


# --------------------------------------------------------------------------- checks
def check_intents(sb):
    problems = []
    for i, sc in enumerate(sb.get("scenes", [])):
        intent = sc.get("visual_intent")
        if intent not in storyboard.INTENTS:
            problems.append(f"scene {i + 1}: missing/invalid visual_intent {intent!r}")
    return problems


def check_puppets(sb):
    problems = []
    stories = [(i, sc) for i, sc in enumerate(sb.get("scenes", [])) if sc.get("kind") == "story"]
    if len(stories) > storyboard.MAX_STORY_SCENES:
        problems.append(f"{len(stories)} puppet scenes (max {storyboard.MAX_STORY_SCENES})")
    for i, sc in stories:
        event = str(sc.get("story_event", "") or "")
        if not storyboard.STORY_EVENT_RE.search(event):
            problems.append(f"scene {i + 1}: puppet scene lacks a concrete event {event!r}")
        if storyboard.STORY_BANNED.search(sc.get("narration", "")):
            problems.append(f"scene {i + 1}: puppet scene narration is statistical/ideological")
        expected = storyboard._event_bg(event)
        if expected and sc.get("bg", {}).get("type") not in (expected,):
            problems.append(f"scene {i + 1}: background {sc.get('bg', {}).get('type')} does not match event")
        if sc.get("bg", {}).get("type") == "city" and expected is None:
            problems.append(f"scene {i + 1}: puppet scene uses a generic street")
    return problems


def scene_durations(sb, audio_dir):
    n = len(sb.get("scenes", []))
    if audio_dir and os.path.isdir(audio_dir):
        from . import render
        paths = sorted(str(p) for p in Path(audio_dir).glob("voice*.mp3"))
        if len(paths) == n:
            try:
                _durs, _seg, _starts, D, total = render.timeline(paths)
                return D, total
            except Exception as exc:
                print(f"[qa] could not read audio durations: {exc}")
    return [4.5] * n, 4.5 * n


def _overlap(a, b):
    ix = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    iy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    if ix <= 8 or iy <= 8:
        return 0.0
    area_a = max(1.0, (a["x1"] - a["x0"]) * (a["y1"] - a["y0"]))
    area_b = max(1.0, (b["x1"] - b["x0"]) * (b["y1"] - b["y0"]))
    return (ix * iy) / min(area_a, area_b)


def check_layout(stage, sb, D, sample_step=0.75):
    """Render sampled frames and inspect the recorded text boxes."""
    from itertools import combinations
    problems = []
    for i, sc in enumerate(sb.get("scenes", [])):
        d = max(1.0, float(D[i]) if i < len(D) else 4.5)
        reported = set()
        times = sorted({min(d - 0.2, max(0.3, t)) for t in
                        (d * 0.25, d * 0.55, d - 0.8)} |
                       {min(d - 0.2, 0.4 + k * sample_step) for k in range(int(d / sample_step) + 1)})
        for t in times:
            try:
                reset_text()
                stage.frame(i, t, d)
                boxes = list(TEXT_BOXES)
            except Exception as exc:
                problems.append(f"scene {i + 1}: render failed at {t:.1f}s: {exc}")
                break
            for box in boxes:
                role, size = box.get("role", ""), box.get("size", 0)
                floor = MIN_TITLE if role == "title" else MIN_LABEL if role in ("label", "card", "card-label") else MIN_SUB
                if size < floor:
                    key = ("size", role, box.get("text"))
                    if key not in reported:
                        reported.add(key)
                        problems.append(f"scene {i + 1}: {role} {box.get('text')!r} is {size}px (<{floor})")
                if box.get("x0", 0) < SAFE_X - 2 or box.get("x1", 0) > W - SAFE_X + 2:
                    key = ("x", role, box.get("text"))
                    if key not in reported:
                        reported.add(key)
                        problems.append(f"scene {i + 1}: {role} {box.get('text')!r} outside side safe area")
                if box.get("y0", 0) < SAFE_Y - 2 or box.get("y1", 0) > CAPTION_TOP + 2:
                    key = ("y", role, box.get("text"))
                    if key not in reported:
                        reported.add(key)
                        problems.append(f"scene {i + 1}: {role} {box.get('text')!r} outside vertical safe area")
            for a, b in combinations(boxes, 2):
                if _overlap(a, b) > 0.22:
                    key = ("overlap",) + tuple(sorted((a.get("text", ""), b.get("text", ""))))
                    if key not in reported:
                        reported.add(key)
                        problems.append(f"scene {i + 1}: text overlap {a.get('text')!r} / {b.get('text')!r}")
    return problems


def check_motion(stage, sb, D, max_static=2.5):
    """Compare frames ~max_static seconds apart to catch frozen views."""
    problems = []
    try:
        import numpy as np
    except Exception:
        return problems
    for i, sc in enumerate(sb.get("scenes", [])):
        d = float(D[i]) if i < len(D) else 4.5
        if d < max_static + 0.3:
            continue
        try:
            a = stage.frame(i, 0.2, d).astype(np.int16)
            b = stage.frame(i, max_static, d).astype(np.int16)
            diff = float(np.abs(a - b).mean())
        except Exception as exc:
            problems.append(f"scene {i + 1}: motion sample failed: {exc}")
            continue
        if diff < 1.2:
            problems.append(f"scene {i + 1} ({sc.get('kind')}): static for >{max_static}s (diff {diff:.2f})")
    return problems


# --------------------------------------------------------------------------- contact sheet
def _label(draw, x, y, text):
    draw.text((x + 4, y + 3), text, fill=(255, 214, 0))


def contact_sheet_from_video(video, out, step=2.0):
    from PIL import Image, ImageDraw
    frames = out / "_frames"
    frames.mkdir(parents=True, exist_ok=True)
    for old in frames.glob("f_*.jpg"):
        old.unlink()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video,
                    "-vf", f"fps=1/{step:g},scale=216:384", str(frames / "f_%03d.jpg")], check=True)
    files = sorted(frames.glob("f_*.jpg"))
    if not files:
        return None
    cols, cw, ch, pad, lab = 6, 216, 384, 10, 24
    rows = math.ceil(len(files) / cols)
    sheet = Image.new("RGB", (cols * (cw + pad) + pad, rows * (ch + pad + lab) + pad), (10, 14, 22))
    draw = ImageDraw.Draw(sheet)
    for i, f in enumerate(files):
        r, c = divmod(i, cols)
        x, y = pad + c * (cw + pad), pad + r * (ch + pad + lab)
        sheet.paste(Image.open(f).convert("RGB"), (x, y + lab))
        _label(draw, x, y, f"{i * step:.0f}s")
    path = out / "contact_sheet.jpg"
    sheet.save(path, quality=88)
    return path


def contact_sheet_from_stage(stage, sb, D, out, step=2.0):
    from PIL import Image, ImageDraw
    n = len(sb.get("scenes", []))
    total = sum(max(1.0, float(d)) for d in D)
    stamps = []
    t = 0.0
    while t < total:
        stamps.append(t)
        t += step
    cols, cw, ch, pad, lab = 6, 216, 384, 10, 24
    rows = math.ceil(len(stamps) / cols)
    sheet = Image.new("RGB", (cols * (cw + pad) + pad, rows * (ch + pad + lab) + pad), (10, 14, 22))
    draw = ImageDraw.Draw(sheet)
    starts, acc = [], 0.0
    for d in D:
        starts.append(acc)
        acc += max(1.0, float(d))
    for i, ts in enumerate(stamps):
        cur = max(j for j, s in enumerate(starts) if s <= ts + 1e-6)
        lt = min(ts - starts[cur], max(0.1, float(D[cur]) - 0.1))
        img = stage.frame(cur, lt, float(D[cur]))
        im = Image.fromarray(img).resize((cw, ch))
        r, c = divmod(i, cols)
        x, y = pad + c * (cw + pad), pad + r * (ch + pad + lab)
        sheet.paste(im, (x, y + lab))
        _label(draw, x, y, f"{ts:.0f}s")
    path = out / "contact_sheet.jpg"
    sheet.save(path, quality=88)
    return path


# --------------------------------------------------------------------------- main
def run(storyboard_path="work/storyboard.json", video="work/final.mp4",
        audio_dir="work/aud", out="work/qa"):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    sb = json.loads(Path(storyboard_path).read_text(encoding="utf-8"))
    scenes = sb.get("scenes", [])
    D, _total = scene_durations(sb, audio_dir)
    stage = Stage(sb.get("characters", {}), scenes)

    problems = []
    problems += check_intents(sb)
    problems += check_puppets(sb)
    problems += check_layout(stage, sb, D)
    problems += check_motion(stage, sb, D)

    if video and Path(video).exists():
        sheet = contact_sheet_from_video(video, out)
    else:
        sheet = contact_sheet_from_stage(stage, sb, D, out)

    report = {
        "storyboard": str(storyboard_path),
        "video": str(video),
        "scenes": len(scenes),
        "contact_sheet": str(sheet) if sheet else None,
        "problems": problems,
    }
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"[qa] {len(scenes)} scenes, {len(problems)} problem(s)")
    for p in dict.fromkeys(problems):
        print("  !", p)
    if sheet:
        print(f"[qa] contact sheet: {sheet}")
    print(f"[qa] report: {out / 'report.json'}")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--storyboard", default="work/storyboard.json")
    ap.add_argument("--video", default="work/final.mp4")
    ap.add_argument("--audio-dir", default="work/aud")
    ap.add_argument("--out", default="work/qa")
    a = ap.parse_args()
    report = run(a.storyboard, a.video, a.audio_dir, a.out)
    raise SystemExit(1 if report["problems"] else 0)


if __name__ == "__main__":
    main()
