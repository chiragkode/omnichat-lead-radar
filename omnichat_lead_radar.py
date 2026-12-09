#!/usr/bin/env python3
"""Omnichat Lead Radar.

Finds retail, beauty, fashion and F&B brands in Omnichat's markets (Hong Kong,
Taiwan, Singapore, Malaysia, Thailand) at the moment chat volume jumps and
nobody owns it yet: a first store in a new market, a flagship or store network
expanding, a pop-up testing demand, or a new membership programme. Scores every
lead out of 100 and writes radar.json, radar.csv and index.html.

Standard library only. Runs locally or in Google Colab.

    python omnichat_lead_radar.py              # live news scan + seed leads
    python omnichat_lead_radar.py --no-live    # score the seed leads only
"""
import argparse
import csv
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- scoring

TRIGGER_POINTS = {            # how strongly the event creates a chat-commerce need
    "market_entry": 30,       # first store / first market presence
    "opening_soon": 26,       # first store confirmed, opening in the next months
    "ramp": 24,               # store network or flagship expansion
    "loyalty_launch": 24,     # new membership / loyalty programme
    "popup": 18,              # pop-up testing a new market
    "announced": 8,           # plan announced, opening far off
}
TRIGGER_LABEL = {
    "market_entry": "New market entry", "opening_soon": "Opening soon",
    "ramp": "Store network expansion", "loyalty_launch": "Membership launch",
    "popup": "Market-test pop-up", "announced": "Announced",
}
FIT_POINTS = {                # who buys a WhatsApp / social CRM like Omnichat
    "fashion_beauty_brand": 25,   # Omnichat's home turf: FILA, L'Occitane, SMCP, Dyson
    "brand_operator": 24,         # groups that run several brands in market
    "multibrand_retailer": 22,    # beauty / department-store style retailers
    "lifestyle_electronics": 18,
    "fnb": 14,
    "retailer_incumbent": 10,     # already bought a loyalty / CRM stack recently
    "other": 6,
}
FIT_LABEL = {
    "fashion_beauty_brand": "Fashion & beauty brand", "brand_operator": "Brand operator group",
    "multibrand_retailer": "Multi-brand retailer", "lifestyle_electronics": "Lifestyle & electronics",
    "fnb": "F&B", "retailer_incumbent": "Retailer with existing CRM", "other": "Other",
}
MARKET = {  # country -> (region label, points). Omnichat's live markets score highest.
    "Hong Kong": ("Greater China", 15), "Taiwan": ("Greater China", 15),
    "Singapore": ("Southeast Asia", 15), "Malaysia": ("Southeast Asia", 15),
    "Thailand": ("Southeast Asia", 15),
    "Japan": ("Expansion market", 10), "Korea": ("Expansion market", 10),
    "Australia": ("Expansion market", 10),
    "Indonesia": ("Southeast Asia", 8), "Philippines": ("Southeast Asia", 8),
    "Vietnam": ("Southeast Asia", 8),
}
LIVE_TRIGGERS = ("market_entry", "opening_soon", "ramp", "loyalty_launch", "popup")


def timing_points(event_date, today, trigger=None):
    """Chat volume and tool decisions peak in the months around opening day."""
    if trigger == "announced":
        return 8
    if not event_date:
        return 6
    days = (today - dt.date.fromisoformat(event_date)).days   # positive = in the past
    if 0 <= days <= 90:
        return 20
    if -120 <= days < 0:
        return 18
    if 90 < days <= 180:
        return 15
    if -240 <= days < -120:
        return 12
    if 180 < days <= 365:
        return 8
    return 3


