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


def _http(method, url, timeout=90, **kw):
    r = requests.request(method, url, timeout=timeout, **kw)
    if not r.ok:
        raise RuntimeError(f"{r.status_code} from {url.split('?')[0]}: {r.text[:300]}")
    return r.json()


def rank_gemini(models):
    """Pick current text models that support generateContent: stable > preview, newer > older, flash first."""
    cands = []
    for m in models:
        name = m.get("name", "").replace("models/", "")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if not name.startswith("gemini") or re.search(r"image|tts|audio|embed|live|robotics|computer|learnlm|vision|nano|customtools", name):
            continue
        ver = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
        cands.append((
            0 if re.search(r"preview|exp|latest", name) is None else 1,
            0 if "flash" in name and "lite" not in name else 1 if "lite" in name else 2,
            -(float(ver.group(1)) if ver else 0),
            name))
    return [c[3] for c in sorted(cands)]


def _gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("no GEMINI_API_KEY")
    hdr = {"x-goog-api-key": key}
    base = "https://generativelanguage.googleapis.com/v1beta"
    if os.environ.get("GEMINI_MODEL"):
        models = [os.environ["GEMINI_MODEL"]]
    else:
        models = rank_gemini(_http("GET", f"{base}/models?pageSize=200", headers=hdr).get("models", []))[:8]
        print("gemini candidates:", models)
    last = None
    for m in models:
        try:
            d = _http("POST", f"{base}/models/{m}:generateContent", headers=hdr, timeout=45,
                      json={"contents": [{"parts": [{"text": prompt}]}],
                            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}})
            out = _json(d["candidates"][0]["content"]["parts"][0]["text"])
            print("gemini used:", m)
            return out
        except Exception as e:
            last = e
            print(f"gemini model {m} failed: {e}")
    raise last or RuntimeError("no gemini models available")


def rank_groq(ids):
    bad = r"whisper|guard|tts|orpheus|playai|embed|compound|safeguard|prompt"
    prefs = [r"gpt-oss-120b", r"llama-3\.3-70b", r"llama-4", r"qwen", r"70b|120b", r"llama", r"."]
    ids = [i for i in ids if not re.search(bad, i)]
    out = []
    for p in prefs:
        out += [i for i in ids if re.search(p, i) and i not in out]
    return out


def _groq(prompt):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("no GROQ_API_KEY")
    hdr = {"Authorization": f"Bearer {key}"}
    base = "https://api.groq.com/openai/v1"
    if os.environ.get("GROQ_MODEL"):
        models = [os.environ["GROQ_MODEL"]]
    else:
        models = rank_groq([m["id"] for m in _http("GET", f"{base}/models", headers=hdr).get("data", [])])[:4]
        print("groq candidates:", models)
    last = None
    for m in models:
        for json_mode in (True, False):
            try:
                body = {"model": m, "temperature": 0.8,
                        "messages": [{"role": "user", "content": prompt + "\nReturn only valid JSON."}]}
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                d = _http("POST", f"{base}/chat/completions", headers=hdr, json=body)
                out = _json(d["choices"][0]["message"]["content"])
                print("groq used:", m)
                return out
            except Exception as e:
                last = e
                print(f"groq model {m} (json_mode={json_mode}) failed: {e}")
    raise last or RuntimeError("no groq models available")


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
