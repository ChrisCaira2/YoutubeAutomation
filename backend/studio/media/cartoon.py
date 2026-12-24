"""Cartoon scenes: faceless figures in team colors act out what the narrator describes, on a drawn stadium.

The owner chose this look on 2026-11-07 over real photos. Figures never have faces, names or real
uniforms, so no one's likeness is drawn. Positions use the same named spots as play diagrams, seen
from the stands instead of from above, and a scene moves for its whole time on screen.
"""
import math
import random

from PIL import Image, ImageDraw

from . import football, slides, visuals
from .slides import SPOTS, at, rich

OUTLINE = (22, 24, 32)
SKIN = (205, 160, 120)
ACTIONS = ("stand", "run", "throw", "catch", "kick", "swing", "tackle", "celebrate", "slump")
BALL_ACTIONS = {"throw", "kick", "swing"}  # the ball flies from where they stand to the other spot
MOVE_ACTIONS = {"run", "tackle"}  # the figure itself goes from one spot to the other
ACTION_SECONDS = 1.6
NEUTRAL = ((214, 214, 210), (70, 72, 80))
GROUND = {"basketball": (196, 146, 92), "hockey": (226, 236, 242)}
GRASS = (62, 140, 72)


def _view(g: dict, focus: list[tuple[float, float]], zoom: float | None = None) -> dict:
    """A camera on the action: it centers on where the players are and zooms in until they fill the frame."""
    top = g["h"] * (0.36 if g["vertical"] else 0.42)
    bottom = g["y1"] if g["vertical"] else g["h"] * 0.97
    xs = [x for x, _ in focus] or [0.5]
    span = max(xs) - min(xs)
    zoom = zoom or min(max(0.8 / (span + 0.12), 1.4), 3.0)  # closer than this and the field stops reading as a field
    return {"top": top, "bottom": bottom, "cx": g["w"] / 2, "focus": (max(xs) + min(xs)) / 2,
            "width": g["w"] * (1.25 if g["vertical"] else 1.05) * zoom}


def project(view: dict, x: float, y: float) -> tuple[float, float, float]:
    """A spot on the flat field (0-1 across, 0 far to 1 near) to a screen point and a size, nearer is bigger."""
    scale = 0.5 + 0.5 * y
    return view["cx"] + (x - view["focus"]) * view["width"] * scale, view["top"] + (view["bottom"] - view["top"]) * y, scale


