"""Turn an X archive (tweets.js) or any .txt/.md file into clean sentences."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

URL = re.compile(r"https?://\S+")
MENTION = re.compile(r"(^|\s)@\w+")
HASHTAG = re.compile(r"#(\w+)")
SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def clean(text: str) -> str:
    text = html.unescape(text)
    text = URL.sub("", text)          # links cost $0.20/post on X now — strip them
    text = MENTION.sub(" ", text)     # don't @ random people from a bot
    text = HASHTAG.sub(r"\1", text)
    return " ".join(text.split())


def from_x_archive(path: Path) -> list[str]:
    """X data export: data/tweets.js looks like `window.YTD.tweets.part0 = [...]`."""
    raw = path.read_text(encoding="utf-8")
    raw = raw[raw.index("[") :]
    tweets = []
    for item in json.loads(raw):
        t = item.get("tweet", item)
        text = t.get("full_text") or t.get("text") or ""
        if text.startswith("RT @"):    # skip retweets — not your voice
            continue
        tweets.append(text)
    return tweets


def from_text(path: Path) -> list[str]:
    return [p for p in SPLIT.split(path.read_text(encoding="utf-8"))]


def load(path: str | Path) -> list[str]:
    path = Path(path)
    if path.suffix == ".js":
        raw = from_x_archive(path)
    elif path.suffix == ".json":
        raw = [t["text"] if isinstance(t, dict) else t for t in json.loads(path.read_text())]
    else:
        raw = from_text(path)
    out = []
    for r in raw:
        for s in SPLIT.split(clean(r)):
            s = s.strip()
            if len(s.split()) >= 2:
                out.append(s)
    return out
