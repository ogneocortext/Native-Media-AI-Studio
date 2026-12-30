---
tags:
  - technical
aliases:
  - Blender 5.3 bpy API compatibility cheatsheet
cssclasses:
  - technical-guide
date: 2026-12-30
type: concept
---

> [!info] Purpose
> Single lookup table of bpy APIs that changed or were removed in Blender
> 5.x, so agents writing Blender Python stop rediscovering the same
> breakages. Companion to the skill reference
> `.claude/skills/blender-mcp/references/bpy-53-cheatsheet.md` (the short
> version agents load with the skill); this doc carries the why and the
> verification provenance.

---

## Overview

Every row below was hit for real in this repo (the anime builder rework,
T-PLT-234, 2026-12-29) or verified against the installed Blender 5.3.1 by
`blender --background` RNA introspection (`bl_rna.properties.keys()`),
not guessed from release notes. When a name is not in the table, introspect
before writing code — RNA names are the contract.

## Verified breakages

### Render engine enum

`scene.render.engine = 'BLENDER_EEVEE_NEXT'` raises
`item.attr = val: enum "BLENDER_EEVEE_NEXT" not found` — the 5.3 enum is
`'BLENDER_EEVEE'` (choices: `BLENDER_EEVEE`, `BLENDER_WORKBENCH`, `CYCLES`).

### EEVEE (`scene.eevee`)

Present in 5.3.1 (introspected): `taa_render_samples`, `taa_samples`,
`use_fast_gi`, `fast_gi_method`, `fast_gi_bias`, `fast_gi_distance`,
`fast_gi_quality`, `fast_gi_ray_count`, `fast_gi_resolution`,
`fast_gi_step_count`, `fast_gi_thickness_near`, `use_raytracing`,
`use_shadows`, `use_shadow_jitter_viewport`, `use_taa_reprojection`,
`use_volumetric_shadows`, `volumetric_*`, `shadow_*`, `gi_*`.

| Removed / wrong | Correct |
|---|---|
| `fast_gi_ao` | `fast_gi_bias` (owner catch, 2026-12-30) |
| `use_ssr` | `use_raytracing = False` — screen-space reflections were replaced by ray-traced reflections in EEVEE Next |
| assuming one TAA prop name | both `taa_render_samples` and `taa_samples` exist; `hasattr` guard for point-release drift |

### Compositor

| Removed in 5.0 | Replacement |
|---|---|
| `CompositorNodeSeparateRGBA` | `CompositorNodeSeparateColor` — outputs `Red`/`Green`/`Blue`/`Alpha` |
| `CompositorNodeCombineRGBA` | `CompositorNodeCombineColor` |
| `scene.render.use_compositing` | pre-2.8 API, gone; compositor runs when `scene.use_nodes = True` |

### Freestyle (introspected prop lists)

Enable path: `scene.render.use_freestyle = True` **and**
`view_layer.use_freestyle = True`, then
`fs = view_layer.freestyle_settings`. `scene.render.layers[...]` is gone.

LineSet selectors that exist: `select_silhouette`, `select_crease`,
`select_border`, `select_contour`, `select_external_contour`,
`select_suggestive_contour`, `select_ridge_valley`,
`select_material_boundary`, `select_edge_mark`, `select_by_edge_types`,
`select_by_visibility`, `select_by_face_marks`, `select_by_collection`,
`select_by_image_border`, plus `exclude_*` mirrors, `visibility`,
`edge_type_combination`, `edge_type_negation`.

LineStyle props that exist: `color`, `alpha`, `thickness`, `caps`
(`'BUTT'`/`'ROUND'`/`'SQUARE'`), `use_chaining`, `chaining`
(`'PLAIN'`/`'SKETCHY'`), `thickness_position`, `thickness_modifiers`,
`color_modifiers`, `alpha_modifiers`, `geometry_modifiers`, `use_nodes`,
dash/split/length/angle/round properties.

Names that **do not exist** (raise AttributeError if assigned):
`use_smooth`, `use_distance`, `use_sampling`, `cap_style`,
`corner_style`. This exact set was written, removed, and re-written
backwards during the 2026-12-29 anime rework — the introspected list
above is the arbiter.

### Toon / cel shading

Shader-to-RGB is deprecated for EEVEE Next. The Material Lighting nodes
are the replacement, with one hard rule: **every light-aware node must
feed a `ShaderNodeLightAccumulation` input** — outside the hub they are
not evaluated per-light.

- `ShaderNodeLightAccumulation` — hub; `Shader` output → material
  `Surface`. Inputs: `Diffuse Light`, `Diffuse Color`, `Glossy Light`,
  `Glossy Color` (transmission terms exist for refractive work).
- `ShaderNodeLightEvaluation` — `mode='DIFFUSE'`/`'GLOSSY'`; inputs
  `Position`, `Normal`, `Roughness`; output `Factor`.
- `ShaderNodeLightInfo` — outputs `Color`, `Power`, `Position`; there is
  **no `Direction`** output (that name belongs to Light Evaluation).
- `ShaderNodeShadowRaycast` — input `Softness` (0.0 = crisp cel shadow),
  output `Color` mask.

Working reference: `tools/blender/builder.py::create_toon_material`.

### Actions / animation

Slotted Actions replaced `action.fcurves` — key through layer/slot
channelbags or NLA; legacy fcurve paths break. glTF animation export
needs `export_animation_mode='ACTIONS'` plus NLA-stashed actions for
named clips (`tools/characters/idle_clip.py` is the working example).

## Headless gotchas (repo-proven)

- `bpy.ops.mesh.primitive_*` and friends are context-fragile under
  `--background`; build meshes via `bpy.data.meshes.new` + `from_pydata`
  (`tools/characters/styles/anime_cel/maya_dj.py`).
- HouseRig_v1 bones are mostly QUATERNION rotation mode — key
  `rotation_quaternion`, not `rotation_euler` (euler keys are silent
  no-ops; cost a full debug session on 2026-11-22).
- `color_ramp.elements` ships with 2 stops — `.new(pos)` for extras;
  indexing `[2]`/`[3]` raises IndexError.
- Joining `"\n"` in generated-script f-strings: a literal `"\\n"` produces
  backslash-n text, not a newline — two instances of this bug shipped in
  `builder.py` before compile-checking caught them.

## How to verify a name before using it

```python
# inside Blender (headless --python or MCP execute_blender_code)
print(sorted(bpy.data.linestyles.new("p").bl_rna.properties.keys()))
print(sorted(bpy.context.scene.eevee.bl_rna.properties.keys()))
print(sorted(bpy.context.scene.render.bl_rna.properties.keys()))
```

Node types: create the node inside a material/compositor tree and read
`node.inputs`/`node.outputs` names — socket names are localized-safe
only by type lookup, never by assumed name.

## Related

- [[blender-headless-vs-mcp-character-pipeline-operations-guide-2026]]:see-also — headless vs MCP workflow, same verification era
- `.claude/skills/blender-mcp/references/bpy-53-cheatsheet.md` — the skill-loadable short form of this table
- [[stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026]]:see-also — character modeling workflow this supports
