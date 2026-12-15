"""Pravah Times: RSS se asli khabar -> Gemini se Hindi post -> Threads par publish."""
import datetime as dt
import email.utils
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET

import requests

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DAY_START = 6 * 60      # pehli post 06:00 IST
GAP = 30                # minute
BASE = "https://www.amarujala.com/rss/"
FEEDS = {
    "mp": "madhya-pradesh.xml",
    "indore": "indore.xml",
    "cricket": "cricket.xml",
    "national": "india-news.xml",
    "politics": "india-news.xml",
    "international": "world.xml",
    "trending": ["breaking-news.xml", "editors-pick.xml", "india-news.xml"],
}
# 48 slots (har 30 minute, 24 ghante): indore 2, mp 2, politics 3, international 2, cricket 2, baaki India trending
SPECIAL = {4: "politics", 6: "indore", 10: "cricket", 12: "mp", 16: "international", 20: "politics",
           30: "indore", 34: "cricket", 36: "mp", 40: "politics", 44: "international"}
PLAN = [SPECIAL.get(i, "trending") for i in range(48)]

POLITICS = ["सरकार", "मंत्री", "संसद", "विधानसभा", "चुनाव", "भाजपा", "बीजेपी", "कांग्रेस",
            "मुख्यमंत्री", "प्रधानमंत्री", "विपक्ष", "कैबिनेट", "सांसद", "विधायक", "नीति", "बिल", "विधेयक"]

# Aarop aur sensitive khabrein auto-post nahi hongi
SKIP = ["आरोप", "रेप", "दुष्कर्म", "बलात्कार", "आत्महत्या", "सुसाइड", "खुदकुशी", "अश्लील", "यौन",
        "नाबालिग", "राशिफल", "Horoscope", "सेक्स", "न्यूड", "हनीट्रैप", "अवैध संबंध", "प्रेम प्रसंग",
        "हत्या", "मर्डर", "कत्ल", "खून", "लाश", "शव", "गोली", "फायरिंग", "हमला", "हिंसा", "हिंसक", "दंगा",
        "आतंक", "आतंकी", "धमाका", "विस्फोट", "बम", "चाकू", "तलवार", "मारपीट", "पिटाई", "बवाल", "झड़प",
        "मौत", "मृत", "निधन", "हादसा", "दुर्घटना", "फांसी", "गिरफ्तार", "कांड", "छेड़छाड़", "तस्करी",
        "नक्सल", "एनकाउंटर", "जंग", "युद्ध"]

HISTORY = "history.json"
THREADS = "https://graph.threads.net/v1.0/me/"
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def load():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {"links": [], "titles": [], "last_slot": "", "last_time": 0}


def save(data):
    data["links"] = data["links"][-1000:]
    data["titles"] = data.get("titles", [])[-500:]
    with open(HISTORY, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def current_slot(now):
    shifted = now - dt.timedelta(minutes=DAY_START)
    number = (shifted.hour * 60 + shifted.minute) // GAP
    return number, f"{shifted.date()}#{number}"


def clean(text):
    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(text or "")).split())


