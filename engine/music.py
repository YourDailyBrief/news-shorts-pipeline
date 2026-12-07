# Original synthesized news/finance bed (no samples). Writes music.wav (stereo 48k float->int16)
import numpy as np, wave, sys
from scipy.signal import butter, sosfilt
sr = 48000; T = float(sys.argv[1]); N = int(T * sr) + sr
bpm = 120; beat = 60 / bpm; s16 = beat / 4
L = np.zeros(N); R = np.zeros(N)
rng = np.random.default_rng(7)
def midi(m): return 440 * 2 ** ((m - 69) / 12)
def add(sig, t0, gl=1.0, gr=1.0):
    i = int(t0 * sr); j = min(N, i + len(sig))
    if i >= N: return
    L[i:j] += sig[:j - i] * gl; R[i:j] += sig[:j - i] * gr
def saw(f, n, det=0.0):
    t = np.arange(n) / sr
    return 2 * np.mod(t * f * (1 + det), 1) - 1
def lp(x, fc, order=2): return sosfilt(butter(order, fc, 'low', fs=sr, output='sos'), x)
def hp(x, fc, order=2): return sosfilt(butter(order, fc, 'high', fs=sr, output='sos'), x)
def bp(x, lo, hi): return sosfilt(butter(2, [lo, hi], 'band', fs=sr, output='sos'), x)
# progression (bars): Am, F, C, E  -> roots / triads (midi)
prog = [(45, [57, 60, 64]), (41, [57, 60, 65]), (48, [55, 60, 64]), (40, [56, 59, 64])]
nbars = int(T / (4 * beat)) + 2
# drums
kn = int(0.35 * sr); tk = np.arange(kn) / sr
kick = np.sin(2 * np.pi * (45 * tk + (120 / 18) * (1 - np.exp(-tk * 18)))) * np.exp(-tk * 9)
kick += 0.3 * np.sin(2 * np.pi * 60 * tk) * np.exp(-tk * 30)
hn = int(0.05 * sr); hat = hp(rng.standard_normal(hn), 7000) * np.exp(-np.arange(hn) / sr * 90)
cn = int(0.2 * sr); clap = bp(rng.standard_normal(cn), 900, 4000) * np.exp(-np.arange(cn) / sr * 22)
tick_n = int(0.03 * sr); tick = np.sin(2 * np.pi * 2400 * np.arange(tick_n) / sr) * np.exp(-np.arange(tick_n) / sr * 160)
for b in range(nbars):
    bt = b * 4 * beat; root, tri = prog[b % 4]
    intro = bt < 4 * beat  # first bar: no kick/clap (lighter under title)
    for q in range(4):
        if not intro: add(kick * 0.9, bt + q * beat)
        add(hat * (0.22 if q % 2 else 0.15), bt + q * beat + beat / 2, 0.8, 1.0)
        if q in (1, 3) and not intro: add(clap * 0.35, bt + q * beat, 1.0, 0.85)
    for k in range(16):  # ticking "news clock" 16ths
        add(tick * (0.06 if k % 4 else 0.11), bt + k * s16, 1.0, 0.7)
    # pulsing 8th-note bass
    for k in range(8):
        n = int(beat / 2 * sr * 0.9); env = np.exp(-np.arange(n) / sr * 7)
        s = lp(saw(midi(root), n) + 0.5 * saw(midi(root + 12), n, 0.004), 500) * env
        add(s * 0.32, bt + k * beat / 2)
    # pad
    n = int(4 * beat * sr); t = np.arange(n) / sr
    env = np.minimum(1, t / 0.25) * np.minimum(1, (4 * beat - t) / 0.3)
    pad = sum(saw(midi(m), n, d) for m in tri for d in (-0.003, 0.003)) / 6
    pad = lp(pad, 1400) * env
    add(pad * 0.18, bt, 1.0, 0.0); add(lp(sum(saw(midi(m), n, 0.006) for m in tri) / 3, 1400) * env * 0.18, bt, 0.0, 1.0)
    # arp pluck
    pat = [tri[0] + 12, tri[1] + 12, tri[2] + 12, tri[1] + 12]
    for k in range(16):
        n2 = int(0.22 * sr); t2 = np.arange(n2) / sr
        f = midi(pat[k % 4])
        s = (np.sin(2 * np.pi * f * t2) + 0.3 * np.sin(4 * np.pi * f * t2)) * np.exp(-t2 * 18)
        pan = 0.6 + 0.4 * (k % 2)
        add(s * 0.07, bt + k * s16, pan, 1.6 - pan)
# sidechain pump from kick
t_all = np.arange(N) / sr
ph = np.mod(t_all, beat) / beat
pump = 0.55 + 0.45 * np.minimum(1, ph / 0.35)
pump[t_all < 4 * beat] = 1
L *= pump; R *= pump
x = np.stack([L, R], 1)[:int(T * sr)]
x /= np.max(np.abs(x)) + 1e-9; x *= 0.9
with wave.open('music.wav', 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes((x * 32767).astype(np.int16).tobytes())
print('music', x.shape[0] / sr)
