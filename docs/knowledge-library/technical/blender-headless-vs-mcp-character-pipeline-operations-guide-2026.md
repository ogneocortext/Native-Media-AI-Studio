---
tags:
  - technical
aliases:
  - Blender Headless vs MCP: Character Pipeline Operations Guide
cssclasses:
  - technical-guide
date: 2026-11-08
type: synthesis
---

> [!info] Purpose
> Decide how each step of the rigged hero-character build (stylized
> DJ for the visualizer stage-env) should run — headless
> `blender -b -P` scripts vs live blender-mcp sessions — and record
> the Blender 5.x API pitfalls that break naive scripts.

> [!warning] Stale as of 2026-12-29
>
> The repo-local protocol-4 fork described below (`blender-mcp-bridge.mjs`
> + `blender_mcp_addon.py`) was deleted; upstream `mcp-for-blender`
> behind `blender-vision-filter-mcp.mjs` is now the only MCP stack, on
> Blender 5.3.1 / addon `[2,12]` / protocol 23 / pin `@2.7.0`. Inline
> image tools are filtered server-side — viewport screenshots are no
> longer an MCP capability; visual QA goes file → `tools/vision/analyze.mjs`.
> Headless guidance and the 5.x API pitfalls remain valid.

---

## Overview

This repo drives Blender 5.3 two ways that are **not
interchangeable**:

1. **Headless CLI** — `blender --background --python script.py -- args`,
   invoked via `subprocess` from backend services. Proven pattern:
   `gen3d_service.py` decimate (180 s timeout), `texture_glb.py`
   T0/T1 texture stage (300 s), `generate_thumbnail.py`,
   `frame_package.py`, `tri_ladder.py`.
2. **MCP stack** — upstream `mcp-for-blender` behind
   `tools/mcp/blender-vision-filter-mcp.mjs` (was: two stacks sharing
   TCP port 9876; the repo-local fork was deleted 2026-12-29):
   - *Upstream*: `mcp-for-blender` pinned `@2.7.0` in agent configs
     (`blender_adapter.py` spawns unpinned `uvx mcp-for-blender`).
     ≥2.4 consolidated the tool surface: `look`
     replaced `get_viewport_screenshot` (now filtered out entirely by
     the vision wrapper), `generate_3d` /
     `search_assets`+`import_asset` replaced the per-source asset tools,
     and `describe_node_type`/`bpy_api_lookup`/`export_scene` were
     removed in favor of `execute_blender_code`. 2.4.0 added
     `generate_image`/`generate_video` (blockout→video) and switched the
     license MIT → GPL-3.0+. Addon protocol is 23 upstream (was 15).
     See [[blender-mcp]] for the full notes.

The MCP stack requires a **GUI Blender** with the addon server
started; the addon explicitly refuses `-b`. MCP adds
human-edit capture and live-scene access — headless cannot
replicate interactive authoring. Headless adds
reproducible, timeout-bounded subprocess calls the backend already
uses.

## Capability matrix (character pipeline steps)

