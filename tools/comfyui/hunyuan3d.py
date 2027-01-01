"""Generate a 3D mesh locally via ComfyUI + Hunyuan3D (shape only, no textures).

Uses the Hunyuan3D-2mini (2.0) shape pipeline, which fits ~8 GB VRAM.
Outputs a high-poly GLB; run it through tools/characters/optimize_glb.py and
decimate to ~40-50k faces for a usable hero model.

Workflow:
  1. The input image is copied into ComfyUI/input/ (--copy-to-input).
  2. Submit the job and poll to completion.
  3. The GLB lands in ComfyUI/output/output/3d/<prefix>_00001_.glb and is copied to -o.

Usage:
    python tools/comfyui/hunyuan3d.py input.png -o robot.glb --model 2mini
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import time
import urllib.request

COMFY = "http://127.0.0.1:8188"
COMFY_ROOT = os.environ.get(
    "COMFYUI_ROOT", r"D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI"
)

# dit model paths from the Hy3DModelLoader combo.
DIT_MODELS = {
    "2mini": "hunyuan3d-2mini\\hunyuan3d-dit-v2-mini\\model.fp16.safetensors",
    "2mini-turbo": "hunyuan3d-2mini\\hunyuan3d-dit-v2-mini-turbo\\model.fp16.safetensors",
}


def _post(path, payload):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{COMFY}{path}", data=data, headers={"Content-Type": "application/json"}
    )
    try:
        return urllib.request.urlopen(req, timeout=60).read().decode()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HTTP {e.code}: {e.read().decode()[:2000]}") from None


def _history(prompt_id):
    return json.loads(urllib.request.urlopen(f"{COMFY}/history/{prompt_id}", timeout=10).read())


def build_workflow(image_name, dit, steps, guidance, seed, octree, prefix):
    return {
        "1": {"inputs": {"model": dit}, "class_type": "Hy3DModelLoader"},
        "2": {"inputs": {"image": image_name, "upload": "image"}, "class_type": "LoadImage"},
        "3": {
            "inputs": {
                "image": ["2", 0],
                "pipeline": ["1", 0],
                "guidance_scale": guidance,
                "steps": steps,
                "seed": seed,
            },
            "class_type": "Hy3DGenerateMesh",
        },
        "4": {
            "inputs": {
                "latents": ["3", 0],
                "vae": ["1", 1],
                "num_chunks": 1000,
                "octree_resolution": octree,
                "mc_algo": "mc",
                "mc_level": 0.0,
                "box_v": 1.01,
            },
            "class_type": "Hy3DVAEDecode",
        },
        "5": {
            "inputs": {"trimesh": ["4", 0], "filename_prefix": prefix, "file_format": "glb"},
            "class_type": "Hy3DExportMesh",
        },
    }


def submit(image_name, model, steps, guidance, seed, octree, prefix):
    wf = build_workflow(image_name, DIT_MODELS[model], steps, guidance, seed, octree, prefix)
    resp = json.loads(_post("/prompt", {"prompt": wf}))
    if "node_errors" in resp and resp["node_errors"]:
        raise SystemExit(f"workflow validation failed: {resp['node_errors']}")
    return resp["prompt_id"]


def wait(prompt_id, timeout=1200):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if prompt_id in _history(prompt_id):
            return True
        time.sleep(5)
    raise SystemExit(f"timed out after {timeout}s (prompt {prompt_id})")


def main():
    ap = argparse.ArgumentParser(description="Hunyuan3D local image-to-3D (shape only).")
    ap.add_argument("image", help="input image path")
    ap.add_argument("-o", "--output", required=True, help="desired output GLB path")
    ap.add_argument("--model", default="2mini", choices=list(DIT_MODELS))
    ap.add_argument("--steps", type=int, default=15)
    ap.add_argument("--guidance", type=float, default=5.5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--octree", type=int, default=256)
    ap.add_argument("--copy-to-input", action="store_true")
    ap.add_argument("--timeout", type=int, default=1200)
    args = ap.parse_args()

    src = args.image
    if args.copy_to_input or not os.path.exists(
        os.path.join(COMFY_ROOT, "input", os.path.basename(src))
    ):
        dst = os.path.join(COMFY_ROOT, "input", os.path.basename(src))
        shutil.copyfile(src, dst)
        src = dst

    stem = os.path.splitext(os.path.basename(args.output))[0]
    prefix = "output/3d/" + stem
    pid = submit(
        os.path.basename(src), args.model, args.steps, args.guidance, args.seed, args.octree, prefix
    )
    print(f"submitted {pid}; waiting...")
    wait(pid, args.timeout)
    src_glb = os.path.join(COMFY_ROOT, "output", prefix + "_00001_.glb")
    if os.path.exists(src_glb):
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        shutil.copyfile(src_glb, args.output)
        print(f"saved -> {args.output}")
    else:
        print(f"done, but expected GLB not found at {src_glb}")


if __name__ == "__main__":
    main()
