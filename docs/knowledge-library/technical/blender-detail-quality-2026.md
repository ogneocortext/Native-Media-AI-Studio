---
tags:
  - technical
  - 3d
  - platform-blender
aliases:
  - Blender Detail & Quality 2026
  - Make Blender Renders Look Detailed
  - Blender AI Mesh Detail Pipeline
cssclasses:
  - technical-guide
date: 2026-12-14
type: synthesis
---

# Blender Detail & Quality — Making Renders Look Less "Basic"

> [!info] Purpose
> AI-generated 3D meshes (Hunyuan3D-2mini, TripoSR, Stable Fast 3D, Point-E) and primitive MCP-built stages render as **gray clay**: flat shading, no material variation, blown-out or missing light, crisp silhouettes with no micro-detail. This doc is the end-to-end fix — cleanup → materials → lighting → EEVEE quality → render — all callable through `blender_execute_blender_code` from the MCP server. Written against Blender 5.3 on a GTX 1070 Ti / 8 GB VRAM.

---

## Why AI-Generated / MCP Meshes Look "Basic"

| Symptom | Cause | Fix |
|---------|-------|-----|
| Flat, faceted shading | Mesh has no smooth normals; AI exports triangulated geometry with custom split normals | Clear custom split normals → `Shade Auto Smooth` → `Smooth by Angle` modifier |
| Gray / single-color material | No material slots, or a flat `MeshStandardMaterial` override in Three.js | Assign Principled BSDF with PBR maps (base color + roughness + normal) |
| No depth or form | Single point light from camera direction, no shadows | 3-point lighting (key/fill/rim) + HDRI world + area lights |
| Blurry / muddy reflections | EEVEE screen tracing at low resolution, denoise over-blurring | `resolution_scale = '1'`, `screen_trace_quality = 0.5`, disable temporal denoise |
| No micro-surface detail | No normal map, no displacement, no bump | Normal map through Normal Map node; Bump node for pores/scratches |
| Crisp, plastic edges | Nothing in real life is infinitely sharp | Bevel modifier or weighted edge creases + Subdivision Surface |

---

## Phase 1 — AI Mesh Cleanup (run on every generated GLB)

Do this **before** materials or lighting. ~5 minutes, fully scriptable headless or via MCP.

```python
import bpy

obj = bpy.context.active_object  # or bpy.data.objects["MyMesh"]
bpy.context.view_layer.objects.active = obj
obj.select_set(True)

# Enter Edit Mode for geometry cleanup
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")

# 1. Merge duplicate vertices (AI meshes often have split seams)
bpy.ops.mesh.remove_doubles() if hasattr(
    bpy.ops.mesh, "remove_doubles"
) else bpy.ops.mesh.merge_by_distance()

# 2. Delete loose debris (floating verts, zero-area faces)
bpy.ops.mesh.delete_loose()

# 3. Dissolve degenerate geometry
bpy.ops.mesh.dissolve_degenerate()

# 4. Recalculate normals outside
bpy.ops.mesh.normals_make_consistent(inside=False)

# Back to Object Mode
bpy.ops.object.mode_set(mode="OBJECT")

# 5. Clear custom split normals (generators write these to fake smoothing;
#    they fight every shading fix until removed)
obj.data.use_auto_smooth = False
if hasattr(obj.data, "custom_split_normals_data"):
    # Blender 5.x: clear via Object Data Properties → Geometry Data
    bpy.ops.mesh.customdata_custom_splitnormals_clear()

# 6. Shade Auto Smooth (4.1+: adds a Smooth by Angle geometry-nodes modifier)
bpy.ops.object.shade_auto_smooth()
# Tune angle: 20-25° for hard-surface, 30° default, 40° for organic
for mod in obj.modifiers:
    if mod.type == "NODES" and "Smooth by Angle" in mod.name:
        mod["Angle"] = 0.436  # ~25 degrees in radians
```

**Verification:** Enable Face Orientation overlay — everything should be blue (outward). Red = inward faces; select and `Shift+N` or `Alt+N → Flip`.

