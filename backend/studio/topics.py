"""Load the topic backlog into the database, and score topics the way the owner's What If handoff weighs them."""
import json
import re
from pathlib import Path

from .db import DB

SERIES = {"Record": "Record Breakers", "Replay": "Instant Replay", "Upset": "Miracles & Upsets"}
# What makes a good topic, and how much each part counts. The weights add up to 100, and each part is scored 0 to 10.
CRITERIA = [
    ("curiosity", "Curiosity gap: does the question demand an answer?", 25),
    ("demand", "Proven demand: do similar videos beat their channel's normal?", 20),
    ("thumbnail", "Thumbnail potential: is there one striking image?", 20),
    ("escalation", "Narrative escalation: do the consequences keep growing?", 15),
    ("originality", "Originality: is the premise fresh?", 10),
    ("research", "Research feasibility: is there good evidence to build on?", 5),
    ("production", "Production feasibility: can our pictures show it?", 5),
]


def clean_scores(scores: dict) -> dict:
    return {key: min(max(int(scores.get(key, 0)), 0), 10) for key, _, _ in CRITERIA}


def total(scores: dict | None) -> int | None:
    return round(sum(scores[key] * weight for key, _, weight in CRITERIA) / 10) if scores else None


def parse_topics(path: Path) -> list[dict]:
    topics = []
    for line in path.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) not in (6, 7) or not cells[0].isdigit():
            continue
        num, series, title, year, visuals, short = cells[:6]
        marks = cells[6].split() if len(cells) == 7 else []
        topics.append(
            {
                "id": int(num),
                "series": SERIES.get(series, series),
                "title": title,
                "year": int(year) if re.fullmatch(r"\d{4}", year) else None,
                "visuals": visuals,
                "short_spinoff": short,
                "scores": clean_scores({key: mark for (key, _, _), mark in zip(CRITERIA, marks)}) if len(marks) == len(CRITERIA) else None,
            }
        )
    return topics


def sync_topics(db: DB, path: Path) -> int:
    """Insert new topics and refresh text of existing ones; never touches status."""
    topics = parse_topics(path)
    for t in topics:
        db.run(
            "INSERT INTO topics (id, series, title, year, visuals, short_spinoff, scores) VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET series = excluded.series, title = excluded.title, "
            "year = excluded.year, visuals = excluded.visuals, short_spinoff = excluded.short_spinoff, scores = excluded.scores",
            (t["id"], t["series"], t["title"], t["year"], t["visuals"], t["short_spinoff"], json.dumps(t["scores"]) if t["scores"] else None),
        )
    return len(topics)


def public(db: DB) -> list[dict]:
    """Every topic with its scores and total, for the hub."""
    rows = db.all("SELECT * FROM topics ORDER BY id")
    for r in rows:
        r["scores"] = json.loads(r["scores"]) if r["scores"] else None
        r["score"] = total(r["scores"])
    return rows
