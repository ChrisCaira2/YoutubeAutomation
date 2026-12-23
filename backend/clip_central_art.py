"""Draw GTA 6 Clip Central's channel art: cd backend && ../.venv/bin/python clip_central_art.py

The look (2026-11-17): a neon sunset night, with a striped sun, palm silhouettes and a grid floor. The mark is a camera
viewfinder with a REC dot, because the channel clips live streams. "CLIP" is in the clips' own caption yellow.
All of it is drawn here in code. There's no Rockstar logo or GTA lettering, so the channel never passes for an official one.
Sizes follow YouTube Help, "Manage your channel branding". The profile picture also suits TikTok, which crops it to a circle.
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter

from studio.config import ROOT
from studio.media.visuals import font

OUT = ROOT / "assets" / "clip-central"
PROFILE = (800, 800)
WATERMARK = (150, 150)
BANNER = (2560, 1440)
SAFE = (508, 509, 2052, 931)  # YouTube's 1546 x 423 area every device shows, at 2560 wide
NIGHT, DUSK = (12, 6, 30), (58, 14, 72)
PINK, ORANGE, YELLOW = (255, 64, 129), (255, 128, 48), (255, 214, 10)  # yellow is the captions' (clipper/edit.py)
REC, WHITE, BLACK = (255, 84, 112), (255, 255, 255), (0, 0, 0)  # REC is the hub's record light
HEAVY = ("/System/Library/Fonts/Avenir Next Condensed.ttc", ("Heavy Italic", "Heavy"))
BOLD = ("/System/Library/Fonts/Avenir Next Condensed.ttc", ("Bold", "Demi Bold"))
NAME = ("GTA 6", "CLIP", "CENTRAL")
TAGLINE = "THE WILDEST GTA 6 MOMENTS FROM THE BIGGEST STREAMS"


def _mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def _sky(size, horizon, top=NIGHT, mid=DUSK, low=(150, 30, 90)):
    """Night at the top, warming to a magenta glow at the horizon."""
    w, h = size
    img = Image.new("RGB", size, top)
    d = ImageDraw.Draw(img)
    for y in range(horizon):
        t = y / horizon
        d.line((0, y, w, y), fill=_mix(top, mid, t / 0.6) if t < 0.6 else _mix(mid, low, (t - 0.6) / 0.4))
    return img


def _sun(r):
    """A sunset disc, yellow at the top to pink at the bottom, cut by stripes that widen toward the bottom."""
    size = int(2 * r)
    grad = Image.new("RGB", (size, size))
    d = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / size
        d.line((0, y, size, y), fill=_mix(YELLOW, ORANGE, t / 0.5) if t < 0.5 else _mix(ORANGE, PINK, (t - 0.5) / 0.5))
    mask = Image.new("L", (size, size), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse((0, 0, size - 1, size - 1), fill=255)
    y, gap = size * 0.52, size * 0.018
    while y < size:
        md.rectangle((0, y, size, y + gap), fill=0)
        y += gap * 2.6
        gap *= 1.28
    return grad, mask


def _paste_sun(img, cx, cy, r, glow=True):
    grad, mask = _sun(r)
    if glow:
        halo = Image.new("L", img.size, 0)
        ImageDraw.Draw(halo).ellipse((cx - r * 1.35, cy - r * 1.35, cx + r * 1.35, cy + r * 1.35), fill=150)
        img.paste(Image.new("RGB", img.size, PINK), (0, 0), halo.filter(ImageFilter.GaussianBlur(r * 0.35)))
    img.paste(grad, (int(cx - r), int(cy - r)), mask)


def _grid(img, horizon, color=PINK, step=120):
    """A glowing floor grid running to the horizon."""
    w, h = img.size
    layer = Image.new("L", img.size, 0)
    d = ImageDraw.Draw(layer)
    d.rectangle((0, horizon, w, h), fill=0)
    vx = w / 2
    for k in range(-40, 41):
        d.line((vx + k * step * 0.25, horizon, vx + k * step * 3.2, h), fill=200, width=3)
    y, gap = horizon + 6, 10
    while y < h:
        d.line((0, y, w, y), fill=200, width=3)
        y += gap
        gap *= 1.35
    floor = Image.new("RGB", (w, h - horizon), NIGHT)
    img.paste(floor, (0, horizon))
    fade = Image.new("L", img.size, 0)
    fd = ImageDraw.Draw(fade)
    for y in range(horizon, h):
        fd.line((0, y, w, y), fill=int(255 * min(1, (y - horizon) / ((h - horizon) * 0.5) + 0.25)))
    lines = Image.composite(layer, Image.new("L", img.size, 0), fade)
    img.paste(Image.new("RGB", img.size, color), (0, 0), lines.filter(ImageFilter.GaussianBlur(6)))
    img.paste(Image.new("RGB", img.size, _mix(color, WHITE, 0.4)), (0, 0), lines)
    ImageDraw.Draw(img).line((0, horizon, w, horizon), fill=_mix(PINK, WHITE, 0.5), width=4)


def _palm(d, base, height, lean, fill, scale=1.0):
    """A palm silhouette: a curved, tapering trunk and drooping fronds."""
    bx, by = base
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((bx + lean * height * t * t, by - height * t))
    for i in range(40):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        wdt = (34 - 20 * i / 40) * scale
        d.line((x0, y0, x1, y1), fill=fill, width=int(wdt))
    tx, ty = pts[-1]
    for k in range(9):
        a = math.radians(-170 + k * 20 + (8 if k % 2 else 0))
        length = height * (0.42 + 0.08 * (k % 3))
        prev = (tx, ty)
        for i in range(1, 31):
            t = i / 30
            x = tx + math.cos(a) * length * t
            y = ty + math.sin(a) * length * t + (length * 0.55) * t * t  # droop
            wdt = max(2, (26 * (1 - t) + 3) * scale)
            d.line((*prev, x, y), fill=fill, width=int(wdt))
            prev = (x, y)
    d.ellipse((tx - 18 * scale, ty - 14 * scale, tx + 18 * scale, ty + 14 * scale), fill=fill)


def _viewfinder(d, box, color, width, length):
    """Four camera corner brackets around the box."""
    x0, y0, x1, y1 = box
    for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line((cx, cy, cx + sx * length, cy), fill=color, width=width)
        d.line((cx, cy, cx, cy + sy * length), fill=color, width=width)
        d.ellipse((cx - width / 2, cy - width / 2, cx + width / 2, cy + width / 2), fill=color)


def _outlined(d, xy, text, f, fill, stroke, anchor="mm"):
    d.text(xy, text, font=f, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=BLACK)


def _circle(img):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, img.width - 1, img.height - 1), fill=255)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def mark(s=1600, background=True):
    """The channel mark: the sunset inside a viewfinder, with REC and "CC". No small words: it shows at 98 px."""
    img = _sky((s, s), int(s * 0.70)) if background else Image.new("RGB", (s, s), NIGHT)
    _paste_sun(img, s * 0.5, s * 0.56, s * 0.30)
    _grid(img, int(s * 0.70), step=int(s * 0.11))
    d = ImageDraw.Draw(img)
    # Small palms on the horizon at either side, kept clear of the "CC" and the REC dot.
    _palm(d, (s * 0.10, s * 0.74), s * 0.24, 0.25, NIGHT, scale=s / 1600 * 0.7)
    _palm(d, (s * 0.91, s * 0.74), s * 0.20, -0.25, NIGHT, scale=s / 1600 * 0.6)
    _viewfinder(d, (s * 0.19, s * 0.19, s * 0.81, s * 0.81), WHITE, int(s * 0.03), int(s * 0.13))
    r = s * 0.035
    d.ellipse((s * 0.27 - r, s * 0.28 - r, s * 0.27 + r, s * 0.28 + r), fill=REC)
    _outlined(d, (s * 0.5, s * 0.50), "CC", font(HEAVY, int(s * 0.36)), YELLOW, int(s * 0.022))
    return img


def profile():
    return _circle(mark().resize(PROFILE, Image.LANCZOS))


def watermark():
    """The video watermark: the same mark, small and round."""
    return _circle(mark().resize(WATERMARK, Image.LANCZOS))


def banner():
    w, h = BANNER
    horizon = 1010
    img = _sky(BANNER, horizon)
    d = ImageDraw.Draw(img)
    rng = random.Random(6)
    for _ in range(320):  # stars, faint near the glow
        x, y = rng.uniform(0, w), rng.uniform(0, horizon * 0.75)
        r = rng.choice([1, 1, 1, 2, 3])
        d.ellipse((x - r, y - r, x + r, y + r), fill=_mix((255, 220, 255), NIGHT, y / horizon * 0.8))
    _paste_sun(img, w / 2, horizon - 40, 330)
    _grid(img, horizon)
    d = ImageDraw.Draw(img)
    for base, height, lean, sc in (((150, 1240), 820, 0.35, 1.3), ((420, 1180), 600, 0.20, 1.0), ((2420, 1250), 860, -0.38, 1.35), ((2150, 1180), 560, -0.22, 0.95)):
        _palm(d, base, height, lean, NIGHT, scale=sc)

    # The name and tagline inside the safe area, over a soft dark band so they read on the sun.
    band = Image.new("L", BANNER, 0)
    ImageDraw.Draw(band).rounded_rectangle((SAFE[0] + 40, SAFE[1] + 10, SAFE[2] - 40, SAFE[3] - 10), radius=60, fill=95)
    img.paste(Image.new("RGB", BANNER, NIGHT), (0, 0), band.filter(ImageFilter.GaussianBlur(50)))
    d = ImageDraw.Draw(img)
    cx = (SAFE[0] + SAFE[2]) / 2
    size = 200
    while True:
        f = font(HEAVY, size)
        gap = size * 0.28
        widths = [d.textlength(word, font=f) for word in NAME]
        total = sum(widths) + gap * (len(NAME) - 1)
        if total <= SAFE[2] - SAFE[0] - 200:
            break
        size -= 4
    x, y = cx - total / 2, SAFE[1] + 195
    for word, wd in zip(NAME, widths):
        _outlined(d, (x, y), word, f, YELLOW if word == "CLIP" else WHITE, int(size * 0.07), anchor="lm")
        x += wd + gap
    _viewfinder(d, (cx - total / 2 - 70, SAFE[1] + 30, cx + total / 2 + 70, SAFE[1] + 325), WHITE, 10, 70)
    r = 16
    rx, ry = cx - total / 2 - 20, SAFE[1] + 68  # above the title, clear of the letters
    d.ellipse((rx - r, ry - r, rx + r, ry + r), fill=REC)
    d.text((rx + 30, ry), "REC", font=font(BOLD, 40), fill=WHITE, anchor="lm")
    tag = font(BOLD, 52)
    while d.textlength(TAGLINE, font=tag) > SAFE[2] - SAFE[0] - 160:
        tag = font(BOLD, tag.size - 2)
    _outlined(d, (cx, SAFE[1] + 380), TAGLINE, tag, WHITE, 4)
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    profile().save(OUT / "profile.png", optimize=True)
    watermark().save(OUT / "watermark.png", optimize=True)
    banner().save(OUT / "banner.png", optimize=True)
    print(f"Wrote the profile picture, watermark and banner to {OUT}")


if __name__ == "__main__":
    main()
