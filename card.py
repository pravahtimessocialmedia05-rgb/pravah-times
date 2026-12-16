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

# Headline: Khand (news wala bold look), baaki text: Mukta
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/{}.ttf"
FONTS = (  # (file, CSS family, weight)
    ("khand/Khand-Bold", "HeadCard", 700),
    ("mukta/Mukta-ExtraBold", "MuktaCard", 800),
    ("mukta/Mukta-SemiBold", "MuktaCard", 600),
)
_fonts = {}

# ZWJ (\u200d) sirf emoji ke saath hatta hai, kyunki Hindi ke kuch akshar bhi use karte hain
_EMOJI = "[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\u203C\u2049]"
EMOJI_RE = re.compile(
    f"(?:[0-9#*]\ufe0f?\u20e3|{_EMOJI}(?:\ufe0f|\u200d|\u20e3|[\U000E0020-\U000E007F]|{_EMOJI})*)")


def strip_emoji(text):
    """Saare emoji hatata hai, line breaks waise hi rehte hain."""
    text = EMOJI_RE.sub("", text)
    return "\n".join(re.sub(r"[ \t]{2,}", " ", l).strip() for l in text.split("\n")).strip()


def clean_image_text(text):
    """Sirf image ke liye: emoji aur ! hatata hai."""
    return strip_emoji(re.sub("[!！]", " ", text))


def font_css():
    """Hindi fonts ek baar download karke page mein jod dete hain."""
    css = ""
    for path, family, weight in FONTS:
        if path not in _fonts:
            try:
                r = requests.get(FONT_URL.format(path), timeout=40)
                r.raise_for_status()
                _fonts[path] = base64.b64encode(r.content).decode()
            except Exception as e:
                print(f"Font nahi mila ({path}): {e}")
                _fonts[path] = ""
        if _fonts[path]:
            css += ("@font-face{font-family:'%s';font-weight:%d;"
                    "src:url(data:font/ttf;base64,%s) format('truetype')}" % (family, weight, _fonts[path]))
    return css


PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
__FONTS__
:root{--r:#c8102e}
*{margin:0;padding:0;box-sizing:border-box}
body{width:1080px;height:1350px;background:#fff;color:#111;display:flex;flex-direction:column;overflow:hidden;
 font-family:'MuktaCard','Mukta','Noto Sans Devanagari','Noto Sans',sans-serif}
.bar{display:flex;justify-content:space-between;align-items:center;padding:43px 43px 0}
.brk{background:var(--r);color:#fff;padding:11px 27px;font-weight:800;font-size:54px;line-height:1.3;white-space:nowrap}
.logo img{display:block;height:130px;max-width:486px;object-fit:contain}
main{flex:1;min-height:0;display:flex;flex-direction:column;padding:0 43px 54px}
.content{flex:1;min-height:0;margin:32px 0;border:4px solid #d5d8de;border-radius:22px;padding:40px 44px;
 display:flex;flex-direction:column;justify-content:center;overflow:hidden;position:relative}
.content:before{content:"";position:absolute;left:0;top:0;bottom:0;width:14px;background:var(--r)}
#h{font-family:'HeadCard','MuktaCard','Noto Sans Devanagari',sans-serif;font-weight:700;line-height:1.38;color:#111}
#h b{color:var(--r);font-weight:700}
#h .q{color:var(--r);font-size:1.15em;line-height:0}
footer{font-weight:600;font-size:36px;border-top:6px solid var(--r);padding-top:26px;display:flex;justify-content:space-between}
footer span:last-child{color:var(--r);font-weight:800}
</style></head><body>
<div class="bar"><div class="brk">BREAKING NEWS</div><div class="logo">__LOGO__</div></div>
<main>
 <div class="content" id="box"><div id="h">__HEAD__</div></div>
 <footer><span>निष्पक्ष • सटीक • तेज़ &nbsp;|&nbsp; pravahtimes.com</span><span>__DATE__</span></footer>
</main>
<script>
function fit(){const h=document.getElementById('h'),box=document.getElementById('box');
 let s=128;while(s>44){h.style.fontSize=s+'px';if(box.scrollHeight<=box.clientHeight+1)break;s-=3}}
fit();
</script></body></html>"""


def parse(post):
    lines = [l.strip() for l in post.strip().splitlines() if l.strip()]
    head = clean_image_text(re.sub(r"#\S+", "", lines[0]))
    points = []
    for l in lines[1:]:
        if l.startswith("#") or l.startswith("💬") or l.endswith("?"):
            continue
        t = clean_image_text(l)
        if t:
            points.append(t)
    return head, points[:2]


def hook_html(head):
    words = head.split()
    n = max(2, round(len(words) * 0.4)) if len(words) > 3 else 1
    q1, q2 = '<span class="q">“</span>', '<span class="q">”</span>'
    return f"{q1}<b>{html.escape(' '.join(words[:n]))}</b> {html.escape(' '.join(words[n:]))}{q2}"


def load_logo():
    try:
        r = requests.get(LOGO, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        mime = r.headers.get("content-type", "image/jpeg").split(";")[0]
        return f'<img src="data:{mime};base64,{base64.b64encode(r.content).decode()}">'
    except Exception as e:
        print(f"Logo nahi mila: {e}")
        return ""


def render(post, link, logo=None):
    from playwright.sync_api import sync_playwright
    head, points = parse(post)
    if points and len(head.split()) + len(points[0].split()) <= 30:
        head = head.rstrip(" .।") + "। " + points[0]
    page = (PAGE.replace("__FONTS__", font_css())
            .replace("__HEAD__", hook_html(head))
            .replace("__LOGO__", load_logo() if logo is None else logo)
            .replace("__DATE__", dt.datetime.now(bot.IST).strftime("%d.%m.%Y")))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 1080, "height": 1350})
        pg.set_content(page)
        pg.evaluate("document.fonts.ready")
        pg.evaluate("fit()")
        data = pg.screenshot(type="jpeg", quality=90)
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
