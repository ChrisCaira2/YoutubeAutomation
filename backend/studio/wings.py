"""Every channel at a glance: each hub page asks the others' servers on this Mac, so one screen shows them all."""
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from . import config


def summary(s: dict) -> dict:
    """The few numbers that matter from a wing's /api/state: what's moving, what waits on you, and money."""
    if s.get("clipper"):
        counts = {x["id"]: x["count"] for x in s["stages"]}
        return {"kind": "clips", "moving": len(s["recordings"]), "moving_label": "recording", "waiting": counts.get("waiting", 0), "ready": counts.get("approved", 0),
                "blocked": 0, "spent": s["spend"]["month"], "cap": s["spend"]["cap"], "period": "this month", "paused": False}
    h, active = s["health"], [j for j in s["jobs"] if j["status"] == "active"]
    held = {"scheduled", "qa_video", "awaiting_approval"} | ({"scripted"} if s["settings"].get("manual_script_review") else set())
    return {"kind": "studio", "moving": sum(j["stage"] not in held for j in active), "moving_label": "in production",
            "waiting": h["awaiting_you"] + sum(j["stage"] == "qa_video" for j in active), "ready": sum(j["stage"] == "scheduled" for j in active),
            "blocked": h["blocked"], "spent": h["spent_today"], "cap": h["daily_budget"], "period": "today", "paused": s["settings"]["paused"]}


def everyone(current: str, own_state: Callable[[], dict]) -> list[dict]:
    def ask(item):
        key, w = item
        url = f"http://127.0.0.1:{w['port']}"
        row = {"id": key, "label": w["label"], "url": url, "current": key == current, "parked": w.get("parked", False)}
        try:
            if row["current"]:
                s = own_state()
            else:
                with urllib.request.urlopen(f"{url}/api/state", timeout=2) as r:
                    s = json.loads(r.read())
            return {**row, "online": True, **summary(s)}
        except Exception:  # not running, or an older version: say it's offline and carry on
            return {**row, "online": False}

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(ask, {**config.WORKSPACES, **config.WINGS}.items()))
