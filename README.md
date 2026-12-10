# News Shorts Pipeline

An end-to-end toolkit for producing and publishing 60-second vertical news Shorts, built with [Grok](https://grok.com) and Grok Bot.

It turns a structured story file into a 1080×1920 video with:

- Edge-TTS narration and word-timed captions
- Motion-graphics scenes (title, key stat, cards, bars, "why it matters," end card)
- A synthesized news/finance music bed (no third-party samples)
- Automatic ducking so the voice stays clear
- Vertical covers and YouTube thumbnails
- Optional YouTube upload (`publish/`)
- Optional lip-synced AI presenter (`anchor/`)

This is the production stack behind the **YourDailyBrief** channel. Most of the daily run is a Grok Bot agent writing a `story.json`, then this pipeline rendering and publishing the Short.

## Requirements

- Python 3.11+ and the packages in `requirements.txt`
- `ffmpeg` and `ffprobe`
- [Anton](https://fonts.google.com/specimen/Anton) and [Inter](https://fonts.google.com/specimen/Inter) (variable) fonts

Point `FONT_DIR` at a folder that contains `Anton/Anton-Regular.ttf` and `Inter/Inter-VariableFont_opsz,wght.ttf`. The default is `/usr/share/fonts/truetype/sand-box/google/`, which is where those fonts live on the machine this was developed on. On a typical Linux box you can install the fonts and set:

```bash
export FONT_DIR=/usr/share/fonts/truetype/google
```

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
chmod +x build.sh
./build.sh examples/siloam-springs-tornado
```

The example is a public-news Short (Siloam Springs, Arkansas tornado) with a **code-drawn** cover — no photos, faces, or logos. Output lands in:

- `examples/siloam-springs-tornado/out/<slug>.mp4`
- `examples/siloam-springs-tornado/covers/<slug>_cover.png`
- `examples/siloam-springs-tornado/thumbs/<slug>_thumb.png`

Scratch audio is written under `work/` and is gitignored.

## A story folder

Copy `examples/siloam-springs-tornado/` and edit `story.json`. The important fields:

| Field | Purpose |
| --- | --- |
| `slug` | File names and the argument passed to the engine |
| `brand` | End-card and cover wordmark (default `YourDailyBrief`) |
| `date` | Header date, for example `DEC 7, 2026` |
| `duration` | Target length in seconds (YouTube Shorts are aimed at 61) |
| `segs` | Six narration segments (hook through call-to-action) |
| `title`, `stat`, `cards`, `bars`, `why`, `end` | On-screen layout for each scene |
| `cover` | Tag, headline lines, and subhead for the stills |
| `src` | Source line drawn on the video |

Optional `coverbg.py` in the same folder draws the background stills. If you skip it, put `covers/bg_<slug>.jpg` (1280×720) and `covers/bg_<slug>_v.jpg` (1080×1920) there yourself.

## Corner-badge watermark

Every rendered Short gets the YourDailyBrief corner badge (navy circle with a newspaper icon, plus the wordmark) in the top-right. It is added as a final `ffmpeg` overlay pass after the video is rendered, and the audio is stream-copied unchanged.

- Badge: `assets/watermark-corner-badge.png` (transparent PNG)
- Script: `assets/add_watermark.sh INPUT.mp4 OUTPUT.mp4`
- Placement: badge width 20% of the video width, 4% in from the right edge, 7% down from the top (below the Shorts/TikTok top UI), 65% opacity
- On by default. Turn it off for one build with `WATERMARK=0 ./build.sh STORY_DIR`, or per story with `"watermark": false` in `story.json`. `WATERMARK=1` forces it on.
- `anchor/make_anchor.sh` applies the same step to the anchor version.

To watermark an already-rendered video without rebuilding it:

```bash
assets/add_watermark.sh path/to/video.mp4 path/to/video_watermarked.mp4
```

## Publishing to YouTube

`publish/upload.py`, `thumb.py`, and `list_recent.py` talk to the YouTube Data API with a refresh token.

1. Create an OAuth client in Google Cloud with the YouTube upload scope.
2. Copy `publish/client_id.example` to `publish/client_id.txt` and `publish/token.example.json` to `publish/token.json`, then fill them in. Or set `YOUTUBE_CLIENT_ID` and point `YOUTUBE_TOKEN_FILE` at a token file.
3. Export `YOUTUBE_CLIENT_SECRET`. Never commit secrets; `token.json` and `client_id.txt` are gitignored.

```bash
export YOUTUBE_CLIENT_SECRET=...
python3 publish/upload.py path/to/video.mp4 publish/meta.example.json
python3 publish/thumb.py VIDEO_ID path/to/thumb.png
python3 publish/list_recent.py 10
```

## Optional AI presenter

See [`anchor/README.md`](anchor/README.md). Model weights and any talking-head loop are **not** included; you supply both.

## What this repo does not include

Credentials, refresh tokens, Buffer or Google Drive IDs, rendered videos, voice audio, and third-party model weights were left out on purpose.

## Built with Grok / Grok Bot

The renderer, caption packer, music bed, mix, cover typography, YouTube CLI, and lipsync compositor were written and iterated with Grok Bot agents — including the phrase lexicon the captioner uses to keep names and titles on one line.

## License

MIT. See `LICENSE`.
