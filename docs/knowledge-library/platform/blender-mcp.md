---
tags:
  - platform
  - platform-blender
  - 3d
aliases:
  - Blender MCP
  - Blender Integration
  - Scene Builder
cssclasses:
  - platform-guide
date: 2026-09-29
type: entity
---

# 🖥️ Blender MCP Integration

> [!info] Scope
> Controlling Blender 5.3 via MCP protocol for automated scene building.
> Part of the Native Media AI Studio music video pipeline.

---

## Setup Requirements

### Blender Configuration

> [!warning] Enable Addon
>
> 1. Open Blender 5.3
> 2. Edit → Preferences → Add-ons
> 3. Search "Blender MCP"
> 4. Enable the checkbox
> 5. Sidebar (N-panel) → "Blender MCP" tab → Start Server

### Connection Details

| Setting          | Value         |
| ---------------- | ------------- |
| Blender Version  | 5.3.1        |
| Addon Version    | upstream `[2, 12]` (mcp-for-blender) |
| Protocol Version | 23 (addon↔server); MCP server reports 1.30.0 |
| Transport        | TCP socket (9876) behind stdio MCP |
| MCP Server       | `mcp-for-blender@2.7.0` via `tools/mcp/blender-vision-filter-mcp.mjs` (vision filter — see below) |

> [!note] Single stack since 2026-12-29. The **repo fork**
> (`blender_mcp_addon.py` + `blender-mcp-bridge.mjs`,
> addon v1.5, protocol 4) is **retired and deleted** (2026-12-29): its
> addon was removed from Blender 5.1/5.2/5.3 and the repo sources were
> removed the same day. Only the upstream `mcp-for-blender` addon remains
> (Blender 5.3.1). Sections below that use `blender_*`
> tool names (`blender_execute_blender_code`, `blender_get_scene_info`,
> Sketchfab helpers, …) document the **retired fork surface** — the
> upstream equivalents are `execute_blender_code`, `get_scene_info`,
> `search_assets`/`import_asset`, `generate_3d`, `rig_model`. The bpy
> code snippets themselves are engine-agnostic and still valid.

> [!warning] Vision filter is enforced server-side. Both `opencode.json`
> and `.kilo/kilo.jsonc` launch Blender MCP through
> `tools/mcp/blender-vision-filter-mcp.mjs`, which strips image-returning
> tools (`look`, `get_viewport_screenshot`) from `tools/list` and scrubs
> any `image`/`image_url` content block from every response. **Never**
> try to view renders inline — VL agents on the Kilo route trip the
> host's content-safety screening and the session stalls. Visual QA is
> file → `node tools/vision/analyze.mjs <file> --mode music-video` →
> text. See [[nemotron-3-5-super-vl-prompting-2026]] failure mode 5.

---

## Upstream `mcp-for-blender` 2.4+ — Tool Consolidation & New Pipelines

> [!info] Verified 2026-12-29 against the live server: Blender 5.3.1,
> addon `[2, 12]`, protocol 23, `tools/list` = 13 tools through the vision
> filter. Package pin is **mcp-for-blender@2.7.0** in both
> `opencode.json` and `.kilo/kilo.jsonc` (serverInfo reports 1.30.0).
> Earlier notes below were verified 2026-12-14 against PyPI
> (`mcp-for-blender` 2.4.0–2.5.3) when the pin was 2.5.0; the 2.4/2.5
> consolidation history still applies.

### Version landmarks

| Version | Change |
| ------- | ------ |
| 2.0.0   | Package renamed `blender-mcp` → `mcp-for-blender` (old name still works); safe mode `BLENDER_MCP_SAFE_MODE=1`; `export_scene` (GLB/FBX); `describe_node_type`/`bpy_api_lookup`; `--host`/`--port` flags; Docker image |
| 2.1.x   | One-command install (`uvx mcp-for-blender setup`); addon self-update check on startup + sidebar update |
| **2.4.0** | **Tool surface consolidated to ~12 tools** — AI now writes Blender Python itself for modelling, layout, materials, animation, rigging and retopology; MCP keeps only what Python can't do. `generate_image`/`generate_video` added (Nano Banana + MiniMax H3 Max blockout-to-video). License changed MIT → GPL-3.0-or-later (≤2.3.4 stays MIT) |
| 2.5.x   | 2.5.3 was latest on 2026-12-14; pin has since moved to **2.7.0** (verified live 2026-12-29) |