---

## Phase 2 — Add Geometric Detail (bevel + subdivision)

Nothing in real life has infinitely sharp edges. This is the single biggest "premium" upgrade.

```python
import bpy

obj = bpy.context.active_object

# --- Bevel: round all sharp edges slightly ---
bevel = obj.modifiers.new(name="Bevel", type="BEVEL")
bevel.amount = 0.02  # meters — tune to object scale
bevel.segments = 3  # 1 = chamfer, 3+ = rounded profile
bevel.limit_method = "ANGLE"
bevel.angle_limit = 0.52  # ~30 degrees — only bevel sharp edges
bevel.use_clamp_overlap = True
bevel.harden_normals = True  # new bevel faces shade smoothly

# --- Subdivision Surface: smooth the silhouette (organics only) ---
# Skip for hard-surface props; use bevel instead.
subdiv = obj.modifiers.new(name="Subdivision", type="SUBSURF")
subdiv.levels = 1  # viewport
subdiv.render_levels = 2  # render
subdiv.subdivision_type = "CATMULL_CLARK"

# --- Weighted edge creases keep corners tight under subdivision ---
# In Edit Mode: select edges → Shift+E → set crease 1.0 (fully sharp)
```

**Rule of thumb:**
- **Hard-surface props (boombox, console, stage):** Bevel modifier only. Subdivision turns cubes into pillows.
- **Organic / characters:** Subdivision Surface (levels 1–2) + edge creases on hard details.
- **AI meshes:** Usually too triangulated for subdivision; bevel + Shade Auto Smooth is safer.

---

## Phase 3 — PBR Materials (the biggest visual jump)

A flat gray material reads as "unfinished." PBR with correct color spaces reads as a real object.

### Material node chain (Blender 5.3 Principled BSDF = OpenPBR)

```
Image Texture (Base Color, sRGB)  →  Principled BSDF Base Color
Image Texture (Roughness, Non-Color)  →  Principled BSDF Roughness
Image Texture (Metallic, Non-Color)   →  Principled BSDF Metallic
Image Texture (Normal GL, Non-Color)  →  Normal Map node  →  Principled BSDF Normal
Image Texture (Height, Non-Color)     →  Bump node        →  Principled BSDF Normal
                                      →  Displacement node → Material Output Displacement
Principled BSDF  →  Material Output Surface
```

**Critical rules (most common mistakes):**

| Map | Color Space | Node before BSDF |
|-----|-------------|------------------|
| Base Color | **sRGB** | Direct |
| Roughness / Metallic / Normal / AO / Height | **Non-Color** | Roughness → direct; Normal → Normal Map node; Height → Bump or Displacement |

- **Never** leave Roughness/Metallic on sRGB — the gamma curve makes metal look wrong and roughness too glossy/flat.
- **Normal maps:** Blender expects **OpenGL** (green-up). DirectX maps invert bumps (dents look raised). Use `_Normal_GL`, or invert the green channel via Separate/Combine Color + Math `1 − G`.
- **Normal Map node required:** Plugging a normal image directly into BSDF Normal feeds raw color — detail looks wrong.
- **Bump vs Displacement:** Bump = shading-only (pores, scratches, weave, cheap). Displacement = real geometry (deep mortar, bark, cracks) — needs mesh subdivision.

### MCP code: assign PBR material to an object

