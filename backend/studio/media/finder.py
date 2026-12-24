"""Finds real photos and film for a video on Wikimedia Commons, where each file carries its license.

Searching is free and downloads nothing. A file is only downloaded after the owner ticks it in the hub,
and only freely licensed files are ever offered: no "non-commercial" or "no derivatives" licenses.
"""
import html
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from ..config import MEDIA_DIR
from . import footage, photos

API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "AthleticsArchiveStudio/1.0 (local tool for one channel)"
FREE_LICENSE = re.compile(r"^(public domain|pd\b|cc0|cc[ -]by(-sa)?[ -]\d)", re.I)
SKIP_TITLE = re.compile(r"\b(logo|icon|flag|map|signature|autograph|card|seal|coat of arms|diagram)\b", re.I)
IMAGE_MIMES = {"image/jpeg", "image/png"}
VIDEO_MIMES = {"video/webm", "application/ogg", "video/ogg"}
MIN_IMAGE_WIDTH = 800
MAX_VIDEO_MB = 150
MAX_TERMS, PER_TERM = 14, 6
MAX_FILM_SECONDS = 12
RETRY_SECONDS = (2, 5)
FILE_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org"}
MESSY_CAPTION = re.compile(r"©|\bphotographer\b|\bcourtesy\b|\bflickr\b|\bcropped\b|\bphoto by\b|\d+mm|\bf/\d|\.(?:jpe?g|png)\b|\d:\d\d", re.I)
ABBREVIATION_ENDS = ("U.S", "N.Y", "Sept", "St", "Dr", "Mr", "Jr", "Sr")
BROADCAST = re.compile(r"youtube|\bmlb\b|major league baseball|\bespn\b|fox sports|\btbs\b|\bturner\b|\bnbc\b|\bcbs\b|\babc\b|bleacher report|highlights?\b", re.I)
NAME = re.compile(r"\b[A-Z][a-z]+(?:[ -](?:[A-Z][a-z]+|[A-Z]\.))+\b")
NOT_NAMES = {"New York", "Game", "Chapter", "October", "September", "April", "World", "Hall", "National", "American", "The", "But", "And", "When", "That", "This"}


def search_terms(title: str, script: dict | None, brief: dict | None) -> list[str]:
    """People and places the narrator actually names, most mentioned first. These decide where each picture goes, too."""
    text = " ".join(b["narration"] for b in (script or {}).get("beats", []))
    if not text:
        text = " ".join(f["claim"] for f in (brief or {}).get("facts", []))
    names = {}
    for name in NAME.findall(text):
        words = name.split()
        if name not in NOT_NAMES and not any(w in NOT_NAMES for w in words):
            names[name] = text.count(name) + text.count(words[-1])
    team = (brief or {}).get("look", {}).get("team")
    ranked = sorted(names, key=names.get, reverse=True)
    terms = list(dict.fromkeys(([team] if team else []) + ranked))
    terms = [t for t in terms if not any(t != other and t in other for other in terms)]  # "Red Sox" is covered by "Boston Red Sox"
    years = re.findall(r"\b(?:18|19|20)\d\d\b", text)
    if years and team:  # the moment itself comes first: pictures from that very year
        terms.insert(0, f"{' '.join(team.split()[-2:])} {max(set(years), key=years.count)}")
    return terms[:MAX_TERMS]


