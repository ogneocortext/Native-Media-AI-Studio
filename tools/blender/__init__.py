"""Blender tooling for the Native Media AI Studio.

Public surface:
    builder        - BlenderSceneBuilder (scene assembly, GLB import, rigging)
    lyrics_sync    - LyricsSyncMapper (beat-synced animation keyframes)
    frame_package  - frame packaging for render output
    tri_ladder     - triangle-ladder LOD generation
"""

from . import builder, frame_package, lyrics_sync, tri_ladder
from .builder import BlenderSceneBuilder
from .lyrics_sync import LyricsSyncMapper

__all__ = [
    "BlenderSceneBuilder",
    "LyricsSyncMapper",
    "builder",
    "frame_package",
    "lyrics_sync",
    "tri_ladder",
]
