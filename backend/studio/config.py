"""Settings read from the environment and the git-ignored .env file."""
import os
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")

# Each workspace is its own studio with its own channel, data, topics and playbook, served on its own port.
# The owner added the AI Slop wing on 2026-11-07 for AI-generated videos on a separate YouTube channel.
# What If took the Archive's place on 2026-12-22. The Archive is parked on its own port: its finished videos still wait for upload.
WORKSPACES = {
    "whatif": {"label": "The Unknown Variable", "port": 8000},
    "slop": {"label": "Game Day Brain", "port": 8001},  # the folder and data keep the name "slop"
    "archive": {"label": "Athletics Archive", "port": 8003, "parked": True},
}
# Wings of the hub that aren't studios, listed in the same switch. The GTA clipper (backend/clipper) was added 2026-11-12.
WINGS = {"clips": {"label": "GTA 6 Clip Central", "port": 8002}}
WORKSPACE = os.getenv("STUDIO_WORKSPACE", "whatif")
if WORKSPACE not in WORKSPACES:
    raise SystemExit(f"Unknown workspace {WORKSPACE!r}: use one of {', '.join(WORKSPACES)}")
MODE = os.getenv("STUDIO_MODE", "mock")  # "mock" runs fake providers at no cost; "live" calls Claude
# Free YouTube research (backend/research, after tubelabhq/youtube-research-skills) feeds the brief and the package. The owner chose
# the free version over paid TubeLab data on 2026-12-15. "off" skips it, as the tests do.
RESEARCH_SCAN = os.getenv("STUDIO_RESEARCH_SCAN", "on") != "off"
MOCK_SPEED = float(os.getenv("STUDIO_MOCK_SPEED", "1.0"))  # higher = faster mock agents
HUB_DIST = ROOT / "hub" / "dist"

if WORKSPACE == "archive":
    CHANNEL_NAME = "The Athletics Archive"
    HOST_NAME = "Professor Sportington III"
    PITCH = "a YouTube channel about the biggest moments in sports history, hosted by an illustrated character, Professor Sportington III"
    # The owner's call, 2026-11-07: cartoon scenes instead of real photos, and the Professor opens every long-form video.
    VISUAL_STYLE = "cartoon"
    PROFESSOR_INTRO = True
    VISUAL_RULES = ("cartoon scenes of the key moments (faceless players in team colors acting out what happened), animated charts that build on screen, "
                    "moving play diagrams, timelines, scoreboards, and {host} on screen at chapter resets. He opens every long video with his own welcome, "
                    "so don't write one. When a beat describes a sequence on the field, say plainly where each step happened (first base, the left corner, "
                    "the 20-yard line), since those words become a moving diagram; when it covers events over time, give the dates. Never an AI-made "
                    "likeness of a real person, never a team or league logo, never broadcast footage.")
    RECIPE = {
        "subject": "moment",
        "research": ("- Include the key moments on the field in the order they happened: who did what, and where on the field or court (the yard line, the base, the spot "
                     "on the floor). The video acts these out as cartoon scenes, so the plays fans remember most must be in your facts.\n"
                     "- Include facts that support the \"how unlikely was it\" angle (odds, records, margins, how long a record stood)."),
        "look": "the colors and format of this video's slides, built around the team or country at the center of this moment",
        "thumbnail_rule": "the professor, one big number or scoreline, a faceless silhouette; never an athlete's face or photo, never a team or league logo",
        "shape": ("Hook in the first 30 seconds, no greeting: beat 1 proves the title with one concrete number or claim (about 10 s), then why it matters, then a "
                  "one-line roadmap. First payoff before 0:30. Re-hook near 3:00. Open 1 to 3 loops and close them; a strong payoff mid-video, not only at the end. "
                  "End with a specific bridge to another big moment, not a subscribe plea."),
        "host": f"{HOST_NAME}, the channel's illustrated host",
        "voice": "warm, witty, precise American English, like a favorite professor narrating a thriller",
        "originality": "it adds real analysis (the 'how unlikely' angle) beyond a recap of the highlight",
        # What the wider niche is searched for, this month, to see what's breaking out (free).
        "niche_searches": ["sports history documentary", "greatest upset in sports history", "untold sports story"],
        "shorts_notes": ("""

Avoid these known problems in the long version:
- Don't call the crowd small: nothing here says what a normal crowd was.
- A gap between two percentages is "percentage points", never "points".
- Don't say Imhoff fouled out or ran out of fouls: the box score shows 6 fouls in 20 minutes, and that's all we know.
- Don't suggest the game ended at 100: play stopped with 46 seconds on the clock, and the final was 169-147."""),
    }
    # Live runs keep their own database so demo data never mixes with real work.
    DB_PATH = os.getenv("STUDIO_DB", str(ROOT / "data" / ("studio-live.db" if MODE == "live" else "studio.db")))
    MEDIA_DIR = Path(os.getenv("STUDIO_MEDIA_DIR", ROOT / "media"))
    STRATEGY_DIR = ROOT / "strategy"
    TOPICS_FILE = STRATEGY_DIR / "topics.md"
    PLAYBOOK_FILE = ROOT / "playbook" / "playbook.json"
