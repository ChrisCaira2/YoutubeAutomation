"""Claude designs each slide; code decides what's allowed on screen.

Claude chooses the layout and writes the words. Afterward every number on a slide is
checked against the script and the sourced facts, and a slide that fails falls back
to a plain line of narration. A wrong number should never reach the screen.
"""
import json
import re
from urllib.parse import urlparse

from ..config import CHANNEL_NAME, PITCH
from ..llm import MODEL_FAST, Claude
from . import motion, storyboard
from . import football
from .cartoon import ACTIONS
from .slides import SPOTS

RESERVE_USD = 1.00
LAYOUTS = ["statement", "big_stat", "bars", "columns", "line", "dots", "share", "table", "tally", "scorecard", "evidence", "quote", "chapter", "host", "timeline", "play", "scene", "hold"]
MIN_ITEMS = {"bars": 2, "columns": 2, "scorecard": 2, "line": 2, "share": 2, "table": 2, "timeline": 3}
QUOTED = re.compile(r"[\"“‘']([^\"”’]+?)[\"”’'](?=[\s.,;!?]|$)")
CHAPTER_LINE = re.compile(r"\bchapter\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b[:.,]?\s*([^.]*)", re.I)
EQUATION = re.compile(r"[=×÷]|\d\s*[+*]\s*\d")  # the owner's rule: an intelligent audience never gets the sum written out
NUMBER = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?")  # "Q1" is a label, not a stat
MAX_HOLD_SECONDS = {"long": 14.0, "short": 4.0}  # planned times, safely inside the limits QA-2 measures
MAX_HOST_SHARE = 12  # the Professor at most once per this many slides: rationed, he keeps his impact
DANGLING = {"the", "a", "an", "of", "in", "to", "and", "or", "but", "that", "with", "for", "at", "by", "from", "his", "her", "their", "on", "as", "which", "who", "when", "because"}
COMMON_CAPITALS = {"The", "This", "That", "These", "Those", "His", "Her", "Their", "And", "But", "With", "When", "Then", "After", "Before", "Only", "Who", "What", "Why", "How", "Not", "For", "From", "Two", "Three", "Four", "One"}
ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
        "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

# The API allows at most 16 optional (union-typed) fields, so text fields use "" for "not used".
_ITEM = {
    "type": "object", "additionalProperties": False, "required": ["label", "value", "display"],
    "properties": {"label": {"type": "string"}, "value": {"type": "number"}, "display": {"type": "string"}},
}
_BUG = {
    "type": "object", "additionalProperties": False, "required": ["label", "value", "period"],
    "properties": {"label": {"type": "string"}, "value": {"type": "string"}, "period": {"type": "string"}},
}
_ACTOR = {
    "type": "object", "additionalProperties": False, "required": ["side", "action", "from", "to"],
    "properties": {"side": {"type": "string", "enum": ["us", "them"]}, "action": {"type": "string", "enum": list(ACTIONS)}, "from": {"type": "string"}, "to": {"type": "string"}},
}
_FORMATION = {
    "type": "object", "additionalProperties": False, "required": ["offense", "play", "yard_line", "to_yard", "target", "names"],
    "properties": {
        "offense": {"type": "string", "enum": ["us", "them"]}, "play": {"type": "string", "enum": list(football.PLAYS)},
        "yard_line": {"type": "integer"}, "to_yard": {"type": "integer"}, "target": {"type": "string", "enum": list(football.TARGETS)},
        "names": {"type": "object", "additionalProperties": False, "required": ["qb", "target", "defender"],
                  "properties": {"qb": {"type": "string"}, "target": {"type": "string"}, "defender": {"type": "string"}}},
    },
}
_MOVE = {
    "type": "object", "additionalProperties": False, "required": ["from", "to", "label"],
    "properties": {"from": {"type": "string"}, "to": {"type": "string"}, "label": {"type": "string"}},
}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["slides"],
    "properties": {"slides": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["id", "layout", "kicker", "headline", "emphasis", "value", "label", "context", "body", "points", "items", "highlight",
                     "target", "reference_value", "reference_label", "quote", "attribution", "number", "calculated", "bug", "surface", "moves", "actors", "formation"],
        "properties": {
            "id": {"type": "string"},
            "layout": {"type": "string", "enum": LAYOUTS},
            "kicker": {"type": "string"},
            "headline": {"type": "string"},
            "emphasis": {"type": "string"},
            "value": {"type": "string"},
            "label": {"type": "string"},
            "context": {"type": "string"},
            "body": {"type": "string"},
            "points": {"anyOf": [{"type": "array", "items": {"type": "string"}}, {"type": "null"}]},
            "reference_value": {"anyOf": [{"type": "number"}, {"type": "null"}]},
            "reference_label": {"type": "string"},
            "items": {"anyOf": [{"type": "array", "items": _ITEM}, {"type": "null"}]},
            "highlight": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "target": {"anyOf": [{"type": "number"}, {"type": "null"}]},
            "quote": {"type": "string"},
            "attribution": {"type": "string"},
            "number": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
            "calculated": {"type": "boolean"},
            "bug": {"anyOf": [_BUG, {"type": "null"}]},
            "surface": {"type": "string"},
            "moves": {"anyOf": [{"type": "array", "items": _MOVE}, {"type": "null"}]},
            "actors": {"anyOf": [{"type": "array", "items": _ACTOR}, {"type": "null"}]},
            "formation": {"anyOf": [_FORMATION, {"type": "null"}]},
        },
    }}},
}

