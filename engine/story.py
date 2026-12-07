#!/usr/bin/env python3
"""Load a Short story from story.json into the structure the renderer expects."""
from __future__ import annotations
import json
from pathlib import Path


def _color(c, acc):
    if c is None or c == "white":
        return None
    if c == "acc":
        return tuple(acc)
    if c == "yellow":
        return (255, 214, 0)
    if isinstance(c, (list, tuple)):
        return tuple(c)
    return c


def load_story(path, slug=None):
    data = json.loads(Path(path).read_text())
    if slug and data.get("slug") and data["slug"] != slug:
        raise SystemExit(f"slug mismatch: {slug!r} vs {data['slug']!r}")
    acc = tuple(data["acc"])
    data["acc"] = acc
    data["glow"] = tuple(data["glow"])
    data["title"] = [(t, _color(c, acc), sz) for t, c, sz in data["title"]]
    end = data["end"]
    end["l"] = [(t, _color(c, acc), sz) for t, c, sz in end["l"]]
    data.setdefault("disp", {})
    data.setdefault("brand", "YourDailyBrief")
    data.setdefault("duration", 61.0)
    return data