elif WORKSPACE == "whatif":
    CHANNEL_NAME = "The Unknown Variable"  # the owner named it on 2026-12-22; it was "What If" before, and the workspace is still "whatif"
    HOST_NAME = "the narrator"
    PITCH = ("a faceless YouTube channel that changes one impossible thing about the world and follows the consequences honestly, "
             "told over cinematic stylized 3D illustrations by an unseen narrator")
    VISUAL_STYLE = "cinematic"
    PROFESSOR_INTRO = False
    VISUAL_RULES = ("a cinematic stylized 3D scene for each moment. Describe the place, who is there by role, what is physically happening, the time of day, the scale, and the detail that shows the science. "
                    "Show consequences, never symbols: a flooded subway rather than a sad face. Never a real, identifiable person, never a logo, and no writing in the scene.")
    RECIPE = {
        "subject": "scenario",
        "long_label": "long-form video, 6 to 8 minutes, 16:9",
        "short_label": "YouTube Short, 30 to 60 seconds, 9:16",
        "research": ("- Carry your own arithmetic to the end of the premise. Never stop at a round number (ten generations, one century) and call it a total, a ceiling or a maximum when the premise runs further. Test every total against something real, such as how many people are alive, and if it breaks, say what gives way: that is often the best part of the story.\n"
                     "- The premise is impossible; the consequences must not be. Find the real science, history, economics and case studies that show what would follow: real "
                     "blackouts, floods, shortages, experiments, medical conditions, engineering limits.\n"
                     "- Pin down the rules in a fact or two: what the thing being changed really does today, with the numbers that show its scale.\n"
                     "- Cover several scales: one body or home, a city, the whole planet, and what lasts for years. Order the facts so the consequences escalate.\n"
                     "- Find the complication most people would miss. It should be the strongest surprise the evidence supports.\n"
                     "- Say in the claim when something is an estimate, a model or disputed."),
        "sources": "peer-reviewed papers, government and space agencies, universities, standards bodies, museums and respected science journalism",
        "data": "Include comparable numbers that show scale: before and after, how long each effect takes, how many people or places it reaches.",
        "look": "the slide colors; this channel uses one fixed look, so set team to \"none\", primary #0B1F3A, secondary #F28C38, highlight #4FA3A5, background dark, texture plain and font din",
        "thumbnail_rule": "one large character with a big expression and the impossible thing happening to them, bright and simple, plus 1 to 3 words that name the exact thing; never an empty place; never a real person, never a logo",
        "long_target": "900 to 1,200 words of narration, which runs about 6 to 8 minutes",
        "long_beats": "16 to 28 beats, none longer than about 30 seconds",
        "long_seconds": (360, 480),
        "narration_words": (900, 1200),
        "short_seconds": (30, 60),
        "shorts_wanted": 2,
        "shape": ("Cold open: the most striking moment of the scenario, no greeting, and the title's question asked out loud within the first 15 seconds. By 0:40 the rules: exactly what changes, what stays the same, and why it matters to the viewer. "
                  "Immediate consequences to about 2:15, escalation to about 4:00, then the complication nobody expects, then a payoff that answers the title's exact question and "
                  "leaves one memorable thought. Pick the shape that fits this scenario (timeline, process of elimination, survival, counterintuitive answer or alternate history) and "
                  "name it in originality_statement. Open 1 to 3 loops and close them. End on the payoff itself: the last line is the final thought about this scenario. Never lead into, tease or mention another video, and no subscribe plea. "
                  "State known facts as facts with their source_ref. Consequences you reason out from them are welcome, always worded as reasoning (would, could, probably), with source_ref null; "
                  "never give a reasoned consequence a precise invented number. "
                  # From comparing seven successful videos with the first draft of the sleep video, 2026-12-22.
                  "Talk to the viewer as \"you\" about their own life, and ask them a short, real question in every part of the video, 6 to 10 in all. "
                  "Use only the 4 to 6 strongest studies or figures, told the way you would tell a friend: a string of studies sounds like a lecture. "
                  "Whatever the shape, the viewer should always feel time passing and stakes rising."),
        "bridge": "end on the payoff's final thought, with no lead-in to another video and no subscribe plea",
        "teases_next": False,  # the owner, 2026-12-22: no lead-up to the next video at the end of one
        "host": "an unseen narrator",
        "voice": "curious, precise, plain American English with dry humor, taking an absurd question completely seriously",
        "conduct": "Treat disaster and death soberly, never for shock.",
        "originality": "it follows one original premise with real evidence to a payoff viewers didn't see coming; evidence and speculation are clearly separated; the structure isn't a template filled in",
        "niche_searches": ["what if earth", "what would happen if", "what if scenario explained"],
        # The handoff's list, each address checked 2026-12-22. Read free, for what beats a channel's own normal.
        "competitors": {"What If": "WhatIfScienceShow", "xkcd's What If?": "xkcd_whatif", "Kurzgesagt": "kurzgesagt", "The Infographics Show": "TheInfographicsShow",
                        "RealLifeLore": "RealLifeLore", "Ridddle": "Ridddle", "Aperture": "ApertureThinking", "Life Noggin": "LifeNoggin",
                        "AlternateHistoryHub": "AlternateHistoryHub", "History Matters": "HistoryMatters"},
        "score_topics": True,
    }
    WORKSPACE_DIR = ROOT / "workspaces" / WORKSPACE
    DB_PATH = os.getenv("STUDIO_DB", str(ROOT / "data" / (f"{WORKSPACE}-live.db" if MODE == "live" else f"{WORKSPACE}.db")))
    MEDIA_DIR = Path(os.getenv("STUDIO_MEDIA_DIR", ROOT / "media" / WORKSPACE))
    STRATEGY_DIR = WORKSPACE_DIR
    TOPICS_FILE = WORKSPACE_DIR / "topics.md"
    PLAYBOOK_FILE = WORKSPACE_DIR / "playbook.json"
