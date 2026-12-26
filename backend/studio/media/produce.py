"""One video from script to MP4. Runs entirely on this Mac, and re-running reuses finished work."""
import hashlib
import json
from pathlib import Path

from ..config import PICTURE, ROOT, VISUAL_STYLE
import numpy as np
import soundfile as sf

from . import assemble, captions, cartoon, cinema, footage, motion, photos, sketch, slide_writer, slides, spoken, storyboard, visuals, voice  # noqa: F401 (slides, cartoon, cinema and sketch register their layouts)

SIZES = {
    ("long", "preview"): (960, 540), ("long", "final"): (1920, 1080),
    ("short", "preview"): (540, 960), ("short", "final"): (1080, 1920),
}
MUSIC_DIR = ROOT / "assets" / "music"
CUT_LEAD_SECONDS = 0.05  # the new slide lands just ahead of the word it goes with
MIN_SLIDE_SECONDS = 0.4
MAX_FRAME_SECONDS = {"long": 15.0, "short": 5.0}  # slides hold until the voice finishes them; these are hard limits
# Frames drawn in place of art that needs an image model or a rights-cleared photo.
STAND_IN_MODES = {"illustration", "photo"}
SKETCH_MODES = {"picture", "item", "shot"}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def music_track() -> dict | None:
    """The first track in assets/music/manifest.json: [{"file", "source", "license"}]."""
    manifest = MUSIC_DIR / "manifest.json"
    if not manifest.exists():
        return None
    for track in json.loads(manifest.read_text()):
        if (MUSIC_DIR / track["file"]).exists():
            return track
    return None


def make_storyboard(script: dict, title: str, folder: Path) -> dict:
    """Plan the frames with code alone and draw a contact sheet for review."""
    board = storyboard.plan(script, title, visuals.STYLE["name"])
    draw_storyboard(board, script["format"], folder)
    return board


def draw_storyboard(board: dict, fmt: str, folder: Path) -> None:
    size = SIZES[(fmt, "preview")]
    frames_dir = folder / "frames" / "sheet"
    sheet = []
    for i, frame in enumerate(board["frames"], 1):
        file = f"f{i:04}.png"
        visuals.render(frame["mode"], size, frame["spec"], frames_dir / file)
        sheet.append({**frame, "file": file})
    visuals.contact_sheet(sheet, frames_dir, folder / "contact-sheet.png", vertical=fmt == "short")


def _record(beats: list[dict], fmt: str, folder: Path, voice_name: str, progress, names: dict[str, str] | None = None) -> tuple[Path, list[tuple[float, float]]]:
    paths = []
    for i, beat in enumerate(beats, 1):
        said = spoken.normalize(beat["narration"], names)  # "1962" must come out as "nineteen sixty-two"
        tags = [hashlib.sha256(f"{r}|{said}".encode()).hexdigest()[:12] for r in voice.recipes(voice_name)]
        wav = folder / "beats" / f"{beat['id']}-{tags[0]}.wav"
        if not wav.exists():
            # The same words may already be recorded: under another beat's number, or on an earlier model. Never pay for a line twice.
            wav = next((f for t in tags for f in sorted((folder / "beats").glob(f"*-{t}.wav"))), wav)
        if not wav.exists():
            voice.speak(said, wav, voice_name)
        paths.append(wav)
        progress(f"Recorded narration for beat {i} of {len(beats)}")
    narration = folder / "narration.wav"
    return narration, voice.join(paths, narration, voice.pauses_after(beats, fmt))


def _word_times(words: list[dict]) -> list[tuple[float, float]]:
    """One (start, end) per script word. Captions attach words Whisper missed to the word before them."""
    return [(w["start"], w["end"]) for w in words for _ in w["word"].split()]


