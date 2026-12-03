---
name: unity-mcp
description: >-
  Control the Unity Editor through the unity-mcp-bridge MCP server
  (stdio bridge to the Pipeline HTTP API on port 7800): scene and
  GameObject edits, console logs, asset search, play mode. Use for Unity
  scene creation, animation, rendering, or asset maintenance tasks —
  requires Unity running with the Pipeline package; not for the standalone
  unity-visualizer project or Blender/ComfyUI work.
---

# Unity MCP Integration

## Overview

Unity MCP allows AI agents to control Unity Editor for scene creation, GameObject management, animation, rendering, and asset maintenance. This skill documents the complete workflow for AI-driven Unity development inside Kilo Code.

## Architecture

```
AI Agent (Kilo Code) → MCP Bridge (unity-mcp-bridge.mjs) → Unity Pipeline HTTP API (port 7800) → Unity Editor
```

The bridge is a local stdio MCP server. It reads auth state from `Library/Pipeline/.unity-pipeline-port`, forwards tool calls to `http://127.0.0.1:7800/api/exec`, and returns JSON results.

## Prerequisites

1. **Unity Editor** running with project open
2. **Pipeline package** installed (`com.unity.pipeline` matching the installed Unity version)
3. **Pipeline HTTP server** running and port file present under `Library/Pipeline/.unity-pipeline-port`
4. **MCP Bridge** configured in Kilo Code / `opencode.json`

## Unity CLI 1.x (installed: `unity` v1.1.0 on PATH)

Unity's official CLI drives the same Pipeline package this bridge wraps, plus
Editor lifecycle, builds and tests. Use it when you have a shell:

- Headless launch (repo script): `pwsh scripts\start-unity-headless.ps1`
  (`-Status` / `-Stop`; batchmode + `HeadlessPipelineBootstrap`)
- GUI launch + wait for readiness: `unity open <repo>\unity-project-mcp --until-ready`
  (exit 18 = a modal dialog is blocking, answer via `unity command editor dialog`)
- Check connection: `unity status` / `unity status --until-ready --project-path <path>`
- Run Pipeline commands without the bridge: `unity command <group> <name>`;
  `unity commands --grep <term>` searches built-ins + plugins + live Editor commands
- Diagnostics: `unity doctor`, `unity changelog`; docs: `unity docs <topic>`
- Full agent guide: `unity skill show` (also installed as the `unity-cli` skill)

Caveats: a sandboxed shell can hide a running Editor from `unity status` —
don't conclude Unity is down from that alone. Both projects now pin
6000.6.7f1 = the newest installed editor; 6000.6.11f1 is the newest
SUPPORTED release but its installer fails silently on this machine — use
the Unity Hub GUI to install it, then `unity projects upgrade --to`. The
bridge remains required for MCP hosts without shell access and for the
repo-specific music-video tools (`get_beat_data`, `create_beat_animation`,
`plan_unity_scene`).

## Kilo Code Tool Mapping

Use these Kilo-side tools instead of raw shell commands:

| Kilo Tool | What It Does |
|-----------|--------------|
| `unity_editor_status` | Check whether the Pipeline server is ready, compiling, or in play mode |
| `unity_unity_command` | Execute any Unity Pipeline command by name with parameters |
| `unity_list_pipeline_commands` | Discover available commands, tags, and packages |
| `unity_get_console_logs` | Read recent captured console logs by level/count |
| `unity_find_assets` | Find assets by type/name/label |
| `unity_create_*` / `unity_set_*` / `unity_play_animation` / `unity_stop_animation` | Convenience wrappers for common ops |

Typical pattern:
```text
1. Call unity_editor_status.
2. If ready, call unity_unity_command with the desired command.
3. For asset mutations, prefer editor-script execution over raw file edits.
```

## Connection Verification

### 1. Check server status
```text
unity_editor_status
```
Expected: `{"success": true, "result": {"status": "ready", ...}}`

### 2. Read port descriptor
```text
Library/Pipeline/.unity-pipeline-port
```
Returns JSON with: `pid`, `port`, `projectPath`, `unityVersion`, `evalToken`, `capabilities`

### 3. Health behavior notes
- If Unity is still starting or reimporting, expect `Unity API request timed out (30000ms)`. Back off and retry instead of hammering it.
- If the port file is missing, the bridge returns `Unity MCP server not running (no port file)`.

## Project Structure

```
unity-project-mcp/
├── Assets/
│   ├── Settings/
│   │   ├── UniversalRenderPipelineAsset.asset
│   │   └── UniversalRendererData.asset
│   ├── Scenes/
│   ├── Scripts/
│   ├── Editor/
│   └── ...
├── Library/
│   └── Pipeline/
│       └── .unity-pipeline-port
└── Packages/
    └── manifest.json
```

