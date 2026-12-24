"""The channel's slide system, built to broadcast and presentation conventions.

- One idea per slide; the headline states the point (assertion-evidence).
- Slides complement the narration instead of repeating it.
- A fixed grid inside title-safe margins, two typefaces, one accent color.
- Charts start at zero and label values directly; no gridlines or legends.
- Stats carry their source, and our own math is labeled as ours.
- A running score bug, like a TV broadcast, and chapter cards to reset attention.
- Every layout can build on screen: spec["t"] runs 0 to 1, and with no "t" the slide is finished.
"""
import math
import re

from PIL import Image, ImageDraw, ImageOps

from . import themes, visuals
from .visuals import BODY, HEAVY, font

INK = (13, 18, 27)
PANEL = (27, 35, 48)
CREAM = (244, 241, 234)
AMBER = (255, 176, 32)
TEAL = (76, 201, 240)
MUTED = (160, 170, 184)
TRACK = (44, 54, 70)
BRAND = "THE ATHLETICS ARCHIVE"
EMPHASIS = AMBER
ON_ACCENT = INK
BAND = None
CARTOON = False
OUTLINE = (22, 24, 32)
TEXTURE = "plain"
GRAIN = TRACK
SIDE = "right"
CORNER = 1.0
STANDARD = {"INK": INK, "PANEL": PANEL, "CREAM": CREAM, "AMBER": AMBER, "TEAL": TEAL, "MUTED": MUTED, "TRACK": TRACK, "EMPHASIS": EMPHASIS,
            "TEXTURE": TEXTURE, "GRAIN": GRAIN, "SIDE": SIDE, "CORNER": CORNER, "HEAVY": HEAVY, "ON_ACCENT": ON_ACCENT, "BAND": BAND, "CARTOON": CARTOON}


FEATURE_LAYOUTS = {"statement", "big_stat", "quote"}  # the big words go on the team's other color


def _use(theme: dict | None, feature: bool = False) -> None:
    """Switch the colors and format every layout reads. Slides are drawn one at a time by the one Studio agent."""
    values = dict(STANDARD)
    if theme and feature and theme.get("feature"):
        theme = {**theme, **theme["feature"]}
    if theme:
        values.update({
            "INK": tuple(theme["ink"]), "PANEL": tuple(theme["panel"]), "CREAM": tuple(theme["text"]), "AMBER": tuple(theme["accent"]),
            "TEAL": tuple(theme["second"]), "MUTED": tuple(theme["muted"]), "TRACK": tuple(theme["track"]), "EMPHASIS": tuple(theme["emphasis"]),
            "TEXTURE": theme["texture"], "GRAIN": tuple(theme["line"]), "SIDE": theme["side"], "CORNER": theme["corner"], "HEAVY": themes.FONTS[theme["font"]],
            "ON_ACCENT": tuple(theme.get("on_accent", theme["ink"])), "BAND": tuple(theme["band"]) if theme.get("band") else None,
            "CARTOON": theme.get("style") == "cartoon",
        })
    globals().update(values)


def _themed(layout):
    feature = layout.__name__ in FEATURE_LAYOUTS

    def draw(size, spec):
        _use(spec.get("theme"), feature)
        try:
            return layout(size, spec)
        finally:
            _use(None)
    return draw


def _texture(d, g: dict) -> None:
    w, h, u = g["w"], g["h"], g["u"]
    width = max(int(2 * u), 1)
    if BAND:  # the team's color down the side of every slide
        d.rectangle((0, 0, int(w * 0.018), h), fill=BAND)
    if TEXTURE == "pinstripes":
        for x in range(0, w, max(int(46 * u), 8)):
            d.line((x, 0, x, h), fill=GRAIN, width=width)
    elif TEXTURE == "grid":
        step = max(int(72 * u), 10)
        for x in range(0, w, step):
            d.line((x, 0, x, h), fill=GRAIN, width=width)
        for y in range(0, h, step):
            d.line((0, y, w, y), fill=GRAIN, width=width)
    elif TEXTURE == "diagonal":
        step = max(int(64 * u), 10)
        for x in range(-h, w, step):
            d.line((x, 0, x + h, h), fill=GRAIN, width=width)


def grid(size: tuple[int, int]) -> dict:
    w, h = size
    u = min(w, h) / 1080
    vertical = h > w
    return {
        "w": w, "h": h, "u": u, "vertical": vertical,
        "x0": int(w * (0.08 if vertical else 0.07)),
        "x1": int(w * (0.92 if vertical else 0.93)),
        "y0": int(h * (0.14 if vertical else 0.12)),
        # On Shorts, captions and the app's buttons own the lower third.
        "y1": int(h * (0.64 if vertical else 0.86)),
        "foot": int(h * (0.655 if vertical else 0.905)),
    }


def at(spec: dict, start: float = 0.0, end: float = 1.0) -> float:
    """How far one part of a slide has built, 0 to 1, easing to a stop. A still is always finished."""
    t = spec.get("t")
    if t is None:
        return 1.0
    p = min(max((t - start) / (end - start), 0.0), 1.0)
    return 1 - (1 - p) ** 3


def part(spec: dict, k: int, n: int, spread: float = 0.6) -> float:
    """The k-th of n things: they start one after another and overlap a little."""
    start = k * spread / max(n - 1, 1) if n > 1 else 0.0
    return at(spec, start, start + 1 - spread if n > 1 else 1.0)


NUMERIC = re.compile(r"^(\D*?)(\d[\d,]*(?:\.\d+)?)(\D*)$")


def counted(text: str, p: float) -> str:
    """A number partway through counting up. Years and text like "28 of 32" just stay as they are."""
    match = NUMERIC.match(text)
    if p >= 1 or not match or (not match.group(1) and not match.group(3) and re.fullmatch(r"(18|19|20)\d\d", match.group(2))):
        return text
    number = match.group(2).replace(",", "")
    places = len(number.split(".")[1]) if "." in number else 0
    grouping = "," if "," in match.group(2) else ""
    return f"{match.group(1)}{float(number) * p:{grouping}.{places}f}{match.group(3)}"


def ink(u: float) -> dict:
    """The thick dark outline that makes a shape look drawn, on cartoon videos."""
    return {"outline": OUTLINE, "width": max(int(5 * u), 2)} if CARTOON else {}


def emphasized(words: list[str], phrase: str | None) -> set[int]:
    """Word positions of the key phrase, matched in order, so "in" alone never lights up."""
    clean = lambda w: w.strip(".,:;!?\"'“”").lower()  # noqa: E731
    if isinstance(phrase, list):
        phrase = " ".join(str(p) for p in phrase)
    target = [clean(w) for w in (phrase or "").split()]
    plain = [clean(w) for w in words]
    for i in range(len(plain) - len(target) + 1):
        if target and plain[i:i + len(target)] == target:
            return set(range(i, i + len(target)))
    return set()


