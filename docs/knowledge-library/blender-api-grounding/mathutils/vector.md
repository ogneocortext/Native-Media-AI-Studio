---
title: mathutils — Blender Math Utilities
category: blender-api
subcategory: mathutils
date: 2026-12-08
type: reference
---

# mathutils — Blender Math Utilities

## Overview

`mathutils` provides mathematical types used throughout Blender Python scripting — Vector, Matrix, Euler, Quaternion, Color, and kdtree. These are essential for positioning, rotating, and scaling objects in 3D space.

## Key Classes

| Class | Description | Common Use |
|-------|-------------|------------|
| `mathutils.Vector` | 3D vector | Object location, scale, direction |
| `mathutils.Matrix` | 4x4 matrix | Object transformation (location + rotation + scale) |
| `mathutils.Euler` | Euler rotation | Object rotation in radians |
| `mathutils.Quaternion` | Quaternion rotation | Alternative rotation representation |
| `mathutils.Color` | RGB color | Material colors, lighting colors |
| `mathutils.kdtree` | KD-tree | Spatial queries, nearest neighbor |

## Common Patterns

### Create and use a Vector
```python
import mathutils

loc = mathutils.Vector((1.0, 2.0, 3.0))
print(loc.x, loc.y, loc.z)
print(loc.length)  # Magnitude

# Vector addition
result = mathutils.Vector((1, 0, 0)) + mathutils.Vector((0, 1, 0))
# Vector((1.0, 1.0, 0.0))

# Vector scaling
scaled = mathutils.Vector((1, 2, 3)) * 2.0
# Vector((2.0, 4.0, 6.0))
```

### Create and use Euler rotation
```python
import mathutils

rot = mathutils.Euler((0.0, 0.0, 1.57), "XYZ")  # 90 degrees around Z
print(rot.x, rot.y, rot.z)
```

### Create and use a Matrix
```python
import mathutils

mat = mathutils.Matrix()
mat = mathutils.Matrix.Translation((1.0, 2.0, 3.0))
mat = mathutils.Matrix.Rotation(1.57, 4, "Z")  # 90 deg around Z, 4x4
mat = mathutils.Matrix.Scale(2.0, 4)  # Scale by 2.0
```

### Combine transformations
```python
import mathutils

mat = mathutils.Matrix.Translation((1, 2, 3)) @ mathutils.Matrix.Rotation(1.57, 4, "Z")
```

## Related Topics

- [[bpy.types.Object]] — Object type (uses mathutils for location, rotation, scale)
- [[bpy.context]] — Context API

## See Also

- [[/docs/knowledge-library/blender-mcp]] — Blender MCP integration
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness overview