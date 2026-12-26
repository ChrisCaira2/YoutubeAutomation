"""The sketch look for Game Day Brain (the studio once called AI Slop): a hand-drawn AI picture for every few seconds of narration.

Modeled on youtube.com/@Dogunee97 at the owner's request, 2026-11-09: pencil-and-watercolor
pictures on white, a recurring mascot, numbered title cards that burst in, and word-by-word
captions. Pictures stay still, as on that channel. FLUX.1 schnell draws them on this Mac
for free, in its own Python environment (.venv-image), so it can't upset the narrator's.
The Unknown Variable's 3D animated pictures are drawn the same way, by Z-Image Turbo.
"""
import hashlib
import json
import math
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from ..config import PICTURE, PICTURE_MODEL, ROOT
from . import comfy, visuals, writing
from .visuals import HEAVY, font, wrap

MODEL_DIR = ROOT / "models" / PICTURE.folder
PYTHON = ROOT / ".venv-image" / "bin" / "python"
WORKER = Path(__file__).with_name("picture_worker.py")
# The models work in steps of 16 pixels. Pictures are drawn once at this size and scaled for the preview and the final.
PICTURE_SIZE = {"long": (1344, 768), "short": (768, 1344)} if PICTURE_MODEL == "zimage" else {"long": (1024, 576), "short": (576, 1024)}
STYLE = ("hand-drawn pencil sketch with soft watercolor wash, loose expressive ink lines, warm muted colors, clean plain white background, "
         "lots of white space, simple storybook illustration, all clothing plain and unmarked, no text, no letters, no numbers, no logos")
# The Unknown Variable's look: the template from the owner's visual handoff (2026-12-22), moved to a 3D animated film look at the owner's request (2026-12-23).
CINEMATIC_STYLE = ("Still from a 3D animated feature film, {scene}, {framing} composition, rounded stylized 3D modeling with soft detailed materials and real depth, "
                   "deep blue, warm orange and muted teal palette, dramatic atmospheric lighting, clear focal point, clean forms, no text or logos.")
# Thumbnails are the same 3D look, but close, bright and simple: they're seen 160 pixels wide (workspaces/whatif/thumbnail-rules.md).
THUMBNAIL_STYLE = ("Still from a bright 3D animated feature film, {scene}, wide 16:9 composition seen from close up, rounded stylized 3D modeling with soft detailed materials and real depth, "
                   "3D rendered skin, hair and fabric, very expressive faces with large wide-open eyes, brightly lit subject with a warm rim light, saturated colors, simple uncluttered background, no text or logos.")
FRAMING = {"long": "wide 16:9", "short": "tall vertical 9:16"}
# The model still writes stray letters now and then ("DORMS" on a sweatshirt in the first sample), so the contact sheet gets a look before a render.
# The mascot stands in for the viewer: "you" in the narration. One fixed description keeps him recognizable from picture to picture.
MASCOT = ("a friendly sports fan, a man in his late twenties with short messy brown hair, a round face, big expressive eyes and light stubble, "
          "wearing a plain red hoodie and a backwards plain navy baseball cap")
WHITE = (255, 255, 255)
BLACK = (24, 24, 24)
RED = (224, 49, 43)
YELLOW = (245, 197, 24)
BURST_SECONDS = 1.0  # a numbered title card bursts in over this long
# Balls that sweep across the screen as a new numbered item starts: basketball, baseball, football, soccer ball, tennis ball.
BALLS = [((232, 122, 48), (90, 44, 20)), ((248, 244, 236), (205, 52, 46)), ((150, 82, 44), (250, 246, 238)),
         ((250, 250, 250), (34, 34, 34)), ((214, 230, 70), (250, 250, 240))]


def installed() -> bool:
    """Every part of the model has its weights. The folders alone prove nothing: on 2026-12-22 the weights vanished and the folders stayed."""
    return all(any((MODEL_DIR / part).glob("*.safetensors")) for part in PICTURE.parts)


