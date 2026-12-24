"""How proven videos are built, measured from their captions, for the Script agent. Free.

The owner's rule, 2026-12-22: every script is modeled on highly successful videos. A template is a video's structure:
how fast it asks its question, how it moves, how it talks to the viewer. Never its wording, facts or premise.
"""
import json
import re
from collections import Counter
from pathlib import Path

from . import youtube

MIN_VIEWS = 100_000  # "highly successful" on any channel
WANTED = 3
KEPT = 20  # templates in a channel's library
STEPS = 9  # how many moments of a video the outline shows
YOU = {"you", "your", "you're", "you'd", "you'll", "you've", "yourself"}


def measure(lines: list[tuple[float, str]], seconds: float) -> dict:
    """The shape of a narration, given what's said and when it starts."""
    text = " ".join(t for _, t in lines)
    words = [w.strip(".,?!\"'()").lower() for w in text.split()]
    per_100 = lambda n: round(100 * n / max(len(words), 1), 1)
    asked = next((round(at) for at, t in lines if "?" in t or "what if" in t.lower()), None)
    return {"question_at": asked, "questions": text.count("?"), "you": per_100(sum(w in YOU for w in words)),
            "numbers": per_100(len(re.findall(r"\d[\d,.]*", text))), "words_per_minute": round(len(words) / max(seconds, 1) * 60)}


def study(video: dict, min_seconds: int = 0) -> dict | None:
    """One successful video as a template, or None when it's too short to teach anything or has no usable captions."""
    try:
        seconds = video.get("seconds") or youtube.details(video["id"])["seconds"]
        lines = youtube.captions(video["id"]) if (seconds or 0) >= min_seconds else []
    except youtube.Refused:
        raise
    except Exception:
        return None
    if not seconds or sum(len(t.split()) for _, t in lines) < seconds / 2:  # mostly music or silence
        return None
    said = lambda start, count: " ".join(" ".join(t for at, t in lines if at >= start).split()[:count])
    outline = [{"at": round(seconds * i / STEPS), "said": said(seconds * i / STEPS, 14)} for i in range(1, STEPS)]
    return {"title": video["title"], "channel": video.get("channel"), "url": video["url"], "views": video["views"], "ratio": video.get("ratio"),
            "seconds": seconds, "opening": said(0, 70), "outline": outline, **measure(lines, seconds)}


def choose(groups: list[list[dict]], wanted: int = WANTED, min_seconds: int = 0) -> list[dict]:
    """The first proven videos with captions, taking the groups in order and at most two per channel."""
    made, channels, seen = [], Counter(), set()
    for v in (v for group in groups for v in group):
        if len(made) == wanted:
            break
        if (v.get("views") or 0) < MIN_VIEWS or channels[v.get("channel")] == 2 or v["id"] in seen:
            continue
        seen.add(v["id"])
        try:
            found = study(v, min_seconds)
        except youtube.Refused:  # asking for more would only make YouTube refuse for longer
            break
        if found:
            made.append(found)
            channels[v.get("channel")] += 1
    return made


def remember(path: Path, found: list[dict], wanted: int = WANTED) -> list[dict]:
    """Adds these to the channel's library of proven templates, and tops up from it on a day YouTube gives too few."""
    library = json.loads(path.read_text()) if path.exists() else []
    known = {t["url"] for t in found}
    every = found + [t for t in library if t["url"] not in known]
    if every:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(every[:KEPT]))
    return found + sorted(every[len(found):], key=lambda t: -t["views"])[:max(wanted - len(found), 0)]


def notes(found: list[dict]) -> str:
    """The templates as a short block for a prompt."""
    out = []
    for i, t in enumerate(found, 1):
        ratio = f", {t['ratio']}x its channel's normal" if t.get("ratio") else ""
        asked = f"asks its question at {t['question_at']} s" if t["question_at"] is not None else "never asks a question"
        out.append(f"{i}. \"{t['title']}\" by {t['channel']}: {t['views']:,} views{ratio}, {t['seconds'] / 60:.1f} minutes. It {asked}, asks {t['questions']} in all, "
                   f"says \"you\" {t['you']} times and gives {t['numbers']} numbers per 100 words.\n   Opens: \"{t['opening']}\"\n   Then: "
                   + " / ".join(f"[{s['at'] // 60}:{s['at'] % 60:02d}] {s['said']}" for s in t["outline"]))
    return "\n".join(out)
