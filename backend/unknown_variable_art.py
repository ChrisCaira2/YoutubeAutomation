"""Draw The Unknown Variable's profile picture, banner and video watermark: python unknown_variable_art.py

The mark is a question mark whose dot is the Earth. The banner is a street of identical houses where one has left the
ground, drawn by FLUX on this Mac (art/art1.png). Sizes follow YouTube Help, "Manage your channel branding".
"""
import os

os.environ.setdefault("STUDIO_WORKSPACE", "whatif")

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from studio.config import ROOT
from studio.media.visuals import HEAVY, font

OUT = ROOT / "assets" / "unknown-variable"
ITALIC = "/System/Library/Fonts/Supplemental/Georgia Bold Italic.ttf"
CREAM, ORANGE, NAVY = (250, 244, 232), (255, 150, 46), (7, 18, 42)
BANNER, SAFE = (2560, 1440), (508, 509, 2052, 931)  # every device shows the safe area
TAGLINE = "Change one thing. Follow everything."


SEA = (52, 152, 206)
# Rough coastlines as (longitude, latitude): Africa, Europe with western Asia, Arabia, Madagascar
LAND = [
    [(-6, 35), (10, 37), (11, 33), (20, 31), (32, 31), (35, 27), (37, 20), (43, 12), (51, 12), (47, 4), (40, -3), (40, -15), (35, -20), (35, -25), (31, -30),
     (26, -34), (18, -34), (15, -27), (12, -17), (13, -8), (9, -1), (9, 4), (4, 6), (-8, 4), (-13, 8), (-17, 14), (-17, 21), (-10, 30)],
    [(-9, 37), (-9, 43), (-1, 44), (-4, 48), (4, 52), (9, 55), (20, 55), (30, 60), (45, 62), (60, 60), (62, 45), (50, 37), (36, 36), (27, 37), (26, 41), (22, 37), (19, 41),
     (13, 45), (17, 40), (15, 38), (9, 44), (3, 42), (-2, 37)],
    [(35, 31), (47, 30), (51, 25), (59, 22), (52, 16), (44, 13), (39, 21)],
    [(49, -13), (50, -16), (47, -25), (44, -24), (44, -17)],
]
MARK = 1600  # the mark is drawn at this size, then shrunk, so edges stay clean


def _on_globe(lon: float, lat: float, r: int) -> tuple[float, float]:
    """Where a place falls on a globe seen from above Africa."""
    lon, lat, tilt = np.radians(lon - 20), np.radians(lat), np.radians(8)
    return r * (1 + np.cos(lat) * np.sin(lon)), r * (1 - (np.cos(tilt) * np.sin(lat) - np.sin(tilt) * np.cos(lat) * np.cos(lon)))


def _question() -> tuple[Image.Image, Image.Image, Image.Image]:
    """The mark as three masks: the hook of a question mark, and the Earth that is its dot, as sea and land."""
    big = Image.new("L", (2400, 2400), 0)
    ImageDraw.Draw(big).text((500, 300), "?", font=font(HEAVY, 1500), fill=255)
    rows = (np.array(big) > 128).any(axis=1)
    start = int(np.argmax(rows))
    big.paste(0, (0, start + int(np.argmin(rows[start:])), 2400, 2400))  # drop the font's own dot
    big = big.crop(big.getbbox())
    big = big.resize((round(big.width * 790 / big.height), 790), Image.LANCZOS)
    foot = np.flatnonzero(np.array(big)[-12] > 128)
    left = (MARK - big.width) // 2
    x, y, r = left + int(foot[0] + foot[-1]) // 2, 1236, 190
    hook = Image.new("L", (MARK, MARK), 0)
    hook.paste(big, (left, 170))
    sea = Image.new("L", (MARK, MARK), 0)
    ImageDraw.Draw(sea).ellipse((x - r, y - r, x + r, y + r), fill=255)
    land = Image.new("L", (r * 2, r * 2), 0)
    for outline in LAND:
        ImageDraw.Draw(land).polygon([_on_globe(lon, lat, r) for lon, lat in outline], fill=255)
    land = land.filter(ImageFilter.GaussianBlur(5)).point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.GaussianBlur(1.5))
    placed = Image.new("L", (MARK, MARK), 0)
    placed.paste(land, (x - r, y - r))
    return hook, sea, ImageChops.multiply(placed, sea)


def _paint(img: Image.Image) -> Image.Image:
    hook, sea, land = _question()
    img.paste(CREAM, mask=hook)
    img.paste(SEA, mask=sea)
    img.paste(ORANGE, mask=land)
    return img


def profile() -> Image.Image:
    y, x = np.mgrid[0:MARK, 0:MARK] / MARK
    glow = np.clip(1 - np.hypot(x - 0.5, y - 0.6) / 0.75, 0, 1)[..., None]
    back = Image.fromarray((np.array(NAVY) * (1 - glow) + np.array((18, 74, 100)) * glow).astype("uint8"))
    return _paint(back).resize((800, 800), Image.LANCZOS)


def watermark() -> Image.Image:
    hook, sea, _ = _question()
    shape = ImageChops.lighter(hook, sea).filter(ImageFilter.MaxFilter(41))
    img = _paint(Image.new("RGB", (MARK, MARK), NAVY))
    img.putalpha(shape)
    return img.crop((60, 60, 1540, 1540)).resize((150, 150), Image.LANCZOS)


def banner() -> Image.Image:
    w, h = BANNER
    art = Image.open(OUT / "art" / "art1.png").convert("RGB")
    scale = 1700 / art.width
    art = art.resize((1700, round(art.height * scale)), Image.LANCZOS)
    left, top = (w - art.width) // 2, 258  # the floating house and the street both land inside the safe area
    pixels = np.pad(np.array(art), ((top, h - top - art.height), (left, w - left - art.width), (0, 0)), mode="reflect").astype(float)
    fade = np.clip((np.abs(np.arange(w) - w / 2) - 780) / 500, 0, 1)[None, :, None] * 0.6
    pixels = pixels * (1 - fade) + np.array(NAVY) * fade
    rows = np.arange(h)  # only TVs show this much height: fade the mirrored sky and road into plain color
    for amount, color in ((np.clip((top + 90 - rows) / 90, 0, 1), pixels[top + 90:top + 120].mean(axis=(0, 1))), (np.clip((rows - 960) / 200, 0, 1), np.array(NAVY) * 0.6)):
        pixels = pixels * (1 - amount[:, None, None]) + color * amount[:, None, None]
    img = Image.fromarray(pixels.astype("uint8"))
    d = ImageDraw.Draw(img)
    x, y, size = 1395, 545, 92
    for line, color in (("THE UNKNOWN", CREAM), ("VARIABLE", ORANGE)):
        d.text((x + 3, y + 4), line, font=font(HEAVY, size), fill=NAVY)
        d.text((x, y), line, font=font(HEAVY, size), fill=color)
        y += size
    assert x + d.textlength("THE UNKNOWN", font=font(HEAVY, size)) < SAFE[2]
    f = ImageFont.truetype(ITALIC.replace("Bold Italic", "Italic"), 35)
    d.text((x, y + 14), TAGLINE, font=f, fill=(196, 214, 226))
    assert x + d.textlength(TAGLINE, font=f) < SAFE[2]
    return img


if __name__ == "__main__":
    profile().save(OUT / "profile.png")
    watermark().save(OUT / "watermark.png")
    banner().save(OUT / "banner.png")
    for name in ("profile", "watermark", "banner"):
        print(name, (OUT / f"{name}.png").stat().st_size // 1024, "KB")
