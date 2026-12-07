"""Timeline: align animated scenes to the narration; pipe frames to FFmpeg with audio mix + captions."""
import math, subprocess
from .anim.engine import blend, FPS
from .maps import W, H
from .voice import duration
from . import audio

T = 0.5
TAIL = 1.2


def timeline(audio_paths):
    durs = [duration(a) for a in audio_paths]
    seg = [audio.PRE + d + audio.POST for d in durs]
    starts = [sum(seg[:i]) for i in range(len(seg))]
    n = len(seg)
    D = [seg[i] + (T if i < n - 1 else TAIL) for i in range(n)]
    return durs, seg, starts, D, sum(seg) + TAIL


def sfx_events(scenes, starts):
    """Whoosh on every scene change, pop when a timed element lands."""
    events = []
    for i, sc in enumerate(scenes):
        if i > 0:
            events.append((starts[i], "whoosh"))
        base = starts[i]
        for field in ("highlight", "labels", "arrows", "measure", "routes", "pulses", "objects"):
            for el in (sc.get(field) or []):
                if isinstance(el, dict) and "start" in el:
                    events.append((base + float(el["start"]), "pop"))
        for field in ("compare", "stat", "chart", "timeline", "merge_split", "flag_compare"):
            el = sc.get(field)
            if isinstance(el, dict):
                events.append((base + float(el.get("start", 0.4)), "pop"))
        globe = sc.get("globe")
        if isinstance(globe, dict) and "hl_start" in globe:
            events.append((base + float(globe["hl_start"]), "pop"))
    return events


def render(stage, audio_paths, scenes, out_path, ass_path=None, workdir="work/tmp", music_dir="music"):
    durs, seg, starts, D, total = timeline(audio_paths)
    n = len(seg)
    frames = int(math.ceil(total * FPS))
    voice = audio.build_voice_track(audio_paths, seg, workdir)
    sfx = audio.build_sfx_track(sfx_events(scenes, starts), total, workdir)
    inputs, fc = audio.audio_inputs_and_filter(voice, total, music_dir, sfx)
    pre = f"ass={ass_path}," if ass_path else ""
    vf = f"[0:v]{pre}vignette=angle=PI/5,eq=contrast=1.04:saturation=1.06,format=yuv420p[v]"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-"] + inputs + [
           "-filter_complex", vf + ";" + fc, "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out_path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cur = 0
    for f in range(frames):
        t = f / FPS
        while cur + 1 < n and t >= starts[cur + 1]:
            cur += 1
        lt = t - starts[cur]
        img = stage.frame(cur, lt, D[cur])
        if cur > 0 and lt < T:
            prev = stage.frame(cur - 1, t - starts[cur - 1], D[cur - 1])
            img = blend(prev, img, lt / T, scenes[cur]["transition"])
        p.stdin.write(img.tobytes())
        if f % 150 == 0:
            print(f"[render] frame {f}/{frames} (scene {cur + 1}/{n})")
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding")
    return total, starts