def available() -> bool:
    """Is the image model installed? Without it, frames show their scene as words until it is."""
    return comfy.available() if PICTURE_MODEL == "sdxl" else PYTHON.exists() and installed()


def cinematic_prompt(scene: str, fmt: str, thumbnail: bool = False) -> str:
    if thumbnail:
        return THUMBNAIL_STYLE.format(scene=scene.strip().rstrip("."))
    return CINEMATIC_STYLE.format(scene=scene.strip().rstrip("."), framing=FRAMING[fmt])


def prompt_for(scene: str, mascot: bool) -> str:
    who = f"The main character is {MASCOT}. " if mascot else ""
    return f"{STYLE}. {who}{scene.strip().rstrip('.')}."


def seed_for(prompt: str) -> int:
    return int(hashlib.sha256(prompt.encode()).hexdigest()[:8], 16)


def picture_path(folder: Path, prompt: str, fmt: str) -> Path:
    w, h = PICTURE_SIZE[fmt]
    return folder / "pictures" / f"{hashlib.sha256((f'{prompt}|{w}x{h}' + ('' if PICTURE_MODEL == 'flux' else f'|{PICTURE_MODEL}')).encode()).hexdigest()[:16]}.png"


def attach_pictures(board: dict, folder: Path, fmt: str) -> dict:
    """Give every picture frame the file its picture will be drawn to. Same scene, same file: re-runs reuse finished pictures."""
    frames = []
    for frame in board["frames"]:
        spec = frame.get("spec", {})
        if frame["mode"] in ("picture", "item", "shot") and spec.get("scene"):
            prompt = cinematic_prompt(spec["scene"], fmt, spec.get("thumbnail", False)) if frame["mode"] == "shot" else prompt_for(spec["scene"], spec.get("mascot", False))
            spec = {**spec, "picture": str(picture_path(folder, prompt, fmt)), "picture_prompt": prompt}
        frames.append({**frame, "spec": spec})
    return {**board, "frames": frames}


def missing(board: dict) -> list[dict]:
    """One drawing job per picture not drawn yet."""
    jobs, seen = [], set()
    for frame in board["frames"]:
        spec = frame.get("spec", {})
        path = spec.get("picture")
        if path and path not in seen and not Path(path).exists():
            seen.add(path)
            jobs.append({"prompt": spec["picture_prompt"], "seed": seed_for(spec["picture_prompt"]), "out": path})
    return jobs


def draw_pictures(board: dict, fmt: str, folder: Path, progress=lambda message: None) -> int:
    """Draw every missing picture, loading the model once. Returns how many were drawn."""
    jobs = missing(board)
    drawn = _draw(jobs, fmt, folder, progress) if jobs else 0
    _remove_writing(board, fmt, folder, progress)
    return drawn


def _remove_writing(board: dict, fmt: str, folder: Path, progress) -> None:
    """What If only: its pictures should never show gibberish writing."""
    prompts = {Path(f["spec"]["picture"]): f["spec"]["picture_prompt"] for f in board["frames"] if f["mode"] == "shot" and f.get("spec", {}).get("picture")}
    if not writing.unchecked(list(prompts)):
        return

    def redraw(pictures: list[Path]) -> dict[Path, Path]:
        tries = {p: p.with_name(f"{p.stem}-again.png") for p in pictures}
        _draw([{"prompt": prompts[p], "seed": seed_for(prompts[p] + "|again"), "out": str(t)} for p, t in tries.items() if not t.exists()], fmt, folder, progress)
        return tries

    try:
        done = writing.clean(list(prompts), redraw)
    except (OSError, subprocess.SubprocessError) as exc:  # the pictures are still good, so say so and carry on
        progress(f"Couldn't check the pictures for gibberish writing ({type(exc).__name__}). Look for it before approving.")
        return
    if done["painted"] or done["redrawn"]:
        progress(f"Removed gibberish writing: {done['painted']} pictures touched up, {done['redrawn']} drawn again")
    if done["trimmed"]:
        progress(f"Trimmed black bars off {done['trimmed']} pictures")
    if done["left"]:
        progress(f"{len(done['left'])} pictures still show large writing. Look for it before approving.")