```python
import bpy


def assign_pbr_material(
    obj,
    base_color_tex=None,
    rough_tex=None,
    metal_tex=None,
    normal_tex=None,
    height_tex=None,
    base_color=(0.8, 0.8, 0.8, 1.0),
    roughness=0.5,
    metallic=0.0,
    normal_strength=1.0,
):
    mat = bpy.data.materials.new(name=f"PBR_{obj.name}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    # Clear default nodes
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)
    output.location = (400, 0)
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    # Base Color
    if base_color_tex:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(base_color_tex)
        tex.color_space = "sRGB"
        tex.location = (-600, 300)
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = base_color

    # Roughness
    if rough_tex:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(rough_tex)
        tex.color_space = "Non-Color"
        tex.location = (-600, 0)
        links.new(tex.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = roughness

    # Metallic
    if metal_tex:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(metal_tex)
        tex.color_space = "Non-Color"
        tex.location = (-600, -300)
        links.new(tex.outputs["Color"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic

    # Normal map (always through Normal Map node)
    if normal_tex:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(normal_tex)
        tex.color_space = "Non-Color"
        tex.location = (-600, -600)
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.location = (-200, -600)
        nmap.inputs["Strength"].default_value = normal_strength
        links.new(tex.outputs["Color"], nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    # Height → Bump (cheap micro-detail) or Displacement (real geometry)
    if height_tex:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(height_tex)
        tex.color_space = "Non-Color"
        tex.location = (-600, -900)
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-200, -900)
        bump.inputs["Strength"].default_value = 0.02
        links.new(tex.outputs["Color"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Assign to object
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)

    return mat
```

**Usage via MCP:**
```python
blender_execute_blender_code(
    code="""
import bpy
obj = bpy.data.objects["Boombox"]
assign_pbr_material(
    obj,
    base_color_tex="output/textures/boombox_basecolor.png",
    rough_tex="output/textures/boombox_roughness.png",
    metal_tex="output/textures/boombox_metallic.png",
    normal_tex="output/textures/boombox_normal_gl.png",
    height_tex="output/textures/boombox_height.png",
    roughness=0.4, metallic=0.9, normal_strength=1.2
)
"""
)
```

### Iridescent / chrome / glass presets (music-video visual style)

```python
# Iridescent chrome (thin-film layer on Principled BSDF)
bsdf.inputs["Metallic"].default_value = 1.0
bsdf.inputs["Roughness"].default_value = 0.05
bsdf.inputs["Coat Weight"].default_value = 1.0  # clear coat = extra glossy layer
bsdf.inputs["Coat Roughness"].default_value = 0.03
bsdf.inputs["IOR"].default_value = 1.45

# Glass / crystal
bsdf.inputs["Transmission"].default_value = 0.95
bsdf.inputs["Roughness"].default_value = 0.02
bsdf.inputs["IOR"].default_value = 1.5
bsdf.inputs["Transmission Roughness"].default_value = 0.0

# Emissive glow (practical lights, LED walls)
bsdf.inputs["Emission Color"].default_value = (1.0, 0.8, 0.2, 1.0)
bsdf.inputs["Emission Strength"].default_value = 10.0
```

---

## Phase 4 — Lighting for Detail (3-point + HDRI + volumetrics)

Lighting is what gives form and depth. A single spotlight from camera direction makes everything look flat.

### 3-Point Lighting (Blender 5.3, verified values)

| Light | Job | Power | Size | Location | Rotation |
|-------|-----|-------|------|----------|----------|
| Key (Area) | Defines shape, bright side | 900 W | 1.5 m | (-4.2, -2, 2.8) | (59°, 0°, -65°) |
| Fill (Area) | Lifts shadows, ¼ of key | 200 W | 3 m | (4.2, -3.2, 0.8) | (81°, 0°, 53°) |
| Rim (Area) | Separates subject from background | 2500 W | 0.8 m | (1.2, 4.2, 2.6) | (62°, 0°, 164°) |

All Area lights (soft panel = soft shadows). Point all three at the subject.

### MCP code: 3-point lighting setup

