"""Har post ke liye HTML/CSS se Pravah Times news card banata hai, phir bot.py chalata hai."""
import base64
import datetime as dt
import html
import os
import re
import time

import requests

import bot

LOGO = "https://pravahtimes.com/wp-content/uploads/2026/07/cropped-WhatsApp-Image-2026-07-02-at-4.54.55-PM.jpeg"
STYLES = [  # (link ka hissa, label, rang)
    ("cricket", "क्रिकेट", "#00C27A"),
    ("sports", "खेल", "#00C27A"),
    ("indore", "इंदौर", "#A855F7"),
    ("madhya-pradesh", "मध्य प्रदेश", "#FF8A00"),
    ("world", "दुनिया", "#2F9BFF"),
    ("india-news", "देश", "#FF3B4E"),
    ("business", "कारोबार", "#14B8A6"),
    ("entertainment", "मनोरंजन", "#EC4899"),
    ("technology", "टेक", "#6366F1"),
]

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
:root{--c:__COLOR__;--y:#FFE14D}
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;position:relative;overflow:hidden;color:#fff;
 font-family:'Noto Sans Devanagari','Noto Sans','Noto Color Emoji',sans-serif;
 background:linear-gradient(168deg,var(--c) 0%,color-mix(in srgb,var(--c) 55%,#0B1026) 30%,#0B1026 68%,#060918 100%)}
.blob{position:absolute;border-radius:50%;filter:blur(2px)}
.b1{width:700px;height:700px;right:-260px;top:-240px;background:rgba(255,255,255,.16)}
.b2{width:420px;height:420px;right:-120px;top:-100px;background:rgba(255,255,255,.12)}
.b3{width:520px;height:520px;left:-260px;bottom:140px;background:color-mix(in srgb,var(--c) 45%,transparent)}
.dots{position:absolute;inset:0;opacity:.10;background-image:radial-gradient(#fff 2px,transparent 2px);background-size:44px 44px}
.wrap{position:absolute;inset:0 0 128px 0;padding:54px 64px 0;display:flex;flex-direction:column}
.top{display:flex;justify-content:space-between;align-items:center;height:170px}
.logo{background:#fff;border-radius:30px;padding:14px;height:160px;min-width:160px;display:flex;align-items:center;justify-content:center;
 box-shadow:0 16px 44px rgba(0,0,0,.4)}
.logo img{max-height:132px;max-width:380px;object-fit:contain}
.chips{display:flex;flex-direction:column;align-items:flex-end;gap:14px}
.chip{padding:6px 32px;border-radius:50px;font-size:36px;font-weight:800;line-height:1.5}
.cat{background:#fff;color:var(--c);box-shadow:0 10px 30px rgba(0,0,0,.3)}
.live{background:rgba(0,0,0,.35);border:2px solid rgba(255,255,255,.35);display:flex;align-items:center;gap:12px;font-size:30px;font-weight:700}
.live i{width:18px;height:18px;border-radius:50%;background:#FF3B30;box-shadow:0 0 0 7px rgba(255,59,48,.35)}
.mid{flex:1;min-height:0;display:flex;align-items:center;margin:20px 0 8px}
.bar{width:14px;align-self:stretch;margin:14px 34px 14px 0;border-radius:10px;background:linear-gradient(var(--y),#fff)}
.txt{flex:1;min-width:0}
.ico{font-size:96px;line-height:1.1;margin-bottom:6px}
#h{font-weight:800;line-height:1.38;-webkit-text-stroke:1.5px currentColor;text-shadow:0 6px 28px rgba(0,0,0,.5)}
#h b{color:var(--y);font-weight:800}
.pts{display:flex;flex-direction:column;gap:16px;margin-bottom:26px}
.pt{display:flex;gap:20px;align-items:center;background:rgba(255,255,255,.12);border:2px solid rgba(255,255,255,.22);
 border-radius:26px;padding:18px 26px}
.pt .e{font-size:50px;line-height:1}
.pt span{font-size:35px;font-weight:600;line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.foot{position:absolute;left:0;right:0;bottom:0;height:128px;background:#fff;color:#0B1026;
 display:flex;align-items:center;justify-content:space-between;padding:0 64px;border-top:12px solid var(--y)}
.foot .d{font-size:36px;font-weight:700}
.foot .f{font-size:36px;font-weight:800;color:var(--c)}
</style></head><body><div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div><div class="dots"></div>
<div class="wrap">
 <div class="top">__LOGO__<div class="chips"><div class="chip cat">__LABEL__</div><div class="chip live"><i></i>ताज़ा खबर</div></div></div>
 <div class="mid" id="mid"><div class="bar"></div><div class="txt"><div class="ico">__ICON__</div><div id="h">__HEAD__</div></div></div>
 <div class="pts">__POINTS__</div>
</div>
<div class="foot"><div class="d">__DATE__</div><div class="f">रोज़ाना ताज़ा खबरें 🔔</div></div>
<script>
function fit(){const h=document.getElementById('h'),mid=document.getElementById('mid');
 const max=mid.clientHeight-130;let s=108;
 while(s>44){h.style.fontSize=s+'px';if(h.offsetHeight<=max)break;s-=4}}
fit();
</script></body></html>"""


def split_emoji(line):
    """Line ke shuru ka emoji alag, baaki text alag."""
    i = 0
    while i < len(line):
        c = line[i]
        if c.isalnum() or "ऀ" <= c <= "ॿ":
            break
        i += 1
    return line[:i].strip(), line[i:].strip()


def parse(post):
    lines = [l.strip() for l in post.strip().splitlines() if l.strip()]
    icon, head = split_emoji(lines[0])
    head = re.sub(r"#\S+", "", head).strip()
    points = []
    for l in lines[1:]:
        if l.startswith("#") or l.startswith("💬") or l.endswith("?"):
            continue
        e, t = split_emoji(l)
        if t:
            points.append((e or "📌", t))
    return icon or "📰", head, points[:2]


def hook_html(head):
    words = head.split()
    n = max(2, round(len(words) * 0.4)) if len(words) > 3 else 1
    return f"<b>{html.escape(' '.join(words[:n]))}</b> {html.escape(' '.join(words[n:]))}"


def load_logo():
    try:
        r = requests.get(LOGO, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        mime = r.headers.get("content-type", "image/jpeg").split(";")[0]
        return f'<div class="logo"><img src="data:{mime};base64,{base64.b64encode(r.content).decode()}"></div>'
    except Exception as e:
        print(f"Logo nahi mila: {e}")
        return '<div></div>'


def render(post, link, logo=None):
    from playwright.sync_api import sync_playwright
    label, color = next(((l, c) for k, l, c in STYLES if k in link), ("ट्रेंडिंग", "#FF3B4E"))
    icon, head, points = parse(post)
    pts = "".join(f'<div class="pt"><div class="e">{html.escape(e)}</div><span>{html.escape(t)}</span></div>'
                  for e, t in points)
    page = (PAGE.replace("__COLOR__", color).replace("__LABEL__", label)
            .replace("__ICON__", html.escape(icon)).replace("__HEAD__", hook_html(head))
            .replace("__POINTS__", pts).replace("__LOGO__", load_logo() if logo is None else logo)
            .replace("__DATE__", dt.datetime.now(bot.IST).strftime("%d.%m.%Y")))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 1080, "height": 1350})
        pg.set_content(page)
        pg.evaluate("document.fonts.ready")
        pg.evaluate("fit()")
        data = pg.screenshot(type="jpeg", quality=88)
        browser.close()
    return data


def upload(data):
    # Threads ko image ka public link chahiye: repo mein rakhte hain, post ke baad hata denge
    repo = os.environ["GITHUB_REPOSITORY"]
    url = f"https://api.github.com/repos/{repo}/contents/cards/{int(time.time())}.jpg"
    head = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}
    r = requests.put(url, headers=head, timeout=60,
                     json={"message": "card", "content": base64.b64encode(data).decode()})
    r.raise_for_status()
    c = r.json()["content"]
    return c["download_url"], url, c["sha"], head


def remove(url, sha, head):
    try:
        requests.delete(url, headers=head, timeout=60, json={"message": "card hata", "sha": sha})
    except Exception as e:
        print("Card delete nahi hua:", e)


text_publish = bot.publish
text_write = bot.write_post


def write_post(item, category):
    post = text_write(item, category)
    if post and os.getenv("TEST_MODE") == "true":
        try:
            print(f"Card test OK: {len(render(post, item['link'])) // 1024} KB")
        except Exception as e:
            print(f"Card ERROR: {e}")
    return post


def publish(text, link):
    token = os.environ["THREADS_TOKEN"]
    up = None
    try:
        up = upload(render(text, link))
        time.sleep(10)
        r = requests.post(bot.THREADS + "threads", timeout=60, data={
            "media_type": "IMAGE", "image_url": up[0], "text": text, "access_token": token})
        r.raise_for_status()
        creation = r.json()["id"]
        time.sleep(30)
        r = requests.post(bot.THREADS + "threads_publish", timeout=60, data={
            "creation_id": creation, "access_token": token})
        r.raise_for_status()
        print("Image ke saath post")
    except Exception as e:
        # error mein token na chhape
        print("Image nahi gayi, sirf text ja raha hai:", str(e).replace(token, "***"))
        text_publish(text, link)
    finally:
        if up:
            remove(*up[1:])


bot.write_post = write_post
bot.publish = publish

if __name__ == "__main__":
    bot.main()
