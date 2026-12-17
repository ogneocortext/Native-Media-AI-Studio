---
title: bpy.data — Blender Data Blocks API
category: blender-api
subcategory: data
date: 2026-12-08
type: reference
---

# bpy.data — Blender Data Blocks API

## Overview

`bpy.data` provides access to all data blocks in Blender — meshes, materials, cameras, lights, objects, collections, textures, images, and more. This is heavily used in this project for scene cleanup, object management, and material assignment.

## Primary Collections

| Collection | Type | Common Use |
|------------|------|------------|
| `bpy.data.objects` | `bpy.types.bpy_prop_collection` | All objects in the file — used for iteration and deletion |
| `bpy.data.meshes` | `bpy.types.bpy_prop_collection` | Mesh data blocks — removed during scene cleanup |
| `bpy.data.materials` | `bpy.types.bpy_prop_collection` | Material data blocks — removed during scene cleanup |
| `bpy.data.cameras` | `bpy.types.bpy_prop_collection` | Camera data blocks — removed during scene cleanup |
| `bpy.data.lights` | `bpy.types.bpy_prop_collection` | Light data blocks — removed during scene cleanup |
| `bpy.data.collections` | `bpy.types.bpy_prop_collection` | Collection data blocks |

## Common Patterns

### Scene cleanup (most common pattern in this repo)
```python
import bpy

# Select and delete all objects
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

# Remove orphaned data blocks
for block in bpy.data.meshes:
    bpy.data.meshes.remove(block)
for block in bpy.data.materials:
    bpy.data.materials.remove(block)
for block in bpy.data.cameras:
    bpy.data.cameras.remove(block)
for block in bpy.data.lights:
    bpy.data.lights.remove(block)
```

### Iterate over all objects
```python
import bpy

for obj in bpy.data.objects:
    print(f"{obj.name} ({obj.type}) at {obj.location}")
```

### Create a new mesh data block
```python
import bpy

mesh = bpy.data.meshes.new("MyMesh")
obj = bpy.data.objects.new("MyObject", mesh)
bpy.context.scene.collection.objects.link(obj)
```

### Get or create a material
```python
import bpy

mat = bpy.data.materials.get("MyMaterial")
if mat is None:
    mat = bpy.data.materials.new("MyMaterial")
    mat.diffuse_color = (1.0, 0.5, 0.0, 1.0)
```

## Related Topics

- [[bpy.context]] — Context API
- [[bpy.ops]] — Operators
- [[bpy.types.Object]] — Object type reference

## See Also

- [[/docs/knowledge-library/blender-mcp]] — Blender MCP integration
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness overview