def score(lead, today):
    region, market = MARKET.get(lead.get("country", ""), ("Other", 5))
    parts = {
        "Trigger": TRIGGER_POINTS.get(lead.get("trigger_type"), 8),
        "Timing": timing_points(lead.get("event_date"), today, lead.get("trigger_type")),
        "Buyer fit": FIT_POINTS.get(lead.get("buyer_type"), 6),
        "Market": market,
        "Contact": 10 if lead.get("contact_name") else 8 if lead.get("warm_path") else 3,
    }
    total = sum(parts.values())
    tier = "A" if total >= 88 else "B" if total >= 75 else "C"
    if not lead.get("verified") and tier == "A":   # auto-found leads need a human check first
        tier = "B"
    lead.update(region=region, score=total, tier=tier, breakdown=parts,
                trigger_label=TRIGGER_LABEL.get(lead.get("trigger_type"), "Signal"),
                industry=FIT_LABEL.get(lead.get("buyer_type"), "Other"),
                why_spot=lead.get("why_now", ""))
    lead.setdefault("who", "Head of CRM / E-commerce")
    lead["opener"] = opener(lead)
    return lead


def opener(lead):
    co, where = lead["company"], lead.get("country") or "the region"
    first = {
        "market_entry": f"Saw that {co} has opened in {where}.",
        "opening_soon": f"Saw that {co} is opening in {where} soon.",
        "ramp": f"Saw that {co} is adding stores in {where}.",
        "loyalty_launch": f"Saw that {co} has launched a new membership programme.",
        "popup": f"Saw the {co} pop-up in {where}.",
    }.get(lead.get("trigger_type"), f"Saw that {co} is planning to open in {where}.")
    rest = ("In the first months in a market, most questions come in on WhatsApp and Instagram, "
            "and store staff answer them from their own phones, so nobody can see which chats turned into sales. "
            "Worth 15 minutes to see how brands like L'Occitane and FILA run that from one inbox?")
    return f"{first} {rest}"


# ---------------------------------------------------------------- live scan

QUERIES = [  # (query, buyer-type hint)
    ('"first store" Hong Kong brand opens', "fashion_beauty_brand"),
    ('"first store" Taiwan Taipei brand opens', "fashion_beauty_brand"),
    ('"first store" Singapore brand opens', "fashion_beauty_brand"),
    ('"first store" Malaysia Kuala Lumpur brand opens', "fashion_beauty_brand"),
    ('"first store" Thailand Bangkok brand opens', "fashion_beauty_brand"),
    ('flagship store opens Hong Kong OR Singapore OR Malaysia beauty', "fashion_beauty_brand"),
    ('pop-up Bangkok OR Taipei OR "Kuala Lumpur" first brand', "fashion_beauty_brand"),
    ('launches membership programme retailer Malaysia OR Singapore OR Thailand OR "Hong Kong"', "multibrand_retailer"),
]

TRIGGER_WORDS = [
    ("loyalty_launch", r"\b(membership|loyalty|rewards programme|rewards program)\b"),
    ("popup", r"\bpop-?up\b"),
    ("market_entry", r"\b(first store|debut|enters|opens first|first outlet|lands in)\b"),
    ("opening_soon", r"\b(to open|is opening|set to open|will open|coming to)\b"),
    ("ramp", r"\b(expands|expansion|flagship|new store|largest)\b"),
    ("announced", r"\b(plans|announces)\b"),
]
INDUSTRY_WORDS = [
    ("fnb", r"\b(coffee|cafe|café|restaurant|hotpot|bakery|tea|burger|food)\b"),
    ("multibrand_retailer", r"\b(department store|beauty retailer|retailer|mall)\b"),
    ("lifestyle_electronics", r"\b(electronics|phone|gadget|audio)\b"),
    ("fashion_beauty_brand", r"\b(fashion|beauty|cosmetic|skincare|apparel|label|sneaker|footwear|bag)\b"),
]
VERB = re.compile(r"\s(opens|opened|debuts|enters|lands|launches|unveils|to open|is opening|set to open|will open|expands|brings)\b", re.I)


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (lead-radar)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def classify(text, table, default):
    for name, pat in table:
        if re.search(pat, text, re.I):
            return name
    return default


