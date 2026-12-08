"""Phrase-level animated captions (ASS), timed to each scene's narration clip."""
import os, re
from functools import lru_cache
import skia

FONT = os.environ.get("CAPTION_FONT", "DejaVu Sans")
SIZE = int(os.environ.get("CAPTION_SIZE", "62"))
HI, WHITE = "&H00D7FF&", "&HFFFFFF&"
MAX_WORDS, MAX_CHARS = 5, 28
CAPTION_MAX_WIDTH = 840
STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "but", "by", "can", "for", "from",
    "has", "how", "in", "into", "is", "it", "its", "of", "on", "or", "so",
    "that", "the", "then", "this", "to", "was", "were", "with", "would",
}

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00151C28,&H38070D18,-1,0,0,0,100,100,0,0,3,14,1,5,100,100,140,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _t(sec):
    cs = int(round(max(sec, 0) * 100))
    return f"{cs // 360000}:{(cs // 6000) % 60:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"


def scene_words(narrations, starts, durs, pre, word_timings=None):
    words = []
    for i, (nar, st, d) in enumerate(zip(narrations, starts, durs)):
        boundaries = word_timings[i] if word_timings is not None and i < len(word_timings) else []
        if boundaries:
            for boundary in boundaries:
                words.append({
                    "word": boundary["word"],
                    "start": st + pre + float(boundary["start"]),
                    "end": st + pre + float(boundary["end"]),
                })
            continue
        toks = nar.split()
        total = sum(len(t) + 1.5 for t in toks) or 1
        t = st + pre
        for tok in toks:
            w = d * (len(tok) + 1.5) / total
            words.append({"word": tok, "start": t, "end": t + w})
            t += w
    return words


def _chunks(words):
    out, cur = [], []
    for i, w in enumerate(words):
        candidate = " ".join(x["word"] for x in cur + [w])
        if cur and _text_width(candidate) > CAPTION_MAX_WIDTH:
            out.append(cur)
            cur = []
        cur.append(w)
        chars = sum(len(x["word"]) + 1 for x in cur)
        end_p = w["word"].rstrip().endswith((".", ",", "!", "?", ";", ":"))
        gap = (words[i + 1]["start"] - w["end"]) if i + 1 < len(words) else 0
        if len(cur) >= MAX_WORDS or chars >= MAX_CHARS or end_p or gap > 0.5:
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


def _emphasis_index(chunk):
    for i, word in enumerate(chunk):
        if re.search(r"\d", word["word"]):
            return i
    content = [(i, word) for i, word in enumerate(chunk)
               if re.sub(r"\W", "", word["word"]).lower() not in STOP_WORDS]
    return max(content, key=lambda item: len(item[1]["word"]))[0] if content else 0


@lru_cache(maxsize=8)
def _caption_font(size):
    face = skia.Typeface.MakeFromName(FONT, skia.FontStyle())
    return skia.Font(face or skia.Typeface.MakeDefault(), size)


def _text_width(text, size=SIZE):
    return _caption_font(size).measureText(text)


def _caption_layout(chunk):
    text = " ".join(word["word"] for word in chunk)
    size = SIZE
    width = _text_width(text, size)
    while width > CAPTION_MAX_WIDTH and size > 32:
        size -= 2
        width = _text_width(text, size)
    scale_x = min(100.0, CAPTION_MAX_WIDTH * 100.0 / max(width, 1.0))
    return size, scale_x


def build_ass(words, path, pos=(540, 1540)):
    lines = [HEADER.replace("{font}", FONT).replace("{size}", str(SIZE))]
    chunks = _chunks(words)
    for ci, chunk in enumerate(chunks):
        nxt = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else None
        start = chunk[0]["start"]
        end = chunk[-1]["end"] + 0.12
        if nxt is not None:
            end = min(end, nxt)
        end = max(end, start + 0.2)
        key = _emphasis_index(chunk)
        parts = []
        for i, word in enumerate(chunk):
            txt = word["word"].replace("\\", "").replace("{", "").replace("}", "")
            parts.append(f"{{\\1c{HI if i == key else WHITE}}}{txt}")
        caption_size, scale_x = _caption_layout(chunk)
        animation = (
            f"{{\\an5\\move({pos[0]},{pos[1] + 30},{pos[0]},{pos[1]},0,170)"
            f"\\fad(90,110)\\fs{caption_size}\\fscx{scale_x * 0.97:.1f}\\fscy97"
            f"\\t(0,170,\\fscx{scale_x:.1f}\\fscy100)}}"
        )
        lines.append(
            f"Dialogue: 0,{_t(start)},{_t(end)},Main,,0,0,0,,{animation}"
            + " ".join(parts) + "\n"
        )
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(lines))
