"""Pre-upload QA gate (ported from GeoStory's qa.py): contact sheet, dark /
frozen frame detection, loudness and duration. A broken WebGL render (black
frames) or a silent mix never gets uploaded."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image


def contact_sheet(frames: list[Path], out: Path, cols: int = 6, tw: int = 240) -> Path:
    pick = [frames[int(i * (len(frames) - 1) / 23)] for i in range(24)] if len(frames) > 24 else frames
    im0 = Image.open(pick[0]); th = int(tw * im0.height / im0.width)
    rows = (len(pick) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * th))
    for i, p in enumerate(pick):
        sheet.paste(Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS), ((i % cols) * tw, (i // cols) * th))
    sheet.save(out, quality=88)
    return out


def run_qa(video: Path, qa_dir: Path, expect_duration: float) -> dict:
    frames = sorted(qa_dir.glob("f_*.jpg"))
    rep: dict = {"frames_checked": len(frames)}
    if not frames:
        raise RuntimeError("QA: no sampled frames")
    means, frozen, prev = [], 0, None
    for p in frames:
        a = np.asarray(Image.open(p).convert("L").resize((108, 192)), dtype=np.float32)
        means.append(float(a.mean()))
        if prev is not None and float(np.abs(a - prev).mean()) < 0.15:
            frozen += 1
        prev = a
    dark = sum(m < 8 for m in means)
    rep.update(dark_frames=dark, frozen_pairs=frozen, mean_luma=round(float(np.mean(means)), 1))
    rep["contact_sheet"] = str(contact_sheet(frames, qa_dir.parent / (video.stem + "_qa.jpg")))
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)
    rep["lufs"] = float(m[-1]) if m else None
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True).stdout.strip()
    rep["duration"] = float(d or 0)
    problems = []
    if dark > len(frames) * 0.2:
        problems.append(f"{dark}/{len(frames)} dark frames (WebGL failed?)")
    if frozen > len(frames) * 0.5:
        problems.append(f"{frozen} frozen frame pairs (animation not advancing?)")
    if rep["lufs"] is None or rep["lufs"] < -24:
        problems.append(f"audio too quiet/missing ({rep['lufs']} LUFS)")
    if abs(rep["duration"] - expect_duration) > 1.5:
        problems.append(f"duration {rep['duration']:.1f}s, expected {expect_duration:.1f}s")
    rep["problems"] = problems
    print("[qa]", rep)
    if problems:
        raise RuntimeError("QA failed: " + "; ".join(problems))
    return rep
