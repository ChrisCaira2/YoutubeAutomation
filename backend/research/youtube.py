"""Free reads of public YouTube data through yt-dlp: search, a channel's videos and Shorts, captions and comments.

This replaces the paid TubeLab data behind github.com/tubelabhq/youtube-research-skills (MIT), which the owner chose
not to pay for on 2026-12-15. Nothing here costs money or needs a login. What it can't do: TubeLab's search across
all channels with filters (we search YouTube like a viewer does), and revenue, RPM or sponsor numbers.

Results are cached on disk so a repeat look is instant and YouTube isn't asked twice.
"""
import hashlib
import json
import re
import statistics
import time
from pathlib import Path
from urllib.parse import quote_plus

CACHE = Path(__file__).resolve().parents[2] / "data" / "research-cache"
DAY = 86400
# YouTube's own search filters (the sp= value in a results link): upload date within a window.
WINDOWS = {"week": "EgIIAw%253D%253D", "month": "EgIIBA%253D%253D", "year": "EgIIBQ%253D%253D", "any": None}


def _cached(key: str, max_age: float, fetch):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{hashlib.sha1(key.encode()).hexdigest()[:16]}.json"
    if path.exists() and time.time() - path.stat().st_mtime < max_age:
        return json.loads(path.read_text())
    data = fetch()
    path.write_text(json.dumps(data))
    return data


def _ydl(extra: dict | None = None):
    import yt_dlp

    return yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": False, **(extra or {})})


def _video(e: dict) -> dict:
    url = e.get("url") or e.get("webpage_url") or f"https://www.youtube.com/watch?v={e['id']}"
    return {"id": e["id"], "title": e.get("title") or "", "url": url, "views": e.get("view_count"), "seconds": e.get("duration"),
            "short": "/shorts/" in url,
            "channel": e.get("channel") or e.get("uploader"), "channel_id": e.get("channel_id"),
            "channel_url": e.get("channel_url") or (f"https://www.youtube.com/channel/{e['channel_id']}" if e.get("channel_id") else None)}


def search(query: str, window: str = "any", limit: int = 30) -> list[dict]:
    """Videos as YouTube's own search ranks them, optionally only those uploaded this week, month or year."""
    sp = WINDOWS[window]
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}" + (f"&sp={sp}" if sp else "")

    def fetch():
        with _ydl({"extract_flat": "in_playlist", "playlistend": limit}) as y:
            info = y.extract_info(url, download=False)
        return [_video(e) for e in info.get("entries") or [] if e.get("id") and e.get("ie_key", "Youtube") == "Youtube"]

    return _cached(f"search|{query}|{window}|{limit}", DAY, fetch)


def details(video_id: str) -> dict:
    """One video in full: views, likes, upload date, description and the caption link. Free; about a second."""
    def fetch():
        with _ydl() as y:
            i = y.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
        captions = (i.get("subtitles") or {}).get("en") or (i.get("automatic_captions") or {}).get("en") or []
        return {"id": i["id"], "title": i.get("title"), "url": i.get("webpage_url"), "views": i.get("view_count"), "likes": i.get("like_count"),
                "comments": i.get("comment_count"), "date": i.get("upload_date"), "seconds": i.get("duration"), "channel": i.get("channel"),
                "channel_id": i.get("channel_id"), "subscribers": i.get("channel_follower_count"), "thumbnail": f"https://i.ytimg.com/vi/{i['id']}/mqdefault.jpg",
                "captions": next((c["url"] for c in captions if c.get("ext") == "json3"), None)}

    return _cached(f"details|{video_id}", 3 * DAY, fetch)


def channel_videos(channel_url: str, shorts: bool = False, limit: int = 30) -> list[dict]:
    """A channel's latest videos (or Shorts), newest first, with views. A week's cache: a channel's normal doesn't move fast."""
    def fetch():
        with _ydl({"extract_flat": "in_playlist", "playlistend": limit}) as y:
            info = y.extract_info(channel_url.rstrip("/") + ("/shorts" if shorts else "/videos"), download=False)
        videos = [_video(e) for e in info.get("entries") or [] if e.get("id")]
        for v in videos:  # the Shorts tab doesn't list views, so each Short is read on its own (free, about a second each)
            if v["views"] is None:
                try:
                    v["views"] = details(v["id"])["views"]
                except Exception:
                    pass
        return videos

    return _cached(f"channel|{channel_url}|{shorts}|{limit}", 7 * DAY, fetch)


class Refused(Exception):
    """YouTube says we have asked too often. Stop asking for a while."""


def captions(video_id: str) -> list[tuple[float, str]]:
    """Everything said in a video, as (seconds, words). Caption links expire within hours, so this always asks for a fresh one."""
    def fetch():
        import urllib.error
        import urllib.request

        time.sleep(1.5)  # captions are what YouTube limits first
        with _ydl() as y:
            i = y.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
        tracks = (i.get("subtitles") or {}).get("en") or (i.get("automatic_captions") or {}).get("en") or []
        url = next((c["url"] for c in tracks if c.get("ext") == "json3"), None)
        if not url:
            return []
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                events = json.loads(r.read()).get("events") or []
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise Refused("YouTube is limiting caption reads") from exc
            raise
        lines = [((e.get("tStartMs") or 0) / 1000, re.sub(r"\s+", " ", re.sub(r"\[\w+\]|>>", " ", "".join(s.get("utf8", "") for s in e.get("segs") or []))).strip()) for e in events]
        return [(at, text) for at, text in lines if text]

    return [(at, text) for at, text in _cached(f"captions|{video_id}", 30 * DAY, fetch)]


def hook(video_id: str, seconds: float = 30) -> str | None:
    """The first half-minute of what's said, word for word, from YouTube's captions. None when a video has none."""
    return " ".join(text for at, text in captions(video_id) if at < seconds) or None


def comments(video_id: str, limit: int = 100) -> list[dict]:
    """The top comments (YouTube's own 'Top' order), with likes. The creator's own replies are left out."""
    def fetch():
        with _ydl({"getcomments": True, "extractor_args": {"youtube": {"max_comments": [str(limit), "all", "0"], "comment_sort": ["top"]}}}) as y:
            i = y.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
        return [{"text": c.get("text") or "", "likes": c.get("like_count") or 0} for c in i.get("comments") or []
                if not c.get("author_is_uploader") and c.get("parent") in (None, "root")]

    return _cached(f"comments|{video_id}|{limit}", 3 * DAY, fetch)


def baseline(channel_url: str, shorts: bool = False) -> float | None:
    """What a normal video on this channel gets: the median views of its latest ones."""
    views = [v["views"] for v in channel_videos(channel_url, shorts) if v.get("views")]
    return statistics.median(views) if len(views) >= 5 else None
