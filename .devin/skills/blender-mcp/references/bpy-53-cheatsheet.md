# bpy API cheatsheet — Blender 5.3 (verified)

Lookup table for agent-written bpy scripts. Every row was verified against
the installed Blender 5.3.1 (`blender --background` RNA introspection) or
the 5.x manual on 2026-12-29. When in doubt, introspect — do not guess:

```python
# Run inside Blender (headless or MCP execute_blender_code):
props = sorted(bpy.data.linestyles.new("p").bl_rna.properties.keys())
props = sorted(bpy.context.scene.eevee.bl_rna.properties.keys())
[b.bl_idname for b in bpy.types.CompositorNode.__subclasses__()]
```

## Render engine

| Use | Wrong | Right (5.3) |
|---|---|---|
| EEVEE Next | `'BLENDER_EEVEE_NEXT'` | `'BLENDER_EEVEE'` — the enum was renamed back; `BLENDER_EEVEE_NEXT` raises `item.attr = val: enum not found` |

## EEVEE (`scene.eevee`)

All of these exist in 5.3.1 (verified): `taa_render_samples`, `taa_samples`,
`use_fast_gi`, `fast_gi_method`, `fast_gi_bias`, `fast_gi_distance`,
`fast_gi_quality`, `fast_gi_ray_count`, `fast_gi_resolution`,
`fast_gi_step_count`, `fast_gi_thickness_near`, `use_raytracing`,
`use_shadows`, `use_shadow_jitter_viewport`, `use_taa_reprojection`,
`use_volumetric_shadows`, `volumetric_*`, `shadow_*`, `gi_*`.

| Removed / wrong | Correct |
|---|---|
| `fast_gi_ao` | `fast_gi_bias` |
| `use_ssr` (screen-space reflections) | `use_raytracing = False` — SSR was replaced by ray-traced reflections |
| assuming `taa_render_samples` alone | both `taa_render_samples` and `taa_samples` exist; set both, guard with `hasattr` for point-release drift |

## Compositor (`scene.node_tree`)

| Removed in 5.0 | Replacement |
|---|---|
| `CompositorNodeSeparateRGBA` | `CompositorNodeSeparateColor` — outputs `Red`/`Green`/`Blue`/`Alpha` |
| `CompositorNodeCombineRGBA` | `CompositorNodeCombineColor` — inputs `Red`/`Green`/`Blue`/`Alpha` |
| `scene.render.use_compositing` | gone (pre-2.8 API); the compositor runs when `scene.use_nodes = True` |

## Freestyle (verified prop lists, 5.3.1)

Enable: `scene.render.use_freestyle = True` **and**
`view_layer.use_freestyle = True`, then
`fs = view_layer.freestyle_settings` (`scene.render.layers[...]` is gone).

LineSet (`fs.linesets.new(name)`): valid selectors include
`select_silhouette`, `select_crease`, `select_border`, `select_contour`,
`select_external_contour`, `select_suggestive_contour`, `select_ridge_valley`,
`select_material_boundary`, `select_edge_mark`, `select_by_edge_types`,
`select_by_visibility`, `select_by_face_marks`, `select_by_collection`,
`select_by_image_border`, plus `exclude_*` mirrors and `visibility`.

LineStyle (`lineset.linestyle`) — verified props:
`color`, `alpha`, `thickness`, `caps` (`'BUTT'`/`'ROUND'`/`'SQUARE'`),
`use_chaining`, `chaining` (`'PLAIN'`/`'SKETCHY'`), `thickness_position`,
`thickness_modifiers` (`.new('NOISE')` etc.), `color_modifiers`,
`alpha_modifiers`, `geometry_modifiers`, `use_nodes`, dash/split/length
properties.

| Wrong (pre-2.8 names — AttributeError) | Correct |
|---|---|
| `ls.use_smooth` / `use_distance` / `use_sampling` | **do not exist** — use `caps='ROUND'`, `use_chaining=True` |
| `ls.cap_style` / `ls.corner_style` | `ls.caps` (single enum, not per-corner) |
| `lineset_select.visibility_*` | `lineset.select_by_visibility`, `select_silhouette`, etc. |

## Toon / cel shading (EEVEE Next)

Shader-to-RGB is deprecated for EEVEE Next. Use the Material Lighting
nodes — **all light-aware nodes must feed `ShaderNodeLightAccumulation`
inputs** (anywhere else they are not evaluated per-light):

- `ShaderNodeLightAccumulation` — the hub; `Shader` output → material
  `Surface`. Inputs include `Diffuse Light`, `Diffuse Color`,
  `Glossy Light`, `Glossy Color`.
- `ShaderNodeLightEvaluation` — `mode='DIFFUSE'` or `'GLOSSY'`; inputs
  `Position`, `Normal`, `Roughness`; output `Factor`.
- `ShaderNodeLightInfo` — outputs `Color`, `Power`, `Position`
  (**no `Direction`** — that is a Light Evaluation output).
- `ShaderNodeShadowRaycast` — input `Softness` (0.0 = crisp cel shadow),
  output `Color` shadow mask.

Reference implementation: `tools/blender/builder.py::create_toon_material`.

## Actions / animation

- Slotted Actions replaced `action.fcurves` — key via
  `action.layer_collection` / slots, or NLA strips. Code assuming
  `fcurve` paths breaks silently.
- glTF animation export needs `export_animation_mode='ACTIONS'` and
  NLA-stashed actions for named clips (`tools/characters/idle_clip.py`).

## Headless gotchas (repo-proven)

- `bpy.ops.mesh.primitive_*` / `bpy.ops.object.*` context-dependent
  operators are fragile in `--background`; prefer `bpy.data.meshes.new`
  + `from_pydata` (see `tools/characters/styles/anime_cel/maya_dj.py`).
- HouseRig_v1 bones are mostly QUATERNION rotation mode — key
  `rotation_quaternion` (via `Euler().to_quaternion()`), not
  `rotation_euler`; euler keys are silent no-ops on those bones.
- `color_ramp.elements` has only 2 default stops — `.new(pos)` for
  extras, never index `[2]`/`[3]`.
