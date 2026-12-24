"""Real photographs, each with a recorded source and license.

Credit doesn't make a photo legal to use; the license does. Only images listed in
assets/photos/manifest.json can appear, and each carries its on-screen credit.
"""
import json
import re
from pathlib import Path

from ..config import ROOT

PHOTO_DIR = ROOT / "assets" / "photos"
TEXT_MODES = {"statement", "big_stat", "evidence", "text_card", "scoreboard", "illustration", "photo"}
REQUIRED = ("id", "file", "caption", "credit", "author", "license", "source_url", "topics", "match")


def library(folder: Path | None = None) -> list[dict]:
    folder = folder or PHOTO_DIR
    path = folder / "manifest.json"
    if not path.exists():
        return []
    photos = json.loads(path.read_text())
    for p in photos:
        missing = [k for k in REQUIRED if not p.get(k)]
        if missing:
            raise ValueError(f"photo {p.get('id')} is missing {missing}: every photo needs its source and license")
    return [p for p in photos if (folder / p["file"]).is_file()]


def _about(photo: dict, title: str) -> bool:
    """Does this photo belong to this episode? Every word of a topic must be in the title."""
    t = title.lower()
    return any(all(w in t for w in topic.split()) for topic in photo["topics"])


def assign(board: dict, title: str, folder: Path | None = None) -> tuple[dict, list[dict]]:
    """Put each photo on the frames where the narrator is actually talking about it."""
    folder = folder or PHOTO_DIR
    photos = [p for p in library(folder) if _about(p, title)]
    frames, used, counts = [], [], {}
    for frame in board["frames"]:  # a board can be filled in again after new photos arrive, so count what's on it
        if frame["mode"] == "real_photo":
            counts[frame["spec"].get("photo_id")] = counts.get(frame["spec"].get("photo_id"), 0) + 1
    for frame in board["frames"]:
        say = frame["spec"].get("say", "")
        hit = next((p for p in photos if counts.get(p["id"], 0) < p.get("max_uses", 1)
                    and any(re.search(re.escape(m), say) for m in p["match"])), None)
        if not hit or frame["mode"] not in TEXT_MODES:  # a photo never takes the place of a chart or a chapter card
            frames.append(frame)
            continue
        counts[hit["id"]] = counts.get(hit["id"], 0) + 1
        if hit not in used:
            used.append(hit)
        spec = {"say": say, "headline": frame["spec"].get("headline") or frame["spec"].get("value"), "emphasis": frame["spec"].get("emphasis"),
                "bug": frame["spec"].get("bug"), "photo_file": str(folder / hit["file"]), "caption": hit["caption"], "credit": hit["credit"], "photo_id": hit["id"]}
        frames.append({**frame, "mode": "real_photo", "motion": "still", "spec": spec})
    return {**board, "frames": frames}, used


def credits_text(used: list[dict]) -> str:
    """The description block: CC BY requires author, source and license; the rest is good practice."""
    lines = ["Photo credits:"]
    for p in used:
        lines.append(f"- {p['caption']}. {p['author']}. {p['license']}. {p['source_url']}")
    return "\n".join(lines) + "\n"


def used_in(timeline: list[dict]) -> list[dict]:
    ids = {f["spec"].get("photo_id") for f in timeline if f["mode"] == "real_photo"}
    return [p for p in library() if p["id"] in ids]
