---
title: bpy_extras.object_utils — Blender Extras Utilities
category: blender-api
subcategory: bpy_extras
date: 2026-12-08
type: reference
---

# bpy_extras.object_utils — Blender Extras Utilities

## Overview

`bpy_extras.object_utils` provides utility functions for working with Blender objects, most notably `world_to_camera_view` for projecting 3D coordinates to 2D camera space.

## Key Functions

| Function | Description |
|----------|-------------|
| `bpy_extras.object_utils.world_to_camera_view(scene, obj, coord)` | Project a 3D point to 2D camera space |

## Common Patterns

### Project 3D point to 2D camera space
```python
import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view

scene = bpy.context.scene
obj = bpy.data.objects["Camera"]
coord = mathutils.Vector((1.0, 2.0, 3.0))

co_2d = world_to_camera_view(scene, obj, coord)
print(f"2D position: {co_2d.x}, {co_2d.y}")  # Normalized 0-1 coordinates
print(f"Depth: {co_2d.z}")  # Depth from camera
```

### Check if object is visible in camera
```python
import bpy
from bpy_extras.object_utils import world_to_camera_view

scene = bpy.context.scene
cam = bpy.data.objects["Camera"]
obj = bpy.data.objects["SomeObject"]
obj_loc = obj.matrix_world.translation

co_2d = world_to_camera_view(scene, cam, obj_loc)
is_visible = 0.0 <= co_2d.x <= 1.0 and 0.0 <= co_2d.y <= 1.0 and co_2d.z > 0
```

## See Also

- [[bpy.context]] — Context API
- [[bpy.types.Object]] — Object type
- [[mathutils.Vector]] — Math utilities
- [[/docs/knowledge-library/blender-mcp]] — Blender MCP integration
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness overview