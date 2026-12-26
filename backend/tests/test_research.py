"""The free YouTube research: ranked by ratio, two per channel, junk channels and spam left out. No network: YouTube is faked."""
from research import scan, youtube


def video(id, views, channel, seconds=600, title=None):
    return {"id": id, "title": title or f"video {id}", "url": f"https://www.youtube.com/watch?v={id}", "views": views, "seconds": seconds,
            "short": False, "channel": channel, "channel_url": f"https://www.youtube.com/channel/{channel}"}


def fake_youtube(monkeypatch, results, normals, comments=None):
    monkeypatch.setattr(youtube, "search", lambda q, window="any", limit=30: results)
    monkeypatch.setattr(youtube, "baseline", lambda url, shorts=False: normals.get(url.rsplit("/", 1)[-1]))
    monkeypatch.setattr(youtube, "details", lambda id: {"date": "20261201", "likes": 1, "comments": 1, "subscribers": 1, "channel": None, "thumbnail": ""})
    monkeypatch.setattr(youtube, "hook", lambda id: f"opening of {id}")
    monkeypatch.setattr(youtube, "comments", lambda id, n=100: (comments or {}).get(id, []))


def test_ranked_by_ratio_not_views_and_two_per_channel(monkeypatch):
    results = [video("big", 1_000_000, "huge"), video("a1", 60_000, "small"), video("a2", 50_000, "small"), video("a3", 40_000, "small"),
               video("b1", 30_000, "mid")]
    fake_youtube(monkeypatch, results, {"huge": 900_000, "small": 5_000, "mid": 3_000})
    found = scan.outliers(["q"], top=10)
    assert [v["id"] for v in found] == ["a1", "a2", "b1"]  # 12x, 10x, 10x; the big channel's normal video (1.1x) and a third from "small" are out
    assert found[0]["ratio"] == 12.0 and found[0]["hook"] == "opening of a1"


def test_tiny_channels_and_short_clips_are_left_out(monkeypatch):
    results = [video("reupload", 900_000, "hobby"), video("clip", 500_000, "real", seconds=200), video("ok", 50_000, "real")]
    fake_youtube(monkeypatch, results, {"hobby": 40, "real": 10_000})
    assert [v["id"] for v in scan.outliers(["q"])] == ["ok"]


def test_questions_keep_real_asks_and_drop_spam_and_whos_here(monkeypatch):
    fake_youtube(monkeypatch, [], {}, {"v": [
        {"text": "What about the US goalkeeper? these highlights give him no credit", "likes": 194},
        {"text": "Who's here after USA finally won the gold?", "likes": 2000},
        {"text": "Want more views? Visit www.spam.example now?", "likes": 900},
        {"text": "Great video", "likes": 5000},
    ]})
    asks = scan.questions([video("v", 1, "c")])
    assert [a["likes"] for a in asks] == [194]


def test_notes_say_not_available_instead_of_guessing():
    assert "Not available" in scan.notes({})
    text = scan.notes({"topic": [{**video("x", 5000, "c", title="The Biggest Upset in NHL History"), "ratio": 4.5, "normal": 1111, "date": "20261130",
                                   "hook": "In 2019, the Tampa Bay Lightning won 62 games."}], "niche": [], "questions": []})
    assert "4.5x" in text and "The Biggest Upset in NHL History" in text and "62 games" in text


def test_short_outliers_keep_only_the_game_asked_for(monkeypatch):
    monkeypatch.setattr(youtube, "search", lambda q, window="any", limit=30: [video("s", 1, "clips")])
    shorts = [{**video(f"s{i}", v, "clips", 30, t), "short": True} for i, (v, t) in enumerate([(90_000, "Forza crash 😂"), (60_000, "GTA 6 Lucia moment"), (2_000, "GTA 6 meh")])]
    monkeypatch.setattr(youtube, "channel_videos", lambda url, shorts=False, limit=20: shorts_list)
    shorts_list = shorts
    monkeypatch.setattr(youtube, "baseline", lambda url, shorts=False: 5_000)
    monkeypatch.setattr(youtube, "details", lambda id: {"date": None, "likes": None, "comments": None, "subscribers": None, "channel": None, "thumbnail": ""})
    found = scan.short_outliers(["gta 6"], must=["gta"], log=None)
    assert [v["title"] for v in found] == ["GTA 6 Lucia moment"]


