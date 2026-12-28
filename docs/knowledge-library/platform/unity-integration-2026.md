---
tags:
  - platform
  - platform-unity
  - 3d
  - audio
aliases:
  - Unity MCP Integration
  - Unity Integration
  - Unity Scene Builder
cssclasses:
  - platform-guide
date: 2026-09-29
type: entity
---

# 🎮 Unity MCP Integration

> [!info] Scope
> Controlling Unity 6 via MCP bridge for deterministic frame capture, audio-reactive
> visualization, and programmatic scene building.
> Part of the Native Media AI Studio music video pipeline.

> [!tip] Protected Directory
> `unity-visualizer/` is **never deleted** during cleanup (per AGENTS.md).
> It is the standalone audio-reactive visualization project using URP 17.0.0.
>
> [!info] Canonical contract reference
> Exact Unity MCP input/output schemas live in [[mcp-contracts-2026#2-unity-mcp-bridge]].
> This document owns the broader Unity workflow, render-path decision, hardware
> fit, and operational guidance; it should not duplicate tool schemas.

---

## Current Unity Footprint

| Project              | Purpose                                                    | Unity Version    | Render Path       |
| -------------------- | ---------------------------------------------------------- | ---------------- | ----------------- |
| `unity-project-mcp/` | Headless scene generation + frame capture for music videos | 6000.6.7f1       | Built-in Pipeline |
| `unity-visualizer/`  | Standalone audio-reactive visualization (URP)              | 6000.6.7f1       | URP 17.6          |

### Key Scripts

- `AutoCapture.cs` — Frame-accurate screenshot capture at fixed FPS
- `BeatPulse.cs` — Beat-synced scale pulsing for props/stage elements
- `CoronationScene.cs` — Full programmatic scene build + render pipeline example

### MCP Bridge

- Bridge: `tools/mcp/unity-mcp-bridge.mjs`
- Protocol: MCP stdio → HTTP → Unity Pipeline server (WebSocket)
- Port: resolved dynamically from `unity-project-mcp/Library/Pipeline/.unity-pipeline-port`
- Tools exposed: 100+ Unity Editor commands + music-video-specific helpers (`get_beat_data`, `create_beat_animation`, `capture_frame_sequence`)

---

## Why Unity Wins These Jobs

### 1. Deterministic Frame Capture

Unity's `ScreenCapture.CaptureScreenshot()` + Play Mode gives frame-accurate, artifact-free sequences without fighting Blender's background-mode constraints.

```csharp
// AutoCapture.cs pattern
public int fps = 24;
public string outputPath = "Assets/Textures/auto_frame";

void Update() {
    timer += Time.deltaTime;
    if (timer >= interval) {
        timer = 0f;
        frameCount++;
        string path = outputPath + "_" + frameCount.ToString("D4") + ".png";
        ScreenCapture.CaptureScreenshot(path);
    }
}
```

### 2. Real-Time Audio Reactivity

`AudioSource` + `ParticleSystem` + animation curves run at 60fps in Edit/Play mode. No external render farm, no sample-batch overhead.

```csharp
// BeatPulse.cs pattern
public float beatInterval = 0.394f; // 152 BPM
public float pulseScale = 1.3f;

void Update() {
    timer += Time.deltaTime;
    if (timer >= beatInterval) {
        timer = 0f;
        targetScale = pulseScale;
    }
    currentScale = Mathf.Lerp(currentScale, targetScale, Time.deltaTime * decaySpeed);
    transform.localScale = Vector3.one * currentScale;
}
```

### 3. MCP Bridge + Agent Control

The `unity-mcp-bridge.mjs` exposes 100+ Unity commands through MCP. Agents can:

- Build scenes from natural language (`plan_unity_scene`)
- Read beat data and generate keyframed animations (`create_beat_animation`)
- Capture frame sequences programmatically
- Toggle object visibility, play/blend animations, query editor status

### 4. Artist Tooling Ecosystem

- Built-in particle systems, timeline, animation window
- Shader Graph for custom audio-reactive materials
- Cinemachine for camera choreography
- No external renderer version chase (unlike Blender 4.x → 5.x API churn)

### 5. GTX 1070 Ti Fit

| Task                                 | VRAM    | Notes                |
| ------------------------------------ | ------- | -------------------- |
| URP real-time viewport               | ~1 GB   | 1080p viewport       |
| Frame capture (no scene complexity)  | ~1-2 GB | No ray tracing       |
| Particle systems (50-100 embers)     | ~500 MB | Simulated on CPU     |
| Audio analysis (Ollama/heavy models) | N/A     | Offloaded to backend |

Unity's SRP + URP keeps the GPU light compared to Cycles/Blender GPU rendering.

---

## Unity vs Blender vs Three.js Decision Matrix

> See Q1 in [[../architecture/decision-log.md#Q1|Architecture Decision Log]] for the full convergence question.

| Criterion                       | Unity                               | Blender                       | Three.js Studio                   |
| ------------------------------- | ----------------------------------- | ----------------------------- | --------------------------------- |
| **Deterministic frame capture** | ✅ Best (Play Mode + ScreenCapture) | ✅ Good (background mode)     | ❌ No (browser screenshot limits) |
| **Real-time audio reactivity**  | ✅ Best (AudioSource + Particles)   | ⚠️ Manual (driver/keyframe)   | ✅ Good (Web Audio API)           |
| **Artist tooling depth**        | ✅ Best (Cinemachine, Shader Graph) | ✅ Best (full DCC)            | ❌ Limited                        |
| **Agent MCP control**           | ✅ 100+ commands via bridge         | ✅ Blender MCP 1.5            | ✅ Direct DOM/API                 |
| **Version stability**           | ⚠️ Unity 6 LTS is stable            | ⚠️ 5.x → 6.x API drift        | ✅ No external editor             |
| **Maintenance cost**            | ⚠️ Medium (Unity Hub, editor)       | ❌ High (addon version chase) | ✅ Lowest                         |
| **Deployability**               | ⚠️ Needs Unity Editor + license     | ⚠️ Needs Blender + addon      | ✅ Runs in browser                |
| **Hero render quality**         | ✅ Good (HDRP/URP path tracer)      | ✅ Best (Cycles)              | ❌ WebGL/WebGPU limits            |

### Recommendation

- **Three.js Studio** — default for real-time viz, previews, user-facing visualizer (cheapest to maintain)
- **Unity** — hero frame capture, audio-reactive pre viz, beat-synced sequences where deterministic output matters
- **Blender** — high-fidelity hero renders, complex lighting, production finals

Do **not** converge to one. Each earns its place.

---

## Pipeline Architecture

```mermaid
graph TD
    A[Upload Audio] --> B[Audio Analysis]
    B --> C[Generate beat_data.json]
    C --> D{Choose Render Path}
    D -->|Hero frames| E[Unity MCP]
    D -->|Realtime preview| F[Three.js Studio]
    D -->|High-fidelity| G[Blender MCP]
    E --> H[Programmatic Scene Build]
    H --> I[Beat-Synced Animation]
    I --> J[Frame Capture]
    J --> K[FFmpeg coreflux movielite]
    F --> K
    G --> K
    K --> L[Export YouTube]
```

### Data Flow

1. **[[music-video-production]]** → Audio analysis → `beat_data.json` (tempo, beat_times, keyframes)
2. **[[technical-reference]]** → Agent reads beat data, picks render path
3. **Unity MCP** → Build scene, animate, capture frames
4. **[[comfyui-workflows]]** → Generate textures/assets as needed
5. **[[blender-mcp]]** → High-fidelity finals (optional)
6. **coreflux/movielite/FFmpeg** → Composite + encode

---

## Technical Advantages for GTX 1070 Ti

### VRAM Budget

```
┌─────────────────────────────────────────────────────────┐
│ 8GB VRAM Budget                                         │
├─────────────────────────────────────────────────────────┤
│ OS + Desktop Compositor  │ ████████░░░░░░░░░░░░  ~1.5GB │
│ Available for Rendering  │ ██████████████░░░░░░  ~6.5GB │
│ Safety Margin            │ ██░░░░░░░░░░░░░░░░░░  ~1.0GB  │
│ Usable Peak              │ ████████████░░░░░░░░  ~5.5GB  │
└─────────────────────────────────────────────────────────┘
```

Unity URP fits comfortably within this envelope:

- 1080p URP viewport: ~1 GB
- 4x MSAA: +512 MB
- Particle systems: CPU-simulated, no VRAM cost
- No ray tracing, no path tracing by default

### Pascal-Specific Settings

- **No RTX features:** Avoid ray-traced shadows, path tracing, DLSS
- **Use SRP Batcher:** Batch draw calls for identical shaders
- **Limit real-time lights:** 8-16 dynamic lights max; bake the rest
- **Compress textures:** ASTC/ETC2 for imported assets

### Render Time Estimates (1080p, 24fps, 10s clip = 240 frames)

| Path                  | Per Frame | Total (240 frames) |
| --------------------- | --------- | ------------------ |
| Unity URP (no FX)     | ~0.3s     | ~1.5 min           |
| Unity URP + particles | ~0.5s     | ~3 min             |
| Blender EEVEE         | ~2s       | ~8 min             |
| Blender Cycles        | ~15s      | ~60 min            |

---

## Code Patterns

### Natural Language Scene Planning

```javascript
// plan_unity_scene returns structured commands from Ollama
{
  "summary": "Crown on pedestal with ember particles",
  "commands": [
    {"command": "create_gameobject", "parameters": {"name": "Pedestal", "primitive": "cylinder"}},
    {"command": "add_component", "parameters": {"target": "Pedestal", "type": "ParticleSystem"}},
    {"command": "set_object_visibility", "parameters": {"object_name": "Crown", "visible": true}}
  ]
}
```

### Beat-Synced Animation from Data

```javascript
// get_beat_data + create_beat_animation
{
  "tempo": 152,
  "beat_times": [0.0, 0.394, 0.788, ...],
  "keyframes": [0, 9, 19, 28, ...] // 24fps frame indices
}

// create_beat_animation produces:
{
  "instructions": "Apply beat-scaled keyframes to 'Crown'",
  "keyframe_count": 24,
  "keyframes": [0, 9, 19, ...],
  "params": {"pulse_scale": 1.5, "frame_rate": 24}
}
```

### Full Scene Build Script (CoronationScene.cs)

```csharp
IEnumerator RenderFrames() {
    while (frameCount < fps * durationSeconds) {
        yield return wait;
        beatTimer += interval;
        if (beatTimer >= beatInterval) {
            beatTimer = 0f;
            StartCoroutine(PulseCrown());
        }
        frameCount++;
        string path = outputPath + frameCount.ToString("D4") + ".png";
        ScreenCapture.CaptureScreenshot(path);
    }
    Debug.Log($"Render complete: {frameCount} frames");
    #if UNITY_EDITOR
    UnityEditor.EditorApplication.ExitPlaymode();
    #endif
}
```

---

## What Unity Does NOT Replace

- **Blender** — complex hero renders, Cycles path tracing, sculpting, rigging
- **Three.js Studio** — user-facing real-time viz, zero-install web preview
- **ComfyUI** — AI image/video generation (Wan, Hunyuan3D, etc.)
- **Remotion** — programmatic React-based compositing + final export
- **FFmpeg/coreflux/movielite** — final encoding and filter graphs

Unity is a **render + pre-vis node** in the pipeline, not a replacement for the full stack.

---

## Integration with Pipeline

### Entry Points

| Agent Action                               | Unity Tool                                  | Output              |
| ------------------------------------------ | ------------------------------------------- | ------------------- |
| "Build a stage with beat-synced spotlight" | `plan_unity_scene` → `unity_command`        | Scene in Editor     |
| "Render 10 seconds at 24fps"               | `capture_frame_sequence` + `AutoCapture.cs` | PNG sequence        |
| "Animate crown to beat"                    | `create_beat_animation`                     | AnimationClip asset |
| "Capture hero frame"                       | `capture_scene_view`                        | PNG file            |
| "Check if Unity is compiling"              | `editor_status`                             | Status JSON         |

### Asset Handoff

```
ComfyUI → GLB/FBX → Unity Import → Material (Standard/URP) → Render → PNG Sequence → FFmpeg → MP4
```

### Beat Data Contract

- Generated by: `tools/audio/analyze_and_sync.py`
- Consumed by: `unity-mcp-bridge.mjs` (`get_beat_data`)
- Format: `{ tempo, beat_times, keyframes, duration_seconds }`
- Frame mapping: `frame = int(beat_time * fps)`

---

## Unity CLI 1.x (verified 2026-12-02, CLI 1.1.0)

Unity shipped the **Unity CLI 1.0** on 2026-11-17 (announced at Unite Tokyo);
this machine was updated to **1.1.0** on 2026-12-02. It is installed at
`unity` on PATH → `C:\Users\Aomega Imaging\AppData\Local\Unity\bin\unity.exe`.
1.x carries a stable command/flag/output contract — breaking changes get a
deprecation warning first, so docs written against it stay valid.

### What it is

A native binary (winget/Homebrew/APT) that manages Editors, modules, licenses,
projects, VCS, builds and tests from the terminal — and, crucially for us,
**drives a running Editor through the same `com.unity.pipeline` package our
`unity-mcp-bridge.mjs` already uses**. `unity status` lists connected Editors;
`unity command <group> <name>` executes Pipeline commands; `unity command
script eval '<csharp>'` runs arbitrary C#. It is complementary to our bridge,
not a replacement: the CLI reaches more (Editor lifecycle, builds, tests,
plugins) but only exists where a shell does — the MCP bridge is what Kilo/Devin
hosts without shell access use, and it also carries the repo-specific
music-video tools (`get_beat_data`, `create_beat_animation`,
`plan_unity_scene`) the CLI knows nothing about.

### Commands that matter for this repo

| Need | Command |
| ---- | ------- |
| Launch the MCP project headless (repo script) | `pwsh scripts\start-unity-headless.ps1` (`-Status` / `-Stop`) |
| Launch the MCP project in GUI mode and wait until it takes commands | `unity open <repo>\unity-project-mcp --until-ready` |
| Check whether an Editor is connected/ready | `unity status` / `unity status --until-ready --project-path <path>` |
| List/run Pipeline commands without the bridge | `unity command`, `unity command <group> <name>` |
| Machine-readable everything | `--format json` on any command; parse `.data.items[]` for listings |
| Scripting-API docs for our editor version | `unity docs <topic>`; `unity docs cache add` for offline |
| Project health audit (Project Auditor) | `unity projects audit` |
| Batch builds / EditMode-PlayMode tests | `unity build`, `unity test` (JUnit report via `--report-format junit`) |
| CLI release notes | `unity changelog`; update via `unity self-update` (keeps last 3 versions) |
| Agent-facing CLI guide | `unity skill show` (prints the full task-oriented skill) |

### Operational notes learned from `unity skill show` (the CLI's own agent doc)

- **`unity open --until-ready` covers GUI launches; headless is our script.**
  `unity open <project> --until-ready` waits until the Editor can take
  commands (default 300s, `--timeout`) and surfaces a blocking modal as exit
  `18 AWAITING_INPUT` (answer via `unity command editor dialog`) instead of
  hanging. Our `scripts\start-unity-headless.ps1` remains the headless path —
  it launches `Unity.exe -batchmode -executeMethod
  NativeMediaStudio.HeadlessPipelineBootstrap.Start`, which `unity open` does
  not replicate. Exit `10 READY_TIMEOUT` means the Editor is still running
  but never became ready.
- **Search before concluding something doesn't exist:** `unity commands --grep
  <term>` covers built-in commands, the plugin catalog, *and* the connected
  Editor's Pipeline commands. `unity command <name> --help` prints parameters
  read live from the Editor.
- **Never hand-edit `.unity`/`.prefab`/`.asset` YAML while an Editor is
  reachable** — same rule our skill already states; the CLI makes the live
  path easy enough that there is no excuse.
- **Sandbox caveat:** a sandboxed agent shell can hide a genuinely running
  Editor from `unity status`. If the CLI says no Editor but one is open,
  suspect the sandbox before concluding Unity is down.
- **Catalog plugins:** `unity plugins` lists installable Unity plugins;
  `unity plugin install <id>` installs one (asks for EULA acceptance first,
  `--local` writes its skill into the project). Example: `ai` (Unity AI
  Generators) — alpha, staff-gated, may fail for normal accounts.
  `unity plugin install <id> --local` + `unity skill install <client>` mirrors
  a plugin's own agent skill.
- **Licensing/CI:** Build Server license now covers agents/automation on
  headless Editors, not just builds. `unity license activate` reads
  `UNITY_LICENSE_SERIAL` from env (CI pattern: `--floating` or offline
  `--generate-request`). A containerized Linux headless Editor is announced as
  coming soon.
- **`unity setup` / `unity skill install --all`** installs Unity's official
  agent plugins (Claude Code, Codex, Grok Build, Antigravity) and skills for
  every agent on the machine. Our repo's `unity-mcp` skill covers the bridge;
  Unity's own skills cover CLI/Pipeline operation — they coexist.
- `UNITY_PROJECT_PATH`, `UNITY_NON_INTERACTIVE`, `UNITY_NO_BANNER`,
  `UNITY_QUIET`, `UNITY_FORMAT` env vars mirror the global flags; `--yes` +
  `--non-interactive` for CI.

### What this does NOT change

- The MCP bridge (`tools/mcp/unity-mcp-bridge.mjs`) stays the agent-facing
  surface for hosts configured through MCP. It reads the same
  `Library/Pipeline/.unity-pipeline-port` file and hits the same HTTP API the
  CLI's `unity command` uses.
- Our Unity projects (`unity-project-mcp` and `unity-visualizer`, both on
  editor 6000.6.7f1 = Unity 6.6) are unchanged by the CLI itself; the CLI
  works with whatever Editor version the project declares.

### Unity 6.6 / 6.7 landscape (researched 2026-12-02)

Editor 6000.6.x **is** the Unity 6.6 release line. Upgrade-guide audit for
our two projects — all clear, no code changes needed:

- **Cinemachine became a core package** with automatic CM2→CM3 migration —
  neither manifest references Cinemachine, so nothing to do.
- **Render Pipeline Core dropped its Terrain module dependency** —
  `unity-visualizer` already declares `com.unity.modules.terrain`
  explicitly; `unity-project-mcp` uses no Terrain.
- **Legacy Rendering Debugger APIs (`DebugState`, `DebugUIDrawer`,
  `LegacyStyles`) now fail compilation** — neither project uses them.
- **Dynamic batching removed, Progressive CPU Lightmapper deprecated** —
  we use neither; if headless lighting bakes are ever added, use the GPU
  or Compute baker.
- **YAML word-wrap / "Reduce Version Control Noise" removed** — expect
  occasional unrelated-looking YAML diffs after upgrades; this likely
  contributed to the manifest/ProjectSettings churn in the 6000.6.7f1
  upgrade commit. `UnityEditor.AssetDatabase.ForceReserializeAssets` is
  the official fix if diffs become noisy.
- **6.6 workflow change to know**: new projects default to Fast Enter Play
  Mode = "reload scene only" (no domain reload, statics persist). Our
  projects predate this; leave the setting as-is unless play-mode state
  bugs appear.

**`com.unity.pipeline` version ladder** (`unity pipeline list-versions`):
both manifests pin **1.0.1** (latest, migrated 2026-12-02). 1.x renamed
every command to `"<group> <name>"` (e.g. `gameobject create`,
`capture scene_view`) and params to kebab-case with unknown-param refusal.
The migration is absorbed by **`config/unity-pipeline-map.json`** — a
shared alias/param-rename table read by both `/api/exec` clients
(`tools/mcp/unity-mcp-bridge.mjs` and `packages/backend/app/api/
unity_control.py`), so every legacy flat name (`create_gameobject`,
`capture_scene_view`, `editor_status`, ~340 aliases) and snake_case param
still works. MCP tool names and the `/api/unity/*` surface are unchanged.
Version landmarks: 0.7.0 added `wait_for` + runtime command registration
and removed `get_console_logs` (→ `console get`); 0.8.0 moved server
settings to Project Settings without migration (port may reset — the
`.unity-pipeline-port` file still auto-heals discovery) and binds
127.0.0.1 only; 0.9.0 introduced command grouping; 0.10+/1.x introduced
kebab-case params + `job batch` + profiler/memory-capture commands +
`[CliGroupCommand]` authoring API + `[MethodReload]` reload commands.
New-in-1.x worth knowing: `script eval` (inline C# with await),
`script run` (compile project .cs in-memory, no domain reload — the
builder-pattern path for bulk scene construction), `job batch`
(transactional multi-command), `pipeline progress`, MethodReload family
(`script methodreload *`), and the full `diagnostics profiler_*` /
`memory_snapshot` capture suite.

**Unity 6.7 LTS (beta, 6.7.0b11)** — watch item, don't install yet:
Unity Neural texture compression (~30% texture memory, experimental),
URP Surface Cache GI (real-time GI, no lightmap baking), GTAO, SSR, AgX
tonemapper, DLSS 4.5 upscalers, WebGPU production-ready. Most relevant to
`unity-visualizer`'s audio-reactive rendering — evaluate when the LTS
ships. Unity 7.0 alpha (7000.0) exists with CoreCLR/ECS-for-all/single-URP
but is a 2027-cycle target.

**Bridge coverage vs the 1.0.1 command surface** (audited 2026-12-02):
the bridge wraps ~15 dedicated tools (`create_gameobject`,
`add_component`, `capture_scene_view`, `create_scene`, `create_animation_clip`,
the `*_animation` family, `get_beat_data`, `plan_unity_scene`, …) plus the
`unity_command` passthrough that reaches all ~160 Pipeline commands —
legacy flat names and snake_case params are auto-translated via
`config/unity-pipeline-map.json`. High-value commands we do NOT wrap but
may want for the music-video pipeline:

- `script eval` / `script run` — compile and run C# in-memory (`run` takes
  a project .cs + static entry point, the builder-pattern path for bulk
  scene construction; `unity_control.py` already references `eval`).
- `script methodreload *` — MethodReload edits without domain reload.
- `wait_for` — block until a condition holds; useful before captures
  after lighting/animation settles.
- `job batch` — multi-command execution in one transactional request.
- `console get`/`status`/`clear` — console access (`get_console_logs` is
  gone; alias maps it here).
- Baking family (`lighting bake`, `navmesh bake`, `occlusion bake` +
  `*_bake_status` polls) — if Unity ever owns lighting for renders.
- Build/test family (`build run`/`status`, `test run`/`status`,
  `build list_profiles`) — CI headless path via `unity build`/`unity test`.
- `capture game_view` (default `source=screen`; `camera` renders off-screen
  without a Game view window — better for batchmode captures),
  `runtime simulate_key`/`simulate_pointer`.
- Package commands (`package list`/`add`/`resolve`) — dependency
  management without opening the Editor UI.
- `diagnostics profiler_*` + `memory_snapshot` — Profiler capture and
  memory snapshots, new in 1.x.

None of these are blockers — `unity_command`/`/api/unity/command` reach
them today; dedicated wrappers are a convenience/ergonomics decision, not
a capability gap.

---

## Setup & Operation

### Starting Unity for Headless Rendering

`scripts\start-unity-headless.ps1` **does exist** (added in `d017ef62`) — an
earlier revision of this doc wrongly claimed it did not. It launches
`unity-project-mcp` in persistent `-batchmode` with GPU rendering via the
`NativeMediaStudio.HeadlessPipelineBootstrap.Start` entry point; the project
writes its authenticated Pipeline port descriptor to
`Library/Pipeline/.unity-pipeline-port`. Use `-Status` / `-Stop` for control;
the process is intentionally left running.

Editor discovery inside the script prefers `UNITY_EXECUTABLE`, then globs
both install layouts — Hub's `C:\Program Files\Unity\Hub\Editor\<ver>\...`,
the Unity CLI 1.x layout `C:\Program Files\Unity <ver>\Editor\Unity.exe`,
and whatever `unity install-path --get` reports (currently `D:\Unity\Editors`
— C: was nearly full). Both projects were upgraded 6000.6.0f1 → **6000.6.7f1**
on 2026-12-02 via `unity projects upgrade` (URP 17.0.0 → 17.6.0, Timeline
1.8.13 → 6.6.0, VFX Graph → 17.6.0 in visualizer). The newest SUPPORTED
release is 6000.6.11f1, but `unity install` and a manual elevated
`UnitySetup64.exe /S /D=` both fail silently on this machine — install it via
the Unity Hub GUI when convenient, then `unity projects upgrade --to
6000.6.11f1`.

For a GUI Editor instead of batchmode, `unity open <project> --until-ready`
(Unity CLI 1.x) is the supported launch-and-wait path; once the Pipeline
server is up, `unity status` / `unity command` can drive the same Editor the
bridge talks to, and `unity close <project>` is an alternative to `-Stop`.

```powershell
# Launch Unity Editor with the MCP project open
& "C:\Program Files\Unity\Hub\Editor\<version>\Editor\Unity.exe" `
  -projectPath "<repo>\unity-project-mcp"
```

### MCP Bridge Connection

```powershell
# Bridge reads port file automatically
node tools/mcp/unity-mcp-bridge.mjs
# Exposes stdio MCP server
```

### Verification

`tools/mcp/unity-mcp-bridge.mjs` is an ESM stdio MCP server with **no
exports** — `require()`/`list_pipeline_commands()` cannot work. With the
bridge running, list tools via MCP `tools/list` or call the
`list_pipeline_commands` tool through `tools/call` from any MCP client.
The bridge ships **disabled** in client configs until Unity is running
(see AGENTS.md "MCP clients").

---

## Troubleshooting

### Unity Not Responding

| Error                  | Cause                             | Solution                                       |
| ---------------------- | --------------------------------- | ---------------------------------------------- |
| `Unity API error: 404` | Pipeline server not started       | Start Unity headless or open project in Editor |
| `no port file`         | Unity hasn't initialized Pipeline | Wait for `Library/Pipeline/` to appear         |
| `Command not found`    | Agent invented invalid command    | Use `list_pipeline_commands` to verify         |

### Render Artifacts

| Issue             | Cause                   | Fix                                        |
| ----------------- | ----------------------- | ------------------------------------------ |
| Black frames      | Camera inside geometry  | Move camera back, check `near` clip plane  |
| Blurry output     | Resolution mismatch     | Set `Screen.SetResolution` before capture  |
| Missing particles | Simulating in Edit mode | Start Play mode; particles need simulation |

---

## See Also

- [[music-video-production]] — Full production workflow
- [[3d-rendering]] — GPU rendering optimization
- [[blender-mcp]] — Blender MCP integration
- [[comfyui-workflows]] — ComfyUI for image/video generation
- [[three-js-studio]] — Browser studio implementation
- [[technical-reference]] — System architecture
- [[../architecture/decision-log.md#Q1|Architecture Decision Log]] — Q1: Unity vs Blender vs Three.js convergence
- [[prompt-engineering]] — 3D asset prompts

---

_Last updated: 2026-12-02_
