"""Stage 4: Claude reads the stream around each moment and says whether it makes a clip, where to cut it,
and what to call it. Cuts are then moved onto word boundaries, so a clip never starts or ends mid-word.

Claude gets the transcript, the signal notes and a few small frames around each peak. The frames were added
2026-11-12, after an IRL skit with a GTA-style overlay read like gameplay from the words alone.
"""
import base64
import json
import re
import subprocess
from pathlib import Path

import anthropic

from studio.llm import _schema_problem, answer_text, api_schema, usage_cost

from . import transcribe
from .db import DB, now

# What Claude can call a moment. Older clips may carry a kind no longer listed; the hub shows those as they are.
MOMENT_KINDS = ["glitch_chaos", "clueless", "funny", "big_play", "chase_shootout", "reaction", "story_reveal", "informative", "other"]


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["moments"],
    "properties": {"moments": {"type": "array", "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["id", "keep", "gta", "unique", "hook", "standalone", "payoff", "start", "end", "moment", "title", "banner", "caption", "hashtags", "reason"],
        "properties": {
            "id": {"type": "integer"},
            "keep": {"type": "boolean"},
            "gta": {"type": "boolean"},
            "unique": {"type": "integer", "minimum": 0, "maximum": 10},
            "hook": {"type": "integer", "minimum": 0, "maximum": 10},
            "standalone": {"type": "integer", "minimum": 0, "maximum": 10},
            "payoff": {"type": "integer", "minimum": 0, "maximum": 10},
            "start": {"type": "number"},
            "end": {"type": "number"},
            "moment": {"type": "string", "enum": MOMENT_KINDS},
            "title": {"type": "string"},
            "banner": {"type": "string"},
            "caption": {"type": "string"},
            "hashtags": {"type": "array", "items": {"type": "string"}},
            "reason": {"type": "string"},
        },
    }}},
}

SYSTEM = """You pick short-form clips for {channel}, a YouTube Shorts and TikTok channel of GTA 6 stream highlights.

For each moment you get the stream's transcript around a peak in the signals (loudness, raised voice, scene cuts,
speech speed, hype phrases, chat speed and emotes), with times in seconds from the start of the excerpt, and a few
frames from around the peak. Use the frames to tell what's on screen: GTA gameplay, a menu or loading screen, the
streamer's camera, or real life. A moment with little talking can still be a clip when the frames show action.

A strong clip:
- hooks in the first two seconds: it starts on the action or the line that makes you stay, not on setup;
- stands alone: someone scrolling, who has never seen this streamer, understands it without context;
- pays off quickly: the funny, shocking or impressive part lands, and the clip ends soon after it.
Kinds of moment worth clipping (the "moment" field):
- glitch_chaos: a glitch, broken physics, or chaos nobody planned;
- clueless: something wild happens and the streamer doesn't notice or gets it completely wrong. Chat is the tell:
  it erupts (KEKW, Clueless, WTF, "behind you") while the streamer carries on. The viewer is in on it; let the clip
  run long enough to show both what happened and that the streamer missed it;
- funny: a genuinely funny line, NPC, fail or bit, landing on the laugh;
- big_play: a crazy piece of gameplay: an impossible escape, stunt, shot, jump or save;
- chase_shootout: a chase or shootout with a payoff;
- reaction: a big streamer reaction, when what caused it is on screen too;
- story_reveal: a story moment or reveal;
- informative: the streamer shows or explains something useful or surprising about the game: a secret, a hidden
  detail, a trick, how something works, a money or speed tip. It must be clear and complete within the clip, and
  worth knowing for someone who plays; score its hook on how surprising the fact is, not on loudness;
- other: anything else.
Weigh them evenly: a quiet informative or clueless moment can score as high as a loud one.

What actually gets views (the channel's own YouTube numbers, 2026-11-23): one-of-a-kind moments built around
something strange and specific (a fight in a G-string with a broken pool cue, jumping a raised drawbridge, an
alligator taking someone off a boat, a shop full of birds). The same stream gets clipped by dozens of channels, and
YouTube shows only a copy or two of the same moment, so generic GTA beats (a cop chase, a crash, a wanted level,
getting busted or Wasted, stealing a car) get fewer views. That goes in the unique score only, which lifts the
best moments higher. Rate hook, standalone and payoff on their own merits: a well-cut ordinary moment is still a
good clip and keeps its marks.
{game_rule}

For each moment return:
- keep: whether it should become a clip;
- gta: whether GTA gameplay (any GTA game) is what's on screen in this moment;
- unique: 0-10, how one-of-a-kind it is: would a viewer have seen this in another GTA clip this week? A routine
  chase, crash or wanted level is 2-4 at most; something nobody else will have, with a strange specific image
  at its centre, is 8-10. A high score lifts the moment above the rest; a low one costs it nothing;
- hook, standalone, payoff: 0-10 each, honestly (most moments aren't clips);
- start and end in excerpt seconds: {min_s}-{max_s} seconds long, ending just after the payoff. Start on the gameplay
  that leads into the moment, not on the reaction: a viewer should see what happened (the crash, the chase, the NPC),
  usually 5 to 10 seconds before the streamer reacts. They'll be moved onto word boundaries;
- moment: the kind;
- title: under 70 characters, saying what happens as a viewer would put it. No ALL CAPS, no emoji spam, nothing
  that didn't happen. Use the streamer's name when it helps;
{banner_rule}- caption: one short line for the description;
- hashtags: 3 to 6, no spaces, starting with the tag of the game on screen (#GTA6 only for GTA 6; #GTA5 for GTA V,
  #GTA4 for GTA IV, and so on), never a tag for a game that isn't shown;
- reason: one sentence on why, for the owner checking your picks.
Return every moment you were given, by id."""


