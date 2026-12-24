"""The cinematic look for The Unknown Variable: 3D animated scenes with a camera that glides through them, and text in the channel's style.

The camera and text were redone at the owner's request, 2026-12-23. Each picture gets one unbroken move for as long as it's
up, easing in and out and heading for what a viewer looks at. It never jumps to a tighter crop of the same picture.
(The older "photos never zoom" rule is for real photographs on the sports channel.)
Rules, with the reasons: workspaces/whatif/camera-and-text-rules.md
"""
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import visuals, writing
from .sketch import _cover, _stand_in
from .visuals import font

CREAM, ORANGE, NAVY = (250, 244, 232), (255, 150, 46), (7, 18, 42)  # the channel kit's colors
FUTURA = ("/System/Library/Fonts/Supplemental/Futura.ttc", ("Medium",))
CAMERAS = ("push_in", "pull_out", "pan_left", "pan_right", "rise", "fall")
FOCUS = {"left": 0.3, "center": 0.5, "right": 0.7}
FINDER = Path(__file__).with_name("find_focus.swift")

WIDE, PAN_ZOOM, CLOSEST = 1.05, 1.16, 1.36  # past this a picture starts to look soft at full size
QUIET, BIG = 0.026, 0.045  # how much closer the camera gets each second: most shots, and the ones that land a point
PAN_PER_SECOND, LONGEST_PAN = 0.018, 0.1  # shares of the picture
LONG_LOOK = 8.0  # a picture up longer than this glides along first, then moves in
EDGE_SPEED = 0.35  # a move starts and ends at this share of its average speed, so it eases without ever stopping dead
DISSOLVE, LONG_DISSOLVE = 0.5, 0.9  # scenes melt together; a time marker gets the longer one
TURN = re.compile(r"^(but|then|so|now|until)\b", re.I)  # the story turns, so the picture cuts

TEXT_IN, COUNT_SECONDS, TEXT_OUT, WORD_GAP = 0.45, 0.8, 0.3, 0.09
MIN_TEXT_SECONDS = 2.2
MARKER = re.compile(r"^(day|night|week|month|year|hour)\s+\w+$|^the (first|second|third|last|next)\b|^(end|start) of\b|\blater$|^\d{1,2}(:\d\d)?\s*[ap]m$|^a generation\b", re.I)
FIGURE = re.compile(r"^([$£€]?)(\d[\d,]*(?:\.\d+)?)(%|[xX])?\s+(?![ap]\.?m\b)(\S.*)$", re.I)


# ---- the camera ----

@lru_cache(maxsize=3)  # the same picture is asked for once per video frame, and two at a time in a dissolve
def _picture(path: str, size: tuple[int, int]) -> Image.Image:
    image = Image.open(path).convert("RGB")
    return _cover(image, (round(image.height * size[0] / size[1]), image.height))


def find_focus(pictures: list[str]) -> dict[str, list[tuple[float, float]]]:
    """The points worth moving toward in each picture: faces first, then wherever attention lands. Empty when unsure."""
    pictures = [p for p in pictures if Path(p).exists()]
    if not pictures:
        return {}
    try:
        out = subprocess.run([str(writing.tool(FINDER)), *pictures], check=True, capture_output=True, text=True, timeout=60 + 5 * len(pictures)).stdout
    except (subprocess.SubprocessError, OSError):
        return {}  # the camera still works, aiming at the side the storyboard named
    middle = lambda b: (b[0] + b[2] / 2, b[1] + b[3] / 2)  # noqa: E731
    return {r["file"]: [middle(b) for b in r.get("faces", []) or r.get("eyes", [])] for r in map(json.loads, out.splitlines())}


def aim(spots: list[tuple[float, float]], focus: str) -> tuple[float, float]:
    """The spot nearest the side the storyboard named, or that side itself when nothing stands out."""
    x = FOCUS.get(focus, 0.5)
    return min(spots, key=lambda s: abs(s[0] - x)) if spots else (x, 0.48)


def _room(center: float, zoom: float) -> float:
    """A center as a share of the room there is to move at this zoom. Always 0 to 1, so the camera never sees past an edge."""
    return min(max((center - 0.5 / zoom) / (1 - 1 / zoom), 0.0), 1.0)


