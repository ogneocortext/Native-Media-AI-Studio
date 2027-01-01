---
name: blender-mcp
description: >-
  Drive Blender 5.3 — interactively through the blender MCP server
  (GUI Blender, socket port 9876, addon protocol 23, upstream
  mcp-for-blender) or headless via `blender --background --python`.
  Use for scene creation, modeling, rendering, rigging/export pipelines,
  and music-video asset production — not for ComfyUI or Unity work.
---

# Blender MCP Integration

## Overview

Blender MCP connects a **live GUI Blender 5.3** session to the agent via a
socket bridge on port 9876. Use it for interactive authoring, scene
inspection, and iterative QA. For reproducible, unattended, or CI work
use **headless Blender** instead — see below.

> [!note] Single stack since 2026-12-29. The repo-local protocol-4 fork
> (`tools/comfyui/blender_mcp_addon.py` + `tools/mcp/blender-mcp-bridge.mjs`,
> addon v1.5) is **fully removed** — its addon was uninstalled from every
> Blender and the repo sources were deleted the same day. Only the
> upstream `mcp-for-blender` addon (`[2, 12]`, protocol 23) remains, in
> Blender 5.3.1. Do not write new code against the `blender_*` fork tool
> names — upstream names are `execute_blender_code`, `get_scene_info`,
> `search_assets`, `import_asset`, etc.

## Architecture

```
AI Agent → blender-vision-filter-mcp.mjs (stdio proxy) → uvx mcp-for-blender@2.7.1
         → Blender socket (port 9876) → Blender 5.3.1 Editor (GUI)
AI Agent → blender --background --python <script>  → headless, no MCP
```

## Headless vs MCP — pick deliberately

| Need | Use |
|---|---|
| Interactive scene authoring, scene inspection, iterative QA | MCP (`get_scene_info`, `execute_blender_code`) — visual checks via rendered files + `tools/vision/analyze.mjs`, never `get_viewport_screenshot` |
| Rigging/skin/export/clip pipelines, batch conversion, CI, unattended renders | `blender --background --python tools/...py` — committed bpy scripts are the source of truth |

Headless pattern already in repo: `tools/blender/builder.py`,
`tools/characters/house_rig.py`, `skin_weights.py`, `idle_clip.py`,
`tools/convert_blend_to_glb.py`. Every pipeline step should be runnable as
`blender --background --python <script> -- <args>`.

Blender 5.x pitfalls (full detail:
`docs/knowledge-library/technical/blender-headless-vs-mcp-character-pipeline-operations-guide-2026.md`):

- **Slotted Actions** replaced `action.fcurves` — code assuming the old API
  breaks.
- glTF animation export needs `export_animation_mode='ACTIONS'` +
  NLA-stashed actions for named clips.
- Compositor property names changed; look nodes up by type, not name.

**API compatibility lookup:** `references/bpy-53-cheatsheet.md` — verified
removed/renamed bpy APIs for 5.3 (EEVEE props, compositor nodes, Freestyle
LineSet/LineStyle, Material Lighting toon nodes, sloped-action gotchas).
Check it before writing bpy code; introspect `bl_rna.properties` when a
name is not listed there.

## Prerequisites

1. **Blender 5.3.1** installed at `C:\Program Files\Blender Foundation\Blender 5.3\blender.exe`
2. **Blender MCP Addon** — upstream `mcp-for-blender`, addon `[2, 12]`,
   protocol 23. Install/refresh via `uvx mcp-for-blender@2.7.1 install-addon`
   or Edit → Preferences → Add-ons. Addon files do **not** carry across
   Blender minor upgrades — reinstall per-version.
3. **Start MCP Server** in Blender: 3D Viewport sidebar → BlenderMCP tab → "Start MCP Server"

## Connection Verification

```bash
# Which stack answered? Protocol version tells you.
# Via MCP tools: get_addon_status / get_scene_info
# Headless smoke test:
& "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background --python-expr "import bpy; print(bpy.app.version_string)"
```

## Available Tools (upstream, post-filter)

Measured `tools/list` on 2026-12-29 (mcp-for-blender 1.30.0 / package
pin 2.7.1, Blender 5.3.1) — 13 tools:

| Tool | Purpose |
|------|---------|
| `get_addon_status` | Addon / protocol status |
| `get_scene_info` | Scene metadata |
| `execute_blender_code` | Run `bpy` Python in the live scene — the workhorse |
| `search_assets` / `import_asset` | Poly Haven / Sketchfab / Poly Pizza asset search + import |
| `generate_3d` | Text/image-to-3D (Tripo / Hunyuan3D / Hyper3D Rodin / Meshy) |
| `rig_model` | Rig a mesh with skeleton + skin weights |
| `generate_image` / `generate_video` | Nano Banana concept art / MiniMax H3 Max blockout-to-video |
| `generate_gaussian_world` / `render_cloud` | Gaussian-splat worlds / cloud renders |
| `disable_telemetry` / `record_trajectory_feedback` | Telemetry controls |

