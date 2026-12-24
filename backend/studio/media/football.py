"""Football plays with all 22 players: real formations, and movement shaped like the play the narrator describes.

The owner asked for player movement like Next Gen Stats (2026-11-07). That tracking isn't public for
historic games, so this is a realistic reconstruction, not anyone's exact path: a shotgun offense
against a 4-3, and each kind of play moves the way it does on a real field. Only the outcome and the
named players come from the narration.

Field units match the other scenes: x runs the length (0.05 is one goal line, 0.95 the other) and
y runs across. "us" attacks toward 0.95 and "them" toward 0.05.
"""
import math
from dataclasses import dataclass

YARD_X = 0.009  # 90 field-length units cover 100 yards
YARD_Y = 1 / 53.3
SNAP = 0.6  # seconds into the slide when the ball is snapped
PLAYS = ("pass", "incomplete", "run", "sack", "strip_sack", "interception", "punt", "field_goal")
TARGETS = ("left_wr", "right_wr", "slot", "tight_end", "running_back")
DEFENSE = {"dl0", "dl1", "dl2", "dl3", "lb0", "lb1", "lb2", "cb0", "cb1", "s0", "s1"}


@dataclass
class Player:
    role: str
    offense: bool
    path: list  # (seconds after the snap, (x, y)), in order
    name: str = ""

    def at(self, u: float) -> tuple[float, float]:
        if u <= self.path[0][0]:
            return self.path[0][1]
        for (t0, a), (t1, b) in zip(self.path, self.path[1:]):
            if u <= t1:
                k = (u - t0) / max(t1 - t0, 1e-6)
                k = k * k * (3 - 2 * k)  # players speed up and settle, they don't slide
                return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        return self.path[-1][1]

    def speed(self, u: float) -> float:
        a, b = self.at(u - 0.05), self.at(u + 0.05)
        return math.hypot((b[0] - a[0]) / YARD_X, (b[1] - a[1]) / YARD_Y) * 10  # yards per second


def to_x(yard_line: float, attacking_up: bool) -> float:
    """Yards from the offense's own goal line to a field position."""
    yard_line = min(max(yard_line, 0), 100)
    return 0.05 + 0.9 * yard_line / 100 if attacking_up else 0.95 - 0.9 * yard_line / 100


def formation(los: float, d: int) -> dict[str, tuple[float, float]]:
    """Shotgun with three receivers against a 4-3. `d` is +1 when the offense attacks up the field."""
    behind, ahead = (lambda yards: los - d * yards * YARD_X), (lambda yards: los + d * yards * YARD_X)
    spots = {f"ol{k}": (behind(0.6), 0.5 + off * YARD_Y) for k, off in enumerate((-3, -1.5, 0, 1.5, 3))}
    spots.update({"qb": (behind(5), 0.5), "running_back": (behind(5), 0.5 + 2 * YARD_Y), "tight_end": (behind(1), 0.5 + 4.5 * YARD_Y),
                  "left_wr": (behind(1), 0.1), "right_wr": (behind(1), 0.9), "slot": (behind(1), 0.74)})
    spots.update({f"dl{k}": (ahead(1), 0.5 + off * YARD_Y) for k, off in enumerate((-4, -1.5, 1.5, 4))})
    spots.update({f"lb{k}": (ahead(5), 0.5 + off * YARD_Y) for k, off in enumerate((-4, 0, 4))})
    spots.update({"cb0": (ahead(6), 0.1), "cb1": (ahead(6), 0.9), "s0": (ahead(13), 0.5 - 8 * YARD_Y), "s1": (ahead(13), 0.5 + 8 * YARD_Y)})
    return spots


def _toward(a: tuple, b: tuple, share: float) -> tuple:
    return a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share