def _fetch(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def _plain(value: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", value or ""))).strip()


def _caption(title: str, description: str, term: str, year: str | None) -> str:
    """Words for the screen, plus the year so an older photo can't pass for the day itself. File pages are often messy, so only a clean sentence is used."""
    subject = _subject(term)
    first = re.split(r"(?<=[a-z]{3}[.!?])\s", description)[0].strip().rstrip(".") if description else ""
    clean = first[:1].isupper() and 3 <= len(first.split()) <= 12 and subject.split()[-1].lower() in first.lower() and not MESSY_CAPTION.search(first) and not first.endswith(ABBREVIATION_ENDS)
    text = first if clean else subject if subject.split()[-1].lower() in title.lower() else re.sub(r"\s*\(\d+\)", "", Path(title).stem).replace("_", " ")
    return f"{text} ({year})" if year and year not in text else text


def _subject(term: str) -> str:
    """The name in a search term: "Red Sox 2004" is about the Red Sox."""
    return re.sub(r"\s+(?:18|19|20)\d\d$", "", term)


def _candidate(page: dict, term: str) -> dict | None:
    info = (page.get("imageinfo") or [None])[0]
    if not info:
        return None
    meta = info.get("extmetadata", {})
    value = lambda key: _plain(meta.get(key, {}).get("value"))  # noqa: E731
    title = page["title"].removeprefix("File:")
    license_name = value("LicenseShortName")
    mime = info.get("mime", "")
    video = mime in VIDEO_MIMES
    if not FREE_LICENSE.match(license_name) or (mime not in IMAGE_MIMES and not video) or SKIP_TITLE.search(title):
        return None
    description = value("ImageDescription")
    if _subject(term).split()[-1].lower() not in f"{title} {description}".lower():
        return None
    # Copies of TV coverage can carry a free license tag they had no right to. Never broadcast footage: the owner's rule.
    if video and BROADCAST.search(" ".join([title, description, value("Artist"), value("Credit")])):
        return None
    if (video and info.get("size", 0) > MAX_VIDEO_MB * 1e6) or (not video and info.get("width", 0) < MIN_IMAGE_WIDTH):
        return None
    year = next(iter(re.findall(r"\b(?:18|19|20)\d\d\b", value("DateTimeOriginal"))), None)
    author = value("Artist") or "Unknown author"
    kind = "film" if video else "photo"
    author = author if len(author) <= 60 else author[:author.rfind(" ", 0, 60)]
    return {
        "id": str(page["pageid"]), "kind": kind, "title": title, "term": term, "year": year, "author": author, "license": license_name,
        "caption": _caption(title, description, term, year), "source_url": info.get("descriptionurl"),
        "thumb": re.sub(r"/1920px-", "/500px-", info.get("thumburl") or ""),  # the hub's picker lists dozens of these
        # Photos come at video size, not the original's full 30 MB.
        "download_url": info["url"] if video else (info.get("thumburl") or info["url"]),
        "width": info.get("width"), "height": info.get("height"), "size_mb": round(info.get("size", 0) / 1e6, 1), "duration": info.get("duration"),
    }


def _pages(url: str, fetch) -> dict | None:
    """Commons asks quick callers to slow down, so wait and try again. One bad search shouldn't lose the rest."""
    for wait in (0, *RETRY_SECONDS):
        time.sleep(wait)
        try:
            return (fetch(url).get("query") or {}).get("pages", {})
        except (urllib.error.URLError, TimeoutError, ValueError):
            continue
    return None


def search(terms: list[str], fetch=_fetch) -> list[dict]:
    found, failed = {}, 0
    for term in terms:
        for kind in ("bitmap", "video"):
            subject, words = _subject(term), term.removeprefix(_subject(term))
            query = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": PER_TERM * 2,
                                            "gsrsearch": f'"{subject}"{words} filetype:{kind}', "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920})
            pages = _pages(f"{API}?{query}", fetch)
            failed += pages is None
            pages = pages or {}
            kept = [c for c in (_candidate(p, term) for p in pages.values()) if c]
            for c in kept[:PER_TERM]:
                found.setdefault(c["id"], c)
    if failed and not found:
        raise ValueError("Wikimedia Commons isn't answering right now. Try this tab again in a minute.")
    moment = next((t.split()[-1] for t in terms if _subject(t) != t), None)
    return sorted(found.values(), key=lambda c: c["year"] != moment)  # stable, so names stay in the order they matter


def _cache(job_id: int) -> Path:
    return MEDIA_DIR / f"job-{job_id}" / "media-candidates.json"


def candidates(job_id: int, title: str, script: dict | None, brief: dict | None, refresh: bool = False, fetch=_fetch) -> dict:
    path = _cache(job_id)
    if refresh or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"terms": (terms := search_terms(title, script, brief)), "candidates": search(terms, fetch)}))
    data = json.loads(path.read_text())
    have = {p["source_url"] for p in _manifest(photos.PHOTO_DIR) + _manifest(footage.FILM_DIR)}
    for c in data["candidates"]:
        c["in_library"] = c["source_url"] in have
    return data


def _manifest(folder: Path) -> list[dict]:
    path = folder / "manifest.json"
    return json.loads(path.read_text()) if path.exists() else []


def topic_of(title: str) -> str:
    """Shorts are titled after their long video, so they can use the same pictures."""
    return re.sub(r"[^\w\s]", " ", title.split(":")[0].lower()).strip()


def _save(url: str, out: Path, opener=urllib.request.urlopen) -> None:
    if urlparse(url).netloc not in FILE_HOSTS:
        raise ValueError(f"not a Wikimedia file: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener(request, timeout=300) as response:
        out.write_bytes(response.read())


def _seconds(path: Path) -> float:
    done = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(done.stdout.strip())


def _entry(c: dict, file: str, title: str) -> dict:
    word = "Film" if c["kind"] == "film" else "Photo"
    return {"id": f"commons-{c['id']}", "file": file, "caption": c["caption"], "credit": f"{word}: {c['author']}, via Wikimedia Commons. {c['license']}.",
            "author": c["author"], "license": c["license"], "source_url": c["source_url"], "topics": [topic_of(title)],
            # The surname finds where it belongs in the narration: "Ortiz", or the "Red Sox" of a team picture.
            "match": [" ".join(_subject(c["term"]).split()[-2:]) if len(_subject(c["term"]).split()) > 2 or _subject(c["term"]) != c["term"] else c["term"].split()[-1]], "max_uses": 1}


def download(chosen: list[str], job_id: int, title: str, opener=urllib.request.urlopen) -> list[str]:
    """Only what was offered for this job, and only after the owner ticked it."""
    offered = {c["id"]: c for c in json.loads(_cache(job_id).read_text())["candidates"]} if _cache(job_id).exists() else {}
    added = []
    for wanted in chosen:
        c = offered.get(wanted)
        if not c:
            raise ValueError(f"that file wasn't offered for this video: {wanted}")
        folder = footage.FILM_DIR if c["kind"] == "film" else photos.PHOTO_DIR
        folder.mkdir(parents=True, exist_ok=True)
        entries = _manifest(folder)
        if any(e["source_url"] == c["source_url"] for e in entries):
            continue
        suffix = Path(urlparse(c["download_url"]).path).suffix.lower()
        file = f"commons-{c['id']}{suffix}"
        _save(c["download_url"], folder / file, opener)
        entry = _entry(c, file, title)
        if c["kind"] == "film":
            entry.update({"start": 0, "end": min(_seconds(folder / file), MAX_FILM_SECONDS)})
        (folder / "manifest.json").write_text(json.dumps(entries + [entry], indent=2, ensure_ascii=False))
        added.append(c["title"])
    return added
