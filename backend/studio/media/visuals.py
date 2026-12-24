"""Frames drawn by code: scoreboards, charts, play diagrams, cards and the Professor.

Everything here is original art, so it carries no rights questions. The channel's
Style Bible lives in STYLE. Illustration and photo frames use drawn stand-ins until
an image model is installed and photos are cleared.
"""
import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

STYLE = {
    "name": "Archive Scoreboard v1",
    "night": (13, 18, 27),
    "panel": (24, 31, 43),
    "paper": (238, 230, 214),
    "ink": (28, 26, 24),
    "amber": (255, 176, 32),
    "teal": (76, 201, 240),
    "red": (229, 72, 77),
    "cream": (244, 241, 234),
    "muted": (140, 150, 165),
}
HEAVY = ("/System/Library/Fonts/Avenir Next Condensed.ttc", ("Heavy", "Bold"))
SERIF = ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", ())
BODY = ("/System/Library/Fonts/Avenir Next.ttc", ("Demi Bold", "Medium"))


@lru_cache(maxsize=256)
def font(kind: tuple, size: int) -> ImageFont.FreeTypeFont:
    path, wanted = kind
    if not wanted:
        return ImageFont.truetype(path, size)
    for style in wanted:
        for index in range(20):
            try:
                f = ImageFont.truetype(path, size, index=index)
            except OSError:
                break
            if f.getname()[1] == style:
                return f
    return ImageFont.truetype(path, size)


def wrap(draw, text: str, kind: tuple, size: int, max_w: int) -> list[str]:
    f = font(kind, size)
    rows, cur = [], ""
    for word in text.split():
        probe = f"{cur} {word}".strip()
        if draw.textlength(probe, font=f) <= max_w or not cur:
            cur = probe
        else:
            rows.append(cur)
            cur = word
    return rows + ([cur] if cur else [])


def fit(draw, text: str, kind: tuple, max_w: int, max_h: int, start: int, floor: int = 24) -> tuple[list[str], int]:
    """The largest size at which `text` fits the box, plus its wrapped lines."""
    size = start
    while size > floor:
        rows = wrap(draw, text, kind, size, max_w)
        widest = max((draw.textlength(r, font=font(kind, size)) for r in rows), default=0)
        if widest <= max_w and len(rows) * size * 1.14 <= max_h:
            return rows, size
        size = int(size * 0.92)
    return wrap(draw, text, kind, floor, max_w), floor


def text_block(draw, text: str, kind: tuple, box: tuple, fill, start: int, align: str = "left", anchor_v: str = "middle") -> None:
    x, y, w, h = box
    rows, size = fit(draw, text, kind, w, h, start)
    f = font(kind, size)
    total = len(rows) * size * 1.14
    top = y + (h - total) / 2 if anchor_v == "middle" else y
    for i, row in enumerate(rows):
        tw = draw.textlength(row, font=f)
        tx = x + (w - tw) / 2 if align == "center" else x
        draw.text((tx, top + i * size * 1.14), row, font=f, fill=fill)


def _night(size: tuple[int, int], top=(18, 24, 38), bottom=(9, 12, 18)) -> Image.Image:
    w, h = size
    img = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        img.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return img.resize((w, h))


def _layout(size: tuple[int, int]) -> dict:
    w, h = size
    vertical = h > w
    # On vertical video, keep clear of the UI at the top and the captions and buttons below.
    return {
        "vertical": vertical,
        "margin": int(w * (0.08 if vertical else 0.06)),
        "top": int(h * (0.13 if vertical else 0.07)),
        "bottom": int(h * (0.66 if vertical else 0.93)),
        "u": min(w, h) / 1080,
    }


def _kicker(draw, text: str, L: dict, color) -> None:
    f = font(HEAVY, int(38 * L["u"]))
    draw.text((L["margin"], L["top"] - int(50 * L["u"])), text.upper(), font=f, fill=color)


