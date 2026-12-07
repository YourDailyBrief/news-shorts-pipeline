#!/usr/bin/env python3
"""Build a vertical cover (1080x1920) and a YouTube thumb (1280x720) from story.json."""
import sys, os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from story import load_story

STORY_DIR = Path(os.environ.get("STORY_DIR", ".")).resolve()
FD = os.environ.get("FONT_DIR", "/usr/share/fonts/truetype/sand-box/google/")
if not FD.endswith("/"):
    FD += "/"
Y = (255, 214, 0); W = (255, 255, 255)
COLOR = {"white": W, "yellow": Y, "acc": None}


def anton(s):
    return ImageFont.truetype(FD + "Anton/Anton-Regular.ttf", s)


def inter(s, w=800):
    f = ImageFont.truetype(FD + "Inter/Inter-VariableFont_opsz,wght.ttf", s)
    f.set_variation_by_axes([32, w])
    return f


def vertical(C, acc, lines, sub, tag, brand, slug):
    vpath = STORY_DIR / "covers" / f"bg_{slug}_v.jpg"
    hpath = STORY_DIR / "covers" / f"bg_{slug}.jpg"
    bg = Image.open(vpath if vpath.exists() else hpath).convert("RGB")
    r = max(1080 / bg.width, 1920 / bg.height)
    bg = bg.resize((round(bg.width * r), round(bg.height * r)), Image.LANCZOS)
    x0 = (bg.width - 1080) // 2; y0 = (bg.height - 1920) // 2
    im = bg.crop((x0, y0, x0 + 1080, y0 + 1920)).convert("RGBA")
    ov = Image.new("RGBA", im.size); d = ImageDraw.Draw(ov)
    for y in range(1920):
        a = 0
        if y < 1000: a = int(200 * (1 - y / 1000) ** 0.8)
        if y > 1500: a = max(a, int(210 * (y - 1500) / 420))
        d.line([(0, y), (1080, y)], fill=(0, 0, 0, a))
    im = Image.alpha_composite(im, ov); d = ImageDraw.Draw(im)
    f = inter(42, 900); tw = d.textlength(tag, font=f)
    d.rounded_rectangle([70, 190, 70 + tw + 56, 262], radius=36, fill=acc + (255,))
    d.text((98, 226), tag, font=f, fill=W, anchor="lm")
    y = 300
    for t, c in lines:
        sz = 210
        while anton(sz).getlength(t) > 940: sz -= 6
        fo = anton(sz); b = fo.getbbox(t)
        d.text((70, y - b[1]), t, font=fo, fill=c, stroke_width=10, stroke_fill=(0, 0, 0))
        y += b[3] - b[1] + 24
    f2 = inter(44, 800)
    while f2.getlength(sub) > 900: f2 = inter(int(f2.size) - 2, 800)
    d.rectangle([70, y + 10, 70 + 14, y + 80], fill=acc)
    d.text((104, y + 45), sub, font=f2, fill=W, anchor="lm", stroke_width=4, stroke_fill=(0, 0, 0))
    d.text((540, 1800), brand, font=inter(50, 900), fill=W, anchor="mm", stroke_width=4, stroke_fill=(0, 0, 0))
    (STORY_DIR / "covers").mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(STORY_DIR / "covers" / f"{slug}_cover.png")


def thumb(C, acc, lines, sub, tag, brand, slug):
    bg = Image.open(STORY_DIR / "covers" / f"bg_{slug}.jpg").convert("RGB")
    r = max(1280 / bg.width, 720 / bg.height)
    bg = bg.resize((round(bg.width * r), round(bg.height * r)), Image.LANCZOS)
    x0 = (bg.width - 1280) // 2; y0 = (bg.height - 720) // 2
    im = bg.crop((x0, y0, x0 + 1280, y0 + 720)).convert("RGBA")
    ov = Image.new("RGBA", im.size); d = ImageDraw.Draw(ov)
    for y in range(720):
        a = int(190 * (1 - y / 720) ** 0.55)
        d.line([(0, y), (800, y)], fill=(0, 0, 0, a))
    im = Image.alpha_composite(im, ov); d = ImageDraw.Draw(im)
    f = inter(32, 900); tw = d.textlength(tag, font=f)
    d.rounded_rectangle([48, 48, 48 + tw + 44, 108], radius=28, fill=acc + (255,))
    d.text((70, 78), tag, font=f, fill=W, anchor="lm")
    y = 130
    for t, c in lines:
        sz = 118
        while anton(sz).getlength(t) > 760: sz -= 4
        fo = anton(sz); b = fo.getbbox(t)
        d.text((48, y - b[1]), t, font=fo, fill=c, stroke_width=8, stroke_fill=(0, 0, 0))
        y += b[3] - b[1] + 8
    f2 = inter(32, 800)
    while f2.getlength(sub) > 700: f2 = inter(int(f2.size) - 2, 800)
    d.rectangle([48, y + 8, 48 + 10, y + 52], fill=acc)
    d.text((70, y + 30), sub, font=f2, fill=W, anchor="lm", stroke_width=3, stroke_fill=(0, 0, 0))
    d.text((1230, 670), brand, font=inter(32, 900), fill=W, anchor="rm", stroke_width=3, stroke_fill=(0, 0, 0))
    (STORY_DIR / "thumbs").mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(STORY_DIR / "thumbs" / f"{slug}_thumb.png")


if __name__ == "__main__":
    slug = sys.argv[1]
    C = load_story(STORY_DIR / "story.json", slug)
    acc = tuple(C["acc"])
    cover = C["cover"]
    tag = cover.get("tag", C.get("cat", ""))
    sub = cover["sub"]
    brand = C.get("brand", "YourDailyBrief")
    lines = []
    for t, c in cover["lines"]:
        if c == "acc" or c is None:
            col = acc
        else:
            col = COLOR.get(c, c if isinstance(c, (list, tuple)) else W)
            if isinstance(col, list):
                col = tuple(col)
        lines.append((t, col))
    vertical(C, acc, lines, sub, tag, brand, slug)
    thumb(C, acc, lines, sub, tag, brand, slug)
    print("covers ok")
