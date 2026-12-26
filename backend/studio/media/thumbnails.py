"""YouTube thumbnails, drawn with code: the Professor, one big number, a faceless silhouette.

No athlete photos, faces or logos: the channel's rule. Everything has to read on a phone,
where a thumbnail is about 160 px wide, so text is short and very large.
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageStat

from .visuals import HEAVY, _draw_professor, font

SIZE = (1280, 720)
MAX_WORDS = 4
NAVY_TOP, NAVY_BOTTOM = (20, 30, 54), (6, 9, 16)
AMBER, CREAM, TEAL, RED = (255, 196, 40), (250, 247, 240), (76, 201, 240), (232, 72, 60)
INK = (8, 11, 18)


def short(text: str | None, limit: int = MAX_WORDS) -> str:
    """Thumbnail text never runs past four words (five in the sketch look), whatever was asked for."""
    return " ".join((text or "").split()[:limit]).upper()


def _backdrop(spec: dict, glow_x: float, glow=(70, 92, 150)) -> Image.Image:
    w, h = SIZE
    colors = spec.get("thumb") or {}
    top, bottom = tuple(colors.get("top", NAVY_TOP)), tuple(colors.get("bottom", NAVY_BOTTOM))
    img = Image.new("RGB", SIZE)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line((0, y, w, y), fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    if colors:  # the glow takes the team's color, not the channel's blue
        glow = tuple(int(c + (255 - c) * 0.22) for c in top)
    light = Image.new("RGB", SIZE, (0, 0, 0))
    ImageDraw.Draw(light).ellipse((glow_x - 430, 40, glow_x + 430, 900), fill=glow)
    light = light.filter(ImageFilter.GaussianBlur(120))
    return Image.blend(img, Image.composite(light, img, light.convert("L").point(lambda p: min(255, p * 3))), 0.85)


def _pop(spec: dict, part: str = "big") -> tuple:
    return tuple((spec.get("thumb") or {}).get(part, AMBER))


def _pop_small(spec: dict) -> tuple:
    return tuple((spec.get("thumb") or {}).get("small", CREAM))


def _ink(spec: dict) -> tuple:
    return tuple((spec.get("thumb") or {}).get("strip_ink", INK))


def _big(d, text: str, box: tuple[int, int, int, int], color, start: int = 400) -> None:
    """The largest single line that fits the box, with a hard shadow so it holds up small."""
    x0, y0, x1, y1 = box
    size = start
    while size > 40:
        left, top, right, bottom = d.textbbox((0, 0), text, font=font(HEAVY, size))
        if right - left <= x1 - x0 and bottom - top <= y1 - y0:
            break
        size -= 6
    f = font(HEAVY, size)
    left, top, right, bottom = d.textbbox((0, 0), text, font=f)
    x, y = x0 - left, y0 + (y1 - y0 - (bottom - top)) / 2 - top
    d.text((x + 8, y + 10), text, font=f, fill=INK)
    d.text((x, y), text, font=f, fill=color)


def _lines(text: str) -> list[list[str]]:
    """One line, or two split as evenly as the words allow."""
    words = text.split()
    if len(words) < 2:
        return [words]
    even = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return [[words], [words[:even], words[even:]]]


def _strip(d, text: str, box: tuple[int, int, int, int], fill=AMBER, ink=INK) -> None:
    """Short text on a solid bar: the highest-contrast thing a thumbnail can show."""
    if not text:
        return
    x0, y0, x1, y1 = box
    width, height = x1 - x0 - 44, y1 - y0 - 28
    best, best_size = [text], 40
    for option in _lines(text):
        lines = [" ".join(line) for line in option]
        size = height // len(lines)
        while size > best_size:
            f = font(HEAVY, size)
            if max(d.textlength(line, font=f) for line in lines) <= width:
                best, best_size = lines, size
                break
            size -= 4
    f = font(HEAVY, best_size)
    d.rounded_rectangle(box, radius=14, fill=fill)
    step = (y1 - y0) / len(best)
    for i, line in enumerate(best):
        d.text((x0 + 22, y0 + step * (i + 0.5)), line, font=f, fill=ink, anchor="lm")


def _limb(d, a: tuple[float, float], b: tuple[float, float], width: float) -> None:
    d.line((*a, *b), fill=255, width=int(width))
    for x, y in (a, b):
        d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=255)


def _silhouette(img: Image.Image, cx: float, base: float, s: float) -> None:
    """A faceless, logo-free player seen from behind, one arm raised, lit from behind."""
    layer = Image.new("L", (SIZE[0] * 2, SIZE[1] * 2), 0)  # drawn large, then shrunk for clean edges
    d = ImageDraw.Draw(layer)
    cx, base, s = cx * 2, base * 2, s * 2
    at = lambda x, y: (cx + x * s, base - y * s)  # noqa: E731
    d.ellipse((*at(-50, 640), *at(50, 530)), fill=255)  # head
    _limb(d, at(0, 540), at(0, 480), 44 * s)  # neck
    d.polygon([at(-104, 476), at(104, 476), at(72, 230), at(-72, 230)], fill=255)  # back
    _limb(d, at(-84, 462), at(84, 462), 56 * s)  # shoulders
    _limb(d, at(92, 462), at(150, 590), 58 * s)  # raised arm
    _limb(d, at(150, 590), at(168, 720), 48 * s)
    _limb(d, at(-92, 462), at(-134, 330), 56 * s)  # lowered arm
    _limb(d, at(-134, 330), at(-146, 210), 46 * s)
    d.polygon([at(-76, 240), at(76, 240), at(92, 120), at(-92, 120)], fill=255)  # shorts
    _limb(d, at(-50, 130), at(-58, -60), 58 * s)  # legs
    _limb(d, at(50, 130), at(58, -60), 58 * s)
    layer = layer.resize(SIZE, Image.LANCZOS)
    rim = layer.filter(ImageFilter.GaussianBlur(9)).point(lambda p: min(255, p * 2))
    img.paste((170, 196, 245), (0, 0), rim)
    img.paste(INK, (0, 0), layer)


def number(spec: dict) -> Image.Image:
    """One huge number, the Professor beside it."""
    img = _backdrop(spec, 980)
    d = ImageDraw.Draw(img)
    _draw_professor(d, 1010, 760, 1.12)
    _big(d, spec["big"], (36, 60, 800, 470), _pop(spec))
    _strip(d, short(spec.get("headline")), (40, 500, 800, 680), _pop(spec, "strip"), _ink(spec))
    return img


def versus(spec: dict) -> Image.Image:
    """Two numbers side by side: what you'd expect against what happened."""
    img = _backdrop(spec, 640, (58, 72, 120))
    d = ImageDraw.Draw(img)
    _big(d, spec.get("small") or "", (36, 110, 560, 400), _pop_small(spec))
    _big(d, spec["big"], (660, 60, 1244, 430), _pop(spec))
    d.polygon([(574, 205), (574, 305), (650, 255)], fill=RED)
    _strip(d, short(spec.get("headline")), (40, 500, 1240, 680), _pop(spec, "strip"), _ink(spec))
    return img


