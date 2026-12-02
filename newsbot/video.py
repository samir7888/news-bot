"""Audio-driven lip-sync animation -> raw frames -> FFmpeg (captions + audio)."""
import math, random, subprocess
import numpy as np

FPS = 30
W, H = 1080, 1920


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path])
    return float(out.decode().strip())


def audio_env(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    hop = 16000 // FPS
    n = len(x) // hop
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1)) if n else np.zeros(1)
    ref = np.percentile(rms, 95) + 1e-6
    return np.clip(rms / ref, 0, 1)


def make_states(env, total):
    """Per-frame (mouth, expr, blink, dx, dy) - deterministic for the same audio."""
    rng = random.Random(7)
    e = np.zeros(total)
    e[: min(total, len(env))] = env[:total]
    sm = np.convolve(e, np.ones(3) / 3, mode="same")
    states, hype_left, next_blink, blink_left = [], 0, rng.randint(60, 110), 0
    for i in range(total):
        s = float(sm[i])
        mouth = 0 if s < 0.10 else 1 if s < 0.32 else 2 if s < 0.62 else 3
        if s > 0.7:
            hype_left = 14
        expr = 1 if hype_left > 0 else 0
        hype_left = max(0, hype_left - 1)
        if blink_left > 0:
            blink, blink_left = True, blink_left - 1
        elif i >= next_blink:
            blink, blink_left, next_blink = True, 3, i + rng.randint(70, 130)
        else:
            blink = False
        t = i / FPS
        dy = -round(11 * s + 4 * math.sin(2 * math.pi * 1.6 * t))
        dx = round(4 * math.sin(2 * math.pi * 0.9 * t)) + (rng.randint(-3, 3) if s > 0.85 else 0)
        states.append((mouth, expr, blink, dx, dy))
    return states, sm


def render(stage, audio_path, ass_path, out_path):
    dur = duration(audio_path)
    total = int(math.ceil((dur + 0.6) * FPS))
    env = audio_env(audio_path)
    states, sm = make_states(env, total)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", audio_path, "-vf", f"ass={ass_path}",
           "-af", "apad", "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for st in states:
        p.stdin.write(stage.frame(st).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed")
    return states, sm
