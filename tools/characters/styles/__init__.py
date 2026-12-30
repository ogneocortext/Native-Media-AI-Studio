"""Character style builders.

Each subdirectory is one art style. Shared rigging/skinning/animation
infrastructure lives one level up in ``tools/characters/`` (house_rig,
skin_weights, idle_clip, inspect_glb, render_qa); a style directory holds
only what is specific to that look — palette contract, material model,
shading rules, and the builder script(s).

- ``anime_cel`` — cel-shaded / anime characters. Palette-as-data
  (``palette.py`` is the material contract the runtime toon-swap keys
  on), Principled+emission materials for GLB export, toon shading is
  applied at render time (Blender: tools/blender/builder.py
  create_toon_material; runtime: VisualizerCharacter toon swap).
- ``pbr`` — realistic PBR characters. Lives in ``tools/blender-rig/``
  (character_builder / character_materials / character_rigger /
  character_pose) because the gen3d backend service references it by
  path; treated as this style's home until a consumer-safe move lands.
"""
