#!/usr/bin/env python3
"""
Character materials for Blender 5.3 - PBR materials for character parts.

Creates principled BSDF materials suitable for stylized characters:
- Skin (subsurface scattering)
- Hair (specular, slightly rough)
- Clothes (matte, varied colors)
- Eyes (glassy, reflective)
- Shoes/boots (leather-like)
- Accessories (metal, fabric)

All materials use Principled BSDF with appropriate settings for
stylized character rendering. No external dependencies.
"""

from __future__ import annotations

import bpy


def _get_or_create_material(name: str) -> bpy.types.Material:
    """Get existing material or create new one."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
    return mat


def _setup_principled(
    material: bpy.types.Material,
    base_color: tuple[float, float, float, float] = (0.8, 0.8, 0.8, 1.0),
    roughness: float = 0.5,
    metallic: float = 0.0,
    subsurface: float = 0.0,
    subsurface_radius: tuple[float, float, float] = (1.0, 0.2, 0.1),
    emission: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0),
    emission_strength: float = 0.0,
    clearcoat: float = 0.0,
    clearcoat_roughness: float = 0.1,
    ior: float = 1.45,
    alpha: float = 1.0,
) -> None:
    """Configure a Principled BSDF shader node with given parameters."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links

    bsdf = nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.name = "Principled BSDF"

    output = nodes.get("Material Output")
    if output is None:
        output = nodes.new("ShaderNodeOutputMaterial")

    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Subsurface"].default_value = subsurface
    bsdf.inputs["Subsurface Radius"].default_value = subsurface_radius
    bsdf.inputs["Subsurface Color"].default_value = base_color
    bsdf.inputs["Emission"].default_value = emission
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    bsdf.inputs["Clearcoat"].default_value = clearcoat
    bsdf.inputs["Clearcoat Roughness"].default_value = clearcoat_roughness
    bsdf.inputs["IOR"].default_value = ior
    bsdf.inputs["Alpha"].default_value = alpha


def make_skin_material(name: str = "Skin_Mat") -> bpy.types.Material:
    """Create a PBR skin material with subsurface scattering."""
    mat = _get_or_create_material(name)
    _setup_principled(
        material=mat,
        base_color=(0.85, 0.65, 0.55, 1.0),
        roughness=0.55,
        metallic=0.0,
        subsurface=0.85,
        subsurface_radius=(1.2, 0.4, 0.2),
        emission=(0.0, 0.0, 0.0, 1.0),
        emission_strength=0.0,
        clearcoat=0.0,
        clearcoat_roughness=0.1,
        ior=1.4,
        alpha=1.0,
    )
    return mat


def make_hair_material(
    name: str = "Hair_Mat", color: tuple[float, float, float, float] = (0.1, 0.08, 0.05, 1.0)
) -> bpy.types.Material:
    """Create hair material with specular highlight."""
    mat = _get_or_create_material(name)
    _setup_principled(
        material=mat,
        base_color=color,
        roughness=0.3,
        metallic=0.1,
        subsurface=0.1,
        subsurface_radius=(0.5, 0.2, 0.1),
        emission=(0.0, 0.0, 0.0, 1.0),
        emission_strength=0.0,
        clearcoat=0.3,
        clearcoat_roughness=0.2,
        ior=1.55,
        alpha=1.0,
    )
    return mat


def make_clothing_material(
    name: str = "Clothing_Mat",
    color: tuple[float, float, float, float] = (0.2, 0.3, 0.5, 1.0),
    roughness: float = 0.8,
    metallic: float = 0.0,
) -> bpy.types.Material:
    """Create clothing material (matte fabric-like)."""
    mat = _get_or_create_material(name)
    _setup_principled(
        material=mat,
        base_color=color,
        roughness=roughness,
        metallic=metallic,
        subsurface=0.05,
        subsurface_radius=(0.5, 0.2, 0.1),
        emission=(0.0, 0.0, 0.0, 1.0),
        emission_strength=0.0,
        clearcoat=0.0,
        clearcoat_roughness=0.1,
        ior=1.45,
        alpha=1.0,
    )
    return mat


def make_eye_material(
    name: str = "Eye_Mat", color: tuple[float, float, float, float] = (0.2, 0.6, 1.0, 1.0)
) -> bpy.types.Material:
    """Create eye material with glossy, reflective look."""
    mat = _get_or_create_material(name)
    _setup_principled(
        material=mat,
        base_color=color,
        roughness=0.1,
        metallic=0.0,
        subsurface=0.0,
        subsurface_radius=(0.5, 0.2, 0.1),
        emission=(0.1, 0.15, 0.2, 1.0),
        emission_strength=0.3,
        clearcoat=0.8,
        clearcoat_roughness=0.05,
        ior=1.45,
        alpha=1.0,
    )
    return mat