def _cuts(group: list[dict], times: list[tuple[float, float]], start: float, end: float) -> list[float] | None:
    """Where each slide starts: as its first word is spoken. None if the slides' text doesn't line up with the words."""
    counts = [len(f["spec"].get("say", "").split()) for f in group]
    if not times or not all(counts) or sum(counts) != len(times):
        return None
    cuts, spoken = [start], 0
    for count in counts[:-1]:
        spoken += count
        cuts.append(min(max(times[spoken][0] - CUT_LEAD_SECONDS, cuts[-1] + MIN_SLIDE_SECONDS), end - MIN_SLIDE_SECONDS))
    return cuts


def _timeline(frames: list[dict], spans: list[tuple[float, float]], beats: list[dict], words: list[dict] | None = None) -> list[dict]:
    """Keep each slide up until the voice has finished saying what's on it, using the real word times."""
    out, spans_by_beat = [], {b["id"]: s for b, s in zip(beats, spans)}
    ordered = [b["id"] for b in beats]
    times = _word_times(words or [])
    if len(times) != sum(len(b["narration"].split()) for b in beats):
        times = []  # Whisper and the script disagree too much to trust: fall back to planned shares
    used = 0
    for n, beat_id in enumerate(ordered):
        group = [f for f in frames if f["beat_id"] == beat_id]
        start, end = spans_by_beat[beat_id]
        if n + 1 < len(ordered):
            end = spans_by_beat[ordered[n + 1]][0]  # hold through the pause
        count = len(beats[n]["narration"].split())
        cuts = _cuts(group, times[used:used + count], start, end)
        used += count
        if cuts:
            for f, a, b in zip(group, cuts, cuts[1:] + [end]):
                out.append({**f, "start": round(a, 3), "duration": round(b - a, 3)})
            continue
        planned = sum(f["duration"] for f in group) or 1
        t = start
        for f in group:
            seconds = (end - start) * f["duration"] / planned
            out.append({**f, "start": round(t, 3), "duration": round(seconds, 3)})
            t += seconds
    return out


def limit_holds(timeline: list[dict], fmt: str, beats: list[dict] | None = None) -> list[dict]:
    """Holds are planned on estimated times, so the real voice can run one over the limit. That frame gets its own slide, with its whole sentence."""
    narration = {b["id"]: b["narration"] for b in beats or []}
    out, shown = [], 0.0
    for frame in timeline:
        shown = shown + frame["duration"] if frame.get("motion") == motion.HOLD else frame["duration"]
        # A sketch has no text slide to fall back to, and its holds are planned well inside the limit.
        if frame.get("motion") == motion.HOLD and shown > MAX_FRAME_SECONDS[fmt] and frame["mode"] not in motion.ANIMATED | SKETCH_MODES:
            spec = frame["spec"]
            frame = {**frame, "mode": "statement", "motion": motion.BUILD,
                     "spec": {"say": spec["say"], "headline": storyboard.whole_sentence(spec["say"], narration.get(frame["beat_id"], "")), "sport": spec.get("sport"), "theme": spec.get("theme")}}
            shown = frame["duration"]
        out.append(frame)
    return out


