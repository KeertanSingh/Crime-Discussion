"""Daily updater: reads crime headlines, asks a free Gemini model to extract
cases, scores attention (headline count + Google Trends), merges into data/cases.json."""
import json, os, re, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import date

DATA = "data/cases.json"
KEY = os.environ["GEMINI_API_KEY"]
MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")  # change if Google retires it
QUERIES = ["true crime", "murder trial verdict", "cold case arrest", "serial killer", "missing person case", "documentary true crime"]


def fetch(url, body=None, headers=None):
    req = urllib.request.Request(url, data=body, headers=headers or {"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def news():
    out, seen = [], set()
    for q in QUERIES:
        url = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q=" + urllib.parse.quote(q + " when:2d")
        try:
            for it in ET.fromstring(fetch(url)).iter("item"):
                t, l = it.findtext("title"), it.findtext("link")
                if t and l and t not in seen:
                    seen.add(t); out.append({"title": t, "link": l})
        except Exception as e:
            print("news fail", q, e)
    return out[:80]


def pick_models():
    r = json.loads(fetch("https://generativelanguage.googleapis.com/v1beta/models?pageSize=100", None, {"x-goog-api-key": KEY}))
    ok = [m["name"].split("/")[-1] for m in r.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
    print("Available models:", ok)
    bad = ("lite", "preview", "exp", "image", "tts", "embedding", "live")
    flash = [n for n in ok if "flash" in n and not any(b in n for b in bad)]
    return sorted(flash, reverse=True)[:3] or ok[:3]


def gemini(prompt):
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json"}}).encode()
    for model in pick_models():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            r = json.loads(fetch(url, body, {"Content-Type": "application/json", "x-goog-api-key": KEY}))
            print("Using model:", model)
            return json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
        except urllib.error.HTTPError as e:
            print("Gemini error", model, e.code, e.read().decode()[:400])
        except Exception as e:
            print("Gemini failed", model, repr(e))
    raise SystemExit("All Gemini models failed")

def trends(names):
    try:
        from pytrends.request import TrendReq
        py, res = TrendReq(hl="en-US", tz=0), {}
        for i in range(0, len(names), 5):
            batch = names[i:i + 5]
            py.build_payload(batch, timeframe="now 7-d")
            df = py.interest_over_time()
            for n in batch:
                if n in df: res[n] = int(df[n].mean())
        return res
    except Exception as e:  # pytrends is unofficial and can be rate-limited
        print("trends skipped:", e); return {}


def key(name):
    return re.split(r" \(| /", name)[0].lower()


def main():
    db = json.load(open(DATA))
    cases = db["cases"]
    items = news()
    listing = "\n".join(f"{i}. {h['title']}" for i, h in enumerate(items))
    cats = sorted({c["category"] for c in cases})
    prompt = f"""From these news headlines, list real criminal cases getting attention.
Return JSON: {{"cases":[{{"name":str,"year":str,"category":str,"place":str,"summary":str,"ids":[int]}}]}}
Rules: use ONLY what the headlines support, no speculation. If year or place is unclear use "Unknown".
summary = 2-3 short factual sentences; never call anyone guilty unless convicted. Existing categories: {cats}.
Reuse one if it fits, otherwise invent a short new category. ids = headline numbers about the case.
Headlines:\n{listing}"""
    found = gemini(prompt).get("cases", [])

    by_key = {key(c["name"]): c for c in cases}
    for c in cases:  # decay old attention a little every day
        c["trend"] = int(c.get("trend", 0) * 0.8)
    mentions = {}
    for f in found:
        ids = [i for i in f.get("ids", []) if isinstance(i, int) and 0 <= i < len(items)]
        if not ids or not f.get("name"): continue
        k = key(f["name"]); mentions[k] = min(100, len(ids) * 20)
        link = items[ids[0]]["link"]
        if k not in by_key:
            new = {"name": f["name"], "year": f.get("year", "Unknown"), "category": f.get("category", "Other"),
                   "place": f.get("place", "Unknown"), "summary": f.get("summary", ""), "trend": 0, "source": link}
            cases.append(new); by_key[k] = new
    for c in cases:  # existing cases named in headlines also count as trending
        hits = sum(key(c["name"]) in h["title"].lower() for h in items)
        if hits: mentions[key(c["name"])] = max(mentions.get(key(c["name"]), 0), min(100, hits * 20))
    gt = trends([by_key[k]["name"] for k in mentions][:25])
    for k, score in mentions.items():
        c = by_key[k]
        c["trend"] = max(c["trend"], score, gt.get(c["name"], 0))
    db["updated"] = date.today().isoformat()
    json.dump(db, open(DATA, "w"), indent=1, ensure_ascii=False)
    print(len(cases), "cases,", len(mentions), "trending")


main()