SYSTEM = """You are a senior broadcast graphics producer and data storyteller. You design the on-screen slides for a video on {channel}, {pitch}. This channel's slides carry the analysis: a viewer who watches with the sound low should still follow the argument from the charts and evidence on screen.

Your priorities, in order:
1. Accuracy. Use only numbers and claims from that slide's narration, on-screen note or the sourced facts. Never invent, round differently or combine numbers yourself. Numbers that come from the script's own math (subtraction, estimates, "calculated") must set calculated to true.
2. Show the data. If a slide can be a chart, make it a chart. Ask for every segment: is there a count, a comparison, a share, a running total or a list of values behind this? Facts from the sourced list may be charted to support what the narrator is saying.
3. Interpret the data. Nearly every chart gets a body: one or two sentences (under 25 words) saying what the chart reveals that the viewer can't see just by looking, adding to the narration rather than repeating it word for word. The audience is intelligent: never state arithmetic the chart already shows, like "100 minus 78 is 22", and never write an equation on a slide. Show the result. If you have nothing to add beyond the chart, leave the body empty.
4. One argument per slide. Headline states the conclusion in under 10 words, in sentence case: "He out-scored his own record by 22", not "Record stats".
5. Whole thoughts only. Text on a slide must make complete sense by itself: never end it with "…", never stop mid-sentence, never leave off the part that matters. Write a shorter complete statement instead.
6. Say each thing once. This audience is intelligent and got it the first time. Before each slide, look at the one before it: if yours shows the same names, numbers or claim in another format or other words, it's a repeat, even with a new headline. A table of a batting order, then a card of three of those hitters, then a slide saying who hit around whom is one slide shown three times. When a segment has nothing new to show, either add something new from the sourced facts or use hold.

This must not feel like a slideshow. Every slide builds on screen as the narrator talks: charts grow, lines draw themselves, routes run across the field. Choose the layout that has something to show moving.

Firm quotas across the episode, as shares of all slides:
- At least 55% are visual: line, columns, bars, dots, share, table, scorecard, tally, timeline, play, scene.
- About a quarter are scenes: every time the narrator describes something happening on the field, show it as a scene. This is the most important rule. Count them before you answer.
- At most 15% evidence, 12% big_stat, 8% statement. Use a visual layout instead whenever you are over.
- Never more than two statement, big_stat or evidence slides in a row.
A segment doesn't need numbers of its own to get a chart. If the narrator is talking about the story around a number, chart the most relevant sourced numbers known so far: the running total, the record being chased, the matchup, the box score. Charts can and should come back as the story develops, each time with a new headline and new explanation, especially a running total that grows.

Ask these to find charts in every story:
- Running total over time: line, with the record or goal as the reference line. Show it again each time the total grows.
- Values by period: columns.
- Made out of attempted: dots. Part of a team's total: share.
- This player against his own usual, the old record, a teammate or the opponent: bars.
- Several players' totals: bars or table. A stat line: table or scorecard.
- Progress to a goal: tally.
- Events in order, like a season, a career or the days before a game: timeline.
- Something happening on the field (a throw, a catch, a run, a kick, a celebration, a team left stunned): scene. Use play instead for a route that needs numbered steps.
Don't use the same chart layout twice in a row.
A chart must show something a sentence couldn't. Skip it when the values are nearly equal (155 vs. 154), when a tally is simply full, or when a line is flat because its values are close together and far from zero.

The reading budget: a viewer reads about 3 words per second. Each segment lists its seconds; total words on the slide must stay under seconds x 3.

Layouts and the fields each one uses (set unused text fields to an empty string and unused other fields to null):
- line: a running total over time. headline, items [{label, value, display}], optional reference_value and reference_label for the mark being chased (e.g. an old record), body.
- columns: values across periods, like points per quarter. headline, items, highlight (0-based index), body.
- bars: compare 2-5 like things with the same unit. headline, items, highlight, body.
- dots: makes out of attempts, drawn as dots. headline, value (made, as a whole number), target (attempts, a whole number under 100), label (what's being counted), body.
- share: parts of a whole, like one player's points against his team's. headline, items [{label, value, display}] where the values add up to the whole, body.
- table: a box-score style list of 3-8 labeled values. headline, items, highlight, body.
- scorecard: 2-4 headline stats side by side. headline, items, body.
- tally: progress toward a goal. headline, value (current count), target (the goal), label, body.
- timeline: 3-6 events in order. headline, items [{label: the date or year, value: 0, display: what happened, under 7 words}], highlight (0-based index of the turning point). No body.
- play: routes drawn on a field, one after another. headline, surface, moves [{from, to, label: what happened, under 7 words}], 1-6 moves, optional body. Use only moves the narration or sourced facts state outright: never invent a route, a position or a sequence to fill a slide, and if the words don't say where things happened, choose another layout. It draws no players. The from and to must be spots on the surface:
{spots}
- scene: a cartoon of a moment the narrator describes: faceless players in team colors act it out on a drawn field, with the crowd moving. headline, surface, actors [{side, action, from, to}], 1-6 actors. side is "us" (the brief's team) or "them" (the opponent). action is one of {actions}: run and tackle move the player from one spot to the other; throw, kick and swing send the ball from the player's spot to the other; catch, celebrate, slump and stand stay at from (set to equal to from). Spots are the same as for play. Show only what the narration says happened, never invent who did what. No body.
  Football plays are drawn separately with all 22 players, so for a football play the narrator describes, use whatever other layout fits; it will be replaced.
- evidence: a claim and its proof. headline (the claim), points (2-4 short facts, each under 12 words, each with a specific name or number), optional kicker.
- big_stat: one number that matters. value (short, e.g. "87.5%" or "28 of 32"), label (under 6 words), context (one sentence of why it matters), optional kicker.
- statement: only when there's truly no data. headline, optional kicker, context.
- quote: only words the narration itself puts in quotation marks, spoken by someone other than the narrator. quote (exact words), attribution. Never quote the narrator.
- chapter: only for a chapter opening. number, headline (the chapter title).
- host: the Professor on camera, only for the episode's biggest questions and turns. headline. Rare.
- hold: keep the previous slide on screen while the narrator talks over it, with no other fields. Use it when the last slide already covers this segment. Good after a chart or table that needs a moment. Never twice in a row. Doesn't count toward the quotas.

Also on every slide:
- emphasis: the 1-3 key words from the headline to highlight, or null.
- calculated: true when a shown number comes from the script's own math, otherwise false.
- bug: the running score corner graphic when the story has a running count and this slide falls after a known total, e.g. {"label": "Wilt", "value": "41", "period": "Half"}. Use only a total the script has stated by that point. Otherwise null.

Return one slide per segment id, in order. Keep your planning short: the slides are the deliverable.""".replace(
    "{spots}", "\n".join(f"  {surface}: {', '.join(spots)}" for surface, spots in SPOTS.items())).replace("{actions}", ", ".join(ACTIONS)).replace("{plays}", ", ".join(football.PLAYS)).replace("{targets}", ", ".join(football.TARGETS)).replace("{channel}", CHANNEL_NAME).replace("{pitch}", PITCH)


