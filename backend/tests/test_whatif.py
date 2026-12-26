"""What If, the channel that took the Archive's place on 2026-12-22. Run in its own process, since a studio's channel is fixed when it starts."""
import json
import os
import subprocess
import sys
import textwrap

import pytest
from PIL import Image

from studio.db import DB
from studio.media import cinema
from studio.topics import CRITERIA, clean_scores, total


def inside(code: str, workspace: str = "whatif", mode: str = "live") -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("STUDIO_DB", "STUDIO_MEDIA_DIR")}
    done = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True,
                          env={**env, "STUDIO_WORKSPACE": workspace, "STUDIO_MODE": mode, "ANTHROPIC_API_KEY": "test"})
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout


def test_it_is_a_faceless_channel_with_its_own_data():
    out = json.loads(inside("""
        import json
        from studio import config as c
        print(json.dumps([c.CHANNEL_NAME, c.VISUAL_STYLE, c.PROFESSOR_INTRO, str(c.DB_PATH), str(c.MEDIA_DIR), c.PITCH, all((c.STRATEGY_DIR / f).exists() for f in ("persona.md", "channel-strategy.md")), c.PLAYBOOK_FILE.exists()]))
    """))
    assert out[:3] == ["The Unknown Variable", "cinematic", False] and out[3].endswith("whatif-live.db") and out[4].endswith("media/whatif")
    assert "faceless" in out[5] and out[6] and out[7]


def test_its_prompts_carry_the_handoff_and_nothing_about_sports():
    out = inside("""
        import asyncio
        from studio.agents import live
        from studio.db import DB
        from studio.events import EventBus
        from studio import artifacts
        seen = []
        class Claude:
            def latest_raw(self, *a): return None
            async def structured(self, **k):
                seen.append(k["system"] + k["prompt"]); raise RuntimeError("stop")
        db = DB(":memory:"); bus = EventBus(db)
        db.run("INSERT INTO topics (id, series, title) VALUES (1, 'Earth', 'What if it never stopped raining?')")
        db.run("INSERT INTO jobs (id, topic_id, title, format, series, stage, created_at, updated_at) VALUES (1, 1, 'What if it never stopped raining?', 'long', 'Earth', 'idea', 'x', 'x')")
        brief = {"promise": "p", "angle": "a", "facts": []}
        script = {"format": "long", "beats": [{"id": "b01", "narration": "n", "on_screen_text": ""}]}
        artifacts.latest = lambda db, job, kind: {"brief": brief, "script": script}.get(kind) if want else None
        class R: task = "t"
        agent = live.LiveAgent("script", Claude(), lambda: {}, db, bus)
        job = db.get_job(1)
        for want, call in [(0, lambda: agent._brief(job, R)), (0, lambda: agent._script(job, R)), (1, lambda: agent.write_shorts(job)), (1, lambda: agent.write_topics({}))]:
            try: asyncio.run(call())
            except RuntimeError as e: assert str(e) == "stop", e
        print("\\n=====\\n".join(seen))
    """)
    brief, script, shorts, topics = out.split("\n=====\n")
    assert "6 to 8 minutes" in brief and "peer-reviewed" in brief
    assert "900 to 1,200 words" in script and "source_ref null" in script
    assert "never mention, tease or lead into another video" in script and "only tease a next episode" not in script
    assert "Write 2 YouTube Shorts" in shorts and "30 to 60 seconds" in shorts
    assert "Curiosity gap" in topics and "What if it never stopped raining?" in topics
    for word in ("Imhoff", "Professor Sportington", "athletes", "league records", "Olympic", "sports moment"):
        assert word not in out, word


def test_the_wilt_notes_stay_with_the_archive():
    code = "from studio.config import RECIPE; print('Imhoff' in RECIPE.get('shorts_notes', ''))"
    assert [inside(code, w).strip() for w in ("archive", "whatif", "slop")] == ["True", "False", "False"]


def test_topic_weights_follow_the_handoff():
    assert [w for _, _, w in CRITERIA] == [25, 20, 20, 15, 10, 5, 5] and sum(w for _, _, w in CRITERIA) == 100
    assert total(clean_scores({k: 10 for k, _, _ in CRITERIA})) == 100 and total(None) is None
    assert clean_scores({"curiosity": 14, "demand": -2})["curiosity"] == 10


