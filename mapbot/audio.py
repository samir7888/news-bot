"""Audio: voice track assembly + music mix with ducking."""
import glob, os, random, subprocess
from .voice import duration

PRE, POST = 0.30, 0.20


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
    tracks = [p for ext in ("mp3", "wav", "m4a", "ogg") for p in glob.glob(os.path.join(music_dir, f"*.{ext}"))]
    return random.choice(tracks) if tracks else None


def audio_inputs_and_filter(voice, total, music_dir="music"):
    """Returns (extra ffmpeg input args after the video input, filter_complex string, audio input index base)."""
    music = pick_music(music_dir)
    if music:
        mdur = duration(music)
        start = random.uniform(0, max(0.0, mdur - total - 1))
        inputs = ["-i", voice, "-ss", f"{start:.2f}", "-i", music]
        fc = (f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=0:{total:.3f},asplit=2[v1][v2];"
              f"[2:a]aloop=loop=-1:size=2000000000,atrim=0:{total:.3f},volume=0.55,"
              f"afade=t=in:d=1.5,afade=t=out:st={max(0, total - 2.5):.2f}:d=2.5[m];"
              f"[m][v2]sidechaincompress=threshold=0.03:ratio=10:attack=15:release=400[duck];"
              f"[v1][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
    else:
        print("[audio] no music found in music/ - voice only")
        inputs = ["-i", voice]
        fc = f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad,atrim=0:{total:.3f}[a]"
    return inputs, fc
