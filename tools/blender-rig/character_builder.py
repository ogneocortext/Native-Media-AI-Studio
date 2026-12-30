#!/usr/bin/env python3
"""
Character builder for Blender 5.3 - builds 3D character mesh parts
programmatically using bpy.

Creates:
- Head (sphere-based with jaw)
- Torso (spine, chest, abdomen)
- Arms (upper arm, forearm, hand)
- Legs (upper leg, lower leg, foot)
- Hands and feet as individual meshes

All meshes use from_pydata construction - no bpy.ops context dependency,
so works reliably in headless / --background mode.
"""

from __future__ import annotations

import math

import bpy


def _make_sphere_mesh(
    name: str, radius: float = 1.0, segments: int = 16, rings: int = 8
) -> bpy.types.Mesh:
    """Create a UV sphere mesh via from_pydata (no bpy.ops)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    verts: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []
    for r in range(rings + 1):
        theta = math.pi * r / rings
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        for s in range(segments):
            phi = 2 * math.pi * s / segments
            sin_p = math.sin(phi)
            cos_p = math.cos(phi)
            x = radius * sin_t * cos_p
            y = radius * sin_t * sin_p
            z = radius * cos_t
            verts.append((x, y, z))
    for r in range(rings):
        for s in range(segments):
            cur = r * segments + s
            nxt = r * segments + (s + 1) % segments
            down = (r + 1) * segments + s
            down_next = (r + 1) * segments + (s + 1) % segments
            faces.append([cur, nxt, down_next, down])
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh


def _make_cylinder_mesh(
    name: str, radius: float = 1.0, depth: float = 2.0, segments: int = 16
) -> bpy.types.Mesh:
    """Create a cylinder mesh via from_pydata."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    verts: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []
    h = depth / 2.0
    for ring in range(2):
        z = h if ring == 0 else -h
        for s in range(segments):
            phi = 2 * math.pi * s / segments
            x = radius * math.cos(phi)
            y = radius * math.sin(phi)
            verts.append((x, y, z))
    for s in range(segments):
        cur = s
        nxt = (s + 1) % segments
        down = segments + s
        down_next = segments + (s + 1) % segments
        faces.append([cur, nxt, down_next, down])
    verts.extend(((0, 0, -h), (0, 0, h)))
    bottom_center = len(verts) - 2
    top_center = len(verts) - 1
    for s in range(segments):
        cur = segments + s
        nxt = segments + (s + 1) % segments
        faces.extend(([cur, top_center, nxt], [cur, cur + segments, bottom_center]))
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh


def _make_capsule_mesh(
    name: str, radius: float = 0.5, depth: float = 2.0, segments: int = 16
) -> bpy.types.Mesh:
    """Create a capsule mesh (cylinder with hemispherical caps)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    verts = []
    faces = []
    half_h = depth / 2.0
    for r in range(segments // 2 + 1):
        theta = math.pi * r / (2 * (segments // 2))
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        for s in range(segments):
            phi = 2 * math.pi * s / segments
            sin_p = math.sin(phi)
            cos_p = math.cos(phi)
            x = radius * sin_t * cos_p
            y = radius * sin_t * sin_p
            z = half_h + radius * cos_t
            verts.append((x, y, z))
    for r in range(segments // 2 + 1):
        theta = math.pi * r / (2 * (segments // 2))
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        for s in range(segments):
            phi = 2 * math.pi * s / segments
            sin_p = math.sin(phi)
            cos_p = math.cos(phi)
            x = radius * sin_t * cos_p
            y = radius * sin_t * sin_p
            z = -half_h - radius * cos_t
            verts.append((x, y, z))
    top_start = 0
    bottom_start = (segments // 2 + 1) * segments
    for r in range(segments // 2):
        for s in range(segments):
            cur = top_start + r * segments + s
            nxt = top_start + r * segments + (s + 1) % segments
            down = top_start + (r + 1) * segments + s
            down_next = top_start + (r + 1) * segments + (s + 1) % segments
            faces.append([cur, nxt, down_next, down])
    for s in range(segments):
        cur = top_start + (segments // 2 - 1) * segments + s
        nxt = top_start + (segments // 2 - 1) * segments + (s + 1) % segments
        down = bottom_start + s
        down_next = bottom_start + (s + 1) % segments
        faces.append([cur, nxt, down_next, down])
    for r in range(segments // 2):
        for s in range(segments):
            cur = bottom_start + r * segments + s
            nxt = bottom_start + r * segments + (s + 1) % segments
            down = bottom_start + (r + 1) * segments + s
            down_next = bottom_start + (r + 1) * segments + (s + 1) % segments
            faces.append([cur, nxt, down_next, down])
    bottom_center = len(verts)
    verts.append((0, 0, -half_h - radius))
    for s in range(segments):
        cur = bottom_start + (segments // 2 - 1) * segments + s
        nxt = bottom_start + (segments // 2 - 1) * segments + (s + 1) % segments
        faces.append([cur, nxt, bottom_center])
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return mesh


def _new_object(mesh: bpy.types.Mesh, name: str) -> bpy.types.Object:
    """Create an object from a mesh and link to scene."""
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def make_head(name: str = "Head", radius: float = 0.22) -> bpy.types.Object:
    """Build a head mesh (sphere slightly squashed vertically)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    verts: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []
    rings = 12
    segments = 16
    for r in range(rings + 1):
        theta = math.pi * r / rings
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        for s in range(segments):
            phi = 2 * math.pi * s / segments
            sin_p = math.sin(phi)
            cos_p = math.cos(phi)
            x = radius * 0.95 * sin_t * cos_p
            y = radius * 1.05 * sin_t * sin_p
            z = radius * cos_t
            verts.append((x, y, z))
    for r in range(rings):
        for s in range(segments):
            cur = r * segments + s
            nxt = r * segments + (s + 1) % segments
            down = (r + 1) * segments + s
            down_next = (r + 1) * segments + (s + 1) % segments
            faces.append([cur, nxt, down_next, down])
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return _new_object(mesh, name)


def make_torso(
    name: str = "Torso", height: float = 0.9, width: float = 0.35, depth: float = 0.22
) -> bpy.types.Object:
    """Build a torso mesh (tapered cylinder)."""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    verts: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []
    segments = 16
    rings = 4
    for r in range(rings + 1):
        t = r / rings
        y = height / 2 - r * (height / rings)
        w = width * (1.0 + 0.3 * (1.0 - t / 0.7)) if t < 0.7 else width * 0.7
        d = depth * (1.0 + 0.2 * (1.0 - t / 0.7)) if t < 0.7 else depth * 0.7
        for s in range(segments):
            phi = 2 * math.pi * s / segments
            sin_p = math.sin(phi)
            cos_p = math.cos(phi)
            verts.append((w * cos_p, d * sin_p, y))
    for r in range(rings):
        for s in range(segments):
            cur = r * segments + s
            nxt = r * segments + (s + 1) % segments
            down = (r + 1) * segments + s
            down_next = (r + 1) * segments + (s + 1) % segments
            faces.append([cur, nxt, down_next, down])
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    return _new_object(mesh, name)


def make_upper_arm(
    name: str = "UpperArm", side: str = "L", length: float = 0.25, radius: float = 0.06
) -> bpy.types.Object:
    """Build an upper arm cylinder."""
    mesh = _make_cylinder_mesh(name, radius=radius, depth=length, segments=12)
    obj = _new_object(mesh, name)
    obj.rotation_euler = (math.pi / 2, 0, 0)
    obj.location = (0.0, 0.0, length / 2)
    return obj


def make_forearm(
    name: str = "Forearm", side: str = "L", length: float = 0.22, radius: float = 0.05
) -> bpy.types.Object:
    """Build a forearm cylinder."""
    mesh = _make_cylinder_mesh(name, radius=radius, depth=length, segments=12)
    obj = _new_object(mesh, name)
    obj.rotation_euler = (math.pi / 2, 0, 0)
    obj.location = (0.0, 0.0, length / 2)
    return obj


def make_hand(name: str = "Hand", side: str = "L", size: float = 0.1) -> bpy.types.Object:
    """Build a hand mesh (small capsule-ish shape)."""
    mesh = _make_capsule_mesh(name, radius=size * 0.6, depth=size * 1.5, segments=12)
    obj = _new_object(mesh, name)
    obj.rotation_euler = (math.pi / 2, 0, 0)
    obj.location = (0.0, 0.0, size * 0.75)
    return obj


