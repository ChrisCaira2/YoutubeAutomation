"""Draws a list of pictures with one model, loading it once. Runs in .venv-image, never imported by the studio.

Usage: python picture_worker.py flux|zimage MODEL_DIR JOBS.json
JOBS.json is [{"prompt", "seed", "width", "height", "out"}]. Prints "done N of M" after each picture.

Kept lean on memory, since this Mac has 24 GB and other apps share it. Loading FLUX plainly held
16 GB the whole run (measured 2026-11-09; the owner saw the Mac at 93%). Now every prompt is read up front
and the text encoders are unloaded before any drawing, MLX's buffer cache is capped, pictures are decoded
in tiles, and memory is cleared between pictures: 10.7 GB at peak, the same speed, the same pictures.
"""
import gc
import json
import sys
import time
from pathlib import Path

CACHE_LIMIT_BYTES = 1_000_000_000  # MLX otherwise keeps every freed buffer for reuse, and the pool grows picture after picture


def load_flux(model_dir: str, prompts: list[str]):
    """FLUX.1 schnell, 4 steps. Returns the model with every prompt already read, and its steps."""
    import mlx.core as mx
    from mflux.models.common.config import ModelConfig
    from mflux.models.flux.model.flux_text_encoder.prompt_encoder import PromptEncoder
    from mflux.models.flux.variants.txt2img.flux import Flux1

    model = Flux1(model_config=ModelConfig.schnell(), model_path=model_dir)
    for prompt in prompts:
        mx.eval(PromptEncoder.encode_prompt(prompt, model.prompt_cache, model.tokenizers["t5"], model.tokenizers["clip"], model.t5_text_encoder, model.clip_text_encoder))
    model.t5_text_encoder = model.clip_text_encoder = None  # drawing only needs the cached readings
    return model, 4


def load_zimage(model_dir: str, prompts: list[str]):
    """Z-Image Turbo, its maker's 9 steps. It has no prompt cache of its own, so it is handed the readings."""
    import mlx.core as mx
    from mflux.models.common.config import ModelConfig
    from mflux.models.z_image.variants.z_image import ZImage

    model = ZImage(model_config=ModelConfig.z_image_turbo(), model_path=model_dir)
    read = {}
    for prompt in prompts:
        read[prompt] = model._encode_prompts(prompt=prompt, negative_prompt=None, guidance=0.0)
        mx.eval(read[prompt][0])
    model._encode_prompts = lambda *, prompt, negative_prompt, guidance: read[prompt]
    model.text_encoder = None
    return model, 9


LOADERS = {"flux": load_flux, "zimage": load_zimage}


def main() -> None:
    import mlx.core as mx
    from mflux.models.common.vae.tiling_config import TilingConfig

    kind, model_dir, jobs_file = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    jobs = [j for j in json.loads(jobs_file.read_text()) if not Path(j["out"]).exists()]
    if not jobs:
        print("done 0 of 0", flush=True)
        return
    mx.set_cache_limit(CACHE_LIMIT_BYTES)
    prompts = list(dict.fromkeys(j["prompt"] for j in jobs))
    model, steps = LOADERS[kind](model_dir, prompts)
    model.tiling_config = TilingConfig()
    print(f"loaded and read {len(prompts)} prompts, peak {mx.get_peak_memory() / 1e9:.1f} GB", flush=True)
    gc.collect()
    mx.clear_cache()
    mx.reset_peak_memory()
    print(f"text encoders unloaded, now {mx.get_active_memory() / 1e9:.1f} GB", flush=True)

    for i, job in enumerate(jobs, 1):
        began = time.time()
        image = model.generate_image(seed=job["seed"], prompt=job["prompt"], num_inference_steps=steps, width=job["width"], height=job["height"])
        out = Path(job["out"])
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(".part.png")
        image.image.save(part)
        part.replace(out)  # a picture half-written when the run stops is never mistaken for a finished one
        del image
        gc.collect()
        mx.clear_cache()
        print(f"done {i} of {len(jobs)} in {time.time() - began:.1f}s, peak {mx.get_peak_memory() / 1e9:.1f} GB", flush=True)


if __name__ == "__main__":
    main()
