"""Claude storyboards a What If video: a scene and a camera move for every few seconds; code decides what's allowed on screen.

A shot is either a new picture or a "recut": the picture before it, framed closer from another angle. Recuts are what turn
about 40 pictures into 65 to 90 shots.
"""
import json
import re

from ..config import CHANNEL_NAME, PITCH, STRATEGY_DIR
from ..llm import MODEL_FAST, Claude
from . import cinema, motion, storyboard
from .sketch_writer import caption_ok, names_in, scene_problem

RESERVE_USD = 0.80
SEGMENT_SECONDS = {"long": 5.5, "short": 3.0}
MAX_PICTURES = {"long": 48, "short": 14}  # 40 plus the handoff's 8 spare
MAX_RECUTS = 2  # one picture is never more than three shots in a row
MIN_SHOT_SECONDS = 1.5  # anything shorter keeps the shot before it running
# Worlds and big regions are fine to name; cities and people aren't, since FLUX writes them as signs or faces.
PLACES = {"Earth", "Moon", "Sun", "Mars", "Venus", "Mercury", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto", "Milky", "Way", "Africa", "Antarctica", "Asia", "Europe",
          "America", "Australia", "Arctic", "Antarctic", "Atlantic", "Pacific", "Indian", "Ocean", "Sahara", "Amazon", "Himalayas", "Alps", "Mediterranean", "North", "South", "Pole",
          # Countries set the scene ("a Dutch riverbank in 1650"), so they pass; a blocked word would throw the whole picture away.
          "Dutch", "Netherlands", "Sweden", "Swedish", "Nordic", "Norway", "Norwegian", "Denmark", "Danish", "Finland", "Finnish", "Italy", "Italian", "France", "French", "Spain",
          "Spanish", "Germany", "German", "Britain", "British", "England", "English", "Greece", "Greek", "Roman", "Egypt", "Egyptian", "Japan", "Japanese", "China", "Chinese",
          "India", "Mexico", "Mexican", "Brazil", "Brazilian", "Canada", "Canadian", "American", "African", "European", "Asian"}
FALLBACK_SCENE = "a tiny detailed planet floating in deep blue space, half in warm orange sunlight, thin clouds curling over dark oceans"

# A description is filled in part by part, so none can be left out: 18 to 40 loose words left the ages, the faces and the places to chance,
# and 10 of the first 40 pictures of the 1,000-year video had to be redrawn (the owner's call, 2026-12-25).
PARTS = ("angle", "who", "action", "place", "light")

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["cast", "shots"],
    "properties": {"cast": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["tag", "looks"],
        "properties": {"tag": {"type": "string"}, "looks": {"type": "string"}},
    }}, "shots": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "kind", *PARTS, "camera", "focus", "caption"],
        "properties": {
            "id": {"type": "string"},
            "kind": {"type": "string", "enum": ["picture", "recut"]},
            **{part: {"type": "string"} for part in PARTS},
            "camera": {"type": "string", "enum": list(cinema.CAMERAS)},
            "focus": {"type": "string", "enum": list(cinema.FOCUS)},
            "caption": {"type": "string"},
        },
    }}},
}