def rich(d, text: str, box: tuple, kind: tuple, start: int, color, emphasis: str | None = None, floor: int = 30, shown: float = 1.0) -> float:
    """Left-aligned text fitted to a box, with the key phrase in the accent color. Returns its bottom edge.

    `shown` reveals the words in order without moving them, since the layout is fitted to the whole text.
    """
    x, y, w, h = box
    rows, size = visuals.fit(d, text, kind, w, h, start, floor)
    f = font(kind, size)
    marked = emphasized(" ".join(rows).split(), emphasis)
    line_h = size * 1.14
    limit = math.ceil(sum(len(r.split()) for r in rows) * shown)
    n = 0
    for i, row in enumerate(rows):
        cx = x
        for word in row.split():
            if n < limit:
                d.text((cx, y + i * line_h), word, font=f, fill=EMPHASIS if n in marked else color)
            cx += d.textlength(word + " ", font=f)
            n += 1
    return y + len(rows) * line_h


def block_height(d, text: str, width: float, height: float, kind: tuple, start: int, floor: int = 30) -> float:
    rows, size = visuals.fit(d, text, kind, width, height, start, floor)
    return len(rows) * size * 1.14


def sized(d, text: str, kind: tuple, size: int, width: float, floor: int = 14):
    """A one-line font that fits the width: heading fonts differ a lot, and wide ones must never collide."""
    while size > floor and d.textlength(text, font=font(kind, size)) > width:
        size -= 1
    return font(kind, size)


def centered(d, text: str, cx: float, y: float, kind: tuple, size: int, color, width: float | None = None, x0: float | None = None, x1: float | None = None) -> None:
    f = sized(d, text, kind, size, width) if width else font(kind, size)
    tw = d.textlength(text, font=f)
    x = cx - tw / 2
    if x0 is not None and x1 is not None:
        x = min(max(x, x0), x1 - tw)
    d.text((x, y), text, font=f, fill=color)


def kicker(d, g: dict, text: str | None) -> int:
    """A short label above the headline; returns where the headline starts."""
    if not text:
        return g["y0"]
    f = font(HEAVY, int(40 * g["u"]))
    d.text((g["x0"], g["y0"]), text.upper(), font=f, fill=AMBER)
    return g["y0"] + int(62 * g["u"])


def furniture(img: Image.Image, g: dict, spec: dict, dark: bool = True, brand: bool = True) -> None:
    """What every slide carries: source, our-math label, brand and the score bug."""
    d = ImageDraw.Draw(img)
    u = g["u"]
    fg = MUTED if dark else ON_ACCENT
    f = font(BODY, int(26 * u))
    x = g["x0"]
    if spec.get("calculated"):
        label = "OUR CALCULATION"
        lf = font(HEAVY, int(26 * u))
        tw = d.textlength(label, font=lf)
        pad = 12 * u
        d.rounded_rectangle((x, g["foot"] - 4 * u, x + tw + 2 * pad, g["foot"] + 34 * u), radius=int(8 * u * CORNER), outline=fg, width=max(int(2 * u), 1))
        d.text((x + pad, g["foot"]), label, font=lf, fill=fg)
        x += tw + 2 * pad + 18 * u
    if spec.get("source"):
        text = f"Source: {spec['source']}"
        room = g["x1"] - x - (0 if g["vertical"] else 340 * u)
        while d.textlength(text, font=f) > room and len(text) > 12:
            text = text[:-2].rstrip() + "…"
        d.text((x, g["foot"] + 2 * u), text, font=f, fill=fg)
    if brand and not g["vertical"]:
        bf = font(HEAVY, int(26 * u))
        d.text((g["x1"] - d.textlength(BRAND, font=bf), g["foot"] + 2 * u), BRAND, font=bf, fill=fg)
    bug = spec.get("bug")
    if bug and bug.get("value") not in (None, ""):
        _bug(d, g, bug, dark)


def _bug(d, g: dict, bug: dict, dark: bool) -> None:
    u = g["u"]
    label = str(bug.get("label") or "").upper()
    period = str(bug.get("period") or "").upper()
    value = str(bug["value"])
    lf, vf = font(HEAVY, int(30 * u)), font(HEAVY, int(58 * u))
    left = max(d.textlength(label, font=lf), d.textlength(period, font=lf))
    width = left + d.textlength(value, font=vf) + 56 * u
    x1, y0 = g["x1"], int(g["h"] * (0.05 if g["vertical"] else 0.035))
    box = (x1 - width, y0, x1, y0 + 84 * u)
    d.rounded_rectangle(box, radius=int(12 * u * CORNER), fill=PANEL)
    d.text((box[0] + 18 * u, y0 + 9 * u), label, font=lf, fill=CREAM)
    d.text((box[0] + 18 * u, y0 + 43 * u), period, font=lf, fill=MUTED)
    d.text((x1 - 18 * u - d.textlength(value, font=vf), y0 + 8 * u), value, font=vf, fill=AMBER)


def base(size) -> tuple[Image.Image, ImageDraw.ImageDraw, dict]:
    img = Image.new("RGB", size, INK)
    d, g = ImageDraw.Draw(img), grid(size)
    _texture(d, g)
    return img, d, g


def statement(size, spec) -> Image.Image:
    img, d, g = base(size)
    u = g["u"]
    box_w = g["x1"] - g["x0"] if g["vertical"] else int((g["x1"] - g["x0"]) * 0.9)
    area = g["y1"] - g["y0"]
    head_room = area * (0.66 if spec.get("context") else 0.84)
    head_h = block_height(d, spec.get("headline", ""), box_w, head_room, HEAVY, int(176 * u))
    sub_room = area * 0.24
    sub_h = (26 * u + block_height(d, spec["context"], box_w, sub_room, BODY, int(54 * u))) if spec.get("context") else 0
    kick_h = 62 * u if spec.get("kicker") else 0
    # Optical center: the block sits slightly above the true middle.
    y = g["y0"] + max((area - head_h - sub_h - kick_h) * 0.42, 0)
    if spec.get("kicker"):
        d.text((g["x0"], y), spec["kicker"].upper(), font=font(HEAVY, int(42 * u)), fill=AMBER)
        y += kick_h
    bottom = rich(d, spec.get("headline", ""), (g["x0"], y, box_w, head_room), HEAVY, int(176 * u), CREAM, spec.get("emphasis"), shown=at(spec, 0, 0.7))
    if spec.get("context"):
        rich(d, spec["context"], (g["x0"], bottom + 26 * u, box_w, sub_room), BODY, int(54 * u), MUTED, shown=at(spec, 0.5, 1))
    furniture(img, g, spec)
    return img


