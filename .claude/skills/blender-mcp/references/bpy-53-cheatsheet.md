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

## Compositor — node groups (5.0 migration, official)

Compositing is now a `CompositorNodeTree` data-block assigned to the scene.
`scene.node_tree` is **removed**; `scene.use_nodes` is **deprecated,
removed in 6.0** (always True, setting it does nothing — do not set it).
`scene.render.use_compositing` still exists — it is the Post Processing
toggle, safe to set True.

```python
ng = bpy.data.node_groups.new("MyComp", "CompositorNodeTree")
scene.compositing_node_group = ng
ng.interface.new_socket(name="Image", in_out="OUTPUT",
                        socket_type="NodeSocketColor")   # BEFORE linking!
out = ng.nodes.new("NodeGroupOutput")
rl  = ng.nodes.new("CompositorNodeRLayers")
ng.links.new(out.inputs["Image"], rl.outputs["Image"])
```

- `CompositorNodeComposite` is **removed** — the composite result is the
  group's OUTPUT interface socket; the first output must be a Color
  socket. Create the interface socket **before** linking or the render
  is black (sockets live on `ng.interface`, not on nodes).
- `CompositorNodeViewer` is backdrop preview only — it does NOT produce
  the render result.
- `bpy.ops.node.new_compositing_node_group` does NOT assign the group to
  the scene when called from a script — assign `scene.compositing_node_group`
  yourself (blender-projects #154823).
- `scene.compositing_node_group` itself is deprecated, removed in 6.0 —
  expect another migration; keep compositor code isolated.

| Removed in 5.0 | Replacement |
|---|---|
| `CompositorNodeSeparateRGBA` / `CombineRGBA` | `CompositorNodeSeparateColor` / `CompositorNodeCombineColor` (outputs/inputs `Red`/`Green`/`Blue`/`Alpha`) |
| `CompositorNodeMixRGB` | `ShaderNodeMix` with `data_type='RGBA'` + `blend_type` (`'SCREEN'`, `'MULTIPLY'`, …); color A/B are the `NodeSocketColor` inputs |
| `CompositorNodeGlare` props (`glare_type`, `quality`, `mix`, `threshold`) | socket-driven: `glare.type='FOG_GLOW'` (fallback `inputs['Type']`), `inputs['Quality'/'Threshold'/'Strength'/'Size']` |
| `CompositorNodeColorBalance` props (`correction_method`, `lift/gamma/gain`) | `inputs[2]` Type menu `'Lift/Gamma/Gain'`, color values at `inputs[4]`/`[6]`/`[8]` (Lift/Gamma/Gain RGBA) |
| `CompositorNodeLensdist` input `'Distort'` | `'Distortion'` (+ `'Dispersion'`) |
| File Output `file_slots`/`layer_slots`/`base_path` | `directory` + `file_name` inputs, `file_output_items` |

Verified node types present in 5.3.1 compositor groups: `RLayers`,
`Viewer`, `ColorBalance`, `HueSat`, `Glare`, `SeparateColor`,
`CombineColor`, `Translate`, `BrightContrast`, `Tonemap`, `Lensdist`,
`Blur`, `VecBlur`, `Bilateralblur`, `SetAlpha`, `AlphaOver`, `Transform`,
`Rotate`, `Scale`, `Flip`, `Crop`, `Displace`, `MapUV`, `Cryptomatte`,
`IDMask`, `Pixelate`, `Inpaint`, `Normalize`, `StringToImage`,
`SwitchView`, `OutputFile`, `MovieClip`, mask nodes, `NodeGroupInput`/
`NodeGroupOutput`. `CompositorNodeComposite`, `CompositorNodeMixRGB`,
`CompositorNodeMix` are undefined.

## Other 5.x API changes worth knowing

- **Sky Texture**: `sun_direction`, `turbidity`, `ground_albedo` inputs
  removed (5.0).
- **Point Density texture node** removed (5.0).
- **5.1**: `sculpt.sample_color` → `paint.sample_color`; Brush stroke
  behavior folded into `brush.stroke_method` enum (`use_airbrush` →
  `'AIRBRUSH'`, etc.); `UILayout.template_list(columns=)` deprecated.
- **5.1**: direct dict-like access to IDProperty storage removed.
- **5.2 LTS**: Geometry Nodes modifier inputs/outputs are real RNA
  properties now — `mod["socket_1"]` IDProperty paths are gone, use
  `mod.properties.inputs.<name>.value`; sculpt automasking moved to
  `mesh_automasking_settings` on Paint/Brush.
- **5.3**: colorspace `interop_id` alongside `name`; `OpenEXR` and
  `opentimelineio` are built-in importable modules.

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

## Principled BSDF inputs (verified socket names, 5.3.1)

Weight-suffixed names — the bare names raise KeyError:

| Wrong | Correct |
|---|---|
| `Subsurface` | `Subsurface Weight` (+ `Subsurface Radius`/`Scale`/`IOR`/`Anisotropy`) |
| `Subsurface Color` | does not exist — drop it |
| `Coat` | `Coat Weight` (+ `Coat Roughness`/`Coat IOR`/`Coat Tint`/`Coat Normal`) |
| `Transmission` | `Transmission Weight` (+ `Transmission Dispersion *`) |
| `Sheen` | `Sheen Weight` (+ `Sheen Tint`/`Sheen Roughness`) |

`Base Color`, `Metallic`, `Roughness`, `IOR`, `Alpha`, `Normal`,
`Emission Color`, `Emission Strength`, `Specular IOR Level`,
`Specular Tint`, `Thin Film IOR`/`Thickness`, `Diffuse Roughness`,
`Anisotropic`/`Rotation`, `Tangent`, `Weight` all exist.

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
