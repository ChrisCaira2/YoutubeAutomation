"""Claude describes the picture for each few seconds of narration; code decides what's allowed on screen.

The sketch look (see sketch.py) has two kinds of frame: a picture, and a numbered item's title card,
which code makes from the script's own "4. ..." on-screen text. Claude only describes what to draw.
"""
import json
import re

from ..config import CHANNEL_NAME, PITCH
from ..llm import MODEL_FAST, Claude
from . import motion, storyboard
from .slide_writer import COMMON_CAPITALS, allowed_numbers, cut_off_text, numbers_of

RESERVE_USD = 0.52
SEGMENT_SECONDS = {"long": 6.0, "short": 3.0}  # the model channel changes its picture every 5 to 8 seconds
MAX_HOLD_SECONDS = {"long": 10.0, "short": 4.0}
# A picture up for less than this is a flash, not a moment: job 1 had 1-second pictures. It holds the one before instead.
MIN_PICTURE_SECONDS = {"long": 2.5, "short": 1.2}
ITEM = re.compile(r"^\s*(\d{1,2})[.):]\s+\S")
MIN_SCENE_WORDS = 6
MAX_CAPTION_WORDS = 5
# Brands and leagues the pictures must never show, even unnamed in the narration.
TRADEMARKS = {"nfl", "nba", "mlb", "nhl", "mls", "wnba", "ncaa", "fifa", "uefa", "olympic", "olympics", "nike", "adidas", "puma", "gatorade", "espn", "jordan", "super bowl", "world cup"}
# Capitalized mid-sentence, but never a person: job 1 lost a "June 30" calendar and a "Monday" office to the name check.
CALENDAR = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
            "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"}
FALLBACK_SCENE ="the fan sits on a couch in a cozy living room, chin in his hand, thinking, with a small thought bubble above his head"

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["slides"],
    "properties": {"slides": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "kind", "scene", "mascot", "caption"],
        "properties": {
            "id": {"type": "string"},
            "kind": {"type": "string", "enum": ["picture", "hold"]},
            "scene": {"type": "string"},
            "mascot": {"type": "boolean"},
            "caption": {"type": "string"},
        },
    }}},
}

SYSTEM = """You are the art director for {channel}, {pitch}. Every few seconds of narration gets one hand-drawn picture: pencil and watercolor on white, like a warm storybook. An image model draws each picture from your description alone, so describe exactly what to draw.

For each narration segment:
- kind: "picture" for a new picture. "hold" keeps the previous picture up when this segment carries on the same image; never two holds in a row, and never on a title card.
- scene: 15 to 35 words saying who is in the picture, what they're doing, where, and the mood. Concrete and literal: one clear moment a viewer understands at a glance. Show the feeling in faces and bodies.
- mascot: true when the picture shows the viewer. The narration talks to "you", and "you" is always the channel's mascot fan, so a segment about the viewer's own life gets the mascot; refer to him as "the fan" in the scene. Don't describe his looks: that's added for you. false for anyone else.
- caption: usually "". About one picture in five gets a caption: 2 to 5 words, mostly the narration's own words, that land the feeling ("THEY CHOOSE YOU"). A whole thought, never cut short, with no number the narration doesn't say.

Rules for every scene:
- Never a real person: no names, no famous athletes, coaches or celebrities, nobody who could be recognized. Describe people by role, age and plain clothes ("a teenage goalkeeper in a plain green kit").
- Never a logo, team name, league, brand, jersey number, real stadium or written word. Uniforms are plain colors.
- Science becomes something drawable: a researcher at a simple desk, a friendly sketch of a brain with one part glowing, a heart with a pulse line, two people side by side being compared.
- An abstract idea becomes a literal picture of it happening to someone.
- Change the picture's setting, angle or people from one picture to the next, so it never feels like a slideshow.
- Leave out anything that carries writing: calendars, clocks with dates, signs, banners, posters, newspapers, scoreboards, screens showing a score, book covers, labels, and speech or thought bubbles. The image model turns them into garbled letters. Show the feeling or the action instead: a fan staring at a dark TV, not a TV showing the score.
- Segments marked title_card open a numbered item: their picture sits under that title, so it should show the item's idea.

Return one entry per segment id, in order. Keep your planning short.""".replace("{channel}", CHANNEL_NAME).replace("{pitch}", PITCH)


def item_title(beat: dict) -> str | None:
    """A numbered item's title from the script's on-screen text, like "4. You remember the losses longer"."""
    text = (beat.get("on_screen_text") or "").strip()
    return storyboard._pull(text) if ITEM.match(text) else None


def names_in(script: dict, brief: dict) -> set[str]:
    """Capitalized words from mid-sentence in the script and facts: names a picture must never carry."""
    text = " ".join([b["narration"] for b in script["beats"]] + [f["claim"] for f in brief.get("facts", [])])
    found = set()
    for sentence in re.split(r"(?<=[.?!])\s+", text):
        for word in re.findall(r"\b[A-Z][a-z]{2,}\b", " ".join(sentence.split()[1:])):
            if word not in COMMON_CAPITALS and word not in CALENDAR:
                found.add(word)
    return found