def build(spec: dict) -> dict:
    """Every player's path, the ball's path and who is doing what, for one play."""
    up = spec.get("offense", "us") == "us"
    d = 1 if up else -1
    play = spec.get("play") if spec.get("play") in PLAYS else "pass"
    los = to_x(spec.get("yard_line", 30), up)
    end = to_x(spec.get("to_yard", spec.get("yard_line", 30) + 10), up)
    spots = formation(los, d)
    target = spec.get("target") if spec.get("target") in TARGETS else "slot"
    if play in ("punt", "field_goal"):
        spots["qb"] = (los - d * (15 if play == "punt" else 7) * YARD_X, 0.5)
        spots["running_back"] = (los - d * 9 * YARD_X, 0.5 + 0.5 * YARD_Y)
    path = {role: [(0.0, spot)] for role, spot in spots.items()}
    qb = spots["qb"]
    catch_at = (end, min(max(spots[target][1] + (0.5 - spots[target][1]) * 0.35, 0.08), 0.92))
    ball = [(0.0, spots["ol2"]), (0.25, qb)]
    events = {"throw": None, "catch": None, "down": None, "touchdown": (end >= 0.95) if up else (end <= 0.05), "fumble": None}

    for k in range(5):  # the line fires out a step and holds
        path[f"ol{k}"].append((0.5, (spots[f"ol{k}"][0] + d * 0.6 * YARD_X, spots[f"ol{k}"][1])))
    for k in range(4):
        path[f"dl{k}"].append((0.5, (spots[f"dl{k}"][0] - d * 0.4 * YARD_X, spots[f"dl{k}"][1])))

    if play in ("pass", "incomplete", "interception", "sack", "strip_sack"):
        drop = (qb[0] - d * 2.5 * YARD_X, qb[1])
        path["qb"] += [(1.0, drop)]
        for role in ("left_wr", "right_wr", "slot", "tight_end"):  # everyone runs a route; the target's ends where the ball goes
            start = spots[role]
            goal = catch_at if role == target else (start[0] + d * 14 * YARD_X, start[1] + (0.5 - start[1]) * 0.3)
            path[role] += [(1.2, _toward(start, goal, 0.45)), (2.4, goal)]
        path["running_back"] += [(0.8, (qb[0] + d * 1 * YARD_X, qb[1] + 3 * YARD_Y))]  # stays in to block
        for cb, wr in (("cb0", "left_wr"), ("cb1", "right_wr")):  # coverage trails its man by a step
            path[cb] += [(1.4, _toward(spots[cb], path[wr][1][1], 0.8)), (2.5, (path[wr][-1][1][0] + d * 1.2 * YARD_X, path[wr][-1][1][1] + 0.03))]
        for s in ("s0", "s1"):
            path[s] += [(2.5, _toward(spots[s], catch_at, 0.6))]
        for k in range(3):
            path[f"lb{k}"] += [(1.5, (spots[f"lb{k}"][0] + d * 3 * YARD_X, spots[f"lb{k}"][1]))]
        if play in ("sack", "strip_sack"):
            rusher = "dl1"
            hit = (drop[0] + d * 0.4 * YARD_X, drop[1])
            path[rusher] += [(1.9, hit)]
            path["qb"] += [(1.9, drop), (2.2, (drop[0] - d * 1.5 * YARD_X, drop[1]))]
            events["down"] = ("qb", 2.0)
            ball += [(1.0, drop), (1.9, drop)]
            if play == "strip_sack":
                loose = (drop[0] - d * 2 * YARD_X, drop[1] + 2 * YARD_Y)
                ball += [(2.4, loose)]
                path["dl2"] += [(1.4, _toward(spots["dl2"], drop, 0.7)), (2.5, loose)]
                events["fumble"] = ("dl2", 2.5)
            else:
                ball += [(2.2, path["qb"][-1][1])]
        else:
            ball += [(1.0, drop), (1.6, drop), (2.4, catch_at)]
            events["throw"] = 1.6
            if play == "interception":
                path["cb0" if target in ("left_wr", "slot") else "cb1"][-1] = (2.4, catch_at)
                thief = "cb0" if target in ("left_wr", "slot") else "cb1"
                back = (to_x(spec.get("to_yard", 30), up), catch_at[1])  # the return heads the other way
                path[thief] += [(4.2, back)]
                ball += [(4.2, back)]
                for k, chaser in enumerate((target, "qb")):  # the offense gives chase, a few steps behind
                    path[chaser] += [(4.4, (back[0] + d * (3 + 3 * k) * YARD_X, back[1] + (k - 0.5) * 6 * YARD_Y))]
                events["catch"] = (thief, 2.4)
                events["touchdown"] = (back[0] <= 0.05) if up else (back[0] >= 0.95)
            elif play == "incomplete":
                ball += [(2.8, (catch_at[0] + d * 2 * YARD_X, catch_at[1]))]
                events["down"] = None
            else:
                events["catch"] = (target, 2.4)
                if not events["touchdown"]:
                    tackler = "s0" if catch_at[1] < 0.5 else "s1"
                    path[tackler] += [(2.9, (catch_at[0] + d * 0.3 * YARD_X, catch_at[1]))]
                    events["down"] = (target, 3.0)
    elif play == "run":
        carry = [(0.5, (qb[0] + d * 0.5 * YARD_X, 0.5)), (1.2, (los, 0.5 + 1.5 * YARD_Y)), (3.0, (end, 0.5 + 3 * YARD_Y))]
        path["running_back"] += carry
        ball += [(0.5, carry[0][1])] + carry[1:]
        for k, role in enumerate(("lb0", "lb1", "lb2", "s0", "s1", "cb0", "cb1")):  # the defense closes on the ball
            path[role] += [(3.0, _toward(spots[role], (end + d * (0.8 + k * 0.3) * YARD_X, 0.5 + 3 * YARD_Y), 0.85))]
        path["qb"] += [(0.8, (qb[0], qb[1] - 1 * YARD_Y))]
        if not events["touchdown"]:
            events["down"] = ("running_back", 3.0)
        events["catch"] = ("running_back", 0.5)
    else:  # kicks: the ball goes long and the coverage runs after it
        kicked = 0.9 if play == "field_goal" else 1.1
        ball += [(kicked, spots["qb"])]
        landing = (0.98 if up else 0.02, 0.5) if play == "field_goal" else (end, 0.5)
        ball += [(kicked + 2.0, landing)]
        events["throw"] = kicked
        if play == "punt":
            for role in ("left_wr", "right_wr"):
                path[role] += [(3.2, (end - d * 4 * YARD_X, spots[role][1] + (0.5 - spots[role][1]) * 0.6))]
            path["s0"] += [(1.6, (end, 0.5))]
            events["catch"] = ("s0", kicked + 2.0)
    return {"players": [Player(role, role not in DEFENSE, steps) for role, steps in path.items()],
            "ball": ball, "events": events, "target": target, "up": up, "los": los, "end": end, "play": play}


