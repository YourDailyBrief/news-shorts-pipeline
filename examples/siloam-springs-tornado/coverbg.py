# Code-drawn cover only: abstract funnel, storm sky, town blocks, lightning.
# No photos, faces, logos, flags, official seals, or company marks.
from PIL import Image, ImageDraw, ImageFilter
import os, math, random
BD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "covers") + os.sep
DEEP = (8, 10, 20)
NAVY = (16, 22, 38)
SLATE = (70, 82, 104)
ORANGE = (214, 88, 28)
EMBER = (255, 140, 48)
YEL = (255, 214, 0)
TEAL = (70, 120, 140)

def stamp(im, pos, s, rot, label):
    pass  # unused; kept for API parity if needed

def funnel(d, cx, cy, h, top_w, bot_w, color, width=10):
    pts_l, pts_r = [], []
    steps = 28
    for i in range(steps + 1):
        t = i / steps
        # taper with a slight sway
        sway = math.sin(t * math.pi * 2.2) * (18 + 30 * t)
        w = top_w * (1 - t) ** 1.15 + bot_w * t + 8 * math.sin(t * 9)
        y = cy + int(h * t)
        pts_l.append((int(cx - w / 2 + sway), y))
        pts_r.append((int(cx + w / 2 + sway), y))
    poly = pts_l + pts_r[::-1]
    d.polygon(poly, fill=color)

def scene(im, w, h):
    d = ImageDraw.Draw(im, "RGBA")
    # sky gradient already in base; add storm clouds as ellipses
    cloud = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cloud)
    rng = random.Random(11)
    for i in range(18):
        cx = int(rng.random() * w)
        cy = int(h * (0.08 + 0.22 * rng.random()) if h > w else h * (0.05 + 0.25 * rng.random()))
        rw = int((180 + rng.random() * 320) * (1.1 if h > w else 0.8))
        rh = int((70 + rng.random() * 110) * (1.0 if h > w else 0.7))
        cd.ellipse([cx - rw, cy - rh, cx + rw, cy + rh], fill=(24, 30, 48, 110))
    cloud = cloud.filter(ImageFilter.GaussianBlur(18))
    im.alpha_composite(cloud)

    # distant hills / ground
    ground_y = int(h * (0.78 if h > w else 0.70))
    d.polygon([
        (0, h), (0, ground_y + 40),
        (int(w * 0.18), ground_y - 20),
        (int(w * 0.34), ground_y + 30),
        (int(w * 0.55), ground_y - 10),
        (int(w * 0.72), ground_y + 36),
        (int(w * 0.9), ground_y + 8),
        (w, ground_y + 40), (w, h)
    ], fill=NAVY + (255,))

    # town blocks (abstract rectangles, no logos)
    base = ground_y + (30 if h > w else 20)
    blocks = [
        (0.08, 90, 70), (0.16, 130, 54), (0.24, 80, 62),
        (0.58, 110, 58), (0.68, 160, 50), (0.78, 95, 64),
        (0.88, 120, 48),
    ]
    if h < w:
        blocks = [(0.55 + i * 0.07, 70 + (i % 3) * 30, 36 + (i % 2) * 10) for i in range(7)]
        base = ground_y + 8
    for fx, bh, bw in blocks:
        x = int(w * fx)
        d.rounded_rectangle([x, base - bh, x + bw, base], radius=4, fill=(28, 36, 56, 255), outline=(50, 62, 86, 255), width=2)
        # window dots
        for wy in range(base - bh + 12, base - 10, 16):
            for wx in range(x + 8, x + bw - 8, 14):
                d.rectangle([wx, wy, wx + 6, wy + 8], fill=(255, 200, 90, 80))

    # funnel
    fx = int(w * (0.46 if h > w else 0.38))
    fy = int(h * (0.10 if h > w else 0.02))
    fh = int(h * (0.68 if h > w else 0.72))
    # glow behind funnel
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([fx - int(w * 0.35), fy, fx + int(w * 0.35), fy + int(fh * 0.7)], fill=ORANGE + (55,))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    im.alpha_composite(glow)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    funnel(od, fx, fy, fh, int(w * (0.42 if h > w else 0.28)), int(w * 0.03), (36, 42, 62, 230))
    funnel(od, fx, fy + 8, int(fh * 0.92), int(w * (0.28 if h > w else 0.18)), 10, (18, 22, 34, 200))
    # inner ember core
    funnel(od, fx + 6, fy + int(fh * 0.15), int(fh * 0.55), int(w * 0.08), 4, ORANGE + (70,))
    im.alpha_composite(overlay)

    # debris dashes
    rng = random.Random(21)
    d = ImageDraw.Draw(im, "RGBA")
    for i in range(40):
        t = rng.random()
        x = int(fx + (rng.random() - 0.5) * w * 0.7)
        y = int(fy + fh * (0.25 + 0.75 * t) + (rng.random() - 0.5) * 80)
        ang = rng.random() * math.pi
        ln = 8 + rng.random() * 28
        x2, y2 = int(x + math.cos(ang) * ln), int(y + math.sin(ang) * ln)
        col = YEL if rng.random() > 0.7 else EMBER if rng.random() > 0.4 else SLATE
        d.line([(x, y), (x2, y2)], fill=col + (200,), width=3)

    # lightning
    def bolt(x0, y0, x1, y1, segs=6):
        pts = [(x0, y0)]
        for i in range(1, segs):
            t = i / segs
            pts.append((int(x0 + (x1 - x0) * t + rng.choice([-1, 1]) * 18), int(y0 + (y1 - y0) * t)))
        pts.append((x1, y1))
        d.line(pts, fill=YEL + (230,), width=6, joint="curve")
        d.line(pts, fill=(255, 255, 240, 160), width=2, joint="curve")
    bolt(int(w * 0.18), int(h * 0.08), int(w * 0.28), int(h * 0.32))
    bolt(int(w * 0.78), int(h * 0.06), int(w * 0.68), int(h * 0.28))

    # typographic EF-3 watermark on landscape only (vertical title would cover it)
    if h < w:
        from PIL import ImageFont
        fd = "/usr/share/fonts/truetype/sand-box/google/Anton/Anton-Regular.ttf"
        try:
            f = ImageFont.truetype(fd, int(h * 0.28))
            d.text((int(w * 0.62), int(h * 0.22)), "EF-3", font=f, fill=YEL + (200,), anchor="mm")
        except Exception:
            pass

def make(size, name):
    w, h = size
    im = Image.new("RGB", (w, h), DEEP).convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # vertical dusk wash
    for y in range(h):
        a = int(40 * (y / h))
        d.line([(0, y), (w, y)], fill=(0, 0, 0, a))
    im = Image.alpha_composite(im, ov)
    # faint grid
    d = ImageDraw.Draw(im, "RGBA")
    step = 48 if w >= 1080 else 40
    for x in range(0, w, step):
        d.line([(x, 0), (x, h)], fill=SLATE + (22,), width=1)
    for y in range(0, h, step):
        d.line([(0, y), (w, y)], fill=SLATE + (22,), width=1)
    scene(im, w, h)
    os.makedirs(BD, exist_ok=True)
    im.convert("RGB").save(os.path.join(BD, name), quality=92)
    print("wrote", name, size)

if __name__ == "__main__":
    make((1280, 720), "bg_siloam_springs_tornado.jpg")
    make((1080, 1920), "bg_siloam_springs_tornado_v.jpg")