### 2.4.0 tool consolidation (breaking for prompts/scripts by name)

The AI now writes Blender Python itself for modelling/layout/materials/
animation/rigging/retopology; the MCP keeps only what Python can't do.

| Removed (≤2.3.x) | Replaced by (≥2.4.0) |
| --------------- | ------------------- |
| `get_viewport_screenshot` | `look` (multi-angle sheet, through-camera, topology/rig views, animation strip) |
| `get_object_info` | `get_scene_info(root=...)` or `execute_blender_code` |
| `search_/get_/download_` per Poly Haven, Sketchfab, Poly Pizza | `search_assets` / `import_asset` (one pair; Poly Haven textures applicable in same call) |
| `generate_hyper3d_*`, `generate_hunyuan3d_*`, `generate_tripo_*` + `poll_*`/`import_generated_asset*` | `generate_3d` (Tripo/Hunyuan3D/Hyper3D Rodin; Premium generators tried first) |
| `export_scene`, `describe_node_type`, `bpy_api_lookup` | `execute_blender_code` |
| — | `get_guide`: workflow guides (`bpy`, scene building, level design, animation, rigging, retopology, materials), also `guide://` resources |
| — | `rig_model`: rig a mesh with skeleton + skin weights (Tripo/Meshy services for their own models; Blender-side for anything else) |
| — | `generate_image`/`generate_video`: concept art and blockout-to-video (Nano Banana + MiniMax H3 Max) |

### Recommended agentic pipeline (Dec-2026)

Current best practice for character work via Blender MCP, validated across multiple Dec-2026 sources:

1. **Generate the base mesh first** with `generate_3d` (Tripo/Hunyuan3D/Hyper3D Rodin/Meshy) or import via `search_assets`/`import_asset` (Sketchfab/Poly Haven). **Do not model from primitives** — that's the slowest, least reliable path.
2. **Load a guide** with `get_guide` before rigging, retopology, animation, level design, scene building, or materials work.
3. **Build/refine with `execute_blender_code`** — the AI writes `bpy` Python in small steps.
4. **Check each meaningful change visually** — upstream's `look` tool is
   stripped by the vision filter, so render to a file under `output/qa/`
   and run `node tools/vision/analyze.mjs <file> --mode music-video`.
5. **Rig with `rig_model`** — for complex/stylized characters, pair with the **afk-rig** sidecar MCP server (Dec-2026): it uploads a GLB, returns a rigged GLB with skin weights + animations in ~1 minute, then Blender MCP places it in the scene and plays a clip.
6. **Retopologize generated meshes** — raw AI meshes can be 700k+ tris; decimate/remesh to ≤20k tris for stylized characters.

### Character reference sheet (consistency)

Before any Blender work, design a **character reference sheet**: one image with four views (front, side, three-quarter, face close-up) on a white background with studio lighting and a neutral outfit. Description fields that remove per-generation guesswork: age, ethnicity, body type, hairstyle, hair color, eye color, expression, outfit, overall look. Use `--cref`/`--cw` in Midjourney or upload the whole sheet to Nano Banana for image-to-image consistency. Never use text-to-video for character scenes — generate a still per scene, then image-to-video from that still.

### `generate_image` / `generate_video` — turn a blockout into a realistic video