def find_country(text):
    for c in sorted(MARKET, key=len, reverse=True):
        if c.lower() in text.lower():
            return c
    for city, c in [("Kuala Lumpur", "Malaysia"), ("Johor", "Malaysia"), ("Penang", "Malaysia"),
                    ("Taipei", "Taiwan"), ("Taichung", "Taiwan"), ("Kaohsiung", "Taiwan"),
                    ("Bangkok", "Thailand"), ("Causeway Bay", "Hong Kong"),
                    ("Tsim Sha Tsui", "Hong Kong"), ("Orchard", "Singapore")]:
        if city.lower() in text.lower():
            return c
    return ""


def scan_live(days, today, limit=None):
    leads, seen = [], set()
    for q, hint in QUERIES[:limit]:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": f"{q} when:{days}d", "hl": "en-US", "gl": "US", "ceid": "US:en"})
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:  # network blocked, rate-limited, etc.
            print(f"  ! skipped query ({e.__class__.__name__}): {q}", file=sys.stderr)
            continue
        for item in root.iter("item"):
            title = html.unescape(item.findtext("title") or "")
            link = item.findtext("link") or ""
            try:
                pub = dt.datetime.strptime(item.findtext("pubDate")[:16], "%a, %d %b %Y").date()
            except Exception:
                pub = today
            headline = title.rsplit(" - ", 1)[0]
            m = VERB.search(headline)
            if not m:
                continue
            company = headline[:m.start()].strip(" '\"")
            if not (2 <= len(company) <= 40) or company.lower() in seen:
                continue
            country = find_country(headline)
            if not country:
                continue
            seen.add(company.lower())
            leads.append({
                "company": company, "site": "", "country": country,
                "buyer_type": classify(headline, INDUSTRY_WORDS, hint),
                "trigger_type": classify(headline, TRIGGER_WORDS, "announced"),
                "event_date": pub.isoformat(), "date_note": f"News dated {pub.isoformat()}",
                "summary": headline, "why_now": "",
                "proof_url": link, "verified": False, "source": "auto",
            })
    return leads


def merge(seed, live):
    names = {s["company"].lower() for s in seed}
    return seed + [l for l in live if not any(n in l["company"].lower() or l["company"].lower() in n for n in names)]


# ---------------------------------------------------------------- outputs

def write_outputs(leads, out_dir, today):
    leads.sort(key=lambda x: (-x["score"], x["company"]))
    meta = {"generated": today.isoformat(), "count": len(leads),
            "tiers": {t: sum(1 for l in leads if l["tier"] == t) for t in "ABC"}}
    data = {"meta": meta, "leads": leads}
    with open(os.path.join(out_dir, "radar.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    cols = ["tier", "score", "company", "site", "country", "industry", "trigger_label",
            "event_date", "date_note", "who", "why_spot", "opener", "proof_url", "verified"]
    with open(os.path.join(out_dir, "radar.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(leads)
    tpl = os.path.join(HERE, "template.html")
    if os.path.exists(tpl):
        page = open(tpl, encoding="utf-8").read().replace(
            "/*__DATA__*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
        with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(page)
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-live", action="store_true", help="skip the news scan")
    ap.add_argument("--days", type=int, default=60, help="news window in days")
    ap.add_argument("--seed", default=os.path.join(HERE, "seed_leads.json"))
    ap.add_argument("--out", default=HERE)
    ap.add_argument("--today", default=None, help="score as of YYYY-MM-DD")
    a = ap.parse_args(argv)
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()

    seed = json.load(open(a.seed, encoding="utf-8"))
    live = [] if a.no_live else scan_live(a.days, today)
    print(f"  seed {len(seed)} | live {len(live)}")
    leads = [score(l, today) for l in merge(seed, live)]
    meta = write_outputs(leads, a.out, today)
    print(f"  {meta['count']} leads: A {meta['tiers']['A']}, B {meta['tiers']['B']}, C {meta['tiers']['C']}")


if __name__ == "__main__":
    main()
