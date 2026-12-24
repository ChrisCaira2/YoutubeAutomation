"""Build the video with FFmpeg: drawn frames, film and hard cuts, mixed audio, Shorts captions."""
import json
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .visuals import HEAVY, STYLE, font, wrap

FPS = 30
# x264 tuned for stills. The hardware encoder made still frames visibly pulse every dozen frames.
STILL_ENCODE = {"preview": ["-crf", "24"], "final": ["-crf", "17"]}
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-g", "600", "-pix_fmt", "yuv420p"]
LUFS = -14


def run(args: list[str]) -> subprocess.CompletedProcess:
    done = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"FFmpeg failed: {done.stderr.strip()[-600:]}")
    return done


def clip(image: Path, seconds: float, size: tuple[int, int], out: Path, quality: str) -> None:
    """A still image held for `seconds`. No zooms or pans on stills: the channel owner's call, 2026-11-02."""
    frames = max(round(seconds * FPS), 2)
    run(["-loop", "1", "-framerate", str(FPS), "-i", str(image), "-vf", f"scale={size[0]}:{size[1]},format=yuv420p", "-frames:v", str(frames),
         "-r", str(FPS), *X264, *STILL_ENCODE[quality], "-an", str(out)])


def animate(images, size: tuple[int, int], out: Path, quality: str) -> None:
    """Drawn frames straight into the encoder, with the settings that let them join the still clips."""
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}",
               "-framerate", str(FPS), "-i", "-", "-vf", "format=yuv420p", "-r", str(FPS), *X264, *STILL_ENCODE[quality], "-an", str(out)]
    encoder = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for image in images:
            encoder.stdin.write(image.tobytes())
    finally:
        encoder.stdin.close()
    failure = encoder.stderr.read().decode()
    if encoder.wait():
        raise RuntimeError(f"FFmpeg failed: {failure.strip()[-600:]}")


def film(source: Path, start: float, end: float, slide: Path, box: tuple[int, int, int, int], seconds: float, size: tuple[int, int], out: Path, quality: str) -> None:
    """Archive film playing silently inside its slide. Short film holds on its last frame, and never loops or runs past `end`."""
    frames = max(round(seconds * FPS), 2)
    x, y, w, h = box
    place = (f"[0:v]fps={FPS},scale={w}:{h}:force_original_aspect_ratio=decrease,setsar=1,tpad=stop_mode=clone:stop_duration={seconds + 1:.2f}[f];"
             f"[1:v][f]overlay=x={x}+({w}-overlay_w)/2:y={y}+({h}-overlay_h)/2,format=yuv420p")
    run(["-ss", f"{start:.3f}", "-t", f"{max(end - start, 0.1):.3f}", "-i", str(source), "-loop", "1", "-framerate", str(FPS), "-i", str(slide),
         "-filter_complex", place, "-frames:v", str(frames), "-r", str(FPS), *X264, *STILL_ENCODE[quality], "-an", str(out)])


def concat(clips: list[Path], out: Path) -> None:
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(out)])


def caption_chunks(words: list[dict], max_words: int = 3) -> list[list[dict]]:
    """Up to three words at a time, never running across the end of a sentence."""
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) == max_words or w["word"][-1] in ".?!":
            chunks.append(cur)
            cur = []
    return chunks + ([cur] if cur else [])


