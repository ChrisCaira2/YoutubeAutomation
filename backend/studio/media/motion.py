"""How long each slide takes to build on screen. The drawing itself lives in slides.py, which reads spec["t"].

A frame's "motion" says what it does: boards made before this existed say "still" and keep rendering as they were.
Photographs never move, only the words beside them: the owner's call on zooms, 2026-11-02.
"""
from . import visuals

BUILD = "build"
FILM = "film"
HOLD = "hold"  # the previous slide stays up while the narrator talks over it
ANIMATE = "animate"  # moves for its whole time on screen: cartoon scenes, the Professor's intro and What If's camera moves
ANIMATED = {"scene", "intro", "shot"}
FPS = 30
BUILD_SECONDS = {"line": 2.2, "evidence": 2.4, "timeline": 2.8, "play": 3.5, "table": 1.8, "chapter": 0.9, "real_photo": 1.0, "item": 1.0}
DEFAULT_BUILD_SECONDS = 1.5
MOST_OF_SLIDE = 0.55  # the finished slide stays up longer than it took to appear
MIN_SLIDE_SECONDS = 1.2  # a slide this brief just cuts in
BUILDS = {"statement", "big_stat", "bars", "columns", "line", "dots", "share", "table", "tally", "scorecard", "evidence", "quote",
          "chapter", "host", "real_photo", "timeline", "play", "item"}  # an item card bursts in behind a sweep of balls


def plan(board: dict) -> dict:
    """Mark what moves. Run on new storyboards only, so finished videos render exactly as approved."""
    frames = []
    for frame in board["frames"]:
        if frame.get("motion") == HOLD:
            frames.append(frame)
            continue
        motion = FILM if frame["mode"] == "archive_film" else ANIMATE if frame["mode"] in ANIMATED else BUILD if frame["mode"] in BUILDS else frame.get("motion", "still")
        frames.append({**frame, "motion": motion})
    return {**board, "frames": frames}


def keep_playing(timeline: list[dict]) -> list[dict]:
    """A scene held over more narration keeps moving instead of freezing: each part picks up the clock where the last stopped."""
    out, clock = [], 0.0
    for frame in timeline:
        if frame["mode"] in ANIMATED and frame.get("motion") == HOLD and out and out[-1]["mode"] == frame["mode"]:
            frame = {**frame, "motion": ANIMATE, "spec": {**frame["spec"], "clock_start": round(clock, 3)}}
            clock += frame["duration"]
        else:
            clock = frame["duration"]
        out.append(frame)
    return out


def build_frames(frame: dict, total: int) -> int:
    """How many of this slide's `total` video frames are spent building it."""
    seconds = total / FPS
    if frame.get("motion") == ANIMATE and frame["mode"] in ANIMATED:
        return total
    if frame.get("motion") != BUILD or frame["mode"] not in BUILDS or seconds < MIN_SLIDE_SECONDS:
        return 0
    return max(round(min(BUILD_SECONDS.get(frame["mode"], DEFAULT_BUILD_SECONDS), seconds * MOST_OF_SLIDE) * FPS), 2)


def frames(frame: dict, size: tuple[int, int], count: int):
    """The building frames in order. The next frame after these is the finished slide."""
    spec = visuals.printable(frame["spec"])
    draw = visuals.RENDERERS[frame["mode"]]
    start = spec.get("clock_start", 0.0)  # a continued scene starts where the one before it stopped
    seconds = start + count / FPS  # an animated slide's own clock, for movement at real speed
    for k in range(count):
        yield draw(size, {**spec, "t": (start + (k + 1) / FPS) / seconds, "seconds": spec.get("seconds", seconds) if not start else seconds})
