"""Each video gets its own look: the team's colors, plus a format that changes from one topic to the next.

Research suggests the colors, and code makes them safe: whatever it picks, text stays readable.
A theme is plain JSON, carried on every slide, so a later re-render looks the same.
"""
from ..config import VISUAL_STYLE

LIGHT_PAPER = (247, 246, 241)
BLACK, WHITE = (0, 0, 0), (255, 255, 255)
FONTS = {
    "condensed": ("/System/Library/Fonts/Avenir Next Condensed.ttc", ("Heavy", "Bold")),
    "slab": ("/System/Library/Fonts/Supplemental/Rockwell.ttc", ("Bold",)),
    "din": ("/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf", ()),
    "futura": ("/System/Library/Fonts/Supplemental/Futura.ttc", ("Condensed ExtraBold",)),
    "rounded": ("/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf", ()),
}
# No graph-paper grid: the owner saw it on the Red Sox video and it has nothing to do with any team. Older themes keep theirs.
TEXTURES = ("plain", "pinstripes", "diagonal")
# Rotated by topic, so a video's Shorts match it and the next topic looks different.
FORMATS = [{"side": "right", "corner": 1.0}, {"side": "left", "corner": 0.0}, {"side": "right", "corner": 2.0}, {"side": "left", "corner": 1.0}]


def rgb(value: str) -> tuple[int, int, int]:
    text = value.strip().lstrip("#")
    if len(text) != 6:
        raise ValueError(f"not a color: {value}")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def luminance(color: tuple[int, int, int]) -> float:
    channels = [(c / 255) / 12.92 if c / 255 <= 0.03928 else (((c / 255) + 0.055) / 1.055) ** 2.4 for c in color]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def mix(a: tuple[int, int, int], b: tuple[int, int, int], share_of_b: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * share_of_b) for x, y in zip(a, b))


def readable(color: tuple[int, int, int], on: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
    """The nearest version of a color that reads on the given background: team colors stay, within reason."""
    target = BLACK if luminance(on) > 0.4 else WHITE
    for step in range(21):
        tried = mix(color, target, step / 20)
        if contrast(tried, on) >= ratio:
            return tried
    return target


def against(color: tuple[int, int, int], on: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
    """The version of a color nearest the original that reads on this background, going lighter or darker."""
    for step in range(21):
        for target in (BLACK, WHITE):
            tried = mix(color, target, step / 20)
            if contrast(tried, on) >= ratio:
                return tried
    return WHITE if contrast(WHITE, on) > contrast(BLACK, on) else BLACK


def on_color(bg: tuple[int, int, int]) -> tuple[int, int, int]:
    return (255, 255, 255) if contrast(WHITE, bg) >= contrast(BLACK, bg) else (12, 14, 18)


def _colorful(color: tuple[int, int, int]) -> bool:
    return max(color) - min(color) > 60


def _feature(bg: tuple[int, int, int], other: tuple[int, int, int]) -> dict:
    """A second palette on the team's other color, so the video can't be mistaken for anyone else's."""
    text = on_color(bg)
    pop = against(other, bg, 3.0)
    return {"ink": list(bg), "panel": list(mix(bg, text, 0.12)), "text": list(text), "accent": list(text), "second": list(mix(text, bg, 0.35)),
            "emphasis": list(pop), "muted": list(mix(text, bg, 0.2)), "track": list(mix(bg, text, 0.22)), "line": list(mix(bg, text, 0.1)), "band": list(other)}


def _safe(value: str | None, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    try:
        return rgb(value) if value else fallback
    except ValueError:
        return fallback


def build(look: dict | None, topic_id: int | None = None) -> dict | None:
    """The slide palette and format for one video. No look means the channel's standard slides."""
    if not look:
        return None
    primary = _safe(look.get("primary"), (20, 40, 80))
    secondary = _safe(look.get("secondary"), (200, 200, 200))
    highlight = _safe(look.get("highlight"), None) if look.get("highlight") else None
    if look.get("background") == "light":
        bg = LIGHT_PAPER
        text = readable(primary, bg, 9.0)
        accent = readable(primary, bg, 4.5)
        second = readable(mix(secondary, bg, 0.1), bg, 2.6)
        panel, track = mix(bg, text, 0.07), mix(bg, text, 0.15)
    else:
        bg = primary
        while contrast(bg, WHITE) < 9.0:
            bg = mix(bg, BLACK, 0.12)
        text = (248, 246, 240)
        # The accent fills bars and sets big numbers, so it needs less contrast than body text. Asking for more turned Red Sox red pink.
        accent = readable(secondary, bg, 3.0)
        second = readable(mix(text, bg, 0.55), bg, 2.6)  # a neutral beside the team's color, not a muddy mix of it
        panel, track = mix(bg, text, 0.09), mix(bg, text, 0.18)
    emphasis = readable(highlight, bg, 4.5) if highlight else accent
    if contrast(emphasis, text) < 1.6:  # white emphasis in cream text can't be seen
        emphasis = accent
    muted = readable(mix(text, bg, 0.3), bg, 4.5)
    muted = readable(muted, panel, 4.5)
    chosen = FORMATS[(topic_id or 0) % len(FORMATS)]
    texture = look.get("texture") if look.get("texture") in TEXTURES else "plain"
    font = look.get("font") if look.get("font") in FONTS else "condensed"
    cartoon = VISUAL_STYLE == "cartoon"
    if cartoon:
        font, texture = "rounded", "plain"
    dark_end = primary if look.get("background") == "light" or luminance(primary) < 0.2 else mix(primary, BLACK, 0.55)
    while contrast(dark_end, WHITE) < 9.0:
        dark_end = mix(dark_end, BLACK, 0.12)
    light = look.get("background") == "light"
    pop = (250, 248, 242) if light else readable(emphasis, dark_end, 7.0)
    other = readable(secondary, dark_end, 7.0) if light else (250, 248, 242)
    return {
        "name": look.get("team") or "Team colors",
        "ink": list(bg), "panel": list(panel), "text": list(text), "accent": list(accent), "second": list(second),
        "emphasis": list(emphasis), "muted": list(muted), "track": list(track),
        "band": list(secondary if contrast(secondary, bg) >= 1.5 else primary), "on_accent": list(on_color(secondary if contrast(secondary, bg) >= 1.5 else primary)),
        "feature": _feature(primary, secondary) if light and contrast(primary, bg) >= 3 else _feature(secondary, primary) if not light and _colorful(secondary) else None,
        "style": VISUAL_STYLE, "us": [list(primary), list(secondary)],
        "them": [list(_safe(look.get("opponent_primary"), (214, 214, 210))), list(_safe(look.get("opponent_secondary"), (70, 72, 80)))],
        "line": list(mix(bg, text, 0.13)), "texture": texture, "font": font, "side": chosen["side"], "corner": 2.5 if cartoon else chosen["corner"],
        "thumb": {"top": list(dark_end), "bottom": list(mix(dark_end, BLACK, 0.45)), "big": list(pop), "strip": list(pop), "small": list(other), "strip_ink": list(mix(dark_end, BLACK, 0.3))},
    }


def attach(board: dict, theme: dict | None) -> dict:
    """Put the theme on every slide, so a re-render months later looks the same."""
    if not theme:
        return board
    return {**board, "frames": [{**f, "spec": {**f["spec"], "theme": theme}} for f in board["frames"]]}
