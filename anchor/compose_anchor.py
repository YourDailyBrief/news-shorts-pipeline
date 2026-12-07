#!/usr/bin/env python3
"""Composite a lip-synced AI anchor onto an existing YourDailyBrief Short.
usage: compose_anchor.py PROJECT_DIR SLUG ANCHOR_LIPSYNC.mp4 OUT.mp4 [--full 0] [--src_mp4 PATH]
- scenes listed in --full show the anchor full-frame (header, captions, source line on top)
- all other scenes show the original code-drawn graphics with a picture-in-picture anchor
- audio (voice + music bed) is copied from the original rendered Short
"""
import sys, os, argparse, subprocess, numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
ap = argparse.ArgumentParser(); ap.add_argument('proj'); ap.add_argument('slug'); ap.add_argument('anchor'); ap.add_argument('out')
ap.add_argument('--full', default='0'); ap.add_argument('--src_mp4', default=None)
ap.add_argument('--pip', default='60,1540,320,360', help='x,y,w,h of picture-in-picture')
a = ap.parse_args(); FULL = {int(x) for x in a.full.split(',') if x != ''}
story_dir = Path(os.environ.get('STORY_DIR', a.proj)).resolve()
src_mp4 = a.src_mp4 or str(story_dir / 'out' / f'{a.slug}.mp4')
work = story_dir / 'work'
os.chdir(work)
engine = Path(__file__).resolve().parent.parent / 'engine'
sys.path.insert(0, str(engine))
os.environ['STORY_DIR'] = str(story_dir)
sys.argv = ['render.py', a.slug]
import render as R
W, H, FPS = R.W, R.H, R.FPS; ACC = tuple(R.ACC); TOTAL = R.TOTAL; SB = R.scene_bounds
PX, PY, PW, PH = map(int, a.pip.split(','))
# anchor frames stream
aw, ah = map(int, subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', a.anchor]).decode().strip().split(','))
rd = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', a.anchor, '-r', str(FPS), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
last = [None]
def next_anchor():
    b = rd.stdout.read(aw * ah * 3)
    if len(b) == aw * ah * 3: last[0] = Image.frombytes('RGB', (aw, ah), b)
    return last[0]
def label(d, x, y, size=26):
    f = R.inter(size, 800); t = 'AI PRESENTER'; tw = f.getlength(t)
    d.rounded_rectangle([x, y, x + tw + 28, y + size + 18], radius=(size + 18) // 2, fill=(0, 0, 0, 170), outline=(255, 255, 255, 200), width=2)
    d.text((x + 14, y + (size + 18) / 2), t, font=f, fill=(255, 255, 255, 255), anchor='lm')
# precomputed overlays
grad = Image.new('RGBA', (W, H)); gd = ImageDraw.Draw(grad)
for y in range(H):
    al = 0
    if y < 260: al = int(170 * (1 - y / 260))
    if y > 1080: al = max(al, int(235 * min(1, (y - 1080) / 380)))
    gd.line([(0, y), (W, y)], fill=(4, 6, 12, al))
pmask = Image.new('L', (PW, PH)); ImageDraw.Draw(pmask).rounded_rectangle([0, 0, PW - 1, PH - 1], radius=28, fill=255)
def full_frame(t, anc):
    s = max(W / aw, H / ah); im = anc.resize((round(aw * s), round(ah * s)), Image.LANCZOS)
    x0 = (im.width - W) // 2; im = im.crop((x0, 0, x0 + W, H)).convert('RGBA')
    im.alpha_composite(grad); d = ImageDraw.Draw(im); R.draw_header(d); R.draw_source(d)
    # trending chip, like the original hook
    if 0 <= 0 in FULL and t < SB[0][1]:
        f = R.inter(40, 900); tx = R.C['alert']; tw = f.getlength(tx)
        d.rounded_rectangle([R.XL, 1170, R.XL + tw + 48, 1236], radius=33, fill=ACC + (255,)); d.text((R.XL + 24, 1203), tx, font=f, fill=(10, 10, 14), anchor='lm')
    label(d, W - 270, 140)
    R.draw_caption(im, t); return im.convert('RGB')
def pip_frame(t, anc):
    fr = R.render(t).convert('RGBA')
    s = PW / (aw * 0.62); im = anc.resize((round(aw * s), round(ah * s)), Image.LANCZOS)
    cx = im.width // 2; cy = int(im.height * 0.36)  # head-and-shoulders crop
    x0 = max(0, min(im.width - PW, cx - PW // 2)); y0 = max(0, min(im.height - PH, cy - PH // 2))
    tile = im.crop((x0, y0, x0 + PW, y0 + PH))
    sh = Image.new('RGBA', (W, H)); ImageDraw.Draw(sh).rounded_rectangle([PX - 6, PY - 6, PX + PW + 6, PY + PH + 6], radius=34, fill=ACC + (255,))
    fr.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10))); fr.alpha_composite(sh)
    fr.paste(tile, (PX, PY), pmask); d = ImageDraw.Draw(fr); label(d, PX + 12, PY + 12, 20)
    return fr.convert('RGB')
def mode(t):
    for i, (s0, s1) in enumerate(SB):
        if s0 <= t < s1: return i in FULL
    return False
tmp = a.out + '.video.mp4'
wr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
    '-i', src_mp4, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
    '-c:a', 'copy', '-movflags', '+faststart', '-shortest', a.out], stdin=subprocess.PIPE)
n = int(round(TOTAL * FPS)); XF = 0.3
for k in range(n):
    t = k / FPS; anc = next_anchor(); m = mode(t)
    # crossfade near mode changes
    mb, ma = mode(t - XF / 2), mode(t + XF / 2)
    if mb != ma:
        bnd = next(s0 for s0, _ in SB if abs(s0 - t) <= XF / 2 + 1e-6) if any(abs(s0 - t) <= XF / 2 + 1e-6 for s0, _ in SB) else t
        p = min(1, max(0, (t - (bnd - XF / 2)) / XF)); A = full_frame(t, anc) if mb else pip_frame(t, anc); B = full_frame(t, anc) if ma else pip_frame(t, anc)
        fr = Image.blend(A, B, p)
    else: fr = full_frame(t, anc) if m else pip_frame(t, anc)
    if t > TOTAL - 0.4: fr = Image.blend(Image.new('RGB', (W, H)), fr, max(0, (TOTAL - t) / 0.4))
    wr.stdin.write(fr.tobytes())
wr.stdin.close(); wr.wait(); rd.kill(); print('done', a.out, n, 'frames', TOTAL)
