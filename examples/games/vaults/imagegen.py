"""Make pictures with a local image model (MLX, through mflux), under a memory guard.

    ~/.venvs/imagegen/bin/python examples/games/vaults/imagegen.py jobs.json
    ~/.venvs/imagegen/bin/python examples/games/vaults/imagegen.py --model klein \
        --prompt "..." --ref portraits/kobold.webp --size 1376x768 --out out.png

Two models, both 4-bit, both Apache-2.0, both downloaded to ~/.cache/huggingface:

  zimage  Z-Image-Turbo (6B, Tongyi), filipstrand/Z-Image-Turbo-mflux-4bit, 5.9 GB.
          Text to picture, 9 steps.
  klein   FLUX.2 klein 4B (Black Forest Labs), Runpod/FLUX.2-klein-4B-mflux-4bit, 4.6 GB.
          Text to picture, or a picture made after one or more reference pictures
          (--ref), 4 steps.  Give an existing portrait as a reference to keep the style.

A jobs file is a JSON list of {"name", "prompt", "size": "WxH", "seed", "steps", "refs",
"out"}; the model loads once for the whole list.

The guard: MLX may use at most --limit GB, and a watcher thread ends the process at once
if the machine's free memory (kern.memorystatus_level) drops below --min-free percent.
"""

import argparse
import gc
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

MODELS = {
    "zimage": "filipstrand/Z-Image-Turbo-mflux-4bit",
    "klein": "Runpod/FLUX.2-klein-4B-mflux-4bit",
}
STEPS = {"zimage": 9, "klein": 4}

# The house style of the Vaults plates; added to every prompt unless --bare.
STYLE = (
    "Black and white pen and ink illustration, fine line art with hatching and "
    "cross-hatching, bold inked outlines, high contrast, pure white background, "
    "no colour, no text, in the style of an old fantasy role-playing game manual."
)


def free_percent():
    out = subprocess.run(["sysctl", "-n", "kern.memorystatus_level"], capture_output=True, text=True)
    return int(out.stdout.strip() or 100)


def watch(min_free):
    def run():
        while True:
            f = free_percent()
            if f < min_free:
                print(f"\n[guard] free memory {f}% < {min_free}%: stopping now", flush=True)
                os._exit(3)
            time.sleep(1)

    threading.Thread(target=run, daemon=True).start()


def load(model, any_refs):
    if model == "zimage":
        from mflux.models.common.config import ModelConfig
        from mflux.models.z_image import ZImage

        return ZImage(model_config=ModelConfig.z_image_turbo(), model_path=MODELS[model])
    from mflux.models.common.config import ModelConfig

    if any_refs:
        from mflux.models.flux2.variants import Flux2KleinEdit as Klein
    else:
        from mflux.models.flux2.variants import Flux2Klein as Klein
    return Klein(model_config=ModelConfig.flux2_klein_4b(), model_path=MODELS[model])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jobs", nargs="?", help="JSON list of jobs")
    ap.add_argument("--model", choices=MODELS, default="klein")
    ap.add_argument("--prompt")
    ap.add_argument("--ref", action="append", default=[], help="reference picture (klein)")
    ap.add_argument("--size", default="1024x1024")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--steps", type=int)
    ap.add_argument("--out", default="out.png")
    ap.add_argument("--bare", action="store_true", help="do not add the house style")
    ap.add_argument("--limit", type=float, default=9.0, help="MLX memory limit, GB")
    ap.add_argument("--min-free", type=int, default=12, help="stop below this free memory, percent")
    a = ap.parse_args()

    if a.jobs:
        jobs = json.loads(Path(a.jobs).read_text())
    else:
        jobs = [dict(name=Path(a.out).stem, prompt=a.prompt, size=a.size, seed=a.seed,
                     steps=a.steps, refs=a.ref, out=a.out)]
    if any(j.get("refs") for j in jobs) and a.model != "klein":
        sys.exit("reference pictures need --model klein")

    f = free_percent()
    if f < a.min_free + 15:
        sys.exit(f"only {f}% memory free; not starting")
    watch(a.min_free)

    import mlx.core as mx

    mx.set_memory_limit(int(a.limit * 2**30))
    mx.set_cache_limit(int(1 * 2**30))

    # The klein edit model needs references on every job, so plain jobs and
    # reference jobs run as two groups, one model in memory at a time.
    groups = [[j for j in jobs if not j.get("refs")], [j for j in jobs if j.get("refs")]]
    for group in groups:
        if not group:
            continue
        t0 = time.time()
        model = load(a.model, bool(group[0].get("refs")))
        print(f"[{a.model}] loaded in {time.time() - t0:.0f}s", flush=True)
        for j in group:
            run(model, j, a, mx)
        del model
        gc.collect()
        mx.clear_cache()


def run(model, j, a, mx):
    w, h = (int(v) // 16 * 16 for v in j.get("size", a.size).split("x"))
    prompt = j["prompt"] if a.bare or j.get("bare") else f'{j["prompt"]} {STYLE}'
    kw = dict(seed=j.get("seed", a.seed), prompt=prompt, width=w, height=h,
              num_inference_steps=j.get("steps") or a.steps or STEPS[a.model])
    if j.get("refs"):
        kw["image_paths"] = j["refs"]
    mx.reset_peak_memory()
    t = time.time()
    img = model.generate_image(**kw)
    out = Path(j.get("out") or f'{j["name"]}.png')
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(path=str(out), overwrite=True)
    print(f"  {out}  {w}x{h}  {time.time() - t:.0f}s  peak {mx.get_peak_memory() / 2**30:.1f} GB  "
          f"free {free_percent()}%", flush=True)


if __name__ == "__main__":
    main()
