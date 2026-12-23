"""Draw Viral Vice City's channel art: cd backend && ../.venv/bin/python viral_vice_city_art.py

The look (2026-11-18): Miami at golden hour, a second GTA 6 clip account that mustn't look like GTA 6 Clip Central.
Clip Central is a neon night with a grid; this one is a hot-pink and aqua sunset over the sea, with art deco towers
on the shore. The mark is a pink play button with a palm leaning across it and an arrow going up: clips that blow up.
The lettering is Futura in neon-sign colours, not a script, so it never passes for Rockstar's own Vice City logo.
Sizes follow YouTube Help, "Manage your channel branding". The profile picture also suits TikTok's circle.
"""
import random

from PIL import Image, ImageDraw, ImageFilter

from clip_central_art import _circle, _mix, _palm
from studio.config import ROOT
from studio.media.visuals import font

OUT = ROOT / "assets" / "viral-vice-city"
PROFILE = (800, 800)
WATERMARK = (150, 150)
BANNER = (2560, 1440)
SAFE = (508, 509, 2052, 931)  # YouTube's 1546 x 423 area every device shows, at 2560 wide
PINK, AQUA, WHITE = (255, 46, 147), (0, 224, 255), (255, 255, 255)
VIOLET, NAVY, PEACH, GOLD = (86, 28, 140), (14, 10, 40), (255, 150, 110), (255, 205, 90)
SEA, SEA_DEEP = (0, 120, 160), (8, 30, 70)
TITLE = ("/System/Library/Fonts/Supplemental/Futura.ttc", ("Condensed ExtraBold", "Bold"))
SUB = ("/System/Library/Fonts/Supplemental/Futura.ttc", ("Medium", "Bold"))
TAGLINE = "THE GTA 6 CLIPS EVERYONE'S TALKING ABOUT"


def _gradient(size, stops):
    """A vertical gradient through (position 0-1, colour) stops."""
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            if p0 <= t <= p1:
                d.line((0, y, w, y), fill=_mix(c0, c1, (t - p0) / max(p1 - p0, 1e-6)))
                break
    return img


def _glow(img, draw_fn, color, blur, strength=255):
    """Draw a shape as a soft neon glow (draw_fn draws onto an L mask)."""
    mask = Image.new("L", img.size, 0)
    draw_fn(ImageDraw.Draw(mask), strength)
    img.paste(Image.new("RGB", img.size, color), (0, 0), mask.filter(ImageFilter.GaussianBlur(blur)))


def _sea(img, horizon, sun_x, sun_r):
    """The sea below the horizon, with the sun's reflection broken into shimmering bars."""
    w, h = img.size
    img.paste(_gradient((w, h - horizon), [(0, SEA), (0.35, SEA_DEEP), (1, NAVY)]), (0, horizon))
    d = ImageDraw.Draw(img)
    rng = random.Random(3)
    y, gap = horizon + 4, 5
    while y < h:
        spread = sun_r * (0.6 + (y - horizon) / (h - horizon) * 1.8)
        for _ in range(3):
            cx = sun_x + rng.uniform(-spread * 0.5, spread * 0.5)
            half = rng.uniform(0.15, 0.5) * spread
            d.line((cx - half, y, cx + half, y), fill=_mix(GOLD, PINK, min((y - horizon) / (h - horizon) * 1.6, 1)), width=max(2, int(gap * 0.45)))
        y += gap
        gap *= 1.12
    for k in range(40):  # aqua wave lines across the sea
        yy = horizon + 10 + (h - horizon) * (k / 40) ** 1.6
        x0 = rng.uniform(0, w)
        d.line((x0, yy, x0 + rng.uniform(40, 220) * (1 + k / 20), yy), fill=_mix(AQUA, SEA_DEEP, 0.55), width=2)


def _sun(img, cx, cy, r):
    _glow(img, lambda d, s: d.ellipse((cx - r * 1.7, cy - r * 1.7, cx + r * 1.7, cy + r * 1.7), fill=170), PINK, r * 0.5)
    disc = _gradient((int(2 * r), int(2 * r)), [(0, GOLD), (0.55, PEACH), (1, PINK)])
    mask = Image.new("L", disc.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, disc.width - 1, disc.height - 1), fill=255)
    img.paste(disc, (int(cx - r), int(cy - r)), mask)


