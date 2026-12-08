---
title: bpy.context — Blender Context API
category: blender-api
subcategory: context
date: 2026-12-08
type: reference
---

# bpy.context — Blender Context API

## Overview

`bpy.context` provides access to Blender's current context — the active scene, selected objects, active object, view layer, window, and more. This is the most frequently used entry point in this project's Blender automation code.

## Primary Properties

| Property | Type | Description |
|----------|------|-------------|
| `bpy.context.scene` | `bpy.types.Scene` | The active scene — contains render settings, frame range, objects, collections |
| `bpy.context.active_object` | `bpy.types.Object` | The currently selected/active object |
| `bpy.context.selected_objects` | `list[bpy.types.Object]` | List of all selected objects |
| `bpy.context.view_layer` | `bpy.types.ViewLayer` | Active view layer — controls visibility and render layer membership |
| `bpy.context.window` | `bpy.types.Window` | Active Blender window |
| `bpy.context.window_manager` | `bpy.types.WindowManager` | Window manager — operators, keyconfigs, addon preferences |
| `bpy.context.preferences` | `bpy.types.Preferences` | User preferences — addon preferences, keymaps, system settings |

## Common Patterns

### Access scene properties
```python
import bpy
scene = bpy.context.scene
print(scene.render.engine)          # 'CYCLES' or 'BLENDER_EEVEE'
print(scene.render.resolution_x)    # 1920
print(scene.render.resolution_y)    # 1080
print(scene.render.fps)             # 24
print(scene.frame_start)            # 1
print(scene.frame_end)              # 250
```

### Get selected objects
```python
import bpy
for obj in bpy.context.selected_objects:
    print(obj.name, obj.type)
```

### Access addon preferences (Cycles GPU config)
```python
import bpy
prefs = bpy.context.preferences.addons.get('cycles')
if prefs:
    cprefs = prefs.preferences
    cprefs.get_devices()
    cprefs.compute_device_type = 'CUDA'
    for device in cprefs.devices:
        device.use = (device.type == 'CUDA')
```

## Related Topics

- [[bpy.data]] — Data blocks (meshes, materials, objects)
- [[bpy.ops]] — Operators (object selection, deletion, import/export)
- [[bpy.types.Object]] — Object type reference

## See Also

- [[/docs/knowledge-library/blender-mcp]] — Blender MCP integration
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness overview