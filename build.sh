#!/bin/bash
# Build a 1080x1920 news Short from a story folder that contains story.json.
# Usage: ./build.sh examples/siloam-springs-tornado
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
if [[ $# -lt 1 ]]; then
  echo "Usage: $0 path/to/story-dir" >&2
  exit 1
fi
STORY_DIR="$(cd "$1" && pwd)"
if [[ ! -f "$STORY_DIR/story.json" ]]; then
  echo "No story.json in $STORY_DIR" >&2
  exit 1
fi
SLUG="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['slug'])" "$STORY_DIR/story.json")"
export STORY_DIR
export PYTHONPATH="$ROOT/engine${PYTHONPATH:+:$PYTHONPATH}"
export FONT_DIR="${FONT_DIR:-/usr/share/fonts/truetype/sand-box/google/}"
mkdir -p "$STORY_DIR/work" "$STORY_DIR/out" "$STORY_DIR/covers" "$STORY_DIR/thumbs"
if [[ -f "$STORY_DIR/coverbg.py" ]]; then
  (cd "$STORY_DIR" && python3 coverbg.py)
fi
cd "$STORY_DIR/work"
python3 "$ROOT/engine/tts.py" "$SLUG"
T="$(python3 "$ROOT/engine/render.py" "$SLUG" audio)"
export SHORT_DURATION="$T"
ffmpeg -v error -y -i vo_full.wav -af loudnorm=I=-16:TP=-1.5:LRA=11 -ar 48000 -ac 1 vo_norm.wav
python3 "$ROOT/engine/music.py" "$T"
python3 "$ROOT/engine/mix.py"
python3 "$ROOT/engine/render.py" "$SLUG" poster
python3 "$ROOT/engine/render.py" "$SLUG" video
python3 "$ROOT/engine/covers.py" "$SLUG"
# Corner-badge watermark (top-right), on by default.
# Toggle: WATERMARK=0 ./build.sh STORY_DIR   or   "watermark": false in story.json
WM="${WATERMARK:-$(python3 -c "import json,sys; v=json.load(open(sys.argv[1])).get('watermark', True); print(0 if v in (False, 0, 'false', 'off', 'no', '0') else 1)" "$STORY_DIR/story.json")}"
if [[ "$WM" != "0" ]]; then
  FINAL="$STORY_DIR/out/${SLUG}.mp4"
  "$ROOT/assets/add_watermark.sh" "$FINAL" "$STORY_DIR/work/${SLUG}_wm.mp4"
  mv "$STORY_DIR/work/${SLUG}_wm.mp4" "$FINAL"
fi
echo "$SLUG OK ${T}s -> $STORY_DIR/out/${SLUG}.mp4 (watermark: $([[ "$WM" != "0" ]] && echo on || echo off))"