def _skyline(img, horizon, x0, x1, scale, seed):
    """Art deco towers on the shore: stepped tops, a spire or two, neon trim along each roofline."""
    d = ImageDraw.Draw(img)
    rng = random.Random(seed)
    x = x0
    trims = []
    while x < x1:
        bw = rng.uniform(60, 150) * scale
        bh = rng.uniform(90, 300) * scale
        top = horizon - bh
        d.rectangle((x, top, x + bw, horizon), fill=NAVY)
        steps = rng.choice([0, 1, 2])
        for s in range(steps):  # stepped crown
            inset = bw * 0.18 * (s + 1)
            rise = 22 * scale * (s + 1)
            d.rectangle((x + inset, top - rise, x + bw - inset, top), fill=NAVY)
        crown = top - 22 * scale * steps
        if rng.random() < 0.3:
            mid = x + bw / 2
            d.line((mid, crown, mid, crown - 60 * scale), fill=NAVY, width=max(3, int(6 * scale)))
        trims.append((x + bw * 0.12, top + 10 * scale, x + bw * 0.88, rng.choice([PINK, AQUA])))
        for wy in range(int(top + 30 * scale), int(horizon - 10), int(26 * scale)):  # a few lit windows
            for wx in range(int(x + 12 * scale), int(x + bw - 14 * scale), int(22 * scale)):
                if rng.random() < 0.18:
                    d.rectangle((wx, wy, wx + 8 * scale, wy + 10 * scale), fill=_mix(GOLD, NAVY, 0.25))
        x += bw + rng.uniform(4, 30) * scale
    for a, y, b, color in trims:
        _glow(img, lambda m, s, a=a, y=y, b=b: m.line((a, y, b, y), fill=s, width=int(10 * scale)), color, 8 * scale)
        ImageDraw.Draw(img).line((a, y, b, y), fill=_mix(color, WHITE, 0.45), width=max(2, int(4 * scale)))


def _neon_text(img, xy, text, f, color, anchor="mm", glow=18, core=0.55):
    """Lettering like a neon sign: a wide glow, the colour, and a pale hot core."""
    _glow(img, lambda d, s: d.text(xy, text, font=f, fill=s, anchor=anchor, stroke_width=int(f.size * 0.06), stroke_fill=s), color, glow)
    d = ImageDraw.Draw(img)
    d.text(xy, text, font=f, fill=color, anchor=anchor, stroke_width=int(f.size * 0.035), stroke_fill=color)
    d.text(xy, text, font=f, fill=_mix(color, WHITE, core), anchor=anchor)


def _play(img, cx, cy, r, scale):
    """The mark's play button: a rounded pink triangle with a white rim and an up arrow cut into it."""
    pts = [(cx - r * 0.55, cy - r * 0.78), (cx - r * 0.55, cy + r * 0.78), (cx + r * 0.85, cy)]
    _glow(img, lambda d, s: d.polygon(pts, fill=s), PINK, r * 0.25)
    d = ImageDraw.Draw(img)
    d.polygon(pts, fill=PINK)
    d.line(pts + [pts[0]], fill=WHITE, width=int(r * 0.09), joint="curve")
    for p in pts:
        d.ellipse((p[0] - r * 0.045, p[1] - r * 0.045, p[0] + r * 0.045, p[1] + r * 0.045), fill=WHITE)
    # The up arrow: going viral.
    ax, ay, s = cx - r * 0.05, cy + r * 0.05, r * 0.30
    d.line((ax - s * 0.9, ay + s * 0.7, ax - s * 0.15, ay - s * 0.05, ax + s * 0.25, ay + s * 0.3, ax + s * 0.95, ay - s * 0.45),
           fill=WHITE, width=int(r * 0.075), joint="curve")
    d.polygon([(ax + s * 1.15, ay - s * 0.65), (ax + s * 0.55, ay - s * 0.55), (ax + s * 1.05, ay - s * 0.05)], fill=WHITE)