def scoreboard(size, spec) -> Image.Image:
    img = _night(size)
    d, L, (w, h) = ImageDraw.Draw(img), _layout(size), size
    x0, y0, x1, y1 = L["margin"], L["top"], w - L["margin"], L["bottom"]
    d.rounded_rectangle((x0, y0, x1, y1), radius=int(28 * L["u"]), fill=(6, 8, 12), outline=(60, 72, 90), width=max(int(6 * L["u"]), 2))
    gap = int(22 * L["u"])
    for gy in range(y0 + gap, y1, gap):  # the board's bulb grid
        for gx in range(x0 + gap, x1, gap):
            d.ellipse((gx - 2, gy - 2, gx + 2, gy + 2), fill=(22, 26, 34))
    numbers = spec.get("numbers") or []
    big = str(numbers[0]) if numbers else ""
    inner_w = x1 - x0 - int(80 * L["u"])
    box_h = y1 - y0
    if big:
        rows, sz = fit(d, big, HEAVY, inner_w, int(box_h * 0.6), int(620 * L["u"]))
        f = font(HEAVY, sz)
        tw = d.textlength(rows[0], font=f)
        pos = ((w - tw) / 2, y0 + box_h * 0.06)
        glow = Image.new("RGB", size, (0, 0, 0))
        ImageDraw.Draw(glow).text(pos, rows[0], font=f, fill=STYLE["amber"])
        img = Image.blend(img, Image.composite(glow, img, glow.convert("L").point(lambda p: 255 if p > 8 else 0)).filter(ImageFilter.GaussianBlur(int(14 * L["u"]))), 0.45)
        d = ImageDraw.Draw(img)
        d.text(pos, rows[0], font=f, fill=STYLE["amber"])
        text_block(d, spec.get("headline", ""), HEAVY, (x0 + 40 * L["u"], y0 + box_h * 0.68, inner_w, box_h * 0.27), STYLE["cream"], int(92 * L["u"]), "center")
    else:
        text_block(d, spec.get("headline", ""), HEAVY, (x0 + 40 * L["u"], y0 + 30 * L["u"], inner_w, box_h - 60 * L["u"]), STYLE["amber"], int(170 * L["u"]), "center")
    return img


def chart(size, spec) -> Image.Image:
    img = _night(size)
    d, L, (w, h) = ImageDraw.Draw(img), _layout(size), size
    values = [float(str(n).replace(",", "")) for n in (spec.get("numbers") or [])][:8]
    labels = spec.get("labels") or []
    head_h = int((L["bottom"] - L["top"]) * 0.26)
    text_block(d, spec.get("headline", ""), HEAVY, (L["margin"], L["top"], w - 2 * L["margin"], head_h), STYLE["cream"], int(96 * L["u"]))
    x0, x1, base, top = L["margin"], w - L["margin"], L["bottom"] - int(70 * L["u"]), L["top"] + head_h + int(60 * L["u"])
    d.line((x0, base, x1, base), fill=STYLE["muted"], width=max(int(4 * L["u"]), 2))
    if not values:
        return img
    peak = max(max(values), 1)
    slot = (x1 - x0) / len(values)
    bar_w = slot * 0.62
    for i, v in enumerate(values):
        bx = x0 + slot * i + (slot - bar_w) / 2
        bh = (base - top) * (v / peak)
        color = STYLE["amber"] if v == peak else STYLE["teal"]
        d.rounded_rectangle((bx, base - bh, bx + bar_w, base), radius=int(10 * L["u"]), fill=color)
        val = f"{v:g}"
        f = font(HEAVY, int(min(66 * L["u"], bar_w * 0.6)))
        d.text((bx + (bar_w - d.textlength(val, font=f)) / 2, base - bh - f.size * 1.2), val, font=f, fill=STYLE["cream"])
        if i < len(labels):
            lf = font(HEAVY, int(40 * L["u"]))
            d.text((bx + (bar_w - d.textlength(str(labels[i]), font=lf)) / 2, base + 12 * L["u"]), str(labels[i]), font=lf, fill=STYLE["muted"])
    return img


def _court(d, box, u) -> None:
    x0, y0, x1, y1 = box
    wood, line = (150, 104, 62), (240, 232, 214)
    d.rectangle(box, fill=wood)
    lw = max(int(5 * u), 2)
    d.rectangle(box, outline=line, width=lw)
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    d.line((mx, y0, mx, y1), fill=line, width=lw)
    r = (y1 - y0) * 0.16
    d.ellipse((mx - r, my - r, mx + r, my + r), outline=line, width=lw)
    key_w, key_h = (x1 - x0) * 0.17, (y1 - y0) * 0.36
    for side in (x0, x1 - key_w):
        d.rectangle((side, my - key_h / 2, side + key_w, my + key_h / 2), outline=line, width=lw)
    arc = (y1 - y0) * 0.42
    d.arc((x0 - arc, my - arc, x0 + arc, my + arc), -90, 90, fill=line, width=lw)
    d.arc((x1 - arc, my - arc, x1 + arc, my + arc), 90, 270, fill=line, width=lw)