def _word_numbers(text: str) -> set[str]:
    found = set()
    for m in re.finditer(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[- ](one|two|three|four|five|six|seven|eight|nine))?\b", text.lower()):
        found.add(str(TENS[m.group(1)] + (ONES.index(m.group(2)) if m.group(2) else 0)))
    for i, word in enumerate(ONES):
        if re.search(rf"\b{word}\b", text.lower()):
            found.add(str(i))
    if re.search(r"\b(a|one) hundred\b", text.lower()):
        found.add("100")
    return found


def numbers_of(text: str) -> set[str]:
    return {n.rstrip("0").rstrip(".") if "." in n else n for n in NUMBER.findall(text.replace(",", ""))}


def allowed_numbers(beat: dict, brief: dict) -> set[str]:
    source = " ".join([beat["narration"], beat["on_screen_text"]] + [f["claim"] for f in brief.get("facts", [])])
    # Box scores write percentages as ".875", so 87.5% is the same number.
    found = re.findall(r"(?<![\d])\.\d+", source)
    decimals = {f"{float(m) * 100:g}" for m in found} | {f"{float(m):g}" for m in found}  # and .714 is 0.714 in a chart
    return numbers_of(source) | _word_numbers(source) | decimals


def shown_numbers(slide: dict) -> set[str]:
    """Every number the viewer would read on this slide, excluding the chapter number."""
    parts = [slide.get(k) for k in ("kicker", "headline", "value", "label", "context", "quote", "body", "reference_label")] + list(slide.get("points") or [])
    if slide.get("reference_value") is not None:
        parts.append(f"{slide['reference_value']:g}")
    parts += [move.get("label") for move in slide.get("moves") or []]
    for item in slide.get("items") or []:
        parts += [item.get("label"), item.get("display")]
        if slide.get("layout") != "timeline":  # a timeline's value is never drawn
            parts.append(f"{item.get('value'):g}" if isinstance(item.get("value"), (int, float)) else None)
    if slide.get("target") is not None:
        parts.append(f"{slide['target']:g}")
    return numbers_of(" ".join(str(p) for p in parts if p))


