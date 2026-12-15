"""Pravah Times: RSS se asli khabar -> Gemini se Hindi post -> Threads par publish."""
import datetime as dt
import email.utils
import html
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import requests

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DAY_START = 6 * 60      # pehli post 06:00 IST
GAP = 30                # minute
AMAR = "https://www.amarujala.com/rss/"
# Hindi sites ke general feeds (11 sites). Jo feed band ho wo apne aap skip ho jati hai.
GENERAL = [
    AMAR + "breaking-news.xml",                                        # Amar Ujala
    AMAR + "india-news.xml",
    AMAR + "editors-pick.xml",
    "https://feeds.feedburner.com/ndtvkhabar-latest",                  # NDTV Khabar
    "https://www.aajtak.in/rssfeeds/?id=home",                         # Aaj Tak
    "https://hindi.news18.com/rss/khabar/nation/nation.xml",           # News18 India
    "https://www.tv9hindi.com/feed",                                   # TV9 Hindi
    "https://hindi.oneindia.com/rss/hindi-news-fb.xml",                # Oneindia Hindi
    "https://www.bhaskar.com/rss-feed/1061/",                          # Dainik Bhaskar
    "https://www.bhaskarhindi.com/rss/national",                       # Bhaskar Hindi
    "https://www.nayaindia.com/feed",                                  # Naya India
    "https://navbharattimes.indiatimes.com/langapi/sitemap/gstandrssfeed.xml",  # Navbharat Times
]
LOCAL = ["https://feeds.feedburner.com/timesofmalwa"]                  # Times of Malwa (MP/Indore)

MP_WORDS = ["मध्य प्रदेश", "मध्यप्रदेश", "भोपाल", "इंदौर", "उज्जैन", "ग्वालियर", "जबलपुर", "मोहन यादव", "एमपी"]
CRICKET_WORDS = ["क्रिकेट", "टी20", "वनडे", "आईपीएल", "बीसीसीआई", "टीम इंडिया", "बल्लेबाज", "गेंदबाज", "विकेट"]
WORLD_WORDS = ["अमेरिका", "चीन", "रूस", "यूक्रेन", "ब्रिटेन", "जापान", "ट्रंप", "पुतिन", "संयुक्त राष्ट्र",
               "इजरायल", "ईरान", "यूरोप", "पाकिस्तान", "बांग्लादेश", "फ्रांस", "जर्मनी", "कनाडा", "ऑस्ट्रेलिया"]
POLITICS = ["सरकार", "मंत्री", "संसद", "विधानसभा", "चुनाव", "भाजपा", "बीजेपी", "कांग्रेस",
            "मुख्यमंत्री", "प्रधानमंत्री", "विपक्ष", "कैबिनेट", "सांसद", "विधायक", "विधेयक", "राज्यसभा", "लोकसभा"]

# own = seedhe in feeds ki sab khabrein, words = GENERAL+LOCAL feeds se sirf in shabdon wali khabrein
CATS = {
    "trending": {"own": GENERAL, "words": None},
    "national": {"own": GENERAL, "words": None},
    "politics": {"own": [], "words": POLITICS},
    "mp": {"own": [AMAR + "madhya-pradesh.xml"], "words": MP_WORDS},
    "indore": {"own": [AMAR + "indore.xml"], "words": ["इंदौर"]},
    "cricket": {"own": [AMAR + "cricket.xml"], "words": CRICKET_WORDS},
    "international": {"own": [AMAR + "world.xml"], "words": WORLD_WORDS},
}
# 40 slots (har 30 minute, subah 6 se raat 2 baje tak): indore 2, mp 2, politics 3, international 2, cricket 2, baaki India trending
SPECIAL = {4: "politics", 6: "indore", 10: "cricket", 12: "mp", 16: "international", 20: "politics",
           26: "indore", 28: "cricket", 30: "mp", 34: "politics", 38: "international"}
PLAN = [SPECIAL.get(i, "trending") for i in range(40)]

# Aarop aur sensitive khabrein auto-post nahi hongi
SKIP = ["आरोप", "रेप", "दुष्कर्म", "बलात्कार", "आत्महत्या", "सुसाइड", "खुदकुशी", "अश्लील", "यौन",
        "नाबालिग", "राशिफल", "Horoscope", "सेक्स", "न्यूड", "हनीट्रैप", "अवैध संबंध", "प्रेम प्रसंग",
        "हत्या", "मर्डर", "कत्ल", "खून", "लाश", "शव", "गोली", "फायरिंग", "हमला", "हिंसा", "हिंसक", "दंगा",
        "आतंक", "आतंकी", "धमाका", "विस्फोट", "बम", "चाकू", "तलवार", "मारपीट", "पिटाई", "बवाल", "झड़प",
        "मौत", "मृत", "निधन", "हादसा", "दुर्घटना", "फांसी", "गिरफ्तार", "कांड", "छेड़छाड़", "तस्करी",
        "नक्सल", "एनकाउंटर", "युद्ध"]

DOWN = False  # Gemini band ho to baar-baar koshish na ho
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


STOP = {"में", "पर", "की", "का", "के", "से", "को", "ने", "है", "हैं", "और", "एक", "भी", "कि", "लिए",
        "बाद", "क्या", "कैसे", "जानें", "खबर", "देखें", "यहां", "अब", "आज"}
