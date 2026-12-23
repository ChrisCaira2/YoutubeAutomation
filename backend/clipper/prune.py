"""Delete a stream's video as soon as it's been clipped, keeping only a short window around each pick.

A 720p stream takes about 1.4 GB an hour, so six creators streaming all day would fill the disk long before the
week-later sweep. Once a piece is transcribed, measured, every moment in it judged and every pick in it edited,
the stretch around each pick is saved on its own (a minute or so, re-encoded for an exact start), and the piece is
deleted for good. It doesn't go to the Trash, because the Trash would still fill the disk (the owner's call, 2026-11-17).

What stays: the words, the signals, every moment and verdict, the finished clips, and the kept windows, which let
a clip be trimmed by up to `keep_pad_seconds` either way or remade after a facecam fix. Moments Claude passed on
lose their video. While a stream is still recording, pieces within `prune_behind_seconds` of the end wait, because
the moment finder can still add a peak there as more of the stream arrives. Your own files are never touched.
"""
import subprocess
from pathlib import Path

from . import edit, judge, signals
from .db import DB, now


def _settled(cfg: dict, db: DB, source_id: int, lo: float, hi: float) -> bool:
    """Every moment touching this stretch is judged, and every pick in it has its clip."""
    d = cfg["detect"]
    capped = judge.capped(db)  # with the budget spent, a found moment will never be judged: don't keep its video for it
    for c in db.candidates(source_id):
        reach = d["context_before"] + cfg["ingest"]["keep_pad_seconds"]  # its cut, padded, can start this far before the peak
        if c["status"] == "found" and not capped and c["peak"] - reach < hi and c["peak"] + d["context_after"] > lo:
            return False  # Claude hasn't seen it yet and needs its frames
        if c["status"] == "judged" and c["start"] < hi and c["end"] > lo:
            if not db.one("SELECT 1 FROM clips WHERE candidate_id = ?", (c["id"],)):
                return False  # picked, not edited yet
    return True


def _run_around(db: DB, source_id: int, start: float, end: float) -> tuple[float, float] | None:
    """The unbroken stretch of pieces still on disk that holds start-end, or None if part of it is gone or not recorded."""
    pieces = [s for s in db.segments(source_id) if not s["pruned_at"]]
    lo = hi = None
    for s in pieces:
        a, b = s["start"], s["start"] + s["duration"]
        if hi is not None and abs(a - hi) < 0.05:
            hi = b
        else:
            if lo is not None and lo <= start + 0.01 and hi >= end - 0.01:
                return lo, hi
            lo, hi = a, b
    if lo is not None and lo <= start + 0.01 and hi >= end - 0.01:
        return lo, hi
    return None


def keep(cfg: dict, db: DB, candidate: dict, head: float, log=None) -> dict | None:
    """Save the stretch around a pick, padded so it can still be trimmed. Returns None if the video for it isn't all here yet."""
    have = db.one("SELECT * FROM keeps WHERE candidate_id = ?", (candidate["id"],))
    if have and Path(have["path"]).exists():
        return have
    pad = cfg["ingest"]["keep_pad_seconds"]
    a, b = max(candidate["start"] - pad, 0.0), min(candidate["end"] + pad, head)
    run = _run_around(db, candidate["source_id"], candidate["start"], candidate["end"])
    if not run:
        return None
    a, b = max(a, run[0]), min(b, run[1])  # the padding shrinks where a neighbouring piece is already gone
    try:
        path, offset, temp = edit._pieces(db, candidate["source_id"], a, b)
    except (ValueError, IndexError):
        return None
    out = cfg["paths"]["media"] / "sources" / f"{candidate['source_id']:05}" / "keep" / f"{candidate['id']:06}.mkv"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{offset:.3f}", "-t", f"{b - a:.3f}", "-i", str(path), "-map", "0:v:0", "-map", "0:a:0?",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(cfg["ingest"]["keep_crf"]), "-c:a", "aac", "-b:a", "192k", str(out)], check=True)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
            temp.with_suffix(".txt").unlink(missing_ok=True)
    db.run("INSERT OR REPLACE INTO keeps (source_id, candidate_id, path, start, duration, created_at) VALUES (?, ?, ?, ?, ?, ?)",
           (candidate["source_id"], candidate["id"], str(out), round(a, 3), round(b - a, 3), now()))
    log and log.info("Source %s: kept %.0f-%.0f s around pick %s.", candidate["source_id"], a, b, candidate["id"])
    return db.one("SELECT * FROM keeps WHERE candidate_id = ?", (candidate["id"],))


def run(cfg: dict, db: DB, source_id: int, log=None) -> int:
    """Delete every piece of this source that's fully clipped. Returns the bytes freed."""
    k = cfg["ingest"]
    source = db.source(source_id)
    if not k["prune_after_clipping"] or not source or source["kind"] == "file" or source["trashed_at"]:
        return 0
    media = Path(cfg["paths"]["media"]).resolve()
    finished = source["status"] in ("ready", "error")
    head = db.length(source_id)
    pad = k["keep_pad_seconds"]
    files: dict[str, list[dict]] = {}
    for s in db.segments(source_id):
        if not s["pruned_at"]:
            files.setdefault(s["path"], []).append(s)
    freed = 0
    for name, pieces in files.items():
        path = Path(name)
        if not path.resolve().is_relative_to(media):
            continue  # only video this clipper downloaded or recorded
        lo, hi = min(s["start"] for s in pieces), max(s["start"] + s["duration"] for s in pieces)
        if not finished and hi + k["prune_behind_seconds"] > head:
            continue
        if any(s["status"] != "transcribed" or not signals._features_path(cfg, s).exists() for s in pieces):
            continue
        if not _settled(cfg, db, source_id, lo, hi):
            continue
        picks = [c for c in db.candidates(source_id, "judged") if c["start"] - pad < hi and c["end"] + pad > lo]
        if not all(keep(cfg, db, c, head, log) for c in picks):
            continue  # a window runs into video that isn't recorded yet: next time
        size = path.stat().st_size if path.exists() else 0
        path.unlink(missing_ok=True)
        for s in pieces:
            db.set_segment(s["id"], pruned_at=now())
        freed += size
        log and log.info("Source %s: deleted %s after clipping (%.0f MB).", source_id, path.name, size / 1e6)
    return freed


def run_all(cfg: dict, db: DB, log=None) -> int:
    """Every source with pieces left to delete."""
    rows = db.all("SELECT DISTINCT g.source_id FROM segments g JOIN sources s ON s.id = g.source_id "
                  "WHERE g.pruned_at IS NULL AND s.kind != 'file' AND s.trashed_at IS NULL")
    return sum(run(cfg, db, r["source_id"], log) for r in rows)
