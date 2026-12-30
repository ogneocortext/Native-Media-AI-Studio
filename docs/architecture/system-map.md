# System Communication Map

> **Source of truth for ports/URLs:** `config/ports.json`. This map lists ports for
> orientation only — if a port here disagrees with `ports.json`, `ports.json`
> wins and this doc should be updated. Systems marked **(optional)** are not
> required for the studio to boot; the app degrades gracefully without them.

## At a glance

```mermaid
flowchart LR
    subgraph Client["Client layer"]
        FE["Frontend<br/>React + Vite<br/>:5173"]
        MC["MCP clients<br/>(Kilo, Devin, Cline, Codex…)"]
    end

    subgraph BE["Backend layer<br/>FastAPI :8004"]
        API["HTTP REST + SSE<br/>/api/*  /api/events"]
        QM["Job Queue Manager<br/>(SQLite jobs + job_events)"]
        AD["External adapters<br/>Ollama :11434 · ComfyUI :8188"]
    end

    subgraph GS["Go sidecar<br/>go-studio :3847–3854"]
        GW["Gateway :3850<br/>proxy to bridges"]
        WM["Media :3848<br/>FFmpeg jobs"]
        WW["Worker :3849<br/>metadata sidecars"]
        WD["Dashboard :3847<br/>SSE mirror (optional)"]
        WP["Ports :3851 (optional)"]
        WX["Watcher :3852<br/>fsnotify output/ (optional)"]
        WG["MCP :3853 (reserved)"]
    end

    subgraph EX["External systems<br/>(bridged)"]
        UY["Unity Pipeline<br/>:7800 (REST)"]
        BL["Blender MCP<br/>socket :9876"]
        OM["Ollama<br/>:11434"]
        CM["ComfyUI<br/>:8188"]
    end

    FE <==>|HTTP REST + SSE| API
    API -->|HTTP client| QM
    API -->|HTTP client| AD
    API -.->|HTTP client| GW
    GW -->|HTTP proxy| UY
    GW -->|HTTP proxy| BL
    GW -->|HTTP proxy| CM
    GW -->|HTTP proxy| OM
    MC -.-|stdio MCP| bridges["MCP bridges<br/>tools/mcp/*<br/>(unity, blender,<br/>comfyui, ollama, vision…)"]
    bridges -->|HTTP / socket| EX
    WX -->|POST /api/outputs/watch-event| API
    FE -.->|Vite dev proxy /api| API
```

## Systems and what they do

| System | Port | Role | Required? |
|--------|------|------|-----------|
| Frontend | `:5173` | React + Vite dev server; renders UI, calls backend API | Yes |
| Backend | `:8004` | FastAPI: HTTP REST + SSE (`/api/events`), job queue, API client generation | Yes |
| go-studio dashboard | `:3847` | Mirrors backend SSE events onto `/events` for external subscribers | Optional |
| go-studio media | `:3848` | FFmpeg job runner (`POST /process`) and sync ops (`POST /run`: probe/loudness/waveform/thumbnail) | No (Python fallback) |
| go-studio worker | `:3849` | Writes metadata sidecars next to generated media | No |
| go-studio gateway | `:3850` | Proxies `/proxy/{bridge}/*` to Unity/Blender/ComfyUI/Ollama bridges | No (direct calls work) |
| go-studio ports | `:3851` | Fast TCP port-in-use checks | Optional |
| go-studio watcher | `:3852` | fsnotify on `output/`, POSTs `/api/outputs/watch-event` for live Media Library refresh | Optional |
| go-studio mcp | `:3853` | Native MCP server (streamable HTTP) | Reserved |
| Ollama | `:11434` | Local embeddings + chat models (nomic-embed-text, bge-reranker, etc.) | Yes |
| ComfyUI | `:8188` | Image/video generation workflows | Optional |
| Unity Pipeline | `:7800` | Scene/GameObject edits via `com.unity.pipeline` HTTP API | Optional |
| Blender MCP | `:9876` | Blender scene/render control over socket | Optional |

## MCP bridges (`tools/mcp/`)

These are stdio MCP servers that translate MCP tool calls into the native API of an external system. MCP clients (Kilo, Devin, Cline, Codex, opencode) talk to them over stdio; they in turn talk to the external system over HTTP or socket.

| Bridge | External system | Protocol | Port |
|--------|----------------|----------|------|
| `unity-mcp-bridge.mjs` | Unity Pipeline | HTTP POST `/api/exec` | `:7800` |
| `blender-vision-filter-mcp.mjs` | `uvx mcp-for-blender` → Blender addon | stdio proxy → TCP socket | `:9876` |
| `ollama-tools-mcp.mjs` | Ollama | HTTP | `:11434` |
| `comfyui-workflows/` | ComfyUI | HTTP | `:8188` |
| `vision-mcp.mjs` | local vision (Ollama) | HTTP | `:11434` |
| `hyperframes-mcp.mjs` | HyperFrames | — | — |
| `frontend-3d-mcp.mjs` | frontend 3D tools | — | — |
| `context-store.mjs` | (library only, not a server) | — | — |

`context-store.mjs` exports four functions with no transport — it is a library, not an MCP server, and appears in no client config.

## Key communication paths

1. **Frontend → Backend:** HTTP REST (`/api/*`) and SSE (`/api/events`). The Vite dev server proxies `/api` and `/config` to `http://127.0.0.1:8004`, so the frontend never calls the backend port directly in dev.
2. **Backend → Go sidecars:** HTTP via typed clients (`go_media_client`, `go_worker_client`, `go_gateway_client`, `core/port_manager`). Falls back to in-process Python when a sidecar is down.
3. **Backend → Ollama / ComfyUI:** direct HTTP (`:11434`, `:8188`) — also reachable through go-gateway `:3850` via `/proxy/ollama/*` or `/proxy/comfyui/*`.
4. **MCP clients → Bridges:** stdio. Bridges (`tools/mcp/*`) forward to external systems (Unity `:7800`, Blender `:9876`, ComfyUI `:8188`, Ollama `:11434`).
5. **Go watcher → Backend:** `POST /api/outputs/watch-event` when files in `output/` stabilize; backend rebroadcasts `outputs_changed` over SSE so the Media Library refreshes live.
6. **Backend → Unity:** either direct to `:7800` or via go-gateway `:3850/proxy/unity/*` (Unity bridge is the only one with real callers today).

## Dependency rule

`api → services → adapters`, only downward. Services and adapters must never import `api`. External systems (Ollama, ComfyUI, Unity, Blender) sit outside this graph and are reached only through adapters/clients.

## What this map intentionally does not show

- Per-endpoint route surface (see `tools/snapshot-audio-routes.py --check` and `tools/route-snapshot.txt` for the audio route inventory; `app.openapi()["paths"]` for the full surface).
- Per-file imports (see `docs/source-map.md` for backend/frontend layout).
- Model inventory and VRAM budgets (see `docs/agents/local-model-inventory.md` and `tools/model-reliability/roster.md`).
