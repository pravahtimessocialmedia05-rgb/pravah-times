"""Har post ke liye apna Pravah Times news card banata hai, phir bot.py chalata hai."""
import base64
import datetime as dt
import io
import os
import re
import time

import requests
from PIL import Image, ImageDraw, ImageFont, features

import bot

FONT = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-{}.ttf"
LOGO = "https://pravahtimes.com/wp-content/uploads/2026/07/cropped-WhatsApp-Image-2026-07-02-at-4.54.55-PM.jpeg"
YELLOW = "#FFD400"
STYLES = {  # link ka hissa: (label, rang)
    "cricket": ("क्रिकेट", "#00A86B"),
    "indore": ("इंदौर", "#9B4DFF"),
    "madhya-pradesh": ("मध्य प्रदेश", "#FF7A00"),
    "world": ("दुनिया", "#1E90FF"),
    "india-news": ("देश", "#E5202E"),
}


def runs(text, size):
    # Hindi font mein English akshar nahi hote, unke liye alag font
    for part in re.split(r"([A-Za-z@]+(?:\.[A-Za-z]+)*)", text):
        if part:
            path = FONT.format("Bold")
            if re.match(r"[A-Za-z@]", part):
                path = path.replace("NotoSansDevanagari", "NotoSans")
            yield part, ImageFont.truetype(path, size)


def width(d, text, size):
    return sum(d.textlength(p, font=f) for p, f in runs(text, size))


def load_logo():
    try:
        r = requests.get(LOGO, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGBA")
    except Exception as e:
        print(f"Logo nahi mila: {e}")
        return None


def write(d, x, y, text, size, fill, bold=0):
    # y = akshar ki neeche wali line (baseline)
    for part, f in runs(text, size):
        d.text((x, y), part, font=f, fill=fill, anchor="ls",
               stroke_width=bold, stroke_fill=fill)
        x += d.textlength(part, font=f)


def headline_of(post):
    line = post.strip().splitlines()[0]
    line = re.sub(r"#\S+", "", line)
    # card ke font mein emoji nahi hote, isliye hata do
    line = re.sub(r"[^\u0900-\u097F\u200c\u200d₹A-Za-z0-9 .,:;!?'\"()%+/&\-–—|]", "", line)
    return " ".join(line.split())


def wrap(d, text, size, limit):
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if line and width(d, trial, size) > limit:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def make_card(post, link):
    if not features.check("raqm"):
        raise RuntimeError("Hindi shaping (raqm) nahi mila")
    label, color = next((v for k, v in STYLES.items() if k in link), ("ताज़ा खबर", "#B3001B"))
    # gehra background: upar navy, neeche category ka halka rang
    top = Image.new("RGB", (1080, 1350), "#0A0F1F")
    tint = Image.blend(top, Image.new("RGB", (1080, 1350), color), 0.55)
    fade = Image.linear_gradient("L").resize((1080, 1350))
    img = Image.composite(tint, top, fade)
    d = ImageDraw.Draw(img)
    for x in range(700, 1500, 60):  # tirchi lines
        d.line((x, 0, x - 420, 420), fill="#1B2238", width=10)
    d.rectangle((0, 0, 1080, 14), fill=color)

    write(d, 70, 135, "PRAVAH TIMES", 58, "white", 1)
    d.rectangle((70, 165, 230, 176), fill=YELLOW)

    logo = load_logo()
    if logo:  # upar daayen kone mein
        logo.thumbnail((190, 190))
        x, y = 1020 - logo.width, 50
        d.rounded_rectangle((x - 12, y - 12, x + logo.width + 12, y + logo.height + 12),
                            20, fill="white")
        img.paste(logo, (x, y), logo)

    w = width(d, label, 46)
    d.rounded_rectangle((70, 300, 140 + w, 392), 14, fill=color)
    write(d, 105, 362, label, 46, "white", 1)

    title = headline_of(post)
    for size in range(116, 47, -4):
        lines = wrap(d, title, size, 910)
        step = int(size * 1.42)
        if len(lines) * step <= 660 and all(width(d, x, size) <= 910 for x in lines):
            break
    y = 450 + (660 - len(lines) * step) // 2 + size
    d.rectangle((70, y - size, 84, y + (len(lines) - 1) * step + size // 4), fill=YELLOW)
    hook = max(1, len(lines) // 2)  # pehli lines peeli
    for i, line in enumerate(lines):
        write(d, 115, y, line, size, YELLOW if i < hook else "white", 2)
        y += step

    d.rectangle((0, 1200, 1080, 1350), fill="white")
    d.rectangle((0, 1188, 1080, 1200), fill=YELLOW)
    today = dt.datetime.now(bot.IST).strftime("%d.%m.%Y")
    write(d, 70, 1290, today, 40, "#0A0F1F")
    write(d, 1010 - width(d, "pravahtimes.com", 44), 1290, "pravahtimes.com", 44, "#0A0F1F", 1)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    return out.getvalue()


def upload(data):
    # Threads ko image ka public link chahiye, isliye repo mein daalte hain
    repo = os.environ["GITHUB_REPOSITORY"]
    r = requests.put(
        f"https://api.github.com/repos/{repo}/contents/cards/{int(time.time())}.jpg",
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
        json={"message": "card", "content": base64.b64encode(data).decode()},
        timeout=60)
    r.raise_for_status()
    return r.json()["content"]["download_url"]


text_publish = bot.publish
text_write = bot.write_post


def write_post(item, category):
    post = text_write(item, category)
    if post and os.getenv("TEST_MODE") == "true":
        try:
            print(f"Card test OK: {len(make_card(post, item['link'])) // 1024} KB")
        except Exception as e:
            print(f"Card ERROR: {e}")
    return post


def publish(text, link):
    token = os.environ["THREADS_TOKEN"]
    try:
        url = upload(make_card(text, link))
        time.sleep(10)
        r = requests.post(bot.THREADS + "threads", timeout=60, data={
            "media_type": "IMAGE", "image_url": url, "text": text, "access_token": token})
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


bot.write_post = write_post
bot.publish = publish

if __name__ == "__main__":
    bot.main()
