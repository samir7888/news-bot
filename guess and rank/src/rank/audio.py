"""Audio for the Shorts: background music + event SFX, mixed to -14 LUFS.

SFX are synthesised with ffmpeg (no licensing worries) and placed with numpy,
so 70+ events don't turn into a giant ffmpeg filter graph.
"""
from __future__ import annotations

import random
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 48000
FF = shutil.which("ffmpeg") or "ffmpeg"

SFX_RECIPES = {
    # airy swish for camera flights
    "whoosh": "anoisesrc=color=pink:d=0.6:a=0.55:seed=3,highpass=f=350,lowpass=f=5200,"
              "afade=t=in:d=0.32:curve=exp,afade=t=out:st=0.32:d=0.28",
    # bigger swoop for the opening zoom from space
    "swoop": "anoisesrc=color=brown:d=1.6:a=0.8:seed=5,highpass=f=120,lowpass=f=3000,"
             "afade=t=in:d=1.1:curve=exp,afade=t=out:st=1.1:d=0.5",
    # soft pop when a flag lands
    "pop": "aevalsrc='0.75*sin(2*PI*(540-320*t)*t)*exp(-16*t)':d=0.32:s=48000",
    # deep impact for the top 3
    "impact": "aevalsrc='0.9*sin(2*PI*(62-26*t)*t)*exp(-3.6*t)+0.25*sin(2*PI*124*t)*exp(-7*t)':d=1.3:s=48000",
    # short tick (guess countdown re-use)
    "tick": "aevalsrc='0.5*sin(2*PI*1800*t)*exp(-60*t)':d=0.08:s=48000",
}


def _synth(name: str, out: Path) -> np.ndarray:
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        subprocess.run([FF, "-y", "-loglevel", "error", "-f", "lavfi", "-i", SFX_RECIPES[name],
                        "-ac", "1", "-ar", str(SR), str(out)], check=True)
    with wave.open(str(out)) as w:
        raw = w.readframes(w.getnframes())
        width = w.getsampwidth()
    dt = {2: np.int16, 4: np.int32}[width]
    return np.frombuffer(raw, dtype=dt).astype(np.float32) / float(np.iinfo(dt).max)


def build_sfx_wav(events: list[tuple[float, str, float]], duration: float, out: Path, cache: Path) -> Path:
    """events: (time_sec, sfx_name, gain)."""
    buf = np.zeros(int(duration * SR) + SR, dtype=np.float32)
    clips = {}
    for t, name, gain in events:
        if name not in clips:
            clips[name] = _synth(name, cache / f"{name}.wav")
        c = clips[name] * gain
        i = max(0, int(t * SR))
        j = min(len(buf), i + len(c))
        buf[i:j] += c[: j - i]
    peak = float(np.max(np.abs(buf))) or 1.0
    if peak > 0.95:
        buf *= 0.95 / peak
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((buf[: int(duration * SR)] * 32767).astype(np.int16).tobytes())
    return out


def rank_sfx_events(manifest: dict) -> list[tuple[float, str, float]]:
    ev = []
    for k, it in enumerate(manifest["items"]):
        if k == 0:
            ev.append((0.0, "swoop", 0.55))
        else:
            ev.append((it["travel_start"] + 0.05, "whoosh", 0.42 if it["rank"] > 10 else 0.5))
        ev.append((it["arrive"] - 0.04, "pop", 0.38))
        if it["rank"] <= 3:
            ev.append((it["arrive"] - 0.02, "impact", 0.75 if it["rank"] == 1 else 0.6))
    return ev


def pick_music(music_dir: Path, seed: str) -> Path | None:
    tracks = sorted(p for p in music_dir.glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"}
                    and "placeholder" not in p.name.lower())
    if not tracks:
        return None
    return random.Random(seed).choice(tracks)


def final_mix(video_in: Path, music: Path | None, sfx_wav: Path | None, out: Path,
              music_vol: float = 0.5, music_offset: float = 0.0) -> Path:
    """Music (looped, faded) + SFX with light ducking, loudness-normalised to -14 LUFS."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(video_in)], capture_output=True, text=True).stdout.strip() or 0)
    inputs = [FF, "-y", "-loglevel", "error", "-i", str(video_in)]
    parts, idx = [], 1
    mlabel = slabel = None
    if music and music.exists():
        inputs += ["-stream_loop", "-1", "-ss", f"{music_offset:.2f}", "-i", str(music)]
        parts.append(f"[{idx}:a]aresample={SR},atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.35,afade=t=out:st={max(0, dur - 1.8):.3f}:d=1.8,aformat=channel_layouts=stereo,volume={music_vol}[m0]")
        mlabel = "m0"; idx += 1
    if sfx_wav and sfx_wav.exists():
        inputs += ["-i", str(sfx_wav)]
        parts.append(f"[{idx}:a]aresample={SR},aformat=channel_layouts=stereo,asplit=2[s0][sc]")
        slabel = "s0"; idx += 1
    if mlabel and slabel:
        parts.append(f"[{mlabel}][sc]sidechaincompress=threshold=0.05:ratio=3:attack=8:release=250[md]")
        parts.append(f"[md][{slabel}]amix=inputs=2:normalize=0[mx]")
    elif mlabel:
        parts.append(f"[{mlabel}]anull[mx]")
    elif slabel:
        parts.append(f"[{slabel}]anull[mx]")
    else:
        shutil.copy(video_in, out)
        return out
    parts.append("[mx]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    cmd = inputs + ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{dur:.3f}", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    return out


def famous_sfx_events(manifest: dict) -> list[tuple[float, str, float]]:
    """Whoosh per flight, a pop for every sticker that pops out, impact on the finale country."""
    ev = []
    items = manifest["items"]
    for k, it in enumerate(items):
        ev.append((0.0, "swoop", 0.5) if k == 0 else (it["travel_start"] + 0.05, "whoosh", 0.4))
        for j, _ in enumerate(it["people"]):
            ev.append((it["arrive"] + 0.08 + j * 0.13, "pop", 0.45))
        if k == len(items) - 1:
            ev.append((it["arrive"] - 0.02, "impact", 0.7))
    return ev