def silhouette(spec: dict) -> Image.Image:
    """The faceless player and one number: the moment, without anyone's likeness."""
    img = _backdrop(spec, 960, (110, 96, 150))
    _silhouette(img, 975, 700, 0.9)
    d = ImageDraw.Draw(img)
    _big(d, spec["big"], (36, 50, 690, 450), _pop(spec))
    _strip(d, short(spec.get("headline")), (40, 490, 760, 680), CREAM, _ink(spec))
    return img


def _arrow(d, start: tuple[float, float], end: tuple[float, float], width: int, color) -> None:
    """A thick hand-drawn-style arrow, bowed a little, pointing at the picture."""
    (x0, y0), (x1, y1) = start, end
    mx, my = (x0 + x1) / 2, min(y0, y1) - 60
    points = [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * mx + t ** 2 * x1, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * my + t ** 2 * y1) for t in [i / 24 for i in range(25)]]
    d.line(points, fill=color, width=width, joint="curve")
    (ax, ay), (bx, by) = points[-3], points[-1]
    length = max(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5, 1)
    ux, uy = (bx - ax) / length, (by - ay) / length
    head = width * 2.6
    d.polygon([(bx + ux * head * 0.4, by + uy * head * 0.4), (bx - ux * head - uy * head * 0.8, by - uy * head + ux * head * 0.8),
               (bx - ux * head + uy * head * 0.8, by - uy * head - ux * head * 0.8)], fill=color)