def path(camera: str, seconds: float, target: tuple[float, float] = (0.5, 0.48), big: bool = False, hinge: float | None = None) -> list[list[float]]:
    """One move, as [second, zoom, across, down] points. A long look has a middle point: it glides along, then moves in."""
    gain = min((BIG if big else QUIET) * seconds, CLOSEST - WIDE)
    wide, close = [WIDE, 0.5, 0.5], [WIDE + gain, *(_room(c, WIDE + gain) for c in target)]
    if camera == "push_in":
        return [[0.0, *wide], [seconds, *close]]
    if camera == "pull_out":
        return [[0.0, *close], [seconds, *wide]]
    across = camera.startswith("pan")
    put = lambda share: (share, 0.5) if across else (0.5, share)  # noqa: E731
    sign = -1 if camera in ("pan_left", "rise") else 1
    if not hinge:
        share = min(PAN_PER_SECOND * seconds, LONGEST_PAN) / (1 - 1 / PAN_ZOOM) / 2
        return [[0.0, PAN_ZOOM, *put(0.5 - sign * share)], [seconds, PAN_ZOOM, *put(0.5 + sign * share)]]
    zoom = min(PAN_ZOOM + (BIG if big else QUIET) * (seconds - hinge), CLOSEST)
    end = [_room(c, zoom) for c in target]
    toward = end[0] if across else end[1]
    if abs(toward - 0.5) > 0.12:  # glide toward the subject, whatever the storyboard asked, so the camera never doubles back
        sign = 1 if toward > 0.5 else -1
    begin = min(max(0.5 - sign * 0.3, 0.0), 1.0)
    halfway = begin + (toward - begin) * 0.55
    points = [[0.0, PAN_ZOOM, *put(begin)], [hinge, PAN_ZOOM, *put(halfway)], [seconds, zoom, *end]]
    return points


def view(points: list[list[float]], now: float) -> tuple[float, float, float]:
    """Zoom and center at this moment. Past either end the camera drifts on, so a dissolve never freezes it."""
    slopes = [[(b - a) / (q[0] - p[0]) for a, b in zip(p[1:], q[1:])] for p, q in zip(points, points[1:])]
    speeds = [[EDGE_SPEED * s for s in slopes[0]]]
    for before, after in zip(slopes, slopes[1:]):  # through a middle point without a jolt, and never overshooting
        speeds.append([0.0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(before, after)])
    speeds.append([EDGE_SPEED * s for s in slopes[-1]])
    if now <= points[0][0]:
        values = points[0][1:]
    elif now >= points[-1][0]:
        values = [v + s * (now - points[-1][0]) for v, s in zip(points[-1][1:], speeds[-1])]
    else:
        i = next(i for i, p in enumerate(points[1:]) if now < p[0])
        p, q, span = points[i], points[i + 1], points[i + 1][0] - points[i][0]
        u = (now - p[0]) / span
        values = [a * (2 * u**3 - 3 * u**2 + 1) + b * (3 * u**2 - 2 * u**3) + span * (m * (u**3 - 2 * u**2 + u) + n * (u**3 - u**2))
                  for a, b, m, n in zip(p[1:], q[1:], speeds[i], speeds[i + 1])]
    zoom = max(values[0], 1.01)
    return zoom, *(0.5 / zoom + min(max(v, 0.0), 1.0) * (1 - 1 / zoom) for v in values[1:])


def _framed(picture: str, size: tuple[int, int], points: list[list[float]], now: float) -> Image.Image:
    image = _picture(picture, size)
    zoom, cx, cy = view(points, now)
    bw, bh = image.width / zoom, image.height / zoom
    left, top = min(max(cx * image.width - bw / 2, 0), image.width - bw), min(max(cy * image.height - bh / 2, 0), image.height - bh)
    return image.resize(size, Image.BICUBIC, box=(left, top, left + bw, top + bh))  # a fractional box, so slow moves don't shimmer


# ---- planning a whole video ----

def _plain(word: str) -> str:
    return re.sub(r"[^\w.]", "", word.lower()).strip(".")