def cut_off_text(spec: dict) -> str | None:
    """Text a viewer would read that stops short. The narrator saying the rest doesn't excuse it."""
    parts = [spec.get(k) for k in ("kicker", "headline", "value", "label", "context", "body", "quote")] + list(spec.get("points") or [])
    parts += [i.get("display") for i in spec.get("items") or []] + [m.get("label") for m in spec.get("moves") or []]
    found = next((str(p) for p in parts if p and str(p).rstrip().endswith(("…", "..."))), None)
    sentences = [spec.get(k) for k in ("headline", "context", "body", "quote")] + list(spec.get("points") or [])
    return found or next((str(p) for p in sentences if p and str(p).rstrip().split()[-1].lower() in DANGLING), None)


def problem(slide: dict, beat: dict, brief: dict, script_numbers: set[str], earlier: set[str] | None = None) -> str | None:
    """Why this slide can't go on screen, or None if it can."""
    layout = slide.get("layout")
    if layout not in LAYOUTS:
        return f"unknown layout {layout}"
    cut_off = cut_off_text({k: v for k, v in slide.items() if k != "id"})
    if cut_off:
        return f"text is cut off: {cut_off}"
    written = " ".join(str(slide.get(k) or "") for k in ("headline", "value", "label", "context", "body")) + " " + " ".join(slide.get("points") or [])
    if EQUATION.search(written):
        return f"spells out arithmetic: {written.strip()}"
    if layout == "dots":
        try:
            if not 0 <= int(float(str(slide.get("value")).replace(",", ""))) <= int(slide.get("target")) <= 200:
                return "dots needs value no bigger than target"
        except (TypeError, ValueError):
            return "dots needs whole numbers"
    if layout == "evidence" and len(slide.get("points") or []) < 2:
        return "evidence needs at least 2 points"
    if layout == "scene" and slide.get("formation"):
        f = slide["formation"]
        if slide.get("surface") != "football":
            return "only football scenes have formations"
        if f.get("play") not in football.PLAYS or f.get("offense") not in ("us", "them") or f.get("target") not in football.TARGETS:
            return "formation has an unknown play, side or target"
        if not all(isinstance(f.get(k), int) and 0 <= f[k] <= 100 for k in ("yard_line", "to_yard")):
            return "formation yard lines must be 0 to 100"
    elif layout == "scene":
        spots = SPOTS.get(slide.get("surface"))
        actors = slide.get("actors") or []
        if not spots:
            return f"scene has no drawable surface: {slide.get('surface')}"
        if not 1 <= len(actors) <= 6:
            return "scene needs 1 to 6 actors"
        unknown = sorted({a.get(end) for a in actors for end in ("from", "to")} - set(spots))
        if unknown:
            return f"scene uses spots not on the {slide['surface']} surface: {unknown}"
        if any(a.get("action") not in ACTIONS or a.get("side") not in ("us", "them") for a in actors):
            return "scene has an unknown action or side"
    if layout == "play":
        spots = SPOTS.get(slide.get("surface"))
        moves = slide.get("moves") or []
        if not spots:
            return f"play has no drawable surface: {slide.get('surface')}"
        if not 1 <= len(moves) <= 6:
            return "play needs 1 to 6 moves"
        unknown = sorted({m.get(end) for m in moves for end in ("from", "to")} - set(spots))
        if unknown:
            return f"play uses spots not on the {slide['surface']} surface: {unknown}"
    if layout in MIN_ITEMS and len(slide.get("items") or []) < MIN_ITEMS[layout]:
        return f"{layout} needs at least {MIN_ITEMS[layout]} items"
    if layout in ("big_stat", "tally") and not slide.get("value"):
        return f"{layout} has no value"
    if layout == "quote":
        if not slide.get("quote"):
            return "quote has no text"
        if _squash(slide["quote"]) not in _squash(beat["narration"] + " " + beat["on_screen_text"]):
            return "quote isn't in the narration"
    if layout != "quote" and not slide.get("headline") and layout not in ("big_stat",):
        return "no headline"
    extra = shown_numbers(slide) - allowed_numbers(beat, brief) - (earlier or set())
    if extra:
        return f"numbers not in the source: {sorted(extra)}"
    bug = slide.get("bug")
    if bug and numbers_of(str(bug.get("value", ""))) - script_numbers:
        return f"bug value not in the script: {bug['value']}"
    return None


