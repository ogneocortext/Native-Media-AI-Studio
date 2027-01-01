"""Quick GLB inspector: prints mesh/node/skin/material/image counts and face totals."""

import argparse
import json
import struct
import sys
from pathlib import Path


def inspect(path: Path) -> dict:
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"not a GLB file: {path}")
    magic, _ver, _length = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:
        raise ValueError(f"not a GLB file: {path}")
    clen, _ctype = struct.unpack("<II", data[12:20])
    if 20 + clen > len(data):
        raise ValueError(f"truncated GLB file: {path}")
    gltf = json.loads(data[20 : 20 + clen])

    total_v = 0
    total_f = 0
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pos_acc = prim.get("attributes", {}).get("POSITION")
            if pos_acc is not None:
                total_v += gltf["accessors"][pos_acc]["count"]
            if prim.get("mode", 4) == 4:
                if "indices" in prim:
                    total_f += gltf["accessors"][prim["indices"]]["count"] // 3
                elif pos_acc is not None:
                    total_f += gltf["accessors"][pos_acc]["count"] // 3

    skins = gltf.get("skins", [])
    joint_names = []
    if skins:
        joints = skins[0].get("joints", [])
        joint_names = [
            gltf["nodes"][j].get("name", "?") for j in joints if j < len(gltf.get("nodes", []))
        ]

    images = gltf.get("images", [])
    materials = gltf.get("materials", [])

    return {
        "path": str(path),
        "meshes": len(gltf.get("meshes", [])),
        "nodes": len(gltf.get("nodes", [])),
        "skins": len(skins),
        "joints": len(joint_names),
        "joint_names": joint_names,
        "animations": [a.get("name") for a in gltf.get("animations", [])],
        "materials": [m.get("name") for m in materials],
        "material_count": len(materials),
        "images": len(images),
        "image_mimes": [img.get("mimeType") for img in images],
        "total_verts": total_v,
        "total_faces": total_f,
        "file_size_bytes": path.stat().st_size,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Inspect a GLB file.")
    ap.add_argument("path", type=Path, help="input .glb")
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = ap.parse_args()

    info = inspect(args.path)
    if args.json:
        print(json.dumps(info, indent=2))
        return 0

    print("meshes:", info["meshes"])
    print("nodes:", info["nodes"])
    print("skins:", info["skins"])
    if info["skins"]:
        print("joints:", info["joints"])
    print("animations:", info["animations"])
    print("materials:")
    for m in info["materials"]:
        print(" ", m)
    print("images:", info["images"])
    print("total verts:", info["total_verts"])
    print("total faces:", info["total_faces"])
    print("file size:", info["file_size_bytes"], "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
