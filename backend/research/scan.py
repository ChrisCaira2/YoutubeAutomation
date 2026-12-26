"""What is working on YouTube right now, from free reads, after github.com/tubelabhq/youtube-research-skills (MIT).

The rules carried over from those skills:
- Rank by ratio (a video's views against its own channel's normal), never raw views: a big channel's ordinary video proves nothing.
- At most two winners per channel, so one channel can't make a pattern on its own.
- Every finding keeps its proof: channel, title word for word, views, ratio, link. Nothing is invented.
- Hooks are quoted word for word from captions; no captions, no hook.
- Comments: likes are votes; a theme needs several videos; spam and the creator's own replies are dropped.
Claude only sees the short summary from `notes()`, inside steps the studios already pay for; the scan itself is free.
"""
import re
from collections import Counter
from datetime import date

from . import youtube

ASK = re.compile(r"\?|\b(part 2|do a video|make a video|please do|should have|why|how come|what about)\b", re.I)
NOISE = re.compile(r"\b(who'?s|who is|anyone|anybody|who else)\b.{0,20}\b(here|watching|listening|still)\b", re.I)  # "who's here in 2026?"
SPAM = re.compile(r"https?://|www\.|telegram|whatsapp|crypto|\bdm me\b", re.I)


MIN_NORMAL = 2000  # a channel whose videos normally get fewer views is a hobby or re-upload channel: its ratios mean nothing
MIN_SECONDS = 360  # long-form winners only; shorter "long" videos are mostly movie and broadcast clips


def _with_ratio(videos: list[dict], shorts: bool) -> list[dict]:
    out = []
    for v in videos:
        if not v.get("views") or not v.get("channel_url"):
            continue
        try:
            normal = youtube.baseline(v["channel_url"], shorts)
        except Exception:
            continue
        if normal and normal >= (MIN_NORMAL if not shorts else MIN_NORMAL / 2):
            out.append({**v, "normal": round(normal), "ratio": round(v["views"] / normal, 1)})
    return out


def _pick(videos: list[dict], top: int, min_ratio: float, per_channel: int = 2) -> list[dict]:
    seen, kept, taken = Counter(), [], set()
    for v in sorted(videos, key=lambda v: -v["ratio"]):
        if v["ratio"] < min_ratio or seen[v["channel_url"]] >= per_channel or v["id"] in taken:
            continue
        seen[v["channel_url"]] += 1
        taken.add(v["id"])
        kept.append(v)
    return kept[:top]


def outliers(queries: list[str], window: str = "month", top: int = 8, min_ratio: float = 1.5, hooks: int = 4, log=print) -> list[dict]:
    """Long-form videos found by these searches that beat their own channel's normal, best ratio first."""
    found = {}
    for q in queries:
        try:
            for v in youtube.search(q, window):
                if not v["short"] and (v.get("seconds") or 0) >= MIN_SECONDS:
                    found.setdefault(v["id"], v)
        except Exception as exc:
            log and log(f"search {q!r} failed: {exc}")
    winners = _pick(_with_ratio(list(found.values()), shorts=False), top, min_ratio)
    return _enrich(winners, hooks)


def short_outliers(queries: list[str], window: str = "month", channels: int = 8, top: int = 10, min_ratio: float = 2.0, must: list[str] | None = None,
                   log=print) -> list[dict]:
    """Shorts that beat their channel's normal Short. YouTube's search hardly lists Shorts, so the channels come from
    the searches and their Shorts tabs are read (free, about a second a Short, then cached for a week)."""
    counted = Counter()
    for q in queries:
        try:
            for v in youtube.search(q, window):
                if v.get("channel_url"):
                    counted[v["channel_url"]] += 1
        except Exception as exc:
            log and log(f"search {q!r} failed: {exc}")
    pool = []
    for url, _ in counted.most_common(channels):
        try:
            shorts = youtube.channel_videos(url, shorts=True, limit=20)
        except Exception as exc:
            log and log(f"Shorts of {url} unreadable: {exc}")
            continue
        normal = youtube.baseline(url, shorts=True)
        if normal and normal >= MIN_NORMAL / 2:
            pool += [{**s, "channel_url": url, "normal": round(normal), "ratio": round(s["views"] / normal, 1)} for s in shorts if s.get("views")]
    if must:  # clip channels post every game: keep the Shorts about this one (by title)
        pool = [s for s in pool if any(m.lower() in s["title"].lower() for m in must)]
    return _enrich(_pick(pool, top, min_ratio), hooks=0)


