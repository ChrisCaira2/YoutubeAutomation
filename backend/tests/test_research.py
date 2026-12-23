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