def _field(d, box, u) -> None:
    x0, y0, x1, y1 = box
    line = (232, 245, 233)
    d.rectangle(box, fill=(38, 110, 62))
    lw = max(int(5 * u), 2)
    for i in range(11):
        x = x0 + (x1 - x0) * i / 10
        d.line((x, y0, x, y1), fill=line, width=lw if i in (0, 10) else max(lw - 2, 1))
    d.rectangle(box, outline=line, width=lw)


def _diamond(d, box, u) -> None:
    x0, y0, x1, y1 = box
    d.rectangle(box, fill=(38, 110, 62))
    cx, bot, size_ = (x0 + x1) / 2, y1 - (y1 - y0) * 0.08, (y1 - y0) * 0.42
    pts = [(cx, bot), (cx + size_, bot - size_), (cx, bot - 2 * size_), (cx - size_, bot - size_)]
    d.polygon(pts, fill=(160, 112, 70), outline=(240, 232, 214), width=max(int(5 * u), 2))
    for p in pts:
        s = 12 * u
        d.rectangle((p[0] - s, p[1] - s, p[0] + s, p[1] + s), fill=(244, 241, 234))


SURFACES = {"basketball": _court, "football": _field, "baseball": _diamond}


def diagram(size, spec) -> Image.Image:
    img = _night(size)
    d, L, (w, h) = ImageDraw.Draw(img), _layout(size), size
    head_h = int((L["bottom"] - L["top"]) * 0.24)
    text_block(d, spec.get("headline", ""), HEAVY, (L["margin"], L["top"], w - 2 * L["margin"], head_h), STYLE["cream"], int(90 * L["u"]))
    box = (L["margin"], L["top"] + head_h + int(24 * L["u"]), w - L["margin"], L["bottom"])
    SURFACES.get(spec.get("sport"), _court)(d, box, L["u"])
    # The surface only: drawing players or arrows would imply a real play we have no record of.
    return img


def text_card(size, spec) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size, STYLE["paper"])
    d, L = ImageDraw.Draw(img), _layout(size)
    d.rectangle((0, 0, int(w * 0.018), h), fill=STYLE["amber"])
    box = (L["margin"] + 10 * L["u"], L["top"], w - 2 * L["margin"], L["bottom"] - L["top"])
    if spec.get("sub"):
        text_block(d, spec.get("headline", ""), SERIF, (box[0], box[1], box[2], box[3] * 0.72), STYLE["ink"], int(118 * L["u"]))
        text_block(d, spec["sub"], BODY, (box[0], box[1] + box[3] * 0.76, box[2], box[3] * 0.22), (90, 84, 74), int(50 * L["u"]))
    else:
        text_block(d, spec.get("headline", ""), SERIF, box, STYLE["ink"], int(128 * L["u"]))
    return img