def make_shoe_material(
    name: str = "Shoe_Mat", color: tuple[float, float, float, float] = (0.1, 0.1, 0.1, 1.0)
) -> bpy.types.Material:
    """Create shoe/boot material (leather-like)."""
    mat = _get_or_create_material(name)
    _setup_principled(
        material=mat,
        base_color=color,
        roughness=0.6,
        metallic=0.1,
        subsurface=0.0,
        subsurface_radius=(0.5, 0.2, 0.1),
        emission=(0.0, 0.0, 0.0, 1.0),
        emission_strength=0.0,
        clearcoat=0.2,
        clearcoat_roughness=0.3,
        ior=1.5,
        alpha=1.0,
    )
    return mat


def make_accessory_material(
    name: str = "Accessory_Mat",
    color: tuple[float, float, float, float] = (0.8, 0.8, 0.8, 1.0),
    metallic: float = 0.9,
) -> bpy.types.Material:
    """Create accessory material (metal, jewelry, etc.)."""
    mat = _get_or_create_material(name)
    _setup_principled(
        material=mat,
        base_color=color,
        roughness=0.2,
        metallic=metallic,
        subsurface=0.0,
        subsurface_radius=(0.5, 0.2, 0.1),
        emission=(0.0, 0.0, 0.0, 1.0),
        emission_strength=0.0,
        clearcoat=0.4,
        clearcoat_roughness=0.1,
        ior=1.8,
        alpha=1.0,
    )
    return mat


def apply_material(
    obj: bpy.types.Object, material: bpy.types.Material, slot_index: int = 0
) -> None:
    """Apply a material to an object, replacing or adding material slot."""
    if material is None:
        return
    if obj.data.materials:
        obj.data.materials[slot_index] = material
    else:
        obj.data.materials.append(material)


def apply_materials_to_character(
    parts: dict[str, bpy.types.Object], material_map: dict[str, bpy.types.Material] | None = None
) -> None:
    """Apply materials to character parts based on a mapping.

    Args:
        parts: Dict of object name -> Blender object (from build_character).
        material_map: Dict mapping part name to Material. If a part is not
            in the map, it keeps its existing material (or none).
    """
    default_mats = {
        "Head": make_skin_material("Skin_Mat"),
        "Torso": make_clothing_material("Body_Mat", color=(0.3, 0.4, 0.6, 1.0)),
        "UpperArm_L": make_skin_material("Skin_Arm_L"),
        "Forearm_L": make_skin_material("Skin_Forearm_L"),
        "Hand_L": make_skin_material("Skin_Hand_L"),
        "UpperArm_R": make_skin_material("Skin_Arm_R"),
        "Forearm_R": make_skin_material("Skin_Forearm_R"),
        "Hand_R": make_skin_material("Skin_Hand_R"),
        "UpperLeg_L": make_clothing_material("Pants_L", color=(0.15, 0.15, 0.25, 1.0)),
        "LowerLeg_L": make_clothing_material("Pants_L", color=(0.15, 0.15, 0.25, 1.0)),
        "Foot_L": make_shoe_material("Shoe_L", color=(0.05, 0.05, 0.1, 1.0)),
        "UpperLeg_R": make_clothing_material("Pants_R", color=(0.15, 0.15, 0.25, 1.0)),
        "LowerLeg_R": make_clothing_material("Pants_R", color=(0.15, 0.15, 0.25, 1.0)),
        "Foot_R": make_shoe_material("Shoe_R", color=(0.05, 0.05, 0.1, 1.0)),
    }

    for part_name, obj in parts.items():
        mat = material_map.get(part_name, default_mats.get(part_name))
        if mat is not None:
            apply_material(obj, mat)


if __name__ == "__main__":
    skin = make_skin_material("TestSkin")
    hair = make_hair_material("TestHair", color=(0.05, 0.05, 0.05, 1.0))
    clothes = make_clothing_material("TestClothes", color=(0.2, 0.4, 0.8, 1.0))
    eyes = make_eye_material("TestEyes", color=(0.3, 0.7, 1.0, 1.0))
    shoes = make_shoe_material("TestShoes", color=(0.05, 0.05, 0.05, 1.0))
    accessory = make_accessory_material("TestAccessory", color=(0.9, 0.9, 0.9, 1.0))

    print(f"Created {len([skin, hair, clothes, eyes, shoes, accessory])} materials:")
    for mat in [skin, hair, clothes, eyes, shoes, accessory]:
        mat_node = mat.node_tree.nodes["Principled BSDF"]
        print(f"  {mat.name}: {mat_node.inputs['Base Color'].default_value}")