def really_quoted(text: str, narration: str) -> bool:
    """Is this phrase inside quotation marks in the narration, not just words the narrator says?"""
    target = _squash(text)
    return any(target and target in _squash(group) for group in QUOTED.findall(narration))


def unquote_narration(slide: dict, beat: dict) -> dict:
    """Quotation marks are a claim that someone said this. The narrator's own lines become plain statements."""
    if slide.get("layout") != "quote" or really_quoted(slide.get("quote") or "", beat["narration"]):
        return slide
    words = (slide.get("quote") or "").strip()
    return {**slide, "layout": "statement", "headline": words[:1].upper() + words[1:], "quote": None, "attribution": None}


def real_chapter(slide: dict, beat: dict, say: str) -> dict:
    """Chapter cards come from the script: its "Chapter 2: The second half", never a guess."""
    if slide.get("layout") != "chapter":
        return slide
    match = CHAPTER_LINE.search(beat["on_screen_text"]) or CHAPTER_LINE.search(say)
    if not match:
        return {**slide, "layout": "statement", "number": None}
    number = match.group(1)
    number = ONES.index(number.lower()) if number.lower() in ONES else int(number)
    title = match.group(2).strip().rstrip(".")
    return {**slide, "number": number, "headline": title[:1].upper() + title[1:] if title else slide.get("headline"), "kicker": None, "body": None, "bug": slide.get("bug")}


