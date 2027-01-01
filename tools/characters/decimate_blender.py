"""Blender worker for tools/characters/decimate.py.

Run via:
    blender --background --factory-startup --python decimate_blender.py -- \
        --input in.glb --output out.glb --faces 50000 [--no-clean]

Imports the GLB, applies a per-object Decimate (Collapse) so the whole scene
lands near the target face count, optionally cleans duplicate/loose geometry,
and exports a GLB with materials/UVs/normals preserved.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import bpy


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path)
    ap.add_argument("--faces", required=True, type=int)
    ap.add_argument("--no-clean", action="store_true")
    return ap.parse_args(argv)


def _face_count(obj: bpy.types.Object) -> int:
    return len(obj.data.polygons) if obj.data else 0


def _total_faces(meshes: list[bpy.types.Object]) -> int:
    return sum(_face_count(obj) for obj in meshes)


def _apply_decimate(obj: bpy.types.Object, target: int) -> int:
    current = _face_count(obj)
    if current == 0 or target >= current:
        return current
    ratio = min(max(target / current, 0.0001), 1.0)
    mod = obj.modifiers.new(name="Decimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(state=True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return _face_count(obj)


def _decimate_to(meshes: list[bpy.types.Object], target: int) -> int:
    """Decimate every mesh proportionally so the scene lands near target."""
    total = _total_faces(meshes)
    if total == 0 or target >= total:
        return total
    for obj in meshes:
        before = _face_count(obj)
        obj_target = max(4, int(round(target * before / total)))
        after = _apply_decimate(obj, obj_target)
        print(f"[decimate] {obj.name}: {before:,} -> {after:,} faces")
    return _total_faces(meshes)


def _clean_meshes(meshes: list[bpy.types.Object]) -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=1e-6)
    bpy.ops.mesh.delete_loose()
    bpy.ops.object.mode_set(mode="OBJECT")
    for obj in meshes:
        if obj.data:
            obj.data.validate(verbose=False, clean_customdata=False)


def main() -> int:
    args = _parse_args()
    src: Path = args.input
    out: Path = args.output

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(src))
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH" and obj.data]
    if not meshes:
        print("decimate_blender: no mesh objects imported", file=sys.stderr)
        return 2

    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if armatures:
        print("decimate_blender: rigged/skinned scenes are not supported", file=sys.stderr)
        return 3

    for obj in meshes:
        shape_keys = obj.data.shape_keys
        if shape_keys and len(shape_keys.key_blocks) > 1:
            print(f"decimate_blender: shape keys on {obj.name} are not supported", file=sys.stderr)
            return 3

    total = _total_faces(meshes)
    print(f"[decimate] {len(meshes)} mesh objects, {total:,} faces, target {args.faces:,}")

    if args.faces >= total:
        if src == out:
            print("[decimate] already within target; nothing to do")
            return 0
        shutil.copyfile(src, out)
        print(f"[decimate] copied unchanged -> {out}")
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    final = _decimate_to(meshes, args.faces)
    if not args.no_clean:
        _clean_meshes(meshes)
        final = _total_faces(meshes)
    print(f"[decimate] final {final:,} faces -> {out}")
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=False,
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_extras=True,
        export_cameras=False,
        export_lights=False,
    )

    final = _total_faces(meshes)
    print(f"[decimate] final {final:,} faces -> {out}")
    if not out.is_file():
        print(f"decimate_blender: expected output not found: {out}", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