def _said_at(text: str, frame: dict, words: list[dict]) -> float | None:
    """When the voice says this text's number, or two of its words in a row. None if it never quite does."""
    start, end = frame["start"], frame["start"] + frame["duration"]
    heard = [(w["start"], _plain(w["word"])) for w in words if start - 0.1 <= w["start"] < end]
    wanted = [_plain(w) for w in text.split()]
    number = next((w for w in wanted if w[:1].isdigit()), None)
    if number:
        return next((at for at, w in heard if w == number), None)
    pairs = set(zip(wanted, wanted[1:]))
    return next((at for (at, a), (_, b) in zip(heard, heard[1:]) if (a, b) in pairs), None)


def kind_of(text: str) -> str:
    return "marker" if MARKER.search(text.strip()) else "figure" if FIGURE.match(text.strip()) else "line"


def _texts(run: list[dict], start: float, seconds: float, words: list[dict]) -> list[dict]:
    texts = []
    for frame in run:
        text = frame["spec"].get("caption")
        if not text or frame["spec"].get("clock_start"):  # a shot carried on over more narration already has its text
            continue
        kind = kind_of(text)
        at = _said_at(text, frame, words) if kind != "marker" else None
        begin = (at - 0.2 if at is not None else frame["start"] + 0.25) - start
        begin = max(min(begin, seconds - MIN_TEXT_SECONDS), frame["start"] - start + 0.1, 0.1)
        if texts:
            texts[-1]["end"] = min(texts[-1]["end"], begin - 0.05)
        texts.append({"text": text, "kind": kind, "about": frame["spec"]["focus"] if frame["spec"].get("close") else "center", "start": round(begin, 3), "end": round(min(max(frame["start"] + frame["duration"] - start, begin + MIN_TEXT_SECONDS), seconds), 3)})
    return texts


def choreograph(timeline: list[dict], words: list[dict] | None = None) -> list[dict]:
    """Plan the camera, the joins and the text for the finished timing. Shots of the same picture become one move."""
    if not any(f["mode"] == "shot" for f in timeline):
        return timeline
    runs = []
    for frame in timeline:
        same = runs and frame["mode"] == "shot" == runs[-1][-1]["mode"] and frame["spec"].get("picture") == runs[-1][-1]["spec"].get("picture")
        runs[-1].append(frame) if same else runs.append([frame])
    spots = find_focus(sorted({r[0]["spec"]["picture"] for r in runs if r[0]["spec"].get("picture")}))
    out, before = [], None
    for run in runs:
        if run[0]["mode"] != "shot":
            out, before = out + run, None
            continue
        start, seconds = run[0]["start"], sum(f["duration"] for f in run)
        focus = next((f["spec"]["focus"] for f in reversed(run) if f["spec"].get("close")), "center")
        target = aim(spots.get(run[0]["spec"].get("picture"), []), focus)
        texts = _texts(run, start, seconds, words or [])
        camera = run[0]["spec"].get("camera", "push_in")
        hinge = None
        if len(run) > 1 and seconds > LONG_LOOK and camera not in ("push_in", "pull_out"):
            joins = [f["start"] - start for f in run[1:]]
            hinge = min(max(min(joins, key=lambda j: abs(j - seconds * 0.45)), seconds * 0.3), seconds * 0.6)
        points = path(camera, seconds, target, any(t["kind"] != "marker" for t in texts), hinge)
        said = run[0]["spec"].get("say", "")
        marked = bool(texts) and texts[0]["kind"] == "marker"
        join = 0.0 if before is None or (TURN.match(said) and not marked) else LONG_DISSOLVE if marked else DISSOLVE
        for t in texts:  # beside the subject; but a figure sits on the side it's about, so it never labels the wrong person
            if t["kind"] == "figure" and t["about"] in ("left", "right"):
                t["side"] = t["about"]
                continue
            zoom, cx, _ = view(points, (t["start"] + t["end"]) / 2)
            t["side"] = "right" if (target[0] - cx) * zoom < -0.08 else "left"
        for frame in run:
            plan = {"points": points, "offset": round(frame["start"] - start - frame["spec"].get("clock_start", 0.0), 3), "texts": texts}
            if join and frame is run[0]:
                plan["from"] = {**before, "over": round(min(join, frame["duration"] * 0.6), 3)}
            out.append({**frame, "spec": {**frame["spec"], "plan": plan}})
        before = {"picture": run[0]["spec"].get("picture"), "points": points, "seconds": seconds}
    return out


