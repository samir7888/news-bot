"""Structured-output LLM calls (free tiers): Gemini first, Groq as fallback.

Both providers are asked to obey a JSON schema (Gemini ``responseSchema``,
Groq ``response_format: json_schema``); the caller validates the result with
pydantic anyway, so a provider that ignores the schema still can't break us.
"""
from __future__ import annotations

import copy
import json
import os
import re

import requests

GEM = "https://generativelanguage.googleapis.com/v1beta"
GROQ = "https://api.groq.com/openai/v1"


def _http(method, url, timeout=120, **kw):
    r = requests.request(method, url, timeout=timeout, **kw)
    if not r.ok:
        raise RuntimeError(f"{r.status_code} from {url.split('?')[0]}: {r.text[:300]}")
    return r.json()


def parse_json(text: str):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def _to_gemini_schema(s):
    """JSON-schema -> Gemini OpenAPI subset (uppercase types, no extra keys)."""
    s = copy.deepcopy(s)
    out = {}
    if "type" in s:
        out["type"] = str(s["type"]).upper()
    for k in ("description", "enum", "minItems", "maxItems", "required", "format"):
        if k in s:
            out[k] = s[k]
    if "properties" in s:
        out["properties"] = {k: _to_gemini_schema(v) for k, v in s["properties"].items()}
        out["propertyOrdering"] = list(s["properties"].keys())
    if "items" in s:
        out["items"] = _to_gemini_schema(s["items"])
    return out


def _gemini_models():
    if os.environ.get("GEMINI_MODEL"):
        return [os.environ["GEMINI_MODEL"]]
    key = os.environ["GEMINI_API_KEY"]
    models = _http("GET", f"{GEM}/models?pageSize=200", headers={"x-goog-api-key": key}).get("models", [])

    def ver(n):
        m = re.search(r"(\d+(?:\.\d+)?)", n)
        return float(m.group(1)) if m else 0.0

    c = []
    for m in models:
        n = m.get("name", "").replace("models/", "")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if not n.startswith("gemini") or re.search(r"image|tts|audio|embed|live|robotics|computer|learnlm|vision|nano|customtools", n):
            continue
        # prefer stable > preview, flash > pro > lite (flash = fast + generous free quota), newest first
        c.append((1 if re.search(r"preview|exp|latest", n) else 0,
                  0 if ("flash" in n and "lite" not in n) else 1 if "pro" in n else 2, -ver(n), n))
    return [x[3] for x in sorted(c)][:6]


def _gemini(prompt: str, schema: dict, temperature: float):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("no GEMINI_API_KEY")
    last = None
    for m in _gemini_models():
        try:
            d = _http("POST", f"{GEM}/models/{m}:generateContent", headers={"x-goog-api-key": key}, json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseSchema": _to_gemini_schema(schema),
                    "temperature": temperature,
                    "maxOutputTokens": 8192,
                },
            })
            out = parse_json(d["candidates"][0]["content"]["parts"][0]["text"])
            print(f"[llm] gemini used: {m}")
            return out
        except Exception as e:  # try next model
            last = e
            print(f"[llm] gemini {m} failed: {e}")
    raise last or RuntimeError("no gemini models")


def _groq(prompt: str, schema: dict, temperature: float):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("no GROQ_API_KEY")
    hdr = {"Authorization": f"Bearer {key}"}
    if os.environ.get("GROQ_MODEL"):
        models = [os.environ["GROQ_MODEL"]]
    else:
        ids = [m["id"] for m in _http("GET", f"{GROQ}/models", headers=hdr).get("data", [])]
        ids = [i for i in ids if not re.search(r"whisper|guard|tts|orpheus|playai|embed|compound|safeguard|prompt", i)]
        models = []
        for p in (r"gpt-oss-120b", r"kimi", r"llama-4", r"llama-3\.3-70b", r"qwen", r"."):
            models += [i for i in ids if re.search(p, i) and i not in models]
        models = models[:4]
    last = None
    for m in models:
        for fmt in ({"type": "json_schema", "json_schema": {"name": "ranking", "schema": schema}},
                    {"type": "json_object"}):
            try:
                body = {"model": m, "temperature": temperature,
                        "messages": [{"role": "user", "content": prompt + "\nReturn ONLY valid JSON matching the schema:\n" + json.dumps(schema)}],
                        "response_format": fmt}
                d = _http("POST", f"{GROQ}/chat/completions", headers=hdr, json=body)
                out = parse_json(d["choices"][0]["message"]["content"])
                print(f"[llm] groq used: {m} ({fmt['type']})")
                return out
            except Exception as e:
                last = e
                print(f"[llm] groq {m} ({fmt['type']}) failed: {e}")
    raise last or RuntimeError("no groq models")


def structured(prompt: str, schema: dict, temperature: float = 0.6) -> dict:
    err = None
    for fn in (_gemini, _groq):
        try:
            return fn(prompt, schema, temperature)
        except Exception as e:
            err = e
            print(f"[llm] {fn.__name__} failed: {e}")
    raise RuntimeError(f"All LLM providers failed: {err}")
