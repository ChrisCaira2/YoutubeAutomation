"""Real archive film, each piece with a recorded source and license.

Like photos, only what's listed in assets/film/manifest.json can appear, and the rights are
checked by a person before a file is added. Film plays silently under the narration and
replaces plain text slides only, so it never takes the place of a chart.
"""
import json
import re
from pathlib import Path

from ..config import ROOT
from . import assemble
from .photos import TEXT_MODES, _about

FILM_DIR = ROOT / "assets" / "film"
REQUIRED = ("id", "file", "caption", "credit", "author", "license", "source_url", "topics", "match", "start", "end")


def library(folder: Path | None = None) -> list[dict]:
    folder = folder or FILM_DIR
    path = folder / "manifest.json"
    if not path.exists():
        return []
    films = json.loads(path.read_text())
    for f in films:
        missing = [k for k in REQUIRED if f.get(k) in (None, "", [])]
        if missing:
            raise ValueError(f"film {f.get('id')} is missing {missing}: all film needs its source and license")
    return [f for f in films if (folder / f["file"]).is_file()]


def assign(board: dict, title: str, folder: Path | None = None) -> tuple[dict, list[dict]]:
    """Play each film on the slide where the narrator is actually talking about it."""
    folder = folder or FILM_DIR
    films = [f for f in library(folder) if _about(f, title)]
    frames, used = [], []
    already = {f["spec"].get("film_id") for f in board["frames"] if f["mode"] == "archive_film"}
    films = [f for f in films if f["id"] not in already]
    for frame in board["frames"]:
        say = frame["spec"].get("say", "")
        hit = next((f for f in films if f not in used and any(re.search(re.escape(m), say) for m in f["match"])), None)
        if not hit or frame["mode"] not in TEXT_MODES:
            frames.append(frame)
            continue
        used.append(hit)
        poster = folder / f"{hit['id']}.poster.png"
        if not poster.exists():
            assemble.run(["-ss", str(hit["start"]), "-i", str(folder / hit["file"]), "-frames:v", "1", str(poster)])
        spec = {"say": say, "headline": frame["spec"].get("headline") or frame["spec"].get("value"), "emphasis": frame["spec"].get("emphasis"),
                "bug": frame["spec"].get("bug"), "film_file": str(folder / hit["file"]), "film_start": hit["start"], "film_end": hit["end"],
                "poster": str(poster), "caption": hit["caption"], "credit": hit["credit"], "film_id": hit["id"]}
        frames.append({**frame, "mode": "archive_film", "motion": "still", "spec": spec})
    return {**board, "frames": frames}, used


def credits_text(used: list[dict]) -> str:
    lines = ["Film credits:"]
    for f in used:
        lines.append(f"- {f['caption']}. {f['author']}. {f['license']}. {f['source_url']}")
    return "\n".join(lines) + "\n"


def used_in(timeline: list[dict]) -> list[dict]:
    ids = {f["spec"].get("film_id") for f in timeline if f["mode"] == "archive_film"}
    return [f for f in library() if f["id"] in ids]