def test_existing_videos_on_the_same_idea_are_listed_even_when_ordinary_for_their_channel(monkeypatch):
    """The sleep video's brief said nobody had covered it, because What If's 399,000 views were normal for What If."""
    results = [video("twin", 399_000, "What If", seconds=387, title="What If We No Longer Needed Sleep?"),
               video("other", 9_000_000, "Big", title="Russian Sleep Experiment")]
    fake_youtube(monkeypatch, results, {"What If": 700_000, "Big": 9_000_000})
    found = scan.scan(["What if humans never needed sleep?"], [])
    assert found["topic"] == [] and [v["id"] for v in found["made"]] == ["twin"]
    text = scan.notes(found)
    assert "What If We No Longer Needed Sleep?" in text and "never claim nobody has covered it" in text


def test_scripts_are_modeled_on_proven_videos(monkeypatch):
    from research import templates
    from studio.agents.live import _against_templates, template_rules

    said = [(0, "It's day one. The streets are empty."), (12, "What happened here?")] + [(20 + i, "you walk past 3 houses") for i in range(200)]
    monkeypatch.setattr(youtube, "captions", lambda id: said if id != "mute" else [])
    videos = [video("mute", 900_000, "A"), video("small", 5_000, "B"), video("hit", 2_800_000, "C", title="If All Humans Vanished"), video("clip", 9_000_000, "D", seconds=150)]
    found = templates.choose([videos], min_seconds=300)
    assert [t["title"] for t in found] == ["If All Humans Vanished"]  # captions, enough views, long enough
    assert found[0]["question_at"] == 12
    text = template_rules(found, ["Timeline from X"])
    assert "It's day one" in text and "never their wording" in text and "Timeline from X" in text and template_rules([]) == ""
    late = {"beats": [{"narration": "word " * 100}, {"narration": "Would you stay awake?"}]}
    assert not _against_templates(late, found)["passed"]


def test_a_script_is_never_written_without_proven_templates(monkeypatch, tmp_path):
    import pytest

    from studio.agents import live

    monkeypatch.setattr(live, "RESEARCH_SCAN", True)
    monkeypatch.setattr(live, "ROOT", tmp_path)
    monkeypatch.setattr(live, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(live, "market_scan", lambda job: {"made": [video("hit", 900_000, "C")], "topic": [], "niche": []})
    monkeypatch.setattr(youtube, "captions", lambda id: [])
    with pytest.raises(RuntimeError, match="Nothing was spent"):
        live.script_templates({"id": 1, "title": "x"})
    monkeypatch.setattr(youtube, "captions", lambda id: [(i, "you walk past houses") for i in range(600)])
    first = live.script_templates({"id": 2, "title": "x"})
    monkeypatch.setattr(youtube, "captions", lambda id: [])
    assert live.script_templates({"id": 3, "title": "y"}) == first  # YouTube unreadable: the last good set


def test_a_refusal_stops_the_asking_and_the_library_fills_the_gap(monkeypatch, tmp_path):
    from research import templates

    asked = []

    def refuse(id):
        asked.append(id)
        raise youtube.Refused("429")

    path = tmp_path / "library.json"
    old = [{"url": u, "views": n} for u, n in (("a", 200_000), ("b", 3_000_000), ("c", 500_000))]
    templates.remember(path, old)
    monkeypatch.setattr(youtube, "captions", refuse)
    assert templates.choose([[video("x", 900_000, "A"), video("y", 900_000, "B")]]) == [] and asked == ["x"]
    assert [t["url"] for t in templates.remember(path, [{"url": "new", "views": 150_000}])] == ["new", "b", "c"]


def test_a_title_many_small_channels_used_is_called_crowded(monkeypatch):
    """The sleep video's first title had at least 25 near copies that got nowhere (2026-12-24)."""
    def videos(n, title, views): return [{"id": f"{title}{i}", "title": title, "views": views} for i in range(n)]
    found = videos(9, "What If Humans Never Needed Sleep?", 40) + videos(1, "What If We No Longer Needed Sleep?", 399_000) + videos(9, "Why cats purr", 5)
    monkeypatch.setattr(youtube, "search", lambda *a, **k: found)
    c = scan.crowding("What if humans never needed sleep?")
    assert (c["copies"], c["small"], c["crowded"]) == (10, 9, True)
    assert scan.notes({"crowd": c}).startswith("CROWDED TITLE")
    assert not scan.crowding("What If You Got 8 Extra Hours Every Day?")["crowded"]
    assert not scan.crowding("What if your boss never needed sleep?")["crowded"]  # a new angle isn't a copy
    def broken(*a, **k): raise OSError("offline")
    monkeypatch.setattr(youtube, "search", broken)
    assert scan.crowding("What if humans never needed sleep?", log=None) is None and scan.crowd_note(None) == ""
