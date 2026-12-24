"""Word-level captions: Whisper finds the timing, the script supplies the spelling."""
import difflib
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import soundfile as sf

from ..config import ROOT

MODEL_DIR = ROOT / "models" / "whisper"


@lru_cache
def _model():
    from faster_whisper import WhisperModel

    return WhisperModel("base.en", device="cpu", compute_type="int8", download_root=str(MODEL_DIR))


def _norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def align(heard: list[dict], script_words: list[str]) -> list[dict]:
    """Keep Whisper's timing, but use the script's wording wherever the two line up."""
    a, b = [_norm(w["word"]) for w in heard], [_norm(w) for w in script_words]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op == "delete":  # Whisper heard something the script doesn't say: keep it out of the captions
            continue
        if op == "insert":  # Whisper missed words: attach them to the previous word's timing
            if out:
                out[-1]["word"] += " " + " ".join(script_words[j1:j2])
            continue
        if i2 - i1 == j2 - j1:
            out += [{**heard[i1 + k], "word": script_words[j1 + k]} for k in range(i2 - i1)]
            continue
        # Different word counts ("51 .1 %" for "51.1 percent"): spread the script's words over the same span
        start, end = heard[i1]["start"], heard[i2 - 1]["end"]
        step = (end - start) / (j2 - j1)
        out += [{"word": script_words[j1 + k], "start": round(start + k * step, 3), "end": round(start + (k + 1) * step, 3)} for k in range(j2 - j1)]
    return out


def _load_16k(audio: Path) -> np.ndarray:
    """Whisper wants 16 kHz mono; passing samples directly skips its own file decoder."""
    samples, rate = sf.read(audio, dtype="float32", always_2d=True)
    mono = samples.mean(axis=1)
    if rate == 16_000:
        return mono
    n = int(len(mono) * 16_000 / rate)
    return np.interp(np.linspace(0, len(mono) - 1, n), np.arange(len(mono)), mono).astype(np.float32)


def transcribe(audio: Path, script_text: str) -> list[dict]:
    segments, _ = _model().transcribe(_load_16k(audio), language="en", word_timestamps=True, beam_size=1)
    heard = [
        {"word": w.word.strip(), "start": round(float(w.start), 3), "end": round(float(w.end), 3)}
        for seg in segments for w in seg.words if w.word.strip()
    ]
    return align(heard, script_text.split())


def _stamp(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1_000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def lines(words: list[dict], max_words: int = 8, max_chars: int = 42) -> list[dict]:
    """Group words into readable caption lines, breaking early at sentence ends."""
    out, cur = [], []
    for w in words:
        cur.append(w)
        text = " ".join(x["word"] for x in cur)
        if len(cur) >= max_words or len(text) >= max_chars or w["word"][-1] in ".?!":
            out.append({"text": text, "start": cur[0]["start"], "end": cur[-1]["end"]})
            cur = []
    if cur:
        out.append({"text": " ".join(x["word"] for x in cur), "start": cur[0]["start"], "end": cur[-1]["end"]})
    return out


def write_srt(words: list[dict], path: Path) -> None:
    blocks = [f"{i}\n{_stamp(c['start'])} --> {_stamp(c['end'])}\n{c['text']}\n" for i, c in enumerate(lines(words), 1)]
    path.write_text("\n".join(blocks))