def test_backlog_opens_with_the_pilot_and_every_topic_is_scored():
    rows = json.loads(inside("""
        import json
        from studio import config, topics
        from studio.db import DB
        db = DB(":memory:"); topics.sync_topics(db, config.TOPICS_FILE); print(json.dumps(topics.public(db)))
    """))
    assert rows[0]["title"] == "What if humans never needed sleep?" and len(rows) == 20
    assert all(isinstance(r["score"], int) for r in rows)


def test_an_older_database_gains_the_scores_column(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE topics (id INTEGER PRIMARY KEY, series TEXT NOT NULL, title TEXT NOT NULL, year INTEGER, visuals TEXT, short_spinoff TEXT, status TEXT NOT NULL DEFAULT 'backlog')")
    old.execute("INSERT INTO topics (id, series, title) VALUES (1, 's', 'kept')")
    old.commit()
    assert DB(str(path)).one("SELECT * FROM topics")["scores"] is None
    assert DB(str(path)).one("SELECT * FROM topics")["title"] == "kept"  # opening it twice is fine


@pytest.mark.parametrize("camera", cinema.CAMERAS)
@pytest.mark.parametrize("seconds,hinge", [(2.0, None), (6.0, None), (18.0, 8.0)])
@pytest.mark.parametrize("target", [(0.5, 0.48), (0.02, 0.05), (0.95, 0.9)])
def test_the_camera_glides_inside_the_picture_without_a_jolt(camera, seconds, hinge, target):
    points = cinema.path(camera, seconds, target, big=True, hinge=hinge)
    seen = [cinema.view(points, step / 30) for step in range(int(seconds * 30) + 15)]  # and on through the next dissolve
    for zoom, x, y in seen:
        half = 0.5 / zoom
        assert half - 1e-9 <= x <= 1 - half + 1e-9 and half - 1e-9 <= y <= 1 - half + 1e-9
    assert max(z for z, _, _ in seen[:int(seconds * 30)]) <= cinema.CLOSEST + 1e-6
    steps = [[b - a for a, b in zip(p, q)] for p, q in zip(seen, seen[1:])]
    for way in ([s[1] for s in steps], [s[2] for s in steps]):
        assert -min(0, sum(w for w in way if w < 0)) < 0.02 or sum(w for w in way if w > 0) < 0.02  # it never doubles back
    assert max(abs(s) for step in steps for s in step) < 0.005  # no jumps
    assert max(abs(b - a) for p, q in zip(steps, steps[1:]) for a, b in zip(p, q)) < 0.0012  # and no sudden change of speed


def shot_frame(picture, start, duration, say, close=False, focus="center", camera="push_in", **extra):
    return {"beat_id": "b", "mode": "shot", "motion": "animate", "start": start, "duration": duration,
            "spec": {"say": say, "picture": picture, "camera": camera, "close": close, "focus": focus, **extra}}


def test_one_picture_gets_one_unbroken_move_and_scenes_melt_together(monkeypatch):
    monkeypatch.setattr(cinema, "find_focus", lambda pictures: {"a": [(0.2, 0.4), (0.8, 0.4)]})
    made = cinema.choreograph([
        shot_frame("a", 0.0, 4.0, "The city sleeps"), shot_frame("a", 4.0, 5.0, "and one window glows", close=True, focus="right"),
        shot_frame("b", 9.0, 4.0, "Someone is awake"), shot_frame("c", 13.0, 4.0, "But nobody knows why")])
    first, second, third, fourth = [f["spec"]["plan"] for f in made]
    assert first["points"] == second["points"] and second["offset"] == 4.0 and "from" not in second  # no jump to a tighter crop
    assert cinema.view(first["points"], 9.0)[1] > 0.55  # it heads for the face on the side the storyboard named
    assert third["from"]["picture"] == "a" and third["from"]["over"] == cinema.DISSOLVE
    assert "from" not in fourth  # the story turns, so it cuts


def test_text_arrives_with_the_voice_and_a_figure_sits_on_its_own_side(monkeypatch):
    monkeypatch.setattr(cinema, "find_focus", lambda pictures: {})
    words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate("parents of small children at home get about 3.2 hours of it".split())]
    made = cinema.choreograph([shot_frame("a", 0.0, 8.0, "x", close=True, focus="right", caption="3.2 HOURS OF LEISURE")], words)
    text = made[0]["spec"]["plan"]["texts"][0]
    assert text["kind"] == "figure" and text["side"] == "right" and text["start"] == 3.8  # the number is said at 4.0
    late = cinema.choreograph([shot_frame("a", 0.0, 4.4, "x", caption="3.2 HOURS OF LEISURE")], words)[0]["spec"]["plan"]["texts"][0]
    assert late["end"] - late["start"] >= cinema.MIN_TEXT_SECONDS - 1e-6  # said at the very end, but still up long enough to read


