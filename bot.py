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
GAP = 45                # minute
BASE = "https://www.amarujala.com/rss/"
FEEDS = {
    "mp": "madhya-pradesh.xml",
    "indore": "indore.xml",
    "cricket": "cricket.xml",
    "national": "india-news.xml",
    "international": "world.xml",
    "trending": "breaking-news.xml",
}
# 30 slots: mp 3, indore 2, cricket 2, national 2, international 2, trending 19
PLAN = """trending mp trending trending indore trending cricket trending national trending
international trending mp trending trending indore trending trending national trending
cricket trending mp trending trending international trending trending trending trending""".split()

# Aarop aur sensitive khabrein auto-post nahi hongi
SKIP = ["आरोप", "रेप", "दुष्कर्म", "बलात्कार", "आत्महत्या", "सुसाइड", "खुदकुशी", "अश्लील",
        "यौन", "नाबालिग", "राशिफल", "Horoscope"]

HISTORY = "history.json"
THREADS = "https://graph.threads.net/v1.0/me/"
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def load():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {"links": [], "last_slot": "", "last_time": 0}


def save(data):
    data["links"] = data["links"][-1000:]
    with open(HISTORY, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def current_slot(now):
    shifted = now - dt.timedelta(minutes=DAY_START)
    number = (shifted.hour * 60 + shifted.minute) // GAP
    return number, f"{shifted.date()}#{number}"


def clean(text):
    return " ".join(re.sub(r"<[^>]+>", " ", html.unescape(text or "")).split())


def fetch(category):
    r = requests.get(BASE + FEEDS[category], timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    items = []
    for node in ET.fromstring(r.content).iter("item"):
        item = {k: clean(node.findtext(k)) for k in ("title", "description", "link", "pubDate")}
        try:
            when = email.utils.parsedate_to_datetime(item["pubDate"])
            if when.tzinfo is None:
                when = when.replace(tzinfo=IST)
        except (TypeError, ValueError):
            continue
        age = dt.datetime.now(IST) - when
        if item["title"] and item["link"] and age < dt.timedelta(hours=24):
            items.append((when, item))
    return [i for _, i in sorted(items, key=lambda x: x[0], reverse=True)]


def candidates(category, used):
    out = []
    for item in fetch(category):
        text = item["title"] + " " + item["description"]
        if item["link"] in used or any(word in text for word in SKIP):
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
- Koi gali, hinsak ya bhadkau shabd, aarop, raay ya kisi ka paksh nahi.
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


def main():
    test = os.getenv("TEST_MODE") == "true"
    if test:
        check_feeds()
    data = load()
    number, slot = current_slot(dt.datetime.now(IST))
    if not test:
        if number >= len(PLAN) or slot == data["last_slot"] or time.time() - data["last_time"] < 40 * 60:
            print("Abhi post ka time nahi hai.")
            return
    category = PLAN[number % len(PLAN)]

    for cat in dict.fromkeys([category, "trending", "mp"]):
        try:
            items = candidates(cat, set(data["links"]))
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
            data.update(last_slot=slot, last_time=time.time())
            save(data)
            print("Publish ho gaya ✅")
            return
    sys.exit("Koi nayi khabar nahi mili.")


if __name__ == "__main__":
    main()
