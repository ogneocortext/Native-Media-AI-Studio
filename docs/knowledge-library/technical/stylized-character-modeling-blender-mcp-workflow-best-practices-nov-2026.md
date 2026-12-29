---
tags:
  - technical
aliases:
  - character modeling best practices
  - blender mcp workflow
  - low poly game character
cssclasses:
  - technical-guide
date: 2026-11-22
type: synthesis
---

> [!info] Purpose
> Distilled best practices (researched Nov 2026) for improving stylized low-poly
> characters authored/iterated through Blender MCP — applied to hero_dj
> (T-VIZ-55) and reusable for future character work in this repo.

---

## Overview

Research pass before improving `hero_dj.glb`'s geometry. Sources: stylized
game-asset topology guides (Tripo, Creatune case study, QuickPoly, Theseus
thesis), AI×Blender agent workflows (JQ Visions, Codex+Blender walkthroughs),
and the Blender MCP ecosystem docs. Consensus is strong across sources.

## Character modeling rules (stylized low-poly, rigged)

- **Silhouette first, detail second.** Lock proportions in a grey-model
  blockout and approve before adding detail. Changing proportions after
  skinning/rigging multiplies correction cost (weights + cloth follow-through).
- **Spend polygons only where they deform or silhouette.** Clean quads/loops
  at shoulders, elbows, knees, mouth, eyes; triangles acceptable on flat,
  non-deforming areas. Avoid n-gons.
- **Edge loops follow deformation axes** — parallel to bend direction;
  radial loops around mouth/eyes for expression. Minimal loops at joints
  (often 3) placed to allow *exaggerated* stylized deformation.
- **Separate logical parts as separate meshes/materials** (jacket, shoes,
  skin, accent, face) — keeps retopo, texturing, and material swaps manageable.
- **Acceptance is visual, not metric.** Poly counts/vert counts don't prove
  quality — check recognizability at delivery scale from front/side/3-4
  views, and deformation in extreme poses.
- **Verify no open edges / consistent normals** before export; unified
  outward normals, quads dominant, real-world scale.

## Blender MCP / agent workflow rules

- **Work on a duplicate .blend, checkpoint before expensive ops** (topology
  changes, rig generation, batch animation). Never let the agent touch the
  only copy of a production file.
- **Stage-gated approvals**: blockout → approve proportions → detail →
  approve static state → rig → test extreme poses → animate. An agent that
  rigs a shape you haven't approved forces weight fixes on every change.
- **Inspect before mutating**: `get_scene_info` / `get_object_info` first;
  `execute_code` for everything else; `get_viewport_screenshot` for visual
  QA each gate.
- **Headless for reproducible steps, MCP for interactive look-dev** — the
  repo's split (see blender-headless-vs-mcp doc) holds: `blender -b --python`
  for pipeline steps, MCP `execute_code` for iterative sculpting/QA.
- **Blender 5.x addon reality (verified 2026-11-22, updated 2026-12-14)**:
  the mcp-for-blender addon is a single-file legacy addon at
  `%APPDATA%\Blender Foundation\Blender\<ver>\scripts\addons\blender_mcp.py`.
  After a minor-version upgrade the file does NOT carry over (issue #431) —
  reinstall per-version via `uvx mcp-for-blender@latest install-addon`, and
  if Blender was open during install, restart it (stale addon cache →
  "No module named blender_mcp"). Since 2.1 the addon self-updates from the
  sidebar / on startup, and `uvx mcp-for-blender@latest update` refreshes the
  server plus every installed addon copy (keeps `.bak`, `--dry-run` to
  preview). ≥2.4.0 is GPL-3.0+ (≤2.3.4 MIT) and renamed the tool surface —
  see [[blender-mcp]] §"Upstream mcp-for-blender 2.4+".
- **glTF export gotchas**: animations export as named clips via NLA-stashed
  actions + `export_animation_mode='ACTIONS'`; this repo's
  `tools/characters/idle_clip.py` regenerates the idle clip deterministically
  because .blend files here don't retain action data.
- **Runtime material reality**: hero_dj renders through three.js
  `MeshToonMaterial` — Blender material work only matters via `baseColor`,
  `baseColorTexture`, and vertex/UV data. PBR niceties (roughness, metallic,
  normal maps) are discarded by the toon swap unless explicitly carried over.

- **Vision QA model tiers (measured 2026-11-22, GTX 1070 Ti):**
  `gemma4:e2b-it-qat` (~19 s/image) is the rapid-iteration workhorse.
  `qwen3.5:4b` is installed and vision-capable and is the configured
  heavyweight/fallback (`tools/vision/vision-common.mjs`), but ~150 s/image
  here and leaks chain-of-thought on bare `--model` calls — reserve it for
  mapped modes (vizmode/compare) or milestone checks. `moondream` is
  auto-excluded (too weak even for describe). For geometry truth prefer
  numeric verification (pose-space bone heads, evaluated bbox, GLB sampler
  values) over VLM reads — it caught a real defect (Arm.R quaternion pin)
  that two VLM passes missed.
- **Rig gotcha that cost a full pass:** HouseRig_v1 bones are almost all
  QUATERNION rotation mode — `keyframe_insert("rotation_euler")` on them is
  a silent no-op. Author clips via `rotation_quaternion` +
  `Euler(...).to_quaternion()`, or normalize `rotation_mode` first.

- **Dec-2026 pipeline shift:** Generate the base mesh with Blender MCP
  `generate_3d` (Tripo/Hunyuan3D/Hyper3D Rodin/Meshy) or import via
  `search_assets`/`import_asset` (Sketchfab/Poly Haven) rather than
  modelling from primitives — the latter is the slowest, least reliable
  path. For complex/stylized characters, pair Blender MCP `rig_model`
  with the **afk-rig** sidecar MCP server: uploads a GLB, returns a
  rigged GLB with skin weights + animations in ~1 minute, then Blender
  MCP places it in the scene and plays a clip. Always load the relevant
  guide with `get_guide` before each domain (bpy, scene building,
  animation, rigging, retopology, materials).

## Applied to hero_dj (T-VIZ-55 follow-up)

The "underdeveloped" read traced to **geometry**, not shading: 690 verts of
assembled primitives (blocky head/hands, minimal deformation loops). The
texture pass (5 procedural maps, committed d14db430) added surface detail but
can't fix silhouette. Next lever per these rules: proportion-preserving
detail pass — bevels/loop cuts at silhouette edges (jacket hem, headphone
cups, shoe soles), quads at shoulder/elbow/knee deformation zones — then
re-export via `idle_clip.py` and re-verify in-scene.

## Related

- [[blender-headless-vs-mcp-character-pipeline-operations-guide-2026|blender-headless-vs-mcp-character-pipeline-operations-guide-2026]] :see-also
- [[stylized-3d-character-design-for-audio-reactive-visualization-2026|stylized-3d-character-design-for-audio-reactive-visualization-2026]] :see-also
