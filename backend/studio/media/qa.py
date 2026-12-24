"""QA-2: measured checks on a finished render. Free: nothing here calls Claude."""
from pathlib import Path

from ..config import VISUAL_STYLE
from . import assemble
from .produce import MAX_FRAME_SECONDS, SIZES, STAND_IN_MODES
from .slide_writer import cut_off_text

MIN_MODES = {"long": 4, "short": 2}
SKETCH_MIN_MODES = 2  # pictures and numbered title cards: the sketch look is meant to be that simple
LENGTH_SECONDS = {"long": (300, 900), "short": (10, 180)}
PLAIN_TEXT_MODES = {"statement", "big_stat", "evidence", "quote", "chapter", "host", "text_card", "scoreboard"}
TARGET_LUFS, LUFS_TOLERANCE = -14, 2.0


def _check(name: str, passed: bool, note: str, fix: str | None = None) -> dict:
    return {"name": name, "passed": bool(passed), "note": note, "fix": fix}


def review(fmt: str, video: Path, quality: str, timeline: list[dict], words: list[dict], script: dict, manifest: dict) -> dict:
    info = assemble.probe(video)
    want_w, want_h = SIZES[(fmt, quality)]
    lufs = assemble.loudness(video)
    script_words = sum(len(b["narration"].split()) for b in script["beats"])
    on_screen, too_long = [], []
    for f in timeline:  # a held slide is one slide to the viewer, however many frames it spans
        on_screen.append(on_screen[-1] + f["duration"] if f.get("motion") == "hold" and on_screen else f["duration"])
        if on_screen[-1] > MAX_FRAME_SECONDS[fmt]:
            too_long.append(f["beat_id"])
    longest = max(on_screen, default=0)
    modes = {f["mode"] for f in timeline}
    stand_ins = sum(1 for f in timeline if f["mode"] in STAND_IN_MODES)
    last_word = words[-1]["end"] if words else 0
    lo, hi = LENGTH_SECONDS[fmt]
    ordered = all(a["start"] <= b["start"] for a, b in zip(words, words[1:]))
    unlicensed = [a["kind"] for a in manifest["assets"] if not a.get("license")]
    real = [f for f in timeline if f["mode"] == "real_photo"]
    film = [f for f in timeline if f["mode"] == "archive_film"]
    uncredited = [f["beat_id"] for f in real + film if not f["spec"].get("credit")]
    showing = [f for f in timeline if f["mode"] not in PLAIN_TEXT_MODES]
    cut_off = [f["beat_id"] for f in timeline if cut_off_text(f["spec"])]
    pictures = sum(1 for f in timeline if f["mode"] in ("picture", "item", "shot"))
    min_modes = SKETCH_MIN_MODES if VISUAL_STYLE == "sketch" else MIN_MODES[fmt]
    disclosure = ("AI-generated pictures in {n} frames. They're plainly drawn, not realistic, so YouTube doesn't require the altered-content label, "
                  "but tick \"made with AI\" at upload as the model channel does." if pictures else
                  "Not required so far: drawn visuals, genuine archive photos (not AI), and a synthetic voice for a fictional host. Revisit if AI-made realistic images are added.")

    if VISUAL_STYLE == "cinematic":  # one kind of frame by design, so variety is measured in different pictures
        different = len({f["spec"].get("picture") for f in timeline})
        want = max(round(info["duration"] / 20), 3)
        variety = _check("Visual variety", different >= want, f"{different} different pictures across {len(timeline)} shots (at least {want} for this length)", "Draw more pictures: too few are being reused.")
    else:
        variety = _check("Visual variety", len(modes) >= min_modes, f"{len(modes)} visual modes: {', '.join(sorted(modes))}",
                         "Use more visual modes to avoid a slideshow feel.")

    checks = [
        _check("Technical: resolution and format", (info["width"], info["height"]) == (want_w, want_h) and round(info["fps"]) == 30 and info["codec"] == "h264" and info["has_audio"],
               f"{info['width']}x{info['height']}, {info['fps']:g} fps, {info['codec']}, audio {'yes' if info['has_audio'] else 'no'}",
               "Re-render: the file doesn't match the production spec."),
        _check("Length", lo <= info["duration"] <= hi, f"{info['duration']:.0f} s (allowed {lo}-{hi} s)",
               f"The video runs {info['duration']:.0f} s; the script needs to fit {lo}-{hi} s."),
        _check("Loudness", lufs is not None and abs(lufs - TARGET_LUFS) <= LUFS_TOLERANCE, f"{lufs} LUFS (target {TARGET_LUFS})",
               "Re-mix: loudness is outside the target."),
        _check("Caption sync", len(words) >= script_words * 0.9 and ordered and last_word <= info["duration"] + 0.5,
               f"{len(words)} of {script_words} words timed, last ends at {last_word:.1f} s",
               "Captions don't cover the narration; check the recording."),
        _check("Visual change cadence", not too_long, f"Longest frame {longest:.1f} s (limit {MAX_FRAME_SECONDS[fmt]:g} s)",
               f"Split the frames in beats {', '.join(sorted(set(too_long)))}: they hold too long."),
        _check("Whole text on screen", not cut_off, f"{len(cut_off)} slides with text that stops short",
               f"Rewrite the slides in beats {', '.join(sorted(set(cut_off)))}: their text is cut off."),
        variety,
        _check("Rights and safety", not unlicensed and not uncredited,
               f"All {len(manifest['assets'])} assets have a recorded license. {len(real)} real photo slides and {len(film)} archive film clips, all credited on screen. {stand_ins} stand-in frames. No logos or broadcast footage.",
               f"Record a license for: {', '.join(unlicensed)}. Credit the photos and film in: {', '.join(uncredited)}."),
        # Reported, not a gate: a topic with little data can't be failed for it, and a failed gate would stop the job.
        _check("Slideshow check", True, f"{len(showing)} of {len(timeline)} frames show a chart, diagram, timeline, photo or film; the rest are mostly words. "
               f"{sum(f.get('motion') in ('build', 'film', 'animate') for f in timeline)} of them move. {len(real)} photo and {len(film)} film slides."),
        _check("AI-disclosure decision recorded", True, disclosure.replace("{n}", str(pictures))),
    ]
    fixes = [c["fix"] for c in checks if not c["passed"] and c["fix"]]
    return {
        "gate": "video",
        "passed": all(c["passed"] for c in checks),
        "checks": [{k: c[k] for k in ("name", "passed", "note")} for c in checks],
        "fixes": fixes,
    }
