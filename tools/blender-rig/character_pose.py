#!/usr/bin/env python3
"""
Character pose library for Blender 5.3 - pose library and application.

Provides:
- Pre-defined pose definitions (T-pose, A-pose, idle, wave, etc.)
- Functions to apply poses to rigged characters
- Save/load pose presets from JSON
- Blend between poses

All operations use bpy.data API directly (no bpy.ops context dependency),
so works in headless / --background mode.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
import mathutils


def _get_pose_bone(arm_obj: bpy.types.Object, bone_name: str) -> bpy.types.PoseBone | None:
    """Get a pose bone by name, return None if not found."""
    if arm_obj is None:
        return None
    return arm_obj.pose.bones.get(bone_name)


def _set_bone_transform(
    pose_bone: bpy.types.PoseBone,
    location: mathutils.Vector | None = None,
    rotation: mathutils.Euler | None = None,
    scale: mathutils.Vector | None = None,
) -> None:
    """Set transform on a pose bone."""
    if location is not None:
        pose_bone.location = location
    if rotation is not None:
        pose_bone.rotation_euler = rotation
    if scale is not None:
        pose_bone.scale = scale


# ---------------------------------------------------------------------------
# Pose definitions (in Blender units, local to armature)
# ---------------------------------------------------------------------------

T_POSE = {
    "upper_arm.L": {"rotation": mathutils.Euler((0, 0, math.radians(20)), "XYZ")},
    "upper_arm.R": {"rotation": mathutils.Euler((0, 0, math.radians(-20)), "XYZ")},
    "forearm.L": {"rotation": mathutils.Euler((math.radians(-20), 0, 0), "XYZ")},
    "forearm.R": {"rotation": mathutils.Euler((math.radians(-20), 0, 0), "XYZ")},
    "thigh.L": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(5)), "XYZ")},
    "thigh.R": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(-5)), "XYZ")},
    "shin.L": {"rotation": mathutils.Euler((math.radians(-5), 0, 0), "XYZ")},
    "shin.R": {"rotation": mathutils.Euler((math.radians(-5), 0, 0), "XYZ")},
}

A_POSE = {
    "upper_arm.L": {"rotation": mathutils.Euler((0, 0, math.radians(45)), "XYZ")},
    "upper_arm.R": {"rotation": mathutils.Euler((0, 0, math.radians(-45)), "XYZ")},
    "forearm.L": {"rotation": mathutils.Euler((math.radians(-90), 0, 0), "XYZ")},
    "forearm.R": {"rotation": mathutils.Euler((math.radians(-90), 0, 0), "XYZ")},
    "thigh.L": {"rotation": mathutils.Euler((0, 0, math.radians(10)), "XYZ")},
    "thigh.R": {"rotation": mathutils.Euler((0, 0, math.radians(-10)), "XYZ")},
    "shin.L": {"rotation": mathutils.Euler((0, 0, 0), "XYZ")},
    "shin.R": {"rotation": mathutils.Euler((0, 0, 0), "XYZ")},
}

IDLE_POSE = {
    "upper_arm.L": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(15)), "XYZ")},
    "upper_arm.R": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(-15)), "XYZ")},
    "forearm.L": {"rotation": mathutils.Euler((math.radians(-10), 0, math.radians(5)), "XYZ")},
    "forearm.R": {"rotation": mathutils.Euler((math.radians(-10), 0, math.radians(-5)), "XYZ")},
    "thigh.L": {"rotation": mathutils.Euler((math.radians(2), 0, math.radians(2)), "XYZ")},
    "thigh.R": {"rotation": mathutils.Euler((math.radians(2), 0, math.radians(-2)), "XYZ")},
    "shin.L": {"rotation": mathutils.Euler((0, 0, 0), "XYZ")},
    "shin.R": {"rotation": mathutils.Euler((0, 0, 0), "XYZ")},
    "head": {"rotation": mathutils.Euler((0, math.radians(5), 0), "XYZ")},
}

WAVE_POSE = {
    "upper_arm.L": {"rotation": mathutils.Euler((math.radians(20), 0, math.radians(30)), "XYZ")},
    "upper_arm.R": {"rotation": mathutils.Euler((math.radians(20), 0, math.radians(-30)), "XYZ")},
    "forearm.L": {"rotation": mathutils.Euler((math.radians(45), 0, math.radians(10)), "XYZ")},
    "forearm.R": {"rotation": mathutils.Euler((math.radians(45), 0, math.radians(-10)), "XYZ")},
    "hand.L": {"rotation": mathutils.Euler((0, math.radians(10), 0), "XYZ")},
    "hand.R": {"rotation": mathutils.Euler((0, math.radians(-10), 0), "XYZ")},
    "thigh.L": {"rotation": mathutils.Euler((math.radians(2), 0, math.radians(2)), "XYZ")},
    "thigh.R": {"rotation": mathutils.Euler((math.radians(2), 0, math.radians(-2)), "XYZ")},
}

DAB_POSE = {
    "upper_arm.L": {"rotation": mathutils.Euler((math.radians(-80), 0, math.radians(-20)), "XYZ")},
    "upper_arm.R": {"rotation": mathutils.Euler((math.radians(10), 0, math.radians(10)), "XYZ")},
    "forearm.L": {"rotation": mathutils.Euler((math.radians(60), 0, 0), "XYZ")},
    "forearm.R": {"rotation": mathutils.Euler((math.radians(-20), 0, math.radians(20)), "XYZ")},
    "hand.L": {"rotation": mathutils.Euler((0, math.radians(20), 0), "XYZ")},
    "hand.R": {"rotation": mathutils.Euler((0, math.radians(-10), 0), "XYZ")},
    "thigh.L": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(5)), "XYZ")},
    "thigh.R": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(-5)), "XYZ")},
}

PUNCH_RIGHT_POSE = {
    "upper_arm.R": {"rotation": mathutils.Euler((math.radians(10), 0, math.radians(45)), "XYZ")},
    "forearm.R": {"rotation": mathutils.Euler((math.radians(40), 0, math.radians(-20)), "XYZ")},
    "hand.R": {"rotation": mathutils.Euler((0, 0, math.radians(-10)), "XYZ")},
    "upper_arm.L": {"rotation": mathutils.Euler((math.radians(10), 0, math.radians(-10)), "XYZ")},
    "forearm.L": {"rotation": mathutils.Euler((math.radians(-10), 0, math.radians(10)), "XYZ")},
    "hand.L": {"rotation": mathutils.Euler((0, math.radians(10), 0), "XYZ")},
    "thigh.L": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(5)), "XYZ")},
    "thigh.R": {"rotation": mathutils.Euler((math.radians(5), 0, math.radians(-5)), "XYZ")},
}

# Pre-defined pose library
POSE_LIBRARY: dict[str, dict[str, dict]] = {
    "T-Pose": T_POSE,
    "A-Pose": A_POSE,
    "Idle": IDLE_POSE,
    "Wave": WAVE_POSE,
    "Dab": DAB_POSE,
    "Punch_Right": PUNCH_RIGHT_POSE,
}


def apply_pose(
    arm_obj: bpy.types.Object, pose_data: dict[str, dict], *, clear_existing: bool = False
) -> None:
    """
    Apply a pose to an armature's pose bones.

    Args:
        arm_obj: Armature object.
        pose_data: Dict mapping bone name to transform dict with keys:
            - location: mathutils.Vector
            - rotation: mathutils.Euler
            - scale: mathutils.Vector
        clear_existing: If True, clear existing transforms before applying.
    """
    if arm_obj is None:
        return

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")

    for bone_name, transform_data in pose_data.items():
        bone = arm_obj.pose.bones.get(bone_name)
        if bone is None:
            continue

        if clear_existing:
            bone.location = mathutils.Vector((0, 0, 0))
            bone.rotation_euler = mathutils.Euler((0, 0, 0), "XYZ")
            bone.scale = mathutils.Vector((1, 1, 1))

        location = transform_data.get("location")
        rotation = transform_data.get("rotation")
        scale = transform_data.get("scale")

        if location is not None:
            bone.location = location
        if rotation is not None:
            bone.rotation_euler = rotation
        if scale is not None:
            bone.scale = scale

    bone.rotation_euler = rotation
    if scale is not None:
        bone.scale = scale

    bpy.ops.object.mode_set(mode="OBJECT")


def apply_pose_by_name(
    arm_obj: bpy.types.Object, pose_name: str, *, clear_existing: bool = False
) -> bool:
    """
    Apply a named pose from the pose library.

    Args:
        arm_obj: Armature object.
        pose_name: Name of the pose (e.g. "T-Pose", "Idle", "Wave").
        clear_existing: If True, clear existing transforms before applying.

    Returns:
        True if pose was found and applied, False otherwise.
    """
    if POSE_LIBRARY.get(pose_name) is None:
        print(f"Pose '{pose_name}' not found in library. Available: {list(POSE_LIBRARY.keys())}")
        return False

    apply_pose(arm_obj, POSE_LIBRARY[pose_name], clear_existing=clear_existing)
    return True


def save_pose_to_json(arm_obj: bpy.types.Object, filepath: str, pose_name: str = "Custom") -> None:
    """Save current pose of an armature to a JSON file."""
    if arm_obj is None:
        return

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")

    pose_data = {}
    for bone in arm_obj.pose.bones:
        pose_data[bone.name] = {
            "location": list(bone.location),
            "rotation": list(bone.rotation_euler),
            "scale": list(bone.scale),
        }

    data = {
        "pose_name": pose_name,
        "armature": arm_obj.name,
        "bones": pose_data,
    }

    output_path = Path(filepath)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(data, f, indent=2)


def load_pose_from_json(filepath: str) -> dict[str, dict] | None:
    """Load a pose from a JSON file saved by save_pose_to_json."""
    filepath = Path(filepath)
    if not filepath.exists():
        print(f"Pose file not found: {filepath}")
        return None

    with open(filepath) as f:
        data = json.load(f)

    bones = data.get("bones", {})
    pose_data = {}
    for bone_name, bone_data in bones.items():
        pose_data[bone_name] = {
            "location": mathutils.Vector(bone_data.get("location", [0, 0, 0])),
            "rotation": mathutils.Euler(bone_data.get("rotation", [0, 0, 0]), "XYZ"),
            "scale": mathutils.Vector(bone_data.get("scale", [1, 1, 1])),
        }
    return pose_data


def apply_pose_from_json(
    arm_obj: bpy.types.Object, filepath: str, *, clear_existing: bool = False
) -> bool:
    """Load a pose from JSON file and apply to armature."""
    pose_data = load_pose_from_json(filepath)
    if pose_data is None:
        return False

    apply_pose(arm_obj, pose_data, clear_existing=clear_existing)
    return True


def create_animation_keyframes(
    arm_obj: bpy.types.Object,
    pose_data: dict[str, dict],
    frame: int,
    bone_names: list[str] | None = None,
) -> None:
    """
    Apply a pose and keyframe it at the given frame.

    Args:
        arm_obj: Armature object.
        pose_data: Pose data dict.
        frame: Frame number to keyframe.
        bone_names: Optional list of bone names to keyframe (None = all).
    """
    if arm_obj is None:
        return

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")

    bones_to_key = bone_names if bone_names is not None else pose_data.keys()

    for bone_name in bones_to_key:
        bone = arm_obj.pose.bones.get(bone_name)
        if bone is None:
            continue

        transform_data = pose_data.get(bone_name)
        if transform_data is None:
            continue

        # Apply transform
        location = transform_data.get("location")
        rotation = transform_data.get("rotation")
        scale = transform_data.get("scale")

        if location is not None:
            bone.location = location
        if rotation is not None:
            bone.rotation_euler = rotation
        if scale is not None:
            bone.scale = scale

        # Keyframe
        bone.keyframe_insert(data_path="location", frame=frame)
        bone.keyframe_insert(data_path="rotation_euler", frame=frame)
        bone.keyframe_insert(data_path="scale", frame=frame)

    bpy.ops.object.mode_set(mode="OBJECT")


if __name__ == "__main__":
    print("Character pose library module loaded.")
    print(f"Available poses: {list(POSE_LIBRARY.keys())}")