def make_upper_leg(
    name: str = "UpperLeg", side: str = "L", length: float = 0.35, radius: float = 0.09
) -> bpy.types.Object:
    """Build an upper leg cylinder."""
    mesh = _make_cylinder_mesh(name, radius=radius, depth=length, segments=16)
    obj = _new_object(mesh, name)
    obj.rotation_euler = (math.pi / 2, 0, 0)
    obj.location = (0.0, 0.0, length / 2)
    return obj


def make_lower_leg(
    name: str = "LowerLeg", side: str = "L", length: float = 0.3, radius: float = 0.07
) -> bpy.types.Object:
    """Build a lower leg cylinder."""
    mesh = _make_cylinder_mesh(name, radius=radius, depth=length, segments=16)
    obj = _new_object(mesh, name)
    obj.rotation_euler = (math.pi / 2, 0, 0)
    obj.location = (0.0, 0.0, length / 2)
    return obj


def make_foot(name: str = "Foot", side: str = "L", size: float = 0.12) -> bpy.types.Object:
    """Build a foot mesh (elongated capsule)."""
    mesh = _make_capsule_mesh(name, radius=size * 0.5, depth=size * 2.5, segments=12)
    obj = _new_object(mesh, name)
    obj.rotation_euler = (math.pi / 2, 0, math.pi / 4)
    obj.location = (0.0, size * 0.4, size * 1.25)
    return obj


def make_character(name: str = "Character", height: float = 1.7) -> dict[str, bpy.types.Object]:
    """Build a complete character mesh set from individual body parts.

    Returns a dict mapping part names to Blender objects. All objects are
    unparented (no armature yet) so they can be rigged separately.

    Scale: height in Blender units (default 1.7 = ~5'7").
    """
    scale = height / 1.7
    parts: dict[str, bpy.types.Object] = {}

    head = make_head("Head", radius=0.11 * scale)
    head.location = (0, 0, 1.55 * scale)
    parts["Head"] = head

    torso = make_torso("Torso", height=0.5 * scale, width=0.3 * scale, depth=0.2 * scale)
    torso.location = (0, 0, 1.05 * scale)
    parts["Torso"] = torso

    upper_l = make_upper_arm("UpperArm_L", "L", length=0.24 * scale, radius=0.055 * scale)
    upper_l.location = (-0.22 * scale, 0, 1.55 * scale)
    upper_l.rotation_euler = (math.pi / 2, 0, math.radians(-15))
    parts["UpperArm_L"] = upper_l

    lower_l = make_forearm("Forearm_L", "L", length=0.22 * scale, radius=0.045 * scale)
    lower_l.location = (-0.32 * scale, 0, 1.35 * scale)
    lower_l.rotation_euler = (math.pi / 2, 0, math.radians(-15))
    parts["Forearm_L"] = lower_l

    hand_l = make_hand("Hand_L", "L", size=0.1 * scale)
    hand_l.location = (-0.4 * scale, 0, 1.18 * scale)
    hand_l.rotation_euler = (math.pi / 2, 0, math.radians(-15))
    parts["Hand_L"] = hand_l

    upper_r = make_upper_arm("UpperArm_R", "R", length=0.24 * scale, radius=0.055 * scale)
    upper_r.location = (0.22 * scale, 0, 1.55 * scale)
    upper_r.rotation_euler = (math.pi / 2, 0, math.radians(15))
    parts["UpperArm_R"] = upper_r

    lower_r = make_forearm("Forearm_R", "R", length=0.22 * scale, radius=0.045 * scale)
    lower_r.location = (0.32 * scale, 0, 1.35 * scale)
    lower_r.rotation_euler = (math.pi / 2, 0, math.radians(15))
    parts["Forearm_R"] = lower_r

    hand_r = make_hand("Hand_R", "R", size=0.1 * scale)
    hand_r.location = (0.4 * scale, 0, 1.18 * scale)
    hand_r.rotation_euler = (math.pi / 2, 0, math.radians(15))
    parts["Hand_R"] = hand_r

    upper_l_leg = make_upper_leg("UpperLeg_L", "L", length=0.38 * scale, radius=0.09 * scale)
    upper_l_leg.location = (-0.1 * scale, 0, 0.65 * scale)
    upper_l_leg.rotation_euler = (math.pi / 2, 0, 0)
    parts["UpperLeg_L"] = upper_l_leg

    lower_l_leg = make_lower_leg("LowerLeg_L", "L", length=0.34 * scale, radius=0.07 * scale)
    lower_l_leg.location = (-0.1 * scale, 0, 0.28 * scale)
    lower_l_leg.rotation_euler = (math.pi / 2, 0, 0)
    parts["LowerLeg_L"] = lower_l_leg

    foot_l = make_foot("Foot_L", "L", size=0.14 * scale)
    foot_l.location = (-0.1 * scale, 0.05 * scale, 0.04 * scale)
    foot_l.rotation_euler = (math.pi / 2, 0, math.radians(10))
    parts["Foot_L"] = foot_l

    upper_r_leg = make_upper_leg("UpperLeg_R", "R", length=0.38 * scale, radius=0.09 * scale)
    upper_r_leg.location = (0.1 * scale, 0, 0.65 * scale)
    upper_r_leg.rotation_euler = (math.pi / 2, 0, 0)
    parts["UpperLeg_R"] = upper_r_leg

    lower_r_leg = make_lower_leg("LowerLeg_R", "R", length=0.34 * scale, radius=0.07 * scale)
    lower_r_leg.location = (0.1 * scale, 0, 0.28 * scale)
    lower_r_leg.rotation_euler = (math.pi / 2, 0, 0)
    parts["LowerLeg_R"] = lower_r_leg

    foot_r = make_foot("Foot_R", "R", size=0.14 * scale)
    foot_r.location = (0.1 * scale, 0.05 * scale, 0.04 * scale)
    foot_r.rotation_euler = (math.pi / 2, 0, math.radians(-10))
    parts["Foot_R"] = foot_r

    return parts