def split_long(timeline: list[dict], fmt: str, words: list[dict] | None = None) -> list[dict]:
    """One long sentence can keep a slide up past the limit (job 19: 17.7 s). It's divided at a comma or a joining
    word, and each later part gets its own slide as it's spoken, so video QA never has to send the job back for it."""
    limit = MAX_FRAME_SECONDS[fmt]
    out = []
    for frame in timeline:
        said = frame["spec"].get("say", "").split()
        if frame["duration"] <= limit or frame.get("motion") in (motion.HOLD, "film") or frame["mode"] in motion.ANIMATED | SKETCH_MODES or len(said) < 6:
            out.append(frame)
            continue
        parts = -(-frame["duration"] // (limit * 0.8))  # pieces well inside the limit
        pieces = storyboard._split_long(said, max(-(-len(said) // int(parts)), 3))
        end = frame["start"] + frame["duration"]
        spoken = [a for a, _ in _word_times(words or []) if frame["start"] - 0.2 <= a < end]
        cuts, done = [frame["start"]], 0
        for piece in pieces[:-1]:
            done += len(piece.split())
            at = spoken[done] - CUT_LEAD_SECONDS if len(spoken) == len(said) else frame["start"] + frame["duration"] * done / len(said)
            cuts.append(min(max(at, cuts[-1] + MIN_SLIDE_SECONDS), end - MIN_SLIDE_SECONDS))
        for i, (piece, a, b) in enumerate(zip(pieces, cuts, cuts[1:] + [end])):
            spec = frame["spec"]
            if i:
                headline = storyboard._pull(piece)
                spec = {"say": piece, "headline": headline if not slide_writer.cut_off_text({"headline": headline}) else storyboard._pull(" ".join(said)),
                        "sport": spec.get("sport"), "theme": spec.get("theme")}
            out.append({**frame, "start": round(a, 3), "duration": round(b - a, 3), "spec": {**spec, "say": piece},
                        **({"mode": "statement", "motion": motion.BUILD} if i else {})})
    return out


def with_intro(beats: list[dict], board: dict) -> list[dict]:
    """The Professor's welcome is its own short beat at the start, outside the approved script."""
    first = board["frames"][0] if board["frames"] else {}
    if first.get("beat_id") != "intro":
        return beats
    return [{"id": "intro", "narration": first["spec"]["say"], "on_screen_text": "", "visual_intent": "The Professor's welcome", "retention_purpose": "hook"}] + beats


def mouth(narration: Path, start: float, seconds: float) -> list[float]:
    """How open the Professor's mouth is in each video frame: how loud his voice is, from 0 to 1."""
    samples, rate = sf.read(narration, dtype="float32")
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    step = rate // assemble.FPS
    clip = samples[int(start * rate):int((start + seconds) * rate)]
    levels = [float(np.sqrt(np.mean(clip[i:i + step] ** 2))) for i in range(0, max(len(clip) - step, 0), step)]
    loudest = max(levels, default=0) or 1.0
    return [round(min(level / (loudest * 0.6), 1.0), 3) for level in levels]


def render_video(script: dict, board: dict, folder: Path, quality: str = "preview", voice_name: str = voice.DEFAULT_VOICE,
                 progress=lambda message: None, names: dict[str, str] | None = None) -> dict:
    fmt, beats = script["format"], with_intro(script["beats"], board)
    size = SIZES[(fmt, quality)]
    folder.mkdir(parents=True, exist_ok=True)

    redrawn = sketch.draw_pictures(board, fmt, folder, progress) if any(f["mode"] in SKETCH_MODES for f in board["frames"]) else 0
    if redrawn:
        progress(f"Drew {redrawn} missing pictures")
    narration, spans = _record(beats, fmt, folder, voice_name, progress, names)
    progress("Timing word-level captions")
    text = " ".join(b["narration"] for b in beats)
    words = captions.transcribe(narration, text)
    srt = folder / "captions.srt"
    captions.write_srt(words, srt)
    (folder / "words.json").write_text(json.dumps(words))

    timeline = split_long(limit_holds(_timeline(board["frames"], spans, beats, words), fmt, beats), fmt, words)
    timeline = cinema.choreograph(motion.keep_playing(timeline), words)
    for frame in timeline:
        if frame["mode"] == "intro":
            frame["spec"] = {**frame["spec"], "mouth": mouth(narration, frame["start"], frame["duration"])}
    (folder / "timeline.json").write_text(json.dumps(timeline))
    frames_dir, clips_dir = folder / "frames" / quality, folder / "clips" / quality
    clips_dir.mkdir(parents=True, exist_ok=True)
    clips = []
    for i, frame in enumerate(timeline, 1):
        image = frames_dir / f"f{i:04}.png"
        out = clips_dir / f"c{i:04}.mp4"
        if frame["mode"] == "archive_film":
            spec = frame["spec"]
            visuals.render(frame["mode"], size, {k: v for k, v in spec.items() if k != "poster"}, image)
            assemble.film(Path(spec["film_file"]), spec["film_start"], spec["film_end"], image, slides.film_box(size), frame["duration"], size, out, quality)
            clips.append(out)
        else:
            visuals.render(frame["mode"], size, frame["spec"], image)
            total = max(round(frame["duration"] * assemble.FPS), 2)
            building = motion.build_frames(frame, total)
            if building:
                built = clips_dir / f"c{i:04}-build.mp4"
                assemble.animate(motion.frames(frame, size, building), size, built, quality)
                clips.append(built)
            if total - building >= 2:  # an animated slide is all movement, with nothing left to hold
                assemble.clip(image, (total - building) / assemble.FPS, size, out, quality)
                clips.append(out)
        if i % 5 == 0 or i == len(timeline):
            progress(f"Rendered frame {i} of {len(timeline)}")

    progress("Mixing audio and assembling the video")
    silent = folder / f"silent-{quality}.mp4"
    assemble.concat(clips, silent)
    total = assemble.probe(silent)["duration"]
    track = music_track()
    music_path = MUSIC_DIR / track["file"] if track else None
    burn, burn_y = None, 0
    if VISUAL_STYLE == "sketch":  # the model channel captions every word, highlighting the one being said
        burn, burn_y = assemble.word_track(words, size, folder / "captions" / quality, total, fmt)
    elif fmt == "short":
        burn = assemble.caption_track(words, size, folder / "captions" / quality, total)
    video = folder / f"{quality}.mp4"
    assemble.finish(silent, narration, video, size, quality, music_path, burn, burn_y)
    info = assemble.probe(video)

    drawn = sum(1 for f in timeline if f["mode"] not in STAND_IN_MODES | SKETCH_MODES and f["mode"] not in ("real_photo", "archive_film"))
    pictures = {f["spec"]["picture"] for f in timeline if f["mode"] in SKETCH_MODES and f["spec"].get("picture")}
    assets = [
        {"path": str(frames_dir), "kind": "image", "source": f"Drawn by code ({board['style_bible']}): {drawn} frames", "license": "Original work", "sha256": None},
        {"path": str(narration), "kind": "narration", "source": voice.source(voice_name)[0], "license": voice.source(voice_name)[1], "sha256": _sha(narration)},
        {"path": str(srt), "kind": "captions", "source": "Whisper timing with the script's wording", "license": "Generated from our own script", "sha256": _sha(srt)},
    ]
    if pictures:
        assets.append({"path": str(folder / "pictures"), "kind": "image", "source": f"AI-generated with {PICTURE.name} on this Mac: {len(pictures)} pictures",
                       "license": f"Model under {PICTURE.license}; the pictures are ours to use", "sha256": None})
    used = photos.used_in(timeline)
    for p in used:
        path = photos.PHOTO_DIR / p["file"]
        assets.append({"path": str(path), "kind": "image", "source": f"{p['author']}: {p['source_url']}", "license": p["license"], "sha256": _sha(path)})
    film_used = footage.used_in(timeline)
    for f in film_used:
        path = footage.FILM_DIR / f["file"]
        assets.append({"path": str(path), "kind": "video", "source": f"{f['author']}: {f['source_url']}", "license": f["license"], "sha256": _sha(path)})
    (folder / "credits.txt").write_text((photos.credits_text(used) if used else "") + (footage.credits_text(film_used) if film_used else ""))
    if track:
        assets.append({"path": str(music_path), "kind": "music", "source": track["source"], "license": track["license"], "sha256": _sha(music_path)})
    return {
        "render": {"path": str(video), "preview": quality == "preview", "width": info["width"], "height": info["height"],
                   "fps": round(info["fps"]), "duration_seconds": round(info["duration"], 2)},
        "asset_manifest": {"assets": assets},
        "timeline": timeline,
        "words": words,
        "has_music": bool(track),
    }