def _draw_professor(d, cx: float, base: float, s: float, mouth: float = 0.0, wave: float | None = None) -> None:
    """Professor Sportington III: an original, clearly illustrated character. He can talk (mouth 0 to 1) and wave."""
    skin, tweed, white = (232, 190, 160), (108, 84, 60), (242, 240, 234)
    if wave is not None:  # the raised arm goes behind his shoulder
        shoulder = (cx + 140 * s, base - 240 * s)
        hand = (shoulder[0] + 150 * s * math.sin(0.5 + wave), shoulder[1] - 150 * s * math.cos(0.5 + wave))
        d.line((shoulder, hand), fill=tweed, width=max(int(60 * s), 4))
        d.ellipse((hand[0] - 34 * s, hand[1] - 34 * s, hand[0] + 34 * s, hand[1] + 34 * s), fill=skin)
    d.rounded_rectangle((cx - 180 * s, base - 300 * s, cx + 180 * s, base + 40 * s), radius=int(90 * s), fill=tweed)
    d.polygon([(cx - 60 * s, base - 300 * s), (cx + 60 * s, base - 300 * s), (cx, base - 150 * s)], fill=white)
    d.polygon([(cx, base - 262 * s), (cx - 52 * s, base - 292 * s), (cx - 52 * s, base - 232 * s)], fill=STYLE["amber"])
    d.polygon([(cx, base - 262 * s), (cx + 52 * s, base - 292 * s), (cx + 52 * s, base - 232 * s)], fill=STYLE["amber"])
    d.ellipse((cx - 125 * s, base - 590 * s, cx + 125 * s, base - 300 * s), fill=skin)
    d.pieslice((cx - 135 * s, base - 610 * s, cx + 135 * s, base - 370 * s), 180, 360, fill=white)
    d.ellipse((cx - 125 * s, base - 530 * s, cx + 125 * s, base - 300 * s), fill=skin)
    for side in (-1, 1):
        ex = cx + side * 52 * s
        d.ellipse((ex - 11 * s, base - 462 * s, ex + 11 * s, base - 440 * s), fill=STYLE["ink"])
        d.ellipse((ex - 40 * s, base - 490 * s, ex + 40 * s, base - 412 * s), outline=STYLE["ink"], width=max(int(7 * s), 2))
        d.arc((ex - 40 * s, base - 520 * s, ex + 40 * s, base - 470 * s), 200, 340, fill=white, width=max(int(10 * s), 3))
    d.line((cx - 12 * s, base - 452 * s, cx + 12 * s, base - 452 * s), fill=STYLE["ink"], width=max(int(6 * s), 2))
    d.chord((cx - 80 * s, base - 410 * s, cx + 80 * s, base - 340 * s), 180, 360, fill=white)
    if mouth > 0.08:  # talking: the mouth opens with how loud he is
        d.ellipse((cx - 30 * s, base - 372 * s, cx + 30 * s, base - 372 * s + (12 + 40 * min(mouth, 1)) * s), fill=(90, 30, 30), outline=STYLE["ink"], width=max(int(4 * s), 2))
    else:
        d.arc((cx - 40 * s, base - 395 * s, cx + 40 * s, base - 335 * s), 30, 150, fill=STYLE["ink"], width=max(int(6 * s), 2))


def professor(size, spec) -> Image.Image:
    img = _night(size, (32, 26, 20), (14, 12, 10))
    d, L, (w, h) = ImageDraw.Draw(img), _layout(size), size
    u = L["u"]
    # Chalkboard of X's and O's behind him
    bx0, by0, bx1, by1 = int(w * 0.04), int(L["top"] * 0.6), int(w * 0.96), int(h * 0.62)
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=int(12 * u), fill=(30, 56, 46), outline=(96, 72, 48), width=max(int(12 * u), 4))
    rng = random.Random(7)
    chalk = (212, 222, 214)
    for _ in range(9):
        x, y = rng.uniform(bx0 + 60 * u, bx1 - 60 * u), rng.uniform(by0 + 50 * u, by1 - 50 * u)
        s = 18 * u
        if rng.random() < 0.5:
            d.line((x - s, y - s, x + s, y + s), fill=chalk, width=max(int(4 * u), 2))
            d.line((x - s, y + s, x + s, y - s), fill=chalk, width=max(int(4 * u), 2))
        else:
            d.ellipse((x - s, y - s, x + s, y + s), outline=chalk, width=max(int(4 * u), 2))
    if L["vertical"]:
        cx, base, s = w * 0.5, h * 0.64, 1.0 * u  # head stays below the panel; captions sit under him
        panel = (L["margin"], L["top"], w - L["margin"], h * 0.13 + L["top"])
    else:
        cx, base, s = w * 0.78, h * 0.97, 1.35 * u
        panel = (w * 0.05, h * 0.2, w * 0.58, h * 0.8)
    _draw_professor(d, cx, base, s)
    px0, py0, px1, py1 = panel
    d.rounded_rectangle(panel, radius=int(26 * u), fill=STYLE["paper"])
    pad = 40 * u
    text_block(d, spec.get("headline", ""), SERIF, (px0 + pad, py0 + pad, px1 - px0 - 2 * pad, py1 - py0 - 2 * pad), STYLE["ink"], int(92 * u))
    return img