def fetch(category):
    files = FEEDS[category]
    files = [files] if isinstance(files, str) else files
    items, seen = [], set()
    for name in files:
        try:
            r = requests.get(BASE + name, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            root = ET.fromstring(r.content)
        except Exception as e:
            print(f"Feed problem ({name}): {e}")
            continue
        for node in root.iter("item"):
            item = {k: clean(node.findtext(k)) for k in ("title", "description", "link", "pubDate")}
            try:
                when = email.utils.parsedate_to_datetime(item["pubDate"])
                if when.tzinfo is None:
                    when = when.replace(tzinfo=IST)
            except (TypeError, ValueError):
                continue
            age = dt.datetime.now(IST) - when
            if item["title"] and item["link"] and item["link"] not in seen and age < dt.timedelta(hours=24):
                seen.add(item["link"])
                items.append((when, item))
    return [i for _, i in sorted(items, key=lambda x: x[0], reverse=True)]


def similar(a, b):
    x, y = set(a.split()), set(b.split())
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= 0.6


def candidates(category, used, titles=()):
    out = []
    for item in fetch(category):
        text = item["title"] + " " + item["description"]
        if item["link"] in used or any(word in text for word in SKIP):
            continue
        if any(similar(item["title"], t) for t in titles):
            continue
        if category == "politics" and not any(w in text for w in POLITICS):
            continue
        # bahut chhoti jankari par AI andaaza lagata hai, isliye chhod do
        if len(item["description"]) < 60:
            continue
        out.append(item)
    return out


def numbers(text):
    text = text.translate(str.maketrans("०१२३४५६७८९", "0123456789")).replace(",", "")
    return set(re.findall(r"\d+", text))


def length(text):
    # Threads emoji ko UTF-8 bytes mein ginta hai
    return sum(len(c.encode()) if ord(c) > 0x2100 else 1 for c in text)


def check_feeds():
    for cat in FEEDS:
        try:
            print(f"Feed {cat}: {len(candidates(cat, set()))} khabrein")
        except Exception as e:
            print(f"Feed {cat}: ERROR {e}")


def write_post(item, category):
    prompt = f"""Tum Hindi news page "Pravah Times" ke editor ho. Neeche di gayi khabar par Threads post likho.
Niyam:
- Aasaan bolchaal wali Hindi (Devanagari).
- Sirf di gayi jankari use karo. Apni taraf se koi fact, number, naam ya andaaza mat jodo.
- Source ke vakya copy mat karo, apne shabdon mein likho.
- Koi gali, adult ya hinsak shabd nahi (hatya, maut, hamla, khoon jaise bhi nahi), na aarop, raay ya kisi ka paksh.
- Format bilkul aisa:
  emoji + chhota dhamakedar headline (jaise "🚨 मध्य प्रदेश में फिर बढ़ी ठंड!"),
  agli line emoji se shuru, 2-3 chhote vakya jisme asli baat (kya, kahan, kab, kitna),
  khali line, emoji + ek line ki is khabar mein aage kya,
  khali line, "💬" ke saath logon se ek aasaan sawaal,
  khali line, 2-3 hashtags aur #PravahTimes.
- Maut ya haadse ki khabar mein sawaal aur jashn wale emoji mat lagao.
- "बड़ी खबर सामने आई है" jaisi khokhli lines nahi, seedha asli baat batao.
- Kul 380 characters se kam.
- Poori post mein sirf ek sawaal (💬 wala). Emoji khabar se match karein.
- Pehli line (headline) 6-10 shabd ki ho: rukne par majboor kare, par jhooth ya clickbait nahi.
- Sirf post likho, aur kuch nahi.

Category: {category}
Headline: {item['title']}
Jankari: {item['description']}"""
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=90,
    )
    if not r.ok:
        sys.exit(f"Gemini error {r.status_code}: {r.text[:500]}")
    parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
    post = "".join(p.get("text", "") for p in parts if not p.get("thought")).replace("**", "").strip()
    if not post:
        return None
    # AI ne koi naya number joda to post reject
    extra = numbers(post) - numbers(item["title"] + " " + item["description"])
    if extra or length(post) > 490 or any(word in post for word in SKIP):
        print("Post reject hui:", extra or "lambi ya sensitive")
        return None
    return post


def publish(text, link):
    token = os.environ["THREADS_TOKEN"]
    r = requests.post(THREADS + "threads", timeout=60, data={
        "media_type": "TEXT", "text": text, "access_token": token})
    if not r.ok:
        sys.exit(f"Threads error {r.status_code}: {r.text[:500]}")
    time.sleep(30)
    r = requests.post(THREADS + "threads_publish", timeout=60, data={
        "creation_id": r.json()["id"], "access_token": token})
    if not r.ok:
        sys.exit(f"Publish error {r.status_code}: {r.text[:500]}")


def due(data):
    number, slot = current_slot(dt.datetime.now(IST))
    return number < len(PLAN) and slot != data["last_slot"] and time.time() - data["last_time"] >= 25 * 60


def gate():
    """GitHub Actions ke liye: abhi post ka time hai ya nahi (tab hi bhaari tools install honge)."""
    go = os.getenv("TEST_MODE") == "true" or due(load())
    print("go =", go)
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"go={'true' if go else 'false'}\n")


def main():
    test = os.getenv("TEST_MODE") == "true"
    if test:
        check_feeds()
    data = load()
    number, slot = current_slot(dt.datetime.now(IST))
    if not test:
        if not due(data):
            print("Abhi post ka time nahi hai.")
            return
    category = PLAN[number % len(PLAN)]

    for cat in dict.fromkeys([category, "trending", "national"]):
        try:
            items = candidates(cat, set(data["links"]), data.get("titles", []))
        except Exception as e:
            print(f"Feed problem ({cat}): {e}")
            continue
        for item in items[:3]:
            post = write_post(item, cat)
            if not post:
                time.sleep(5)
                continue
            print(f"--- {cat} ---\n{post}\n{item['link']}")
            if test:
                print("\nTEST MODE: kuch publish nahi hua.")
                return
            publish(post, item["link"])
            data["links"].append(item["link"])
            data.setdefault("titles", []).append(item["title"])
            data.update(last_slot=slot, last_time=time.time())
            save(data)
            print("Publish ho gaya ✅")
            return
    print("Koi nayi khabar nahi mili.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "gate":
        gate()
    else:
        main()