def _draw(jobs: list[dict], fmt: str, folder: Path, progress) -> int:
    if not jobs:
        return 0
    if not available():
        raise RuntimeError("The image model isn't installed: the pictures can't be drawn yet.")
    listing = folder / "pictures" / "jobs.json"
    listing.parent.mkdir(parents=True, exist_ok=True)
    if PICTURE_MODEL == "sdxl":
        def drew(number: int, seconds: float) -> None:
            _record(folder, jobs[number - 1], *comfy.SIZE[fmt], round(seconds, 1), comfy.NAME)
            progress(f"Drew picture {number} of {len(jobs)}")
        return comfy.draw(jobs, fmt, drew)
    w, h = PICTURE_SIZE[fmt]
    listing.write_text(json.dumps([{**j, "width": w, "height": h} for j in jobs]))
    # Low priority, so the Mac stays responsive while it draws. The worker keeps its own memory down (about 11 GB at peak with FLUX).
    worker = subprocess.Popen(["nice", "-n", "10", str(PYTHON), "-I", str(WORKER), PICTURE_MODEL, str(MODEL_DIR), str(listing)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    drawn = 0
    for line in worker.stdout:
        match = re.match(r"done (\d+) of (\d+)(?: in ([\d.]+)s)?", line)
        if match:
            drawn = int(match.group(1))
            _record(folder, jobs[drawn - 1], w, h, match.group(3))
            progress(f"Drew picture {drawn} of {match.group(2)}")
    errors = worker.stderr.read()
    if worker.wait():
        raise RuntimeError(f"The picture worker stopped after {drawn} of {len(jobs)} pictures: {errors.strip()[-600:]}")
    return drawn


def _record(folder: Path, job: dict, width: int, height: int, seconds: str | float | None, model: str = PICTURE.name) -> None:
    """One line per picture drawn: enough to draw the same one again."""
    line = {"model": model, "seed": job["seed"], "prompt": job["prompt"], "size": f"{width}x{height}", "file": job["out"], "seconds": float(seconds or 0)}
    with open(folder / "pictures" / "record.jsonl", "a") as f:
        f.write(json.dumps(line) + "\n")


def _cover(picture: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Fill the frame, trimming the edges rather than squashing the drawing."""
    w, h = size
    scale = max(w / picture.width, h / picture.height)
    fitted = picture.resize((math.ceil(picture.width * scale), math.ceil(picture.height * scale)), Image.LANCZOS)
    x, y = (fitted.width - w) // 2, (fitted.height - h) // 2
    return fitted.crop((x, y, x + w, y + h))


def _stand_in(size: tuple[int, int], spec: dict) -> Image.Image:
    """Until the picture is drawn: the scene in words, so a storyboard can still be reviewed."""
    w, h = size
    img = Image.new("RGB", size, (246, 244, 238))
    d = ImageDraw.Draw(img)
    d.rectangle((w * 0.04, h * 0.06, w * 0.96, h * 0.94), outline=(200, 196, 186), width=max(w // 400, 2))
    s = int(min(w, h) * 0.05)
    rows = wrap(d, f"Picture to draw: {spec.get('scene', '')}", HEAVY, s, int(w * 0.8))
    y = h / 2 - len(rows) * s * 0.6
    for row in rows:
        d.text((w / 2, y), row, font=font(HEAVY, s), fill=(150, 146, 138), anchor="mt")
        y += s * 1.2
    return img


def _picture(size: tuple[int, int], spec: dict) -> Image.Image:
    path = spec.get("picture")
    if path and Path(path).exists():
        return _cover(Image.open(path).convert("RGB"), size)
    return _stand_in(size, spec)


def _headline(img: Image.Image, text: str, share: float, top: float) -> None:
    """Black capitals across the top, on a white haze so they read over any drawing."""
    w, h = img.size
    d = ImageDraw.Draw(img)
    s = int(min(w, h) * share)
    rows = wrap(d, text.upper(), HEAVY, s, int(w * 0.86))
    while len(rows) > 2 and s > 20:  # never cut: shrink until the whole line fits in two rows
        s = int(s * 0.9)
        rows = wrap(d, text.upper(), HEAVY, s, int(w * 0.86))
    f = font(HEAVY, s)
    y = h * top
    for row in rows:
        d.text((w / 2, y), row, font=f, fill=BLACK, anchor="mt", stroke_width=max(s // 9, 3), stroke_fill=WHITE)
        y += s * 1.08


def _badge(img: Image.Image) -> None:
    """The channel's corner mark: a small sketched ball, like the mascot badge on the model channel."""
    w, h = img.size
    r = int(min(w, h) * 0.035)
    cx, cy = w - r * 2, r * 2
    d = ImageDraw.Draw(img)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=BALLS[0][0], outline=BLACK, width=max(r // 8, 2))
    d.line((cx - r, cy, cx + r, cy), fill=BLACK, width=max(r // 10, 1))
    d.arc((cx - r * 1.6, cy - r, cx - r * 0.2, cy + r), -60, 60, fill=BLACK, width=max(r // 10, 1))
    d.arc((cx + r * 0.2, cy - r, cx + r * 1.6, cy + r), 120, 240, fill=BLACK, width=max(r // 10, 1))


def picture(size, spec) -> Image.Image:
    img = _picture(size, spec)
    if spec.get("caption"):
        _headline(img, spec["caption"], 0.075, 0.06)
    _badge(img)
    return img


def _balls(size: tuple[int, int], cover: float) -> list[tuple]:
    """Where the burst's balls sit, the same every frame, so they grow and shrink in place."""
    w, h = size
    rng = random.Random(7)
    unit = min(w, h)
    out = []
    for _ in range(46):
        x, y = rng.uniform(-0.05, 1.05) * w, rng.uniform(-0.05, 1.05) * h
        r = unit * rng.uniform(0.12, 0.24) * cover
        out.append((x, y, r, BALLS[rng.randrange(len(BALLS))], rng.uniform(0, math.pi)))
    return out


def _ball(d, x: float, y: float, r: float, colors: tuple, turn: float) -> None:
    if r < 2:
        return
    body, seam = colors
    d.ellipse((x - r, y - r, x + r, y + r), fill=body, outline=BLACK, width=max(int(r * 0.06), 2))
    dx, dy = math.cos(turn) * r, math.sin(turn) * r
    d.line((x - dx * 0.95, y - dy * 0.95, x + dx * 0.95, y + dy * 0.95), fill=seam, width=max(int(r * 0.07), 2))
    d.arc((x - r * 0.7, y - r * 0.7, x + r * 0.7, y + r * 0.7), math.degrees(turn) + 20, math.degrees(turn) + 160, fill=seam, width=max(int(r * 0.06), 2))


def item(size, spec) -> Image.Image:
    """A numbered item's title card: "4. You remember the losses longer", bursting in behind a sweep of balls."""
    img = _picture(size, spec)
    _headline(img, spec.get("headline", ""), 0.085, 0.05)
    _badge(img)
    t = spec.get("t")
    if t is None or t >= 1:
        return img
    cover = math.sin(math.pi * min(max(t, 0.0), 1.0))  # in, fully covering at the middle, then out
    if t < 0.5:  # the old picture is under the balls until they cover it; the card is revealed as they clear
        img = Image.new("RGB", size, WHITE)
    d = ImageDraw.Draw(img)
    for x, y, r, colors, turn in _balls(size, cover):
        _ball(d, x, y, r, colors, turn)
    return img


visuals.RENDERERS.update({"picture": picture, "item": item})