def _sky(img: Image.Image, view: dict, seconds: float, us: tuple, them: tuple, seed: str) -> None:
    d = ImageDraw.Draw(img)
    w, top = img.width, view["top"]
    for y in range(int(top)):  # night sky fading toward the lights
        share = y / max(top, 1)
        d.line((0, y, w, y), fill=tuple(int(a + (b - a) * share) for a, b in zip(slides.INK, (40, 46, 70))))
    rng = random.Random(seed)
    stand_top = top * 0.55
    d.polygon([(0, top), (0, stand_top), (w, stand_top - top * 0.08), (w, top)], fill=(34, 38, 52), outline=OUTLINE)
    size = max(int(w / 140), 3)
    for row in range(5):  # the crowd: heads in both teams' colors, bobbing as the moment plays
        y = stand_top + (top - stand_top) * (row + 0.6) / 5.5
        for col in range(int(w / (size * 2.6))):
            x = col * size * 2.6 + rng.uniform(-size, size)
            color = rng.choice([us[0], us[0], them[0], (220, 214, 200), (150, 150, 160)])
            bob = abs(math.sin(seconds * 6 + rng.uniform(0, 6))) * size * (1.2 if color == us[0] else 0.5)
            d.ellipse((x - size, y - size - bob, x + size, y + size - bob), fill=color)
    for x in (w * 0.08, w * 0.92):  # light towers
        d.rectangle((x - size * 0.6, stand_top * 0.25, x + size * 0.6, stand_top), fill=(60, 64, 80))
        d.rounded_rectangle((x - size * 5, stand_top * 0.12, x + size * 5, stand_top * 0.3), radius=size, fill=(250, 244, 210), outline=OUTLINE, width=max(size // 3, 1))


class EndZone:
    """Football from behind the end zone the play is heading for, as the owner asked (2026-11-07).

    Spots run along the field (own goal to the other team's goal), so the length of the field
    becomes the camera's depth and its width runs across the screen.
    """

    def __init__(self, xs: list[float]):
        self.near = 1.0 if sum(xs) / len(xs) >= 0.5 else 0.0  # the camera sits behind whichever goal the action is nearer
        nearest, farthest = (max(xs), min(xs)) if self.near else (min(xs), max(xs))
        # A long lens from behind the goal: the nearest player stands just in front of the camera, wherever the play is.
        self.anchor = min(nearest + 0.07, 1.0) if self.near else max(nearest - 0.07, 0.0)
        self.length = max(abs(self.anchor - farthest) / 0.75, 0.25)

    @classmethod
    def behind(cls, los: float, up: bool, far: float) -> "EndZone":
        """Behind the offense, looking down the field the way the play goes, like the All-22 end zone film."""
        view = cls.__new__(cls)
        view.near = 0.0 if up else 1.0
        view.anchor = los - (12 if up else -12) * football.YARD_X
        view.length = max(abs(view.anchor - far) / 0.8, 0.22)
        return view

    def place(self, spot: tuple[float, float]) -> tuple[float, float]:
        x, y = spot
        ahead = (self.anchor - x) if self.near else (x - self.anchor)  # signed: behind the camera stays behind it
        return (y if self.near else 1 - y), 1.0 - ahead / self.length

    def lines(self) -> list[float]:
        """Yard lines as depths on screen, nearest first."""
        marks = [0.05 + 0.09 * i for i in range(11)]
        return [d for d in (self.place((m, 0))[1] for m in marks) if -0.05 <= d <= 1.08]


def _field(d, view: dict, surface: str, u: float, end_zone: EndZone | None = None) -> None:
    d.rectangle((0, view["top"], view["cx"] * 2, view["bottom"] + view["top"]), fill=tuple(int(c * 0.8) for c in GROUND.get(surface, GRASS)))  # beyond the lines
    corners = [project(view, x, y)[:2] for x, y in ((-0.05, 0), (1.05, 0), (1.05, 1.08), (-0.05, 1.08))]
    d.polygon(corners, fill=GROUND.get(surface, GRASS), outline=OUTLINE)
    lw = max(int(5 * u), 2)
    line = (246, 246, 240)
    seg = lambda a, b, color=line: d.line((project(view, *a)[:2], project(view, *b)[:2]), fill=color, width=lw)  # noqa: E731
    if surface == "football" and end_zone:
        for goal_line, end_line in ((0.05, 0.0), (0.95, 1.0)):  # both end zones in the darker grass, wherever they fall
            near_d, far_d = sorted(end_zone.place((x, 0))[1] for x in (goal_line, end_line))
            if far_d > -0.1 and near_d < 1.1:
                a, b = max(near_d, -0.1), min(far_d, 1.1)
                d.polygon([project(view, -0.05, a)[:2], project(view, 1.05, a)[:2], project(view, 1.05, b)[:2], project(view, -0.05, b)[:2]], fill=(48, 116, 58))
        for depth in end_zone.lines():
            seg((0.0, depth), (1.0, depth))
        for x in (0.0, 1.0):  # sidelines
            seg((x, -0.05), (x, 1.08))
        for end_line in (0.0, 1.0):  # goal posts on the end lines
            depth = end_zone.place((end_line, 0))[1]
            if 0.0 <= depth <= 1.0:
                (lx, ly, sc), (rx, _, _) = project(view, 0.46, depth), project(view, 0.54, depth)
                post = (250, 204, 40)
                bar = ly - 120 * u * sc
                d.line((((lx + rx) / 2, ly), ((lx + rx) / 2, bar)), fill=post, width=max(int(6 * u * sc), 2))
                d.line(((lx, bar), (rx, bar)), fill=post, width=max(int(6 * u * sc), 2))
                for x_ in (lx, rx):
                    d.line(((x_, bar), (x_, bar - 200 * u * sc)), fill=post, width=max(int(5 * u * sc), 2))
    elif surface == "football":
        for x in (-0.05, 0.95):  # end zones in the darker grass
            d.polygon([project(view, x, 0.0)[:2], project(view, x + 0.1, 0.0)[:2], project(view, x + 0.1, 1.08)[:2], project(view, x, 1.08)[:2]], fill=(48, 116, 58))
        for i in range(11):
            x = 0.05 + 0.09 * i
            seg((x, 0.02), (x, 1.02))
    elif surface == "baseball":
        spots = SPOTS["baseball"]
        base_path = [spots[k] for k in ("home", "first", "second", "third")]
        d.polygon([project(view, *p)[:2] for p in base_path], fill=(176, 124, 80), outline=line)
        seg(spots["home"], (0.932, 0.425))
        seg(spots["home"], (0.068, 0.425))
        for p in base_path:
            x, y, s = project(view, *p)
            r = 10 * u * s
            d.rectangle((x - r, y - r * 0.6, x + r, y + r * 0.6), fill=line, outline=OUTLINE)
    elif surface == "basketball":
        seg((0.33, 0.0), (0.33, 0.45))
        seg((0.67, 0.0), (0.67, 0.45))
        seg((0.33, 0.45), (0.67, 0.45))
        hx, hy, s = project(view, *SPOTS["basketball"]["basket"])
        d.rectangle((hx - 60 * u * s, hy - 150 * u * s, hx + 60 * u * s, hy - 80 * u * s), fill=(250, 250, 250), outline=OUTLINE, width=lw)
        d.ellipse((hx - 26 * u * s, hy - 92 * u * s, hx + 26 * u * s, hy - 78 * u * s), outline=(232, 90, 40), width=lw)
    else:
        seg((0.0, 0.62), (1.0, 0.62), (200, 40, 50) if surface == "hockey" else line)
        gx, gy, s = project(view, 0.5, 0.06)
        d.rectangle((gx - 70 * u * s, gy - 60 * u * s, gx + 70 * u * s, gy), outline=line, width=lw)


def _ball(d, x: float, y: float, s: float, sport: str, size: float) -> None:
    r = size * 0.075 * s
    u = size / 160
    if sport == "football":
        d.ellipse((x - r * 1.5, y - r, x + r * 1.5, y + r), fill=(126, 72, 38), outline=OUTLINE, width=max(int(2 * u), 1))
        d.line((x - r * 0.6, y, x + r * 0.6, y), fill=(250, 250, 250), width=max(int(2 * u), 1))
    elif sport == "hockey":
        d.ellipse((x - r, y - r * 0.5, x + r, y + r * 0.5), fill=OUTLINE)
    else:
        fill = {"basketball": (232, 110, 40)}.get(sport, (250, 250, 246))
        d.ellipse((x - r, y - r, x + r, y + r), fill=fill, outline=OUTLINE, width=max(int(2 * u), 1))


def _limb(d, a: tuple, length: float, angle: float, color, width: int) -> tuple:
    b = (a[0] + length * math.sin(angle), a[1] + length * math.cos(angle))
    d.line((a, b), fill=OUTLINE, width=width + 4)
    d.line((a, b), fill=color, width=width)
    return b


def figure(d, x: float, y: float, s: float, colors: tuple, pose: str, phase: float, facing: int, sport: str, size: float) -> tuple:
    """A faceless player standing at (x, y), `size` pixels tall up close. Returns where the hands are, for the ball."""
    jersey, trim = colors
    h = size * s
    lean = {"run": 0.25, "tackle": 0.6, "slump": -0.15}.get(pose, 0.0) * facing
    lift = abs(math.sin(phase * math.pi * 4)) * h * 0.18 if pose == "celebrate" else 0
    hip = (x, y - h * 0.45 - lift)
    leg = h * 0.46
    stride = math.sin(phase * math.pi * 6) * 0.6 if pose in MOVE_ACTIONS else 0
    kick = (0.9 * facing * math.sin(min(phase, 1) * math.pi)) if pose == "kick" else 0
    width = max(int(h * 0.11), 3)
    _limb(d, hip, leg, stride * facing, OUTLINE if sport == "hockey" else (240, 240, 236), width)
    _limb(d, hip, leg, (-stride + kick) * facing if kick else -stride * facing, OUTLINE if sport == "hockey" else (240, 240, 236), width)
    neck = (hip[0] + math.sin(lean) * h * 0.42, hip[1] - math.cos(lean) * h * 0.42 + (h * 0.06 if pose == "slump" else 0))
    d.line((hip, neck), fill=OUTLINE, width=int(h * 0.3) + 4)
    d.line((hip, neck), fill=jersey, width=int(h * 0.3))
    d.ellipse((hip[0] - h * 0.15, hip[1] - h * 0.1, hip[0] + h * 0.15, hip[1] + h * 0.06), fill=trim, outline=OUTLINE, width=2)
    across = (neck[0] - math.sin(lean) * h * 0.1, neck[1] + h * 0.1)  # a stripe in the team's second color, so dark jerseys still read
    d.line((across[0] - h * 0.13, across[1], across[0] + h * 0.13, across[1]), fill=trim, width=max(int(h * 0.05), 2))
    arm, aw = h * 0.36, max(int(h * 0.09), 3)
    if pose in ("catch", "celebrate"):
        angles = (math.pi * 0.85, -math.pi * 0.85)
    elif pose == "throw":
        swing = math.pi * (1.2 - 1.6 * min(phase, 1))  # cocked back, then through
        angles = (swing * facing, -0.4 * facing)
    elif pose == "swing":
        angles = ((math.pi * 0.5 + math.pi * (0.8 - 1.4 * min(phase, 1))) * facing,) * 2
    elif pose == "tackle":
        angles = (math.pi * 0.55 * facing, math.pi * 0.45 * facing)
    elif pose == "run":
        angles = (-stride * facing, stride * facing)
    elif pose == "slump":
        angles = (0.05, -0.05)
    else:
        angles = (0.25, -0.25)
    hands = [_limb(d, neck, arm, angle, jersey, aw) for angle in angles]
    for hand in hands:
        d.ellipse((hand[0] - aw * 0.7, hand[1] - aw * 0.7, hand[0] + aw * 0.7, hand[1] + aw * 0.7), fill=SKIN, outline=OUTLINE, width=2)
    if pose == "swing":
        tip = (hands[0][0] + h * 0.45 * math.sin(angles[0] + 0.5 * facing), hands[0][1] + h * 0.45 * math.cos(angles[0] + 0.5 * facing))
        d.line((hands[0], tip), fill=(150, 104, 60), width=max(int(aw * 0.8), 3))
    head = h * 0.17
    hx, hy = neck[0] + math.sin(lean) * head, neck[1] - head * (0.6 if pose == "slump" else 1.0)
    d.ellipse((hx - head, hy - head, hx + head, hy + head), fill=SKIN, outline=OUTLINE, width=3)
    if sport in ("football", "hockey"):  # a helmet with a stripe, and no face: nobody real is drawn
        d.chord((hx - head * 1.1, hy - head * 1.15, hx + head * 1.1, hy + head * 0.9), 160, 380, fill=trim if sport == "hockey" else jersey, outline=OUTLINE, width=3)
        d.line((hx, hy - head * 1.1, hx, hy - head * 0.2), fill=trim, width=max(int(head * 0.25), 2))
    elif sport == "baseball":
        d.chord((hx - head, hy - head * 1.1, hx + head, hy + head * 0.4), 180, 360, fill=jersey, outline=OUTLINE, width=3)
        d.line((hx, hy - head * 0.3, hx + head * 1.3 * facing, hy - head * 0.3), fill=jersey, width=max(int(head * 0.3), 2))
    else:
        d.line((hx - head, hy - head * 0.4, hx + head, hy - head * 0.4), fill=trim, width=max(int(head * 0.3), 2))
    return hands[0]


def _extras(d, view: dict, sport: str, tall: float, seconds: float, us: tuple, them: tuple, seed: str) -> None:
    """The rest of the players, farther back and in shade, so a scene looks like a game and not two people on a lawn."""
    rng = random.Random(seed + "extras")
    shade = GROUND.get(sport, GRASS)
    for k in range(7):
        x = view["focus"] + rng.uniform(-0.6, 0.6) * (view["cx"] * 2) / view["width"]
        x = min(max(x, 0.03), 0.97)
        y = rng.uniform(0.12, 0.4)
        sx, sy, s = project(view, x, y)
        colors = us if k % 2 else them
        faded = tuple(tuple(int(c + (g - c) * 0.2) for c, g in zip(color, shade)) for color in colors)
        figure(d, sx, sy, s, faded, "run" if k % 3 == 0 else "stand", seconds / 3 + k, 1 if k % 2 else -1, sport, tall * 0.9)


def _progress(seconds: float, k: int) -> float:
    """How far actor k is through their action: each starts a little after the one before."""
    return min(max((seconds - 0.3 - 0.5 * k) / ACTION_SECONDS, 0.0), 1.0)


def scene(size, spec) -> Image.Image:
    """A moment the narrator describes, acted out in cartoon. Moves for its whole time on screen."""
    w, h = size
    img = Image.new("RGB", size, slides.INK)
    g = slides.grid(size)
    u = g["u"]
    t = spec.get("t", 1.0)
    seconds = t * spec.get("seconds", 4.0)
    theme = spec.get("theme") or {}
    us = tuple(map(tuple, theme.get("us", [slides.AMBER, slides.CREAM])))
    them = tuple(map(tuple, theme.get("them", NEUTRAL)))
    sport = spec.get("surface") if spec.get("surface") in SPOTS else "football"
    spots = dict(SPOTS[sport])
    actors = [a for a in spec.get("actors") or [] if a.get("from") in spots][:6]
    end_zone = None
    if sport == "football" and spec.get("formation"):
        return _play(img, g, spec, seconds, us, them)
    if sport == "football":
        end_zone = EndZone([spots[a[end]][0] for a in actors for end in ("from", "to") if a.get(end) in spots] or [0.5])
        spots = {name: end_zone.place(spot) for name, spot in spots.items()}
    view = _view(g, [(0.5, 0)], zoom=1.15) if end_zone else _view(g, [spots[a[end]] for a in actors for end in ("from", "to") if a.get(end) in spots])
    tall = min(view["width"] * 0.085, (view["bottom"] - view["top"]) * 0.62)  # sized to the zoomed field, but never up into the stands
    _sky(img, view, seconds, us, them, spec.get("headline", ""))
    d = ImageDraw.Draw(img)
    _field(d, view, sport, u, end_zone)
    _extras(d, view, sport, tall, seconds, us, them, spec.get("headline", ""))
    drawn, placed = [], {}
    for k, actor in enumerate(actors):
        # Players on the same spot stand side by side; football's spots sit mid-field, so the action comes nearer the camera.
        crowded = placed.setdefault(actor["from"], 0)
        placed[actor["from"]] += 1
        nudge = (0.045 * ((crowded + 1) // 2) * (1 if crowded % 2 else -1)) / (view["width"] / g["w"])
        if end_zone:  # most football spots are mid-field, so the players spread across its width
            nudge += (k - (len(actors) - 1) / 2) * 0.12
        start = (spots[actor["from"]][0] + nudge, min(max(spots[actor["from"]][1], 0.05), 1.0))
        end_spot = spots.get(actor.get("to") or actor["from"], spots[actor["from"]])
        end = (end_spot[0] + nudge, min(max(end_spot[1], 0.05), 1.0))
        p = _progress(seconds, k)
        action = actor.get("action") if actor.get("action") in ACTIONS else "stand"
        here = start if action not in MOVE_ACTIONS else (start[0] + (end[0] - start[0]) * p, start[1] + (end[1] - start[1]) * p)
        facing = 1 if (end[0] - start[0]) >= 0 or action not in MOVE_ACTIONS | BALL_ACTIONS else -1
        if end_zone and abs(end[0] - start[0]) < 0.02:  # running straight at or away from the camera: face the middle
            facing = 1 if start[0] < 0.5 else -1
        pose = action if (action not in MOVE_ACTIONS or p < 1) else "stand"
        if action == "catch" and p < 0.75:
            pose = "stand"
        drawn.append((here[1], here, pose, p, facing, us if actor.get("side") != "them" else them, action, start, end))
    for _, here, pose, p, facing, colors, action, start, end in sorted(drawn, key=lambda a: a[0]):  # far players first
        x, y, s = project(view, *here)
        d.ellipse((x - tall * 0.28 * s, y - tall * 0.05 * s, x + tall * 0.28 * s, y + tall * 0.05 * s), fill=(30, 60, 36) if sport not in GROUND else (120, 110, 100))
        hand = figure(d, x, y, s, colors, pose, p if pose != "celebrate" else seconds / 2, facing, sport, tall)
        if action in BALL_ACTIONS and 0 < p:
            if p < 1:  # the ball arcs to the other spot
                (ax, ay, a_s), (bx, by, b_s) = project(view, *start), project(view, *end)
                bx_, by_ = ax + (bx - ax) * p, ay + (by - ay) * p - math.sin(p * math.pi) * h * 0.3 - tall * 0.75 * a_s
                _ball(d, bx_, by_, a_s + (b_s - a_s) * p, sport, tall)
            else:
                bx, by, b_s = project(view, *end)
                _ball(d, bx, by - tall * 0.75 * b_s, b_s, sport, tall)
        elif action == "run" and sport == "football" and p > 0:
            _ball(d, hand[0], hand[1], s * 0.8, sport, tall)
    panel_h = (view["top"] * 0.5) if not g["vertical"] else g["h"] * 0.2
    pad = 30 * u
    box = (g["x0"], g["y0"] * 0.5, g["x1"], g["y0"] * 0.5 + panel_h)
    d.rounded_rectangle(box, radius=int(26 * u), fill=slides.PANEL, outline=OUTLINE, width=max(int(5 * u), 2))
    rich(d, spec.get("headline", ""), (box[0] + pad, box[1] + pad * 0.6, box[2] - box[0] - 2 * pad, box[3] - box[1] - pad * 1.2), slides.HEAVY, int(84 * u), slides.CREAM,
         spec.get("emphasis"), floor=int(22 * u), shown=at(spec, 0, 0.3))
    slides.furniture(img, g, {k: v for k, v in spec.items() if k != "source"}, brand=False)
    return img


def _headline(d, g: dict, view: dict, spec: dict) -> None:
    u = g["u"]
    panel_h = (view["top"] * 0.5) if not g["vertical"] else g["h"] * 0.2
    pad = 30 * u
    box = (g["x0"], g["y0"] * 0.5, g["x1"], g["y0"] * 0.5 + panel_h)
    d.rounded_rectangle(box, radius=int(26 * u), fill=slides.PANEL, outline=OUTLINE, width=max(int(5 * u), 2))
    rich(d, spec.get("headline", ""), (box[0] + pad, box[1] + pad * 0.6, box[2] - box[0] - 2 * pad, box[3] - box[1] - pad * 1.2), slides.HEAVY, int(84 * u), slides.CREAM,
         spec.get("emphasis"), floor=int(22 * u), shown=at(spec, 0, 0.3))


def _tag(d, x: float, y: float, text: str, size: float) -> None:
    """A name over a player's head, so viewers can follow who the narrator means."""
    f = visuals.font(slides.HEAVY, max(int(size), 10))
    w = d.textlength(text, font=f)
    box = (x - w / 2 - size * 0.4, y - size * 1.5, x + w / 2 + size * 0.4, y - size * 0.1)
    d.rounded_rectangle(box, radius=int(size * 0.5), fill=(250, 248, 240), outline=OUTLINE, width=max(int(size * 0.12), 1))
    d.text((x - w / 2, box[1] + size * 0.12), text, font=f, fill=OUTLINE)


def _play(img: Image.Image, g: dict, spec: dict, seconds: float, us: tuple, them: tuple) -> Image.Image:
    """A football play with all 22 players, from the end zone behind the offense."""
    plan = football.build(spec["formation"])
    u_ = seconds - football.SNAP
    reach = [plan["end"], plan["los"]] + [p.path[-1][1][0] for p in plan["players"]]
    far = max(reach) if plan["up"] else min(reach)
    end_zone = EndZone.behind(plan["los"], plan["up"], far)
    ball_x = football.ball_at(plan["ball"], u_)[0]
    keep = 10 * football.YARD_X  # the camera backs up to keep a runner coming its way in the picture
    end_zone.anchor = min(end_zone.anchor, ball_x - keep) if plan["up"] else max(end_zone.anchor, ball_x + keep)
    view = _view(g, [(0.5, 0)], zoom=1.15)
    tall = min(view["width"] * (0.1 if g["vertical"] else 0.07), (view["bottom"] - view["top"]) * 0.5)
    offense, defense = (us, them) if plan["up"] else (them, us)
    _sky(img, view, seconds, us, them, spec.get("headline", ""))
    d = ImageDraw.Draw(img)
    _field(d, view, "football", g["u"], end_zone)
    tags = football.named(plan, spec["formation"].get("names") or {})
    drawn = []
    for player in plan["players"]:
        x, y = player.at(u_)
        across, depth = end_zone.place((x, y))
        before = end_zone.place(player.at(u_ - 0.1))
        facing = 1 if across - before[0] >= 0 else -1
        drawn.append((depth, across, player, facing))
    heads = {}
    for depth, across, player, facing in sorted(drawn, key=lambda a: a[0]):  # far players first
        if not -0.1 <= depth <= 1.15:
            continue
        sx, sy, s = project(view, across, depth)
        d.ellipse((sx - tall * 0.25 * s, sy - tall * 0.04 * s, sx + tall * 0.25 * s, sy + tall * 0.04 * s), fill=(30, 60, 36))
        figure(d, sx, sy, s, offense if player.offense else defense, football.pose(player, plan, u_), seconds, facing, "football", tall)
        heads[player.role] = (sx, sy - tall * s * 1.05, s)
    bx, by, height = football.ball_at(plan["ball"], u_)
    across, depth = end_zone.place((bx, by))
    if -0.1 <= depth <= 1.15:
        px, py, s = project(view, across, depth)
        lift = tall * s * (0.55 + 2.2 * height)
        if plan["play"] == "strip_sack" and u_ >= 2.4:
            lift = tall * s * 0.06  # loose on the ground
        _ball(d, px, py - lift, s, "football", tall)
    for role, name in tags.items():
        if role in heads:
            hx, hy, s = heads[role]
            _tag(d, hx, hy, name, max(tall * 0.24 * s, 18 * g["u"]))
    _headline(d, g, view, spec)
    slides.furniture(img, g, {k: v for k, v in spec.items() if k != "source"}, brand=False)
    return img


def intro_line(title: str) -> str:
    """Short on purpose: viewers decide in the first seconds, so the episode's title is on the board, not read out."""
    return "Welcome to The Athletics Archive. I'm Professor Sportington III."


def intro(size, spec) -> Image.Image:
    """The Professor's welcome: he walks on, waves and talks, his mouth moving with his own voice."""
    w, h = size
    g = slides.grid(size)
    u = g["u"]
    t = spec.get("t", 1.0)
    seconds = t * spec.get("seconds", 6.0)
    img = visuals._night(size, (44, 34, 26), (16, 12, 10))
    d = ImageDraw.Draw(img)
    bx0, by0, bx1, by1 = int(w * 0.05), int(h * (0.12 if g["vertical"] else 0.08)), int(w * 0.95), int(h * (0.42 if g["vertical"] else 0.66))
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=int(16 * u), fill=(34, 62, 50), outline=(110, 80, 50), width=max(int(16 * u), 5))
    chalk = ("/System/Library/Fonts/Supplemental/Chalkduster.ttf", ())
    name = "The Athletics Archive"
    room = (bx1 - bx0) * (0.9 if g["vertical"] else 0.58)
    letters = int(len(name) * min(max((seconds - 0.4) / 1.4, 0), 1))  # written on the board as he arrives
    f = slides.sized(d, name, chalk, int(96 * u), room)
    d.text((bx0 + 50 * u, by0 + 40 * u), name[:letters], font=f, fill=(236, 240, 232))
    if seconds > 2.0:
        rich(d, spec.get("title", ""), (bx0 + 50 * u, by0 + 60 * u + f.size * 1.4, room, by1 - by0 - f.size * 1.6 - 90 * u), chalk, int(60 * u), (250, 214, 120),
             floor=int(22 * u), shown=min((seconds - 2.0) / 1.2, 1.0))
    if g["vertical"]:
        home, feet, scale = w * 0.5, g["y1"], 1.15 * u
    else:
        home, feet, scale = w * 0.8, h * 1.02, 1.45 * u
    walk = min(seconds / 0.9, 1.0)
    cx = home + (w * 0.45) * (1 - (1 - (1 - walk) ** 2 if walk < 1 else 1))
    bounce = abs(math.sin(seconds * 9)) * 10 * u if walk < 1 else 0
    mouth = spec.get("mouth") or []
    frame = int(seconds * 30)
    open_by = mouth[frame] if 0 <= frame < len(mouth) else 0.0
    wave = math.sin(seconds * 8) * 0.5 if 0.8 < seconds < 2.6 else None
    visuals._draw_professor(d, cx, feet - bounce, scale, mouth=open_by, wave=wave)
    return img


visuals.RENDERERS.update({"scene": slides._themed(scene), "intro": intro})
