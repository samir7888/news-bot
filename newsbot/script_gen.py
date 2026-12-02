"""Script agent: free LLM (Gemini free tier, Groq as fallback) writes a grounded, hooky script."""
import json, os, re
import requests

PROMPT = """You are the scriptwriter for BOLT, a hyped-up, high-energy cartoon news anchor for YouTube Shorts.

Write a spoken script of 85-105 words based ONLY on the source material below.

STRICT RULES
- Use only facts present in the source. Never invent numbers, quotes, names, dates or causes.
- Attribute claims ("according to {source}", "officials say"). Do not state allegations as facts.
- Neutral on politics: report what happened, no endorsing or insulting any person, party or country.
- No graphic violence details, no slurs, no emojis, no hashtags, no stage directions, no markdown.
- Structure: (1) a curiosity-driven hook of at most 12 words that makes people stay, (2) three short punchy facts,
  (3) a closing line with a question or "follow for the next update".
- Energetic, conversational, short sentences.

SOURCE MATERIAL
Source: {source}
Headline: {title}
Details: {text}
Related headlines: {related}

Return ONLY JSON with keys:
"title" (max 70 chars, curiosity-driven, no hashtags),
"headline" (max 60 chars, ALL CAPS on-screen headline),
"thumb_text" (2-4 ALL CAPS words for the thumbnail),
"script" (the spoken script),
"description" (2 sentences),
"tags" (list of 6-8 short tags)."""


def _json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)


def _gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("no GEMINI_API_KEY")
    models = [os.environ["GEMINI_MODEL"]] if os.environ.get("GEMINI_MODEL") else ["gemini-2.5-flash", "gemini-2.0-flash"]
    last = None
    for m in models:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={key}",
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}},
                timeout=90)
            r.raise_for_status()
            return _json(r.json()["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:
            last = e
    raise last


def _groq(prompt):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("no GROQ_API_KEY")
    r = requests.post("https://api.groq.com/openai/v1/chat/completions",
                      headers={"Authorization": f"Bearer {key}"},
                      json={"model": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
                            "messages": [{"role": "user", "content": prompt}],
                            "response_format": {"type": "json_object"}, "temperature": 0.8},
                      timeout=90)
    r.raise_for_status()
    return _json(r.json()["choices"][0]["message"]["content"])


def _tidy(s):
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"[*_#`]", "", s)
    s = re.sub(r"[^\x00-\x7F]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def write_script(story):
    prompt = PROMPT.format(source=story["source"], title=story["title"], text=story["text"][:3500],
                           related=" | ".join(story["related"]) or "none")
    err = None
    for attempt in range(2):
        for fn in (_gemini, _groq):
            try:
                d = fn(prompt)
                d["script"] = _tidy(d["script"])
                n = len(d["script"].split())
                if not 50 <= n <= 150:
                    raise ValueError(f"bad script length {n}")
                for k in ("title", "headline", "thumb_text"):
                    d[k] = _tidy(d[k])
                d["description"] = _tidy(d.get("description", ""))
                d["tags"] = [_tidy(t) for t in d.get("tags", [])][:8]
                return d
            except Exception as e:
                err = e
                print(f"{fn.__name__} failed: {e}")
    raise RuntimeError(f"script generation failed: {err}")
