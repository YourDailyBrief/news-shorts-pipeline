#!/bin/bash
# Usage: make_anchor.sh STORY_DIR SLUG ANCHOR_LOOP.mp4 [FULL_SCENES=0,5]
# ANCHOR_LOOP.mp4 is a looping talking-head clip you provide. Model weights are
# not shipped here; place yoloface_8n.onnx, wav2lip_gan_96.onnx, and (for --enhance)
# gfpgan_1.4.onnx in this directory under models/.
set -euo pipefail
A="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$A/.." && pwd)"
P="$(cd "$1" && pwd)"
S="$2"
LOOP="$3"
FULL="${4:-0,5}"
export STORY_DIR="$P"
export PYTHONPATH="$ROOT/engine${PYTHONPATH:+:$PYTHONPATH}"
export FONT_DIR="${FONT_DIR:-/usr/share/fonts/truetype/sand-box/google/}"
O="$P/anchor_out"
mkdir -p "$O"
python3 "$A/lipsync.py" "$LOOP" "$P/work/vo_norm.wav" "$O/ls_enh.mp4" --loop_frames 360 --enhance
python3 "$A/compose_anchor.py" "$P" "$S" "$O/ls_enh.mp4" "$O/${S}_anchor.mp4" --full "$FULL" --pip 40,1532,360,372
# Corner-badge watermark (top-right), on by default. Toggle: WATERMARK=0 or "watermark": false in story.json
WM="${WATERMARK:-$(python3 -c "import json,sys; v=json.load(open(sys.argv[1])).get('watermark', True); print(0 if v in (False, 0, 'false', 'off', 'no', '0') else 1)" "$P/story.json")}"
if [[ "$WM" != "0" ]]; then
  "$ROOT/assets/add_watermark.sh" "$O/${S}_anchor.mp4" "$O/${S}_anchor_wm.mp4"
  mv "$O/${S}_anchor_wm.mp4" "$O/${S}_anchor.mp4"
fi
echo "wrote $O/${S}_anchor.mp4"
