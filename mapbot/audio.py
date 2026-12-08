"""Audio: voice track assembly, procedural SFX, and music mix with ducking."""
import math, os, random, subprocess, wave
from pathlib import Path
from .voice import duration

PRE, POST = 0.30, 0.20
SR = 44100

try:
    import numpy as np
except Exception:  # pragma: no cover - numpy is a hard dependency of the renderer
    np = None


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-800:])


def build_voice_track(audio_paths, seg_lens, workdir):
    os.makedirs(workdir, exist_ok=True)
    padded = []
    for i, (a, seg) in enumerate(zip(audio_paths, seg_lens)):
        o = os.path.join(workdir, f"pad{i:02d}.wav")
        run(["ffmpeg", "-y", "-v", "error", "-i", a, "-af",
             f"aformat=sample_rates=44100:channel_layouts=stereo,adelay={int(PRE*1000)}|{int(PRE*1000)},"
             f"apad=whole_dur={seg:.3f}", "-t", f"{seg:.3f}", o])
        padded.append(o)
    lst = os.path.join(workdir, "voice_list.txt")
    with open(lst, "w") as f:
        for p in padded:
            f.write(f"file '{os.path.abspath(p)}'\n")
    out = os.path.join(workdir, "voice_full.wav")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    return out


def pick_music(music_dir="music"):
    directory = Path(music_dir)
    if not directory.is_absolute():
        directory = Path(__file__).resolve().parents[1] / directory
    if not directory.is_dir():
        raise FileNotFoundError(f"Background music directory not found: {directory}")
    tracks = sorted(
        path for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"}
    )
    if not tracks:
        raise FileNotFoundError(f"No supported background music tracks found in: {directory}")
    track = random.choice(tracks)
    safe_name = track.name.encode("ascii", "backslashreplace").decode("ascii")
    print(f"[audio] background music: {safe_name}")
    return str(track)


# --------------------------------------------------------------------------- SFX
def _pop():
    """A short, bright UI pop used when a label/card/counter lands."""
    n = int(0.14 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    env = np.exp(-t * 30.0)
    tone = np.sin(2 * np.pi * (820.0 - 2400.0 * t) * t)
    click = np.sin(2 * np.pi * 1700.0 * t) * np.exp(-t * 90.0) * 0.45
    return (0.55 * env * (tone + click)).astype(np.float32)


def _whoosh():
    """Filtered noise sweep used on scene transitions."""
    n = int(0.48 * SR)
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n).astype(np.float32)
    out = np.empty(n, dtype=np.float32)
    y = 0.0
    for i in range(n):
        coef = 0.015 + 0.55 * (i / n)          # opening low-pass sweep
        y += coef * (noise[i] - y)
        out[i] = y
    t = np.arange(n, dtype=np.float32) / SR
    env = np.sin(np.pi * np.clip(t / 0.48, 0.0, 1.0)) ** 1.6
    return (0.65 * out * env).astype(np.float32)


def build_sfx_track(events, total, workdir):
    """Render (time_seconds, "pop"|"whoosh") events to a stereo wav.

    Returns None when there is nothing to play (or numpy is unavailable).
    """
    if np is None or not events:
        return None
    os.makedirs(workdir, exist_ok=True)
    n = int(math.ceil(total * SR))
    if n <= 0:
        return None
    buf = np.zeros(n, dtype=np.float32)
    cache = {"pop": _pop(), "whoosh": _whoosh()}
    last_pop = -9.0
    for when, kind in sorted(events, key=lambda e: e[0]):
        snd = cache.get(kind)
        if snd is None:
            continue
        when = float(when)
        if when < 0 or when >= total:
            continue
        if kind == "pop":
            if when - last_pop < 0.26:          # don't machine-gun the pops
                continue
            last_pop = when
        i0 = int(when * SR)
        seg = snd[:n - i0]
        buf[i0:i0 + len(seg)] += seg
    buf = np.tanh(buf * 1.1) * 0.85
    stereo = np.repeat(buf[:, None], 2, axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    out = os.path.join(workdir, "sfx.wav")
    with wave.open(out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return out


def audio_inputs_and_filter(voice, total, music_dir="music", sfx=None):
    """Returns (extra ffmpeg input args after the video input, filter_complex string)."""
    music = pick_music(music_dir)
    inputs = ["-i", voice]
    next_idx = 2
    music_idx = None
    if music:
        mdur = duration(music)
        start = random.uniform(0, max(0.0, mdur - total - 1))
        inputs += ["-ss", f"{start:.2f}", "-i", music]
        music_idx = next_idx
        next_idx += 1
    sfx_idx = None
    if sfx:
        inputs += ["-i", sfx]
        sfx_idx = next_idx
        next_idx += 1

    parts = []
    if music_idx:
        parts.append(f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=0:{total:.3f},asplit=2[v1][v2]")
        parts.append(f"[{music_idx}:a]aloop=loop=-1:size=2000000000,atrim=0:{total:.3f},volume=0.55,"
                     f"afade=t=in:d=1.5,afade=t=out:st={max(0, total - 2.5):.2f}:d=2.5[m]")
        parts.append("[m][v2]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=400[duck]")
        tail = "[v1][duck]"
        count = 2
    else:
        label = "[v1]" if sfx_idx else "[a]"
        parts.append(f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=0:{total:.3f}{label}")
        tail = "[v1]"
        count = 1

    if sfx_idx:
        parts.append(f"[{sfx_idx}:a]volume=0.55[sfx]")
        tail += "[sfx]"
        count += 1

    if count == 1:
        return inputs, ";".join(parts)
    parts.append(f"{tail}amix=inputs={count}:duration=first:normalize=0,alimiter=limit=0.95[a]")
    return inputs, ";".join(parts)
