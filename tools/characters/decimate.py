"""Decimate a GLB to a target face count.

Auto mode uses Blender's Decimate modifier for normal/static meshes, and
gltf-transform's meshoptimizer simplifier for KTX2/Basis textures because
Blender's glTF importer cannot load KTX2 and would silently drop the texture.
Forced backends: --backend blender or --backend gltf-transform.

This is the local, lossy-in-structure step after optimization: it reduces
polygon count for real-time/hero use while preserving materials/textures where
the selected backend supports them. It refuses rigged/skinned scenes because
decimating skinned weights would break the bind.

Usage:
    python tools/characters/decimate.py input.glb -o robot_low.glb --faces 50000

The default is non-destructive: input.glb stays untouched and the result
lands beside it as robot_low.dec.glb unless -o/--output is given.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKER = HERE / "decimate_blender.py"

GLTF_TRANSFORM = ["npx.cmd", "--yes", "@gltf-transform/cli"]

BLENDER_CANDIDATES = [
    os.environ.get("BLENDER"),
    "blender",
    r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 5.0\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.4\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
]


def read_gltf_json(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"not a GLB file: {path}")
    magic, _version, _length = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise ValueError(f"not a GLB file: {path}")
    clen, _ctype = struct.unpack("<II", data[12:20])
    if 20 + clen > len(data):
        raise ValueError(f"truncated GLB file: {path}")
    return json.loads(data[20 : 20 + clen])


def has_ktx2_texture(gltf: dict) -> bool:
    extensions = set(gltf.get("extensionsUsed", [])) | set(gltf.get("extensionsRequired", []))
    if "KHR_texture_basisu" in extensions:
        return True
    return any(img.get("mimeType") == "image/ktx2" for img in gltf.get("images", []))


def count_triangles(gltf: dict) -> int:
    total = 0
    for mesh in gltf.get("meshes", []):
        for primitive in mesh.get("primitives", []):
            if primitive.get("mode", 4) != 4:
                continue
            if "indices" in primitive:
                total += gltf["accessors"][primitive["indices"]]["count"] // 3
            else:
                total += gltf["accessors"][primitive["attributes"]["POSITION"]]["count"] // 3
    return total


def run_gltf_transform(args: list[str]) -> None:
    cmd = GLTF_TRANSFORM + args
    print(">", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.returncode != 0:
        raise SystemExit(f"gltf-transform failed (exit {result.returncode})")


def simplify_with_retries(src: Path, out: Path, target_faces: int) -> int:
    source_faces = count_triangles(read_gltf_json(src))
    if src == out and (source_faces == 0 or source_faces <= target_faces):
        print(f"[decimate] already within target; nothing to do ({source_faces:,} faces)")
        return source_faces
    if source_faces == 0:
        shutil.copyfile(src, out)
        print(f"[decimate] no triangles; copied unchanged -> {out}")
        return 0
    if source_faces <= target_faces:
        shutil.copyfile(src, out)
        print(f"[decimate] already within target; copied unchanged -> {out}")
        return source_faces

    ratio = max(0.01, min(1.0, target_faces / source_faces))
    tmp = out.with_name(out.stem + ".simplify.glb")
    last_faces = source_faces
    for attempt in range(3):
        run_gltf_transform(
            ["simplify", str(src), str(tmp), "--ratio", f"{ratio:.6f}", "--error", "0.01"]
        )
        last_faces = count_triangles(read_gltf_json(tmp))
        print(
            f"[decimate] simplify attempt {attempt + 1}: {source_faces:,} -> {last_faces:,} faces"
        )
        if last_faces <= target_faces:
            shutil.move(str(tmp), str(out))
            return last_faces
        if attempt == 2:
            print(
                f"warning: gltf-transform simplified to {last_faces:,} faces; target was {target_faces:,}",
                file=sys.stderr,
            )
            shutil.move(str(tmp), str(out))
            return last_faces
        ratio = max(0.01, ratio * 0.5)
        tmp.unlink(missing_ok=True)

    print(
        f"warning: gltf-transform simplified to {last_faces:,} faces; target was {target_faces:,}",
        file=sys.stderr,
    )
    shutil.move(str(tmp), str(out))
    return last_faces


def find_blender() -> Path | None:
    for candidate in BLENDER_CANDIDATES:
        if not candidate:
            continue
        path = Path(candidate)
        if path.is_file():
            return path
        found = shutil.which(candidate)
        if found:
            return Path(found)
    return None


def run_worker(blender: Path, src: Path, out: Path, faces: int, *, clean: bool) -> None:
    cmd = [
        str(blender),
        "--background",
        "--factory-startup",
        "--python",
        str(WORKER),
        "--",
        "--input",
        str(src),
        "--output",
        str(out),
        "--faces",
        str(faces),
    ]
    if not clean:
        cmd.append("--no-clean")
    print(">", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    if result.returncode != 0:
        raise SystemExit(f"Blender decimation failed (exit {result.returncode})")


def main() -> int:
    ap = argparse.ArgumentParser(description="Decimate a GLB to a target face count.")
    ap.add_argument("input", type=Path, help="input .glb")
    ap.add_argument("-o", "--output", type=Path, help="output .glb (default: <stem>.dec.glb)")
    ap.add_argument("--faces", type=int, default=50_000, help="target face count (default: 50000)")
    ap.add_argument(
        "--backend",
        choices=["auto", "blender", "gltf-transform"],
        default="auto",
        help="decimation backend (default: auto; KTX2 textures force gltf-transform)",
    )
    ap.add_argument("--inplace", action="store_true", help="overwrite the input file")
    ap.add_argument(
        "--no-clean", action="store_true", help="skip remove_doubles/loose cleanup (Blender only)"
    )
    ap.add_argument("--blender", type=Path, help="path to blender.exe (default: auto-detect)")
    args = ap.parse_args()

    if args.faces < 4:
        print("--faces must be at least 4", file=sys.stderr)
        return 2

    src = args.input.resolve()
    if not src.is_file():
        print("input not found: " + str(src), file=sys.stderr)
        return 2
    if src.suffix.lower() != ".glb":
        print("input must be a .glb file", file=sys.stderr)
        return 2

    if args.inplace:
        out = src
    else:
        out = (args.output or src.with_name(src.stem + ".dec.glb")).resolve()
        if out.suffix.lower() != ".glb":
            print("output must be a .glb file", file=sys.stderr)
            return 2
        if out == src:
            print(
                "output would overwrite input; use --inplace or choose another -o", file=sys.stderr
            )
            return 2

    gltf = read_gltf_json(src)
    use_ktx2 = has_ktx2_texture(gltf)
    if args.backend == "blender" and use_ktx2:
        print(
            "refusing: Blender drops KTX2 textures; use --backend auto or --backend gltf-transform",
            file=sys.stderr,
        )
        return 2
    use_gltf_transform = args.backend == "gltf-transform" or (args.backend == "auto" and use_ktx2)

    if use_gltf_transform:
        if args.no_clean:
            print("warning: --no-clean only applies to the Blender backend", file=sys.stderr)
        final_faces = simplify_with_retries(src, out, args.faces)
        if not out.is_file():
            print("gltf-transform did not produce an output file", file=sys.stderr)
            return 3
        print(f"decimated -> {out} ({final_faces:,} faces)")
        return 0

    blender = args.blender or find_blender()
    if blender is None:
        print("Blender not found; pass --blender C:\\path\\to\\blender.exe", file=sys.stderr)
        return 2

    out.parent.mkdir(parents=True, exist_ok=True)
    run_worker(blender, src, out, args.faces, clean=not args.no_clean)
    if not out.is_file():
        print("Blender did not produce an output file", file=sys.stderr)
        return 3

    # One collapse pass on a very dense mesh can stop at a topology floor.
    # Re-run the Blender worker on the exported/re-imported file with a lower
    # step until the hard target is reached; the budget checker remains the
    # final gate if the floor prevents it.
    with tempfile.TemporaryDirectory(prefix="nma-decimate-") as td:
        current = out
        for round_index in range(8):
            final_faces = count_triangles(read_gltf_json(current))
            if final_faces <= args.faces:
                break
            step = args.faces
            if final_faces > args.faces * 2:
                step = max(args.faces, int(final_faces * 0.25))
            nxt = Path(td) / f"round{round_index + 1}.glb"
            print(f"[decimate] round {round_index + 1}: {final_faces:,} -> target {step:,}")
            run_worker(blender, current, nxt, step, clean=not args.no_clean)
            current = nxt
        else:
            print(
                f"warning: Blender decimator stopped at {final_faces:,} faces; "
                f"target was {args.faces:,}",
                file=sys.stderr,
            )
        if current != out:
            shutil.move(str(current), str(out))
        final_faces = count_triangles(read_gltf_json(out))

    print(f"decimated -> {out} ({final_faces:,} faces)")
    if final_faces > args.faces:
        print(
            f"warning: decimator stopped at {final_faces:,} faces; target was {args.faces:,}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
