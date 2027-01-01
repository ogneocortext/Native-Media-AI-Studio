"""Run the local image -> 3D -> optimize -> decimate chain end to end.

Uses:
  1. tools/comfyui/hunyuan3d.py (local ComfyUI + Hunyuan3D-2mini, shape only)
  2. tools/characters/optimize_glb.py (weld/dedup/prune)
  3. tools/characters/decimate.py (Blender or gltf-transform, auto by KTX2)

The intermediate high-poly and optimized files are kept in a temporary
directory; the final decimated GLB is written to -o. Pass --keep-temp to
retain the intermediates for inspection.

Usage:
    python tools/characters/pipeline.py input.png -o robot.glb --faces 50000
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMFY = HERE.parent / "comfyui"

# Reuse the decimate helpers for final verification.
sys.path.insert(0, str(HERE))
from decimate import count_triangles, read_gltf_json  # noqa: E402


def run(cmd: list[str]) -> None:
    print(">", " ".join(cmd))
    result = subprocess.run(cmd)
    if result.returncode != 0:
        raise SystemExit(f"step failed (exit {result.returncode}): {' '.join(cmd)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Local image-to-3D optimize/decimate pipeline.")
    ap.add_argument("image", type=Path, help="input image for Hunyuan3D")
    ap.add_argument("-o", "--output", required=True, type=Path, help="final decimated .glb")
    ap.add_argument("--faces", type=int, default=50_000, help="target face count (default: 50000)")
    ap.add_argument("--model", default="2mini", choices=["2mini", "2mini-turbo"])
    ap.add_argument("--steps", type=int, default=15)
    ap.add_argument("--guidance", type=float, default=5.5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--octree", type=int, default=256)
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--backend", choices=["auto", "blender", "gltf-transform"], default="auto")
    ap.add_argument(
        "--no-clean", action="store_true", help="skip Blender cleanup (Blender backend)"
    )
    ap.add_argument("--keep-temp", action="store_true", help="keep intermediate GLBs")
    args = ap.parse_args()

    image = args.image.resolve()
    output = args.output.resolve()
    if not image.is_file():
        print("input image not found: " + str(image), file=sys.stderr)
        return 2
    if image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        print("input must be a png/jpg/jpeg/webp image", file=sys.stderr)
        return 2
    if output.suffix.lower() != ".glb":
        print("output must be a .glb file", file=sys.stderr)
        return 2
    output.parent.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="nma-3d-"))
    try:
        high = work / "high.glb"
        optimized = work / "optimized.glb"

        run(
            [
                sys.executable,
                str(COMFY / "hunyuan3d.py"),
                str(image),
                "-o",
                str(high),
                "--model",
                args.model,
                "--steps",
                str(args.steps),
                "--guidance",
                str(args.guidance),
                "--seed",
                str(args.seed),
                "--octree",
                str(args.octree),
                "--timeout",
                str(args.timeout),
                "--copy-to-input",
            ]
        )
        run([sys.executable, str(HERE / "optimize_glb.py"), str(high), "-o", str(optimized)])
        decimate_cmd = [
            sys.executable,
            str(HERE / "decimate.py"),
            str(optimized),
            "-o",
            str(output),
            "--faces",
            str(args.faces),
            "--backend",
            args.backend,
        ]
        if args.no_clean:
            decimate_cmd.append("--no-clean")
        run(decimate_cmd)
        final_faces = count_triangles(read_gltf_json(output))
        print(f"saved -> {output} ({final_faces:,} faces)")
        return 0
    finally:
        if args.keep_temp:
            print("temp kept -> " + str(work))
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
