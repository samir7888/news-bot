"""Free LLM access: Gemini (auto-discovers current models) with Groq as fallback."""
import json, os, re
import requests

GEM = "https://generativelanguage.googleapis.com/v1beta"
GROQ = "https://api.groq.com/openai/v1"


def http(method, url, timeout=90, **kw):
    r = requests.request(method, url, timeout=timeout, **kw)
    if not r.ok:
        raise RuntimeError(f"{r.status_code} from {url.split('?')[0]}: {r.text[:300]}")
    return r.json()


def parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def gemini_headers():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("no GEMINI_API_KEY")
    return {"x-goog-api-key": key}


def list_gemini_models():
    return http("GET", f"{GEM}/models?pageSize=200", headers=gemini_headers()).get("models", [])


def _ver(name):
    m = re.search(r"(\d+(?:\.\d+)?)", name)
    return float(m.group(1)) if m else 0.0


def rank_text(models):
    c = []
    for m in models:
        n = m.get("name", "").replace("models/", "")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if not n.startswith("gemini") or re.search(r"image|tts|audio|embed|live|robotics|computer|learnlm|vision|nano|customtools", n):
            continue
        c.append((1 if re.search(r"preview|exp|latest", n) else 0,
                  0 if ("flash" in n and "lite" not in n) else 1 if "lite" in n else 2, -_ver(n), n))
    return [x[3] for x in sorted(c)]


def _gemini_json(prompt):
    if os.environ.get("GEMINI_MODEL"):
        models = [os.environ["GEMINI_MODEL"]]
    else:
        models = rank_text(list_gemini_models())[:8]
        print("gemini candidates:", models)
    last = None
    for m in models:
        try:
            d = http("POST", f"{GEM}/models/{m}:generateContent", timeout=120, headers=gemini_headers(),
                     json={"contents": [{"parts": [{"text": prompt}]}],
                           "generationConfig": {"responseMimeType": "application/json",
                                                "temperature": 0.9, "maxOutputTokens": 8192}})
            out = parse_json(d["candidates"][0]["content"]["parts"][0]["text"])
            print("gemini used:", m)
            return out
        except Exception as e:
            last = e
            print(f"gemini model {m} failed: {e}")
    raise last or RuntimeError("no gemini models")


def rank_groq(ids):
    bad = r"whisper|guard|tts|orpheus|playai|embed|compound|safeguard|prompt"
    prefs = [r"gpt-oss-120b", r"llama-3\.3-70b", r"llama-4", r"qwen", r"70b|120b", r"llama", r"."]
    ids = [i for i in ids if not re.search(bad, i)]
    out = []
    for p in prefs:
        out += [i for i in ids if re.search(p, i) and i not in out]
    return out


def _groq_json(prompt):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("no GROQ_API_KEY")
    hdr = {"Authorization": f"Bearer {key}"}
    models = [os.environ["GROQ_MODEL"]] if os.environ.get("GROQ_MODEL") else \
        rank_groq([m["id"] for m in http("GET", f"{GROQ}/models", headers=hdr).get("data", [])])[:4]
    print("groq candidates:", models)
    last = None
    for m in models:
        for json_mode in (True, False):
            try:
                body = {"model": m, "temperature": 0.9,
                        "messages": [{"role": "user", "content": prompt + "\nReturn only valid JSON."}]}
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                d = http("POST", f"{GROQ}/chat/completions", timeout=120, headers=hdr, json=body)
                out = parse_json(d["choices"][0]["message"]["content"])
                print("groq used:", m)
                return out
            except Exception as e:
                last = e
                print(f"groq model {m} (json_mode={json_mode}) failed: {e}")
    raise last or RuntimeError("no groq models")


def generate_json(prompt):
    err = None
    for fn in (_gemini_json, _groq_json):
        try:
            return fn(prompt)
        except Exception as e:
            err = e
            print(f"{fn.__name__} failed: {e}")
    raise RuntimeError(f"LLM failed: {err}")