SMALL_WORDS = set("a an and are be did do does for had has have how if in is it never no not of on or the they to was we were what when who why would "
                  "you your humans human people happen happens happened actually really".split())


def _key_words(title: str) -> set[str]:
    """The words that say what a title is about, loosely cut to their stem: "needed" and "needs" both become "need"."""
    return {re.sub(r"(ing|ed|s)$", "", w) for w in re.findall(r"[a-z0-9]+", title.lower().replace("'", "")) if w not in SMALL_WORDS and len(w) > 2}


def already_made(title: str, top: int = 5, log=print) -> list[dict]:
    """The most-watched videos on this same idea, however they did against their channel's normal. `outliers` drops ordinary
    performers, which once let a brief claim nobody had made a video that had 399,000 views."""
    words = _key_words(title)
    if not words:
        return []
    try:
        found = youtube.search(title, "any")
    except Exception as exc:
        log and log(f"search {title!r} failed: {exc}")
        return []
    need = min(2, len(words))
    same = {v["id"]: v for v in found if v.get("views") and not v["short"] and len(words & _key_words(v["title"])) >= need}
    return _enrich(sorted(same.values(), key=lambda v: -v["views"])[:top], hooks=3)


SMALL_VIEWS = 1000
CROWDED = 8  # this many near copies that got nowhere means the title is used up


def crowding(title: str, log=print) -> dict | None:
    """How many videos already carry nearly this title, and how many of them got nowhere. None if YouTube couldn't be read.
    "What if humans never needed sleep?" had at least 25, nearly all under 1,000 views (2026-12-24)."""
    words = _key_words(title)
    if not words:
        return None
    try:
        found = youtube.search(title, "any")
    except Exception as exc:
        log and log(f"search {title!r} failed: {exc}")
        return None
    twins = []
    for v in {v["id"]: v for v in found}.values():
        theirs = _key_words(v.get("title") or "")
        # A copy says everything our title says. "Your boss lived for 1,000 years" is a new angle on "humans lived for 1,000 years", not a copy.
        if v.get("views") is not None and words <= theirs and len(words & theirs) / len(words | theirs) >= 0.6:
            twins.append(v)
    small = sum(v["views"] < SMALL_VIEWS for v in twins)
    return {"title": title, "copies": len(twins), "small": small, "crowded": small >= CROWDED and small >= 0.6 * len(twins)}


def crowd_note(c: dict | None) -> str:
    if not c or not c["crowded"]:
        return ""
    return f"CROWDED TITLE: \"{c['title']}\" already has {c['copies']} near copies and {c['small']} of them got under {SMALL_VIEWS:,} views. Don't use it or a close wording; find a fresh angle on the idea."


def _enrich(winners: list[dict], hooks: int) -> list[dict]:
    for n, v in enumerate(winners):
        try:
            d = youtube.details(v["id"])
            v.update(date=d["date"], likes=d["likes"], comments=d["comments"], subscribers=d["subscribers"], channel=v.get("channel") or d["channel"],
                     thumbnail=d["thumbnail"])
            v["hook"] = youtube.hook(v["id"]) if n < hooks else None
        except Exception:
            v.setdefault("hook", None)
    return winners


def questions(videos: list[dict], per_video: int = 100, top: int = 10) -> list[dict]:
    """What viewers ask for and argue about under these videos, by likes. Word for word."""
    asks = []
    for v in videos:
        try:
            for c in youtube.comments(v["id"], per_video):
                text = c["text"].strip()
                if 12 <= len(text) <= 300 and ASK.search(text) and not SPAM.search(text) and not NOISE.search(text):
                    asks.append({"text": text, "likes": c["likes"], "video": v["title"], "url": v["url"]})
        except Exception:
            continue
    return sorted(asks, key=lambda a: -a["likes"])[:top]


