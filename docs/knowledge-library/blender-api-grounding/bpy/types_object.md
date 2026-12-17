---
title: bpy.types.Object — Blender Object Type
category: blender-api
subcategory: types
date: 2026-12-08
type: reference
---

# bpy.types.Object — Blender Object Type

## Overview

`bpy.types.Object` is the base type for all Blender objects — meshes, cameras, lights, empties, curves, etc. Nearly every 3D operation in this project involves manipulating Object properties.

## Key Properties

| Property | Type | Description |
|----------|------|-------------|
| `name` | `str` | Object name |
| `type` | `str` | Object type ('MESH', 'CAMERA', 'LIGHT', 'EMPTY', etc.) |
| `location` | `mathutils.Vector` | Object location (X, Y, Z) |
| `rotation_euler` | `mathutils.Euler` | Object rotation (X, Y, Z in radians) |
| `scale` | `mathutils.Vector` | Object scale (X, Y, Z) |
| `data` | varies | Object data (Mesh, Camera, Light, etc.) |
| `parent` | `bpy.types.Object` | Parent object |
| `children` | `bpy.types.bpy_prop_collection` | Child objects |
| `hide_viewport` | `bool` | Hide in viewport |
| `hide_render` | `bool` | Hide in render |
| `visible_get()` | `bool` | Check if object is visible |

## Common Patterns

### Create and link a new object
```python
import bpy

mesh = bpy.data.meshes.new("MyMesh")
obj = bpy.data.objects.new("MyObject", mesh)
bpy.context.scene.collection.objects.link(obj)
```

### Set object location, rotation, scale
```python
import bpy

obj = bpy.data.objects["MyObject"]
obj.location = (1.0, 2.0, 3.0)
obj.rotation_euler = (0.0, 0.0, 1.57)  # 90 degrees around Z
obj.scale = (2.0, 2.0, 2.0)
```

### Set object visibility
```python
import bpy

obj = bpy.data.objects["MyObject"]
obj.hide_viewport = False
obj.hide_render = False
```

### Parent objects
```python
import bpy

parent = bpy.data.objects["Parent"]
child = bpy.data.objects["Child"]
child.parent = parent
```

### Hide/Unhide objects
```python
import bpy

obj = bpy.data.objects["MyObject"]
obj.hide_viewport = True  # Hide in viewport
obj.hide_render = True  # Hide in render
```

## Related Topics

- [[bpy.data]] — Data blocks API
- [[bpy.context]] — Context API
- [[mathutils.Vector]] — Math utilities

## See Also

- [[/docs/knowledge-library/blender-mcp]] — Blender MCP integration
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness overview