def scene(size, spec) -> Image.Image:
    """Stand-in for an illustration: an arena at night with no people or logos."""
    img = _night(size, (28, 22, 58), (8, 10, 22))
    d, L, (w, h) = ImageDraw.Draw(img), _layout(size), size
    rng = random.Random(spec.get("headline", ""))
    beams = Image.new("RGB", size, (0, 0, 0))
    bd = ImageDraw.Draw(beams)
    for x in (w * 0.15, w * 0.5, w * 0.85):
        spread = w * rng.uniform(0.12, 0.28)
        bd.polygon([(x, 0), (x - spread, h * 0.72), (x + spread, h * 0.72)], fill=(66, 60, 84))
    img = Image.blend(img, beams, 0.35).filter(ImageFilter.GaussianBlur(int(18 * L["u"])))
    d = ImageDraw.Draw(img)
    for _ in range(int(900 * L["u"])):  # the crowd, as points of light
        x, y = rng.uniform(0, w), rng.uniform(h * 0.62, h * 0.8)
        c = rng.randint(40, 110)
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(c, c, c + 18))
    d.rectangle((0, h * 0.8, w, h), fill=(150, 104, 62) if spec.get("sport") == "basketball" else (38, 110, 62))
    text_block(d, spec.get("headline", ""), HEAVY, (L["margin"], L["top"], w - 2 * L["margin"], (L["bottom"] - L["top"]) * 0.8), STYLE["cream"], int(150 * L["u"]))
    return img


def archive(size, spec) -> Image.Image:
    """Stand-in for an archive photo until one is cleared: a sepia record card."""
    img = scene(size, {**spec, "headline": ""}).convert("L")
    img = Image.merge("RGB", (img.point(lambda p: min(255, int(p * 1.25))), img.point(lambda p: int(p * 1.05)), img.point(lambda p: int(p * 0.8))))
    d, L, (w, h) = ImageDraw.Draw(img), _layout(size), size
    u = L["u"]
    d.rectangle((int(30 * u), int(30 * u), w - int(30 * u), h - int(30 * u)), outline=STYLE["paper"], width=max(int(10 * u), 3))
    box = (L["margin"], L["top"], w - 2 * L["margin"], (L["bottom"] - L["top"]) * 0.8)
    text_block(d, spec.get("headline", ""), SERIF, box, STYLE["paper"], int(120 * u))
    return img


RENDERERS = {
    "scoreboard": scoreboard, "chart": chart, "diagram": diagram, "text_card": text_card,
    "professor": professor, "illustration": scene, "photo": archive,
}


def printable(value):
    """Spell out characters the display fonts don't have, everywhere on a slide."""
    if isinstance(value, str):
        for glyph, plain in {"⅓": " 1/3", "⅔": " 2/3", "½": " 1/2", "¼": " 1/4", "¾": " 3/4", "⅛": " 1/8"}.items():
            value = value.replace(glyph, plain)
        return value
    if isinstance(value, list):
        return [printable(v) for v in value]
    if isinstance(value, dict):
        return {k: printable(v) for k, v in value.items()}
    return value


def render(mode: str, size: tuple[int, int], spec: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    RENDERERS[mode](size, printable(spec)).save(path, "PNG", compress_level=1)


def contact_sheet(frames: list[dict], folder: Path, out: Path, vertical: bool = False, per_row: int = 6) -> None:
    """A one-page overview of every frame for human review."""
    tw, th = (180, 320) if vertical else (320, 180)
    rows = math.ceil(len(frames) / per_row) or 1
    pad, cap = 10, 28
    sheet = Image.new("RGB", (per_row * (tw + pad) + pad, rows * (th + cap + pad) + pad), STYLE["night"])
    d = ImageDraw.Draw(sheet)
    f = font(BODY, 15)
    for i, frame in enumerate(frames):
        thumb = Image.open(folder / frame["file"]).convert("RGB").resize((tw, th))
        x, y = pad + (i % per_row) * (tw + pad), pad + (i // per_row) * (th + cap + pad)
        sheet.paste(thumb, (x, y))
        d.text((x, y + th + 4), f"{frame['beat_id']} · {frame['mode'].replace('_', ' ')} · {frame['duration']:.0f}s", font=f, fill=STYLE["muted"])
    sheet.save(out, "PNG")