- **`generate_image`**: images via Google's **Nano Banana** (concept art, references for `generate_3d`, or the shot through the scene camera finished into a realistic still keeping layout). Saved as PNG.
- **`generate_video`**: renders the scene camera's animation as a quick flat-shaded layout video (≤15 s of scene frame range) and has **MiniMax H3 Max** turn it into a realistic MP4, keeping camera/motion/timing/placement. Up to 8 reference images (style frame + key frames).
- **Auth**: Premium (no key; images on every plan, videos need Pro/Studio/Max) **or** your own `fal.ai` key (`BLENDERMCP_FAL_API_KEY` env or addon prefs). Enable under **3D Blockout to Video** in the N-panel sidebar; requires addon + server ≥ 2.4.0.
- **Workflow**: block out shot → visual review via rendered file + `tools/vision/analyze.mjs` (`look` is filtered out) → approve style frame → approve 2–4 key frames → pick resolution → `generate_video` (job handle, several minutes; repeat call resumes the same job).
- **Files**: saved to a `generated/` folder next to the `.blend` (temp dir until the .blend is saved); nothing is added to the scene.
- **Costs** (2026-12): Premium — image 15 credits; video 480p/768p/1080p = 135/180/290 credits. Own fal.ai key — image at fal price (Nano Banana Pro default or Nano Banana 2); video ≈ $0.75–1.25 / $0.90–1.70 / $1.30–2.90 ($0.50/request + $0.05/s, billed 5–15 s). Failed generations are free.
- **Params**: `generate_image(prompt, images[≤6], frame, aspect_ratio, name, job)` — `images` may include `"camera"` for the scene-camera shot. `generate_video(prompt, references[≤8], frame_start, frame_end, resolution, name, job)` — resolution `480p|768p|1080p`.
- **Limits**: scene needs a camera; video is 1–15 s; H3 keeps layout/motion but not exact geometry; layout render + images are uploaded (fal.ai or Premium server); chat-attached images can't be passed — use file paths/URLs.


### Updating upstream

- `uvx mcp-for-blender@latest update` — updates the server **and every
  installed copy of the addon** in one step, keeping a `.bak` per file;
  `--dry-run` previews.
- The addon also checks for new versions on startup and can self-update
  from the sidebar (since 2.1).
