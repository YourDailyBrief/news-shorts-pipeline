#!/usr/bin/env python3
"""Wav2Lip (ONNX, CPU) lip-sync: drive a looping anchor clip with a voiceover.
usage: lipsync.py BASE.mp4 VOICE.wav OUT.mp4 [--fps 30] [--enhance]
Writes a silent-ish mp4 (with voice muxed) at base resolution."""
import sys, argparse, subprocess, numpy as np, cv2, librosa, onnxruntime as ort, time, os
M = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models')
ap = argparse.ArgumentParser(); ap.add_argument('base'); ap.add_argument('voice'); ap.add_argument('out')
ap.add_argument('--fps', type=float, default=30); ap.add_argument('--enhance', action='store_true'); ap.add_argument('--loop_frames', type=int, default=0)
a = ap.parse_args(); t0 = time.time()
so = ort.SessionOptions(); so.intra_op_num_threads = os.cpu_count()
P = ['CPUExecutionProvider']
det = ort.InferenceSession(f'{M}/yoloface_8n.onnx', so, providers=P)
w2l = ort.InferenceSession(f'{M}/wav2lip_gan_96.onnx', so, providers=P)
gfp = ort.InferenceSession(f'{M}/gfpgan_1.4.onnx', so, providers=P) if a.enhance else None
# --- base frames (loop) ---
cap = cv2.VideoCapture(a.base); bfps = cap.get(cv2.CAP_PROP_FPS); base = []
while True:
    ok, f = cap.read()
    if not ok: break
    base.append(f)
if a.loop_frames: base = base[:a.loop_frames]
H, W = base[0].shape[:2]
# --- audio -> mel (Wav2Lip hparams) ---
wav, _ = librosa.load(a.voice, sr=16000)
pre = np.append(wav[0], wav[1:] - 0.97 * wav[:-1])
D = librosa.stft(pre, n_fft=800, hop_length=200, win_length=800)
mel = np.dot(librosa.filters.mel(sr=16000, n_fft=800, n_mels=80, fmin=55, fmax=7600), np.abs(D))
S = 20 * np.log10(np.maximum(1e-5, mel)) - 20
mel = np.clip(8 * ((S + 100) / 100) - 4, -4, 4)
N = int(len(wav) / 16000 * a.fps)
def chunk(i):
    s = int(i * 80 / a.fps)
    return mel[:, s:s + 16] if s + 16 <= mel.shape[1] else mel[:, -16:]
# --- face detection on each base frame used ---
def detect(f):
    r = min(640 / W, 640 / H); im = cv2.resize(f, (int(W * r), int(H * r)))
    pad = np.zeros((640, 640, 3), np.uint8); pad[:im.shape[0], :im.shape[1]] = im
    x = ((pad.astype(np.float32) - 127.5) / 128.0).transpose(2, 0, 1)[None]
    o = det.run(None, {'input': x})[0][0].T
    k = o[:, 4].argmax(); cx, cy, w, h = o[k, :4] / r; kp = o[k, 5:].reshape(5, 3)[:, :2] / r
    return np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]), kp
idx = [int(i / a.fps * bfps) % len(base) for i in range(N)]
uniq = sorted(set(idx)); dets = {j: detect(base[j]) for j in uniq}
# temporal smoothing over base-frame order
bx = np.array([dets[j][0] for j in uniq]); kps = np.array([dets[j][1] for j in uniq])
K = 5; ker = np.ones(K) / K
sm = np.stack([np.convolve(np.pad(bx[:, c], (K // 2, K // 2), mode='edge'), ker, 'valid') for c in range(4)], 1)
smk = np.stack([np.stack([np.convolve(np.pad(kps[:, p, c], (K // 2, K // 2), mode='edge'), ker, 'valid') for c in range(2)], 1) for p in range(5)], 1)
box = {j: sm[n] for n, j in enumerate(uniq)}; kpd = {j: smk[n] for n, j in enumerate(uniq)}
print('detect', round(time.time() - t0, 1), 's', len(uniq), 'frames', flush=True)
# GFPGAN alignment template (512)
TPL = np.array([[192.98138, 239.94708], [318.90277, 240.1936], [256.63416, 314.01935], [201.26117, 371.41043], [313.08905, 371.15118]], np.float32)
def enhance(fr, kp):
    Mx = cv2.estimateAffinePartial2D(kp.astype(np.float32), TPL, method=cv2.LMEDS)[0]
    crop = cv2.warpAffine(fr, Mx, (512, 512), borderMode=cv2.BORDER_REPLICATE)
    x = ((crop[:, :, ::-1].astype(np.float32) / 255 - 0.5) / 0.5).transpose(2, 0, 1)[None]
    y = gfp.run(None, {gfp.get_inputs()[0].name: x})[0][0].transpose(1, 2, 0)
    y = ((np.clip(y, -1, 1) + 1) / 2 * 255)[:, :, ::-1].astype(np.uint8)
    m = np.zeros((512, 512), np.float32); cv2.ellipse(m, (256, 300), (170, 200), 0, 0, 360, 1, -1); m = cv2.GaussianBlur(m, (0, 0), 25)
    inv = cv2.invertAffineTransform(Mx)
    back = cv2.warpAffine(y, inv, (W, H)); mb = cv2.warpAffine(m, inv, (W, H))[..., None]
    return (back * mb + fr * (1 - mb)).astype(np.uint8)
# --- inference + paste ---
pr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(a.fps), '-i', '-',
    '-i', a.voice, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', a.out], stdin=subprocess.PIPE)
BS = 32
for b0 in range(0, N, BS):
    ids = range(b0, min(N, b0 + BS)); src, tgt, meta = [], [], []
    for i in ids:
        j = idx[i]; f = base[j]; x1, y1, x2, y2 = box[j]
        y2 = y2 + 10  # Wav2Lip bottom pad
        x1, y1, x2, y2 = [int(round(v)) for v in (max(0, x1), max(0, y1), min(W, x2), min(H, y2))]
        face = cv2.resize(f[y1:y2, x1:x2], (96, 96)).astype(np.float32) / 255
        msk = face.copy(); msk[48:] = 0
        tgt.append(np.concatenate([msk, face], 2).transpose(2, 0, 1)); src.append(chunk(i)[None]); meta.append((j, x1, y1, x2, y2))
    out = w2l.run(None, {'source': np.stack(src).astype(np.float32), 'target': np.stack(tgt).astype(np.float32)})[0]
    for o, (j, x1, y1, x2, y2) in zip(out, meta):
        fr = base[j].copy(); w, h = x2 - x1, y2 - y1
        p = cv2.resize((o.transpose(1, 2, 0) * 255).clip(0, 255).astype(np.uint8), (w, h), interpolation=cv2.INTER_CUBIC)
        m = np.zeros((h, w), np.float32); m[int(h * 0.48):int(h * 0.97), int(w * 0.12):int(w * 0.88)] = 1
        m = cv2.GaussianBlur(m, (0, 0), max(2, w * 0.05))[..., None]
        fr[y1:y2, x1:x2] = (p * m + fr[y1:y2, x1:x2] * (1 - m)).astype(np.uint8)
        if gfp is not None: fr = enhance(fr, kpd[j])
        pr.stdin.write(fr.tobytes())
    if b0 % (BS * 10) == 0: print('frame', b0, '/', N, round(time.time() - t0, 1), 's', flush=True)
pr.stdin.close(); pr.wait(); print('done', a.out, N, 'frames', round(time.time() - t0, 1), 's')
