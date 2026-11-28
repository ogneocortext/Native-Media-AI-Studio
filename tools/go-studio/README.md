# go-studio — consolidated local sidecar

One Go process that hosts the seven loopback HTTP listeners the studio uses
for work the Python backend doesn't want to do itself. Built from this
directory (`go build -o ../../bin/go-studio.exe .`); started by
`scripts/start-services.ps1` / `manage-servers.ps1` as `go-studio`.

Decision D70 merged the five former single-purpose binaries
(`tools/go-dashboard`, `go-media`, `go-worker`, `go-gateway`, `go-ports` —
kept for reference) into this one binary. Each listener keeps its legacy
port and route surface, so every existing caller works unchanged.

## The seven listeners

| port | listener   | what it does for the app                                            | used by                                             | status    |
| ---- | ---------- | ------------------------------------------------------------------- | --------------------------------------------------- | --------- |
| 3847 | dashboard  | Mirrors every backend SSE event onto its own `/events` stream for external subscribers. The frontend reads the backend's `/api/events` directly, so nothing in the app consumes this today. | `app/sse/handler.py` (fire-and-forget publish)      | optional  |
| 3848 | media      | Two surfaces: async FFmpeg job runner (`POST /process`, progress events) and **sync ops** (`POST /run`: probe / loudness / waveform / thumbnail) that `ffmpeg_tools.py` prefers over its own subprocess path — 4-way parallel, off the Python event loop, with Python fallback when down. | `services/go_media_client.run` via `ffmpeg_tools.py` | **live**  |
| 3849 | worker     | Writes `<name>.json` metadata sidecars next to generated media (prompt, seed, model, params) off the Python event loop. This is what makes prompts/seeds visible in the Media Library. | `go_worker_client.write_sidecar` — image_generator, storyboard_generator, export_matrix, comfyui_workflow_handler | **live**  |
| 3850 | gateway    | Proxies `/proxy/{bridge}/*` to the Unity (:7800), Blender (:9876), ComfyUI (:8188) and Ollama (:11434) MCP bridges through one hop. Only the `unity` bridge has real callers today. | `go_gateway_client` — api/unity_control.py, api/native_open.py | **live**  |
| 3851 | ports      | Fast TCP "is this port in use" checks (`GET /check/{port}`, `/scan`). `core/port_manager` uses it as an accelerator and falls back to its own socket probe when it's down. | `core/port_manager` (optional fast path)            | optional  |
| 3852 | watcher    | fsnotify watch on `<PROJECT_ROOT>/output` (recursive). Debounces writes per path and only reports once file size is stable, then POSTs to `/api/outputs/watch-event` — the backend invalidates its listing cache and rebroadcasts `outputs_changed` over SSE so the Media Library refreshes live. | `watcher.go` → backend `outputs_endpoints.watch_event` | optional  |
| 3853 | mcp        | Native MCP server (official `modelcontextprotocol/go-sdk`, streamable HTTP, stateless JSON mode). Agents call tools directly — no Python hop. | MCP clients → `POST /mcp` | reserved  |

**go-mcp tools:** `studio_status` (fleet health: all listeners + backend),
`list_media` (library-eligible files under `output/`, scanner rules applied),
`media_probe` (ffprobe summary), `media_waveform` (normalized peaks),
`media_loudness` (EBU R128: integrated LUFS / LRA / true peak),
`port_check` (TCP probe on 127.0.0.1). Media tools reuse the media
listener's `runOp` ffmpeg path; paths may be absolute or relative to
`output/`.

If a listener is down, only `worker` and `gateway` degrade real features
(sidecar metadata stops being written; Unity control loses its proxy hop).
The other five are accelerators or spare capacity — the app is designed to
run fine without them, which is why the health page does not count them
against overall status.

## Routes (per listener)

- **dashboard**: `GET /api/health`, `GET /version`, `POST /publish`, `GET /events`
- **media**: `GET /api/health`, `GET /version`, `POST /process`, `POST /run`, `GET /jobs`, `GET|DELETE /jobs/{id}`, `GET /events`
  - `/run` ops: `probe` (ffprobe JSON → `stdout`), `loudness` (ebur128 tail → `stderr`), `waveform` (`peaks`/`count`, max_points default 240), `thumbnail` (writes `output`, width default 480)
- **worker**: `GET /health`, `GET /version`, `POST /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/sidecar?filename=`
- **gateway**: `GET /health` (per-bridge status + latency), `ANY /proxy/{bridge}/{path}`, `GET /bridges`, `GET /version`
- **ports**: `GET /api/health`, `GET /version`, `GET /check/{port}`, `GET /scan?ports=8000,5173`
- **watcher**: `GET /api/health`, `GET /version`, `GET /status` (watch root, pending count, events sent/failed, last event)
- **mcp**: `POST /mcp` (MCP streamable HTTP — initialize, tools/list, tools/call; requires `Accept: application/json, text/event-stream`), `GET /api/health`, `GET /version`, `GET /status`

## Configuration

Per-listener port overrides: `GO_DASHBOARD_PORT`, `GO_MEDIA_PORT`,
`GO_WORKER_PORT`, `GO_GATEWAY_PORT`, `GO_PORTS_PORT`, `GO_WATCHER_PORT`,
`GO_MCP_PORT`.

- `PROJECT_ROOT` — worker writes sidecars under `<root>/output`, watcher
  watches `<root>/output` (default `.`)
- `MCP_BRIDGE_ENDPOINTS` — gateway bridge table, `name=url` comma-separated
- `MCP_BRIDGE_HEALTH_PATHS` — per-bridge health probe paths, `name=path`
- `WATCH_ROOT` — watcher root override (default `<PROJECT_ROOT>/output`)
- `BACKEND_URL` — watcher event target (default `http://127.0.0.1:8004`)
- `WATCH_DEBOUNCE_MS` — settle window per file (default 1500)

## Layout

- `main.go` — listener table, graceful shutdown, build info
- `shared.go` — CORS, JSON helpers, health/version payloads, job IDs
- `dashboard.go` / `media.go` / `worker.go` / `gateway.go` / `ports.go` /
  `watcher.go` / `mcp.go` —
  one file per listener; each opens with a doc comment describing its
  contract and wiring status
- `main_test.go` — Go unit tests (`go test ./...`)