def big_stat(size, spec) -> Image.Image:
    img, d, g = base(size)
    u = g["u"]
    top = kicker(d, g, spec.get("kicker"))
    value = str(spec.get("value", ""))
    area_w = g["x1"] - g["x0"]
    if g["vertical"]:
        stat_box = (g["x0"], top, area_w, int((g["y1"] - top) * 0.5))
        text_y = top + stat_box[3] + 20 * u
        text_w = area_w
        text_x = g["x0"]
    else:
        stat_box = (g["x0"], top, int(area_w * 0.56), g["y1"] - top)
        text_x = g["x0"] + stat_box[2] + int(area_w * 0.05)
        text_w = g["x1"] - text_x
        text_y = None
    # A stat stays on one line: "28 of 32" must never wrap or lose its end.
    sz = int(420 * u)
    while sz > 40 and (d.textlength(value, font=font(HEAVY, sz)) > stat_box[2] or sz * 1.14 > stat_box[3]):
        sz = int(sz * 0.95)
    f = font(HEAVY, sz)
    sy = stat_box[1] + (stat_box[3] - sz * 1.14) / 2
    d.text((stat_box[0], sy), counted(value, at(spec, 0, 0.8)), font=f, fill=AMBER)
    if text_y is None:
        d.rectangle((text_x - int(area_w * 0.025), g["y0"] + 40 * u, text_x - int(area_w * 0.025) + max(int(4 * u), 2), g["y1"] - 40 * u), fill=TRACK)
        mid = g["y0"] + (g["y1"] - g["y0"]) * 0.2
        bottom = rich(d, spec.get("label", ""), (text_x, mid, text_w, (g["y1"] - mid) * 0.55), HEAVY, int(84 * u), CREAM, spec.get("emphasis"), shown=at(spec, 0.3, 0.8))
    else:
        bottom = rich(d, spec.get("label", ""), (text_x, text_y, text_w, (g["y1"] - text_y) * 0.55), HEAVY, int(76 * u), CREAM, spec.get("emphasis"), shown=at(spec, 0.3, 0.8))
    if spec.get("context"):
        rich(d, spec["context"], (text_x, bottom + 22 * u, text_w, g["y1"] - bottom - 22 * u), BODY, int(44 * u), MUTED, shown=at(spec, 0.5, 1))
    furniture(img, g, spec)
    return img


def _title(d, g, spec, share: float = 0.26) -> int:
    top = kicker(d, g, spec.get("kicker"))
    height = int((g["y1"] - top) * share)
    width = g["x1"] - g["x0"] - (0 if g["vertical"] or g.get("narrow") else int(310 * g["u"]))
    rich(d, spec.get("headline", ""), (g["x0"], top, width, height), HEAVY, int(84 * g["u"]), CREAM, spec.get("emphasis"))
    return top + height + int(26 * g["u"])


def analysis_area(d, g: dict, spec: dict) -> dict:
    """Beside a chart, the sentence that says what it means. Returns the space left for the chart."""
    body = spec.get("body")
    if not body or g["vertical"]:
        return g
    u = g["u"]
    span = g["x1"] - g["x0"]
    top = g["y0"] + int(70 * u)
    room = g["y1"] - top
    if SIDE == "left":  # the explanation leads and the chart follows, on the videos that use this format
        width = int(span * 0.4) - int(64 * u)
        tx, rule_x, chart = g["x0"], g["x0"] + width + int(30 * u), {"x0": g["x1"] - int(span * 0.6)}
    else:
        split = g["x0"] + int(span * 0.6)
        tx = split + int(64 * u)
        width, rule_x, chart = g["x1"] - tx, split + int(30 * u), {"x1": split}
    height = block_height(d, body, width, room, BODY, int(54 * u))
    y = top + max((room - height) * 0.42, 0)
    d.rectangle((rule_x, y, rule_x + max(int(5 * u), 2), y + height), fill=AMBER)
    rich(d, body, (tx, y, width, room), BODY, int(54 * u), CREAM, spec.get("emphasis"), shown=at(spec, 0.5, 1))
    return {**g, **chart, "narrow": True}


def _numeric(items) -> list[dict]:
    return [i for i in (items or []) if isinstance(i.get("value"), (int, float))]


def bars(size, spec) -> Image.Image:
    """Horizontal bars from a zero baseline, labeled directly: comparisons and rankings."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec)
    items = _numeric(spec.get("items"))[:5]
    if not items:
        furniture(img, full, spec)
        return img
    peak = max(i["value"] for i in items) or 1
    hi = spec.get("highlight")
    if hi is None:
        hi = max(range(len(items)), key=lambda k: items[k]["value"])
    x0, x1 = g["x0"], g["x1"]
    slot = (g["y1"] - top) / len(items)
    label_h = min(44 * u, slot * 0.3)
    bar_h = min(slot * 0.46, 86 * u)
    for k, item in enumerate(items):
        y = top + k * slot
        grown = part(spec, k, len(items))
        color = AMBER if k == hi else TEAL
        label = str(item.get("label", ""))
        d.text((x0, y), label, font=sized(d, label, HEAVY, int(label_h), x1 - x0), fill=CREAM if k == hi else MUTED)
        by = y + label_h * 1.28
        display = str(item.get("display") or f"{item['value']:g}")
        vf = font(HEAVY, int(bar_h * 0.72))
        vw = d.textlength(display, font=vf)
        room = (x1 - x0) - vw - 22 * u
        length = max(room * item["value"] / peak * grown, 4 * u)
        d.rounded_rectangle((x0, by, x0 + length, by + bar_h), radius=int(8 * u * CORNER), fill=color, **ink(u))
        if grown > 0:
            d.text((x0 + length + 14 * u, by + bar_h * 0.06), counted(display, grown), font=vf, fill=CREAM)
    furniture(img, full, spec)
    return img


def columns(size, spec) -> Image.Image:
    """Vertical columns for a sequence, like points by quarter. Zero baseline, direct labels."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec, 0.22)
    items = _numeric(spec.get("items"))[:8]
    if not items:
        furniture(img, full, spec)
        return img
    label_h = int(46 * u)
    base_y = g["y1"] - label_h - 14 * u
    value_h = int(70 * u)
    peak = max(i["value"] for i in items) or 1
    hi = spec.get("highlight")
    if hi is None:
        hi = max(range(len(items)), key=lambda k: items[k]["value"])
    slot = (g["x1"] - g["x0"]) / len(items)
    width = slot * 0.6
    tallest = base_y - top - value_h - 8 * u
    for k, item in enumerate(items):
        x = g["x0"] + slot * k + (slot - width) / 2
        grown = part(spec, k, len(items))
        h = max(tallest * item["value"] / peak * grown, 4 * u)
        d.rounded_rectangle((x, base_y - h, x + width, base_y), radius=int(8 * u * CORNER), fill=AMBER if k == hi else TEAL, **ink(u))
        if grown > 0:
            centered(d, counted(str(item.get("display") or f"{item['value']:g}"), grown), x + width / 2, base_y - h - value_h - 2 * u, HEAVY, value_h, CREAM)
        centered(d, str(item.get("label", "")), x + width / 2, base_y + 12 * u, HEAVY, label_h, CREAM if k == hi else MUTED, width=slot * 0.96)
    d.rectangle((g["x0"], base_y, g["x1"], base_y + max(int(3 * u), 1)), fill=MUTED)
    furniture(img, full, spec)
    return img


