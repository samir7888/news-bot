"""World Bank indicator access with an on-disk cache.

Chart numbers must never be invented by the LLM.  The storyboard asks for a
known indicator + ISO code; this module fetches the real annual series and the
validator replaces whatever numbers came back from the model.
"""
import json, os, re, time
import requests

API = "https://api.worldbank.org/v2/country/{iso}/indicator/{ind}?format=json&per_page=2000"
CACHE_DIR = os.path.join(os.environ.get("GEO_DIR", "data"), "cache")
UA = {"User-Agent": "MapStoriesBot/1.0 (educational shorts)"}

INDICATORS = {
    "gdp": "NY.GDP.MKTP.CD",
    "gdp_current_usd": "NY.GDP.MKTP.CD",
    "gdp_per_capita": "NY.GDP.PCAP.CD",
    "gdp_per_person": "NY.GDP.PCAP.CD",
    "population": "SP.POP.TOTL",
    "trade": "NE.TRD.GNFS.ZS",
    "trade_percent_gdp": "NE.TRD.GNFS.ZS",
    "exports": "NE.EXP.GNFS.ZS",
    "imports": "NE.IMP.GNFS.ZS",
    "manufacturing": "NV.IND.MANF.ZS",
    "manufacturing_percent_gdp": "NV.IND.MANF.ZS",
    "services": "NV.SRV.TOTL.ZS",
    "services_percent_gdp": "NV.SRV.TOTL.ZS",
    "fdi": "BX.KLT.DINV.CD.WD",
    "inflation": "FP.CPI.TOTL.ZG",
    "life_expectancy": "SP.DYN.LE00.IN",
    "urban_population": "SP.URB.TOTL.IN.ZS",
    "school_enrollment": "SE.PRM.ENRR",
}

UNITS = {
    "NY.GDP.MKTP.CD": "US$",
    "NY.GDP.PCAP.CD": "US$ per person",
    "SP.POP.TOTL": "people",
    "NE.TRD.GNFS.ZS": "% of GDP",
    "NE.EXP.GNFS.ZS": "% of GDP",
    "NE.IMP.GNFS.ZS": "% of GDP",
    "NV.IND.MANF.ZS": "% of GDP",
    "NV.SRV.TOTL.ZS": "% of GDP",
    "BX.KLT.DINV.CD.WD": "US$",
    "FP.CPI.TOTL.ZG": "%",
    "SP.DYN.LE00.IN": "years",
    "SP.URB.TOTL.IN.ZS": "%",
}


def normalize_indicator(name):
    s = re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")
    if s in INDICATORS:
        return INDICATORS[s]
    # accept a raw official code
    if re.fullmatch(r"[A-Z]{2,4}\.[A-Z0-9.]+", str(name or "")):
        return str(name)
    return INDICATORS.get(s)


def _cache_path(ind, iso):
    os.makedirs(CACHE_DIR, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{ind}_{iso}")
    return os.path.join(CACHE_DIR, f"wb_{safe}.json")


def series(indicator, iso, start=1960, end=None):
    """Annual [(year, value)] from the World Bank, cached for 30 days."""
    ind = normalize_indicator(indicator) or str(indicator)
    iso = str(iso or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2,3}", iso):
        return []
    end = int(end or time.gmtime().tm_year)
    path = _cache_path(ind, iso)
    rows = None
    if os.path.exists(path):
        try:
            cached = json.load(open(path, encoding="utf-8"))
            if time.time() - cached.get("_fetched", 0) < 30 * 86400:
                rows = cached.get("rows")
        except Exception:
            rows = None
    if rows is None:
        url = API.format(iso=iso, ind=ind)
        r = requests.get(url, headers=UA, timeout=45)
        r.raise_for_status()
        payload = r.json()
        rows = []
        if isinstance(payload, list) and len(payload) > 1 and payload[1]:
            for item in payload[1]:
                if item.get("value") is None:
                    continue
                try:
                    rows.append([int(item["date"]), float(item["value"])])
                except Exception:
                    continue
        rows.sort()
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"_fetched": time.time(), "indicator": ind, "iso": iso, "rows": rows}, f)
    return [(y, v) for y, v in rows if int(y) >= int(start) and int(y) <= int(end)]


def latest(indicator, iso, year=None):
    rows = series(indicator, iso, end=year or 2100)
    if year:
        rows = [(y, v) for y, v in rows if y <= int(year)]
    return rows[-1] if rows else (None, None)


def unit_for(indicator):
    ind = normalize_indicator(indicator) or str(indicator)
    return UNITS.get(ind, "")


def nice_number(v):
    """Compact display for chart labels (keeps real value, no invented data)."""
    try:
        v = float(v)
    except Exception:
        return ""
    a = abs(v)
    if a >= 1e12:
        return f"{v / 1e12:.2f}T"
    if a >= 1e9:
        return f"{v / 1e9:.1f}B"
    if a >= 1e6:
        return f"{v / 1e6:.1f}M"
    if a >= 1e4:
        return f"{v / 1e3:.0f}k"
    if a >= 100:
        return f"{v:,.0f}"
    if a >= 10:
        return f"{v:.1f}"
    return f"{v:.2f}".rstrip("0").rstrip(".")