```python
import bpy
from math import radians


def setup_threepoint_lighting(subject_name="MainCharacter"):
    # Clear existing lights
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.data.objects:
        if o.type == "LIGHT":
            o.select_set(True)
    bpy.ops.object.delete()

    def add_area_light(name, power, size, loc, rot):
        bpy.ops.object.light_add(type="AREA", location=loc)
        light = bpy.context.active_object
        light.name = name
        light.data.power = power
        light.data.size = size
        light.rotation_euler = (radians(rot[0]), radians(rot[1]), radians(rot[2]))
        # Point light at subject
        constraint = light.constraints.new(type="TRACK_TO")
        constraint.target = bpy.data.objects[subject_name]
        constraint.track_axis = "TRACK_NEGATIVE_Z"
        constraint.up_axis = "UP_Y"
        return light

    key = add_area_light("Key", 900, 1.5, (-4.2, -2, 2.8), (59, 0, -65))
    fill = add_area_light("Fill", 200, 3, (4.2, -3.2, 0.8), (81, 0, 53))
    rim = add_area_light("Rim", 2500, 0.8, (1.2, 4.2, 2.6), (62, 0, 164))
    return key, fill, rim
```

### HDRI world lighting (one-step realistic environment)

```python
import bpy


def setup_hdri_world(hdri_path, strength=1.0, rotation_z=0.0):
    world = bpy.context.scene.world
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputWorld")
    bg = nodes.new("ShaderNodeBackground")
    env = nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hdri_path)
    mapping = nodes.new("ShaderNodeMapping")
    texcoord = nodes.new("ShaderNodeTexCoord")

    links.new(texcoord.outputs["Generated"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    links.new(env.outputs["Color"], bg.inputs["Color"])
    links.new(bg.outputs["Background"], output.inputs["Surface"])

    bg.inputs["Strength"].default_value = strength
    mapping.inputs["Rotation"].default_value[2] = rotation_z

    # Optional: transparent background for compositing
    bpy.context.scene.render.film_transparent = True
```

### Volumetrics (atmosphere, beams, haze)

```python
import bpy


def add_volumetric_cube(name="Volume", density=0.05, color=(1, 1, 1)):
    bpy.ops.mesh.primitive_cube_add(size=20, location=(0, 0, 0))
    vol = bpy.context.active_object
    vol.name = name

    mat = bpy.data.materials.new(name="VolumeMat")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    volume = nodes.new("ShaderNodeVolumePrincipled")
    volume.location = (0, 0)
    output.location = (300, 0)
    links.new(volume.outputs["Volume"], output.inputs["Volume"])

    volume.inputs["Density"].default_value = density
    volume.inputs["Color"].default_value = (*color, 1.0)
    volume.inputs["Anisotropy"].default_value = 0.0

    vol.data.materials.append(mat)
    return vol
```

---

## Phase 5 — EEVEE Next Quality Settings (Blender 5.3)

EEVEE Next screen-space raytracing is what makes reflections, GI, and contact detail look real. The defaults are optimized for speed, not detail.

### Quality preset (music video hero renders, GTX 1070 Ti / 8 GB)

```python
import bpy

scene = bpy.context.scene
eevee = scene.eevee

# --- Engine ---
scene.render.engine = "BLENDER_EEVEE_NEXT"

# --- Sampling ---
scene.eevee.taa_render_samples = 64  # 64 renders; 128 for final detail
scene.eevee.taa_viewport_samples = 32

# --- Raytracing (the detail maker) ---
eevee.ray_tracing_method = "SCREEN"  # Screen-Trace = reflections + GI
opts = eevee.ray_tracing_options
opts.resolution_scale = "1"  # '1' = full res (detail), '2' = half (speed)
opts.screen_trace_quality = 0.5  # 0.25 default → 0.5 = sharper intersections
opts.screen_trace_thickness = 0.1  # thinner = fewer missed thin surfaces
opts.use_backface_hit = True  # reduces light leaking
opts.use_denoise = True
opts.denoise_spatial = True  # reuse neighbor pixels
opts.denoise_temporal = False  # OFF for final renders (avoids color bias/blur)
opts.denoise_bilateral = True

# --- Fast GI (roughness > threshold uses this cheaper path) ---
eevee.use_fast_gi = True
eevee.fast_gi_quality = 0.5
eevee.fast_gi_threshold = 0.5  # roughness above this → Fast GI

# --- Shadows ---
eevee.use_shadows = True
eevee.shadow_cube_size = "4096"  # per-light shadow map resolution
eevee.shadow_cascade_size = "4096"
eevee.use_soft_shadows = True

# --- Screen-space reflections / AO ---
eevee.use_ssr = True
eevee.use_ssr_refraction = True
eevee.use_ssao = True
eevee.use_gtao = True  # ground-truth AO, better contact shadows

# --- Volumetrics ---
eevee.use_volumetric_lighting = True

# --- Denoising (final frames) ---
scene.render.use_denoising = True
scene.render.denoiser = "OPENIMAGEDENOISE"
```

