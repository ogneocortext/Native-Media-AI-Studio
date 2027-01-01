"""Generate an image via ComfyUI text-to-image (local, no paid APIs).

Uses the minimal txt2img workflow with a known-good image checkpoint.
Waits for completion and downloads the PNG.

Usage:
    python tools/comfyui/txt2img.py "a cute robot" -o out.png \
        --width 1024 --height 1024 --steps 25 --cfg 7 --sampler euler --scheduler normal
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

COMFY = "http://127.0.0.1:8188"
CHECKPOINT = "animagine-xl-4.0.safetensors"


def _post(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{COMFY}{path}", data=data, headers={"Content-Type": "application/json"}
    )
    try:
        return urllib.request.urlopen(req, timeout=60).read().decode()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code}: {e.read().decode()[:1500]}") from None


def _history(prompt_id):
    return json.loads(urllib.request.urlopen(f"{COMFY}/history/{prompt_id}", timeout=10).read())


def _download(filename, subfolder, out_path):
    url = f"{COMFY}/view?filename={urllib.parse.quote(filename)}&subfolder={urllib.parse.quote(subfolder or '')}&type=output"
    data = urllib.request.urlopen(url, timeout=60).read()
    Path(out_path).write_bytes(data)


def build_workflow(prompt, negative, width, height, steps, cfg, seed, sampler, scheduler):
    return {
        "1": {"inputs": {"ckpt_name": CHECKPOINT}, "class_type": "CheckpointLoaderSimple"},
        "2": {"inputs": {"text": prompt, "clip": ["1", 1]}, "class_type": "CLIPTextEncode"},
        "3": {"inputs": {"text": negative, "clip": ["1", 1]}, "class_type": "CLIPTextEncode"},
        "4": {
            "inputs": {"width": width, "height": height, "batch_size": 1},
            "class_type": "EmptyLatentImage",
        },
        "5": {
            "inputs": {
                "model": ["1", 0],
                "positive": ["2", 0],
                "negative": ["3", 0],
                "latent_image": ["4", 0],
                "seed": seed,
                "steps": steps,
                "cfg": cfg,
                "sampler_name": sampler,
                "scheduler": scheduler,
                "denoise": 1.0,
            },
            "class_type": "KSampler",
        },
        "6": {"inputs": {"samples": ["5", 0], "vae": ["1", 2]}, "class_type": "VAEDecode"},
        "7": {
            "inputs": {"images": ["6", 0], "filename_prefix": "txt2img"},
            "class_type": "SaveImage",
        },
    }


def generate(
    prompt,
    out_path,
    negative="",
    width=1024,
    height=1024,
    steps=25,
    cfg=7.0,
    seed=42,
    sampler="euler",
    scheduler="normal",
    timeout=300,
):
    wf = build_workflow(prompt, negative, width, height, steps, cfg, seed, sampler, scheduler)
    resp = json.loads(_post("/prompt", {"prompt": wf}))
    if "node_errors" in resp and resp["node_errors"]:
        raise SystemExit(f"workflow validation failed: {resp['node_errors']}")
    prompt_id = resp["prompt_id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        h = _history(prompt_id)
        if prompt_id in h:
            outputs = h[prompt_id].get("outputs", {})
            for outs in outputs.values():
                for img in outs.get("images", []):
                    dest = Path(out_path)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    _download(img["filename"], img.get("subfolder", ""), dest)
                    print(f"saved -> {dest}")
                    return str(dest)
            print("done but no image output")
            return None
        time.sleep(3)
    raise SystemExit(f"timed out after {timeout}s (prompt {prompt_id})")


def main():
    ap = argparse.ArgumentParser(description="ComfyUI txt2img (local).")
    ap.add_argument("prompt")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--negative", default="")
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--steps", type=int, default=25)
    ap.add_argument("--cfg", type=float, default=7.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--sampler", default="euler")
    ap.add_argument("--scheduler", default="normal")
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()
    generate(
        args.prompt,
        args.output,
        args.negative,
        args.width,
        args.height,
        args.steps,
        args.cfg,
        args.seed,
        args.sampler,
        args.scheduler,
        args.timeout,
    )


if __name__ == "__main__":
    main()
