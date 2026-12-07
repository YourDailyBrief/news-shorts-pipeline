# Optional AI presenter

`lipsync.py` drives a looping talking-head clip from a Short's voiceover using Wav2Lip (ONNX, CPU), then `compose_anchor.py` composites it over the rendered Short as a full-frame scene or a picture-in-picture tile labeled "AI PRESENTER".

This folder ships code only. It does **not** include model weights, reference faces, or recorded loops.

## Setup

1. Put these ONNX weights in `anchor/models/`:
   - `yoloface_8n.onnx`
   - `wav2lip_gan_96.onnx`
   - `gfpgan_1.4.onnx` (only if you pass `--enhance`)
2. Provide your own looping anchor clip (`ANCHOR_LOOP.mp4`).
3. Build the Short first so `work/vo_norm.wav` and `out/<slug>.mp4` exist.
4. Run:

```bash
./anchor/make_anchor.sh examples/siloam-springs-tornado siloam_springs_tornado /path/to/your_loop.mp4
```

Python extras: `onnxruntime`, `opencv-python`, and `librosa` (see the root `requirements.txt`).