def scan(topic_queries: list[str], niche_queries: list[str], comments_from: int = 3, log=print) -> dict:
    """The research a brief needs: outliers on this exact topic (any date: these stories are evergreen), what is breaking
    out in the niche this month, and what viewers ask under the winners."""
    topic = outliers(topic_queries, window="any", top=6, hooks=3, log=log)
    niche = outliers(niche_queries, window="month", top=6, hooks=2, log=log)
    made = already_made(topic_queries[0], log=log) if topic_queries else []
    asks = questions((topic + made + niche)[:comments_from])
    return {"date": date.today().isoformat(), "topic_queries": topic_queries, "niche_queries": niche_queries,
            "topic": topic, "made": made, "crowd": crowding(topic_queries[0], log=log) if topic_queries else None, "niche": niche, "questions": asks}


def _line(v: dict) -> str:
    when = f", {v['date'][:4]}-{v['date'][4:6]}" if v.get("date") else ""
    return f"\"{v['title']}\" by {v.get('channel') or '?'}: {v['views']:,} views, {v['ratio']}x that channel's normal ({v['normal']:,}){when}. {v['url']}"


def notes(found: dict) -> str:
    """The scan as a short block for a prompt: a few hundred tokens."""
    crowd = crowd_note((found or {}).get("crowd"))
    if not found or not (found.get("topic") or found.get("niche") or found.get("made")):
        return (crowd + "\n" if crowd else "") + "Not available this time (the free YouTube read found nothing or failed). Don't guess at what is working."
    parts = [crowd] if crowd else []
    if found.get("topic"):
        parts.append("Videos on this topic that beat their own channel's normal views (ratio = views against that channel's median):")
        parts += [f"- {_line(v)}" + (f"\n  Opening, word for word: \"{v['hook'][:400]}\"" if v.get("hook") else "") for v in found["topic"]]
    if found.get("made"):
        parts.append("Videos already made on this same idea, most watched first. Say how ours differs, and never claim nobody has covered it:")
        parts += [f"- \"{v['title']}\" by {v.get('channel') or '?'}: {v['views']:,} views. {v['url']}" + (f"\n  Opening, word for word: \"{v['hook'][:300]}\"" if v.get("hook") else "")
                  for v in found["made"]]
    elif "made" in found:
        parts.append("Our search found no other video on this same idea. That isn't proof there is none, so don't claim it.")
    if found.get("niche"):
        parts.append("Breaking out in the wider niche this month:")
        parts += [f"- {_line(v)}" + (f"\n  Opening, word for word: \"{v['hook'][:300]}\"" if v.get("hook") else "") for v in found["niche"]]
    if found.get("questions"):
        parts.append("What viewers ask under those videos (likes are votes):")
        parts += [f"- \"{q['text'][:200]}\" ({q['likes']} likes, under \"{q['video']}\")" for q in found["questions"][:6]]
    return "\n".join(parts)


def report(found: dict, title: str) -> str:
    """A readable markdown report of a scan, for the owner (the CLI and the hub)."""
    out = [f"# What's working: {title} · {found['date']}", ""]
    for key, head in (("topic", "On this topic (any date)"), ("niche", "Breaking out this month"), ("shorts", "Shorts beating their channel")):
        if found.get(key):
            out += [f"## {head}", "", "| Ratio | Views | Channel | Title |", "|---:|---:|---|---|"]
            out += [f"| {v['ratio']}x | {v['views']:,} | {v.get('channel') or ''} | [{v['title']}]({v['url']}) |" for v in found[key]]
            hooks = [v for v in found[key] if v.get("hook")]
            if hooks:
                out += ["", "**Openings, word for word:**", ""] + [f"- *{v['title']}*: \"{v['hook'][:300]}\"" for v in hooks]
            out.append("")
    if found.get("made"):
        out += ["## Already made on this idea", ""] + [f"- [{v['title']}]({v['url']}) by {v.get('channel') or '?'}, {v['views']:,} views" for v in found["made"]] + [""]
    if found.get("questions"):
        out += ["## What viewers ask", ""] + [f"- \"{q['text'][:220]}\" · {q['likes']} likes · [{q['video']}]({q['url']})" for q in found["questions"]]
    if len(out) <= 2:
        out.append("Nothing found that beat its channel's normal.")
    return "\n".join(out) + "\n"