- After a Blender minor-version upgrade the addon file does NOT carry over
  (issue #431) — reinstall per-version. See
  [[stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026]].

---

## Available Capabilities

### Scene Operations

> [!example] Get Scene Info
>
> ```python
> blender_get_scene_info()
> # Returns: object count, object list, materials
> ```

> [!example] Execute Python Code
>
> ```python
> blender_execute_blender_code(code="""
> import bpy
> bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
> """)
> ```

### Object Operations

> [!example] Get Object Details
>
> ```python
> blender_get_object_info(object_name="Cube")
> # Returns: location, rotation, scale, dimensions
> ```

> [!example] Viewport Screenshot (retired fork tool — upstream `look` is vision-filtered; use file render + `tools/vision/analyze.mjs`)
>
> ```python
> blender_get_viewport_screenshot()
> # Returns: image of current viewport
> ```

### PolyHaven Assets

> [!tip] Free HDRIs & Textures
>
> ```python
> blender_download_polyhaven_asset(
>     asset_id="symmetrical_garden",
>     asset_type="hdris",
>     resolution="2k"
> )
> ```

### Sketchfab Models (1M+ free CC library, replaces banger.show cloud import)

> [!warning] Retired-fork documentation
>
> The `blender_*_sketchfab_*` tools and `blender_mcp_addon.py` line citations below
> belonged to the repo-local protocol-4 fork, deleted 2026-12-29. Upstream
> `mcp-for-blender` exposes Sketchfab through `search_assets` / `import_asset`
> instead — the setup notes (free account, `BLENDERMCP_SKETCHFAB_API_KEY`) still apply.

> [!info] Setup — free, no paid plan
>
> 1. Free account at `sketchfab.com` (Epic Games login works) → `Settings → Password → API Token`
> 2. Persistent key (priority `Prefs → Scene → env` `blender_mcp_addon.py:338`):
>    - **Env (recommended):** `setx BLENDERMCP_SKETCHFAB_API_KEY "<token>"` + repo `.env:1` `BLENDERMCP_SKETCHFAB_API_KEY=...` (`.gitignore:76` ignores `.env`)
>    - **Blender UI:** `N-panel → BlenderMCP → Use assets from Sketchfab` + paste in `Addon Preferences → sketchfab_api_key` `blender_mcp_addon.py:3184` and `Scene.blendermcp_sketchfab_api_key` `blender_mcp_addon.py:3508`, then `bpy.ops.wm.save_userpref()`
> 3. Verify: `blender_get_sketchfab_status()` → `Logged in as: <user>` (`Data API v3` `/v3/me` `blender_mcp_addon.py:2302`). Free `basic` account suffices; `Pro` only adds private models/500MB uploads/viewer white-label.
> 4. Search is public (no key); **Download API** `/v3/models/{uid}/download` `blender_mcp_addon.py:2518` requires that free token (`Authorization: Token <key>` → `glTF/GLB/USDZ`, not source `FBX/OBJ`).

> [!note] 3D Model Download (offline after download — no 10/day limit vs banger.show)
>
> ```python
> # Search (public, no key) then download with free token
> blender_search_sketchfab_models(query="boombox", count=20, downloadable=True)
> blender_get_sketchfab_model_preview(uid="abc123")
> blender_download_sketchfab_model(
>     uid="abc123",
>     target_size=1.0,      # meters, largest dimension
>     normalize_size=True
> )
> # Curated music-video picks: stage d5c7733d06d24947bf60b3a0fe203f69, boombox fb8a583f743a47268a2aaa420624c794,
> # speakers 725273fbdde54a1babaf6ce1c95b96b4, turntable b7bb537521bd4fa9be15926c24bb4656 (all CC BY, low-poly for GTX 1070 Ti 8GB)
> ```

### Blend -> GLB for Media Library + Three.js Studio (AI agent pipeline)

> [!success] `stage.blend` (`21 MB`, now `output/generated_3d/stage.glb` + `public/models/blends/stage.glb`) — use headless converter so Blender UI can stay hung
>
> ```powershell
> # AI agents after blender_execute_blender_code generation:
> python tools/convert_blend_to_glb.py stage.blend --public
> #  -> Blender --background --python (Y-up, apply, bake animations) -> output/generated_3d/<name>.glb (Media Library file_type=3d outputs.py:202)
> #  -> packages/frontend/public/models/blends/<name>.glb (/models/blends/<name>.glb for Three.js GLTFLoader)
> # Handles *.blend at repo root (gitignored *.blend:122) — output GLB is ignored, public GLB is tracked (!public:133)
> ```

> [!tip] Three.js Studio import + animation
>
> - Any `AnimObject` with `modelUrl` now loads via `GLTFLoader` (`hooks/useMeshFactory.ts:66` `else if (obj.modelUrl)` — not just `type==="character"`), so `boombox/character/stage` all animate
> - `InspectorTab.tsx:43` shows Animation controls (clip dropdown, scrubber `currentTime/duration`, `Play/Pause`, `Speed`, `Loop`) for **any** `modelUrl` (was character-only)
> - Timeline + beat sync: `sceneConfig.beatPunch` (`ThreeJSStudio.tsx:TrackInfoBar`) + per-object `bobSpeed/bobAmount/rotateSpeed` + `AnimationMixer` `useMeshFactory.ts:84` + keyframe bake `export_animations True` in `convert_blend_to_glb.py`
> - `MediaLibrary.tsx:229` `handleAddToStudio()` -> `pendingCharacter` `modelUrl: /output/generated_3d/*.glb` dispatches to Studio; drag-drop `.glb` also works `InspectorTab.tsx:39`

---

## Scene Building for Music Videos

### Stage Construction

> [!example] Concert Stage
>
> ```python
> blender_execute_blender_code(code="""
> import bpy
>
> # Clear scene
> bpy.ops.object.select_all(action='SELECT')
> bpy.ops.object.delete()
>
> # Create stage platform
> bpy.ops.mesh.primitive_cylinder_add(
>     radius=5, depth=0.3, location=(0, 0, -0.15)
> )
> stage = bpy.context.active_object
> stage.name = "Stage"
>
> # Add LED wall (back)
> bpy.ops.mesh.primitive_plane_add(
>     size=8, location=(0, -3, 2)
> )
> led_wall = bpy.context.active_object
> led_wall.name = "LED_Wall"
> led_wall.rotation_euler = (1.1, 0, 0)
>
> # Add lighting
> bpy.ops.object.light_add(type='SPOT', location=(2, 3, 4))
> spot = bpy.context.active_object
> spot.data.energy = 500
> spot.data.spot_size = 0.8
> spot.data.color = (0.9, 0.7, 1.0)  # Purple tint
> """)
> ```

### Character Placement

> [!tip] Import 3D Character
> Import generated 3D models from [[3d-rendering]]:
>
> ```python
> blender_execute_blender_code(code="""
> import bpy
>
> # Import generated 3D model
> bpy.ops.import_scene.obj(filepath="output/generated_3d/my_robot.obj")
> character = bpy.context.selected_objects[0]
> character.name = "MainCharacter"
> character.location = (0, 0, 0)
> character.scale = (0.5, 0.5, 0.5)
> """)
> ```

### Camera Setup

> [!example] Cinematic Camera
>
> ```python
> blender_execute_blender_code(code="""
> import bpy
>
> # Create camera
> bpy.ops.object.camera_add(location=(7, -7, 4))
> camera = bpy.context.active_object
> camera.name = "MainCamera"
>
> # Point at stage center
> direction = (0, 0, 1)
> camera.rotation_euler = (1.1, 0, 0.78)
>
> # Set as active camera
> bpy.context.scene.camera = camera
>
> # Camera settings
> cam_data = camera.data
> cam_data.lens = 35  # 35mm focal length
> cam_data.sensor_width = 36
> cam_data.dof.use_dof = True
> cam_data.dof.aperture_fstop = 2.8
> """)
> ```

---

## Beat-Synced Animation

> [!important] Music Sync
> Animate objects to beat timestamps from audio analysis:

```python
# Beat times from [[music-video-production]]
beat_times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]

# Animate camera on beats
for i, beat_time in enumerate(beat_times):
    frame = int(beat_time * 24)  # 24 fps

    # Camera shake on beat
    camera.location.x = 7 + (0.1 if i % 2 == 0 else -0.1)
    camera.keyframe_insert(data_path="location", frame=frame)
```

### Animation Presets

| Effect       | Description                    | Use Case              |
| ------------ | ------------------------------ | --------------------- |
| Beat Pulse   | Scale object on each beat      | Props, stage elements |
| Camera Shake | Small position offset on beats | Energy moments        |
| Color Flash  | Light color change on beats    | LED walls, lights     |
| Zoom In      | Dolly in on chorus             | Build intensity       |
| Orbit        | Circle camera around subject   | Showcase moments      |

---

## Rendering for Music Videos

### Output Settings

> [!example] Video Render Settings
>
> ```python
> blender_execute_blender_code(code="""
> import bpy
> scene = bpy.context.scene
>
> # Output settings
> scene.render.filepath = "output/frames/frame_"
> scene.render.image_settings.file_format = 'PNG'
> scene.render.resolution_x = 1920
> scene.render.resolution_y = 1080
> scene.render.resolution_percentage = 100
>
> # Frame range (10 seconds at 24fps)
> scene.frame_start = 1
> scene.frame_end = 240
> scene.render.fps = 24
>
> # Render engine (CUDA)
> scene.render.engine = 'CYCLES'
> scene.cycles.device = 'GPU'
> scene.cycles.samples = 128
> scene.cycles.use_denoising = True
> """)
> ```

### Render Animation

> [!note] Batch Rendering
>
> ```python
> blender_execute_blender_code(code="""
> import bpy
> bpy.ops.render.render(animation=True)
> """)
> ```

---

## 🎨 Detail Improvement — Making MCP-Rendered Models Look Less "Basic"

AI-generated meshes (Hunyuan3D-2mini, TripoSR, Stable Fast 3D) and primitive MCP-built stages render as **gray clay**: flat shading, no material variation, single-point lighting, crisp knife edges. The full fix lives in [[blender-detail-quality-2026]]; below are the **MCP-callable code snippets** for each step.

> [!tip] Call every snippet via `blender_execute_blender_code(code="...")` from the MCP client.

### 1. Clean up an AI mesh (run on every imported GLB)

```python
import bpy

obj = bpy.context.active_object
bpy.context.view_layer.objects.active = obj
obj.select_set(True)

bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.merge_by_distance()
bpy.ops.mesh.delete_loose()
bpy.ops.mesh.dissolve_degenerate()
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.mesh.customdata_custom_splitnormals_clear()
bpy.ops.object.shade_auto_smooth()
# Tune auto-smooth angle: 20-25° hard-surface, 30° default, 40° organic
for mod in obj.modifiers:
    if mod.type == "NODES" and "Smooth by Angle" in mod.name:
        mod["Angle"] = 0.436  # ~25°
```

### 2. Add geometric detail (bevel + subdivision)

```python
import bpy

obj = bpy.context.active_object
bevel = obj.modifiers.new(name="Bevel", type="BEVEL")
bevel.amount = 0.015
bevel.segments = 3
bevel.limit_method = "ANGLE"
bevel.angle_limit = 0.52  # ~30°
bevel.harden_normals = True
```

### 3. Assign a PBR material (Base Color + Roughness + Metallic + Normal)

```python
import bpy


def assign_pbr(obj, base=None, rough=None, metal=None, normal=None):
    mat = bpy.data.materials.new(name=f"PBR_{obj.name}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)
    out.location = (400, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if base:
        t = nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(base)
        t.color_space = "sRGB"
        t.location = (-600, 300)
        links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)

    if rough:
        t = nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(rough)
        t.color_space = "Non-Color"
        t.location = (-600, 0)
        links.new(t.outputs["Color"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.5

    if metal:
        t = nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(metal)
        t.color_space = "Non-Color"
        t.location = (-600, -300)
        links.new(t.outputs["Color"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = 0.0

    if normal:
        t = nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(normal)
        t.color_space = "Non-Color"
        t.location = (-600, -600)
        nm = nodes.new("ShaderNodeNormalMap")
        nm.location = (-200, -600)
        links.new(t.outputs["Color"], nm.inputs["Color"])
        links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    return mat
```

**Color-space rules:** Base Color = `sRGB`; Roughness/Metallic/Normal/Height = `Non-Color`. Normal maps always go through a `Normal Map` node — plugging raw color into BSDF Normal looks wrong.

### 4. Set up 3-point lighting (key / fill / rim)

```python
import bpy
from math import radians

# Clear existing lights
bpy.ops.object.select_all(action="DESELECT")
for o in bpy.data.objects:
    if o.type == "LIGHT":
        o.select_set(True)
bpy.ops.object.delete()


def add_light(name, power, size, loc, rot, target):
    bpy.ops.object.light_add(type="AREA", location=loc)
    l = bpy.context.active_object
    l.name = name
    l.data.power = power
    l.data.size = size
    l.rotation_euler = (radians(rot[0]), radians(rot[1]), radians(rot[2]))
    c = l.constraints.new(type="TRACK_TO")
    c.target = target
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"


target = bpy.data.objects.get("MainCharacter") or bpy.context.active_object
add_light("Key", 900, 1.5, (-4.2, -2, 2.8), (59, 0, -65), target)
add_light("Fill", 200, 3, (4.2, -3.2, 0.8), (81, 0, 53), target)
add_light("Rim", 2500, 0.8, (1.2, 4.2, 2.6), (62, 0, 164), target)
```

### 4b. Blender 5.3 EEVEE lighting nodes for stylized / toon shading

Blender 5.3 EEVEE added **Light Evaluation**, **Light Accumulation**, **Light Info**, and **Shadow Raycast** nodes. These enable per-light toon/cel shading in EEVEE where each light can be controlled independently within a single material — ideal for stylized characters like `hero_dj`. This replaces the old Shader-to-RGB + ColorRamp approach for precise control.

```python
import bpy

mat = bpy.data.materials.new("ToonCharacter")
mat.use_nodes = True
nodes = mat.node_tree.nodes
links = mat.node_tree.links
nodes.clear()

out = nodes.new("ShaderNodeOutputMaterial")
out.location = (800, 0)

# Light Accumulation hub — sums all lights into one shader
acc = nodes.new("ShaderNodeLightAccumulation")
acc.location = (400, 0)
links.new(acc.outputs["Shader"], out.inputs["Surface"])

# Per-light chain
for light_name, power, color in [
    ("KeyLight", 5.0, (1.0, 0.95, 0.85)),
    ("FillLight", 1.0, (0.9, 0.95, 1.0)),
]:
    eval_node = nodes.new("ShaderNodeLightEvaluation")
    eval_node.location = (0, -200 if light_name == "KeyLight" else -500)
    eval_node.mode = "DIFFUSE"

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (200, -200 if light_name == "KeyLight" else -500)
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.15, 0.15, 0.2, 1.0)  # shadow band
    ramp.color_ramp.elements[1].color = color + (1.0,)  # lit band

    mix = nodes.new("ShaderNodeMix")
    mix.location = (200, 0 if light_name == "KeyLight" else -300)
    mix.data_type = "RGBA"
    mix.inputs["Factor"].default_value = 1.0
    mix.blend_type = "MULTIPLY"

    light_info = nodes.new("ShaderNodeLightInfo")
    light_info.location = (0, -300 if light_name == "KeyLight" else -600)

    links.new(eval_node.outputs["Factor"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], mix.inputs["A"])
    links.new(light_info.outputs["Color"], mix.inputs["B"])
    links.new(mix.outputs["Result"], acc.inputs["Diffuse Light"])

    # Diffuse color
    diffuse_color = nodes.new("ShaderNodeValue")
    diffuse_color.location = (-200, -100 if light_name == "KeyLight" else -400)
    diffuse_color.outputs[0].default_value = 0.85
    links.new(diffuse_color.outputs[0], acc.inputs["Diffuse Color"])
```

**Key nodes:**
- **Light Evaluation** — measures how one light meets the surface (`Factor` = shading, `Mask` = fade at light reach, `Direction` = surface→light, `Distance` = falloff). Set `Mode` to `Diffuse` for body color or `Glossy` for highlights.
- **Light Accumulation** — sums all lights into one shader output. Has Diffuse/Glossy/Transmission pairs.
- **Light Info** — per-light color and power.
- **Shadow Raycast** — shadow mask; set `Softness` to 0.0 for crisp cel shadows.

**Color Ramp** with `Constant` interpolation creates hard toon bands — each stop becomes one flat tone. Use `Shader to RGB` before the ramp if you need to convert a BSDF output to color values.

**Shadow line placement:** With one Sun light and a ColorRamp stop at 0.50 in Blender 5.3:
- Sun strength 1 → completely in shadow tone
- Sun strength 2 → shadow starts ~39° from the lit point
- Sun strength 3.14 → shadow starts at 60° (fully lit white surface = brightness 1.0)
- Sun strength 5 → shadow starts at 72° (narrower shadow)


```python
import bpy

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE_NEXT"
eevee = scene.eevee
eevee.ray_tracing_method = "SCREEN"
opts = eevee.ray_tracing_options
opts.resolution_scale = "1"  # full res for sharp reflections
opts.screen_trace_quality = 0.5  # sharper intersections
opts.screen_trace_thickness = 0.1
opts.use_backface_hit = True
opts.use_denoise = True
opts.denoise_spatial = True
opts.denoise_temporal = False  # OFF for final frames (avoids blur)
opts.denoise_bilateral = True
eevee.use_ssr = True
eevee.use_ssao = True
eevee.use_gtao = True
eevee.use_shadows = True
eevee.shadow_cube_size = "2048"
scene.eevee.taa_render_samples = 64
scene.render.use_denoising = True
scene.render.denoiser = "OPENIMAGEDENOISE"
```

### 6. Full MCP detail pipeline (one-shot)

```python
import bpy
from math import radians


def detail_pipeline(obj_name="MainCharacter"):
    obj = bpy.data.objects[obj_name]
    bpy.context.view_layer.objects.active = obj

    # Cleanup
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.merge_by_distance()
    bpy.ops.mesh.delete_loose()
    bpy.ops.mesh.dissolve_degenerate()
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.object.shade_auto_smooth()

    # Bevel
    bevel = obj.modifiers.new(name="Bevel", type="BEVEL")
    bevel.amount = 0.015
    bevel.segments = 3
    bevel.limit_method = "ANGLE"
    bevel.angle_limit = 0.52
    bevel.harden_normals = True

    # EEVEE quality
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
    scene.eevee.taa_render_samples = 64

    # Lighting (replaces all existing lights)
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

Call via MCP: `blender_execute_blender_code(code="detail_pipeline('Boombox')")` — requires the function to be defined in the same code block or already loaded in the Blender session.

---

## Integration with Pipeline

### Workflow Order

```mermaid
graph TD
    A[Audio Analysis] --> B[Scene Design]
    B --> C[Generate 3D Assets]
    C --> D[Import to Blender]
    D --> E[Build Stage]
    E --> F[Add Camera]
    F --> G[Beat Sync Animation]
    G --> H[Render Frames]
    H --> I[Composite Video]
```

### Data Flow

1. **[[music-video-production]]** → Audio analysis (beats, sections)
2. **[[3d-rendering]]** → Generate 3D props/characters
3. **[[comfyui-workflows]]** → Generate textures/backgrounds
4. **Blender MCP** → Build scene, animate, render
5. **[[youtube-optimization]]** → Export and publish

---

## Troubleshooting

### Connection Issues

| Error                       | Cause             | Solution                            |
| --------------------------- | ----------------- | ----------------------------------- |
| `Could not connect`         | Addon not enabled | Enable in Preferences → Add-ons     |
| `Server not running`        | MCP stopped       | Click "Start MCP Server" in sidebar |
| `Protocol version mismatch` | Outdated addon    | Run `uvx mcp-for-blender@latest install-addon` (or `update` to refresh server + all addon copies) |

### Rendering Issues

| Error         | Cause                     | Solution                        |
| ------------- | ------------------------- | ------------------------------- |
| Black render  | No lights/lights too weak | Add lighting to scene           |
| Slow render   | High samples/resolution   | Reduce samples, use EEVEE       |
| OOM on render | Scene too complex         | Reduce geometry, use instancing |

---

## See Also

- [[music-video-production]] — Full production workflow
- [[3d-rendering]] — GPU rendering optimization
- [[blender-detail-quality-2026|🎨 Blender Detail & Quality]] — **Make MCP-rendered models look less "basic": AI mesh cleanup, PBR materials, 3-point lighting, EEVEE Next quality settings, MCP-ready detail pipeline script**
- [[3d-viz-code-harnesses-2026]] — Agent harnesses that drive 3D/viz code (LL3M, SceneCraft, Unity MCP, shader loops)
- [[comfyui-workflows]] — Asset generation
- [[technical-reference]] — System architecture
- [[prompt-engineering]] — 3D asset prompts

---

_Last updated: 2026-12-29 (single-stack cleanup: fork retired, Blender 5.3.1 / addon [2,12] / protocol 23, mcp-for-blender@2.7.0 pin, vision-filter wrapper documented; earlier 2026-12-14 added upstream mcp-for-blender 2.4/2.5 notes)_