def mark(s=1600):
    """The channel mark: the play button over a pink-and-aqua sunset sea, a palm leaning in from the left. No words: it shows at 98 px."""
    horizon = int(s * 0.66)
    img = _gradient((s, s), [(0, VIOLET), (0.35, PINK), (0.6, PEACH), (1, PEACH)])
    _sun(img, s * 0.62, horizon - s * 0.02, s * 0.17)
    _sea(img, horizon, s * 0.62, s * 0.17)
    _skyline(img, horizon, s * 0.66, s * 1.05, s / 1600 * 0.75, seed=9)
    d = ImageDraw.Draw(img)
    _palm(d, (s * 0.05, s * 1.02), s * 0.78, 0.30, NAVY, scale=s / 1600 * 1.25)
    _play(img, s * 0.50, s * 0.48, s * 0.26, s / 1600)
    return img


def profile():
    return _circle(mark().resize(PROFILE, Image.LANCZOS))


def watermark():
    return _circle(mark().resize(WATERMARK, Image.LANCZOS))


def banner():
    w, h = BANNER
    horizon = 1040
    img = _gradient(BANNER, [(0, NAVY), (0.25, VIOLET), (0.55, PINK), (0.72, PEACH), (1, PEACH)])
    d = ImageDraw.Draw(img)
    rng = random.Random(5)
    for _ in range(160):  # the first stars, high up only
        x, y = rng.uniform(0, w), rng.uniform(0, horizon * 0.35)
        r = rng.choice([1, 1, 2])
        d.ellipse((x - r, y - r, x + r, y + r), fill=_mix(WHITE, VIOLET, y / (horizon * 0.35)))
    _sun(img, w / 2, horizon - 60, 300)
    _sea(img, horizon, w / 2, 300)
    _skyline(img, horizon, -40, 760, 1.0, seed=4)
    _skyline(img, horizon, 1820, w + 40, 1.0, seed=7)
    d = ImageDraw.Draw(img)
    for base, height, lean, sc in (((120, 1460), 1050, 0.32, 1.5), ((300, 1440), 700, 0.12, 1.1), ((2450, 1460), 1080, -0.34, 1.55), ((2270, 1440), 680, -0.14, 1.05)):
        _palm(d, base, height, lean, NAVY, scale=sc)

    # The name inside the safe area, over a soft dark band so the neon reads on the sunset.
    band = Image.new("L", BANNER, 0)
    ImageDraw.Draw(band).rounded_rectangle((SAFE[0] + 60, SAFE[1] + 20, SAFE[2] - 60, SAFE[3] - 20), radius=80, fill=115)
    img.paste(Image.new("RGB", BANNER, NAVY), (0, 0), band.filter(ImageFilter.GaussianBlur(60)))
    cx = (SAFE[0] + SAFE[2]) / 2
    _neon_text(img, (cx, SAFE[1] + 110), "VIRAL", font(TITLE, 150), AQUA, glow=16)
    big = 230
    while ImageDraw.Draw(img).textlength("VICE CITY", font=font(TITLE, big)) > SAFE[2] - SAFE[0] - 220:
        big -= 4
    _neon_text(img, (cx, SAFE[1] + 265), "VICE CITY", font(TITLE, big), PINK, glow=22)
    tag = font(SUB, 46)
    d = ImageDraw.Draw(img)
    while d.textlength(TAGLINE, font=tag) > SAFE[2] - SAFE[0] - 240:
        tag = font(SUB, tag.size - 2)
    d.text((cx, SAFE[1] + 400), TAGLINE, font=tag, fill=WHITE, anchor="mm")
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    profile().save(OUT / "profile.png", optimize=True)
    watermark().save(OUT / "watermark.png", optimize=True)
    banner().save(OUT / "banner.png", optimize=True)
    print(f"Wrote the profile picture, watermark and banner to {OUT}")


if __name__ == "__main__":
    main()
