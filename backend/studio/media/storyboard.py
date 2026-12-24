"""Turn a script into timed frames, for free, from each beat's visual intent.

A beat runs longer than one visual should, so it's split at sentence ends into
frames that change every few seconds, cycling visual modes to avoid a slideshow.
"""
import re

# Long-form slides hold long enough to read the analysis: the owner's call (2026-11-02). Shorts stay quick.
SEGMENT_SECONDS = {"long": 8.0, "short": 3.5}  # 2.5 chopped sentences into pieces like "that 1 in" and "60 was really a bet"
QUARTERS = ["Q1", "Q2", "Q3", "Q4"]
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?:%| percent\b)?")
# A chart needs a real list of comparable values ("23, 18, 28, 31"), never stray numbers from a sentence.
VALUE_LIST = re.compile(r"\d+(?:\.\d+)?(?:,\s*\d+(?:\.\d+)?){2,}")
DATE = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:st|nd|rd|th)?,?(?:\s+\d{4})?")
YEAR = re.compile(r"\b(?:18|19|20)\d{2}\b")
CHAPTER = re.compile(r"\bchapter\s+\d+:?", re.I)
WORDS_PER_SECOND = 2.5
# Where a sentence can be divided and still read as a phrase on each side.
BREAK_BEFORE = {"and", "but", "because", "which", "who", "when", "while", "so", "then", "after", "before", "until", "where", "if", "though", "although", "as", "with"}


def sport_of(title: str) -> str:
    t = title.lower()
    for sport, words in {
        "basketball": ("wilt", "basketball", "nba", "laettner", "villanova"),
        "football": ("namath", "touchdown", "super bowl", "immaculate", "montana", "catch"),
        "baseball": ("home run", "ruth", "dimaggio", "aaron", "world series", "gibson", "shot heard", "larsen", "red sox"),
    }.items():
        if any(w in t for w in words):
            return sport
    return "generic"


def numbers_in(text: str) -> list[str]:
    """Stats worth showing big: dates and years don't count, or "March 2, 1962" would headline a "2"."""
    text = YEAR.sub(" ", DATE.sub(" ", text))
    return [n.rstrip(",").replace(" percent", "%") for n in NUMBER.findall(text)]


def chart_values(text: str) -> list[str]:
    match = VALUE_LIST.search(text)
    return [v.strip() for v in match.group().split(",")] if match else []


def primary_mode(intent: str, numbers: list[str]) -> str:
    t = intent.lower()
    if "chart" in t or re.search(r"\bbars?\b", t) or "graph" in t:
        if chart_values(intent):
            return "chart"
        return "scoreboard" if numbers else "text_card"
    if "scoreboard" in t:
        return "scoreboard"
    if "professor" in t:
        return "professor"
    if "diagram" in t or "court" in t or "field" in t or "play " in t:
        return "diagram"
    if "photo" in t or "archive" in t:
        return "photo"
    if "illustrat" in t or "silhouette" in t or "figure" in t:
        return "illustration"
    return "text_card"


def _sentences(narration: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.?!])\s+(?=[A-Z\"“])", narration) if s.strip()]


def _split_long(words: list[str], limit: int) -> list[str]:
    """A sentence too long for one visual, divided at punctuation or a joining word, never mid-phrase."""
    out, start = [], 0
    while len(words) - start > limit:
        end, floor = start + limit, start + max(limit // 2, 2)
        cut = next((k for k in range(end, floor - 1, -1) if words[k - 1][-1] in ",;:—"), None)
        cut = cut or next((k for k in range(end, floor - 1, -1) if words[k].lower() in BREAK_BEFORE), end)
        out.append(words[start:cut])
        start = cut
    rest = words[start:]
    if len(rest) < 3 and out:  # no stray "pointed." on a slide of its own
        out[-1] += rest
    elif rest:
        out.append(rest)
    return [" ".join(part) for part in out]


def _segments(narration: str, target: float) -> list[str]:
    """Group sentences into pieces of about `target` seconds; split long sentences at commas."""
    pieces = []
    for s in _sentences(narration):
        if len(s.split()) / WORDS_PER_SECOND > target * 1.5 and "," in s:
            pieces += [p.strip() for p in re.split(r"(?<=,)\s+", s)]
        else:
            pieces.append(s)
    limit = max(int(target * WORDS_PER_SECOND * 1.25), 3)
    out, cur = [], ""
    for p in pieces:
        words = p.split()
        if len(words) > limit:
            if cur:
                out.append(cur)
                cur = ""
            out += _split_long(words, limit)
            continue
        probe = f"{cur} {p}".strip()
        if cur and len(probe.split()) / WORDS_PER_SECOND > target:
            out.append(cur)
            cur = p
        else:
            cur = probe
    return out + ([cur] if cur else [])


def _pull(text: str) -> str:
    """Text for a slide: capitalized and without a dangling comma. Never shortened: the owner's rule, 2026-11-05."""
    shown = text.strip().rstrip(",;:")
    return shown[:1].upper() + shown[1:]


def whole_sentence(say: str, narration: str) -> str:
    """What a text slide shows for a piece of narration: the complete sentence it belongs to, since a viewer can't read half of one."""
    target = re.sub(r"\W", "", say.lower())
    for sentence in _sentences(narration):
        if target and target in re.sub(r"\W", "", sentence.lower()):
            return _pull(sentence)
    return _pull(say)


def plan(script: dict, title: str, style: str, seconds: float | None = None) -> dict:
    fmt = script["format"]
    target = seconds or SEGMENT_SECONDS[fmt]
    sport = sport_of(title)
    frames, t, last_mode = [], 0.0, None
    for beat in script["beats"]:
        narration, intent = beat["narration"], beat["visual_intent"]
        segments = _segments(narration, target) or [narration]
        words_total = max(sum(len(s.split()) for s in segments), 1)
        beat_seconds = beat.get("est_seconds") or words_total / WORDS_PER_SECOND
        for i, seg in enumerate(segments):
            seconds = beat_seconds * len(seg.split()) / words_total
            seg_numbers = numbers_in(seg)
            if i == 0:
                # The big number must be the one the viewer is told about, so it comes from the
                # on-screen text. A chapter number isn't a stat, and visual notes are only directions.
                numbers = numbers_in(CHAPTER.sub("", beat["on_screen_text"]))
                mode = primary_mode(intent, numbers)
                if mode == "chart":
                    numbers = chart_values(intent)
                headline = beat["on_screen_text"] or _pull(seg)
            else:
                numbers = seg_numbers
                mode = "scoreboard" if seg_numbers else "text_card"
                headline = _pull(seg)
            if mode == last_mode:  # never the same look twice in a row
                mode = {"illustration": "text_card", "chart": "text_card"}.get(mode, "illustration")
            spec = {"headline": headline, "numbers": numbers, "sport": sport, "say": seg}
            if mode == "chart" and len(numbers) == 4 and "quarter" in (intent + narration).lower():
                spec["labels"] = QUARTERS
            frames.append({
                "beat_id": beat["id"], "start": round(t, 2), "duration": round(seconds, 2), "mode": mode,
                "prompt": intent, "motion": "still", "spec": spec,
            })
            t += seconds
            last_mode = mode
    return {"style_bible": style, "frames": frames}