| Step | `blender -b -P` | MCP | Notes |
|---|---|---|---|
| Mesh cleanup / decimate / retopo | ✅ proven | ✅ same bpy | identical either way |
| UV unwrap | ✅ `smart_project` proven | ✅ | only live-unwrap feedback lost |
| Materials / Principled nodes | ✅ proven | ✅ | — |
| Bone creation (EditBone data API) | ✅ pure data, no context | ✅ | HouseRig_v1's ~49 bones are a data table |
| Rigify metarig → generate | ✅ `rigify.generate.generate_rig`, enable addon headless | ✅ | needs `addon_enable(module="rigify")` |
| Weight painting | ⚠️ `ARMATURE_AUTO` + `vertex_groups[].add()` scriptable; heat weights low quality on stylized meshes | ✅ human can hand-paint between calls | GUI wins for touch-up |
| Mixamo FBX import | ✅ `import_scene.fbx` params verified | ✅ easier iterate | retarget is bespoke script either way |
| NLA/action management, clip baking | ✅ | ✅ | Slotted Actions (4.4+) — see pitfalls |
| GLB export (skins + animations) | ✅ repo precedent (`convert_blend_to_glb.py`) | ✅ | `export_animation_mode='ACTIONS'` + NLA-stash per clip |
| Still renders (Workbench/Cycles/Eevee) | ✅ proven | ✅ | EEVEE `-b` works on this GPU; verify `scene.eevee.*` names vs 4.x |
| Viewport screenshots / visual QA | ❌ no `screen`/`window` in `-b` (5.2 `gpu.init()` may help) | ✅ addon's screenshot path | **MCP's killer feature** |
| Interactive sculpting / manual modeling | ❌ | ✅ | stylized hero benefits enormously |
| Long ops (>2 min) | ✅ subprocess timeout, raise as needed | ⚠️ bridge caps `execute_code` ~120 s; Blender keeps running after client timeout (zombie, no cancel) | batch → headless; MCP → chunk |

**Bottom line:** every pipeline *step* is headless-scriptable; what
headless lacks is interactive authoring affordances, viewport
screenshots for agent QA, and safe long-running MCP ops.

## Blender 5.x API pitfalls (verified against release notes + repo code)

1. **Slotted Actions (mandatory 5.0):** `action.fcurves`,
   `action.groups`, `action.id_root` **removed**. F-curves live at
   `action.layers[i].strips[i].channelbag(slot).fcurves`.
   `keyframe_insert` still manages slots. The deleted fork addon's
   `_snapshot_animation` (`blender_mcp_addon.py:860`) read
   `action.fcurves` — broken on 5.x; moot now that the fork is gone.
2. **Bone hide/select moved** to `pose.bones[i]`, not edit bones.
3. **Mist pass renamed** (`mist_settings.start/.depth`) — already
   handled in `frame_package.py`.
4. **Compositor changes:** `Output File` `media_type` must be set to
   `'IMAGE'` (defaults to multilayer EXR); no `IndexOB` socket —
   `frame_package.py:19-28` documents all of this verified on 5.2.3.
5. **Geometry Nodes modifier API rewritten** (5.2) — irrelevant unless
   the character uses GN modifiers.
6. **`gpu.init()`** new in 5.2 — GPU access possible in `--background`.
7. **glTF export:** `export_animation_mode` ∈ `ACTIONS` (default;
   each action = one glTF animation named by action/NLA track),
   `ACTIVE_ACTIONS`, `NLA_TRACKS`, `SCENE`. Clip-library recipe:
   **stash each clip as its own NLA track, track name = clip name**,
   export `ACTIONS`.
8. **KTX2/BasisU:** Blender's glTF importer can't read
   `KHR_texture_basisu` — `texture_glb.py` already skips; export
   textured GLBs *before* KTX2 compression.
9. **Rigify in `-b`:** `preferences.addon_enable` writes user prefs —
   enable once interactively or in the build script.
10. **Eevee settings renamed** vs 4.x — Workbench is the safe preview
    engine (`texture_glb.py` precedent).

## Recommended workflow: three-phase hybrid

**Phase 1 — Interactive authoring via MCP (GUI Blender):** model the
stylized low-poly DJ; QA loop = `get_viewport_screenshot` after each
`execute_blender_code` chunk. Persist every action as bpy — the MCP
session is a debugging/preview surface, not the source of truth.

**Phase 2 — Rig + weights + animation (script-first, MCP-assisted):**
- HouseRig_v1 as a data table (~49 base / 61 hero bones,
  Mixamo-compatible names, ≤4 influences/vertex) → `EditBone` entries,
  pure headless-safe bpy.
- Weights: `ARMATURE_AUTO` first; `vertex_groups[].add()` fixes;
  interactive weight-paint only where heat weights fail.