HEAD = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/124.0 Safari/537.36",
        "Accept": "application/rss+xml, application/xml, text/xml, */*"}
_cache = {}


def tokens(text):
    words = re.findall(r"[\u0900-\u097FA-Za-z0-9]+", text)
    return {w for w in words if len(w) > 2 and w not in STOP}


def parse_date(text):
    try:
        when = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            when = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    return when if when.tzinfo else when.replace(tzinfo=IST)


def fetch_url(url):
    """Ek feed ki saari khabrein [(samay, item)] (ek run mein ek hi baar download)."""
    if url in _cache:
        return _cache[url]
    out = []
    try:
        r = requests.get(url, timeout=30, headers=HEAD)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        for node in root.iter("item"):
            desc = node.findtext("description") or node.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
            date = node.findtext("pubDate") or node.findtext("{http://purl.org/dc/elements/1.1/}date") or ""
            item = {"title": clean(node.findtext("title")), "description": clean(desc)[:700],
                    "link": clean(node.findtext("link")), "src": url.split("/")[2]}
            when = parse_date(date.strip())
            if when and item["title"] and item["link"]:
                out.append((when, item))
    except Exception as e:
        print(f"Feed band/kharab ({url.split('/')[2]}): {str(e)[:80]}")
    _cache[url] = out
    return out


def similar(a, b, ratio=0.5, need=3):
    x, y = tokens(a), tokens(b)
    common = len(x & y)
    return common >= need and common / min(len(x), len(y)) >= ratio


def fetch(category):
    conf = CATS[category]
    limit = dt.datetime.now(IST) - dt.timedelta(hours=8)
    items, seen = [], set()
    pool = [] if conf["words"] is None else GENERAL + LOCAL
    for url in conf["own"] + [u for u in pool if u not in conf["own"]]:
        for when, item in fetch_url(url):
            text = item["title"] + " " + item["description"]
            if url not in conf["own"] and not any(w in text for w in conf["words"]):
                continue
            if when > limit and item["link"] not in seen:
                seen.add(item["link"])
                items.append((when, item))
    items.sort(key=lambda x: x[0], reverse=True)
    if category == "trending":  # jis khabar ko zyada sites ne chhapa wo pehle
        def votes(it):
            return len({o["src"] for _, o in items if o["src"] != it["src"] and similar(it["title"], o["title"], 0.4, 2)})
        items.sort(key=lambda x: votes(x[1]), reverse=True)
    return [i for _, i in items]


def candidates(category, used, titles=()):
    out = []
    for item in fetch(category):
        text = item["title"] + " " + item["description"]
        if item["link"] in used or any(word in text for word in SKIP):
            continue
        if any(similar(item["title"], t) for t in titles):
            continue
        if any(similar(item["title"], o["title"]) for o in out):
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
    limit = dt.datetime.now(IST) - dt.timedelta(hours=8)
    for url in dict.fromkeys(GENERAL + LOCAL + [u for c in CATS.values() for u in c["own"]]):
        rows = fetch_url(url)
        fresh = sum(1 for w, _ in rows if w > limit)
        print(f"{url[8:62]:54} kul {len(rows):3} | pichhle 8 ghante ki {fresh:3}")
    for cat in CATS:
        print(f"Category {cat}: {len(candidates(cat, set()))} khabrein")


def write_post(item, category):
    global DOWN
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
    post = ""
    for model in dict.fromkeys([MODEL, "gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]):
        for wait in (0, 8, 20):
            time.sleep(wait)
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=90,
            )
            if r.ok:
                break
            print(f"Gemini {model} error {r.status_code}")
            if r.status_code not in (429, 500, 503):
                break  # model hi nahi mila ya key ki dikkat: agla model
        if r.ok:
            parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
            post = "".join(p.get("text", "") for p in parts if not p.get("thought")).replace("**", "").strip()
            if post:
                break
    if not r.ok and not post:
        print("Gemini abhi kaam nahi kar raha, agli baar koshish hogi:", r.text[:200])
        DOWN = True
        return None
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
            if DOWN:
                return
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


def push_history():
    """history.json GitHub par save, taaki agla run yaad rakhe ki kya post ho chuka."""
    for cmd in (["git", "config", "user.name", "pravah-bot"],
                ["git", "config", "user.email", "bot@users.noreply.github.com"],
                ["git", "add", "history.json"], ["git", "commit", "-m", "history"],
                ["git", "pull", "--rebase"], ["git", "push"]):
        subprocess.run(cmd, capture_output=True)


def loop(minutes=340, pause=120):
    """Lagbhag 6 ghante chalta hai: har 2 minute dekhta hai ki post ka time hua ya nahi."""
    global DOWN
    end = time.time() + minutes * 60
    while time.time() < end:
        _cache.clear()
        DOWN = False
        try:
            before = load()["last_slot"]
            if due(load()):
                main()
                if load()["last_slot"] != before:
                    push_history()
        except SystemExit as e:
            print("Ruka:", e)
        except Exception as e:
            print("Galti (aage chalta rahega):", str(e)[:200])
        time.sleep(pause)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "gate":
        gate()
    elif len(sys.argv) > 1 and sys.argv[1] == "loop":
        loop()
    else:
        main()
