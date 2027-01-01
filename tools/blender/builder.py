"""
Blender scene builder for music video generation.

Generates Blender Python scripts that create 3D scenes with:
- Stages/environments built from text prompts
- Characters with poseable rigs
- Props and scenery
- Beat-synced animation driven by audio analysis
- GPU rendering (Cycles CUDA / EEVEE real-time)

The generated scripts are executed via Blender MCP, which runs Blender's
Python API headlessly or with a live viewport.
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any

# Blender 5.x render engine name alias (BLENDER_EEVEE_NEXT is invalid in 5.3)
_ENGINE_ALIASES: dict[str, str] = {"BLENDER_EEVEE_NEXT": "BLENDER_EEVEE"}


def _render_engine_name(engine: str) -> str:
    """Map a render engine name to a valid 5.x enum value."""
    return _ENGINE_ALIASES.get(engine, engine)


# ---------------------------------------------------------------------------
# Blender 5.x compatibility layer (tools/blender/bpy_compat.py)
#
# The source is read at import time and prepended to every generated
# Blender script so it is self-contained when executed inside Blender's
# embedded Python (where ``import bpy_compat`` would not resolve).
# ---------------------------------------------------------------------------

_COMPAT_SOURCE: str | None = None


def _compat_source() -> str:
    global _COMPAT_SOURCE
    if _COMPAT_SOURCE is None:
        compat_path = Path(__file__).parent / "bpy_compat.py"
        source = compat_path.read_text(encoding="utf-8")
        # Strip lines that would break when embedded:
        # - "import bpy" — generated scripts already import it
        # - "from __future__ import annotations" — must be at file top
        lines = [
            line
            for line in source.splitlines()
            if line.strip() not in ("import bpy", "from __future__ import annotations")
        ]
        _COMPAT_SOURCE = "\n".join(lines)
    return _COMPAT_SOURCE


def compat_script(script: str) -> str:
    """Prepend the Blender 5.x compat layer to a generated Blender script.

    The returned script is self-contained: it defines compat wrappers
    (clear_color_ramp, glare_setup, principled_input, etc.) before the
    scene-building code, so it works on Blender 5.3.1 without any
    external module imports.
    """
    return _compat_source() + "\n\n" + script


class BlenderSceneBuilder:
    """Builds Blender Python scripts for music video scene generation."""

    def __init__(
        self,
        render_engine: str = "CYCLES",
        resolution: tuple[int, int] = (1920, 1080),
        fps: int = 24,
    ):
        self.render_engine = render_engine
        self.resolution = resolution
        self.fps = fps

    def clear_scene(self) -> str:
        """Generate code to clear the default scene and all orphan data blocks."""
        return compat_script(
            textwrap.dedent("""\
            import bpy
            bpy.ops.object.select_all(action='SELECT')
            bpy.ops.object.delete(use_global=False)
            for block in list(bpy.data.meshes):
                bpy.data.meshes.remove(block)
            for block in list(bpy.data.materials):
                bpy.data.materials.remove(block)
            for block in list(bpy.data.cameras):
                bpy.data.cameras.remove(block)
            for block in list(bpy.data.lights):
                bpy.data.lights.remove(block)
            for block in list(bpy.data.armatures):
                bpy.data.armatures.remove(block)
            for block in list(bpy.data.actions):
                bpy.data.actions.remove(block)
            for block in list(bpy.data.objects):
                if block.type not in {'CAMERA', 'LIGHT'}:
                    bpy.data.objects.remove(block, do_unlink=True)
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
            print("Scene cleared")
        """)
        )

    def setup_render_settings(
        self, engine: str | None = None, samples: int = 128, frame_end: int = 250
    ) -> str:
        """Generate code to configure GPU rendering."""
        engine = _render_engine_name(engine or self.render_engine)
        return compat_script(
            textwrap.dedent(f"""\
            import bpy
            scene = bpy.context.scene
            scene.render.engine = '{engine}'
            scene.render.resolution_x = {self.resolution[0]}
            scene.render.resolution_y = {self.resolution[1]}
            scene.render.fps = {self.fps}
            scene.render.image_settings.file_format = 'PNG'
            scene.render.image_settings.color_mode = 'RGBA'
            scene.render.image_settings.color_depth = '16'
            scene.render.filepath = "//render_frames/frame_####.png"
            scene.frame_start = 1
            scene.frame_end = {frame_end}

            if '{engine}' == 'CYCLES':
                scene.cycles.samples = {samples}
                scene.cycles.use_adaptive_sampling = True
                scene.cycles.adaptive_threshold = 0.01
                scene.cycles.device = 'GPU'
                prefs = bpy.context.preferences.addons.get('cycles')
                if prefs:
                    cprefs = prefs.preferences
                    cprefs.get_devices()
                    cprefs.compute_device_type = 'CUDA'
                    for device in cprefs.devices:
                        device.use = (device.type == 'CUDA')
                print("Cycles CUDA rendering configured")
            elif '{engine}' == 'BLENDER_EEVEE':
                if hasattr(scene.eevee, "taa_render_samples"):
                    scene.eevee.taa_render_samples = {samples}
                if hasattr(scene.eevee, "use_fast_gi"):
                    scene.eevee.use_fast_gi = True
                    scene.eevee.fast_gi_method = 'GLOBAL_ILLUMINATION'
                    scene.eevee.fast_gi_bias = 0.5
                if hasattr(scene.eevee, "use_gtao"):
                    scene.eevee.use_gtao = True
                if hasattr(scene.eevee, "use_bloom"):
                    scene.eevee.use_bloom = True
                if hasattr(scene.eevee, "use_raytracing"):
                    scene.eevee.use_raytracing = False
                print("EEVEE rendering configured")
        """)
        )

    def create_stage(self, stage_type: str = "concert") -> str:
        """Generate code to create a stage/environment."""
        stage_generators = {
            "concert": self._concert_stage,
            "abstract": self._abstract_stage,
            "nature": self._nature_stage,
            "urban": self._urban_stage,
            "space": self._space_stage,
            "stylized": self.create_stylized_stage,
            "anime": self.create_anime_stage,
        }
        generator = stage_generators.get(stage_type, self._abstract_stage)
        return generator()

    def _concert_stage(self) -> str:
        return compat_script(
            textwrap.dedent("""\
            import bpy
            import math

            bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
            floor = bpy.context.active_object
            floor.name = "StageFloor"
            mat = bpy.data.materials.new(name="Floor_Mat")
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes["Principled BSDF"]
            bsdf.inputs['Base Color'].default_value = (0.05, 0.05, 0.08, 1)
            bsdf.inputs['Roughness'].default_value = 0.3
            bsdf.inputs['Metallic'].default_value = 0.8
            floor.data.materials.append(mat)

            bpy.ops.mesh.primitive_plane_add(size=20, location=(0, -8, 5))
            wall = bpy.context.active_object
            wall.name = "BackWall"
            wall.rotation_euler = (math.radians(90), 0, 0)
            wmat = bpy.data.materials.new(name="Wall_Mat")
            wmat.use_nodes = True
            wmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.02, 0.02, 0.05, 1)
            wall.data.materials.append(wmat)

            bpy.ops.object.light_add(type='SPOT', location=(0, -5, 8))
            spot = bpy.context.active_object
            spot.name = "MainSpot"
            spot.data.energy = 1000
            spot.data.spot_size = math.radians(45)
            spot.data.spot_blend = 0.3
            spot.rotation_euler = (math.radians(70), 0, 0)

            for i, (x, color) in enumerate([(-5, (1, 0.1, 0.3)), (5, (0.1, 0.3, 1)), (0, (0.1, 1, 0.5))]):
                bpy.ops.object.light_add(type='AREA', location=(x, -3, 6))
                light = bpy.context.active_object
                light.name = f"Accent_{i}"
                light.data.energy = 300
                light.data.color = color
                light.data.size = 3
                light.rotation_euler = (math.radians(60), 0, 0)

            print("Concert stage created")
        """)
        )

    def _abstract_stage(self) -> str:
        return compat_script(
            textwrap.dedent("""\
            import bpy
            import math

            bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
            floor = bpy.context.active_object
            floor.name = "Floor"
            mat = bpy.data.materials.new(name="Floor_Mat")
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes["Principled BSDF"]
            bsdf.inputs['Base Color'].default_value = (0.01, 0.01, 0.02, 1)
            bsdf.inputs['Roughness'].default_value = 0.05
            bsdf.inputs['Metallic'].default_value = 1.0
            floor.data.materials.append(mat)

            for i in range(8):
                x = (i - 4) * 4
                bpy.ops.mesh.primitive_ico_sphere_add(radius=1.5, location=(x, -10 + (i % 3) * 2, 3 + (i % 4)))
                obj = bpy.context.active_object
                obj.name = f"Geo_{i}"
                m = bpy.data.materials.new(name=f"Geo_Mat_{i}")
                m.use_nodes = True
                hue = (i * 0.13) % 1.0
                import colorsys
                r, g, b = colorsys.hsv_to_rgb(hue, 0.8, 1.0)
                m.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (r, g, b, 1)
                m.node_tree.nodes["Principled BSDF"].inputs['Emission Color'].default_value = (r, g, b, 1)
                m.node_tree.nodes["Principled BSDF"].inputs['Emission Strength'].default_value = 0.5
                obj.data.materials.append(m)

            bpy.ops.object.light_add(type='AREA', location=(0, -5, 5))
            light = bpy.context.active_object
            light.name = "KeyLight"
            light.data.energy = 500
            light.data.size = 5
            light.rotation_euler = (math.radians(75), 0, 0)

            print("Abstract stage created")
        """)
        )

    def _nature_stage(self) -> str:
        return compat_script(
            textwrap.dedent("""\
            import bpy
            import math

            bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
            ground = bpy.context.active_object
            ground.name = "Ground"
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.subdivide(number_cuts=20)
            bpy.ops.object.mode_set(mode='OBJECT')
            mod = ground.modifiers.new(name="Displace", type='DISPLACE')
            tex = bpy.data.textures.new(name="TerrainTex", type='MARBLE')
            tex.noise_scale = 5.0
            mod.texture = tex
            mod.strength = 2.0
            gmat = bpy.data.materials.new(name="Ground_Mat")
            gmat.use_nodes = True
            gmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.1, 0.25, 0.05, 1)
            ground.data.materials.append(gmat)

            bpy.ops.object.light_add(type='SUN', location=(5, 5, 15))
            sun = bpy.context.active_object
            sun.name = "Sun"
            sun.data.energy = 5
            sun.rotation_euler = (math.radians(45), math.radians(15), math.radians(30))

            print("Nature stage created")
        """)
        )

    def _urban_stage(self) -> str:
        return compat_script(
            textwrap.dedent("""\
            import bpy
            import math
            import random

            bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
            floor = bpy.context.active_object
            floor.name = "Street"
            mat = bpy.data.materials.new(name="Asphalt_Mat")
            mat.use_nodes = True
            mat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.08, 0.08, 0.09, 1)
            mat.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.8
            floor.data.materials.append(mat)

            for row in range(3):
                for col in range(6):
                    x = (col - 3) * 5
                    y = -8 - row * 6
                    h = random.uniform(4, 12)
                    bpy.ops.mesh.primitive_cube_add(size=2, location=(x, y, h/2))
                    bldg = bpy.context.active_object
                    bldg.scale = (2, 2, h/2)
                    bldg.name = f"Building_{row}_{col}"
                    bmat = bpy.data.materials.new(name=f"Bldg_Mat_{row}_{col}")
                    bmat.use_nodes = True
                    bmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.1 + row*0.05, 0.1, 0.15, 1)
                    bldg.data.materials.append(bmat)

            for i in range(4):
                bpy.ops.object.light_add(type='AREA', location=((i-2)*6, -10, 3))
                light = bpy.context.active_object
                light.name = f"Neon_{i}"
                light.data.energy = 200
                import colorsys
                r, g, b = colorsys.hsv_to_rgb(i * 0.25, 1, 1)
                light.data.color = (r, g, b)
                light.data.size = 2

            print("Urban stage created")
        """)
        )

    def _space_stage(self) -> str:
        return compat_script(
            textwrap.dedent("""\
            import bpy
            import math
            import random

            bpy.ops.mesh.primitive_plane_add(size=50, location=(0, 0, 0))
            floor = bpy.context.active_object
            floor.name = "Void"
            mat = bpy.data.materials.new(name="Void_Mat")
            mat.use_nodes = True
            mat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.001, 0.001, 0.005, 1)
            mat.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.1
            mat.node_tree.nodes["Principled BSDF"].inputs['Metallic'].default_value = 0.9
            floor.data.materials.append(mat)

            for i in range(15):
                x = random.uniform(-10, 10)
                y = random.uniform(-10, 5)
                z = random.uniform(0, 8)
                bpy.ops.mesh.primitive_ico_sphere_add(radius=random.uniform(0.3, 2), location=(x, y, z))
                obj = bpy.context.active_object
                obj.name = f"Crystal_{i}"
                m = bpy.data.materials.new(name=f"Crystal_Mat_{i}")
                m.use_nodes = True
                hue = random.random()
                import colorsys
                r, g, b = colorsys.hsv_to_rgb(hue, 0.6, 1.0)
                m.node_tree.nodes["Principled BSDF"].inputs['Emission Color'].default_value = (r, g, b, 1)
                m.node_tree.nodes["Principled BSDF"].inputs['Emission Strength'].default_value = 2.0
                obj.data.materials.append(m)

            bpy.ops.object.light_add(type='SPOT', location=(0, -8, 5))
            spot = bpy.context.active_object
            spot.name = "RimLight"
            spot.data.energy = 2000
            spot.data.spot_size = math.radians(30)
            spot.data.color = (0.6, 0.8, 1.0)
            spot.rotation_euler = (math.radians(80), 0, 0)

            print("Space stage created")
        """)
        )

    def create_character(
        self, name: str = "Character", style: str = "pbr", toon_color: tuple | None = None
    ) -> str:
        """Generate code to create a poseable character.

        style="pbr" (default): generic mannequin with a Principled material —
        matches the tools/blender-rig realistic pipeline.
        style="anime_cel": same mannequin rig, but the body gets the Blender
        5.3 EEVEE toon material (create_toon_material, CONSTANT ramp) instead
        of Principled — pairs with stage="anime". This is a proxy; production
        anime characters come from tools/characters/styles/anime_cel/.
        toon_color overrides the default cel base color for anime_cel.
        """
        if style == "anime_cel":
            if toon_color is None:
                toon_color = self._anime_cel_base_color()
            body_mat_lines: list[str] = []
        else:
            toon_color = None
            body_mat_lines = [
                f'bmat = bpy.data.materials.new(name="{name}_Mat")',
                "bmat.use_nodes = True",
                "bmat.node_tree.nodes[\"Principled BSDF\"].inputs['Base Color']"
                ".default_value = (0.8, 0.6, 0.5, 1)",
                "body.data.materials.append(bmat)",
            ]
        # Lines carry no leading indent; the template's placeholder supplies
        # the first line's indent and "\n            " the rest, so dedent
        # still sees a uniform 12-space margin.
        body_mat_code = "\n            ".join(body_mat_lines)
        script = textwrap.dedent(f"""\
            import bpy
            import math

            bpy.ops.object.armature_add(location=(0, 0, 1))
            armature = bpy.context.active_object
            armature.name = "{name}_Rig"
            armature.data.display_type = 'STICK'

            bpy.context.view_layer.objects.active = armature
            bpy.ops.object.mode_set(mode='EDIT')
            bones = armature.data.edit_bones

            spine = bones.new("Spine")
            spine.head = (0, 0, 1.0)
            spine.tail = (0, 0, 1.4)

            chest = bones.new("Chest")
            chest.head = (0, 0, 1.4)
            chest.tail = (0, 0, 1.7)
            chest.parent = spine

            head = bones.new("Head")
            head.head = (0, 0, 1.7)
            head.tail = (0, 0, 1.9)
            head.parent = chest

            for side, sign in [("L", -1), ("R", 1)]:
                upper = bones.new(f"UpperArm_{{side}}")
                upper.head = (sign * 0.2, 0, 1.65)
                upper.tail = (sign * 0.5, 0, 1.5)
                upper.parent = chest

                lower = bones.new(f"LowerArm_{{side}}")
                lower.head = (sign * 0.5, 0, 1.5)
                lower.tail = (sign * 0.7, 0, 1.3)
                lower.parent = upper

            for side, sign in [("L", -1), ("R", 1)]:
                upper = bones.new(f"UpperLeg_{{side}}")
                upper.head = (sign * 0.1, 0, 1.0)
                upper.tail = (sign * 0.1, 0, 0.5)
                upper.parent = spine

                lower = bones.new(f"LowerLeg_{{side}}")
                lower.head = (sign * 0.1, 0, 0.5)
                lower.tail = (sign * 0.1, 0, 0.0)
                lower.parent = upper

            bpy.ops.object.mode_set(mode='OBJECT')

            bpy.ops.mesh.primitive_cylinder_add(radius=0.25, depth=1.4, location=(0, 0, 1.0))
            body = bpy.context.active_object
            body.name = "{name}_Body"
            {body_mat_code}

            body.select_set(True)
            armature.select_set(True)
            bpy.context.view_layer.objects.active = armature
            bpy.ops.object.parent_set(type='ARMATURE_AUTO')

            print(f"Character '{name}' created with rig")
        """)
        if style == "anime_cel":
            script += "\n" + self.create_toon_material(name=f"{name}_Toon", base_color=toon_color)
            script += textwrap.dedent(f"""\
                _body = bpy.data.objects.get("{name}_Body")
                _toon = bpy.data.materials.get("{name}_Toon")
                if _body is not None and _toon is not None:
                    _body.data.materials.clear()
                    _body.data.materials.append(_toon)
                print("Anime toon material assigned to {name}_Body")
            """)
        return compat_script(script)

    @staticmethod
    def _anime_cel_base_color() -> tuple[float, float, float, float]:
        """Default cel base color for the anime_cel mannequin.

        Reads the anime_cel palette registry (skin tone) when importable;
        falls back to a neutral tone so builder.py still works standalone.
        """
        try:
            from tools.characters.styles.anime_cel.palette import material_table

            return material_table()["skin"]
        except Exception:
            return (0.8, 0.6, 0.5, 1.0)

    def create_camera(
        self,
        location: tuple[float, float, float] = (0, -6, 2),
        target: tuple[float, float, float] = (0, 0, 1.5),
    ) -> str:
        """Generate code to create a camera with tracking constraint."""
        return compat_script(
            textwrap.dedent(f"""\
            import bpy
            import mathutils
            bpy.ops.object.camera_add(location={location})
            cam = bpy.context.active_object
            cam.name = "MainCamera"
            cam.data.lens = 35
            cam.data.clip_start = 0.1
            cam.data.clip_end = 100

            direction = mathutils.Vector({target}) - mathutils.Vector({location})
            rot_quat = direction.to_track_quat('-Z', 'Y')
            cam.rotation_euler = rot_quat.to_euler()

            bpy.context.scene.camera = cam
            print("Camera created at {location}")
        """)
        )

    def animate_to_beats(
        self, beat_times: list[float], intensity: float = 1.0, character_name: str = "Character"
    ) -> str:
        """Generate code to animate objects in sync with beat timestamps."""
        beats_json = json.dumps(beat_times)
        return compat_script(
            textwrap.dedent(f"""\
            import bpy
            import math

            beat_times = {beats_json}
            intensity = {intensity}
            fps = {self.fps}
            character_rig_name = "{character_name}_Rig"

            for obj in bpy.data.objects:
                if obj.type == 'LIGHT':
                    base_energy = obj.data.energy
                    for beat_time in beat_times:
                        frame = int(beat_time * fps)
                        obj.data.energy = base_energy * (1.5 + intensity)
                        obj.data.keyframe_insert(data_path="energy", frame=frame)
                        obj.data.energy = base_energy
                        obj.data.keyframe_insert(data_path="energy", frame=frame + 3)

                elif obj.name.startswith("Geo_") or obj.name.startswith("Crystal_"):
                    base_scale = obj.scale.copy()
                    for i, beat_time in enumerate(beat_times):
                        frame = int(beat_time * fps)
                        obj.scale = (base_scale.x * 1.2, base_scale.y * 1.2, base_scale.z * 0.8)
                        obj.keyframe_insert(data_path="scale", frame=frame)
                        obj.scale = base_scale
                        obj.keyframe_insert(data_path="scale", frame=frame + 4)
                        obj.rotation_euler.z += math.radians(15) * intensity
                        obj.keyframe_insert(data_path="rotation_euler", frame=frame + 2)

            rig = bpy.data.objects.get(character_rig_name)
            if rig and rig.type == 'ARMATURE':
                bpy.context.view_layer.objects.active = rig
                bpy.ops.object.mode_set(mode='POSE')
                for beat_time in beat_times:
                    frame = int(beat_time * fps)
                    for bone_name in ["UpperArm_L", "UpperArm_R"]:
                        bone = rig.pose.bones.get(bone_name)
                        if bone:
                            bone.rotation_euler.x = math.radians(-20) * intensity
                            bone.keyframe_insert(data_path="rotation_euler", frame=frame)
                            bone.rotation_euler.x = 0
                            bone.keyframe_insert(data_path="rotation_euler", frame=frame + 4)
                bpy.ops.object.mode_set(mode='OBJECT')

            print(f"Beat animation applied: {{len(beat_times)}} beats")
        """)
        )

    def add_lyrics_text(self, lyrics: list[dict[str, Any]]) -> str:
        """Generate code to add animated lyric text objects."""
        lyrics_json = json.dumps(lyrics)
        return compat_script(
            textwrap.dedent(f"""\
            import bpy

            lyrics_data = {lyrics_json}
            fps = {self.fps}

            for i, lyric in enumerate(lyrics_data):
                text = lyric.get("text", "")
                start_time = lyric.get("start", 0)
                end_time = lyric.get("end", start_time + 2)

                bpy.ops.object.text_add(location=(0, 0, 3))
                txt = bpy.context.active_object
                txt.name = f"Lyric_{{i}}"
                txt.data.body = text
                txt.data.size = 0.5
                txt.data.align_x = 'CENTER'

                mat = bpy.data.materials.new(name=f"Lyric_Mat_{{i}}")
                mat.use_nodes = True
                mat.node_tree.nodes["Principled BSDF"].inputs['Emission Color'].default_value = (1, 1, 1, 1)
                mat.node_tree.nodes["Principled BSDF"].inputs['Emission Strength'].default_value = 1.0
                txt.data.materials.append(mat)

                start_frame = int(start_time * fps)
                end_frame = int(end_time * fps)

                txt.hide_render = True
                txt.keyframe_insert(data_path="hide_render", frame=start_frame - 1)
                txt.hide_render = False
                txt.keyframe_insert(data_path="hide_render", frame=start_frame)
                txt.hide_render = False
                txt.keyframe_insert(data_path="hide_render", frame=end_frame - 1)
                txt.hide_render = True
                txt.keyframe_insert(data_path="hide_render", frame=end_frame)

            print(f"Added {{len(lyrics_data)}} lyric text objects")
        """)
        )

    def setup_compositor(self) -> str:
        """Generate code to setup the compositor for color grading and effects."""
        return compat_script(
            textwrap.dedent("""\
            import bpy
            scene = bpy.context.scene
            scene.render.use_compositing = True

            # Blender 5.3: compositing is a CompositorNodeTree assigned to
            # scene.compositing_node_group (scene.node_tree and
            # CompositorNodeComposite are gone; the group's output interface
            # + NodeGroupOutput node is the composite result).
            ng = bpy.data.node_groups.get("GradeCompositing")
            if ng is None:
                ng = bpy.data.node_groups.new("GradeCompositing", 'CompositorNodeTree')
            scene.compositing_node_group = ng
            nodes = ng.nodes
            links = ng.links
            nodes.clear()

            if not any(
                s.name == "Image" and s.in_out == "OUTPUT"
                for s in ng.interface.items_tree
            ):
                ng.interface.new_socket(
                    name="Image", in_out="OUTPUT", socket_type="NodeSocketColor"
                )

            render_layers = nodes.new('CompositorNodeRLayers')
            render_layers.location = (0, 0)

            glare = nodes.new('CompositorNodeGlare')
            glare.location = (200, 0)
            # 5.3 glare is socket-driven: Type/Quality/Threshold/Strength/Size
            try:
                glare.type = 'FOG_GLOW'
                glare.inputs['Quality'].default_value = 'High'
            except Exception:
                glare.inputs['Type'].default_value = 'Fog Glow'
            glare.inputs['Threshold'].default_value = 0.8
            glare.inputs['Strength'].default_value = 0.3

            color_balance = nodes.new('CompositorNodeColorBalance')
            color_balance.location = (400, 0)
            # Inputs: [2]Type(menu) [4]Lift(RGBA) [6]Gamma(RGBA) [8]Gain(RGBA)
            color_balance.inputs[2].default_value = 'Lift/Gamma/Gain'
            color_balance.inputs[4].default_value = (0.95, 0.95, 1.05, 1.0)
            color_balance.inputs[6].default_value = (1.0, 1.0, 1.0, 1.0)
            color_balance.inputs[8].default_value = (1.1, 1.0, 1.0, 1.0)

            vignette = nodes.new('CompositorNodeLensdist')
            vignette.location = (600, 0)
            vignette.inputs['Distortion'].default_value = 0.05
            vignette.inputs['Dispersion'].default_value = 0.02

            group_out = nodes.new("NodeGroupOutput")
            group_out.location = (800, 0)
            viewer = nodes.new('CompositorNodeViewer')
            viewer.location = (800, -200)

            links.new(render_layers.outputs['Image'], glare.inputs['Image'])
            links.new(glare.outputs['Image'], color_balance.inputs['Image'])
            links.new(color_balance.outputs['Image'], vignette.inputs['Image'])
            links.new(vignette.outputs['Image'], group_out.inputs['Image'])
            links.new(vignette.outputs['Image'], viewer.inputs['Image'])

            print("Compositor setup complete (glare + color grade + lens distortion)")
        """)
        )

    def create_toon_material(
        self,
        name: str = "Toon_Mat",
        base_color: tuple[float, float, float, float] = (0.8, 0.2, 0.2, 1.0),
        ramp_stops: list[tuple[float, tuple[float, float, float, float]]] | None = None,
        *,
        interpolation: str = "CONSTANT",
        specular: bool = True,
        shadow_softness: float = 0.0,
    ) -> str:
        """Generate code for a Blender 5.3 EEVEE toon/cel material.

        Uses the 5.3 EEVEE Material Lighting nodes correctly: Light
        Accumulation is the hub whose Shader output feeds the material
        output, and Light Evaluation / Shadow Raycast live inside its
        per-light input tree (the manual requires this — anywhere else
        they are not evaluated per light). Each scene light quantizes
        the toon ramp independently, so multi-light scenes keep their
        colors instead of collapsing to one combined ramp like the old
        Shader-to-RGB trick.

        Falls back to a plain emission ramp material if the 5.3 lighting
        nodes are unavailable (Cycles, older EEVEE).
        """
        stops = ramp_stops or [
            (0.0, (0.05, 0.05, 0.08, 1.0)),
            (0.45, (0.4, 0.4, 0.45, 1.0)),
            (0.75, (0.85, 0.85, 0.9, 1.0)),
            (1.0, (1.0, 1.0, 1.0, 1.0)),
        ]
        stops_json = json.dumps(stops)
        color_json = json.dumps(base_color)
        # Thin specular band for the anime "eye highlight" look. Only the
        # top of the glossy factor range produces light.
        spec_stops_json = json.dumps(
            [
                (0.0, (0.0, 0.0, 0.0, 1.0)),
                (0.8, (0.0, 0.0, 0.0, 1.0)),
                (0.85, (1.0, 1.0, 1.0, 1.0)),
                (1.0, (1.0, 1.0, 1.0, 1.0)),
            ]
        )
        spec_block = self._specular_block(spec_stops_json) if specular else "# Specular disabled"
        return compat_script(
            textwrap.dedent(f"""\
            import bpy

            mat = bpy.data.materials.new(name={name!r})
            mat.use_nodes = True
            tree = mat.node_tree
            nodes = tree.nodes
            links = tree.links
            nodes.clear()

            output = nodes.new('ShaderNodeOutputMaterial')
            output.location = (900, 0)

            try:
                # --- Blender 5.3 EEVEE Material Lighting nodes ---
                # Light Accumulation is the required hub: its Shader
                # output is the material surface, and every light-aware
                # node must feed one of its inputs.
                acc = nodes.new('ShaderNodeLightAccumulation')
                acc.location = (700, 0)

                # Diffuse term: per-light NdotL factor quantized by ramp.
                light_eval = nodes.new('ShaderNodeLightEvaluation')
                light_eval.mode = 'DIFFUSE'
                light_eval.location = (-400, 200)

                ramp = nodes.new('ShaderNodeValToRGB')
                ramp.location = (-200, 200)
                ramp.color_ramp.interpolation = '{interpolation}'
                # Blender 5.3: no .clear() on ColorRampElements — recreate
                # the node fresh so the ramp starts empty.
                nodes.remove(ramp)
                ramp = nodes.new('ShaderNodeValToRGB')
                ramp.location = (-200, 200)
                ramp.color_ramp.interpolation = '{interpolation}'
                {self._ramp_elements_code(stops_json, indent=16)}

                # Cel shadow: hard mask per light (0.0 = crisp toon shadow)
                shadow = nodes.new('ShaderNodeShadowRaycast')
                shadow.location = (-200, -100)
                shadow.inputs['Softness'].default_value = {shadow_softness}

                shadow_mix = nodes.new('ShaderNodeMixRGB')
                shadow_mix.blend_type = 'MULTIPLY'
                shadow_mix.inputs['Fac'].default_value = 1.0
                shadow_mix.location = (0, 200)

                links.new(light_eval.outputs['Factor'], ramp.inputs['Fac'])
                links.new(ramp.outputs['Color'], shadow_mix.inputs['Color2'])
                links.new(shadow.outputs['Color'], shadow_mix.inputs['Color1'])
                links.new(shadow_mix.outputs['Color'], acc.inputs['Diffuse Light'])

                # Albedo tint for the diffuse contribution
                base = nodes.new('ShaderNodeRGB')
                base.location = (-200, -300)
                base.outputs['Color'].default_value = {color_json}
                links.new(base.outputs['Color'], acc.inputs['Diffuse Color'])

                {spec_block}

                links.new(acc.outputs['Shader'], output.inputs['Surface'])
                print("Toon material built with Blender 5.3 Light Accumulation nodes")
            except Exception as exc:
                # Lighting nodes unavailable (Cycles / pre-5.3 EEVEE) —
                # plain emission toon shader fallback.
                nodes.clear()
                output = nodes.new('ShaderNodeOutputMaterial')
                output.location = (700, 0)

                emission = nodes.new('ShaderNodeEmission')
                emission.location = (500, 0)
                emission.inputs['Color'].default_value = {color_json}
                emission.inputs['Strength'].default_value = 1.0

                ramp = nodes.new('ShaderNodeValToRGB')
                ramp.location = (300, 0)
                ramp.color_ramp.interpolation = '{interpolation}'
                # Blender 5.3: no .clear() on ColorRampElements — recreate
                # the node fresh so the ramp starts empty.
                nodes.remove(ramp)
                ramp = nodes.new('ShaderNodeValToRGB')
                ramp.location = (300, 0)
                ramp.color_ramp.interpolation = '{interpolation}'
                {self._ramp_elements_code(stops_json, indent=16)}

                links.new(ramp.outputs['Color'], emission.inputs['Color'])
                links.new(emission.outputs['Emission'], output.inputs['Surface'])
                print(f"Toon material built (fallback: {{exc}})")

            print(f"Toon material '{name}' created")
        """)
        )

    def _specular_block(self, spec_stops_json: str) -> str:
        """Glossy-term node block for create_toon_material.

        First line carries no padding (the f-string placeholder supplies the
        indentation); every following line is padded to sit inside the
        generated ``try:`` block at the same level as its siblings.
        """
        pad = " " * 16
        head = [
            "# Glossy term: tight specular band for anime highlights",
            "glossy_eval = nodes.new('ShaderNodeLightEvaluation')",
            "glossy_eval.mode = 'GLOSSY'",
            "glossy_eval.inputs['Roughness'].default_value = 0.25",
            "glossy_eval.location = (-400, -200)",
            "",
            "spec_ramp = nodes.new('ShaderNodeValToRGB')",
            "spec_ramp.location = (-200, -200)",
            "spec_ramp.color_ramp.interpolation = 'CONSTANT'",
            # Blender 5.3: no .clear() on ColorRampElements
            "_spec_ramp_elems = spec_ramp.color_ramp.elements",
            "while len(_spec_ramp_elems) > 0:",
            "    _spec_ramp_elems.remove(_spec_ramp_elems[0])",
        ]
        tail = [
            "",
            "spec_shadow = nodes.new('ShaderNodeMixRGB')",
            "spec_shadow.blend_type = 'MULTIPLY'",
            "spec_shadow.inputs['Fac'].default_value = 1.0",
            "spec_shadow.location = (0, -200)",
            "",
            "links.new(glossy_eval.outputs['Factor'], spec_ramp.inputs['Fac'])",
            "links.new(spec_ramp.outputs['Color'], spec_shadow.inputs['Color2'])",
            "links.new(shadow.outputs['Color'], spec_shadow.inputs['Color1'])",
            "links.new(spec_shadow.outputs['Color'], acc.inputs['Glossy Light'])",
            "",
            "spec_color = nodes.new('ShaderNodeRGB')",
            "spec_color.location = (-200, -400)",
            "spec_color.outputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)",
            "links.new(spec_color.outputs['Color'], acc.inputs['Glossy Color'])",
        ]
        ramp = pad + self._ramp_elements_code(spec_stops_json, "spec_ramp", indent=16)
        out = [head[0]] + [(pad + line) if line else "" for line in head[1:]]
        out += [ramp] + [(pad + line) if line else "" for line in tail]
        return "\n".join(out)

    def _ramp_elements_code(self, stops_json: str, var: str = "ramp", indent: int = 12) -> str:
        """Generate the color_ramp element population block for a toon material.

        The first line is emitted without padding — the call site supplies
        the indentation for it via the placeholder's own position. The
        remaining lines are padded by ``indent`` spaces to match.
        """
        pad = " " * indent
        lines = [
            f"stops = {stops_json}",
            f"{pad}for pos, rgba in stops:",
            f"{pad}    elem = {var}.color_ramp.elements.new(pos)",
            f"{pad}    elem.color = rgba",
        ]
        return "\n".join(lines)

    def create_stylized_stage(self) -> str:
        """Generate code for a stylized/toon concert stage using 5.3 EEVEE nodes."""
        return compat_script(
            textwrap.dedent("""\
            import bpy
            import math

            # Floor with toon material
            bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
            floor = bpy.context.active_object
            floor.name = "StageFloor"
            mat = bpy.data.materials.new(name="Floor_Toon")
            mat.use_nodes = True
            bsdf = mat.node_tree.nodes.get('Principled BSDF')
            bsdf.inputs['Base Color'].default_value = (0.05, 0.05, 0.08, 1)
            bsdf.inputs['Roughness'].default_value = 0.3
            floor.data.materials.append(mat)

            # Back wall
            bpy.ops.mesh.primitive_plane_add(size=20, location=(0, -8, 5))
            wall = bpy.context.active_object
            wall.name = "BackWall"
            wall.rotation_euler = (math.radians(90), 0, 0)
            wmat = bpy.data.materials.new(name="Wall_Toon")
            wmat.use_nodes = True
            wmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.02, 0.02, 0.05, 1)
            wall.data.materials.append(wmat)

            # Key light + accent lights
            bpy.ops.object.light_add(type='SPOT', location=(0, -5, 8))
            spot = bpy.context.active_object
            spot.name = "MainSpot"
            spot.data.energy = 1500
            spot.data.spot_size = math.radians(45)
            spot.rotation_euler = (math.radians(70), 0, 0)

            for i, (x, color) in enumerate([(-5, (1, 0.1, 0.3)), (5, (0.1, 0.3, 1)), (0, (0.1, 1, 0.5))]):
                bpy.ops.object.light_add(type='AREA', location=(x, -3, 6))
                light = bpy.context.active_object
                light.name = f"Accent_{i}"
                light.data.energy = 400
                light.data.color = color
                light.data.size = 3
                light.rotation_euler = (math.radians(60), 0, 0)

            print("Stylized stage created (5.3 EEVEE toon lighting ready)")
        """)
        )

    def setup_freestyle(
        self,
        line_color: tuple[float, float, float] = (0.05, 0.05, 0.08),
        line_thickness: float = 1.5,
    ) -> str:
        """Generate code to enable Freestyle line art for anime-style outlines.

        Freestyle is the single most important visual element for anime renders —
        it draws clean, consistent outlines around objects that give the
        characteristic hand-drawn look. Without it, 3D renders look like generic
        CG regardless of shading.

        Uses Blender's built-in Freestyle module (no external addon needed).
        """
        return compat_script(
            textwrap.dedent(f"""\
            import bpy

            scene = bpy.context.scene

            # Master switch + per-view-layer enable (both exist in 2.8+)
            scene.render.use_freestyle = True
            view_layer = bpy.context.view_layer
            view_layer.use_freestyle = True

            fs = view_layer.freestyle_settings
            if not fs.linesets:
                lineset = fs.linesets.new("Anime_Outlines")
            else:
                lineset = fs.linesets[0]

            # Edge-type selection: silhouettes, creases, borders, contours.
            lineset.select_silhouette = True
            lineset.select_crease = True
            lineset.select_border = True
            lineset.select_contour = True
            lineset.select_external_contour = True
            lineset.select_material_boundary = False

            # Line style: clean, consistent anime outlines
            ls = lineset.linestyle
            ls.color = {line_color}
            ls.thickness = {line_thickness}
            ls.caps = 'ROUND'
            ls.use_chaining = True

            # Slight hand-drawn thickness variation (sketchy line weight)
            try:
                noise = ls.thickness_modifiers.new('NOISE')
                noise.amplitude = 1.0
                noise.frequency = 0.8
            except Exception:
                pass

            print(f"Freestyle enabled: line_color={line_color}, thickness={line_thickness}")
        """)
        )

    def setup_anime_compositor(self) -> str:
        """Generate code for an anime-style compositor chain.

        Anime color grading characteristics:
        - Slightly lifted blacks (crushed shadows look cheap)
        - Boosted saturation (anime is vibrant)
        - Warm highlights, cool shadows (color contrast)
        - Subtle bloom/glow for light sources
        - Mild chromatic aberration at edges (lens character)

        Blender 5.3 API: uses CompositorNodeTree assigned to
        scene.compositing_node_group (scene.node_tree was removed).
        """
        return compat_script(
            textwrap.dedent("""\
            import bpy

            scene = bpy.context.scene
            scene.render.use_compositing = True

            # Blender 5.3: compositing uses a separate CompositorNodeTree
            # assigned to scene.compositing_node_group (scene.node_tree was
            # removed; deprecated for removal in 6.0). The composite result
            # is the group's OUTPUT interface socket fed by NodeGroupOutput —
            # CompositorNodeViewer is backdrop preview only.
            ng = bpy.data.node_groups.get("AnimeCompositing")
            if ng is None:
                ng = bpy.data.node_groups.new("AnimeCompositing", 'CompositorNodeTree')
            scene.compositing_node_group = ng
            nodes = ng.nodes
            links = ng.links
            nodes.clear()

            if not any(
                s.name == "Image" and s.in_out == "OUTPUT"
                for s in ng.interface.items_tree
            ):
                ng.interface.new_socket(
                    name="Image", in_out="OUTPUT", socket_type="NodeSocketColor"
                )

            render_layers = nodes.new('CompositorNodeRLayers')
            render_layers.location = (0, 0)

            # Color balance: lift blacks slightly, warm highlights
            color_balance = nodes.new('CompositorNodeColorBalance')
            color_balance.location = (200, 0)
            # Inputs: [0]Image [1]Factor [2]Type [3]Lift(V) [4]Lift(RGBA)
            #         [5]Gamma(V) [6]Gamma(RGBA) [7]Gain(V) [8]Gain(RGBA)
            color_balance.inputs[2].default_value = 'Lift/Gamma/Gain'
            color_balance.inputs[4].default_value = (0.98, 0.97, 1.0, 1.0)   # cool shadows
            color_balance.inputs[6].default_value = (1.05, 1.02, 1.0, 1.0)   # neutral mids
            color_balance.inputs[8].default_value = (1.1, 1.05, 1.0, 1.0)     # warm highlights

            # Hue/saturation: anime is vibrant but not neon
            hue_sat = nodes.new('CompositorNodeHueSat')
            hue_sat.location = (400, 0)
            hue_sat.inputs['Saturation'].default_value = 1.15

            # Glare: soft bloom for light sources (anime glow).
            # 5.3 glare is socket-driven — no glare_type/mix/threshold props.
            glare = nodes.new('CompositorNodeGlare')
            glare.location = (600, 0)
            try:
                glare.type = 'FOG_GLOW'
                glare.inputs['Quality'].default_value = 'High'
            except Exception:
                glare.inputs['Type'].default_value = 'Fog Glow'
            glare.inputs['Threshold'].default_value = 0.85
            glare.inputs['Strength'].default_value = 0.25
            glare.inputs['Size'].default_value = 8.0

            # Bloom blend: CompositorNodeMixRGB is gone — ShaderNodeMix with
            # data_type='RGBA' + blend_type='SCREEN' is the replacement.
            # Color A/B sockets are inputs[6]/[7] (float/vector slots disabled).
            bloom_mix = nodes.new('ShaderNodeMix')
            bloom_mix.data_type = 'RGBA'
            bloom_mix.blend_type = 'SCREEN'
            bloom_mix.inputs[0].default_value = 0.3
            bloom_mix.location = (750, -100)
            mix_a = next((i for i in bloom_mix.inputs if i.name == 'A' and i.bl_idname == 'NodeSocketColor'), None)
            mix_b = next((i for i in bloom_mix.inputs if i.name == 'B' and i.bl_idname == 'NodeSocketColor'), None)
            mix_out = next((o for o in bloom_mix.outputs if o.bl_idname == 'NodeSocketColor'), None)
            if mix_a is None or mix_b is None or mix_out is None:
                raise RuntimeError("ShaderNodeMix missing expected color sockets (A/B/Image out)")

            group_out = nodes.new("NodeGroupOutput")
            group_out.location = (900, 0)
            viewer = nodes.new('CompositorNodeViewer')
            viewer.location = (900, -200)
            viewer_bloom = nodes.new('CompositorNodeViewer')
            viewer_bloom.location = (900, -400)

            # Main chain: RLayers → ColorBalance → HueSat → graded image.
            # Bloom: graded → Glare → SCREEN-mixed back over graded → output.
            links.new(render_layers.outputs['Image'], color_balance.inputs['Image'])
            links.new(color_balance.outputs['Image'], hue_sat.inputs['Image'])
            links.new(hue_sat.outputs['Image'], mix_a)
            links.new(hue_sat.outputs['Image'], glare.inputs['Image'])
            links.new(glare.outputs['Image'], mix_b)
            links.new(mix_out, group_out.inputs['Image'])
            links.new(mix_out, viewer.inputs['Image'])
            links.new(glare.outputs['Image'], viewer_bloom.inputs['Image'])

            print("Anime compositor chain built (color balance + saturation + bloom)")
        """)
        )

    def setup_anime_eevee(self) -> str:
        """Generate code for EEVEE settings optimized for anime/stylized rendering.

        Anime EEVEE settings:
        - Contact shadows for clean contact areas (prevents floating objects)
        - Higher AA samples for clean lines (critical with Freestyle)
        - Screen space reflections off (anime doesn't need realistic reflections)
        - Bloom enabled for light glow
        - Ambient occlusion at moderate strength
        """
        return compat_script(
            textwrap.dedent("""\
            import bpy

            scene = bpy.context.scene
            scene.render.engine = 'BLENDER_EEVEE'
            # taa_render_samples/taa_samples exist on SceneEEVEE but guard
            # anyway — EEVEE Next renamed several sampling properties.
            if hasattr(scene.eevee, "taa_render_samples"):
                scene.eevee.taa_render_samples = 64
            if hasattr(scene.eevee, "taa_samples"):
                scene.eevee.taa_samples = 16

            # Contact shadows: essential for anime (objects shouldn't float)
            if hasattr(scene.eevee, "use_contact_shadows"):
                scene.eevee.use_contact_shadows = True
                scene.eevee.contact_shadow_distance = 1.0
                scene.eevee.contact_shadow_bias = 0.25
                scene.eevee.contact_shadow_normal_bias = 0.1

            # Screen space reflections off — anime uses stylized lighting.
            # EEVEE Next replaced SSR with ray-traced reflections, so kill
            # both paths (all hasattr-guarded for older EEVEE).
            if hasattr(scene.eevee, "use_screen_space_reflections"):
                scene.eevee.use_screen_space_reflections = False
            if hasattr(scene.eevee, "use_raytracing"):
                scene.eevee.use_raytracing = False

            # Ambient occlusion for depth
            if hasattr(scene.eevee, "use_gtao"):
                scene.eevee.use_gtao = True
                scene.eevee.gtao_distance = 1.5
                scene.eevee.gtao_factor = 1.0

            # Bloom for light glow
            if hasattr(scene.eevee, "use_bloom"):
                scene.eevee.use_bloom = True
                scene.eevee.bloom_intensity = 0.05
                scene.eevee.bloom_radius = 3.5
                scene.eevee.bloom_threshold = 0.85
                scene.eevee.bloom_color = (1.0, 0.95, 0.9)

            # Fast GI for indirect light
            if hasattr(scene.eevee, "use_fast_gi"):
                scene.eevee.use_fast_gi = True
                scene.eevee.fast_gi_method = 'GLOBAL_ILLUMINATION'
                scene.eevee.fast_gi_bias = 0.5

            print("EEVEE anime settings applied (contact shadows, no SSR, bloom, AO)")
        """)
        )

    def setup_anime_lighting(self, character_z: float = 1.5) -> str:
        """Generate code for anime-style character lighting.

        Anime lighting setup:
        - Key light: main illumination from front-top
        - Fill light: soft, fills shadows (prevents crushed blacks)
        - Rim light: back edge light for character separation (critical for anime)
        - All lights use warm/cool color contrast for visual interest
        """
        return compat_script(
            textwrap.dedent(f"""\
            import bpy
            import math

            # Remove existing lights to avoid conflicts
            bpy.ops.object.select_all(action='DESELECT')
            for obj in bpy.context.scene.objects:
                if obj.type == 'LIGHT':
                    obj.select_set(True)
            bpy.ops.object.delete()

            # Key light: front-top, main illumination
            bpy.ops.object.light_add(type='SUN', location=(3, -3, 6))
            key = bpy.context.active_object
            key.name = "Anime_Key"
            key.data.energy = 3.0
            key.data.color = (1.0, 0.98, 0.92)  # warm sunlight
            key.rotation_euler = (math.radians(45), math.radians(-30), 0)

            # Fill light: soft, opposite side
            bpy.ops.object.light_add(type='AREA', location=(-4, -2, 3))
            fill = bpy.context.active_object
            fill.name = "Anime_Fill"
            fill.data.energy = 1.0
            fill.data.color = (0.9, 0.95, 1.0)  # cool fill
            fill.data.size = 4
            fill.rotation_euler = (math.radians(30), math.radians(45), 0)

            # Rim light: back edge light for character separation
            bpy.ops.object.light_add(type='SPOT', location=(0, 4, {character_z + 1}))
            rim = bpy.context.active_object
            rim.name = "Anime_Rim"
            rim.data.energy = 8.0
            rim.data.color = (1.0, 0.6, 0.4)  # warm rim
            rim.data.spot_size = math.radians(60)
            rim.data.spot_blend = 0.5
            rim.rotation_euler = (math.radians(135), 0, 0)

            # World: subtle environment light
            # world.use_nodes is deprecated in 5.3 (removed in 6.0) — World
            # always has a node tree now.
            world = bpy.context.scene.world
            bg = world.node_tree.nodes.get('Background')
            if bg:
                bg.inputs['Color'].default_value = (0.1, 0.1, 0.15, 1)
                bg.inputs['Strength'].default_value = 0.5

            print("Anime lighting setup complete (key + fill + rim)")
        """)
        )

    def setup_anime_camera(
        self, *, dof_enabled: bool = True, dof_distance: float = 5.0, fov_degrees: float = 35.0
    ) -> str:
        """Generate code for anime-style camera settings.

        Always (re)configures the active camera — removes any tracking
        constraint from a prior create_camera() call and sets anime
        position, rotation, lens, and DOF.
        """
        return compat_script(
            textwrap.dedent(f"""\
            import bpy
            import math

            scene = bpy.context.scene

            # Ensure a camera exists
            cam = scene.camera
            if cam is None or cam.type != 'CAMERA':
                bpy.ops.object.camera_add(location=(0, -10, 5))
                cam = bpy.context.active_object
                cam.name = "AnimeCamera"
                scene.camera = cam

            # Remove any tracking constraint from create_camera() so our
            # Euler rotation isn't overridden.
            for c in list(cam.constraints):
                cam.constraints.remove(c)

            cam.location = (0, -10, 5)
            cam.rotation_euler = (math.radians(30), 0, math.radians(15))
            cam.data.lens = 50  # 50mm equivalent
            cam.data.sensor_width = 36

            # Convert FOV to focal length if FOV specified
            fov_rad = math.radians({fov_degrees})
            if fov_rad > 0:
                cam.data.lens = (36 / 2) / math.tan(fov_rad / 2)

            # Depth of field: anime uses shallow DOF for cinematic shots.
            # Focus distance matches camera-to-subject distance (~9 units).
            cam.data.dof.use_dof = {dof_enabled}
            if {dof_enabled}:
                cam.data.dof.focus_distance = 9.0
                cam.data.dof.aperture_fstop = 4.0
                cam.data.dof.aperture_blades = 6

            print(f"Anime camera set: FOV={fov_degrees}°, DOF={dof_enabled}, distance=9.0")
        """)
        )

    def create_anime_material(self, material_type: str = "skin", name: str | None = None) -> str:
        """Generate code for anime-style material presets.

        Types:
        - 'skin': Subsurface scattering, soft specular, warm tone
        - 'hair': Glossy, sharp specular, tinted
        - 'eye': High specular, refractive, reflective highlights
        - 'cloth': Matte, low specular, flat color
        - 'metal': Sharp reflections, high specular

        Values are baked in at builder time — no runtime conditionals
        in the generated Blender script.
        """
        mat_name = name or f"Anime_{material_type.capitalize()}_Mat"

        # Material presets baked at builder time
        presets = {
            "skin": {
                "base_color": (1.0, 0.85, 0.8, 1),
                "subsurface": 0.15,
                "subsurface_radius": (0.1, 0.05, 0.03),
                "roughness": 0.4,
                "specular_ior_level": 0.45,
            },
            "hair": {
                "base_color": (0.15, 0.1, 0.05, 1),
                "roughness": 0.2,
                "specular_ior_level": 0.9,
                "coat": 0.5,
                "coat_roughness": 0.1,
            },
            "eye": {
                "base_color": (0.2, 0.4, 0.9, 1),
                "roughness": 0.05,
                "specular_ior_level": 1.45,
                "transmission": 0.1,
                "coat": 1.0,
                "coat_roughness": 0.0,
            },
            "cloth": {
                "base_color": (0.3, 0.4, 0.6, 1),
                "roughness": 0.9,
                "specular_ior_level": 0.3,
            },
            "metal": {
                "base_color": (0.8, 0.8, 0.9, 1),
                "metallic": 1.0,
                "roughness": 0.2,
                "specular_ior_level": 1.0,
            },
        }
        p = presets.get(material_type, presets["skin"])

        # Build property-setting lines
        lines = [
            f"bsdf.inputs['Base Color'].default_value = {p['base_color']!r}",
            f"bsdf.inputs['Roughness'].default_value = {p.get('roughness', 0.5)}",
            f"bsdf.inputs['Specular IOR Level'].default_value = {p.get('specular_ior_level', 0.5)}",
        ]
        if "subsurface" in p:
            lines.extend(
                (
                    # 5.3 Principled: 'Subsurface Weight'/'Radius'/'Scale' —
                    # there is no 'Subsurface' or 'Subsurface Color' input.
                    f"bsdf.inputs['Subsurface Weight'].default_value = {p['subsurface']}",
                    f"bsdf.inputs['Subsurface Radius'].default_value = {p['subsurface_radius']!r}",
                )
            )
        if "metallic" in p:
            lines.append(f"bsdf.inputs['Metallic'].default_value = {p['metallic']}")
        if "coat" in p:
            lines.extend(
                (
                    f"bsdf.inputs['Coat Weight'].default_value = {p['coat']}",
                    f"bsdf.inputs['Coat Roughness'].default_value = {p['coat_roughness']}",
                )
            )
        if "transmission" in p:
            lines.append(f"bsdf.inputs['Transmission Weight'].default_value = {p['transmission']}")

        props_code = "\n            ".join(lines)

        return compat_script(
            textwrap.dedent(f"""\
            import bpy

            mat = bpy.data.materials.new(name={mat_name!r})
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            links = mat.node_tree.links
            nodes.clear()

            output = nodes.new('ShaderNodeOutputMaterial')
            output.location = (600, 0)

            bsdf = nodes.new('ShaderNodeBsdfPrincipled')
            bsdf.location = (300, 0)

            {props_code}

            links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
            print(f"Anime {material_type} material created: {mat_name}")
        """)
        )

    def create_anime_stage(self) -> str:
        """Generate code for an anime-style stage (geometry + lighting).

        Builds the toon stage floor/wall, a simple head+body character
        subject, and the key/fill/rim anime light rig. The rest of the
        anime pipeline -- EEVEE settings, Freestyle outlines, compositor
        grade, camera -- is assembled by build_full_scene() when
        stage="anime".
        """
        return compat_script(
            textwrap.dedent("""\
            import bpy
            import math

            # --- Stage geometry (toon stage) ---
            bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
            floor = bpy.context.active_object
            floor.name = "StageFloor"
            fmat = bpy.data.materials.new(name="Floor_Toon")
            fmat.use_nodes = True
            fmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.05, 0.05, 0.08, 1)
            fmat.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.3
            floor.data.materials.append(fmat)

            bpy.ops.mesh.primitive_plane_add(size=20, location=(0, -8, 5))
            wall = bpy.context.active_object
            wall.name = "BackWall"
            wall.rotation_euler = (math.radians(90), 0, 0)
            wmat = bpy.data.materials.new(name="Wall_Toon")
            wmat.use_nodes = True
            wmat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.02, 0.02, 0.05, 1)
            wmat.node_tree.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.3
            wall.data.materials.append(wmat)

            # --- Focal subject: simple anime character (head + body) ---
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.4, location=(0, -2, 1.45))
            head = bpy.context.active_object
            head.name = "Character_Head"

            bpy.ops.mesh.primitive_cylinder_add(radius=0.3, depth=1.3, location=(0, -2, 0.75))
            body = bpy.context.active_object
            body.name = "Character_Body"

            # Hair (flattened sphere cap over the head)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.42, location=(0, -2, 1.55))
            hair = bpy.context.active_object
            hair.name = "Character_Hair"
            hair.scale = (1.0, 1.0, 0.6)

            # Eyes (two small spheres on the face)
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, location=(-0.12, -2.32, 1.5))
            eye_l = bpy.context.active_object
            eye_l.name = "Character_Eye_L"
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, location=(0.12, -2.32, 1.5))
            eye_r = bpy.context.active_object
            eye_r.name = "Character_Eye_R"

            # Assign materials (created as separate script steps before stage)
            _head = bpy.data.objects.get("Character_Head")
            _body = bpy.data.objects.get("Character_Body")
            _hair = bpy.data.objects.get("Character_Hair")
            _eye_l = bpy.data.objects.get("Character_Eye_L")
            _eye_r = bpy.data.objects.get("Character_Eye_R")
            _skin = bpy.data.materials.get("Anime_Skin_Mat")
            _cloth = bpy.data.materials.get("Anime_Cloth_Mat")
            _hairmat = bpy.data.materials.get("Anime_Hair_Mat")
            _eyemat = bpy.data.materials.get("Anime_Eye_Mat")
            if _head is not None and _skin is not None:
                _head.data.materials.clear()
                _head.data.materials.append(_skin)
            if _body is not None and _cloth is not None:
                _body.data.materials.clear()
                _body.data.materials.append(_cloth)
            if _hair is not None and _hairmat is not None:
                _hair.data.materials.clear()
                _hair.data.materials.append(_hairmat)
            for _e in (_eye_l, _eye_r):
                if _e is not None and _eyemat is not None:
                    _e.data.materials.clear()
                    _e.data.materials.append(_eyemat)

            # --- Anime lighting ---
            bpy.ops.object.light_add(type='SUN', location=(3, -3, 6))
            key = bpy.context.active_object
            key.name = "Anime_Key"
            key.data.energy = 3.0
            key.data.color = (1.0, 0.98, 0.92)
            key.rotation_euler = (math.radians(45), math.radians(-30), 0)

            bpy.ops.object.light_add(type='AREA', location=(-4, -2, 3))
            fill = bpy.context.active_object
            fill.name = "Anime_Fill"
            fill.data.energy = 1.0
            fill.data.color = (0.9, 0.95, 1.0)
            fill.data.size = 4
            fill.rotation_euler = (math.radians(30), math.radians(45), 0)

            bpy.ops.object.light_add(type='SPOT', location=(0, 4, 3))
            rim = bpy.context.active_object
            rim.name = "Anime_Rim"
            rim.data.energy = 8.0
            rim.data.color = (1.0, 0.6, 0.4)
            rim.data.spot_size = math.radians(60)
            rim.data.spot_blend = 0.5
            rim.rotation_euler = (math.radians(135), 0, 0)

            # World: subtle environment light
            world = bpy.context.scene.world
            bg = world.node_tree.nodes.get('Background')
            if bg:
                bg.inputs['Color'].default_value = (0.1, 0.1, 0.15, 1)
                bg.inputs['Strength'].default_value = 0.5

            print("Anime stage created (full pipeline ready)")
        """)
        )

    def render_animation(
        self,
        output_path: str = "//output/renders",
        frame_end: int | None = None,
        scene_name: str = "scene",
    ) -> str:
        """Generate code to render the animation.

        Writes into ``output/`` so the media-library scanner picks the
        frames up automatically. The per-frame name uses ``scene_name``
        (not ``frame_####``) so the scanner's frame-sequence exclusion
        regex does not drop the frames as pipeline intermediates.

        Args:
            output_path: Directory for rendered frames, relative to the
                project root (Blender ``//`` prefix is applied by the
                generated script). Defaults to ``output/renders`` so the
                scanner covers it.
            frame_end: Last frame to render (defaults to the scene's
                existing ``frame_end``).
            scene_name: Prefix baked into each frame filename, e.g.
                ``anime`` or ``hero_dj``. Produces
                ``anime_0001.png``, ``anime_0002.png``...
        """
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in scene_name)
        frame_end_code = f"bpy.context.scene.frame_end = {frame_end}" if frame_end else ""
        return compat_script(
            textwrap.dedent(f"""\
            import bpy
            import json
            import os

            scene = bpy.context.scene
            scene.render.filepath = "{output_path}//{safe_name}_####.png"
            {frame_end_code}

            output_dir = bpy.path.abspath("{output_path}")
            os.makedirs(output_dir, exist_ok=True)

            # Write a sidecar so the media library can display render
            # metadata (engine, samples, stage, frame range) and filter
            # renders by it.
            try:
                _samples = scene.eevee.taa_render_samples
            except Exception:
                _samples = None
            sidecar = {{
                "source": "blender",
                "producer": "headless_render",
                "engine": scene.render.engine,
                "samples": _samples,
                "frame_start": scene.frame_start,
                "frame_end": scene.frame_end,
                "fps": scene.render.fps,
                "resolution_x": scene.render.resolution_x,
                "resolution_y": scene.render.resolution_y,
                "stage": "{scene_name}",
            }}
            sidecar_path = os.path.join(output_dir, "{safe_name}_render_meta.json")
            with open(sidecar_path, "w", encoding="utf-8") as f:
                json.dump(sidecar, f, indent=2)

            print(f"Rendering to: {{output_dir}}")
            print(f"Frames: {{scene.frame_start}} to {{scene.frame_end}}")
            bpy.ops.render.render(animation=True)
            print("Render complete")
        """)
        )

    def write_render_sidecar(
        self,
        output_dir: str,
        scene_name: str,
        engine: str = "BLENDER_EEVEE",
        samples: int | None = None,
        frame_start: int = 1,
        frame_end: int = 250,
        fps: int = 24,
        resolution_x: int = 1920,
        resolution_y: int = 1080,
        stage: str | None = None,
    ) -> str:
        """Generate code to write a render sidecar JSON next to the frames.

        The media library's scanner loads ``<stem>.json`` sidecars
        automatically, so renders become filterable by model/engine/samples
        in the detail view and via the model search filter.
        """
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in (scene_name or "scene"))
        return compat_script(
            textwrap.dedent(f"""\
            import json
            import os

            output_dir = {output_dir!r}
            sidecar = {{
                "source": "blender",
                "producer": "headless_render",
                "engine": {engine!r},
                "samples": {samples!r},
                "frame_start": {frame_start},
                "frame_end": {frame_end},
                "fps": {fps},
                "resolution_x": {resolution_x},
                "resolution_y": {resolution_y},
                "stage": {stage!r},
            }}
            os.makedirs(output_dir, exist_ok=True)
            sidecar_path = os.path.join(output_dir, f"{safe_name}_render_meta.json")
            with open(sidecar_path, "w", encoding="utf-8") as f:
                json.dump(sidecar, f, indent=2)
            print(f"Render sidecar written: {{sidecar_path}}")
        """)
        )

    def build_full_scene(
        self,
        config: dict[str, Any],
        *,
        render: bool = False,
        output_path: str = "output/renders",
    ) -> list[str]:
        """Build a complete scene script sequence from a config dict.

        Args:
            config: Scene configuration dict.
            render: If True, append a render_animation script to the sequence.
            output_path: Output directory for rendered frames (Blender-relative path).
        """
        scripts = []
        scripts.extend(
            (
                self.clear_scene(),
                self.setup_render_settings(
                    engine=config.get("engine", self.render_engine),
                    samples=config.get("samples", 128),
                    frame_end=config.get("frame_end", 250),
                ),
            )
        )

        stage = config.get("stage", "abstract")
        is_anime = stage == "anime"

        if is_anime:
            # Anime materials must exist BEFORE create_stage("anime") runs:
            # create_anime_stage() looks up Anime_Skin_Mat / Anime_Cloth_Mat /
            # Anime_Hair_Mat / Anime_Eye_Mat and assigns them to the head,
            # body, hair and eyes. Creating them here (first) avoids a silent
            # no-material assignment when the materials are created later.
            for _mt in ("skin", "hair", "eye", "cloth", "metal"):
                scripts.append(self.create_anime_material(material_type=_mt))

        scripts.append(self.create_stage(stage))

        if config.get("character", True) and not is_anime:
            scripts.append(
                self.create_character(
                    name=config.get("character_name", "Character"),
                    style=config.get("character_style", "anime_cel" if is_anime else "pbr"),
                    toon_color=config.get("character_toon_color"),
                )
            )

        scripts.append(
            self.create_camera(
                location=tuple(config.get("camera_location", [0, -6, 2])),
                target=tuple(config.get("camera_target", [0, 0, 1.5])),
            )
        )
        if is_anime:
            # Anime camera pass: FOV + shallow DOF on the camera just made.
            # (create_camera() already created the camera; this reconfigures
            # it with anime position/rotation/DOF and removes its tracking
            # constraint so the Euler rotation takes effect.)
            scripts.append(self.setup_anime_camera())

        beats = config.get("beat_times", [])
        if beats:
            scripts.append(
                self.animate_to_beats(
                    beat_times=beats,
                    intensity=config.get("beat_intensity", 1.0),
                    character_name=config.get("character_name", "Character"),
                )
            )

        lyrics = config.get("lyrics", [])
        if lyrics:
            scripts.append(self.add_lyrics_text(lyrics))

        if config.get("compositor", True):
            scripts.append(self.setup_anime_compositor() if is_anime else self.setup_compositor())

        if is_anime:
            # EEVEE toon settings + Freestyle outlines — idempotent, safe to
            # run after the stage/lighting scripts above.
            scripts.extend((self.setup_anime_eevee(), self.setup_freestyle()))

        if render:
            scripts.append(
                self.render_animation(
                    output_path=output_path,
                    frame_end=config.get("frame_end", 250),
                )
            )

        return scripts


# Singleton
default_builder = BlenderSceneBuilder()
