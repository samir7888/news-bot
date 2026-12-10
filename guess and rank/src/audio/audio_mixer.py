from __future__ import annotations
import shutil
import subprocess
from pathlib import Path
from typing import Optional
from src.utils.logger import get_logger

logger = get_logger(__name__)

def _ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


# ---------------------------------------------------------------------------
# Timeline helpers (mirror of the JS buildTimeline / getQuestionWindow logic)
# ---------------------------------------------------------------------------

def _build_timeline(manifest: dict) -> dict:
    cfg = manifest["config"]
    total = float(cfg["video"]["duration"])
    n = int(cfg["video"]["question_count"])
    vis = cfg.get("visuals", {})
    intro  = 2.0 if vis.get("show_globe_intro", True) else 0.0
    outro  = 3.0 if vis.get("show_final_score", True) else 1.0
    sub    = 1.5 if vis.get("show_subscribe_reminder", True) else 0.0
    available = max(n * 2.5, total - intro - outro - sub)
    per_q = available / n
    countdown_s = min(2.2, per_q * 0.5)
    reveal_hold = max(0.8, per_q - 1.0 - countdown_s)
    settle_s    = per_q - countdown_s - reveal_hold
    mid = n // 2
    return dict(total=total, n=n, intro=intro, outro=outro, sub=sub,
                per_q=per_q, countdown_s=countdown_s, reveal_hold=reveal_hold,
                settle_s=settle_s, mid=mid)


def _question_window(tl: dict, i: int) -> dict:
    t = tl["intro"]
    for j in range(i):
        if j == tl["mid"] and tl["sub"] > 0:
            t += tl["sub"]
        t += tl["per_q"]
    if i == tl["mid"] and tl["sub"] > 0:
        t += tl["sub"]
    start       = t
    settle_end  = start + tl["settle_s"]
    countdown_end = settle_end + tl["countdown_s"]
    end         = start + tl["per_q"]
    return dict(start=start, settle_end=settle_end,
                countdown_end=countdown_end, end=end)


def compute_sfx_timestamps(manifest: dict) -> dict[str, list[float]]:
    """Return two lists of absolute timestamps (seconds):
       - 'ticks':  one tick per countdown second (3 ticks per question)
       - 'reveal': moment each country name appears
    """
    tl = _build_timeline(manifest)
    n  = tl["n"]
    step = tl["countdown_s"] / 3.0
    ticks:  list[float] = []
    reveals: list[float] = []
    for i in range(n):
        w = _question_window(tl, i)
        # three ticks at the start of each countdown second
        for k in range(3):
            ticks.append(w["settle_end"] + k * step)
        reveals.append(w["countdown_end"])
    return {"ticks": ticks, "reveals": reveals}


# ---------------------------------------------------------------------------
# SFX synthesis
# ---------------------------------------------------------------------------

