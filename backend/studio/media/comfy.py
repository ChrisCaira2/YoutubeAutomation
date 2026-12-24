"""Draws pictures through ComfyUI on this Mac: send a job, wait for it, fetch the picture.

Used only when STUDIO_PICTURE_MODEL is "sdxl". FLUX runs directly (picture_worker.py). ComfyUI is started when it isn't
already running, and stopped again afterwards, so its model doesn't sit in memory.
"""
import json
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

from ..config import ROOT

URL = "http://127.0.0.1:8188"
HOME, PYTHON = ROOT / "ComfyUI", ROOT / ".venv-comfy" / "bin" / "python"
CHECKPOINT = ROOT / "models" / "comfyui" / "checkpoints" / "sd_xl_base_1.0.safetensors"
WORKFLOW = Path(__file__).with_name("workflows") / "sdxl.json"
NAME = "SDXL base 1.0, 25 steps, ComfyUI"
SIZE = {"long": (1344, 768), "short": (768, 1344)}  # shapes SDXL was trained on; smaller ones come out worse
PICTURE_SECONDS = 600  # a picture taking longer than this means something is stuck


def available() -> bool:
    return PYTHON.exists() and (HOME / "main.py").exists() and CHECKPOINT.exists()


def running() -> bool:
    try:
        return httpx.get(f"{URL}/system_stats", timeout=3).status_code == 200
    except httpx.HTTPError:
        return False


@contextmanager
def server():
    """ComfyUI, up and answering. One that was already running is left running."""
    if running():
        yield
        return
    args = [str(PYTHON), "main.py", "--port", "8188", "--disable-auto-launch", "--offline",
            "--extra-model-paths-config", str(ROOT / "comfyui-models.yaml"), "--output-directory", str(ROOT / "media" / "comfyui")]
    process = subprocess.Popen(["nice", "-n", "10", *args], cwd=HOME, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(90):
            if process.poll() is not None:
                raise RuntimeError("ComfyUI stopped while starting up")
            if running():
                break
            time.sleep(1)
        else:
            raise RuntimeError("ComfyUI didn't start within 90 seconds")
        yield
    finally:
        process.terminate()
        try:
            process.wait(15)
        except subprocess.TimeoutExpired:
            process.kill()


def workflow(prompt: str, seed: int, width: int, height: int) -> dict:
    graph = json.loads(WORKFLOW.read_text())
    graph["prompt"]["inputs"]["text"] = prompt
    graph["draw"]["inputs"]["seed"] = seed
    graph["canvas"]["inputs"].update(width=width, height=height)
    return graph


def _one(job: dict, width: int, height: int) -> None:
    sent = httpx.post(f"{URL}/prompt", json={"prompt": workflow(job["prompt"], job["seed"], width, height)}, timeout=30)
    if sent.status_code != 200:
        raise RuntimeError(f"ComfyUI refused the job: {sent.text[:400]}")
    job_id, deadline = sent.json()["prompt_id"], time.time() + PICTURE_SECONDS
    while time.time() < deadline:
        done = httpx.get(f"{URL}/history/{job_id}", timeout=30).json().get(job_id)
        if done and done["status"]["status_str"] == "error":
            why = next((m[1].get("exception_message") for m in done["status"]["messages"] if m[0] == "execution_error"), "no reason given")
            raise RuntimeError(f"ComfyUI couldn't draw the picture: {str(why).strip()[:400]}")
        if done:
            image = done["outputs"]["save"]["images"][0]
            picture = httpx.get(f"{URL}/view", params={k: image[k] for k in ("filename", "subfolder", "type")}, timeout=60)
            picture.raise_for_status()
            out = Path(job["out"])
            part = out.with_suffix(".part.png")
            part.write_bytes(picture.content)
            part.replace(out)
            return
        time.sleep(0.5)
    raise RuntimeError(f"ComfyUI took over {PICTURE_SECONDS // 60} minutes on one picture")


def draw(jobs: list[dict], fmt: str, drew) -> int:
    """Draw every job in order, calling drew(number, seconds) after each. Pictures finished before a failure are kept."""
    with server():
        for i, job in enumerate(jobs, 1):
            began = time.time()
            _one(job, *SIZE[fmt])
            drew(i, time.time() - began)
    return len(jobs)
