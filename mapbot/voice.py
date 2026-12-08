"""Voice-over, one clip per scene (so visuals are timed exactly to the narration)."""
import asyncio, math, os, subprocess
import edge_tts

VOICE = os.environ.get("TTS_VOICE", "en-US-AndrewNeural")     # Hindi: hi-IN-MadhurNeural
FALLBACK = os.environ.get("TTS_FALLBACK", "en-US-GuyNeural")
RATE = os.environ.get("TTS_RATE", "+8%")
PITCH = os.environ.get("TTS_PITCH", "+0Hz")
TICKS_PER_SECOND = 10_000_000


def duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=nw=1:nk=1", path])
    return float(out.decode().strip())


def _word_timing(chunk):
    offset = chunk.get("offset")
    length = chunk.get("duration")
    word = chunk.get("text")
    if offset is None or length is None or word is None:
        raise ValueError("TTS returned an incomplete word boundary")
    start = float(offset) / TICKS_PER_SECOND
    end = (float(offset) + float(length)) / TICKS_PER_SECOND
    if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < start:
        raise ValueError("TTS returned an invalid word boundary")
    return {
        "word": str(word),
        "start": start,
        "end": end,
    }


def _one(text, path):
    async def go(voice):
        boundaries = []
        communicate = edge_tts.Communicate(
            text, voice, rate=RATE, pitch=PITCH, boundary="WordBoundary")
        with open(path, "wb") as audio_file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    data = chunk.get("data")
                    if data:
                        audio_file.write(data)
                elif chunk["type"] == "WordBoundary":
                    boundaries.append(_word_timing(chunk))
        return boundaries

    last = None
    for voice in (VOICE, VOICE, FALLBACK):
        try:
            boundaries = asyncio.run(go(voice))
            if os.path.getsize(path) > 2000:
                return boundaries
            last = RuntimeError("TTS returned too little audio")
        except Exception as e:
            last = e
    raise RuntimeError(f"TTS failed: {last}")


def synthesize_scenes_with_boundaries(narrations, outdir):
    os.makedirs(outdir, exist_ok=True)
    paths = []
    timings = []
    for i, t in enumerate(narrations):
        p = os.path.join(outdir, f"voice{i:02d}.mp3")
        timings.append(_one(t, p))
        paths.append(p)
    return paths, timings


def synthesize_scenes(narrations, outdir):
    paths, _ = synthesize_scenes_with_boundaries(narrations, outdir)
    return paths