def tally(size, spec) -> Image.Image:
    """Progress toward a target: the running count that carries a record story."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec, 0.24)
    value, target = spec.get("value"), spec.get("target") or 100
    try:
        now = float(str(value).replace(",", "").rstrip("%"))
    except (TypeError, ValueError):
        now = 0
    track_h = int(82 * u)
    y = g["y1"] - track_h - int(82 * u)
    x0, x1 = g["x0"], g["x1"]
    d.rounded_rectangle((x0, y, x1, y + track_h), radius=int(16 * u * CORNER), fill=TRACK, **ink(u))
    grown = at(spec)
    end = x0 + (x1 - x0) * min(now / target, 1) * grown
    if end > x0 + 2:
        d.rounded_rectangle((x0, y, max(end, x0 + 34 * u), y + track_h), radius=int(16 * u * CORNER), fill=AMBER, **ink(u))
    vf = font(HEAVY, int(min(250 * u, (y - top) * 0.82)))
    d.text((x0, y - vf.size * 1.2), counted(f"{value}", grown), font=vf, fill=AMBER)
    lf = font(HEAVY, int(46 * u))
    goal = f"{target:g}"
    d.text((x1 - d.textlength(goal, font=lf), y + track_h + 12 * u), goal, font=lf, fill=CREAM)
    if spec.get("label"):
        d.text((x0, y + track_h + 12 * u), str(spec["label"]), font=lf, fill=MUTED)
    furniture(img, full, spec)
    return img


def scorecard(size, spec) -> Image.Image:
    """Two to four related numbers side by side, like a box-score line."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec, 0.24)
    items = (spec.get("items") or [])[:4]
    if not items:
        furniture(img, full, spec)
        return img
    gap = 22 * u
    if g["vertical"]:
        tile_w, tile_h = g["x1"] - g["x0"], ((g["y1"] - top) - gap * (len(items) - 1)) / len(items)
    else:
        tile_w, tile_h = ((g["x1"] - g["x0"]) - gap * (len(items) - 1)) / len(items), g["y1"] - top
    hi = spec.get("highlight")
    for k, item in enumerate(items):
        grown = part(spec, k, len(items))
        if grown <= 0:
            continue
        x = g["x0"] + (0 if g["vertical"] else k * (tile_w + gap))
        y = top + (k * (tile_h + gap) if g["vertical"] else 0)
        d.rounded_rectangle((x, y, x + tile_w, y + tile_h), radius=int(16 * u * CORNER), fill=PANEL, **ink(u))
        pad = 26 * u
        text = str(item.get("display") or item.get("value", ""))
        # One line, sized to fit: "about 88" must never lose its number.
        sz = int(190 * u)
        while sz > 30 and (d.textlength(text, font=font(HEAVY, sz)) > tile_w - 2 * pad or sz * 1.2 > tile_h * 0.56):
            sz = int(sz * 0.95)
        label = str(item.get("label", ""))
        label_h = block_height(d, label, tile_w - 2 * pad, tile_h * 0.3, BODY, int(46 * u))
        ty = y + max((tile_h - sz * 1.2 - label_h) * 0.45, pad)
        d.text((x + pad, ty), counted(text, grown), font=font(HEAVY, sz), fill=AMBER if (hi is None or k == hi) else CREAM)
        rich(d, label, (x + pad, ty + sz * 1.2, tile_w - 2 * pad, tile_h * 0.3), BODY, int(46 * u), MUTED)
    furniture(img, full, spec)
    return img


def quote(size, spec) -> Image.Image:
    img, d, g = base(size)
    u = g["u"]
    x = g["x0"] + int(50 * u)
    area = g["y1"] - g["y0"]
    text = f"“{spec.get('quote', '')}”"
    quote_h = block_height(d, text, g["x1"] - x, area * 0.72, HEAVY, int(140 * u))
    attr_h = 90 * u if spec.get("attribution") else 0
    y = g["y0"] + max((area - quote_h - attr_h) * 0.42, 0)
    d.rectangle((g["x0"], y, g["x0"] + max(int(10 * u), 3), y + quote_h + attr_h), fill=AMBER)
    bottom = rich(d, text, (x, y, g["x1"] - x, area * 0.72), HEAVY, int(140 * u), CREAM, spec.get("emphasis"), shown=at(spec, 0, 0.8))
    if spec.get("attribution") and at(spec, 0.7, 1) > 0:
        rich(d, str(spec["attribution"]), (x, bottom + 22 * u, g["x1"] - x, attr_h), BODY, int(48 * u), MUTED)
    furniture(img, g, spec)
    return img


def chapter(size, spec) -> Image.Image:
    img = Image.new("RGB", size, INK)  # the team's color wipes across, then the words arrive on it
    d, g = ImageDraw.Draw(img), grid(size)
    u = g["u"]
    wiped = at(spec, 0, 0.6)
    d.rectangle((0, 0, g["w"] * wiped, g["h"]), fill=BAND or AMBER)
    if wiped >= 1:
        d.text((g["x0"], g["y0"]), f"CHAPTER {spec.get('number', '')}".strip(), font=font(HEAVY, int(64 * u)), fill=ON_ACCENT)
        rich(d, spec.get("headline", ""), (g["x0"], g["y0"] + int(110 * u), g["x1"] - g["x0"], g["y1"] - g["y0"] - int(110 * u)), HEAVY, int(190 * u), ON_ACCENT, shown=at(spec, 0.6, 1))
        furniture(img, g, spec, dark=False)
    return img