SYSTEM = f"""You are the storyboard artist for {CHANNEL_NAME}, {PITCH}. Every few seconds of narration is one shot. An image model draws each new picture from your description alone, as a still from a 3D animated film; the style, colors and lighting are added for you, so describe only what is there.

For each narration segment:
- kind: "picture" for a new picture. "recut" stays on the previous picture while the camera keeps gliding, in one unbroken move, toward the detail this segment is about. Never more than {MAX_RECUTS} recuts in a row, and never the first shot.
- A picture is described in five parts, 80 to 130 words together. The image model knows nothing you don't write down: it can't hear the narration and has never seen the other pictures. Whatever you leave out, it guesses. Plain sentences, one moment, one clear focal point. All five are empty strings for a recut.
  - angle: how far away and from where, and what fills the front, middle and back of the frame. Mostly wide angles.
  - who: everybody who matters, one by one. Woman or man, age in numbers, build, hair, face, each piece of clothing with its color, and the look on their face. For a crowd: how many, how they differ, and how far they reach. For no people: the main object, its size, color, material and condition.
  - action: what each one is doing right now, with which hand, what they hold, who they look at, and who stands left, right, in front and behind. Say plainly the one thing a viewer must notice.
  - place: indoors or outdoors, the country and time when it matters, and three to five particular objects with where each one is.
  - light: time of day, weather, and where the light comes from.
- cast: before the shots, list everybody who appears in more than one picture, with a tag in square brackets ("[YOU]", "[MOM]", "[BOSS]") and their looks: woman or man, age in numbers, build, hair, face and clothes, in 20 to 35 words. In the parts, write only the tag; the full looks are put in its place. When somebody has aged, give the older self a tag of their own.
- Science on screen matches the script: never add an effect, creature or machine it doesn't describe.
- camera: the move for the whole time a picture is up, so it matters most on a new picture. push_in toward a detail or realization, pull_out to reveal scale, pan_left or pan_right along a place, rise or fall along something tall. Don't use the same move on three pictures in a row.
- focus: for a recut, which side of the picture to move in on, where the interesting detail is. "center" for a picture.
- caption: usually "". About one shot in six gets 2 to 5 words that land a turn or a key figure. A whole thought, never cut short, with no number the narration doesn't say. Three kinds, each drawn its own way: a time marker ("DAY 3", "THE FIRST NIGHT"), a figure that starts with its number and says what it counts ("8 EXTRA HOURS", "32% MORE ENERGY"), or a short line whose last word is the one that lands ("SLEEP IS A LIMIT").

Rules for every scene:
- Show the consequence itself, physically happening. Never a symbol, a chart or a metaphor.
- Vary the scale from shot to shot: a planet, a skyline, a street, a kitchen, a hand. Never two similar scenes in a row.
- Keep recurring places and people consistent: a person through their cast tag, a place in the same words each time it returns.
- Never a real person, and nobody who could be recognized. Describe people by role, age and plain clothes.
- Never a logo, brand, city name, landmark or national flag.
- Leave out anything that carries writing: signs, screens with text, clocks, calendars, newspapers, maps with labels, book covers. The image model turns them into garbled letters.
- Disaster is shown by its scale and by empty places, never by injured or dead people.

Return one entry per segment id, in order. Keep your planning short."""


# Mistakes the image model keeps making, fixed in the words themselves in case a description still gets past the rules.
REWORD = [
    (re.compile(r"\b(dinosaur|dragon|bear|bunny|animal|monster|shark|tiger|lion)[ -](pajamas|costume|onesie|outfit)\b", re.I), r"\2 with a soft \1 hood pushed back, their human face and hair fully visible"),
    (re.compile(r"\bnurse in scrubs\b", re.I), "nurse with short dark hair in plain unmarked scrubs"),
    (re.compile(r"\bblaz(?:es|ing) with light\b", re.I), "brightly lit by lamps"),
]


def lessons(file: str = "picture-rules.md", heading: str = "Rules learned from pictures that had to be redrawn") -> str:
    """The rules learned from pictures that had to be redrawn. Read fresh each time, so a new rule counts from the next scene on."""
    path = STRATEGY_DIR / file
    rules = [line.split(" (Why:")[0].strip() for line in path.read_text().splitlines() if line.startswith("- ")] if path.exists() else []
    return f"{heading}:\n" + "\n".join(rules) if rules else ""


def reword(scene: str) -> str:
    for pattern, words in REWORD:
        scene = pattern.sub(words, scene)
    return scene


def compose(data: dict) -> list[dict]:
    """Claude's shots with their five parts joined into one scene, and every cast tag replaced by that person's full looks."""
    looks = {c["tag"].strip("[] ").upper(): c["looks"].strip().rstrip(".") for c in data.get("cast", [])}
    shots = []
    for shot in data["shots"]:
        if "scene" in shot:  # written before the parts existed
            shots.append(shot)
            continue
        scene, seen = " ".join(shot[p].strip().rstrip(".") + "." for p in PARTS if shot.get(p, "").strip()), set()

        def person(match: re.Match) -> str:
            tag = match.group(1).strip().upper()
            if tag not in looks:
                return match.group(1).lower()
            if tag in seen:  # described once per picture; after that a short name keeps it readable
                return re.split(r",| with | in ", looks[tag])[0]
            seen.add(tag)
            return looks[tag]

        shots.append({**{k: v for k, v in shot.items() if k not in PARTS}, "scene": re.sub(r"\[([^\]]+)\]", person, scene)})
    return shots