def sketch(spec: dict) -> Image.Image:
    """The model channel's layout: black capitals on white, one word in a red box, a red arrow to the drawing."""
    from .sketch import _cover  # the sketch look's module also registers its slide layouts; only loaded for sketch thumbnails

    w, h = SIZE
    img = Image.new("RGB", SIZE, (255, 255, 255))
    picture = spec.get("picture")
    if picture and Path(picture).exists():
        img.paste(_cover(Image.open(picture).convert("RGB"), (int(w * 0.62), h)), (int(w * 0.38), 0))
    d = ImageDraw.Draw(img)
    words = (spec.get("headline") or "").upper().split()[:5]
    boxed = (spec.get("big") or "").upper().strip()
    if boxed not in words and words:  # the red box always lands on a word that's really there
        boxed = words[-1]
    rows, row = [], []
    for word in words:  # at most two words a line, so each line can be huge
        row.append(word)
        if len(row) == 2 or word == boxed:
            rows.append(row)
            row = []
    rows += [row] if row else []
    size = 150
    while size > 50 and any(d.textlength(" ".join(r), font=font(HEAVY, size)) > w * 0.52 for r in rows) or size * 1.18 * len(rows) > h * 0.8:
        size -= 6
    f = font(HEAVY, size)
    y = (h - size * 1.18 * len(rows)) / 2
    for r in rows:
        x = 40
        for word in r:
            width = d.textlength(word, font=f)
            if word == boxed:
                d.rectangle((x - 12, y - 4, x + width + 12, y + size * 1.1), fill=RED)
                d.text((x, y), word, font=f, fill=(255, 255, 255))
            else:
                d.text((x, y), word, font=f, fill=INK, stroke_width=6, stroke_fill=(255, 255, 255))
            x += width + d.textlength(" ", font=f)
        y += size * 1.18
    _arrow(d, (w * 0.30, h * 0.86), (w * 0.55, h * 0.62), 22, RED)
    return img


def accented(words: list[str], big: str) -> set[int]:
    """Which words go orange: the whole key phrase ("4 AM"), whatever punctuation follows it. The last word if it isn't there."""
    bare = lambda text: [w.strip(".,!?:;\"'").upper() for w in text.split()]  # noqa: E731
    said, wanted = bare(" ".join(words)), bare(big)
    start = next((i for i in range(len(said)) if wanted and said[i:i + len(wanted)] == wanted), None)
    return {len(words) - 1} if start is None else set(range(start, start + len(wanted)))


MIN_BRIGHTNESS = 95  # the middle what-if hit measures 102 out of 255; our first set was 46 to 59 (2026-12-24)
ORANGE = (255, 150, 58)
CLEAR = 0.003  # the share of outlines the top strip can hold and still count as empty wall or sky


def brightness(img: Image.Image) -> float:
    return ImageStat.Stat(img.convert("L").resize((160, 90))).mean[0]


def lift(img: Image.Image) -> Image.Image:
    """Brighten a picture that's darker than the hits. The shadows open up, the highlights don't burn out."""
    gamma = 1.0
    out = img
    while brightness(out) < MIN_BRIGHTNESS and gamma > 0.5:
        gamma -= 0.05
        out = img.point([int(255 * (i / 255) ** gamma + 0.5) for i in range(256)] * 3)
    return out if out is img else ImageEnhance.Color(out).enhance(1.15)  # opening the shadows washes color out a little


def _tags(img: Image.Image, labels: list[str]) -> None:
    """One tag per person, evenly spaced, all the same size: over their heads, or along the bottom when the heads reach the top."""
    w, h = SIZE
    d = ImageDraw.Draw(img)
    room = w / len(labels)
    size = 130
    while size > 50 and max(d.textlength(t, font=font(HEAVY, size)) for t in labels) > room - 90:
        size -= 4
    f = font(HEAVY, size)
    tall = size * 1.2
    r, g, b = img.filter(ImageFilter.GaussianBlur(2)).filter(ImageFilter.FIND_EDGES).crop((4, 4, w - 4, int(26 + tall))).split()
    edges = ImageChops.lighter(ImageChops.lighter(r, g), b)  # by color too: a face can be as light as the wall behind it
    busy = sum(edges.histogram()[12:]) / (edges.width * edges.height)  # the share of the strip where something has an outline
    y = 26 if busy < CLEAR else h - 26 - tall
    for i, text in enumerate(labels):
        x, half = room * (i + 0.5), d.textlength(text, font=f) / 2 + 26
        last = i == len(labels) - 1
        d.rounded_rectangle((x - half, y, x + half, y + tall), radius=18, fill=ORANGE if last else NAVY_BOTTOM, outline=CREAM, width=6)
        d.text((x, y + tall / 2), text, font=f, fill=NAVY_BOTTOM if last else CREAM, anchor="mm")