# ---- the text ----

def _ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def _width(text: str, f, gap: float) -> float:
    return sum(f.getlength(c) + gap for c in text) - gap if text else 0


def _write(d, x: float, y: float, text: str, f, gap: float, fill) -> None:
    for c in text:  # letters set apart, the way film titles are
        d.text((x, y), c, font=f, fill=fill, anchor="ls")
        x += f.getlength(c) + gap


def _rows(text: str, f, gap: float, room: float) -> list[list[str]]:
    rows = [[]]
    for word in text.split():
        if rows[-1] and _width(" ".join([*rows[-1], word]), f, gap) > room:
            rows.append([])
        rows[-1].append(word)
    return rows


def _set(text: str, size: float, spacing: float, room: float, most: int = 2):
    """The text at this size, or smaller until it fits. Wraps rather than ever being cut."""
    while True:
        f, gap = font(FUTURA, round(size)), size * spacing
        rows = _rows(text, f, gap, room)
        if (len(rows) <= most and all(_width(" ".join(r), f, gap) <= room for r in rows)) or size < 16:
            return f, gap, rows, size
        size *= 0.93


def counted(shown: str, share: float) -> str:
    """A figure part of the way up, with the same decimals and commas as the finished one."""
    if share >= 1:
        return shown
    places = len(shown.split(".")[1]) if "." in shown else 0
    value = float(shown.replace(",", "")) * share
    return f"{value:,.{places}f}" if "," in shown else f"{value:.{places}f}"