def host(size, spec) -> Image.Image:
    """The Professor delivers a line: the channel's human anchor."""
    img, d, g = base(size)
    u = g["u"]
    cx, feet, scale = (g["w"] * 0.5, g["y1"] - 30 * u, 0.84 * u) if g["vertical"] else (g["w"] * 0.76, g["h"] * 0.97, 1.42 * u)
    cx += g["w"] * 0.45 * (1 - at(spec, 0, 0.6))  # he walks on from the side
    if themes.luminance(INK) > 0.4:  # his white hair would vanish on a light slide, so he gets a circle of the team's color
        d.ellipse((cx - 250 * scale, feet - 660 * scale, cx + 250 * scale, feet - 160 * scale), fill=AMBER)
    visuals._draw_professor(d, cx, feet, scale)
    if g["vertical"]:
        panel = (g["x0"], g["y0"], g["x1"], g["y0"] + (g["h"] * 0.17))
    else:
        panel = (g["x0"], g["y0"], g["w"] * 0.56, g["y1"])
    width, height = panel[2] - panel[0], panel[3] - panel[1]
    text_h = block_height(d, spec.get("headline", ""), width, height, HEAVY, int(132 * u))
    y = panel[1] + max((height - text_h) * (0.1 if g["vertical"] else 0.42), 0)
    rich(d, spec.get("headline", ""), (panel[0], y, width, height), HEAVY, int(132 * u), CREAM, spec.get("emphasis"), shown=at(spec, 0.3, 1))
    # The Professor stands in the brand's corner, so this slide leaves it off.
    furniture(img, g, {k: v for k, v in spec.items() if k != "source"}, brand=False)
    return img


def line(size, spec) -> Image.Image:
    """A running total over time, with the mark it's chasing as a dashed line."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec, 0.2)
    items = _numeric(spec.get("items"))[:10]
    if len(items) < 2:
        furniture(img, full, spec)
        return img
    ref = spec.get("reference_value")
    peak = max([i["value"] for i in items] + ([ref] if isinstance(ref, (int, float)) else [])) or 1
    label_h = int(44 * u)
    x0, x1 = g["x0"] + int(36 * u), g["x1"] - int(36 * u)
    base_y, plot_top = g["y1"] - label_h - 16 * u, top + int(60 * u)
    xs = [x0 + (x1 - x0) * k / (len(items) - 1) for k in range(len(items))]
    ys = [base_y - (base_y - plot_top) * i["value"] / peak for i in items]
    d.rectangle((g["x0"], base_y, g["x1"], base_y + max(int(3 * u), 1)), fill=MUTED)
    if isinstance(ref, (int, float)):
        ry = base_y - (base_y - plot_top) * ref / peak
        dash, gap = int(26 * u), int(16 * u)
        for x in range(int(g["x0"]), int(g["x1"]), dash + gap):
            d.line((x, ry, min(x + dash, g["x1"]), ry), fill=TEAL, width=max(int(5 * u), 2))
        d.text((g["x0"], ry - 46 * u), str(spec.get("reference_label") or f"{ref:g}"), font=font(HEAVY, int(38 * u)), fill=TEAL)
    reach = (len(items) - 1) * at(spec, 0.1, 1)  # the line draws itself from the first point to the last
    whole = int(reach)
    path = list(zip(xs, ys))[:whole + 1]
    if whole < len(items) - 1:
        share_of = reach - whole
        path.append((xs[whole] + (xs[whole + 1] - xs[whole]) * share_of, ys[whole] + (ys[whole + 1] - ys[whole]) * share_of))
    if len(path) >= 2:
        d.line(path, fill=AMBER, width=max(int(10 * u), 3), joint="curve")
    vf = font(HEAVY, int(56 * u))
    hi = spec.get("highlight")
    hi = len(items) - 1 if hi is None else hi
    for k, item in enumerate(items):
        if k <= reach:
            r = (15 if k == hi else 11) * u
            d.ellipse((xs[k] - r, ys[k] - r, xs[k] + r, ys[k] + r), fill=AMBER)
            text = str(item.get("display") or f"{item['value']:g}")
            tw = d.textlength(text, font=vf)
            tx = min(max(xs[k] - tw / 2, g["x0"]), g["x1"] - tw)
            d.text((tx, ys[k] - 76 * u), text, font=vf, fill=AMBER if k == hi else CREAM)
        centered(d, str(item.get("label", "")), xs[k], base_y + 12 * u, HEAVY, label_h, CREAM if k == hi else MUTED,
                 width=(g["x1"] - g["x0"]) / len(items) * 0.96, x0=g["x0"], x1=g["x1"])
    furniture(img, full, spec)
    return img


def dots(size, spec) -> Image.Image:
    """Every attempt as a dot: 28 of 32 is something a viewer can see at a glance."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec, 0.22)
    try:
        made = int(float(str(spec.get("value")).replace(",", "")))
        total = int(spec.get("target"))
    except (TypeError, ValueError):
        furniture(img, full, spec)
        return img
    total = min(total, 200)
    label_h = int(62 * u) if spec.get("label") else 0
    x0, y0, w, h = g["x0"], top, g["x1"] - g["x0"], g["y1"] - top - label_h
    best = (1, 0.0)
    for cols in range(1, total + 1):
        rows = -(-total // cols)
        cell = min(w / cols, h / rows)
        if cell > best[1]:
            best = (cols, cell)
    cols, cell = best
    r = min(cell * 0.38, 62 * u)
    filled = math.ceil(made * at(spec))
    for k in range(total):
        cx, cy = x0 + (k % cols + 0.5) * cell, y0 + (k // cols + 0.5) * cell
        if k < filled:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=AMBER, **ink(u))
        else:
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=MUTED, width=max(int(5 * u), 2))
    if label_h:
        d.text((x0, g["y1"] - label_h + 8 * u), str(spec["label"]), font=font(HEAVY, int(46 * u)), fill=CREAM)
    furniture(img, full, spec)
    return img


