"""Optimize a GLB for the music-video pipeline.

Runs the glTF-Transform CLI (via npx) over an input GLB to remove redundant
vertices, dedup accessors/materials, quantize attributes and optionally
apply Draco compression. Keeps the original file untouched unless --inplace.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

GLTF_TRANSFORM = ["npx.cmd", "--yes", "@gltf-transform/cli"]


def run_step(args):
    cmd = GLTF_TRANSFORM + args
    print(">", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        raise SystemExit("step failed: " + " ".join(args))


def main():
    ap = argparse.ArgumentParser(description="Optimize a GLB (dedup/weld/quantize/draco).")
    ap.add_argument("input", type=Path, help="input .glb")
    ap.add_argument("-o", "--output", type=Path, help="output .glb (default: <stem>.opt.glb)")
    ap.add_argument("--inplace", action="store_true", help="overwrite input file")
    ap.add_argument("--draco", action="store_true", help="apply Draco mesh compression")
    ap.add_argument("--quantize", action="store_true", help="quantize vertex attributes")
    ap.add_argument("--no-weld", action="store_true", help="skip vertex welding")
    ap.add_argument("--no-prune", action="store_true", help="skip unused-node pruning")
    args = ap.parse_args()

    src = args.input.resolve()
    if not src.is_file():
        print("input not found: " + str(src), file=sys.stderr)
        return 2

    if args.inplace:
        out = src
    else:
        out = (args.output or src.with_name(src.stem + ".opt.glb")).resolve()

    work = src.with_name(src.stem + ".work.glb")
    shutil.copyfile(src, work)

    try:
        if not args.no_weld:
            run_step(["weld", str(work), str(work)])
        run_step(["dedup", str(work), str(work)])
        if not args.no_prune:
            run_step(["prune", str(work), str(work)])
        if args.quantize:
            run_step(["quantize", str(work), str(work)])
        if args.draco:
            run_step(["draco", str(work), str(work)])
    except SystemExit:
        work.unlink(missing_ok=True)
        raise

    shutil.move(str(work), str(out))
    if args.inplace and out != src:
        shutil.move(str(out), str(src))
    print("optimized -> " + str(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