def chart_it(slide: dict) -> dict:
    """A number shaped "28 of 32" is a chart waiting to happen: dots if countable, a share bar if not."""
    if slide.get("layout") != "big_stat":
        return slide
    match = re.fullmatch(r"(\d[\d,]*) of (\d[\d,]*)", str(slide.get("value") or "").strip())
    if not match:
        return slide
    part, whole = (int(g.replace(",", "")) for g in match.groups())
    if not 0 < part <= whole:
        return slide
    headline = slide.get("headline") or f"{part} of {whole}"
    label = slide.get("label") or ""
    body = slide.get("body") or slide.get("context")
    if whole <= 80:
        return {**slide, "layout": "dots", "headline": headline, "value": str(part), "target": whole, "label": label, "body": body, "context": None}
    items = [{"label": label or "Part", "value": part, "display": str(part)}, {"label": "The rest", "value": whole - part, "display": str(whole - part)}]
    return {**slide, "layout": "share", "headline": headline, "items": items, "value": None, "label": None, "body": body, "context": None}


def publisher(fact: dict) -> str:
    """A short source name for the screen: the site, not the full page title."""
    host = urlparse(fact.get("source_url") or "").netloc.removeprefix("www.")
    return host or fact.get("source_title", "")


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def output_limit(slides: int) -> int:
    """About 270 tokens per plain slide, but its planning comes out of the same allowance and varies a lot: 22 slides have used 15,400 without finishing."""
    return min(max(20_000, slides * 500), 48_000)  # you pay for what's used; the top is $0.96 on Opus 5.6, inside RESERVE_USD


def build_prompt(script: dict, brief: dict, board: dict, title: str) -> tuple[str, str]:
    beats = {b["id"]: b for b in script["beats"]}
    segments = []
    for i, frame in enumerate(board["frames"], 1):
        beat = beats[frame["beat_id"]]
        entry = {"id": f"s{i:03}", "beat": frame["beat_id"], "seconds": round(frame["duration"]), "says": frame["spec"]["say"]}
        if frame["spec"]["say"].split()[:3] == beat["narration"].split()[:3]:  # first segment of the beat
            entry["on_screen_note"] = beat["on_screen_text"]
            entry["visual_idea"] = beat["visual_intent"]
        segments.append(entry)
    facts = [f["claim"] for f in brief.get("facts", [])]
    prompt = (f"Episode: {title}\n\nSourced facts you may also draw on:\n{json.dumps(facts, ensure_ascii=False)}\n\n"
              f"Design one slide for each of these {len(segments)} narration segments:\n"
              f"{json.dumps(segments, ensure_ascii=False, separators=(',', ':'))}\n\n"
              "Keep your planning short: the slides are the deliverable.")
    return SYSTEM, prompt


