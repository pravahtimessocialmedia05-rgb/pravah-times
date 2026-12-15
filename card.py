"""Har post ke liye HTML/CSS se Pravah Times news card banata hai, phir bot.py chalata hai."""
import base64
import datetime as dt
import html
import os
import re
import sys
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
:root{--c:__COLOR__;--y:#FFE14D;--ink:#0E1430}
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;height:1350px;position:relative;overflow:hidden;color:#fff;
 font-family:'Noto Sans Devanagari','Noto Sans','Noto Color Emoji',sans-serif;background:#0B1230}
.hero{position:absolute;left:0;top:0;width:1080px;height:560px;background:var(--c);clip-path:polygon(0 0,100% 0,100% 80%,0 100%)}
.hero:before{content:"";position:absolute;right:-140px;top:-160px;width:620px;height:620px;border-radius:50%;background:rgba(255,255,255,.16)}
.hero:after{content:"";position:absolute;right:140px;top:90px;width:260px;height:260px;border-radius:50%;background:rgba(0,0,0,.14)}
.dots{position:absolute;left:0;right:0;top:560px;bottom:0;opacity:.08;background-image:radial-gradient(#fff 2px,transparent 2px);background-size:40px 40px}
.wrap{position:absolute;inset:0 0 112px 0;padding:50px 56px 0;display:flex;flex-direction:column}
.hdr{display:flex;justify-content:space-between;align-items:center;height:172px}
.logo{background:#fff;border-radius:30px;padding:14px;height:160px;min-width:160px;display:flex;align-items:center;justify-content:center;box-shadow:0 14px 40px rgba(0,0,0,.35)}
.logo img{max-height:132px;max-width:400px;object-fit:contain}
.tags{display:flex;flex-direction:column;align-items:flex-end;gap:14px}
.tag{font-size:36px;font-weight:800;padding:6px 34px;border-radius:14px;line-height:1.5}
.cat{background:#fff;color:var(--c)}
.live{background:#E11D2E;color:#fff;font-size:31px;display:flex;align-items:center;gap:12px}
.live i{width:16px;height:16px;border-radius:50%;background:#fff}
.card{position:relative;flex:1;min-height:0;margin-top:92px;background:#fff;color:var(--ink);border-radius:44px;
 padding:92px 52px 44px;display:flex;align-items:center;box-shadow:0 30px 70px rgba(0,0,0,.45);border-bottom:16px solid var(--c)}
.ico{position:absolute;left:44px;top:-64px;width:132px;height:132px;border-radius:50%;background:var(--y);
 display:flex;align-items:center;justify-content:center;font-size:74px;border:8px solid #fff;box-shadow:0 12px 30px rgba(0,0,0,.3)}
#h{font-weight:800;line-height:1.36;width:100%;-webkit-text-stroke:1px currentColor}
#h b{font-weight:800;background:linear-gradient(transparent 52%,var(--y) 52%);padding:0 6px;margin:0 -6px}
.pts{display:flex;flex-direction:column;gap:14px;margin-top:30px}
.pt{display:flex;align-items:center;gap:22px;background:rgba(255,255,255,.1);border:2px solid rgba(255,255,255,.2);border-radius:26px;padding:16px 26px}
.pt .n{flex:none;width:62px;height:62px;border-radius:50%;background:var(--c);color:#fff;font-size:36px;font-weight:800;display:flex;align-items:center;justify-content:center}
.pt span{font-size:35px;font-weight:600;line-height:1.38;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.foot{position:absolute;left:0;right:0;bottom:0;height:112px;background:var(--c);display:flex;align-items:center;justify-content:space-between;padding:0 56px;border-top:10px solid var(--y)}
.foot div{font-size:36px;font-weight:800}
</style></head><body><div class="hero"></div><div class="dots"></div>
<div class="wrap">
 <div class="hdr">__LOGO__<div class="tags"><div class="tag cat">__LABEL__</div><div class="tag live"><i></i>ताज़ा खबर</div></div></div>
 <div class="card" id="card"><div class="ico">__ICON__</div><div id="h">__HEAD__</div></div>
 <div class="pts">__POINTS__</div>
 <div style="height:30px"></div>
</div>
<div class="foot"><div>__DATE__</div><div>रोज़ाना ताज़ा खबरें 🔔</div></div>
<script>
function fit(){const h=document.getElementById('h'),card=document.getElementById('card');
 const max=card.clientHeight-92-44-6;let s=104;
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
    pts = "".join(f'<div class="pt"><div class="n">{i}</div><span>{html.escape(t)}</span></div>'
                  for i, (e, t) in enumerate(points, 1))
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
    if len(sys.argv) > 1 and sys.argv[1] == "loop":
        bot.loop()
    else:
        bot.main()
