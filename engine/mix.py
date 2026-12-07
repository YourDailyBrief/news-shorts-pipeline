#!/usr/bin/env python3
"""Duck a synthesized music bed under the normalized voiceover."""
import os
import numpy as np, wave, json

sr = 48000
LEAD, GAP = 0.42, 0.45
segs = json.load(open("segs.json"))
starts = []; t = LEAD
for s in segs:
    starts.append(t); t += s["dur"] + GAP


def rd(p):
    w = wave.open(p)
    assert w.getframerate() == sr, f"{p}: expected {sr} Hz, got {w.getframerate()} Hz"
    a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    return a.reshape(-1, w.getnchannels())

v = rd("vo_norm.wav")[:, 0]
m = rd("music.wav")
need = len(v)
if len(m) < need:
    reps = int(np.ceil(need / len(m)))
    m = np.tile(m, (reps, 1))[:need]
else:
    m = m[:need]
n = need
T = n / sr
tt = np.arange(n) / sr
db = lambda x: 10 ** (x / 20)
m_rms = np.sqrt(np.mean(m ** 2)) + 1e-12
UNDER, GAPL, END = -27.0, -20.0, -18.0
target = np.full(n, GAPL)
for i, s in enumerate(segs):
    a, b = starts[i] - 0.12, starts[i] + s["dur"] + 0.05
    target[(tt >= a) & (tt < b)] = UNDER
target[tt >= starts[-1] + segs[-1]["dur"] + 0.05] = END
k = int(0.15 * sr); ker = np.ones(k) / k
g = np.convolve(db(target), ker, mode="same")
fade_in, fade_out = 0.8, 0.7
g *= np.clip(tt / fade_in, 0, 1) * np.clip((T - tt) / fade_out, 0, 1)
mus = m / m_rms * g[:, None]
mix = mus + v[:, None]
w = wave.open("mix_pre.wav", "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
sp = np.zeros(n, bool)
for i, s in enumerate(segs):
    sp |= (tt >= starts[i]) & (tt < starts[i] + s["dur"])
r = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
cta_end = max(0.0, T - 0.7)
cta = (tt >= starts[-1] + segs[-1]["dur"] + 0.2) & (tt < cta_end)
print("voice rms speech", round(r(v[sp]), 1), "music under speech", round(r(mus[sp]), 1),
      "music CTA", round(r(mus[cta]), 1) if cta.any() else "n/a", "T", T)
