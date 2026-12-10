#!/bin/bash
# Put the YourDailyBrief corner badge (top-right) on a video.
# Usage: add_watermark.sh INPUT.mp4 OUTPUT.mp4
# Optional env overrides:
#   WATERMARK_PNG      badge image (default: watermark-corner-badge.png next to this script)
#   WATERMARK_WIDTH    badge width as fraction of video width   (default 0.20)
#   WATERMARK_OPACITY  badge opacity 0..1                      (default 0.65)
#   WATERMARK_MARGIN_X distance from right edge, fraction of video width  (default 0.04)
#   WATERMARK_MARGIN_Y distance from top edge, fraction of video height  (default 0.07)
# Audio is stream-copied unchanged.
set -euo pipefail
if [[ $# -ne 2 ]]; then echo "Usage: $0 input.mp4 output.mp4" >&2; exit 1; fi
IN="$1"; OUT="$2"
HERE="$(cd "$(dirname "$0")" && pwd)"
PNG="${WATERMARK_PNG:-$HERE/watermark-corner-badge.png}"
WF="${WATERMARK_WIDTH:-0.20}"
OP="${WATERMARK_OPACITY:-0.65}"
MX="${WATERMARK_MARGIN_X:-0.04}"
MY="${WATERMARK_MARGIN_Y:-0.07}"
if [[ ! -f "$PNG" ]]; then echo "Badge not found: $PNG" >&2; exit 1; fi
if [[ "$(readlink -f "$IN")" == "$(readlink -f "$OUT")" ]]; then echo "Output must differ from input" >&2; exit 1; fi
VW="$(ffprobe -v error -select_streams v:0 -show_entries stream=width -of csv=p=0 "$IN")"
BW="$(python3 -c "import sys; print(max(2, int(round(float(sys.argv[1]) * float(sys.argv[2]) / 2) * 2)))" "$VW" "$WF")"
ffmpeg -v error -y -i "$IN" -i "$PNG" -filter_complex \
"[1:v]format=rgba,scale=${BW}:-1:flags=lanczos,colorchannelmixer=aa=${OP}[wm];[0:v][wm]overlay=x=main_w-overlay_w-main_w*${MX}:y=main_h*${MY}:format=auto[v]" \
-map "[v]" -map 0:a? -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -profile:v high \
-c:a copy -movflags +faststart "$OUT"
echo "watermarked -> $OUT (badge ${BW}px wide, opacity ${OP})"
