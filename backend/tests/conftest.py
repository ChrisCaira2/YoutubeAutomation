import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ.setdefault("STUDIO_WORKSPACE", "archive")  # most tests cover the sports studio; What If has its own file
os.environ.setdefault("STUDIO_RESEARCH_SCAN", "off")  # tests never read YouTube
os.environ["ELEVENLABS_API_KEY"] = ""  # tests never spend ElevenLabs characters