def scene_problem(scene: str, names: set[str]) -> str | None:
    if len(scene.split()) < MIN_SCENE_WORDS:
        return "scene too short to draw"
    named = sorted(w for w in re.findall(r"\b[A-Z][a-z]{2,}\b", scene) if w in names)
    if named:
        return f"names a real person or place: {', '.join(named)}"
    lowered = scene.lower()
    marks = sorted(t for t in TRADEMARKS if re.search(rf"\b{t}\b", lowered))
    if marks:
        return f"shows a league or brand: {', '.join(marks)}"
    return None


def caption_ok(caption: str, beat: dict, brief: dict) -> bool:
    words = caption.split()
    if not words or len(words) > MAX_CAPTION_WORDS or cut_off_text({"headline": caption}):
        return False
    return not numbers_of(caption) - allowed_numbers(beat, brief)


def build_prompt(script: dict, board: dict, title: str) -> str:
    beats = {b["id"]: b for b in script["beats"]}
    segments, seen = [], set()
    for i, frame in enumerate(board["frames"], 1):
        beat = beats[frame["beat_id"]]
        entry = {"id": f"s{i:03}", "seconds": round(frame["duration"]), "says": frame["spec"]["say"]}
        if frame["beat_id"] not in seen:
            seen.add(frame["beat_id"])
            entry["idea"] = beat["visual_intent"]
            if item_title(beat):
                entry["title_card"] = item_title(beat)
        segments.append(entry)
    return (f"Episode: {title}\n\nDescribe the picture for each of these {len(segments)} narration segments:\n"
            f"{json.dumps(segments, ensure_ascii=False, separators=(',', ':'))}\n\nKeep your planning short: the pictures are the deliverable.")


def apply(script: dict, brief: dict, board: dict, slides: list[dict]) -> tuple[dict, list[dict]]:
    """Turn Claude's descriptions into frames. A scene that fails a check is replaced, never drawn."""
    beats = {b["id"]: b for b in script["beats"]}
    by_id = {s.get("id"): s for s in slides}
    names = names_in(script, brief)
    frames, rejected, seen, held = [], [], set(), 0.0
    for i, frame in enumerate(board["frames"], 1):
        beat = beats[frame["beat_id"]]
        slide = by_id.get(f"s{i:03}") or {}
        first = frame["beat_id"] not in seen
        seen.add(frame["beat_id"])
        title = item_title(beat) if first else None
        say = frame["spec"]["say"]
        if slide.get("kind") == "hold" and not title and frames and frames[-1].get("motion") != motion.HOLD:
            if held + frame["duration"] <= MAX_HOLD_SECONDS[script["format"]]:
                held += frame["duration"]
                frames.append({**frame, "mode": frames[-1]["mode"], "motion": motion.HOLD, "spec": {**frames[-1]["spec"], "say": say}})
                continue
        held = frame["duration"]
        scene = (slide.get("scene") or "").strip()
        why = scene_problem(scene, names) if slide else "Claude returned no picture"
        mascot = bool(slide.get("mascot"))
        if why:
            rejected.append({"id": f"s{i:03}", "reason": why, "scene": scene})
            scene, mascot = FALLBACK_SCENE, True
        spec = {"say": say, "scene": scene, "mascot": mascot}
        if title:
            spec["headline"] = title
        elif slide.get("caption") and caption_ok(slide["caption"], beat, brief):
            spec["caption"] = slide["caption"].strip()
        frames.append({**frame, "mode": "item" if title else "picture", "motion": "still", "spec": spec})
    return steady({**board, "frames": frames}, script["format"]), rejected


def steady(board: dict, fmt: str) -> dict:
    """No flashes: a picture that would be up for under a couple of seconds holds the one before it instead.

    Free, and safe on a finished storyboard, since it only ever keeps a picture that's already drawn on screen longer.
    """
    frames, shown = [], 0.0
    for frame in board["frames"]:
        flash = frame["mode"] == "picture" and frame.get("motion") != motion.HOLD and frame["duration"] < MIN_PICTURE_SECONDS[fmt]
        if flash and frames and shown + frame["duration"] <= MAX_HOLD_SECONDS[fmt]:
            before = frames[-1]
            frames.append({**frame, "mode": before["mode"], "motion": motion.HOLD, "spec": {**before["spec"], "say": frame["spec"]["say"]}})
            shown += frame["duration"]
            continue
        shown = shown + frame["duration"] if frame.get("motion") == motion.HOLD else frame["duration"]
        frames.append(frame)
    return {**board, "frames": frames}


def plan(script: dict, title: str) -> dict:
    """Segments of a few seconds each: the picture changes about as often as on the model channel."""
    return storyboard.plan(script, title, "Sketch v1", SEGMENT_SECONDS[script["format"]])


async def write(claude: Claude, job: dict, settings: dict, script: dict, brief: dict, board: dict, title: str, agent: str = "studio") -> tuple[dict, list[dict], float]:
    result = await claude.structured(
        agent=agent, job=job, settings=settings, system=SYSTEM, prompt=build_prompt(script, board, title), schema=SCHEMA,
        reserve_usd=RESERVE_USD, effort="low", max_tokens=min(max(12_000, len(board["frames"]) * 220), 24_000), kind="pictures", model=MODEL_FAST,
    )
    merged, rejected = apply(script, brief, board, result.data["slides"])
    return merged, rejected, result.cost_usd