BANNER_RULE = """- banner: the line shown in a white box across the middle of the video, the whole way through, to stop the scroll:
  10 to 20 words in the third person, starting with the streamer's name (or the short name fans use), setting up
  what happens without giving away the ending. Name the strange, specific thing early (the alligator, the drawbridge). Put the 2 to 4 words that carry the drama in CAPITALS, and end with
  "..." and 2 or 3 emoji that fit, like: xQc thought he FINALLY lost the cops until a HELICOPTER showed up out of
  NOWHERE... 😭🚁👀  Only what really happened;
"""

BANNERS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["banners"],
                  "properties": {"banners": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "banner"],
                                                                        "properties": {"id": {"type": "integer"}, "banner": {"type": "string"}}}}}}


class BudgetExceeded(Exception):
    pass


def capped(db: DB) -> bool:
    """This month's cap has been hit: moments found from now on are never judged."""
    return db.setting("capped_month") == now()[:7]


def clock(t: float) -> str:
    return f"{int(t // 60):02}:{t % 60:04.1f}"


def excerpt(words: list[dict], start: float, end: float) -> str:
    """The transcript between two times, one line per sentence or pause, each with its time from `start`."""
    lines, line, line_start = [], [], None
    for w in words:
        if w["start"] < start or w["start"] > end:
            continue
        if line and (w["start"] - line[-1]["end"] > 1.2 or len(line) >= 18):
            lines.append(f"[{line_start - start:5.1f}] {' '.join(x['word'] for x in line)}")
            line = []
        if not line:
            line_start = w["start"]
        line.append(w)
        if w["word"][-1:] in ".?!":
            lines.append(f"[{line_start - start:5.1f}] {' '.join(x['word'] for x in line)}")
            line = []
    if line:
        lines.append(f"[{line_start - start:5.1f}] {' '.join(x['word'] for x in line)}")
    return "\n".join(lines) or "(nothing said)"


def snap(cfg: dict, words: list[dict], start: float, end: float, bounds: tuple[float, float]) -> tuple[float, float]:
    """Move a cut onto word boundaries, finish a sentence that ends just after, and keep it within the clip lengths."""
    c = cfg["clips"]
    lo, hi = bounds
    inside = [w for w in words if w["end"] > start - 0.3 and w["start"] < end + 0.3]
    if inside:
        # The start lands on a word only when one is there: a word cut in half starts whole, and a word just after pulls
        # the cut onto it. Quiet gameplay before the first word stays in (2026-11-18: snapping to the first word cut the
        # lead-up and left only the reaction).
        first_word = inside[0]
        if first_word["start"] < start < first_word["end"] or first_word["start"] - start <= 1.0:
            start = first_word["start"] - c["lead_seconds"]
        last = inside[-1]
        first = inside[0]
        finished = last["word"][-1:] in ".?!"
        for w in words[words.index(last):]:  # finish the sentence if it ends soon
            if w["end"] - last["end"] > c["sentence_reach_seconds"]:
                break
            if w["word"][-1:] in ".?!":
                last, finished = w, True
                break
        if not finished:  # it runs on too long: end instead on the last sentence that did finish ("…my aim bro." not "…bro. Can")
            done = [w for w in inside if w["word"][-1:] in ".?!" and last["end"] - w["end"] <= c["sentence_reach_seconds"]
                    and w["end"] - first["start"] >= c["min_seconds"]]
            last = done[-1] if done else last
        end = last["end"] + c["tail_seconds"]
    start, end = max(start, lo), min(end, hi)
    if end - start < c["min_seconds"]:  # too short: grow the end by whole words, then the start
        later = [w for w in words if w["end"] > end and w["end"] <= start + c["min_seconds"] + 5]
        end = min(max([w["end"] + c["tail_seconds"] for w in later] + [start + c["min_seconds"]]), hi)
        start = max(min(start, end - c["min_seconds"]), lo)
    if end - start > c["max_seconds"]:  # too long: end at the last sentence (or word) that fits
        fits = [w for w in words if start < w["end"] <= start + c["max_seconds"] - c["tail_seconds"]]
        sentence = [w for w in fits if w["word"][-1:] in ".?!"]
        end = ((sentence or fits)[-1]["end"] + c["tail_seconds"]) if fits else start + c["max_seconds"]
    return round(start, 2), round(end, 2)


