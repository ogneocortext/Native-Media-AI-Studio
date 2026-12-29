"""Blender tooling for the Native Media AI Studio.

Public surface (import the submodules directly):
    builder        - BlenderSceneBuilder (scene assembly, GLB import, rigging)
    lyrics_sync    - LyricsSyncMapper (beat-synced animation keyframes)
    frame_package  - frame packaging for render output
    tri_ladder     - triangle-ladder LOD generation

This package init is intentionally docstring-only: the submodules import
``bpy``, which exists only inside Blender. Eagerly importing them here made
``import tools.blender`` fail for every plain-Python consumer outside
Blender. Consumers import the submodule they need, e.g.
``from tools.blender.builder import BlenderSceneBuilder``.
"""