def apply(script: dict, brief: dict, board: dict, slides: list[dict]) -> tuple[dict, list[dict]]:
    """Merge Claude's slides into the storyboard; anything failing the checks falls back to plain words."""
    beats = {b["id"]: b for b in script["beats"]}
    by_id = {s.get("id"): s for s in slides}
    script_numbers = set()
    for b in script["beats"]:
        script_numbers |= numbers_of(b["narration"] + " " + b["on_screen_text"]) | _word_numbers(b["narration"])
    facts = brief.get("facts", [])
    rejected, frames = [], []
    earlier, seen_beat, last_host, held = set(), None, -MAX_HOST_SHARE, 0.0
    for i, frame in enumerate(board["frames"], 1):
        beat = beats[frame["beat_id"]]
        if frame["beat_id"] != seen_beat and seen_beat:  # numbers already stated are fair to show again
            earlier |= numbers_of(beats[seen_beat]["narration"] + " " + beats[seen_beat]["on_screen_text"])
            earlier |= _word_numbers(beats[seen_beat]["narration"])
        seen_beat = frame["beat_id"]
        slide = by_id.get(f"s{i:03}")
        if slide and slide.get("layout") == "hold":
            held += frame["duration"]
            if frames and frames[-1]["mode"] != "chapter" and held <= MAX_HOLD_SECONDS[script["format"]]:
                frames.append({**frame, "mode": frames[-1]["mode"], "motion": motion.HOLD, "spec": {**frames[-1]["spec"], "say": frame["spec"]["say"]}})
                continue
            slide = None  # too long on one slide already: a plain line of narration changes the picture
        held = frame["duration"]
        why = problem(slide, beat, brief, script_numbers, earlier) if slide else "Claude returned no slide, or held too long"
        spec = dict(frame["spec"])
        if slide and not why and slide["layout"] == "host":
            if i - last_host < MAX_HOST_SHARE:
                slide = {**slide, "layout": "statement"}  # same words, without the Professor
            else:
                last_host = i
        if why:
            rejected.append({"id": f"s{i:03}", "reason": why, "headline": (slide or {}).get("headline")})
            whole = storyboard.whole_sentence(spec["say"], beat["narration"])
            same = frames and frames[-1]["mode"] == "statement" and frames[-1]["spec"].get("headline") == whole  # the rest of a sentence already up
            frames.append({**frame, "mode": "statement", "motion": motion.HOLD if same else frame["motion"], "spec": {**spec, "headline": whole, "kicker": None}})
            continue
        ref = beat.get("source_ref")
        source = None
        # Cite data, not every sentence: a source line belongs where there's a number to back up.
        if isinstance(ref, int) and 1 <= ref <= len(facts) and slide["layout"] not in ("chapter", "host") and shown_numbers(slide):
            source = publisher(facts[ref - 1])
        slide = chart_it(real_chapter(unquote_narration(slide, beat), beat, spec["say"]))
        clean = {k: v for k, v in slide.items() if k not in ("id", "layout") and v not in (None, "", [])}
        clean["calculated"] = bool(slide.get("calculated"))
        frames.append({**frame, "mode": slide["layout"], "spec": {"say": spec["say"], "sport": spec.get("sport"), "source": source, **clean}})
    return {**board, "frames": frames}, rejected


def _key_terms(spec: dict) -> set[str]:
    """The names and numbers a viewer reads on a slide: what makes two slides the same slide."""
    parts = [spec.get(k) for k in ("headline", "value", "label", "context", "body")] + list(spec.get("points") or [])
    for item in spec.get("items") or []:
        parts += [item.get("label"), item.get("display")]
    text = " ".join(str(p) for p in parts if p)
    return {w.lower() for w in re.findall(r"\b[A-Z][a-z]{2,}\b", text) if w not in COMMON_CAPITALS} | numbers_of(text)


def likely_repeats(board: dict) -> list[dict]:
    """Slides showing mostly the same names and numbers as the slide before. Reported for review, since code can't judge insight."""
    found = []
    frames = board["frames"]
    for before, after in zip(frames, frames[1:]):
        if after.get("motion") == motion.HOLD or before["mode"] == "chapter" or after["mode"] == "chapter":
            continue
        a, b = _key_terms(before["spec"]), _key_terms(after["spec"])
        if len(a & b) >= 2 and len(a & b) >= 0.6 * min(len(a), len(b)):
            found.append({"beat": after["beat_id"], "headline": after["spec"].get("headline"), "shared": sorted(a & b)})
    return found


PLAY_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["plays"],
    "properties": {"plays": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "headline", "emphasis", "formation"],
        "properties": {"id": {"type": "string"}, "headline": {"type": "string"}, "emphasis": {"type": "string"}, "formation": _FORMATION},
    }}},
}

PLAY_SYSTEM = """You turn a football documentary's narration into play animations: all 22 players line up and the play unfolds on a drawn field.

Go through the segments and find every one where the narrator describes a specific play happening on the field: a pass, a catch, a run, a sack, a fumble, an interception, a punt or a field goal. Skip segments about stats, context, history or reactions. One play per segment, and only plays the words actually describe. When one play is told across several segments in a row, use only the first of them.

For each play:
- id: the segment id.
- headline: what happened, a complete thought in under 9 words, using only names and numbers from that segment or the ones before it.
- emphasis: 1-3 words of the headline to highlight, or "".
- formation: offense is "us" (the team named as ours) or "them", whoever had the ball. play: one of {plays}; a catch is pass, a two-point try is pass or run to the goal line. yard_line: where the ball was snapped, in yards from the offense's own goal line (the opponent's 25 is 75). to_yard: where the play ended, counted the same way (100 is a touchdown; for an interception, where the return ended, still counted from the original offense's goal line). If the narration doesn't give a spot, pick a sensible one from the story so far. target: who got the ball, one of {targets}. names: qb, target and defender, using names the narration gives for those roles, or "".""".replace("{plays}", ", ".join(football.PLAYS)).replace("{targets}", ", ".join(football.TARGETS))