def _generate_tick_sound(out_path: Path, duration: float = 0.07) -> Path:
    """Short, punchy sine blip — like a clock tick."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        return out_path
    cmd = [
        _ffmpeg(), "-y",
        "-f", "lavfi",
        "-i", f"sine=frequency=880:duration={duration}",
        "-af", f"afade=t=out:st=0:d={duration},volume=0.9",
        "-c:a", "pcm_s16le", str(out_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        logger.warning("tick sound gen failed: " + r.stderr[-300:])
    return out_path


def _generate_reveal_sound(out_path: Path, duration: float = 0.4) -> Path:
    """Bright 'ding' — two harmonics, quick decay."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        return out_path
    cmd = [
        _ffmpeg(), "-y",
        "-f", "lavfi", "-i", f"sine=frequency=1047:duration={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=1319:duration={duration}",
        "-filter_complex",
        f"[0:a]volume=0.55[a0];"
        f"[1:a]volume=0.35[a1];"
        f"[a0][a1]amix=inputs=2:duration=first,"
        f"afade=t=out:st=0.05:d={duration - 0.05}[aout]",
        "-map", "[aout]",
        "-c:a", "pcm_s16le", str(out_path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        logger.warning("reveal sound gen failed: " + r.stderr[-300:])
    return out_path


def build_sfx_track(timestamps: dict[str, list[float]], total_duration: float,
                    sfx_dir: Path, out_path: Path,
                    tick_vol: float = 0.65,
                    reveal_vol: float = 0.85) -> Optional[Path]:
    """Synthesize a silent track of `total_duration` seconds and stamp each
    SFX at the given timestamps using ffmpeg adelay + amix."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sfx_dir.mkdir(parents=True, exist_ok=True)

    tick_wav   = sfx_dir / "tick.wav"
    reveal_wav = sfx_dir / "reveal.wav"
    _generate_tick_sound(tick_wav)
    _generate_reveal_sound(reveal_wav)

    if not tick_wav.exists() or not reveal_wav.exists():
        logger.warning("SFX generation failed; skipping sound effects track.")
        return None

    ticks   = timestamps.get("ticks",   [])
    reveals = timestamps.get("reveals", [])

    # Build an ffmpeg filtergraph that:
    #  1. Creates one input stream per SFX event (each with the right delay)
    #  2. amix everything into a single mono stream of `total_duration`
    inputs: list[str] = []
    filter_parts: list[str] = []
    stream_labels: list[str] = []

    idx = 0
    for t in ticks:
        if t < 0 or t >= total_duration:
            continue
        delay_ms = int(round(t * 1000))
        label = f"t{idx}"
        inputs += ["-i", str(tick_wav)]
        filter_parts.append(
            f"[{idx}:a]volume={tick_vol},adelay={delay_ms}|{delay_ms}[{label}]"
        )
        stream_labels.append(f"[{label}]")
        idx += 1

    for t in reveals:
        if t < 0 or t >= total_duration:
            continue
        delay_ms = int(round(t * 1000))
        label = f"r{idx}"
        inputs += ["-i", str(reveal_wav)]
        filter_parts.append(
            f"[{idx}:a]volume={reveal_vol},adelay={delay_ms}|{delay_ms}[{label}]"
        )
        stream_labels.append(f"[{label}]")
        idx += 1

    if not stream_labels:
        logger.info("No SFX events within video duration; skipping SFX track.")
        return None

    n_streams = len(stream_labels)
    streams_joined = "".join(stream_labels)
    filter_parts.append(
        f"{streams_joined}amix=inputs={n_streams}:duration=first:dropout_transition=0,"
        f"apad=pad_dur={total_duration}[sfxout]"
    )
    filter_complex = ";".join(filter_parts)

    cmd = (
        [_ffmpeg(), "-y"]
        + inputs
        + [
            "-filter_complex", filter_complex,
            "-map", "[sfxout]",
            "-t", str(total_duration),
            "-c:a", "pcm_s16le",
            str(out_path),
        ]
    )
    logger.info(f"Building SFX track ({n_streams} events) → {out_path}")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        logger.warning("SFX track build failed: " + r.stderr[-600:])
        return None
    return out_path

def has_audio_stream(path: str | Path) -> bool:
    ffprobe = shutil.which("ffprobe") or "ffprobe"
    cmd = [ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return "audio" in r.stdout.lower()
    except Exception:
        return False

def ensure_placeholder_music(out_path: str | Path, duration: int = 45) -> Path:
    """Generate a simple original synthetic background track (placeholder) if no music provided."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists() and out_path.stat().st_size > 1000:
        return out_path
    # Simple ambient pad + light pulse using ffmpeg filters (original, generated)
    cmd = [
        _ffmpeg(), "-y",
        "-f", "lavfi", "-i", f"anoisesrc=color=brown:amplitude=0.02:duration={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=110:duration={duration}",
        "-f", "lavfi", "-i", f"sine=frequency=220:duration={duration}",
        "-filter_complex",
        "[0:a]lowpass=f=400,volume=0.15[n];"
        "[1:a]volume=0.03,lowpass=f=300[b];"
        "[2:a]volume=0.015,tremolo=f=2:d=0.3[t];"
        "[n][b][t]amix=inputs=3:duration=first,afade=t=in:st=0:d=1.5,afade=t=out:st=%0.2f:d=1.5[aout]" % max(0, duration-1.6),
        "-map", "[aout]", "-c:a", "mp3", "-b:a", "192k", str(out_path)
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        logger.warning("Could not generate placeholder music: " + r.stderr[-400:])
    return out_path

def mux_music(video_in: str | Path, music_in: str | Path, video_out: str | Path,
              music_volume: float = 0.25, fade_out_start: float | None = None,
              sfx_track: Optional[str | Path] = None) -> Path:
    video_in  = Path(video_in)
    music_in  = Path(music_in)
    video_out = Path(video_out)
    video_out.parent.mkdir(parents=True, exist_ok=True)

    duration = _get_duration(video_in) or 41.0
    if fade_out_start is None:
        fade_out_start = max(0.0, duration - 1.5)

    use_sfx = sfx_track and Path(sfx_track).exists()

    if use_sfx:
        sfx_path = Path(sfx_track)
        # Three audio inputs: video (no audio), music (looped), sfx track
        af = (
            f"[1:a]volume={music_volume},afade=t=in:st=0:d=0.8,"
            f"afade=t=out:st={fade_out_start:.2f}:d=1.2,apad=pad_dur={duration}[music];"
            f"[2:a]apad=pad_dur={duration}[sfx];"
            f"[music][sfx]amix=inputs=2:duration=first:dropout_transition=0[aout]"
        )
        cmd = [
            _ffmpeg(), "-y",
            "-i", str(video_in),
            "-stream_loop", "-1", "-i", str(music_in),
            "-i", str(sfx_path),
            "-filter_complex", af,
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(video_out),
        ]
        logger.info(f"Muxing music + SFX into video: {video_out}")
    else:
        af = (
            f"[1:a]volume={music_volume},afade=t=in:st=0:d=0.8,"
            f"afade=t=out:st={fade_out_start:.2f}:d=1.2,apad=pad_dur={duration}[aout]"
        )
        cmd = [
            _ffmpeg(), "-y",
            "-i", str(video_in),
            "-stream_loop", "-1", "-i", str(music_in),
            "-filter_complex", af,
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "-movflags", "+faststart",
            str(video_out),
        ]
        logger.info(f"Muxing music into video: {video_out}")

    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        logger.error("ffmpeg mux failed: " + r.stderr[-800:])
        raise RuntimeError("Audio mux failed. See logs.")
    return video_out

def _get_duration(path: Path) -> float | None:
    ffprobe = shutil.which("ffprobe") or "ffprobe"
    cmd = [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode == 0 and r.stdout.strip():
            return float(r.stdout.strip())
    except Exception:
        return None
    return None