- Clips: one NLA track per clip (name = clip name) → `ACTIONS` export.
  Mixamo FBX retarget per `browser-character-pipeline-verdicts-2026`
  §3 (name-map + two-bone IK foot-lock, 60 samples/s bake).
- Torture-test clip is the rig acceptance gate (arms overhead, ±90°
  pronation, fist, deep squat, high knee, head ±70°, jaw+blink).

**Phase 3 — Reproducible export (headless):** `.blend` →
`tools/import/convert_blend_to_glb.py hero_dj.blend --public` (Y-up, apply,
animation baking, Media Library + `/models/blends/`). Better: author
the whole build as one committed bpy script runnable identically via
`blender -b -P` and MCP `execute_code` — matches the repo's
spec→bpy-script philosophy.

## Gaps requiring new tooling

1. **No rigging/character bpy scripts exist** (greenfield): need
   `tools/characters/` — `house_rig.py` (bone table → armature),
   `skin_weights.py` (auto-weights + ≤4-influence enforcement, glTF
   hard limit), `retarget_mixamo.py`, `export_clips.py` (NLA-stash →
   `ACTIONS` GLB). All headless-safe.
2. **Repo MCP bridge is thin:** 120 s `execute_code` cap, no
   `get_guide`/workflow-guide resources, screenshot returns filepath.
   Upstream `mcp-for-blender` ≥2.4 has the consolidated tool set
   (`look`, `get_guide`, `generate_3d`); `opencode.json` was bumped to
   `@2.5.0` on 2026-12-14 — restart the opencode Blender server to pick
   it up, or extend the repo bridge for heavy authoring.
3. **Addon `_snapshot_animation` broken on 5.x slotted actions** (above).
4. **No weight/rig QA script** — T-VID-26's intake gate has a planned
   script seam but nothing implemented; the character build is the
   natural first consumer.
5. **`frame_package.py` pose pass deferred** pending the rigged
   character — this build creates that binding.
6. **Blender discovery duplicated 4×** (`config.py`, `gen3d-texture.py`,
   `native_open.py`, `convert_blend_to_glb.py`) with divergent
   candidate lists; `gen3d_service.py` hardcodes the 5.2 path —
   consolidate before adding call sites.

## Related
- [[mcp-for-blender-official-docs-digest-tool-semantics-env-config-and-upgrade-notes-2026]] :see-also — MCP for Blender official docs digest: tool semantics, env config, and upgrade notes

- [[browser-character-pipeline-verdicts-2026|browser-character-pipeline-verdicts-2026]] — HouseRig_v1 spec (49/61 bones, Mixamo names, offline retarget recipe)
- [[3d-bones-ai-skin-pipeline-2026|3d-bones-ai-skin-pipeline-2026]] — Gap 6 intake gate, bones/skin architecture
- [[ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026|ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026]] — why generated meshes can't be rigged; ranked character paths
- [[blender-mcp|blender-mcp]] — existing MCP integration doc
- [[texture-generation-stage-for-ai-generated-3d-assets-2026|texture-generation-stage-for-ai-generated-3d-assets-2026]] — T1 concept projection reuses this for hero texture

## Sources

- Repo: `tools/mcp/blender-vision-filter-mcp.mjs`, `packages/backend/app/adapters/blender_adapter.py`, `packages/backend/app/services/gen3d/{decimate_glb,texture_glb,apply_chrome}.py`, `tools/import/convert_blend_to_glb.py`, `tools/blender/{builder,frame_package,tri_ladder}.py`, `packages/backend/app/api/native_open.py` (fork bridge/addon deleted 2026-12-29)
- Blender 5.0/5.1/5.2 release notes (slotted actions, compositor, GN API, `gpu.init()`), Blender glTF exporter 5.0 API listing
- Upstream `mcp-for-blender` (PyPI; agent configs pinned `@2.7.0`, `blender_adapter.py` unpinned), ahujasid/blender-mcp addon protocol history; 2.4.0 "Blockout to Video" + tool consolidation + GPL relicense per mcp-for-blender.com changelog