Current environment specifics for this project:
- Unity version: `6000.6.7f1` (upgraded from 6000.6.0f1 on 2026-12-02)
- Pipeline package: `com.unity.pipeline 1.0.1` (latest; migrated 2026-12-02 — commands are now `"<group> <name>"` and params kebab-case, but `config/unity-pipeline-map.json` auto-translates every legacy flat name + snake_case param for both the bridge and the backend)
- URP package: `com.unity.render-pipelines.universal 17.6.0`
- MCP bridge default project path: `tools/../../unity-project-mcp`

## Available Commands

Pipeline 1.x names commands `"<group> <name>"` (e.g. `gameobject create`,
`capture scene_view`) with kebab-case params. The bridge and the
`/api/unity/command` endpoint auto-translate the legacy flat names below
via `config/unity-pipeline-map.json`, so both styles work — prefer the 1.x
names in new code. Use `unity_list_pipeline_commands` for the full live
list. Commonly useful commands include:

| Command (1.x) | Legacy alias | Description | Key Parameters |
|---------|-------------|-------------|----------------|
| `scene create` | `create_scene` | Create new scene | `path` |
| `gameobject create` | `create_gameobject` | Create GameObject/primitive | `name`, `primitive` |
| `component add` | `add_component` | Add component to object | `target`, `type` |
| `capture scene_view` | `capture_scene_view` | Screenshot Scene view | `output-path`, `width`, `height` |
| `capture game_view` | `capture_game_view` | Screenshot Game view | `source`, `output-path`, `width`, `height` |
| `editor status` | `editor_status` | Get Editor state | - |
| `animation clip create` | `create_animation_clip` | Create AnimationClip | `path`, `frame-rate`, `loop` |
| `animation animator create_controller` | `create_animator_controller` | Create AnimatorController | `path` |
| `animation animator add_state` | `add_animator_state` | Add state to Animator | `controller`, `layer`, `name` |
| `animation animator add_transition` | `add_animator_transition` | Add transition between states | `controller`, `layer`, `from`, `to` |
| `lighting bake` | `bake_lighting` | Bake lightmaps | `confirm` |
| `prefab create` | `create_prefab` | Save GameObject as prefab | `source`, `path` |
| `build run` | `build` | Build project | `target`, `output-path` |
| `console get` | `get_console_logs`, `console` | Read console logs | `level`, `count` |
| `settings graphics get` | `get_graphics_settings` | Read default render pipeline | - |
| `settings graphics set` | `set_graphics_settings` | Set default render pipeline | `render-pipeline-asset`, `confirm` |
| `component get_fields` | `get_serialized_fields` | Read serialized fields | `asset-path` or object ref |
| `component set_field` | `set_serialized_field` | Set serialized fields | `asset-path`, `field`, `value` |
| `asset find` | `find_assets` | Find assets by type/name | `type`, `name`, `label` |
| `script recompile` | `recompile` | Force script recompile | - |
| `script recompile_status` | `recompile_status` | Poll recompile result | - |
| `script run` | `run_script` | Run compiled C# static method | `path`, `method` |
| `script eval` | `eval`, `eval_file` | Evaluate C# code | `code` / `path` |
| `editor invoke_menu` | `menu` | Execute Editor menu item | `path` |

## Common Workflows

### Create a Scene with Objects
```
1. create_scene {path: "Assets/Scenes/MyScene.unity"}
2. create_gameobject {name: "Cube", primitive: "cube"}
3. create_gameobject {name: "Light", primitive: "quad"}
4. add_component {target: "Cube", type: "UnityEngine.Rigidbody"}
5. capture_scene_view {save_path: "Assets/Textures/preview.png", width: 1280, height: 720}
```

### Animate to Beat
```
1. create_animation_clip {path: "Assets/beat_anim.anim", frameRate: 24}
2. create_animator_controller {path: "Assets/controller.controller"}
3. add_animator_state {controller: "controller", layer: "Base Layer", name: "BeatPulse"}
4. add_animator_transition {controller: "controller", layer: "Base Layer", fromState: "Entry", toState: "BeatPulse"}
```

### Build Project
```
1. build {target: "Windows", outputPath: "Builds/MyGame.exe"}
```

### Music Video Production
```
1. get_beat_data
2. create_scene {path: "Assets/Scenes/MusicVideo.unity"}
3. create_gameobject {name: "BeatObject", primitive: "sphere"}
4. create_beat_animation {object_name: "BeatObject", clip_path: "Assets/Animations/beat_anim.anim"}
5. capture_frame_sequence {output_dir: "Assets/Textures/auto_frame", fps: 24, duration_seconds: 15}
6. Add AutoCapture.cs to a GameObject and start Play mode to capture frames
```

## Kilo-Specific Operational Knowledge