else:
    WORKSPACE_DIR = ROOT / "workspaces" / WORKSPACE
    CHANNEL_NAME = "Game Day Brain"  # the owner named it on 2026-11-09; it was "AI Slop" before
    HOST_NAME = "the narrator"
    # Modeled on youtube.com/@Dogunee97 at the owner's request, 2026-11-09: sketch-style AI pictures and numbered list scripts, about sports.
    PITCH = ("a YouTube channel about the science and psychology of sports, for fans and players: what really happens in your brain and body, "
             "told as numbered lists over hand-drawn AI sketches, narrated by an unseen storyteller")
    VISUAL_STYLE = "sketch"
    PROFESSOR_INTRO = False
    VISUAL_RULES = ("a hand-drawn sketch for each moment: an everyday scene a fan or player would recognize, with the channel's mascot fan when the viewer is the subject. "
                    "Describe who is in it, what they're doing and where. Never a real, identifiable person, never a logo, team name or trademark.")
    RECIPE = {
        "subject": "topic",
        "research": ("- This channel explains the science and psychology behind sports: what happens in the brains and bodies of fans and players, and why. Find the "
                     "real studies and named ideas behind the topic: who found what, when, in how many people, and where it was published. Prefer the studies "
                     "themselves, university pages and respected science journalism.\n"
                     "- Never overstate a finding: say what a study measured and in whom, and say when the evidence is mixed or comes from one small study.\n"
                     "- Gather 5 to 9 distinct, well-supported points that could each be a numbered item, each with an everyday moment a fan or player would recognize."),
        "look": "the slide colors; this channel uses one fixed look, so set team to \"none\", primary #1C1C1C, secondary #E0312B, highlight #F5C518, background light, texture plain and font condensed",
        "thumbnail_rule": "a short headline of up to 5 words in black capitals with one word in a red box, beside the mascot fan; never a real person, never a team or league logo",
        "shape": ("A numbered list video. Beat 1 opens straight on the viewer in the second person, with a claim that reframes something they've felt or seen "
                  "(\"Your brain doesn't experience a loss the way you think it does\"), then one line on why it's real, then the promise of the list and a tease of "
                  "one item by number (\"stay for number four\"). No greeting. Then 5 to 9 numbered items. Each item's first beat opens with its number and a plain "
                  "title spoken as a sentence (\"Four. You remember the losses longer than the wins.\"), and that beat's on_screen_text is the number and title, "
                  "like \"4. You remember the losses longer\". Inside each item: a concrete moment the viewer will recognize, told in the second person; the named "
                  "idea behind it and what the research found; a comparison that makes it click; then a one-line payoff that lands the feeling. Put the strongest "
                  "item at the teased number. End with a warm line that sends the viewer back to their own experience, then a bridge to another planned video."),
        "host": "an unseen narrator",
        "voice": "calm, warm, plain American English, like a friend who has read the research explaining it over coffee",
        "originality": ("it gives real insight from named research, honest about each study's size and limits, beyond generic sports advice; "
                        "each numbered item is distinct, and the list isn't a template filled in"),
        "niche_searches": ["sports psychology explained", "what happens to your brain sports", "psychology of sports fans"],
    }
    DB_PATH = os.getenv("STUDIO_DB", str(ROOT / "data" / (f"{WORKSPACE}-live.db" if MODE == "live" else f"{WORKSPACE}.db")))
    MEDIA_DIR = Path(os.getenv("STUDIO_MEDIA_DIR", ROOT / "media" / WORKSPACE))
    STRATEGY_DIR = WORKSPACE_DIR
    TOPICS_FILE = WORKSPACE_DIR / "topics.md"
    PLAYBOOK_FILE = WORKSPACE_DIR / "playbook.json"

