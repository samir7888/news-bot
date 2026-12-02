"""Word-level animated captions -> ASS subtitle file (burned in by FFmpeg)."""
import re

HI = "&H00D7FF&"      # active word: gold   (ASS colours are BGR)
NUM = "&H55FF55&"     # numbers / money: green
WHITE = "&HFFFFFF&"
MAX_WORDS, MAX_CHARS = 3, 16

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,DejaVu Sans,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,9,4,5,40,40,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _t(sec):
    cs = int(round(max(sec, 0) * 100))
    return f"{cs // 360000}:{(cs // 6000) % 60:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"


def _clean(w):
    w = w.replace("\\", "").replace("{", "").replace("}", "").replace("\n", " ")
    return w.upper()


def _chunks(words):
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        chars = sum(len(x["word"]) + 1 for x in cur)
        end_punct = w["word"].rstrip().endswith((".", ",", "!", "?", ";", ":"))
        gap = (words[i + 1]["start"] - w["end"]) if i + 1 < len(words) else 0
        if len(cur) >= MAX_WORDS or chars >= MAX_CHARS or end_punct or gap > 0.6:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def build_ass(words, path, pos=(540, 1585)):
    lines = [HEADER]
    chunks = _chunks(words)
    for ci, chunk in enumerate(chunks):
        nxt_start = chunks[ci + 1][0]["start"] if ci + 1 < len(chunks) else None
        for i, w in enumerate(chunk):
            start = w["start"]
            end = chunk[i + 1]["start"] if i + 1 < len(chunk) else w["end"] + 0.12
            if nxt_start is not None:
                end = min(end, nxt_start)
            end = max(end, start + 0.08)
            parts = []
            for j, x in enumerate(chunk):
                txt = _clean(x["word"])
                is_num = bool(re.search(r"\d|[$%]", txt))
                if j == i:
                    col = NUM if is_num else HI
                    parts.append(f"{{\\1c{col}\\fscx128\\fscy128\\t(0,120,\\fscx100\\fscy100)}}{txt}")
                else:
                    parts.append(f"{{\\1c{NUM if is_num else WHITE}\\fscx100\\fscy100}}{txt}")
            text = f"{{\\an5\\pos({pos[0]},{pos[1]})}}" + " ".join(parts)
            lines.append(f"Dialogue: 0,{_t(start)},{_t(end)},Main,,0,0,0,,{text}\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(lines))
