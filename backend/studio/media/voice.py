"""Narration, from Kokoro (free, on this Mac) or ElevenLabs (online, paid by the character from the owner's plan)."""
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

from ..config import ROOT

MODEL_DIR = ROOT / "models" / "kokoro"
SAMPLE_RATE = 24_000
VOICES = ["am_michael", "am_adam", "am_eric", "am_onyx"]  # American male, per the persona spec
DEFAULT_VOICE = "am_michael"
SPEED = 0.93  # a little under full speed: the owner's pick by ear, 2026-11-03
LICENSE = "Kokoro-82M, Apache-2.0"
# ElevenLabs is What If's voice, from the owner's handoff document. Stock voices only: no clone of a real person.
ELEVEN_MODEL = "eleven_v4_turbo"  # the owner picked it over v4 by ear on 2026-12-25: half the listed price
ELEVEN_BEFORE = ("eleven_v4",)  # earlier models: their recordings are kept and reused, never bought again
ELEVEN_LICENSE = "ElevenLabs stock voice. Monetized videos need a paid ElevenLabs plan (Starter or higher)"
ELEVEN_LIMIT = 2_000  # characters in one request, the most ElevenLabs calls reliable
ELEVEN = {
    "eleven_brian": ("nPczCjzI2devNBz1zQrb", "Brian, deep and comforting"),
    "eleven_eric": ("cjVigY5qzO86Huf0OWal", "Eric, smooth and trustworthy"),
    "eleven_chris": ("iP95p4xoKVk53GoZ742B", "Chris, down-to-earth"),
    "eleven_matilda": ("XrExE9yKIg1WjnnlVkGX", "Matilda, knowledgeable"),
    "eleven_george": ("JBFqnCBsd6RMkjVDRZzb", "George, British storyteller"),
}
# Silence between beats. Kokoro paces sentences itself: without a model that reports timings, its pause settings do almost nothing.
BEAT_PAUSE = {"long": 0.55, "short": 0.25}
RESET_PAUSE = 0.9  # a longer breath before the story turns
RESET_PURPOSES = {"pattern_interrupt"}


@lru_cache
def _engine():
    from kokoro_onnx import Kokoro

    return Kokoro(str(MODEL_DIR / "kokoro-v1.0.onnx"), str(MODEL_DIR / "voices-v1.0.bin"))


class VoiceError(RuntimeError):
    """ElevenLabs couldn't record a line. Nothing retries by itself, because a retry can cost characters."""


def is_eleven(voice: str) -> bool:
    return voice in ELEVEN


def options() -> list[dict]:
    """Every narrator the hub can offer."""
    return [{"id": k, "label": f"{label} (ElevenLabs)"} for k, (_, label) in ELEVEN.items()] + \
        [{"id": v, "label": f"{v.removeprefix('am_').title()} (free, on this Mac)"} for v in VOICES]


def source(voice: str) -> tuple[str, str]:
    """Where a narration came from and its license, for the video's asset list."""
    if is_eleven(voice):
        return f"ElevenLabs {ELEVEN_MODEL}, voice {ELEVEN[voice][1]}", ELEVEN_LICENSE
    return f"Kokoro TTS, voice {voice}", LICENSE


def recipe(voice: str) -> str:
    """What makes a recording reusable. If any of this changes, the line is recorded again."""
    return f"{voice}|{ELEVEN_MODEL}" if is_eleven(voice) else f"{voice}|{SPEED}"


def recipes(voice: str) -> list[str]:
    """This voice's recipe, then the older ones whose recordings still count."""
    return [recipe(voice)] + ([f"{voice}|{m}" for m in ELEVEN_BEFORE] if is_eleven(voice) else [])


def _eleven(text: str, path: Path, voice: str, model: str | None = None) -> float:
    import httpx

    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        raise VoiceError("ELEVENLABS_API_KEY is missing from .env")
    if len(text) > ELEVEN_LIMIT:
        raise VoiceError(f"A line of {len(text):,} characters is over ElevenLabs' {ELEVEN_LIMIT:,} limit")
    try:
        reply = httpx.post("https://api.elevenlabs.io/v1/text-to-dialogue", params={"output_format": f"pcm_{SAMPLE_RATE}"}, headers={"xi-api-key": key},
                           json={"inputs": [{"text": text, "voice_id": ELEVEN[voice][0]}], "model_id": model or ELEVEN_MODEL, "language_code": "en"}, timeout=180)
    except httpx.HTTPError as exc:
        raise VoiceError(f"ElevenLabs didn't answer ({type(exc).__name__})") from None
    if reply.status_code != 200:
        try:
            detail = reply.json().get("detail")
        except ValueError:
            detail = None
        message = detail.get("message") if isinstance(detail, dict) else detail
        raise VoiceError(f"ElevenLabs refused ({reply.status_code}): {str(message or 'no reason given')[:300]}")
    samples = np.frombuffer(reply.content[:len(reply.content) // 2 * 2], dtype="<i2")
    if not len(samples):
        raise VoiceError("ElevenLabs sent back no audio")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.stem + ".part.wav")  # a half-written line must never pass for a finished one
    sf.write(partial, samples, SAMPLE_RATE)
    partial.replace(path)
    return len(samples) / SAMPLE_RATE


def speak(text: str, path: Path, voice: str = DEFAULT_VOICE, speed: float = SPEED) -> float:
    """Write `text` as a WAV file and return its length in seconds."""
    if is_eleven(voice):
        return _eleven(text, path, voice)
    samples, rate = _engine().create(text, voice=voice, speed=speed, lang="en-us")
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, samples, rate)
    return len(samples) / rate


def pauses_after(beats: list[dict], fmt: str) -> list[float]:
    """The silence after each beat: longer when the next beat turns the story, so the rhythm isn't a metronome."""
    following = [b.get("retention_purpose") for b in beats[1:]] + [None]
    return [RESET_PAUSE if fmt == "long" and purpose in RESET_PURPOSES else BEAT_PAUSE[fmt] for purpose in following]


def join(paths: list[Path], out: Path, pauses: list[float]) -> list[tuple[float, float]]:
    """Join beat recordings with the given pauses; returns each beat's (start, end) in the result."""
    parts, spans, t = [], [], 0.0
    for p, pause_seconds in zip(paths, pauses):
        samples, _ = sf.read(p, dtype="float32")
        length = len(samples) / SAMPLE_RATE
        spans.append((t, t + length))
        parts += [samples, np.zeros(int(SAMPLE_RATE * pause_seconds), dtype=np.float32)]
        t += length + pause_seconds
    sf.write(out, np.concatenate(parts), SAMPLE_RATE)
    return spans