def _clearest(img: Image.Image, width: float, height: float) -> float:
    """Where along the top the words cover the least: they slide off a face or hair onto the plain part, and stay centered when it makes no difference."""
    w, _ = SIZE
    edges = img.convert("L").filter(ImageFilter.GaussianBlur(2)).filter(ImageFilter.FIND_EDGES)
    middle, room = (w - width) / 2, 36  # keep a little air around the words
    spots = [x for x in range(40, max(int(w - width - 40), 40) + 1, 20)] + [middle]
    cost = lambda x: ImageStat.Stat(edges.crop((int(max(x - room, 4)), 4, int(min(x + width + room, w - 4)), int(height + room)))).mean[0] + abs(x - middle) / w  # noqa: E731
    return min(spots, key=cost)


def cinematic(spec: dict) -> Image.Image:
    """The Unknown Variable's layout: one bright picture, and a few huge outlined words at the top or one side, or a tag over each person."""
    from .sketch import _cover

    w, h = SIZE
    picture = spec.get("picture")
    img = lift(_cover(Image.open(picture).convert("RGB"), SIZE)) if picture and Path(picture).exists() else _backdrop({}, 980)
    d = ImageDraw.Draw(img)
    labels = [short(t, 3) for t in spec.get("labels") or [] if t.strip()][:3]
    if len(labels) > 1:
        _tags(img, labels)
        return img
    words = short(spec.get("headline")).split()
    if not words:
        return img
    lit = accented(words, spec.get("big") or "")
    place = spec.get("place") if spec.get("place") in ("top", "left", "right") else "left"
    rows = [words] if place == "top" else min(_lines(" ".join(words)), key=lambda option: max(len(" ".join(r)) for r in option))
    wide, tall = (0.92, 0.30) if place == "top" else (0.46, 0.8)
    size = 250
    while size > 60 and (max(d.textlength(" ".join(r), font=font(HEAVY, size)) for r in rows) > w * wide or size * 1.08 * len(rows) > h * tall):
        size -= 6
    f = font(HEAVY, size)
    y = 4 if place == "top" else (h - size * 1.08 * len(rows)) / 2
    count = 0
    for row in rows:
        across = d.textlength(" ".join(row), font=f)
        x = {"top": _clearest(img, across, size * 1.15) if place == "top" else 0, "left": 40, "right": w - 40 - across}[place]
        for word in row:
            d.text((x, y), word, font=f, fill=ORANGE if count in lit else CREAM, stroke_width=max(size // 13, 8), stroke_fill=NAVY_BOTTOM)
            x += d.textlength(word + " ", font=f)
            count += 1
        y += size * 1.08
    return img


LAYOUTS = {"number": number, "versus": versus, "silhouette": silhouette, "sketch": sketch, "cinematic": cinematic}


def draw(spec: dict, out: Path) -> Path:
    """spec: layout, big (the number), headline (up to four words), small (the other number, for versus)."""
    LAYOUTS[spec["layout"]](spec).save(out, optimize=True)
    return out


def phone_check(paths: list[Path], out: Path, width: int = 160) -> Path:
    """Every thumbnail full size and at phone size, to look at before trusting one."""
    w, h = SIZE
    shown = 480
    tall = int(shown * h / w)
    small = int(width * h / w)
    sheet = Image.new("RGB", ((shown + width + 36) * 1 + 12, (tall + 12) * len(paths) + 12), (30, 30, 34))
    for i, path in enumerate(paths):
        img = Image.open(path).convert("RGB")
        y = 12 + i * (tall + 12)
        sheet.paste(img.resize((shown, tall), Image.LANCZOS), (12, y))
        sheet.paste(img.resize((width, small), Image.LANCZOS), (shown + 24, y))
    sheet.save(out, optimize=True)
    return out
