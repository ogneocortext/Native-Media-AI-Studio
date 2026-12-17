---
title: bpy.ops — Blender Operators API
category: blender-api
subcategory: ops
date: 2026-12-08
type: reference
---

# bpy.ops — Blender Operators API

## Overview

`bpy.ops` provides access to Blender's operators — the same operations available through the UI menus. Operators are the primary way to perform actions like selecting objects, deleting, importing/exporting files, and transforming objects.

## Commonly Used Operators

### Object Operations

| Operator | Description |
|----------|-------------|
| `bpy.ops.object.select_all(action='SELECT')` | Select all objects |
| `bpy.ops.object.select_all(action='DESELECT')` | Deselect all objects |
| `bpy.ops.object.delete(use_global=False)` | Delete selected objects |
| `bpy.ops.object.mode_set(mode='OBJECT')` | Switch to Object mode |
| `bpy.ops.object.mode_set(mode='EDIT')` | Switch to Edit mode |

### File Operations

| Operator | Description |
|----------|-------------|
| `bpy.ops.import_scene.gltf(filepath="...")` | Import GLTF/GLB file |
| `bpy.ops.export_scene.gltf(filepath="...", export_format='GLB')` | Export as GLB |
| `bpy.ops.wm.open_mainfile(filepath="...")` | Open a .blend file |
| `bpy.ops.wm.save_mainfile(filepath="...")` | Save current .blend file |

### Mesh Operations

| Operator | Description |
|----------|-------------|
| `bpy.ops.mesh.primitive_cube_add()` | Add a cube mesh |
| `bpy.ops.mesh.primitive_uv_sphere_add()` | Add a UV sphere |
| `bpy.ops.mesh.primitive_cylinder_add()` | Add a cylinder |

## Common Patterns

### Clear scene (most common pattern)
```python
import bpy

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
for block in bpy.data.meshes:
    bpy.data.meshes.remove(block)
for block in bpy.data.materials:
    bpy.data.materials.remove(block)
for block in bpy.data.cameras:
    bpy.data.cameras.remove(block)
for block in bpy.data.lights:
    bpy.data.lights.remove(block)
```

### Import GLTF/GLB
```python
import bpy

bpy.ops.import_scene.gltf(filepath="//model.glb")
```

### Export GLB
```python
import bpy

bpy.ops.export_scene.gltf(filepath="//output.glb", export_format="GLB")
```

## See Also

- [[bpy.context]] — Context API
- [[bpy.data]] — Data blocks
- [[bpy.types.Object]] — Object type reference
- [[/docs/knowledge-library/blender-mcp]] — Blender MCP integration
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness overview