def share(size, spec) -> Image.Image:
    """Parts of a whole on one bar, each labeled where it sits."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec, 0.28)
    items = [i for i in _numeric(spec.get("items")) if i["value"] > 0][:4]
    whole = sum(i["value"] for i in items)
    if not whole:
        furniture(img, full, spec)
        return img
    colors = [AMBER, TEAL, TRACK, MUTED]
    x0, width = g["x0"], g["x1"] - g["x0"]
    bar_h = int(min((g["y1"] - top) * 0.3, 150 * u))
    y = top + (g["y1"] - top - bar_h) * 0.3
    x = x0
    for k, item in enumerate(items):
        grown = part(spec, k, len(items))
        seg = width * item["value"] / whole * grown
        if grown <= 0:
            continue
        d.rectangle((x, y, x + seg, y + bar_h), fill=colors[k], **ink(u))
        text = str(item.get("display") or f"{item['value']:g}")
        vf = font(HEAVY, int(min(bar_h * 0.62, 76 * u)))
        if grown >= 1 and d.textlength(text, font=vf) < seg - 16 * u:
            d.text((x + 18 * u, y + (bar_h - vf.size * 1.2) / 2), text, font=vf, fill=INK if k != 2 else CREAM)
        x += seg
    ly = y + bar_h + 28 * u
    lf = font(BODY, int(44 * u))
    for k, item in enumerate(items):
        if part(spec, k, len(items)) > 0:
            d.rectangle((x0, ly + 12 * u, x0 + 30 * u, ly + 42 * u), fill=colors[k])
            d.text((x0 + 46 * u, ly), f"{item.get('label', '')}: {item.get('display') or format(item['value'], 'g')}", font=lf, fill=CREAM)
        ly += 62 * u
    furniture(img, full, spec)
    return img


def table(size, spec) -> Image.Image:
    """A box-score style table: label on the left, value on the right, one row in amber."""
    img, d, full = base(size)
    g = analysis_area(d, full, spec)
    u = g["u"]
    top = _title(d, g, spec, 0.2)
    items = (spec.get("items") or [])[:8]
    if not items:
        furniture(img, full, spec)
        return img
    row_h = min((g["y1"] - top) / len(items), 96 * u)
    hi = spec.get("highlight")
    pad = 22 * u
    start = int(row_h * 0.56)
    for k, item in enumerate(items):
        if part(spec, k, len(items)) <= 0:
            continue
        y = top + k * row_h
        label, text = str(item.get("label", "")), str(item.get("display") or item.get("value", ""))
        f = sized(d, f"{label}   {text}", HEAVY, start, g["x1"] - g["x0"] - 2 * pad)
        if k % 2 == 0:
            d.rectangle((g["x0"], y, g["x1"], y + row_h), fill=PANEL)
        color = AMBER if k == hi else CREAM
        d.text((g["x0"] + pad, y + row_h * 0.16), label, font=f, fill=color)
        d.text((g["x1"] - pad - d.textlength(text, font=f), y + row_h * 0.16), text, font=f, fill=color)
    furniture(img, full, spec)
    return img


def evidence(size, spec) -> Image.Image:
    """A claim and the two to four facts that back it up."""
    img, d, g = base(size)
    u = g["u"]
    top = kicker(d, g, spec.get("kicker"))
    width = g["x1"] - g["x0"] - (0 if g["vertical"] else int(310 * u))
    head_room = (g["y1"] - top) * 0.32
    bottom = rich(d, spec.get("headline", ""), (g["x0"], top, width, head_room), HEAVY, int(100 * u), CREAM, spec.get("emphasis"))
    points = [p for p in (spec.get("points") or []) if p][:4]
    y = bottom + 34 * u
    room = g["y1"] - y
    each = room / max(len(points), 1)
    for k, point in enumerate(points):
        grown = part(spec, k, len(points))
        if grown > 0:
            d.rectangle((g["x0"], y + 14 * u, g["x0"] + 20 * u, y + 34 * u), fill=AMBER)
            rich(d, point, (g["x0"] + 46 * u, y, g["x1"] - g["x0"] - 46 * u, each - 12 * u), BODY, int(54 * u), CREAM, shown=grown)
        y += each
    furniture(img, g, spec)
    return img


def real_photo(size, spec) -> Image.Image:
    """A real photograph, never cropped or filtered, with its caption and required credit."""
    img, d, g = base(size)
    u = g["u"]
    photo = ImageOps.exif_transpose(Image.open(spec["photo_file"])).convert("RGB")  # phone photos store their rotation
    wide = photo.width >= photo.height
    if g["vertical"]:
        box = (g["x0"], g["y0"], g["x1"] - g["x0"], int((g["y1"] - g["y0"]) * 0.72))
    elif wide:
        box = (g["x0"], int(g["h"] * 0.1), int((g["x1"] - g["x0"]) * 0.6), int(g["h"] * 0.76))
    else:
        box = (g["x0"], int(g["h"] * 0.06), int((g["x1"] - g["x0"]) * 0.44), int(g["h"] * 0.82))
    scale = min(box[2] / photo.width, box[3] / photo.height)
    shown = photo.resize((max(int(photo.width * scale), 1), max(int(photo.height * scale), 1)), Image.LANCZOS)
    img.paste(shown, (box[0], box[1] + (box[3] - shown.height) // 2))
    if g["vertical"]:
        tx, ty, tw, th = g["x0"], box[1] + box[3] + 16 * u, g["x1"] - g["x0"], g["y1"] - (box[1] + box[3] + 16 * u)
    else:
        tx = box[0] + shown.width + int(56 * u)
        tw = g["x1"] - tx
        ty, th = g["y0"], g["y1"] - g["y0"]
    head = spec.get("headline") or ""
    head_h = block_height(d, head, tw, th * 0.72, HEAVY, int(100 * u)) if head else 0
    cap_h = block_height(d, spec.get("caption", ""), tw, th * 0.24, BODY, int(40 * u))
    y = ty + max((th - head_h - cap_h - 24 * u) * (0.0 if g["vertical"] else 0.42), 0)
    if head:
        y = rich(d, head, (tx, y, tw, th * 0.72), HEAVY, int(100 * u), CREAM, spec.get("emphasis"), shown=at(spec, 0, 0.8)) + 24 * u
    rich(d, spec.get("caption", ""), (tx, y, tw, th * 0.24), BODY, int(40 * u), MUTED, floor=int(24 * u))
    # The credit must always show whole: it's part of the license, so it shrinks but never truncates.
    room = g["x1"] - g["x0"]
    size_px = int(26 * u)
    while d.textlength(spec.get("credit", ""), font=font(BODY, size_px)) > room and size_px > 12:
        size_px -= 1
    d.text((g["x0"], g["foot"] + 2 * u), spec.get("credit", ""), font=font(BODY, size_px), fill=CREAM)
    furniture(img, g, {"bug": spec.get("bug")}, brand=False)
    return img


def timeline(size, spec) -> Image.Image:
    """Dated events along a line that draws itself, each appearing as the line reaches it."""
    img, d, g = base(size)
    u = g["u"]
    top = _title(d, g, spec, 0.2)
    items = (spec.get("items") or [])[:6]
    if not items:
        furniture(img, g, spec)
        return img
    hi = spec.get("highlight")
    hi = len(items) - 1 if hi is None else hi
    weight = max(int(6 * u), 2)
    reach = at(spec, 0, 0.9)
    if g["vertical"]:
        x, y0, y1 = g["x0"] + 16 * u, top, g["y1"]
        d.rectangle((x - weight / 2, y0, x + weight / 2, y0 + (y1 - y0) * reach), fill=TRACK)
        slot = (y1 - y0) / len(items)
        for k, item in enumerate(items):
            if (k + 0.15) / len(items) > reach and reach < 1:
                continue
            y = y0 + slot * k
            r = (20 if k == hi else 14) * u
            d.ellipse((x - r, y + 22 * u - r, x + r, y + 22 * u + r), fill=EMPHASIS if k == hi else AMBER)
            d.text((x + 42 * u, y), str(item.get("label", "")), font=font(HEAVY, int(48 * u)), fill=EMPHASIS if k == hi else CREAM)
            rich(d, str(item.get("display", "")), (x + 42 * u, y + 56 * u, g["x1"] - x - 42 * u, slot - 62 * u), BODY, int(40 * u), MUTED, floor=int(24 * u))
    else:
        mid = top + (g["y1"] - top) * 0.5
        x0, x1 = g["x0"], g["x1"]
        d.rectangle((x0, mid - weight / 2, x0 + (x1 - x0) * reach, mid + weight / 2), fill=TRACK)
        slot = (x1 - x0) / len(items)
        room = (g["y1"] - top) * 0.5 - 40 * u
        for k, item in enumerate(items):
            if (k + 0.5) / len(items) > reach and reach < 1:
                continue
            cx = x0 + slot * (k + 0.5)
            r = (24 if k == hi else 17) * u
            d.ellipse((cx - r, mid - r, cx + r, mid + r), fill=EMPHASIS if k == hi else AMBER)
            # Centered on its dot. Alternating above and below gives each event about two slots of width.
            width = min(slot * 1.8, 2 * (cx - x0), 2 * (x1 - cx))
            label = str(item.get("label", ""))
            text = str(item.get("display", ""))
            floor = max(int(24 * u), 14)
            text_h = block_height(d, text, width, room - 84 * u, BODY, int(46 * u), floor=floor)
            ly = mid - 40 * u - text_h - 80 * u if k % 2 == 0 else mid + 40 * u
            centered(d, label, cx, ly, HEAVY, int(68 * u), EMPHASIS if k == hi else CREAM, width=width)
            rows, fitted = visuals.fit(d, text, BODY, width, room - 84 * u, int(46 * u), floor)
            for n, row in enumerate(rows):
                centered(d, row, cx, ly + 80 * u + n * fitted * 1.14, BODY, fitted, MUTED)
    furniture(img, g, spec)
    return img


# Named spots as shares of the drawn surface, so a play is written in words the checks can verify.
_HALF = {"goal": (0.5, 0.07), "left_corner": (0.05, 0.05), "right_corner": (0.95, 0.05), "left_wing": (0.14, 0.42), "right_wing": (0.86, 0.42),
         "center": (0.5, 0.3), "top": (0.5, 0.62), "midfield": (0.5, 0.95)}
SPOTS = {
    "baseball": {"home": (0.5, 0.9), "first": (0.77, 0.603), "second": (0.5, 0.306), "third": (0.23, 0.603), "mound": (0.5, 0.63),
                 "left_field": (0.2, 0.28), "center_field": (0.5, 0.13), "right_field": (0.8, 0.28)},
    "basketball": {"basket": (0.5, 0.1), "free_throw": (0.5, 0.45), "top_of_key": (0.5, 0.62), "left_corner": (0.07, 0.08), "right_corner": (0.93, 0.08),
                   "left_wing": (0.14, 0.5), "right_wing": (0.86, 0.5), "half_court": (0.5, 0.95)},
    "football": {"own_goal": (0.05, 0.5), "own_20": (0.23, 0.5), "own_40": (0.41, 0.5), "midfield": (0.5, 0.5), "opp_40": (0.59, 0.5), "opp_20": (0.77, 0.5),
                 "opp_goal": (0.95, 0.5), "left_sideline": (0.5, 0.08), "right_sideline": (0.5, 0.92)},
    "hockey": _HALF,
    "soccer": _HALF,
}
SURFACE_SHAPE = {"football": 1.7}  # width over height; the others draw close to square


def _surface(d, name: str, box: tuple, u: float) -> None:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    lw = max(int(4 * u), 2)
    px = lambda a, b: (x0 + w * a, y0 + h * b)  # noqa: E731
    d.rounded_rectangle(box, radius=int(14 * u * CORNER), fill=PANEL)
    if name == "baseball":
        home, first, second, third = px(*SPOTS[name]["home"]), px(*SPOTS[name]["first"]), px(*SPOTS[name]["second"]), px(*SPOTS[name]["third"])
        d.line([px(0.932, 0.425), home, px(0.068, 0.425)], fill=MUTED, width=lw)
        # The outfield wall meets both foul lines.
        d.line([px((1 - k) ** 2 * 0.068 + 2 * k * (1 - k) * 0.5 + k ** 2 * 0.932, (1 - k) ** 2 * 0.425 - 2 * k * (1 - k) * 0.2 + k ** 2 * 0.425) for k in (i / 40 for i in range(41))],
               fill=MUTED, width=lw, joint="curve")
        d.line((home, first, second, third, home), fill=CREAM, width=lw)
        for spot in (home, first, second, third):
            s = 10 * u
            d.rectangle((spot[0] - s, spot[1] - s, spot[0] + s, spot[1] + s), fill=CREAM)
    elif name == "football":
        for i in range(11):
            x = x0 + w * (0.05 + 0.09 * i)
            d.line((x, y0, x, y1), fill=MUTED if i not in (0, 10) else CREAM, width=lw)
    else:
        d.line((x0, y0 + h * 0.97, x1, y0 + h * 0.97), fill=CREAM, width=lw)
        if name == "basketball":
            d.rectangle((*px(0.33, 0.0), *px(0.67, 0.45)), outline=MUTED, width=lw)
            d.arc((*px(0.08, -0.5), *px(0.92, 0.72)), 0, 180, fill=MUTED, width=lw)
            d.ellipse((*px(0.46, 0.06), *px(0.54, 0.14)), outline=CREAM, width=lw)
        elif name == "hockey":
            d.line((x0, y0 + h * 0.62, x1, y0 + h * 0.62), fill=TEAL, width=lw)
            d.line((x0, y0 + h * 0.07, x1, y0 + h * 0.07), fill=MUTED, width=lw)
            d.pieslice((*px(0.42, 0.0), *px(0.58, 0.14)), 0, 180, outline=CREAM, width=lw)
        else:
            d.rectangle((*px(0.18, 0.0), *px(0.82, 0.32)), outline=MUTED, width=lw)
            d.rectangle((*px(0.36, 0.0), *px(0.64, 0.12)), outline=MUTED, width=lw)
            d.line((*px(0.44, 0.02), *px(0.56, 0.02)), fill=CREAM, width=lw * 2)


def _arrow(d, a: tuple, b: tuple, grown: float, color, u: float) -> None:
    """A route drawing itself from a to b, with a marker at its moving end and a head when it arrives."""
    x, y = a[0] + (b[0] - a[0]) * grown, a[1] + (b[1] - a[1]) * grown
    d.line((a, (x, y)), fill=color, width=max(int(9 * u), 3))
    if grown >= 1:
        angle, size = math.atan2(b[1] - a[1], b[0] - a[0]), 30 * u
        d.polygon([b, (b[0] - size * math.cos(angle - 0.5), b[1] - size * math.sin(angle - 0.5)),
                   (b[0] - size * math.cos(angle + 0.5), b[1] - size * math.sin(angle + 0.5))], fill=color)
    else:
        r = 14 * u
        d.ellipse((x - r, y - r, x + r, y + r), fill=color)


def play(size, spec) -> Image.Image:
    """Numbered routes on a drawn surface, one after another. No players: only what the narration says happened."""
    img, d, full = base(size)
    u = full["u"]
    top = _title(d, full, spec, 0.2)
    surface = spec.get("surface")
    moves = (spec.get("moves") or [])[:6]
    if surface not in SPOTS or not moves:
        furniture(img, full, spec)
        return img
    shape = SURFACE_SHAPE.get(surface, 1.1)
    if full["vertical"]:
        width = full["x1"] - full["x0"]
        height = min(width / shape, (full["y1"] - top) * 0.62)
        box = (full["x0"], top, full["x0"] + height * shape, top + height)
        list_x, list_y, list_w = full["x0"], box[3] + 18 * u, width
    else:
        height = full["y1"] - top
        width = min(height * shape, (full["x1"] - full["x0"]) * 0.6)
        height = width / shape
        side_left = SIDE == "left"  # the same format choice as a chart's explanation
        x = full["x1"] - width if side_left else full["x0"]
        box = (x, top, x + width, top + height)
        list_x = full["x0"] if side_left else box[2] + 44 * u
        list_w = (box[0] - 44 * u - full["x0"]) if side_left else full["x1"] - list_x
        list_y = top
    _surface(d, surface, box, u)
    spots = SPOTS[surface]
    point = lambda name: (box[0] + (box[2] - box[0]) * spots[name][0], box[1] + (box[3] - box[1]) * spots[name][1])  # noqa: E731
    y = list_y
    room = (full["y1"] - list_y) * (0.62 if spec.get("body") else 1.0)
    each = min(room / len(moves), 120 * u)
    for k, move in enumerate(moves):
        start = k * 0.8 / len(moves)
        grown = at(spec, start, start + 0.8 / len(moves))
        if spec.get("t") is not None and spec["t"] <= start:
            y += each
            continue
        color = EMPHASIS if k == len(moves) - 1 else AMBER
        _arrow(d, point(move["from"]), point(move["to"]), grown, color, u)
        r = 24 * u
        d.ellipse((list_x, y, list_x + 2 * r, y + 2 * r), fill=color)
        d.text((list_x + r, y + r), str(k + 1), font=font(HEAVY, int(36 * u)), fill=INK, anchor="mm")
        rich(d, str(move.get("label", "")), (list_x + 2 * r + 16 * u, y, list_w - 2 * r - 16 * u, each - 8 * u), BODY, int(40 * u), CREAM, floor=int(24 * u))
        y += each
    if spec.get("body"):
        rich(d, spec["body"], (list_x, list_y + room + 16 * u, list_w, full["y1"] - list_y - room - 16 * u), BODY, int(40 * u), MUTED, floor=int(24 * u), shown=at(spec, 0.7, 1))
    furniture(img, full, spec)
    return img


def film_box(size: tuple[int, int]) -> tuple[int, int, int, int]:
    """Where archive film plays on its slide: x, y, width and height."""
    g = grid(size)
    if g["vertical"]:
        return g["x0"], g["y0"], g["x1"] - g["x0"], int((g["y1"] - g["y0"]) * 0.62)
    return g["x0"], int(g["h"] * 0.07), int((g["x1"] - g["x0"]) * 0.66), int(g["h"] * 0.8)


def archive_film(size, spec) -> Image.Image:
    """The slide around a piece of archive film. FFmpeg plays the film in film_box; the poster stands in on the contact sheet."""
    img, d, g = base(size)
    u = g["u"]
    x, y, w, h = film_box(size)
    d.rectangle((x, y, x + w, y + h), fill=(0, 0, 0))
    if spec.get("poster"):
        still = Image.open(spec["poster"]).convert("RGB")
        scale = min(w / still.width, h / still.height)
        shown = still.resize((max(int(still.width * scale), 1), max(int(still.height * scale), 1)), Image.LANCZOS)
        img.paste(shown, (x + (w - shown.width) // 2, y + (h - shown.height) // 2))
    if g["vertical"]:
        tx, ty, tw, th = g["x0"], y + h + 40 * u, g["x1"] - g["x0"], g["y1"] - (y + h + 40 * u)
    else:
        tx = x + w + int(46 * u)
        tw, ty, th = g["x1"] - tx, g["y0"], g["y1"] - g["y0"]
    head = spec.get("headline") or ""
    head_h = block_height(d, head, tw, th * 0.68, HEAVY, int(92 * u)) if head else 0
    cap_h = block_height(d, spec.get("caption", ""), tw, th * 0.28, BODY, int(38 * u), floor=int(24 * u))
    text_y = ty + max((th - head_h - cap_h - 24 * u) * (0.0 if g["vertical"] else 0.42), 0)
    if head:
        text_y = rich(d, head, (tx, text_y, tw, th * 0.68), HEAVY, int(92 * u), CREAM, spec.get("emphasis")) + 24 * u
    rich(d, spec.get("caption", ""), (tx, text_y, tw, th * 0.28), BODY, int(38 * u), MUTED, floor=int(24 * u))
    credit = spec.get("credit", "")
    d.text((g["x0"], g["foot"] + 2 * u), credit, font=sized(d, credit, BODY, int(26 * u), g["x1"] - g["x0"], floor=12), fill=CREAM)
    furniture(img, g, {"bug": spec.get("bug")}, brand=False)
    return img


visuals.RENDERERS.update({name: _themed(layout) for name, layout in {
    "line": line, "dots": dots, "share": share, "table": table, "evidence": evidence,
    "real_photo": real_photo, "statement": statement, "big_stat": big_stat, "bars": bars, "columns": columns,
    "tally": tally, "scorecard": scorecard, "quote": quote, "chapter": chapter, "host": host,
    "timeline": timeline, "play": play, "archive_film": archive_film,
}.items()})