def plan(script: dict, title: str) -> dict:
    return storyboard.plan(script, title, "Cinematic 3D v1", SEGMENT_SECONDS[script["format"]])


def picture_target(frames: int, fmt: str) -> int:
    return min(max(round(frames * 0.55), 1), MAX_PICTURES[fmt] - (8 if fmt == "long" else 0))


def build_prompt(script: dict, board: dict, title: str) -> str:
    beats = {b["id"]: b for b in script["beats"]}
    segments, seen = [], set()
    for i, frame in enumerate(board["frames"], 1):
        entry = {"id": f"s{i:03}", "seconds": round(frame["duration"], 1), "says": frame["spec"]["say"]}
        if frame["beat_id"] not in seen:
            seen.add(frame["beat_id"])
            entry["idea"] = beats[frame["beat_id"]]["visual_intent"]
        segments.append(entry)
    return (f"Episode: {title}\nFormat: {'vertical Short, so keep the subject tall and centered' if script['format'] == 'short' else 'wide 16:9 video'}\n\n"
            f"Storyboard these {len(segments)} segments, using about {picture_target(len(segments), script['format'])} new pictures and recuts for the rest:\n"
            f"{json.dumps(segments, ensure_ascii=False, separators=(',', ':'))}")


def apply(script: dict, brief: dict, board: dict, shots: list[dict]) -> tuple[dict, list[dict]]:
    """Turn Claude's storyboard into frames. A scene that fails a check is never drawn: the shot becomes a recut instead."""
    beats, by_id = {b["id"]: b for b in script["beats"]}, {s.get("id"): s for s in shots}
    names = names_in(script, brief) - PLACES
    frames, rejected, recuts, pictures = [], [], 0, 0
    for i, frame in enumerate(board["frames"], 1):
        given = by_id.get(f"s{i:03}") or {}
        beat, say = beats[frame["beat_id"]], frame["spec"]["say"]
        if frames and frame["duration"] < MIN_SHOT_SECONDS:  # too brief to cut: the camera simply keeps going
            frames.append({**frame, "mode": "shot", "motion": motion.HOLD, "spec": {**frames[-1]["spec"], "say": say}})
            continue
        spec = {"say": say, "camera": given.get("camera") if given.get("camera") in cinema.CAMERAS else cinema.CAMERAS[i % 4]}
        scene = reword((given.get("scene") or "").strip())
        wants_picture = given.get("kind") != "recut" or not frames or recuts >= MAX_RECUTS
        why = (scene_problem(scene, names) if given else "Claude returned no shot") if wants_picture else None
        if why and given.get("kind") != "recut":
            rejected.append({"id": f"s{i:03}", "reason": why, "scene": scene})
        if frames and (not wants_picture or why or pictures >= MAX_PICTURES[script["format"]]):
            recuts += 1
            before = frames[-1]["spec"]
            focus = given.get("focus") if given.get("focus") in cinema.FOCUS else "center"
            if before.get("close") and before.get("focus") == focus:  # the same framing twice isn't a cut
                focus = {"left": "right", "right": "left", "center": "left"}[focus]
            spec.update(scene=before["scene"], close=True, focus=focus)
        else:
            recuts, pictures = 0, pictures + 1
            spec.update(scene=FALLBACK_SCENE if why else scene, close=False, focus="center")
        if given.get("caption") and caption_ok(given["caption"], beat, brief):
            spec["caption"] = given["caption"].strip()
        frames.append({**frame, "mode": "shot", "motion": "still", "spec": spec})
    return {**board, "frames": frames}, rejected


async def write(claude: Claude, job: dict, settings: dict, script: dict, brief: dict, board: dict, title: str, agent: str = "studio") -> tuple[dict, list[dict], float]:
    result = await claude.structured(
        agent=agent, job=job, settings=settings, system=f"{SYSTEM}\n\n{lessons()}".strip(), prompt=build_prompt(script, board, title), schema=SCHEMA,
        reserve_usd=RESERVE_USD, effort="low", max_tokens=min(max(12_000, len(board["frames"]) * 340), 40_000), kind="shots", model=MODEL_FAST,
    )
    merged, rejected = apply(script, brief, board, compose(result.data))
    return merged, rejected, result.cost_usd