def frame(db: DB, source_id: int, t: float, width: int, nearest: bool = False) -> bytes | None:
    """A small JPEG of the stream at `t` seconds, from whichever piece (or kept window) holds that moment.
    With `nearest`, a moment whose video was deleted after clipping gives the closest picture still on disk instead."""
    footage = db.footage(source_id)
    piece = next((s for s in footage if s["start"] <= t < s["start"] + s["duration"]), None)
    if not piece and nearest and footage:
        piece = min(footage, key=lambda s: min(abs(t - s["start"]), abs(t - s["start"] - s["duration"])))
        t = min(max(t, piece["start"]), piece["start"] + piece["duration"] - 0.5)
    if not piece:
        return None
    at = t - piece["start"] + piece["offset"]
    shot = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.2f}", "-i", piece["path"], "-frames:v", "1", "-vf", f"scale={width}:-2,format=yuvj420p",  # JPEG wants full range; live pieces are limited
                           "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "5", "pipe:1"], capture_output=True).stdout
    return shot or None


def frames_for(cfg: dict, db: DB, source_id: int, moment: dict, window: tuple[float, float]) -> list[dict]:
    """Content blocks: a few frames spread around the peak, each labelled with its time in the excerpt."""
    j = cfg["judge"]
    before, after = j["frame_span"]
    n = j["frames"]
    times = [moment["peak"] + before + (after - before) * i / max(n - 1, 1) for i in range(n)]
    blocks = []
    for t in (min(max(t, window[0]), window[1] - 0.5) for t in times):
        shot = frame(db, source_id, t, j["frame_width"])
        if shot:
            blocks += [{"type": "text", "text": f"Frame at {t - window[0]:.1f} s:"},
                       {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(shot).decode()}}]
    return blocks


def reserve(cfg: dict, prompt: str, images: int = 0) -> float:
    """The most a call could cost: its prompt at a cautious 3 characters a token, its frames, and every output token used."""
    tokens = len(prompt) // 3 + images * cfg["judge"]["tokens_per_frame"]
    usage = type("U", (), {"input_tokens": tokens, "output_tokens": cfg["judge"]["max_tokens"]})()
    return usage_cost(cfg["judge"]["model"], usage)[0]