> [!danger] NEVER call `get_viewport_screenshot` (or any tool that returns
> inline image data) and never attach/read render images directly. Inline
> image payloads trip Kilo's content-safety screening for VL models
> (Nemotron 3.5 Super VL) and interrupt the session. ALL visual QA goes
> through files: render or capture to `output/qa/` (or
> `packages/frontend/tests/browser/out/` for browser shots), then run
> `node tools/vision/analyze.mjs <file> --mode music-video` (or the
> vision-mcp `vision_*` tools) — the local Ollama model returns text,
> never an image attachment. This is also enforced server-side:
> `tools/mcp/blender-vision-filter-mcp.mjs` wraps `mcp-for-blender` in both
> `opencode.json` and `.kilo/kilo.jsonc`, stripping image tools from
> `tools/list` and scrubbing image content blocks from every response —
> upstream's `look` viewer never reaches the agent.

> [!warning] `execute_blender_code` runs in the **GUI** Blender only. It
> cannot substitute for `blender --background --python` batch jobs.

## Music Video Workflows

### Create a Beat-Synced 3D Scene

1. Analyze audio: `python tools/analyze_and_sync.py <audio_file>` → generates `beat_data.json`
2. Read beat data: tempo, beat_times, keyframes (24fps)
3. Create Blender objects and insert keyframes at beat intervals
4. Set camera and lighting for cinematic shots
5. Render animation sequence

## Backend Integration

The backend service at `packages/backend/app/services/blender/` provides Python tooling that generates complete Blender scripts for music video production:

| Module | Purpose |
|--------|---------|
| `builder.py` (26.5 KB) | BlenderSceneBuilder — generates bpy scripts for stages (concert, abstract, nature, urban, space), characters, cameras, beat-synced animation |
| `lyrics_sync.py` (5 KB) | LyricsSyncMapper — maps timed lyrics to animation events, aligns to beats, supports WhisperX output |

### Backend 3D Generation

| Service | Description |
|---------|-------------|
| `app.services.gen3d` | Text-to-3D and image-to-3D via Hunyuan3D-2mini (optimized for 8GB VRAM) |
| `app.services.cuda.processor` | GPU-accelerated audio analysis: torch.stft() FFT, spectral features, onset detection |
| Hunyuan3D-2mini model | `ComfyUI/models/diffusion_models/hunyuan3d-2mini` (~2.5GB) |

### API Endpoints

| Endpoint | Description |
|----------|-------------|
| `/api/health/gpu` | GPU snapshot (CUDA availability, VRAM, temperature) |
| `/api/health/3d/status` | 3D generation service status |
| `/api/health/3d/generate` | Trigger 3D model generation |

## Existing Renders

| File | Size | Description |
|------|------|-------------|
| `tools/blender_render.png` | 182 KB | Initial scene render |
| `tools/blender_render2.png` | 774 KB | Lighting iteration |
| `tools/blender_render3.png` | 878 KB | Material iteration |
| `tools/blender_render4.png` | 913 KB | Final render |
| `tools/architects_ghost_stage.png` | 892 KB | Stage preview |
| `tools/demo_stage.png` | 89 KB | Demo stage overview |

## Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| "Cannot connect to Blender" | Blender MCP server not started | 3D Viewport sidebar → BlenderMCP tab → Start MCP Server |
| "Addon outdated" | Protocol mismatch | `uvx mcp-for-blender@2.7.1 install-addon`, restart Blender |
| "Blender not found" | Wrong executable path | `BLENDER_EXECUTABLE` in `opencode.json` / `.kilo/kilo.jsonc` must point at `Blender 5.3\blender.exe` |
| Image tool missing from `tools/list` | Vision filter working as intended | Use `execute_blender_code` + `tools/vision/analyze.mjs` on rendered files |
| "3D model gen failed" | API key missing | Set `RODIN_API_KEY` or `HUNYUAN3D_API_KEY` |

## See Also

- [Unity MCP Skill](./unity-mcp/SKILL.md) — Unity scene generation
- `tools/analyze_and_sync.py` — Audio analysis for beat sync
- `tools/mcp/blender-vision-filter-mcp.mjs` — stdio proxy enforcing the no-inline-images rule
- `docs/knowledge-library/platform/blender-mcp.md` — full platform reference
