"""The competitor radar: videos on a list of channels that beat those channels' own normal. Free public reads only.

A video is a winner at 3 times the median of the same channel's recent uploads (the owner's What If handoff, 2026-12-22).
The latest uploads are still gathering views, so a fresh video's ratio is a floor, not a verdict.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import youtube

MIN_RATIO = 3.0
RECENT = 30


def _read(item: tuple[str, str]) -> dict:
    name, handle = item
    url = f"https://www.youtube.com/@{handle}"
    try:
        videos = [v for v in youtube.channel_videos(url, limit=RECENT) if v.get("views")]
        normal = youtube.baseline(url)
    except Exception as exc:
        return {"name": name, "url": url, "error": str(exc)[:160], "normal": None, "videos": []}
    if not normal:
        return {"name": name, "url": url, "error": "Too few videos with public views", "normal": None, "videos": []}
    return {"name": name, "url": url, "error": None, "normal": round(normal),
            "videos": [{"id": v["id"], "title": v["title"], "url": v["url"], "views": v["views"], "ratio": round(v["views"] / normal, 1), "channel": name} for v in videos]}


def scan(competitors: dict[str, str], min_ratio: float = MIN_RATIO) -> dict:
    with ThreadPoolExecutor(4) as pool:
        channels = list(pool.map(_read, competitors.items()))
    every = sorted((v for c in channels for v in c["videos"]), key=lambda v: -v["ratio"])
    return {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "min_ratio": min_ratio,
            "winners": [v for v in every if v["ratio"] >= min_ratio],
            "channels": [{"name": c["name"], "url": c["url"], "normal": c["normal"], "error": c["error"], "best": max((v["ratio"] for v in c["videos"]), default=None)} for c in channels]}


def load(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def save(path: Path, found: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found))