def run(cfg: dict, db: DB, source_id: int, client: anthropic.Anthropic | None = None, log=None) -> int:
    """Judge every moment not yet judged, a few per call. Stops before a call that could pass the monthly cap."""
    j, d, c = cfg["judge"], cfg["detect"], cfg["clips"]
    source = db.source(source_id)
    creator = db.one("SELECT * FROM creators WHERE id = ?", (source["creator_id"],)) or {"name": "the streamer"}
    words = transcribe.transcript(db, source_id)
    waiting = sorted(db.candidates(source_id, "found"), key=lambda x: x["peak"])
    game_rule = ("Not GTA (another game, just chatting, sponsor reads, waiting screens) is never a keep." if j["require_gta"] else
                 "This is a test run on a stream that may not be GTA: judge the moment on its own merits, whatever the game. "
                 "Just chatting, sponsor reads and waiting screens still aren't clips.")
    system = SYSTEM.format(channel=j["channel"], min_s=c["min_seconds"], max_s=c["max_seconds"], game_rule=game_rule, banner_rule=BANNER_RULE)
    client = client or anthropic.Anthropic()
    judged = 0
    for batch in (waiting[i:i + j["per_call"]] for i in range(0, len(waiting), j["per_call"])):
        windows = {m["id"]: (max(m["peak"] - d["context_before"], 0), min(m["peak"] + d["context_after"], db.length(source_id))) for m in batch}
        content = [{"type": "text", "text": f"Streamer: {creator['name']}. Stream title: {source['title']}"}]
        for m in batch:
            content.append({"type": "text", "text": f"## Moment {m['id']}\nPeak at {m['peak'] - windows[m['id']][0]:.1f} s into this excerpt. "
                            f"Signals at the peak: {', '.join(f'{k} {v}' for k, v in json.loads(m['signals']).items()) or 'none'}.\n"
                            + excerpt(words, *windows[m["id"]])})
            content += frames_for(cfg, db, source_id, m, windows[m["id"]])
        prompt = "\n\n".join(b["text"] for b in content if b["type"] == "text")
        worst = reserve(cfg, system + prompt, sum(b["type"] == "image" for b in content))
        spent = db.spent_this_month()
        if spent + worst > cfg["budget"]["monthly_usd"]:
            db.set_setting("capped_month", now()[:7])  # nothing more is judged this month: prune stops waiting on unjudged moments
            raise BudgetExceeded(f"Judging the next {len(batch)} moments could cost up to ${worst:.2f}; this month's spend is ${spent:.2f} "
                                 f"of the ${cfg['budget']['monthly_usd']:.2f} cap. Not starting it.")
        response = client.messages.create(model=j["model"], max_tokens=j["max_tokens"], system=system, messages=[{"role": "user", "content": content}],
                                          output_config={"effort": j["effort"], "format": {"type": "json_schema", "schema": api_schema(SCHEMA)}})
        cost = usage_cost(response.model, response.usage)[0]
        db.add_spend("judge", source_id, response.model, response.usage.input_tokens, response.usage.output_tokens, cost)
        text = answer_text(response)
        try:
            answer = json.loads(text)
            problem = _schema_problem(SCHEMA, answer)
        except json.JSONDecodeError:
            answer, problem = None, "not valid JSON"
        if response.stop_reason != "end_turn":  # declined, cut off, or never fit the format: don't trust what came back
            problem = f"stopped early: {response.stop_reason}"
        if problem:
            raw = cfg["paths"]["media"] / "sources" / f"{source_id:05}" / "raw" / f"judge-{now().replace(':', '-')}.txt"
            raw.parent.mkdir(parents=True, exist_ok=True)
            raw.write_text(text)
            for m in batch:
                db.set_candidate(m["id"], status="error", reason=f"Claude's answer didn't fit ({problem}); saved to {raw}")
            log and log.error("Judging failed for %d moments (%s). Raw answer: %s", len(batch), problem, raw)
            continue
        verdicts = {v["id"]: v for v in answer["moments"]}
        for m in batch:
            v = verdicts.get(m["id"])
            if not v:
                db.set_candidate(m["id"], status="error", reason="Claude left this moment out.")
                continue
            lo, hi = windows[m["id"]]
            # At least lead_in_seconds of what happened before the reaction peak, so a viewer sees the gameplay, not just the face.
            cut_start = min(lo + v["start"], m["peak"] - c["lead_in_seconds"])
            start, end = snap(cfg, words, max(cut_start, lo), lo + v["end"], (lo, hi))
            craft = (v["hook"] + v["standalone"] + v["payoff"]) / 3
            # One-of-a-kind moments and the kinds the owner wants rank higher; ordinary ones aren't marked down (2026-11-24).
            bonus = j["unique_bonus"] * max(0, v["unique"] - 5) + (j["kind_bonus"] if v["moment"] in j["favoured_kinds"] else 0)
            claude = min(craft + bonus, 10)
            signal = min(m["signal"] / (d["z_cap"] * sum(d["weights"].values()) / 4), 1) * 10  # the signals' score on Claude's 0-10 scale
            tags = [t if t.startswith("#") else f"#{t}" for t in (x.replace(" ", "") for x in v["hashtags"])]
            score = round(j["claude_weight"] * claude + j["signal_weight"] * signal, 2)
            # A clip only when it scores at least pick_score (the owner's call, 2026-11-18), and never when it isn't GTA
            # while require_gta is on.
            picked = score >= j["pick_score"] and (v["gta"] or not j["require_gta"])
            db.set_candidate(m["id"], status="judged" if picked else "dropped", start=start, end=end, moment=v["moment"],
                             scores=json.dumps({k: v[k] for k in ("unique", "hook", "standalone", "payoff")}),
                             score=score,
                             title=v["title"].strip(), banner=(v.get("banner") or "").strip(), caption=v["caption"].strip(), hashtags=json.dumps(tags), reason=v["reason"].strip(), judged_at=now())
            judged += 1
        log and log.info("Judged %d moments for $%.4f (%s).", len(batch), cost, response.model)
    export(cfg, db, source_id)
    return judged