**Quality vs speed on GTX 1070 Ti:**
- `resolution_scale = '1'` (full res) costs VRAM but gives sharp reflections. If OOM, drop to `'2'`.
- `denoise_temporal = False` for final frames — temporal accumulation removes fireflies but adds color bias and blur, which kills detail.
- `shadow_cube_size = '4096'` per light — high res shadows add contact detail but cost VRAM. Use `'1024'` or `'2048'` for fill/rim, `'4096'` only for key.

---

## Phase 6 — Camera & Render for Music Video Detail

```python
import bpy

cam = bpy.data.cameras.new("MainCamera")
cam_obj = bpy.data.objects.new("MainCamera", cam)
bpy.context.collection.objects.link(cam_obj)
bpy.context.scene.camera = cam_obj

cam_obj.location = (7, -7, 4)
cam.rotation_euler = (1.1, 0, 0.78)

cam.lens = 50  # 35-85mm for music video; 50 = natural
cam.sensor_width = 36

# Depth of field — isolates subject, adds production value
cam.dof.use_dof = True
cam.dof.focus_object = bpy.data.objects.get("MainCharacter")
cam.dof.aperture_fstop = 2.8  # lower = more blur, more separation

# Render output
scene = bpy.context.scene
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.fps = 24
scene.frame_start = 1
scene.frame_end = 240
scene.render.image_settings.file_format = "PNG"  # PNG for frames, FFMPEG for video
scene.render.use_persistent_data = True  # reuse data between frames
```

---

## Phase 7 — Full MCP-Ready "Detail Pipeline" Script

Copy this into `blender_execute_blender_code` — it takes an imported AI mesh and makes it look detailed:

```python
import bpy
from math import radians


def detail_pipeline(obj_name="MainCharacter"):
    obj = bpy.data.objects[obj_name]
    bpy.context.view_layer.objects.active = obj

    # 1. Cleanup
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.merge_by_distance()
    bpy.ops.mesh.delete_loose()
    bpy.ops.mesh.dissolve_degenerate()
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.object.shade_auto_smooth()

    # 2. Bevel (hard-surface detail)
    bevel = obj.modifiers.new(name="Bevel", type="BEVEL")
    bevel.amount = 0.015
    bevel.segments = 3
    bevel.limit_method = "ANGLE"
    bevel.angle_limit = 0.52
    bevel.harden_normals = True

    # 3. EEVEE quality
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    eevee = scene.eevee
    eevee.ray_tracing_method = "SCREEN"
    opts = eevee.ray_tracing_options
    opts.resolution_scale = "1"
    opts.screen_trace_quality = 0.5
    opts.screen_trace_thickness = 0.1
    opts.use_backface_hit = True
    opts.use_denoise = True
    opts.denoise_spatial = True
    opts.denoise_temporal = False
    opts.denoise_bilateral = True
    eevee.use_ssr = True
    eevee.use_ssao = True
    eevee.use_gtao = True
    eevee.use_shadows = True
    eevee.shadow_cube_size = "2048"

    # 4. 3-point lighting (clears existing lights first)
    bpy.ops.object.select_all(action="DESELECT")
    for o in bpy.data.objects:
        if o.type == "LIGHT":
            o.select_set(True)
    bpy.ops.object.delete()

    def add_light(name, power, size, loc, rot):
        bpy.ops.object.light_add(type="AREA", location=loc)
        l = bpy.context.active_object
        l.name = name
        l.data.power = power
        l.data.size = size
        l.rotation_euler = (radians(rot[0]), radians(rot[1]), radians(rot[2]))
        c = l.constraints.new(type="TRACK_TO")
        c.target = obj
        c.track_axis = "TRACK_NEGATIVE_Z"
        c.up_axis = "UP_Y"

    add_light("Key", 900, 1.5, (-4.2, -2, 2.8), (59, 0, -65))
    add_light("Fill", 200, 3, (4.2, -3.2, 0.8), (81, 0, 53))
    add_light("Rim", 2500, 0.8, (1.2, 4.2, 2.6), (62, 0, 164))

    return obj
```

