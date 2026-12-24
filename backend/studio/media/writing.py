"""Cleans up What If's pictures: gibberish writing ("FURCASIS" on an office wall), black movie bars and white page borders.

macOS reads each new picture for free. Small writing is painted out, letter strokes only, so the wall behind it
survives. A picture with large writing is drawn again, since painting out a big area leaves a smear.
"""
import hashlib
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

from ..config import ROOT

SOURCE = Path(__file__).with_name("find_text.swift")
SMALL = 0.015  # one piece of writing up to this share of the picture is painted out
SURE = 0.5  # the reader's own confidence. Below it, a large find is more likely texture than letters
CHECKED = "checked.json"  # pictures already read, so a re-render doesn't read them again


def tool(source: Path = SOURCE) -> Path:
    """A small macOS vision tool, compiled the first time it's needed."""
    code = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
    path = ROOT / "data" / "tools" / f"{source.stem}-{code}"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        subprocess.run(["swiftc", "-O", str(source), "-o", str(part)], check=True, capture_output=True, timeout=180)
        part.replace(path)
    return path


def find(pictures: list[Path]) -> dict[Path, list[dict]]:
    """The writing in each picture. A picture that couldn't be read is left out."""
    if not pictures:
        return {}
    out = subprocess.run([str(tool()), *map(str, pictures)], check=True, capture_output=True, text=True, timeout=60 + 5 * len(pictures)).stdout
    read = [json.loads(line) for line in out.splitlines()]
    return {Path(r["file"]): [f for f in r["found"] if sum(c.isalnum() for c in f["text"]) >= 2] for r in read if "found" in r}


def _area(found: dict) -> float:
    return found["box"][2] * found["box"][3]


def large(found: list[dict]) -> list[dict]:
    """Writing too big to paint out."""
    return [f for f in found if _area(f) > SMALL and f["confidence"] >= SURE]


def paint_out(picture: Path, found: list[dict]) -> int:
    """Fill in the strokes of every small piece of writing from what surrounds them. Returns how many were painted out."""
    small = [f for f in found if _area(f) <= SMALL]
    if not small:
        return 0
    img = cv2.imread(str(picture))
    h, w = img.shape[:2]
    gray, mask = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), np.zeros((h, w), np.uint8)
    for f in small:
        x, y, bw, bh = f["box"]
        left, top, right, bottom = max(int(x * w) - 5, 0), max(int(y * h) - 5, 0), min(int((x + bw) * w) + 5, w), min(int((y + bh) * h) + 5, h)
        area = gray[top:bottom, left:right]
        strokes = (cv2.absdiff(area, cv2.medianBlur(area, 31)) > 9).astype(np.uint8) * 255
        mask[top:bottom, left:right] |= cv2.dilate(strokes, np.ones((5, 5), np.uint8))
    part = picture.with_suffix(".part.png")
    cv2.imwrite(str(part), cv2.inpaint(img, mask, 5, cv2.INPAINT_TELEA))
    part.replace(picture)
    return len(small)


def trim_bars(picture: Path) -> bool:
    """Cut off the black movie bars FLUX sometimes paints along the top and bottom, and fill the frame with the rest."""
    img = cv2.imread(str(picture))
    h, w = img.shape[:2]
    rows = img.max(axis=(1, 2)) < 14  # a bar is black all the way across
    top = int(np.argmin(rows))
    bottom = int(np.argmin(rows[::-1]))
    if rows.all() or max(top, bottom) > h * 0.2:
        return False
    if min(top, bottom) < h * 0.02 or abs(top - bottom) > h * 0.03:  # not a matching pair: a night sky fades in, a bar stops dead
        light = img.mean(axis=(1, 2))
        top, bottom = (n if n >= h * 0.02 and row[n + 5] - row[n - 3] > 12 else 0 for n, row in ((top, light), (bottom, light[::-1])))
        if not top and not bottom:
            return False
    top, bottom = top and top + 3, bottom and bottom + 3  # past the soft edge
    kept = img[top:h - bottom]
    side = round((w - w * kept.shape[0] / h) / 2)
    part = picture.with_suffix(".part.png")
    cv2.imwrite(str(part), cv2.resize(kept[:, side:w - side], (w, h), interpolation=cv2.INTER_LANCZOS4))
    part.replace(picture)
    return True


def framed(picture: Path) -> bool:
    """Drawn small on a white page, with blank paper along the top and bottom edges (Z-Image, 2026-12-23). It needs drawing again."""
    img = cv2.imread(str(picture))
    strip = max(img.shape[0] // 50, 1)
    return bool(min(np.percentile(edge, 2) for edge in (img[:strip], img[-strip:])) > 240)


def unchecked(pictures: list[Path]) -> list[Path]:
    return [p for p in dict.fromkeys(pictures) if p.exists() and p.name not in _checked(p.parent)]


def _checked(folder: Path) -> list[str]:
    path = folder / CHECKED
    return json.loads(path.read_text()) if path.exists() else []


def clean(pictures: list[Path], redraw) -> dict:
    """Clean every picture not checked before. `redraw(pictures)` draws a second try of each and returns {picture: try}."""
    todo = unchecked(pictures)
    found = find(todo)

    def flaws(picture: Path, seen: list[dict]) -> tuple[bool, float]:
        return framed(picture), sum(map(_area, large(seen)))

    again = [p for p in todo if any(flaws(p, found.get(p, [])))]
    tries = redraw(again) if again else {}
    second, swapped = find(list(tries.values())), 0
    for picture, attempt in tries.items():
        if attempt in second and flaws(attempt, second[attempt]) < flaws(picture, found.get(picture, [])):
            attempt.replace(picture)
            found[picture], swapped = second[attempt], swapped + 1
        else:
            attempt.unlink(missing_ok=True)
    painted = sum(bool(paint_out(p, found[p])) for p in todo if p in found)
    trimmed = sum(trim_bars(p) for p in todo if p in found)
    for folder in {p.parent for p in found}:
        (folder / CHECKED).write_text(json.dumps(sorted({*_checked(folder), *(p.name for p in found if p.parent == folder)})))
    return {"painted": painted, "trimmed": trimmed, "redrawn": swapped, "left": [p.name for p in found if large(found[p])]}