def ball_at(ball: list, u: float) -> tuple[float, float, float]:
    """Where the ball is and how high, from 0 (on the ground or in hands) to 1 (top of a long pass)."""
    if u <= ball[0][0]:
        return (*ball[0][1], 0.0)
    for (t0, a), (t1, b) in zip(ball, ball[1:]):
        if u <= t1:
            k = (u - t0) / max(t1 - t0, 1e-6)
            flight = math.hypot(b[0] - a[0], b[1] - a[1])
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, math.sin(k * math.pi) * min(flight * 4, 1.0)
    return (*ball[-1][1], 0.0)


def pose(player: Player, plan: dict, u: float) -> str:
    """What a player's body is doing at this moment, from the play's events."""
    ev = plan["events"]
    if ev["down"] and player.role == ev["down"][0] and u >= ev["down"][1]:
        return "slump"
    if plan["play"] in ("sack", "strip_sack") and player.role == "dl1" and 1.6 <= u <= 2.4:
        return "tackle"
    if ev["fumble"] and player.role == ev["fumble"][0] and u >= ev["fumble"][1] - 0.4:
        return "tackle"
    if ev["throw"] is not None and player.role == "qb" and ev["throw"] - 0.5 <= u <= ev["throw"] + 0.3:
        return "kick" if plan["play"] in ("punt", "field_goal") else "throw"
    if ev["catch"] and player.role == ev["catch"][0] and ev["catch"][1] - 0.4 <= u <= ev["catch"][1] + 0.3:
        return "catch"
    if ev["touchdown"] and u > 3.2 and player.offense == (plan["play"] != "interception"):
        return "celebrate"
    if ev["down"] and not player.offense and u >= ev["down"][1] - 0.2:
        carrier = next(p for p in plan["players"] if p.role == ev["down"][0])
        cx, cy = carrier.at(u)
        px, py = player.at(u)
        if math.hypot((px - cx) / YARD_X, (py - cy) / YARD_Y) < 3:
            return "tackle"
    return "run" if player.speed(u) > 2.5 else "stand"


def named(plan: dict, names: dict) -> dict[str, str]:
    """Name tags for the players the narrator names: the quarterback, the target or carrier, and the key defender."""
    tags = {}
    if names.get("qb"):
        tags["qb"] = names["qb"]
    if names.get("target"):
        tags[plan["events"]["catch"][0] if plan["events"]["catch"] else plan["target"]] = names["target"]
    if names.get("defender"):
        key = {"sack": "dl1", "strip_sack": "dl1", "interception": plan["events"]["catch"][0] if plan["events"]["catch"] else "cb0"}.get(plan["play"])
        if key:
            tags[key] = names["defender"]
        elif plan["events"]["down"]:
            tags["s0"] = names["defender"]
    return tags