# Looks where FLUX draws a picture for nearly every moment, instead of code-drawn slides.
PICTURE_LED = VISUAL_STYLE in ("sketch", "cinematic")

# What draws the pictures: "zimage" or "flux" (directly on this Mac), or "sdxl" (through ComfyUI).
# The owner chose Z-Image for The Unknown Variable on 2026-12-23, for its 3D animated look. The sketch look stays on FLUX.
PICTURE_MODEL = os.getenv("STUDIO_PICTURE_MODEL", "zimage") if VISUAL_STYLE == "cinematic" else "flux"


class PictureModel(NamedTuple):
    name: str
    license: str
    seconds: int  # about how long one picture takes on this Mac
    folder: str = ""  # under models/, with one subfolder of weights per part. Empty: ComfyUI looks after it.
    parts: tuple[str, ...] = ()


PICTURE_MODELS = {
    "zimage": PictureModel("Z-Image Turbo", "Apache 2.0", 100, "z-image-turbo-8bit", ("transformer", "text_encoder", "vae")),
    "flux": PictureModel("FLUX.1 schnell", "Apache 2.0", 40, "flux-schnell-4bit", ("transformer", "text_encoder", "text_encoder_2", "vae")),
    "sdxl": PictureModel("SDXL", "CreativeML Open RAIL++-M", 77),
}
PICTURE = PICTURE_MODELS[PICTURE_MODEL]

DEFAULT_SETTINGS = {
    "paused": False,
    "daily_budget_usd": float(os.getenv("DAILY_BUDGET_USD", "2")),
    "per_video_budget_usd": float(os.getenv("PER_VIDEO_BUDGET_USD", "2")),
    "approve_first_n": 3,  # after this many approvals, packaged videos auto-approve
    "mock_feed": MODE == "mock",  # in mock mode, keep a few jobs flowing so the hub has activity
    "manual_script_review": MODE == "live",  # you review scripts instead of the QA agent (QA-1 paused)
    # What If speaks with ElevenLabs, from the owner's handoff; the others keep the free voice. Choices are in media/voice.py.
    "tts_voice": "eleven_matilda" if WORKSPACE == "whatif" else "am_michael",
}

# Stages where live jobs wait for you. At qa_video you watch the preview, then start Packaging, a paid step.
# At scheduled the video is approved and you upload it yourself: the Publisher isn't built.
LIVE_HALT_STAGES = {"qa_video", "scheduled"}