Call via MCP:
```python
blender_execute_blender_code(
    code="""
import bpy
result = detail_pipeline("Boombox")
print(f"Detail pipeline applied to {result.name}")
"""
)
```

---

## Acceptance Checklist (how to tell it's working)

- [ ] No flat gray — every object has Base Color + Roughness at minimum
- [ ] Normal map visible: rotate an area light across the surface, bumps/grooves catch highlights outward
- [ ] Rim light present: subject edge glows against the background
- [ ] Screen-space reflections sharp: `resolution_scale = '1'`, not `'2'` or `'4'`
- [ ] No temporal blur: `denoise_temporal = False` on final frames
- [ ] Face Orientation all blue after cleanup
- [ ] Bevel visible on edges (zoom in on a corner — it should be rounded, not knife-sharp)

---

## Related
- [[mcp-for-blender-official-docs-digest-tool-semantics-env-config-and-upgrade-notes-2026]] :see-also — MCP for Blender official docs digest: tool semantics, env config, and upgrade notes

- [[blender-mcp]] — MCP integration, asset download, GLB conversion
- [[3d-rendering]] — GPU/CUDA/Blender pipeline and VRAM budget
- [[visualization-effects#6. Blender 5.2 LTS|Visualization Effects §6]] — EEVEE Next deep dive
- [[stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026]] — stylized low-poly character topology + MCP workflow best practices (companion: this doc covers the look/detail layer)
- [[texture-generation-stage-for-ai-generated-3d-assets-2026]] — T0/T1/T2 texture pipeline this feeds
- [[ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026]] — why AI meshes need cleanup before detail

## Sources

- [Blender 5.3 Manual: Raytracing (EEVEE)](https://docs.blender.org/manual/en/latest/render/eevee/render_settings/raytracing.html)
- [Blender 5.3 Manual: Principled BSDF](https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html)
- [Blender 5.3 Manual: Subdivision Surface Modifier](https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/subdivision_surface.html)
- [EEVEE & Viewport — Blender 5.2 Release Notes](https://developer.blender.org/docs/release_notes/5.2/eevee/)
- [RaytraceEEVEE Python API](https://docs.blender.org/api/current/bpy.types.RaytraceEEVEE.html)
- [SceneEEVEE Python API](https://docs.blender.org/api/current/bpy.types.SceneEEVEE.html)
- [Fix AI 3D Model Topology in Blender (2026)](https://visiomake.com/en/blog/fix-ai-generated-3d-model-topology-blender)
- [How to make edges smooth in Blender: shading and bevels (2026)](https://geturna.com/en/guides/smooth-shading-blender)
- [Cinematic Lighting in Blender: 3-Point Rigs, Rim Light & Filmic Exposure](https://www.pixelsanctuary.com/tutorials/cinematic-lighting-blender)
- [Blender PBR Materials: Principled BSDF Setup Guide (2026)](https://craftpbr.com/guides/blender-pbr-materials)
- [Blender Music Video: Create Cinematic, Low-Budget Visuals (2026)](https://digitalart.biz/making-immersive-visuals-for-music-videos-using-blender-a-be)

---

_Last updated: 2026-12-14 — Blender 5.3 EEVEE Next raytracing options, PBR color-space rules, AI mesh cleanup pipeline, MCP-ready detail script._