def build_character(
    name: str = "Character",
    height: float = 1.7,
    *,
    parent_to_armature: bool = False,
    armature: bpy.types.Object | None = None,
) -> dict[str, bpy.types.Object]:
    """Build a complete character and optionally parent parts to an armature.

    Args:
        name: Character name prefix.
        height: Character height in Blender units.
        parent_to_armature: If True, parent each mesh to its corresponding
            bone on the armature.
        armature: Existing armature object to parent parts to.

    Returns:
        Dict mapping part names to Blender objects.
    """
    parts = make_character(name=name, height=height)

    if parent_to_armature and armature is not None:
        bone_map = {
            "Head": "head",
            "Torso": "spine",
            "UpperArm_L": "upper_arm.L",
            "Forearm_L": "forearm.L",
            "Hand_L": "hand.L",
            "UpperArm_R": "upper_arm.R",
            "Forearm_R": "forearm.R",
            "Hand_R": "hand.R",
            "UpperLeg_L": "thigh.L",
            "LowerLeg_L": "shin.L",
            "Foot_L": "foot.L",
            "UpperLeg_R": "thigh.R",
            "LowerLeg_R": "shin.R",
            "Foot_R": "foot.R",
        }
        for part_name, obj in parts.items():
            bone_name = bone_map.get(part_name)
            if bone_name is not None and armature.data.bones.get(bone_name):
                obj.parent = armature
                obj.parent_type = "BONE"
                obj.parent_bone = bone_name
                obj.matrix_parent_inverse = armature.matrix_world.inverted()

    return parts


def main() -> None:
    """CLI entry for headless runs (blender --background --python this.py -- ...).

    Parses --name/--height/--output after the "--" separator (the same
    convention as tools/characters/house_rig.py). --gender,
    --character-type and --style are accepted for caller compatibility;
    build_character does not consume them yet. Without an --output the
    build is a smoke run and nothing is saved.
    """
    import sys

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []

    def _arg(flag: str) -> str | None:
        return argv[argv.index(flag) + 1] if flag in argv else None

    name = _arg("--name") or "TestCharacter"
    height_raw = _arg("--height")
    height = float(height_raw) if height_raw else 1.7
    out_blend = _arg("--output")

    parts = build_character(name, height=height)
    print(f"Built character with {len(parts)} parts:")
    for part_name, obj in parts.items():
        print(f"  {part_name}: {obj.name} at {obj.location}")

    if out_blend:
        bpy.ops.wm.save_as_mainfile(filepath=out_blend)
        print(f"Saved {out_blend}")


if __name__ == "__main__":
    main()
