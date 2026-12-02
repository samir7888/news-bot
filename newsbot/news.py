"""News agent: pulls RSS feeds, scores by topic + freshness, picks one unused story."""
import hashlib, html, json, os, random, re, time
import feedparser, requests

STATE = "state/used_stories.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsShortsBot/1.0)"}

FEEDS = [
    ("BBC News", "http://feeds.bbci.co.uk/news/world/rss.xml"),
    ("BBC News", "http://feeds.bbci.co.uk/news/world/us_and_canada/rss.xml"),
    ("BBC News", "http://feeds.bbci.co.uk/news/business/rss.xml"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("NPR", "https://feeds.npr.org/1001/rss.xml"),
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ("Times of India", "https://timesofindia.indiatimes.com/rssfeedstopstories.cms"),
]

TOPICS = {  # name: (weight, regex)
    "war": (3.0, r"\b(war|strike|strikes|missile|missiles|ceasefire|troops|military|invasion|drone|airstrike|nato|ukraine|gaza|israel|russia|iran|hamas|hezbollah|taiwan|north korea)\b"),
    "us_politics": (3.0, r"\b(trump|white house|congress|senate|republican|republicans|democrat|democrats|vance|tariff|tariffs|supreme court|pentagon|washington)\b"),
    "markets": (2.5, r"\b(stock|stocks|market|markets|fed|inflation|sensex|nifty|dow|nasdaq|s&p|oil|dollar|bitcoin|crypto|interest rate|rates|gold|recession|economy)\b"),
    "india": (2.5, r"\b(india|indian|modi|delhi|mumbai|rbi|bengaluru|isro|bjp|congress party)\b"),
    "tech": (1.5, r"\b(ai|openai|nvidia|apple|google|microsoft|tesla|spacex|chip|chips)\b"),
}
BLOCK = re.compile(r"\b(suicide|rape|sexual assault|child abuse|beheaded|molest\w*|self-harm|obituary)\b", re.I)
STOP = set("the a an and or of to in on for with from by at as is are was were be been it its this that after over into new says say will could would about amid than more has have not but his her their they you your who what how why when".split())


def _load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def _save(s):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(s, open(STATE, "w"), indent=1)


def _clean(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()


def _topic(text):
    best, best_hits = "world", 0
    for name, (wt, rx) in TOPICS.items():
        hits = len(re.findall(rx, text, flags=re.I))
        if hits and (hits * wt > best_hits):
            best, best_hits = name, hits * wt
    return best


def _article_text(link):
    try:
        import trafilatura
        r = requests.get(link, headers=UA, timeout=20)
        txt = trafilatura.extract(r.text) or ""
        return txt[:3500]
    except Exception:
        return ""


def _tokens(title):
    return {w for w in re.findall(r"[a-z]{4,}", title.lower()) if w not in STOP}


def fetch_all():
    items = []
    for src, url in FEEDS:
        try:
            r = requests.get(url, headers=UA, timeout=20)
            feed = feedparser.parse(r.content)
        except Exception as e:
            print("feed failed:", src, e)
            continue
        for e in feed.entries[:40]:
            title = _clean(e.get("title"))
            summ = _clean(e.get("summary") or e.get("description"))
            if not title or BLOCK.search(title + " " + summ):
                continue
            ts = e.get("published_parsed") or e.get("updated_parsed")
            age_h = (time.time() - time.mktime(ts)) / 3600 if ts else 24
            items.append({"source": src, "title": title, "summary": summ, "link": e.get("link", ""),
                          "age_h": max(age_h, 0), "topic": _topic(title + " " + summ)})
    return items


def pick_story():
    state = _load()
    used = set(state.get("used", []))
    last_topic = state.get("last_topic")
    items = [i for i in fetch_all() if i["age_h"] < 36]
    scored = []
    for i in items:
        i["key"] = hashlib.md5(i["title"].lower().encode()).hexdigest()
        if i["key"] in used:
            continue
        wt = TOPICS.get(i["topic"], (1.0,))[0]
        score = wt + max(0, 36 - i["age_h"]) / 36 * 3 - (2 if i["topic"] == last_topic else 0)
        scored.append((score, i))
    if not scored:
        raise SystemExit("No fresh unused stories found")
    scored.sort(key=lambda x: -x[0])
    story = random.choice([i for _, i in scored[:3]])
    tok = _tokens(story["title"])
    related = [o for o in items if o is not story and len(tok & _tokens(o["title"])) >= 2][:4]
    story["text"] = _article_text(story["link"]) or story["summary"]
    story["related"] = [f'{o["source"]}: {o["title"]} - {o["summary"][:200]}' for o in related]
    return story


def mark_used(story):
    s = _load()
    used = s.get("used", [])
    used.append(story["key"])
    s["used"], s["last_topic"] = used[-400:], story["topic"]
    _save(s)