def test_the_three_kinds_of_text():
    kinds = {"4 AM": "marker", "DAY 3": "marker", "THE FIRST NIGHT": "marker", "END OF YEAR ONE": "marker", "A GENERATION LATER": "marker",
             "8 EXTRA HOURS": "figure", "32% MORE ENERGY": "figure", "$1,200 A MONTH": "figure",
             "2 AM. IT'S WORK.": "line", "SLEEP IS A LIMIT": "line", "DARK AT 11": "line"}
    assert {k: cinema.kind_of(k) for k in kinds} == kinds
    assert [cinema.counted("4.5", s) for s in (0, 0.5, 1)] == ["0.0", "2.2", "4.5"] and cinema.counted("1,200", 0.9) == "1,080"


@pytest.mark.parametrize("size", [(960, 540), (540, 960)])
@pytest.mark.parametrize("text", ["A GENERATION LATER", "100,000 PEOPLE EVERY SINGLE DAY", "NOBODY EVER UNDERSTANDS EXTRAORDINARY INTERNATIONALIZATION"])
def test_text_is_never_cut_off(size, text):
    for side in ("left", "right"):
        layer = cinema.text_layer(text, cinema.kind_of(text), size, side, 60)
        solid = layer.crop((0, 0, *size)).convert("RGBA")
        cream = [(i % size[0], i // size[0]) for i, p in enumerate(solid.getdata()) if p[3] > 240 and p[0] > 240 and p[2] > 200]
        assert cream and min(x for x, _ in cream) > size[0] * 0.03 and max(x for x, _ in cream) < size[0] * 0.97 and max(y for _, y in cream) < size[1] * 0.97


def test_a_shot_moves_and_draws_in_both_shapes(tmp_path):
    path = tmp_path / "p.png"
    Image.effect_noise((1024, 576), 80).convert("RGB").save(path)
    spec = {"picture": str(path), "camera": "push_in", "seconds": 5.0, "caption": "8 EXTRA HOURS"}
    first, last = cinema.shot((960, 540), {**spec, "t": 0.0}), cinema.shot((960, 540), {**spec, "t": 1.0})
    assert first.size == (960, 540) and first.tobytes() != last.tobytes()
    assert cinema.shot((540, 960), spec).size == (540, 960)


def script_and_board(n=8, seconds=5.0):
    from studio.media import scene_writer  # noqa: F401
    beats = [{"id": f"b{i}", "narration": "The city keeps going all night long.", "on_screen_text": "", "visual_intent": "a city"} for i in range(n)]
    return {"format": "long", "beats": beats}, {"frames": [{"beat_id": b["id"], "duration": seconds, "spec": {"say": b["narration"]}} for b in beats]}


SCENE = "a tiny night city with warm lit windows and empty blue streets, one delivery cart crossing a bridge"


def shots(kinds, **extra):
    return [{"id": f"s{i:03}", "kind": k, "scene": SCENE if k == "picture" else "", "camera": "push_in", "focus": "left", "caption": "", **extra} for i, k in enumerate(kinds, 1)]


def test_recuts_reuse_the_picture_in_a_new_framing_and_never_run_on():
    from studio.media import scene_writer
    script, board = script_and_board(5)
    made, rejected = scene_writer.apply(script, {"facts": []}, board, shots(["picture", "recut", "recut", "recut", "picture"]))
    specs = [f["spec"] for f in made["frames"]]
    assert specs[1]["scene"] == specs[0]["scene"] and specs[1]["close"] and specs[1]["focus"] != specs[2]["focus"]
    assert all(f["mode"] == "shot" for f in made["frames"]) and not rejected


def test_a_bad_scene_is_never_drawn():
    from studio.media import scene_writer
    script, board = script_and_board(2)
    given = shots(["picture", "picture"])
    given[1]["scene"] = "a crowded arena hosting the Super Bowl with thousands of people cheering under lights"
    made, rejected = scene_writer.apply(script, {"facts": []}, board, given)
    assert len(rejected) == 1 and made["frames"][1]["spec"]["scene"] == SCENE


def test_a_blink_of_a_shot_keeps_the_camera_going():
    from studio.media import scene_writer
    script, board = script_and_board(2, seconds=0.8)
    made, _ = scene_writer.apply(script, {"facts": []}, board, shots(["picture", "picture"]))
    assert made["frames"][1]["motion"] == "hold" and made["frames"][1]["spec"]["scene"] == made["frames"][0]["spec"]["scene"]


def test_pictures_stay_inside_the_handoffs_allowance():
    from studio.media import scene_writer
    script, board = script_and_board(90)
    made, _ = scene_writer.apply(script, {"facts": []}, board, shots(["picture"] * 90))
    assert sum(not f["spec"]["close"] for f in made["frames"]) <= 48
    assert scene_writer.picture_target(85, "long") == 40


def test_storyboard_output_stays_inside_its_reserve():
    from studio.media import scene_writer, sketch_writer
    assert 25_000 * 20 / 1e6 <= scene_writer.RESERVE_USD and 24_000 * 20 / 1e6 <= sketch_writer.RESERVE_USD


def test_a_real_preview_renders_and_passes_video_checks(tmp_path):
    """Pictures already drawn, a fake voice: the whole cinematic render, start to finish."""
    out = inside(f"""
        import json, wave
        from pathlib import Path
        import numpy as np, soundfile as sf
        from PIL import Image
        from studio.media import produce, scene_writer, sketch, motion, voice, captions, qa
        folder = Path({str(tmp_path)!r})
        def speak(text, wav, name):
            n = int(24000 * len(text.split()) / 2.5); wav.parent.mkdir(parents=True, exist_ok=True)
            sf.write(wav, (np.sin(np.arange(n) / 9) * 0.3).astype("float32"), 24000)
        voice.speak = speak
        def transcribe(path, text):
            total = sf.info(path).duration; w = text.split(); step = total / len(w)
            return [{{"word": x, "start": i * step, "end": (i + 1) * step}} for i, x in enumerate(w)]
        captions.transcribe = transcribe
        beats = [{{"id": f"b{{i}}", "narration": "The city keeps going all night long because nobody ever has to stop. " * 1, "on_screen_text": "", "visual_intent": "a city", "est_seconds": 5.2}} for i in range(4)]
        script = {{"format": "short", "beats": beats}}
        board = scene_writer.plan(script, "What if?")
        given = [{{"id": f"s{{i:03}}", "kind": "picture" if i % 2 else "recut", "scene": f"a tiny night city number {{'x' * i}} with warm windows and empty streets", "camera": "pan_left", "focus": "left", "caption": ""}} for i in range(1, len(board["frames"]) + 1)]
        board, _ = scene_writer.apply(script, {{"facts": []}}, board, given)
        board = motion.plan(sketch.attach_pictures(board, folder, "short"))
        for i, job in enumerate(sketch.missing(board)):
            Path(job["out"]).parent.mkdir(exist_ok=True); Image.effect_noise((576, 1024), 20 + i).convert("RGB").save(job["out"])
        made = produce.render_video(script, board, folder)
        report = qa.review("short", Path(made["render"]["path"]), "preview", made["timeline"], made["words"], script, made["asset_manifest"])
        print(json.dumps([made["render"], report]))
    """)
    render, report = json.loads(out.strip().splitlines()[-1])
    assert (render["width"], render["height"]) == (540, 960)
    assert report["passed"], report["fixes"]


def test_competitor_winners_beat_their_own_channel(monkeypatch):
    from research import radar, youtube
    videos = {"big": [100, 100, 100, 100, 100, 350], "small": [10, 10, 10, 10, 10, 20]}
    name = lambda url: url.split("@")[1]  # noqa: E731
    monkeypatch.setattr(youtube, "channel_videos", lambda url, shorts=False, limit=30: [{"id": f"{name(url)}{i}", "title": "t", "url": "u", "views": v} for i, v in enumerate(videos[name(url)])])
    found = radar.scan({"Big": "big", "Small": "small", "Gone": "gone"})
    assert [(w["channel"], w["ratio"]) for w in found["winners"]] == [("Big", 3.5)]
    assert found["channels"][2]["error"]  # one unreadable channel never stops the rest


def test_the_hub_api_offers_scores_radar_and_every_channel(tmp_path):
    out = json.loads(inside(f"""
        import json
        from pathlib import Path
        from studio import config
        config.ROOT = Path({str(tmp_path)!r})
        from fastapi.testclient import TestClient
        from studio.api import create_app
        with TestClient(create_app(":memory:", run_loop=False)) as c:
            s = c.get("/api/state").json()
            print(json.dumps([s["features"], c.get("/api/radar").json(), len(c.get("/api/topics/criteria").json()), c.get("/api/wings").json()]))
    """))
    voices = [v["id"] for v in out[0].pop("voices")]
    assert voices[0] == "eleven_brian" and "am_michael" in voices
    assert out[0] == {"topic_scores": True, "radar": True, "shorts": 2} and out[1]["found"] is None and out[2] == 7
    here = next(w for w in out[3] if w["current"])
    assert here["id"] == "whatif" and here["online"] and here["waiting"] == 0


def test_new_topics_are_scored_by_code_and_a_script_check_leaves_the_decision_to_the_owner():
    out = json.loads(inside("""
        import asyncio, json
        from studio import api, artifacts
        from studio.agents.base import Outcome
        class Claude:
            async def structured(self, **k):
                class R: data = {"topics": [{"title": "What if clouds were solid?", "series": "Earth", "visuals": "v", "scores": {c: 9 for c in ("curiosity","demand","thumbnail","escalation","originality","research","production")}}]}
                return R
        sr = api.build(":memory:", mode="live", claude=Claude())
        async def go():
            sr.new_topics({}); await sr.inflight[0]
            job = sr.create_job(1, "long"); sr.db.update_job(job["id"], stage="scripted")
            report = {"gate": "script", "passed": False, "checks": [{"name": "Facts", "passed": False, "note": "n"}], "fixes": ["fix this"]}
            async def run(job, route): return Outcome(passed=False, artifacts={"qa_report": report}, note="fix this")
            sr.agents["qa"].run = run
            sr.check_script(job["id"]); await sr.inflight[job["id"]]
            return sr.db.get_job(job["id"])
        job = asyncio.run(go())
        from studio.topics import public
        print(json.dumps([public(sr.db)[-1], job]))
    """))
    assert out[0]["title"] == "What if clouds were solid?" and out[0]["score"] == 90 and out[0]["status"] == "backlog"
    assert out[1]["stage"] == "scripted" and out[1]["status"] == "active" and "fix this" in out[1]["note"]


def test_a_lost_database_is_never_replaced_with_an_empty_one(tmp_path):
    from clipper.db import DB as ClipsDB
    for make, name in ((lambda p: DB(str(p)), "studio.db"), (ClipsDB, "clips.db")):
        wal = tmp_path / f"{name}-wal"
        wal.write_bytes(b"what is left of the data")
        with pytest.raises(RuntimeError, match="was lost"):
            make(tmp_path / name)
        assert wal.read_bytes() == b"what is left of the data" and not (tmp_path / name).exists()


def test_the_image_model_counts_only_with_its_weights(tmp_path, monkeypatch):
    from studio.media import sketch
    monkeypatch.setattr(sketch, "MODEL_DIR", tmp_path)
    for part in ("transformer", "text_encoder", "text_encoder_2", "vae"):
        (tmp_path / part).mkdir()
    assert not sketch.installed()
    for part in ("transformer", "text_encoder", "text_encoder_2", "vae"):
        (tmp_path / part / "0.safetensors").touch()
    assert sketch.installed()


def test_the_studio_accepts_every_look_it_can_draw():
    from studio import artifacts
    from studio.media import produce, scene_writer, visuals  # noqa: F401 (produce registers the layouts)
    allowed = set(artifacts.validator("storyboard").schema["properties"]["frames"]["items"]["properties"]["mode"]["enum"])
    assert "shot" in allowed and set(visuals.RENDERERS) <= allowed


def test_a_storyboard_already_paid_for_is_picked_up_once():
    out = inside("""
        import asyncio, json, os, pathlib, tempfile, time
        from studio import artifacts
        from studio.agents import studio as s
        from studio.db import DB
        from studio.events import EventBus
        folder = pathlib.Path(tempfile.mkdtemp()); raw = folder / "shots.txt"
        class Claude:
            def latest_raw(self, *a): return raw if raw.exists() else None
            async def structured(self, **k): raise RuntimeError("paid")
        db = DB(":memory:")
        db.run("INSERT INTO topics (id, series, title) VALUES (1, 'Earth', 'T')")
        db.run("INSERT INTO jobs (id, topic_id, title, format, series, stage, created_at, updated_at) VALUES (1, 1, 'T', 'long', 'Earth', 'qa_script', 'x', 'x')")
        beats = [{"id": f"b{i}", "narration": "The city keeps going all night long and nobody goes home.", "on_screen_text": "x", "visual_intent": "a city", "retention_purpose": "hook", "source_ref": None} for i in range(3)]
        artifacts.validate = lambda *a: None
        artifacts.save(db, 1, "script", {"format": "long", "beats": beats}, "script"); artifacts.save(db, 1, "brief", {"facts": []}, "research")
        s.MEDIA_DIR = folder; s.sketch.draw_pictures = lambda *a: 0; s.produce.draw_storyboard = lambda *a: None
        class R: task = "t"; produces = "storyboard"
        agent = s.StudioAgent(lambda: {}, Claude(), db, EventBus(db))
        async def go():
            try: return (await agent.run(db.get_job(1), R)).artifacts["storyboard"]
            except RuntimeError as e: return str(e)
        print(asyncio.run(go()))
        n = len(s.scene_writer.plan({"format": "long", "beats": beats}, "T")["frames"])
        scene = "a tiny night city with warm lit windows and empty blue streets, one delivery cart crossing a bridge"
        time.sleep(1.1)
        raw.write_text(json.dumps({"shots": [{"id": f"s{i:03}", "kind": "picture", "scene": scene, "camera": "rise", "focus": "center", "caption": ""} for i in range(1, n + 1)]}))
        board = asyncio.run(go()); print({f["spec"]["camera"] for f in board["frames"]})
        time.sleep(1.1); artifacts.save(db, 1, "storyboard", board, "studio")
        print(asyncio.run(go()))
    """).splitlines()
    assert out == ["paid", "{'rise'}", "paid"]


def test_a_video_ends_on_its_own_payoff_not_on_the_next_video():
    """The owner, 2026-12-22: no lead-up to the next video at the end of one."""
    run = inside("from studio.config import RECIPE; print(RECIPE['teases_next'], '|', RECIPE['bridge'], '|', RECIPE['shape'])")
    assert run.startswith("False") and "bridge to another" not in run and "no lead-in to another video" in run and "Never lead into" in run


def test_lessons_from_redrawn_pictures_reach_every_scene_and_thumbnail():
    inside("""
        import asyncio
        from types import SimpleNamespace
        from studio.agents import live
        from studio.media import scene_writer
        rules = scene_writer.lessons()
        assert "shot out of them" not in rules and "(Why" not in rules  # the reasons stay in the file
        assert "protected emblem" not in rules and rules.count("\\n- ") >= 8
        assert rules in live.cinematic_options()
        sent = {}
        class Claude:
            async def structured(self, **k):
                sent.update(k)
                return SimpleNamespace(data={"shots": []}, cost_usd=0.0)
        script = {"format": "long", "beats": [{"id": "b1", "narration": "The city keeps going.", "visual_intent": "a city"}]}
        board = {"frames": [{"beat_id": "b1", "duration": 5.0, "spec": {"say": "The city keeps going."}}]}
        asyncio.run(scene_writer.write(Claude(), {}, {}, script, {}, board, "T"))
        assert sent["system"].endswith(rules)
        assert scene_writer.reword("a child in green dinosaur pajamas marches out") == "a child in green pajamas with a soft dinosaur hood pushed back, their human face and hair fully visible marches out"
        assert "short dark hair" in scene_writer.reword("a nurse in scrubs at left")
    """)


def test_the_whole_key_phrase_is_orange_on_a_thumbnail():
    from studio.media import thumbnails
    assert thumbnails.accented("4 AM. EVERYONE'S UP".split(), "4 am") == {0, 1}
    assert thumbnails.accented("WHO OWNS 3 AM?".split(), "3 AM") == {2, 3}
    assert thumbnails.accented("YOUR BODY STILL KNOWS".split(), "STILL") == {2} and thumbnails.accented(["GONE", "AGAIN"], "8") == {1}


def test_thumbnail_rules_from_the_hits_reach_the_writer():
    """The owner, 2026-12-24: learn from extremely popular what-if thumbnails."""
    inside("""
        from studio.agents import live
        from studio.media import sketch
        sent = live.cinematic_options()
        assert "impossible thing happening to somebody" in sent and "Never an empty room" in sent and "old bearded man" not in sent  # the reasons stay in the file
        assert "dark space on the left" not in sent
        item = live.CINEMATIC_PACKAGE_SCHEMA["properties"]["options"]["items"]
        assert {"scene", "idea", "place", "labels"} <= set(item["required"]) and "idea" not in live.PACKAGE_SCHEMA["properties"]["options"]["items"]["properties"]
        frame = {"mode": "shot", "spec": {"scene": "a man", "thumbnail": True}}
        from pathlib import Path
        assert "brightly lit" in sketch.attach_pictures({"frames": [frame]}, Path("x"), "long")["frames"][0]["spec"]["picture_prompt"]
    """)


def test_a_dark_thumbnail_is_brightened_and_words_stay_in_frame(tmp_path):
    from PIL import Image
    from studio.media import thumbnails
    Image.new("RGB", (1344, 768), (60, 50, 40)).save(tmp_path / "dark.png")
    pic = str(tmp_path / "dark.png")
    assert thumbnails.brightness(thumbnails.lift(Image.open(pic))) >= thumbnails.MIN_BRIGHTNESS
    bright = Image.new("RGB", (64, 36), (200, 200, 200))
    assert thumbnails.lift(bright) is bright
    plain = thumbnails.cinematic({"picture": pic, "headline": ""})
    for extra in ({"place": "top"}, {"place": "left"}, {"place": "right"}, {"labels": ["AGE 80", "AGE 350", "AGE 999"]}):
        out = thumbnails.cinematic({"picture": pic, "headline": "AWAKE 9,000 NIGHTS", "big": "9,000", **extra})
        from PIL import ImageChops
        box = ImageChops.difference(out, plain).getbbox()
        assert box and box[0] > 0 and box[1] > 0 and box[2] < 1280 and box[3] < 720, (extra, box)


def test_words_at_the_top_slide_off_a_face():
    """The first boss thumbnail had "4 AM" touching his eyebrow (2026-12-24)."""
    from PIL import Image, ImageDraw
    from studio.media import thumbnails
    img = Image.new("RGB", (1280, 720), (40, 160, 150))
    assert thumbnails._clearest(img, 400, 200) == 440  # nothing in the way: centered
    ImageDraw.Draw(img).ellipse((780, 60, 1100, 380), fill=(240, 190, 160))
    assert thumbnails._clearest(img, 400, 200) + 400 + 36 <= 790


def test_title_rules_reach_topics_and_packages_and_crowded_ideas_score_lower():
    """The owner, 2026-12-24: save the rules about title picking for future videos."""
    inside("""
        import asyncio
        from studio import api
        from studio.agents import live
        rules = live.title_rules()
        assert 'Talk to "you"' in rules and "533,000" not in rules
        assert rules in live.cinematic_options()
        sent = {}
        marks = {c: 9 for c in ("curiosity","demand","thumbnail","escalation","originality","research","production")}
        class Claude:
            async def structured(self, **k):
                sent.update(k)
                class R: data = {"topics": [{"title": t, "series": "Earth", "visuals": "v", "scores": marks} for t in ("Used up?", "Fresh?")]}
                return R
        live.crowded_titles = lambda titles: [{"title": "Used up?", "small": 20, "copies": 21, "crowded": True}]
        sr = api.build(":memory:", mode="live", claude=Claude())
        agent = next(a for a in sr.agents.values() if hasattr(a, "write_topics"))
        used, fresh = asyncio.run(agent.write_topics({}))
        assert rules in sent["prompt"]
        assert used["scores"]["originality"] == 1 and used["scores"]["demand"] == 3 and fresh["scores"]["originality"] == 9
    """)


def test_research_carries_its_arithmetic_to_the_end():
    """The 1,000-year brief stopped at ten generations and called 2,044 grandparents a ceiling; about 33 generations would be alive (2026-12-25)."""
    run = inside("from studio.config import RECIPE; print(RECIPE['research'])")
    assert "Carry your own arithmetic to the end of the premise" in (run if isinstance(run, str) else run.stdout)


def test_a_recorded_line_is_never_bought_twice(tmp_path, monkeypatch):
    """The owner asked for the fewest ElevenLabs credits (2026-12-25): a moved line, or one recorded before the switch to Turbo, is reused."""
    import hashlib

    from studio.media import produce, voice
    bought = []

    def speak(text, path, name):
        bought.append(text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")

    monkeypatch.setattr(voice, "speak", speak)
    monkeypatch.setattr(voice, "join", lambda paths, out, pauses: [(0, 1)] * len(paths))
    assert voice.ELEVEN_MODEL == "eleven_v4_turbo"
    line = lambda i, t: {"id": i, "narration": t}
    old = hashlib.sha256("eleven_matilda|eleven_v4|Recorded before the switch.".encode()).hexdigest()[:12]
    (tmp_path / "beats").mkdir()
    (tmp_path / "beats" / f"b09-{old}.wav").write_bytes(b"x")
    record = lambda beats: produce._record(beats, "long", tmp_path, "eleven_matilda", lambda m: None)
    record([line("b01", "First line."), line("b02", "Second line."), line("b09", "Recorded before the switch.")])
    record([line("b01", "Second line."), line("b02", "First line."), line("b03", "A new line.")])
    assert bought == ["First line.", "Second line.", "A new line."]


def test_picture_descriptions_are_detailed_and_people_keep_their_looks():
    """18 to 40 words let the model guess: "young researchers" became children and a woman boss became a man (2026-12-25)."""
    inside("""
        from studio.media import scene_writer as w
        item = w.SCHEMA["properties"]["shots"]["items"]
        assert set(w.PARTS) <= set(item["required"]) and "cast" in w.SCHEMA["required"]
        assert "80 to 130 words" in w.SYSTEM and "18 to 40" not in w.SYSTEM
        boss = "a woman of about 60, slim, silver bob, burgundy suit"
        data = {"cast": [{"tag": "[BOSS]", "looks": boss + "."}], "shots": [
            {"id": "s001", "kind": "picture", "angle": "Wide shot from the door", "who": "[BOSS] and a man of about 50.", "action": "[boss] pours coffee. [Steam] rises.", "place": "An office kitchen", "light": "Morning sun", "camera": "rise", "focus": "center", "caption": ""},
            {"id": "s002", "kind": "recut", "angle": "", "who": "", "action": "", "place": "", "light": "", "camera": "rise", "focus": "left", "caption": ""}]}
        first, second = w.compose(data)
        assert first["scene"] == f"Wide shot from the door. {boss} and a man of about 50. a woman of about 60 pours coffee. steam rises. An office kitchen. Morning sun."
        assert second["scene"] == "" and "angle" not in first and first["camera"] == "rise"
        old = {"shots": [{"id": "s001", "scene": "an older storyboard"}]}
        assert w.compose(old) == old["shots"]
        assert {"Dutch", "Sweden"} <= w.PLACES and "Yale" not in w.PLACES
    """)


def test_thumbnail_tags_never_cover_heads(tmp_path):
    """"AGE 60" and "AGE 970" once sat on top of both heads (2026-12-25)."""
    from PIL import Image, ImageDraw

    from studio.media import thumbnails

    navy = lambda img, top: sum(1 for x in range(0, 1280, 4) if img.getpixel((x, top)) == thumbnails.NAVY_BOTTOM)  # noqa: E731
    for head, high in ((40, False), (260, True)):
        picture = Image.new("RGB", (1344, 768), (90, 210, 190))
        for x in (300, 900):
            ImageDraw.Draw(picture).ellipse((x, head, x + 200, head + 260), fill=(240, 170, 140))
        picture.save(tmp_path / "p.png")
        img = thumbnails.cinematic({"labels": ["AGE 60", "AGE 970"], "picture": str(tmp_path / "p.png")})
        assert (navy(img, 40) > 20) is high and (navy(img, 680) > 20) is not high
