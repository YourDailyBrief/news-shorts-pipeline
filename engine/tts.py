#!/usr/bin/env python3
"""Generate per-segment Edge-TTS audio and word timings (segs.json, segN.mp3/wav)."""
import sys, os, asyncio, json, subprocess
from pathlib import Path
import edge_tts
from story import load_story

STORY_DIR = Path(os.environ.get("STORY_DIR", "..")).resolve()
C = load_story(STORY_DIR / "story.json", sys.argv[1])
segs = C["segs"]
VOICE = C.get("voice", "en-US-AvaNeural")
RATE = C.get("tts_rate", "+22%")


async def one(i, t):
    for attempt in range(6):
        try:
            c = edge_tts.Communicate(t, VOICE, rate=RATE, boundary="WordBoundary")
            words = []; buf = b""
            async for ch in c.stream():
                if ch["type"] == "audio":
                    buf += ch["data"]
                elif ch["type"] == "WordBoundary":
                    words.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7, ch["text"]))
            if not buf or not words:
                raise Exception("empty")
            open(f"seg{i}.mp3", "wb").write(buf)
            return words
        except Exception as e:
            print("retry", i, e)
            await asyncio.sleep(3)
    raise SystemExit("fail %d" % i)


async def main():
    out = []
    for i, t in enumerate(segs):
        w = await one(i, t)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"seg{i}.mp3", "-ar", "48000", "-ac", "1", f"seg{i}.wav"], check=True)
        d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"seg{i}.wav"]))
        out.append({"text": t, "words": w, "dur": d})
        print(i, round(d, 2), len(w), [x[2] for x in w])
    json.dump(out, open("segs.json", "w"), indent=1)

asyncio.run(main())