@lru_cache(maxsize=6)
def text_layer(text: str, kind: str, size: tuple[int, int], side: str, step: int) -> Image.Image:
    """The text `step` video frames after it starts to appear."""
    w, h = size
    now, u = step / 30, min(w, h)
    text = text.upper()
    margin, room = w * 0.065, w * (0.56 if w > h else 0.86)
    bottom = h * (0.875 if w > h else 0.32)  # on a Short, above the word-by-word captions
    ink = Image.new("RGBA", size, (0, 0, 0, 0))
    parts = []  # (words, font, gap, x, baseline, color, when it starts, top)
    if kind == "figure":
        money, number, unit, label = FIGURE.match(text).groups()
        lf, lgap, rows, ls = _set(label, u * 0.056, 0.14, room)
        ns = u * 0.22
        nf, shown = font(FUTURA, round(ns)), money + counted(number, _ease(now / COUNT_SECONDS)) + (unit or "")
        wide = max(_width(money + number + (unit or ""), nf, 0), *(_width(" ".join(r), lf, lgap) for r in rows))
        left = margin if side == "left" else w - margin - wide
        first = bottom - (len(rows) - 1) * ls * 1.35
        parts.append((shown, nf, 0, left - ns * 0.04, first - ls * 1.55, ORANGE, 0.0))
        parts += [(" ".join(r), lf, lgap, left, first + i * ls * 1.35, CREAM, 0.25 + i * WORD_GAP) for i, r in enumerate(rows)]
        top = first - ls * 1.55 - ns * 0.8
    elif kind == "marker":
        f, gap, rows, s = _set(text, u * 0.07, 0.24, room, most=1 if w > h else 2)
        wide = max(_width(" ".join(r), f, gap) for r in rows)
        left = margin if side == "left" else w - margin - wide
        first = bottom - (len(rows) - 1) * s * 1.4
        parts += [(word, f, gap, left + _width(" ".join(r[:n]) + " ", f, gap) + gap if n else left, first + i * s * 1.4, CREAM, 0.2 + WORD_GAP * n) for i, r in enumerate(rows) for n, word in enumerate(r)]
        top = first - s * 1.75
        reach, line = _ease(now / 0.7), ImageDraw.Draw(ink)  # a line runs in from the edge of the screen and stops over the words
        a, b = (0, (left + wide) * reach) if side == "left" else (w - (w - left) * reach, w)
        line.rectangle((a, top, b, top + max(u * 0.004, 1)), fill=(*ORANGE, 255))
        tip, dot = (b if side == "left" else a), u * 0.008
        line.ellipse((tip - dot, top + u * 0.002 - dot, tip + dot, top + u * 0.002 + dot), fill=(*ORANGE, 255))
    else:
        f, gap, rows, s = _set(text, u * 0.092, 0.05, room)
        wide = max(_width(" ".join(r), f, gap) for r in rows)
        left = margin if side == "left" else w - margin - wide
        first, count, total = bottom - (len(rows) - 1) * s * 1.22, 0, len(text.split())
        for i, r in enumerate(rows):
            for n, word in enumerate(r):
                count += 1
                x = left + (_width(" ".join(r[:n]) + " ", f, gap) + gap if n else 0)
                parts.append((word, f, gap, x, first + i * s * 1.22, ORANGE if count == total else CREAM, WORD_GAP * (count - 1)))  # the last word lands, as in the logo
        top = first - s
    for words, f, gap, x, y, color, begins in parts:
        shown = _ease((now - begins) / TEXT_IN)
        if shown > 0:
            _write(ImageDraw.Draw(ink), x, y + (1 - shown) * u * 0.02, words, f, gap, (*color, round(255 * shown)))
    seen = _ease(now / TEXT_IN)
    shade = Image.new("L", size, 0)  # soft dark behind the words, so they read on any picture
    ImageDraw.Draw(shade).rounded_rectangle((left - u * 0.09, top - u * 0.05, left + wide + u * 0.09, bottom + u * 0.08), radius=u * 0.08, fill=round(205 * seen))
    small = (w // 4, h // 4)
    shade = shade.resize(small).filter(ImageFilter.GaussianBlur(u * 0.014)).resize(size, Image.BICUBIC)
    alpha = ink.getchannel("A")
    halo = alpha.resize(small).filter(ImageFilter.GaussianBlur(u * 0.006)).resize(size, Image.BICUBIC).point(lambda p: int(p * 0.5))
    layer = Image.new("RGBA", size, (*NAVY, 0))
    layer.putalpha(shade)
    glow = Image.new("RGBA", size, (*ORANGE, 0))
    glow.putalpha(halo)
    return Image.alpha_composite(Image.alpha_composite(layer, glow), ink)


def _add_text(img: Image.Image, text: dict, now: float) -> None:
    if not text["start"] <= now <= text["end"]:
        return
    since = now - text["start"]
    layer = text_layer(text["text"], text["kind"], img.size, text.get("side", "left"), min(round(since * 30), 60))  # by 2 seconds it has all appeared
    leaving = min((text["end"] - now) / TEXT_OUT, 1.0)
    alpha = layer.getchannel("A")
    img.paste(layer.convert("RGB"), (0, 0), alpha if leaving >= 1 else ImageChops.multiply(alpha, Image.new("L", img.size, round(255 * leaving))))


def shot(size, spec) -> Image.Image:
    picture, size = spec.get("picture"), tuple(size)
    seconds = spec.get("seconds", 5.0)
    plan = spec.get("plan") or {"points": path(spec.get("camera", "push_in"), seconds, aim([], spec.get("focus", "center"))), "offset": 0.0,
                                "texts": [{"text": spec["caption"], "kind": kind_of(spec["caption"]), "start": 0.0, "end": seconds + 1}] if spec.get("caption") else []}
    elapsed = spec["t"] * seconds if spec.get("t") is not None else None
    now = plan["offset"] + (elapsed if elapsed is not None else seconds / 2)
    if not picture or not Path(picture).exists():
        img = _stand_in(size, spec)
    else:
        img = _framed(picture, size, plan["points"], now)
        before = plan.get("from")
        if before and elapsed is not None and elapsed < before["over"] and before["picture"] and Path(before["picture"]).exists():
            share = elapsed / before["over"]
            img = Image.blend(_framed(before["picture"], size, before["points"], before["seconds"] + elapsed), img, share * share * (3 - 2 * share))
    for text in plan["texts"]:
        _add_text(img, text, now)
    return img


visuals.RENDERERS["shot"] = shot