def caption_track(words: list[dict], size: tuple[int, int], folder: Path, total: float) -> Path:
    """Shorts captions as a timed strip of transparent images (2-3 words at a time)."""
    folder.mkdir(parents=True, exist_ok=True)
    w, h = size
    size_px = int(w * 0.085)
    blank = folder / "blank.png"
    Image.new("RGBA", size, (0, 0, 0, 0)).save(blank)
    entries, t = [], 0.0
    chunks = caption_chunks(words)
    for i, chunk in enumerate(chunks):
        start, end = chunk[0]["start"], chunk[-1]["end"]
        if start > t:
            entries.append((blank, start - t))
        img = Image.new("RGBA", size, (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        text = " ".join(c["word"] for c in chunk).upper()
        rows = wrap(d, text, HEAVY, size_px, int(w * 0.8))
        f = font(HEAVY, size_px)
        y = h * 0.68  # inside the safe area, above the app's buttons and title
        for row in rows:
            tw = d.textlength(row, font=f)
            d.text(((w - tw) / 2, y), row, font=f, fill=STYLE["amber"] if i % 2 else STYLE["cream"], stroke_width=max(int(size_px * 0.08), 3), stroke_fill=(0, 0, 0))
            y += size_px * 1.1
        path = folder / f"cap-{i:04}.png"
        img.save(path, compress_level=1)
        next_start = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else total
        hold = max(min(next_start, end + 0.25) - start, 0.05)
        entries.append((path, hold))
        t = start + hold
    if t < total:
        entries.append((blank, total - t))
    listing = folder / "track.txt"
    # The concat format needs the last file repeated for its duration to count.
    lines = [f"file '{p.resolve()}'\nduration {d:.3f}\n" for p, d in entries] + [f"file '{entries[-1][0].resolve()}'\n"]
    listing.write_text("".join(lines))
    return listing


def word_track(words: list[dict], size: tuple[int, int], folder: Path, total: float, fmt: str) -> tuple[Path, int]:
    """Captions a few words at a time, with the word being said in yellow: the sketch look's captions.

    Drawn as a strip across the lower part of the frame, returned with the height it sits at.
    """
    folder.mkdir(parents=True, exist_ok=True)
    w, h = size
    size_px = int(min(w, h) * (0.06 if fmt == "long" else 0.075))
    strip_h = int(size_px * 2.6)
    y = int(h * (0.83 if fmt == "long" else 0.66))
    f = font(HEAVY, size_px)
    stroke = max(int(size_px * 0.12), 3)
    blank = folder / "blank.png"
    Image.new("RGBA", (w, strip_h), (0, 0, 0, 0)).save(blank)
    entries, t = [], 0.0
    chunks = caption_chunks(words, 4)
    for i, chunk in enumerate(chunks):
        next_start = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else total
        chunk_end = max(min(next_start, chunk[-1]["end"] + 0.25), chunk[-1]["end"])
        if chunk[0]["start"] > t:
            entries.append((blank, chunk[0]["start"] - t))
            t = chunk[0]["start"]
        owner = [k for k, c in enumerate(chunk) for _ in c["word"].split()]  # a word Whisper missed rides along with the one before it
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        rows = wrap(probe, " ".join(c["word"].upper() for c in chunk), HEAVY, size_px, int(w * 0.86))
        for k in range(len(chunk)):
            img = Image.new("RGBA", (w, strip_h), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            n, row_y = 0, (strip_h - len(rows) * size_px * 1.1) / 2
            for row in rows:
                parts = row.split()
                x = (w - d.textlength(row, font=f)) / 2
                for part in parts:
                    said = n < len(owner) and owner[n] == k
                    d.text((x, row_y), part, font=f, fill=(245, 197, 24) if said else (255, 255, 255), stroke_width=stroke, stroke_fill=(0, 0, 0))
                    x += d.textlength(part + " ", font=f)
                    n += 1
                row_y += size_px * 1.1
            path = folder / f"cap-{i:04}-{k}.png"
            img.save(path, compress_level=1)
            end = chunk[k + 1]["start"] if k + 1 < len(chunk) else chunk_end
            hold = max(end - t, 0.04)
            entries.append((path, hold))
            t += hold
    if t < total:
        entries.append((blank, total - t))
    listing = folder / "track.txt"
    lines = [f"file '{p.resolve()}'\nduration {d:.3f}\n" for p, d in entries] + [f"file '{entries[-1][0].resolve()}'\n"]
    listing.write_text("".join(lines))
    return listing, y


def finish(video: Path, narration: Path, out: Path, size: tuple[int, int], quality: str,
           music: Path | None = None, burn: Path | None = None, burn_y: int = 0) -> None:
    """Mix narration and ducked music, normalize loudness, burn captions if given (at height burn_y), and write the MP4."""
    inputs = ["-i", str(video), "-i", str(narration)]
    next_i = 2
    filters = []
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        filters += [
            f"[{next_i}:a]aresample=48000,volume=0.22[bed]",
            "[1:a]aresample=48000,asplit=2[voice][key]",
            "[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[ducked]",
            f"[voice][ducked]amix=inputs=2:duration=first:normalize=0,loudnorm=I={LUFS}:TP=-1.5:LRA=11[a]",
        ]
        next_i += 1
    else:
        filters.append(f"[1:a]aresample=48000,loudnorm=I={LUFS}:TP=-1.5:LRA=11[a]")
    if burn:
        inputs += ["-f", "concat", "-safe", "0", "-i", str(burn)]
        filters.append(f"[{next_i}:v]format=rgba[caps];[0:v][caps]overlay=0:{burn_y}:shortest=1,format=yuv420p[v]")
        video_map = ["-map", "[v]", *X264, *STILL_ENCODE[quality]]
    else:
        video_map = ["-map", "0:v", "-c:v", "copy"]
    run([*inputs, "-filter_complex", ";".join(filters), *video_map, "-map", "[a]",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-shortest", str(out)])
    _trim_loudness(out)


def _trim_loudness(out: Path) -> None:
    """One normalizing pass can land a little off; measure the result and correct it exactly."""
    measured = loudness(out)
    if measured is None or abs(measured - LUFS) <= 0.5:
        return
    fixed = out.with_name(f"{out.stem}-level{out.suffix}")
    run(["-i", str(out), "-c:v", "copy", "-af", f"volume={LUFS - measured:.2f}dB,alimiter=limit=0.84:level=disabled",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(fixed)])
    fixed.replace(out)


def probe(path: Path) -> dict:
    done = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                          capture_output=True, text=True, check=True)
    data = json.loads(done.stdout)
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    num, den = video["r_frame_rate"].split("/")
    return {
        "width": video["width"], "height": video["height"], "fps": round(int(num) / int(den), 2),
        "duration": float(data["format"]["duration"]), "codec": video["codec_name"], "pix_fmt": video.get("pix_fmt"),
        "has_audio": audio is not None,
    }


def loudness(path: Path) -> float | None:
    done = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    matches = re.findall(r"I:\s+(-?[\d.]+) LUFS", done.stderr)
    return float(matches[-1]) if matches else None

