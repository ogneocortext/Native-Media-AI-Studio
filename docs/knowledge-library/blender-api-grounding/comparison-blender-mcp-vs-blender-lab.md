---
title: Blender MCP Bridge vs Blender Lab MCP Server Comparison
category: blender-api
subcategory: comparison
date: 2026-12-08
type: comparison
---

# Blender MCP Bridge vs Blender Lab MCP Server

> [!warning] SUPERSEDED 2026-12-29
>
> The decision below was reversed: the in-repo fork bridge and addon were
> deleted, and upstream `mcp-for-blender` (wrapped by
> `blender-vision-filter-mcp.mjs`) is now the only stack. Kept as a
> historical record of the trade-off analysis — see [[blender-mcp]] for
> the current state.

> Owner question, 2026-12-08: Should this project migrate from the
> community Blender MCP bridge (the ahujasid fork this project carries) to Blender Lab's
> official Blender MCP server? Comparison based on measured behavior and
> architecture. Related to T-AGT-03.

## Summary

**Decision (superseded): KEEP the in-repo `blender-mcp-bridge.mjs`** for this
project's current needs. Blender Lab's official MCP server is a viable
alternative for advanced workflows but introduces complexity not justified
by current requirements.

| Criterion | In-repo bridge (`blender-mcp-bridge.mjs`) | Blender Lab official MCP |
|-----------|------------------------------------------|--------------------------|
| Transport | stdio bridge to the in-Blender addon over raw TCP (localhost:9876) | WebSocket (port 9876) |
| Protocol version | Repo fork protocol 4 | Protocol 15 (GUI Blender) / 4 (headless) |
| Setup complexity | Low — Start Blender, start bridge | Medium — Install addon, enable, start server |
| Custom code execution | `execute_blender_code` (arbitrary bpy) | `execute_blender_code` (arbitrary bpy) |
| Scene inspection | `get_scene_info()`, `get_object_info()` | `get_scene_info()`, `get_object_info()` |
| Asset import | PolyHaven, Poly Pizza, Sketchfab, Hunyuan3D, Hyper3D | Poly Haven, Sketchfab, Hyper3D |
| Scene export | GLB, FBX | GLB, FBX |
| Custom Python | Full `bpy` access via `execute_blender_code` | Full `bpy` access via `execute_blender_code` |
| Window management | Not applicable | Screenshot capture, viewport control |
| Telemetry | Opt-in via Blender addon preferences | Opt-in via Blender preferences |
| Maintenance | Community-maintained (repo fork) | Blender Foundation (official) |

## Detailed Comparison

### Connection Mechanism

**In-repo bridge**: A stdio MCP bridge (`blender-mcp-bridge.mjs`, deleted)
connecting over a raw TCP socket to the repo-fork addon running inside
Blender (default localhost:9876, JSON over TCP). Blender must be running
with the addon enabled and its server started; the bridge translates MCP
tool calls into the addon's protocol.

**Blender Lab official MCP**: Uses WebSocket on port 9876. Requires the
Blender MCP addon to be installed and enabled in Blender Preferences.
Protocol version 15 for GUI Blender, protocol 4 for headless/fork mode.

### Custom Code Execution

Both support arbitrary `bpy` code execution:
- In-repo: `execute_blender_code(code)` — runs arbitrary Python in Blender
- Blender Lab: `execute_blender_code(code)` — same capability

### Asset Management

**In-repo bridge**: Integrates with PolyHaven, Poly Pizza, Sketchfab,
Hunyuan3D, and Hyper3D for asset download and import.

**Blender Lab MCP**: Also integrates with PolyHaven, Sketchfab, Hunyuan3D,
and Hyper3D. Equivalent asset integration.

### Key Difference: Window Management

**Blender Lab official MCP** provides viewport screenshot capture
(`get_viewport_screenshot()`), which the in-repo bridge does not
explicitly expose. This is useful for visual QA of renders.

### Key Difference: Protocol Version

**In-repo bridge**: Protocol 4 (repo fork) — stable, well-tested with
this project's Python backend.

**Blender Lab official MCP**: Protocol 15 (GUI Blender) / protocol 4
(headless fork) — newer, supports more Blender versions but may have
less testing with this project's specific Blender 5.2 setup.

## Recommendation

**Keep `blender-mcp-bridge.mjs`** (since deleted) for this project because:

1. **Already integrated**: The bridge is wired into MCP client configs
   (Kilo, Cline, OpenCode) and works with the existing service lifecycle
   (`scripts/manage-servers.ps1`).

2. **Simpler deployment**: Direct HTTP to Blender's Pipeline API,
   no WebSocket management, no addon installation beyond what's already
   present.

3. **Proven in production**: Used successfully for music video frame
   capture, stem-based 3D sync, and 360-frame render sequences.

**Consider Blender Lab's official MCP** if:
- You need viewport screenshot capture from within Blender's GUI
- You need Blender 5.2+ specific features not exposed by the bridge
- You want official Blender Foundation maintenance

## Migration Path (if needed later)

1. Install Blender Lab's MCP addon in Blender 5.2
2. Enable the addon and start the WebSocket server on port 9876
3. Add a stdio-to-WebSocket wrapper in the shape of the current bridge
4. Migrate `execute_blender_code` calls to the new server
5. Update MCP client configs (`.kilo/kilo.jsonc`, `~/.cline/mcp.json`)

## References

- [Blender Lab MCP](https://projects.blender.org/lab/blender-mcp/) — Official Blender Foundation MCP server
- [ahujasid/mcp-for-blender](https://github.com/ahujasid/blender-mcp) — Community bridge (this project's fork basis; upstream renamed `blender-mcp`→`mcp-for-blender` at 2.0, now at 2.5.x with a consolidated tool surface — see [[blender-mcp]] §"Upstream mcp-for-blender 2.4+")
- [docs/knowledge-library/platform/blender-mcp.md](blender-mcp.md) — Current bridge documentation
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness context