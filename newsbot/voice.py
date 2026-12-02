"""Voice + word-level timing: edge-tts (free neural TTS) + faster-whisper for accurate word timestamps."""
import asyncio, os, re
from difflib import SequenceMatcher
import edge_tts
from .video import duration

VOICE = os.environ.get("TTS_VOICE", "en-US-GuyNeural")
RATE = os.environ.get("TTS_RATE", "+10%")
PITCH = os.environ.get("TTS_PITCH", "+2Hz")


def synthesize(text, out_path):
    async def go():
        await edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH).save(out_path)
    asyncio.run(go())


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _align(tokens, ww):
    """Use the script's spelling/punctuation with Whisper's timings."""
    sm = SequenceMatcher(None, [_norm(t) for t in tokens], [_norm(w["word"]) for w in ww], autojunk=False)
    out = list(ww)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                out[j1 + k] = dict(out[j1 + k], word=tokens[i1 + k])
    return out


def _whisper(path):
    from faster_whisper import WhisperModel
    model = WhisperModel(os.environ.get("WHISPER_MODEL", "base.en"), device="cpu", compute_type="int8")
    segs, _ = model.transcribe(path, language="en", word_timestamps=True)
    return [{"word": w.word.strip(), "start": w.start, "end": w.end}
            for s in segs for w in (s.words or []) if w.word.strip()]


def _proportional(tokens, path):
    dur = duration(path) - 0.2
    total = sum(len(t) + 1 for t in tokens)
    t, out = 0.1, []
    for tok in tokens:
        d = dur * (len(tok) + 1) / total
        out.append({"word": tok, "start": t, "end": t + d})
        t += d
    return out


def word_timings(audio_path, script):
    tokens = script.split()
    try:
        ww = _whisper(audio_path)
        if len(ww) >= len(tokens) * 0.6:
            return _align(tokens, ww)
        print("whisper returned too few words, using proportional timing")
    except Exception as e:
        print("whisper failed, using proportional timing:", e)
    return _proportional(tokens, audio_path)