def banners(cfg: dict, db: DB, candidate_ids: list[int], client: anthropic.Anthropic | None = None, log=None) -> int:
    """Write the attention line for moments judged before banners existed (2026-11-18), from each clip's own words. Text only, cheap."""
    j = cfg["judge"]
    client = client or anthropic.Anthropic()
    system = (f"You write the on-screen banner for clips on {j['channel']}, a YouTube Shorts and TikTok channel of GTA 6 stream highlights. "
              "For each clip you get the streamer, its title, what happens, and its transcript. Return for each, by id:\n" + BANNER_RULE)
    done = 0
    todo = [db.one("SELECT * FROM candidates WHERE id = ?", (i,)) for i in candidate_ids]
    for batch in (todo[i:i + 15] for i in range(0, len(todo), 15)):
        parts = []
        for m in batch:
            source = db.source(m["source_id"])
            creator = db.one("SELECT name FROM creators WHERE id = ?", (source["creator_id"],)) or {"name": "the streamer"}
            words = [w for w in transcribe.transcript(db, m["source_id"]) if m["start"] - 0.05 <= w["start"] < m["end"]]
            parts.append(f"## Clip {m['id']}\nStreamer: {creator['name']}\nTitle: {m['title']}\nWhat happens: {m['reason']} {m['caption'] or ''}\n"
                         f"Transcript: {' '.join(w['word'] for w in words)[:2500]}")
        prompt = "\n\n".join(parts)
        usage = type("U", (), {"input_tokens": len(system + prompt) // 3, "output_tokens": cfg["judge"]["max_tokens"]})()
        worst, spent = usage_cost(j["model"], usage)[0], db.spent_this_month()
        if spent + worst > cfg["budget"]["monthly_usd"]:
            raise BudgetExceeded(f"Writing {len(batch)} banners could cost up to ${worst:.2f}; this month's spend is ${spent:.2f}. Not starting it.")
        response = client.messages.create(model=j["model"], max_tokens=j["max_tokens"], system=system, messages=[{"role": "user", "content": prompt}],
                                          output_config={"effort": j["effort"], "format": {"type": "json_schema", "schema": api_schema(BANNERS_SCHEMA)}})
        cost = usage_cost(response.model, response.usage)[0]
        db.add_spend("banners", None, response.model, response.usage.input_tokens, response.usage.output_tokens, cost)
        ids = {m["id"] for m in batch}
        text = answer_text(response)
        if response.stop_reason != "end_turn" or not text:
            raise ValueError(f"Claude returned no banners ({response.stop_reason}); ${cost:.4f} was spent. Not retrying on its own.")
        for b in json.loads(text)["banners"]:
            if b["id"] in ids and b["banner"].strip():
                db.set_candidate(b["id"], banner=b["banner"].strip())
                done += 1
        log and log.info("Wrote %d banners for $%.4f.", len(batch), cost)
    return done


def export(cfg: dict, db: DB, source_id: int) -> Path:
    """The ranked list as JSON, to check by eye: kept clips first, each with a link back to that second of the VOD."""
    source = db.source(source_id)
    rows = []
    for m in db.candidates(source_id):
        at = int((source["window_start"] or 0) + (m["start"] if m["start"] is not None else m["peak"]))
        base = source["url"].split("?")[0] if source["platform"] == "twitch" else re.sub(r"[&?]t=[^&]*", "", source["url"])
        link = f"{base}?t={at // 3600}h{at // 60 % 60}m{at % 60}s" if source["platform"] == "twitch" else \
            (f"{base}&t={at}s" if source["platform"] == "youtube" else None)
        rows.append({"id": m["id"], "status": m["status"], "score": m["score"], "title": m["title"], "moment": m["moment"],
                     "start": m["start"], "end": m["end"], "length": round(m["end"] - m["start"], 1) if m["end"] else None,
                     "peak": m["peak"], "signal": m["signal"], "signals": json.loads(m["signals"]), "scores": json.loads(m["scores"] or "null"),
                     "caption": m["caption"], "hashtags": json.loads(m["hashtags"] or "[]"), "reason": m["reason"], "watch": link})
    rows.sort(key=lambda r: (r["status"] != "judged", -(r["score"] or 0), -r["signal"]))
    path = cfg["paths"]["media"] / "sources" / f"{source_id:05}" / "candidates.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False))
    return path
