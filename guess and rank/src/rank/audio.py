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

ASSETS = Path(__file__).resolve().parents[2] / "assets" / "sfx"   # meme/ (real clips) + synth/ (generated)

# Meme clips are used ONLY where their meaning fits - never randomly:
MEME_FOR = {
    "celebrate": "chin_tapak_dum_dum",   # #1 reveal / grand finale: the fun "mass entry" hype jingle
    "surprise": "aayein",                # "huh?!" - only for a placement the AI flagged as genuinely surprising
    "fail": "moye_moye",                 # sad hook - "most people get this wrong" (the impossible quiz question)
}
MAX_SURPRISES = 2                        # per video; usually 0-1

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


def _asset(name: str) -> Path | None:
    for sub in ("meme", "synth"):
        p = ASSETS / sub / f"{name}.wav"
        if p.exists():
            return p
    return None


def _synth(name: str, out: Path) -> np.ndarray:
    asset = _asset(name)
    if asset is not None:                    # ready-made clip from assets/sfx (meme/ or synth/)
        out = asset
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
    if asset is None and not out.exists():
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
    """Whoosh per flight, pop per landing, a chime when the tier steps up, a boom on #3/#2.
    #1 gets the full treatment: riser -> bass drop on the landing, then the celebration jingle on its own. A 'huh?!' reaction only on placements the AI flagged as surprising (max MAX_SURPRISES)."""
    ev = []
    items = manifest["items"]
    surprises = 0
    for k, it in enumerate(items):
        if k == 0:
            ev.append((0.0, "swoop", 0.55))
        else:
            ev.append((it["travel_start"] + 0.05, "whoosh", 0.5 if it["rank"] > 10 else 0.6))
        ev.append((it["arrive"] - 0.04, "pop", 0.55))
        if k > 0 and it.get("tier", 0) > items[k - 1].get("tier", 0):
            ev.append((it["arrive"] + 0.05, "ding", 0.45))                    # entering a higher tier
        if it["rank"] in (2, 3):
            ev.append((it["arrive"] - 0.02, "boom", 0.8))
        elif it["rank"] == 1:
            ev.append((it["arrive"] - 0.70, "bassdrop", 0.9))                 # drop lands exactly on arrival
            ev.append((it["arrive"] + 0.30, MEME_FOR["celebrate"], 1.0))      # then the jingle, nothing on top of it
        if it.get("surprise") and surprises < MAX_SURPRISES and it["rank"] != 1:
            surprises += 1
            ev.append((it["arrive"] + 0.14, MEME_FOR["surprise"], 1.0))
    return ev


AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".ogg", ".aac"}


def _tracks(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*") if p.is_file() and p.suffix.lower() in AUDIO_SUFFIXES
                  and "placeholder" not in p.name.lower())


def pick_music(music_dir: Path, seed: str, kind: str | None = None) -> Path | None:
    """A track inside assets/music/<kind>/ is made for THAT video type only (e.g. a song cut to fit one
    video) and is never used for another type. shared/ and loose files in assets/music suit every type.
    A kind with its own track prefers it (80%); otherwise a shared one. If nothing fits at all (no shared
    tracks, no own tracks) any track is better than silence."""
    own = _tracks(music_dir / kind) if kind else []
    universal = _tracks(music_dir / "shared") + _tracks(music_dir)
    rnd = random.Random(seed)
    if own and (not universal or rnd.random() < 0.8):
        return rnd.choice(own)
    if universal:
        return rnd.choice(universal)
    anything = [t for d in sorted(music_dir.glob("*")) if d.is_dir() for t in _tracks(d)]
    return rnd.choice(anything) if anything else None


def _duration(path: Path) -> float:
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(path)], capture_output=True, text=True).stdout.strip())
    except ValueError:
        return 0.0


def music_fit_filter(music_s: float, video_s: float) -> str:
    """ffmpeg filter that slows a track that is up to 12% shorter than the video so it just fits
    (pitch is preserved); '' when it should simply loop / be trimmed instead."""
    if music_s > 0 and video_s > 0 and 0.88 <= music_s / video_s < 0.999:
        return f"atempo={music_s / video_s:.5f},"
    return ""


def final_mix(video_in: Path, music: Path | None, sfx_wav, out: Path,
              music_vol: float = 0.5, music_offset: float = 0.0) -> Path:
    """Music (fitted/looped, faded) + SFX (one wav or a list) with ducking, loudness-normalised to -14 LUFS.
    A track a little shorter than the video (up to 12%) is slowed slightly to fit instead of looping, so
    the song never restarts mid-video."""
    sfx_list = [Path(x) for x in ([] if sfx_wav is None else sfx_wav if isinstance(sfx_wav, (list, tuple)) else [sfx_wav])
                if x and Path(x).exists()]
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(video_in)], capture_output=True, text=True).stdout.strip() or 0)
    inputs = [FF, "-y", "-loglevel", "error", "-i", str(video_in)]
    parts, idx = [], 1
    mlabel = slabel = None
    if music and music.exists():
        inputs += ["-stream_loop", "-1", "-ss", f"{music_offset:.2f}", "-i", str(music)]
        fit = music_fit_filter(_duration(music) - music_offset, dur)
        parts.append(f"[{idx}:a]aresample={SR},{fit}atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d=0.35,afade=t=out:st={max(0, dur - 1.8):.3f}:d=1.8,aformat=channel_layouts=stereo,volume={music_vol}[m0]")
        mlabel = "m0"; idx += 1
    if sfx_list:
        ins = []
        for f in sfx_list:
            inputs += ["-i", str(f)]
            ins.append(f"[{idx}:a]aresample={SR},aformat=channel_layouts=stereo[x{idx}]")
            idx += 1
        parts += ins
        joined = "".join(f"[x{i}]" for i in range(idx - len(sfx_list), idx))
        parts.append(f"{joined}amix=inputs={len(sfx_list)}:normalize=0,asplit=2[s0][sc]" if len(sfx_list) > 1
                     else f"{joined}anull,asplit=2[s0][sc]")
        slabel = "s0"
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
    """Whoosh per flight, a pop for every sticker, a chime when a country brings 3 stars.
    The grand finale (most iconic country, last) gets a boom, then the celebration jingle on its own."""
    ev = []
    items = manifest["items"]
    for k, it in enumerate(items):
        ev.append((0.0, "swoop", 0.5) if k == 0 else (it["travel_start"] + 0.05, "whoosh", 0.55))
        for j, _ in enumerate(it["people"]):
            ev.append((it["arrive"] + 0.08 + j * 0.13, "pop", 0.6))
        if len(it["people"]) >= 3 and k != len(items) - 1:
            ev.append((it["arrive"] + 0.08 + 2 * 0.13 + 0.05, "ding", 0.4))
        if k == len(items) - 1:
            ev.append((it["arrive"] - 0.02, "boom", 0.8))
            ev.append((it["arrive"] + 0.30, MEME_FOR["celebrate"], 1.0))      # the jingle on its own
    return ev


def guess_extra_events(manifest: dict, reveals: list[float]) -> list[tuple[float, str, float]]:
    """Guess video: the sad 'most people get this wrong' hook on the impossible question's reveal,
    a boom on the last answer. Nothing else - normal questions keep only the standard sounds."""
    ev = []
    qs = manifest["questions"]
    for i, q in enumerate(qs):
        if i >= len(reveals):
            break
        if q.get("difficulty") == "impossible":
            ev.append((reveals[i] + 0.45, MEME_FOR["fail"], 1.0))
        if i == len(qs) - 1:
            ev.append((reveals[i], "boom", 0.6))
    return ev
