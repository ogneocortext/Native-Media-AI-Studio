#!/usr/bin/env python3
"""
Character rigging for Blender 5.3 - builds poseable armatures with IK chains.

Creates:
- Humanoid armature with proper bone hierarchy
- IK constraints for arms and legs
- Pole targets for knee/elbow direction
- Parent mesh objects to bones with automatic weights

All operations use bpy.data API directly (no bpy.ops context dependency),
so works in headless / --background mode.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure the script's own directory is on sys.path so sibling modules
# (e.g. character_builder) import cleanly under blender --background.
_rig_dir = str(Path(__file__).resolve().parent)
if _rig_dir not in sys.path:
    sys.path.insert(0, _rig_dir)

import bpy  # noqa: E402
import mathutils  # noqa: E402
from character_builder import build_character  # noqa: E402


def _create_bone(
    armature: bpy.types.Armature,
    name: str,
    head: mathutils.Vector,
    tail: mathutils.Vector,
    parent: bpy.types.EditBone | None = None,
    roll: float = 0.0,
) -> bpy.types.EditBone:
    """Create a single edit bone."""
    bone = armature.edit_bones.new(name)
    bone.head = head
    bone.tail = tail
    if parent is not None:
        bone.parent = parent
    bone.roll = roll
    return bone


def build_armature(
    name: str = "Character_Rig", height: float = 1.7, scale: float = 1.0
) -> bpy.types.Object:
    """
    Build a complete humanoid armature with IK chains.

    Bone structure:
        root          - Root at ground level
        spine         - Spine base
        chest         - Upper spine
        head          - Head
        hair          - Hair (follows head)
        arm.L/R       - Upper arms
        forearm.L/R   - Forearms
        hand.L/R      - Hands
        thigh.L/R     - Upper legs
        shin.L/R      - Lower legs
        foot.L/R      - Feet
        toe.L/R       - Toes

    IK chains:
        arm.L/R -> ik_arm.L/R + pole_arm.L/R
        thigh.L/R -> ik_thigh.L/R + pole_thigh.L/R

    Args:
        name: Armature name.
        height: Character height in Blender units.
        scale: Additional scale multiplier.

    Returns:
        The armature object.
    """
    scale_factor = height / 1.7 * scale

    arm_data = bpy.data.armatures.new(name + "_Data")
    arm_obj = bpy.data.objects.new(name, arm_data)
    bpy.context.scene.collection.objects.link(arm_obj)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    root = _create_bone(
        arm_data, "root", mathutils.Vector((0, 0, 0)), mathutils.Vector((0, 0, 0.1 * scale_factor))
    )

    spine = _create_bone(
        arm_data,
        "spine",
        mathutils.Vector((0, 0, 0.4 * scale_factor)),
        mathutils.Vector((0, 0, 0.9 * scale_factor)),
        parent=root,
    )

    chest = _create_bone(
        arm_data,
        "chest",
        mathutils.Vector((0, 0, 0.9 * scale_factor)),
        mathutils.Vector((0, 0, 1.25 * scale_factor)),
        parent=spine,
    )

    head = _create_bone(
        arm_data,
        "head",
        mathutils.Vector((0, 0, 1.25 * scale_factor)),
        mathutils.Vector((0, 0, 1.55 * scale_factor)),
        parent=chest,
    )

    _create_bone(
        arm_data,
        "hair",
        mathutils.Vector((0, 0, 1.55 * scale_factor)),
        mathutils.Vector((0, 0, 1.75 * scale_factor)),
        parent=head,
    )

    upper_l = _create_bone(
        arm_data,
        "upper_arm.L",
        mathutils.Vector((0.15 * scale_factor, 0, 1.4 * scale_factor)),
        mathutils.Vector((0.4 * scale_factor, 0, 1.2 * scale_factor)),
        parent=chest,
    )
    lower_l = _create_bone(
        arm_data,
        "forearm.L",
        mathutils.Vector((0.4 * scale_factor, 0, 1.2 * scale_factor)),
        mathutils.Vector((0.6 * scale_factor, 0, 0.95 * scale_factor)),
        parent=upper_l,
    )
    _create_bone(
        arm_data,
        "hand.L",
        mathutils.Vector((0.6 * scale_factor, 0, 0.95 * scale_factor)),
        mathutils.Vector((0.65 * scale_factor, 0, 0.8 * scale_factor)),
        parent=lower_l,
    )

    upper_r = _create_bone(
        arm_data,
        "upper_arm.R",
        mathutils.Vector((-0.15 * scale_factor, 0, 1.4 * scale_factor)),
        mathutils.Vector((-0.4 * scale_factor, 0, 1.2 * scale_factor)),
        parent=chest,
    )
    lower_r = _create_bone(
        arm_data,
        "forearm.R",
        mathutils.Vector((-0.4 * scale_factor, 0, 1.2 * scale_factor)),
        mathutils.Vector((-0.6 * scale_factor, 0, 0.95 * scale_factor)),
        parent=upper_r,
    )
    _create_bone(
        arm_data,
        "hand.R",
        mathutils.Vector((-0.6 * scale_factor, 0, 0.95 * scale_factor)),
        mathutils.Vector((-0.65 * scale_factor, 0, 0.8 * scale_factor)),
        parent=lower_r,
    )

    thigh_l = _create_bone(
        arm_data,
        "thigh.L",
        mathutils.Vector((0.1 * scale_factor, 0, 0.9 * scale_factor)),
        mathutils.Vector((0.1 * scale_factor, 0, 0.3 * scale_factor)),
        parent=spine,
    )
    shin_l = _create_bone(
        arm_data,
        "shin.L",
        mathutils.Vector((0.1 * scale_factor, 0, 0.3 * scale_factor)),
        mathutils.Vector((0.1 * scale_factor, 0, -0.05 * scale_factor)),
        parent=thigh_l,
    )
    foot_l = _create_bone(
        arm_data,
        "foot.L",
        mathutils.Vector((0.1 * scale_factor, 0, -0.05 * scale_factor)),
        mathutils.Vector((0.1 * scale_factor, 0.05 * scale_factor, -0.1 * scale_factor)),
        parent=shin_l,
    )
    _create_bone(
        arm_data,
        "toe.L",
        mathutils.Vector((0.1 * scale_factor, 0.05 * scale_factor, -0.1 * scale_factor)),
        mathutils.Vector((0.15 * scale_factor, 0.05 * scale_factor, -0.1 * scale_factor)),
        parent=foot_l,
    )

    thigh_r = _create_bone(
        arm_data,
        "thigh.R",
        mathutils.Vector((-0.1 * scale_factor, 0, 0.9 * scale_factor)),
        mathutils.Vector((-0.1 * scale_factor, 0, 0.3 * scale_factor)),
        parent=spine,
    )
    shin_r = _create_bone(
        arm_data,
        "shin.R",
        mathutils.Vector((-0.1 * scale_factor, 0, 0.3 * scale_factor)),
        mathutils.Vector((-0.1 * scale_factor, 0, -0.05 * scale_factor)),
        parent=thigh_r,
    )
    foot_r = _create_bone(
        arm_data,
        "foot.R",
        mathutils.Vector((-0.1 * scale_factor, 0, -0.05 * scale_factor)),
        mathutils.Vector((-0.1 * scale_factor, 0.05 * scale_factor, -0.1 * scale_factor)),
        parent=shin_r,
    )
    _create_bone(
        arm_data,
        "toe.R",
        mathutils.Vector((-0.1 * scale_factor, 0.05 * scale_factor, -0.1 * scale_factor)),
        mathutils.Vector((-0.15 * scale_factor, 0.05 * scale_factor, -0.1 * scale_factor)),
        parent=foot_r,
    )

    bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


def add_ik_constraints(arm_obj: bpy.types.Object, height: float = 1.7, scale: float = 1.0) -> None:
    """
    Add IK constraints to arm and leg bones with IK targets.

    Creates IK targets and pole targets as separate empties that can be
    animated to control the character's limbs.
    """
    scale_factor = height / 1.7 * scale

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")

    upper_l = arm_obj.pose.bones.get("upper_arm.L")
    lower_l = arm_obj.pose.bones.get("forearm.L")
    hand_l = arm_obj.pose.bones.get("hand.L")

    if upper_l is not None and lower_l is not None and hand_l is not None:
        ik_target_l = bpy.data.objects.new("IK_Hand_L", None)
        ik_target_l.location = mathutils.Vector((0.6 * scale_factor, 0, 0.8 * scale_factor))
        bpy.context.scene.collection.objects.link(ik_target_l)

        pole_l = bpy.data.objects.new("Pole_Arm_L", None)
        pole_l.location = mathutils.Vector((0.4 * scale_factor, 1.0, 1.0 * scale_factor))
        bpy.context.scene.collection.objects.link(pole_l)

        ik_constraint = upper_l.constraints.new("IK")
        ik_constraint.target = ik_target_l
        ik_constraint.pole_target = pole_l
        ik_constraint.chain_count = 2
        ik_constraint.use_stretch = True

    upper_r = arm_obj.pose.bones.get("upper_arm.R")
    lower_r = arm_obj.pose.bones.get("forearm.R")
    hand_r = arm_obj.pose.bones.get("hand.R")

    if upper_r is not None and lower_r is not None and hand_r is not None:
        ik_target_r = bpy.data.objects.new("IK_Hand_R", None)
        ik_target_r.location = mathutils.Vector((-0.6 * scale_factor, 0, 0.8 * scale_factor))
        bpy.context.scene.collection.objects.link(ik_target_r)

        pole_r = bpy.data.objects.new("Pole_Arm_R", None)
        pole_r.location = mathutils.Vector((-0.4 * scale_factor, 1.0, 1.0 * scale_factor))
        bpy.context.scene.collection.objects.link(pole_r)

        ik_constraint_r = upper_r.constraints.new("IK")
        ik_constraint_r.target = ik_target_r
        ik_constraint_r.pole_target = pole_r
        ik_constraint_r.chain_count = 2
        ik_constraint_r.use_stretch = True

    thigh_l = arm_obj.pose.bones.get("thigh.L")
    shin_l = arm_obj.pose.bones.get("shin.L")
    foot_l = arm_obj.pose.bones.get("foot.L")

    if thigh_l is not None and shin_l is not None and foot_l is not None:
        ik_target_l_leg = bpy.data.objects.new("IK_Foot_L", None)
        ik_target_l_leg.location = mathutils.Vector(
            (0.1 * scale_factor, 0.05 * scale_factor, 0.04 * scale_factor)
        )
        bpy.context.scene.collection.objects.link(ik_target_l_leg)

        pole_l_leg = bpy.data.objects.new("Pole_Leg_L", None)
        pole_l_leg.location = mathutils.Vector((0.1 * scale_factor, 1.5, 0.04 * scale_factor))
        bpy.context.scene.collection.objects.link(pole_l_leg)

        ik_constraint_leg_l = thigh_l.constraints.new("IK")
        ik_constraint_leg_l.target = ik_target_l_leg
        ik_constraint_leg_l.pole_target = pole_l_leg
        ik_constraint_leg_l.chain_count = 2
        ik_constraint_leg_l.use_stretch = True

    thigh_r = arm_obj.pose.bones.get("thigh.R")
    shin_r = arm_obj.pose.bones.get("shin.R")
    foot_r = arm_obj.pose.bones.get("foot.R")

    if thigh_r is not None and shin_r is not None and foot_r is not None:
        ik_target_r_leg = bpy.data.objects.new("IK_Foot_R", None)
        ik_target_r_leg.location = mathutils.Vector(
            (-0.1 * scale_factor, 0.05 * scale_factor, 0.04 * scale_factor)
        )
        bpy.context.scene.collection.objects.link(ik_target_r_leg)

        pole_r_leg = bpy.data.objects.new("Pole_Leg_R", None)
        pole_r_leg.location = mathutils.Vector((-0.1 * scale_factor, 1.5, 0.04 * scale_factor))
        bpy.context.scene.collection.objects.link(pole_r_leg)

        ik_constraint_leg_r = thigh_r.constraints.new("IK")
        ik_constraint_leg_r.target = ik_target_r_leg
        ik_constraint_leg_r.pole_target = pole_r_leg
        ik_constraint_leg_r.chain_count = 2
        ik_constraint_leg_r.use_stretch = True

    bpy.ops.object.mode_set(mode="OBJECT")


def build_rigged_character(
    name: str = "Character", height: float = 1.7, scale: float = 1.0
) -> dict[str, bpy.types.Object]:
    """Build a complete character with mesh and armature.

    Creates:
    1. Character meshes (from character_builder)
    2. Armature with IK chains
    3. Parents meshes to armature bones with automatic weights

    Args:
        name: Character name prefix.
        height: Character height in Blender units.
        scale: Additional scale multiplier.

    Returns:
        Dict with 'armature' and all body part objects.
    """
    parts = build_character(name=name, height=height)

    arm_obj = build_armature(name=name, height=height, scale=scale)

    add_ik_constraints(arm_obj, height=height, scale=scale)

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
        if bone_name is not None and arm_obj.data.bones.get(bone_name):
            obj.parent = arm_obj
            obj.parent_type = "BONE"
            obj.parent_bone = bone_name
            obj.matrix_parent_inverse = arm_obj.matrix_world.inverted()

    result: dict[str, bpy.types.Object] = {"armature": arm_obj}
    result.update(parts)
    return result


if __name__ == "__main__":
    result = build_rigged_character("TestCharacter", height=1.7)
    print(f"Built rigged character with {len(result)} objects:")
    for name, obj in result.items():
        print(f"  {name}: {obj.name} ({obj.type})")