PLAY_KEEPS = {"chapter", "intro", "host", "line", "columns", "bars", "dots", "share", "tally", "timeline"}  # charts carry the analysis


def apply_plays(script: dict, brief: dict, board: dict, plays: list[dict]) -> tuple[dict, list[dict]]:
    """Put each play on its segment, unless that slide is a chart or a chapter card. Plays failing a check are left out."""
    beats = {b["id"]: b for b in script["beats"]}
    script_numbers = set()
    for b in script["beats"]:
        script_numbers |= numbers_of(b["narration"]) | _word_numbers(b["narration"])
    frames, rejected = list(board["frames"]), []
    by_id = {f"s{i:03}": i - 1 for i in range(1, len(frames) + 1)}
    for play in plays:
        k = by_id.get(play.get("id"))
        if k is None:
            continue
        frame = frames[k]
        slide = {"id": play["id"], "layout": "scene", "surface": "football", "headline": play.get("headline", ""), "formation": play.get("formation"), "actors": None, "calculated": False}
        why = problem(slide, beats[frame["beat_id"]], brief, script_numbers, script_numbers)
        if why or frame["mode"] in PLAY_KEEPS:
            rejected.append({"id": play["id"], "reason": why or f"kept the {frame['mode']} chart"})
            continue
        spec = {"say": frame["spec"]["say"], "sport": "football", "surface": "football", "headline": slide["headline"], "emphasis": play.get("emphasis") or None,
                "formation": slide["formation"], "bug": frame["spec"].get("bug"), "source": frame["spec"].get("source")}
        frames[k] = {**frame, "mode": "scene", "motion": "still", "spec": spec}
        for j in range(k + 1, len(frames)):  # the next segments of the same beat keep the play moving rather than cutting away
            if frames[j]["beat_id"] != frame["beat_id"] or frames[j]["mode"] in PLAY_KEEPS or frames[j]["spec"].get("formation"):
                break
            if frames[j].get("motion") == motion.HOLD and frames[j]["mode"] == frame["mode"]:  # held over from the slide the play replaced
                frames[j] = {**frames[j], "mode": "scene", "spec": {**spec, "say": frames[j]["spec"]["say"]}}
            else:
                break
    return {**board, "frames": frames}, rejected


async def write(claude: Claude, job: dict, settings: dict, script: dict, brief: dict, board: dict, title: str, agent: str = "studio") -> tuple[dict, list[dict], float]:
    system, prompt = build_prompt(script, brief, board, title)
    result = await claude.structured(
        agent=agent, job=job, settings=settings, system=system, prompt=prompt, schema=SCHEMA,
        reserve_usd=RESERVE_USD, effort="low", max_tokens=output_limit(len(board["frames"])), kind="slides", model=MODEL_FAST,
    )
    merged, rejected = apply(script, brief, board, result.data["slides"])
    cost = result.cost_usd
    if any(f["spec"].get("sport") == "football" for f in board["frames"]):
        # A second, focused pass for football plays: asked alongside everything else, they were mostly skipped.
        segments = [{"id": f"s{i:03}", "says": f["spec"]["say"]} for i, f in enumerate(board["frames"], 1)]
        team = (brief.get("look") or {}).get("team") or "the brief's team"
        plays = await claude.structured(
            agent=agent, job=job, settings=settings, system=PLAY_SYSTEM, kind="plays", model=MODEL_FAST, schema=PLAY_SCHEMA, reserve_usd=RESERVE_USD, effort="low",
            prompt=f"Episode: {title}\nOur team: {team}\n\nSegments:\n{json.dumps(segments, ensure_ascii=False, separators=(',', ':'))}", max_tokens=24_000,
        )
        merged, skipped = apply_plays(script, brief, merged, plays.data["plays"])
        rejected += [r for r in skipped if not r["reason"].startswith("kept")]
        cost += plays.cost_usd
    return merged, rejected, cost