### Connection lifecycle
- Always probe with `unity_editor_status` before heavy work.
- After project upgrades, large asset imports, or Library changes, Unity can take minutes before `/api/exec` responds. Use longer waits/backoff rather than immediate retries.
- If the port file disappears, the Editor may need to be relaunched with the Pipeline package active.

### Editing assets safely
- **Do not** hand-edit `.asset` YAML and expect immediate effect. Unity imports assets into `Library/` and the cached copy wins.
- If you must modify an asset from automation, use an editor script executed through the runtime bridge:
  1. Write a C# file under `Assets/Editor/`.
  2. Trigger `recompile`.
  3. Poll `recompile_status`.
  4. Execute with `run_script { file: "Assets/Editor/YourScript.cs", method: "YourClass.Method" }`.
- `eval_file` compiles code inline, but it is stricter about parameter names and compilation context than `run_script`. If `eval_file` returns compile errors from wrapper code, prefer `run_script`.
- `set_serialized_field` supports object references using `ObjectRef` form: `{"fileId": ..., "guid": ...}`. Some asset paths/properties still reject writes; in those cases, `SerializedObject` in an editor script is the reliable path.

### Script execution gotchas
- `run_script` needs `file` and `method`.
- `eval_file` needs `file`, not `path`.
- Inline `eval` often fails on namespace imports or multi-line class bodies; keep it to small expressions or use `run_script` instead.
- After `recompile`, wait for `recompile_status` to return `completed` before executing.

### Console and diagnostics
- Use `get_console_logs` for recent captured logs.
- For errors that survive a fix, check the project's actual Editor log path, which under this project is `unity-project-mcp/Logs/Editor.log`.
- Errors that mention `ExecuteCommandByName: Required parameter 'file' is missing or empty` are bridge/probe noise from earlier failed `eval_file` attempts, not Unity project errors.

### Render pipeline and package migrations
- This project migrated from Built-in Render Pipeline to URP 17.0.0 on Unity 6.6.
- After changing `Packages/manifest.json` or `ProjectSettings/ProjectVersion.txt`, expect a full reimport.
- A URP `UniversalRenderPipelineAsset` requires a non-empty `m_RendererDataList`; otherwise the Console floods with `Default Renderer is missing` errors.
- The reliable fix is a short editor script using `SerializedObject`/`SerializedProperty`, not YAML patching.

### PowerShell host notes
- Kilo Code runs on PowerShell. Avoid embedding complex shell control flow inside tool args.
- If a tool keeps failing with parser/CLIXML issues, fall back to a small `.ps1` script or a direct tool call instead of retrying shell variations.

## Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| `Unity MCP server not running (no port file)` | Editor not running, or Pipeline server did not start | Open the project, wait for reimport, then retry |
| `Unity API request timed out (30000ms)` | Unity is loading/reimporting | Back off and retry; do not spam the API |
| `400 Bad Request` | Wrong parameter names or missing required params | Use `unity_list_pipeline_commands` and exact schema |
| `Parameter validation failed: Required parameter 'file' is missing or empty` | Wrong param name for `eval_file` / `run_script` | Use `file`, not `path`; for `run_script` also pass `method` |
| `eval_file` compile errors on namespaces/classes | Inline compilation wrapper limitation | Use `run_script` with a compiled `Assets/Editor/*.cs` file instead |
| `set_serialized_field` / `get_serialized_fields` 400 on assets | API rejected asset path/property access | Use an editor script with `SerializedObject` instead |
| YAML edit has no effect | Unity Library cache overrides `.asset` text | Do not patch assets by text; use editor script |
| Missing `.unity-pipeline-port` after Library deletion | Cache wipe removed port descriptor | Restart Unity; wait for Pipeline server to recreate the file |
| `compiling: true` / `domainReloadInProgress: true` | Domain reload after package change | Wait until `editor_status` reports ready |

## File Path Rules

- **Capture paths** must be within the Unity project root: `Assets/Textures/preview.png`
- **Scene paths** go under `Assets/Scenes/`
- **Asset paths** go under `Assets/`
- **Editor scripts** go under `Assets/Editor/`

## MCP Bridge Details

The bridge server (`tools/mcp/unity-mcp-bridge.mjs`) wraps the Unity Pipeline HTTP API:

```javascript
// Reads auth token from Library/Pipeline/.unity-pipeline-port
// Translates MCP tool → POST http://127.0.0.1:7800/api/exec
// Returns Unity response as MCP tool result
```

Bridge dependencies live under `.kilo/node_modules/` and `tools/mcp/`.

## See Also

- [Unity Pipeline Connectivity](Documentation~/connectivity.md)
- [Creating Commands](Documentation~/creating-commands.md)
- [Runtime Connection](Documentation~/runtime-setup.md)
- `unity-project-mcp/Assets/Editor/FixURPAsset.cs` — example editor script for asset repair via `run_script`
