# Setup Summary — Native Media AI Studio

> **Last Updated:** 2026-11-07 — clean-environment install verified from a fresh clone (see *Clean-environment verification* below); earlier: 2026-11-05 — ports corrected to canonical `config/ports.json` values (backend 8004, frontend 5173); earlier snapshot claimed 8001/5174. ComfyUI started via `manage-servers.ps1` (`--disable-pinned-memory`, no `--enable-manager`).

## ✅ Current System Status

### Running Services (2026-09-10)

| Service | Port | Health Check | Notes |
|---------|------|--------------|-------|
| Backend (FastAPI) | 8004 | `GET http://127.0.0.1:8004/api/health` | SSE `GET /api/events`, queue, audio analysis (librosa); dynamic via `port_manager.py` |
| Frontend (Vite) | 5173 | `http://127.0.0.1:5173` | canonical grouped routes (`/create`, `/library`, `/analyze`, `/render`, `/system`) + legacy redirects; dynamic via `port_manager.py` |
| Video Editor (Remotion) | 8080 | `http://127.0.0.1:8080` | `config/ports.json` dynamic |
| ComfyUI | 8188 | `GET http://127.0.0.1:8188/system_stats` | Hunyuan3D-2mini, Wan 2.2 5B, AnimateDiff; started via `manage-servers.ps1` with `--disable-pinned-memory` |
| Unity MCP Bridge | 7800 (REST) | `POST http://127.0.0.1:7800/api/exec {command:"editor_status"}` | `tools/mcp/unity-mcp-bridge.mjs` |
| Blender MCP | 9876 (TCP) | Blender addon sidebar “Start MCP Server” | `uvx blender-mcp`, executable `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` |
| Ollama | 11434 | `GET http://127.0.0.1:11434/api/tags` | `gemma4:e2b-it-qat`, `qwen3-vl:4b` |
All seven Go listeners are hosted by the single `go-studio` binary (D70, watcher added D87, MCP server added D88);
the rows below are its ports/routes, not separate processes.

| listener | port | health probe | purpose |
|---|---|---|---|
| go-dashboard | 3847 | `GET http://127.0.0.1:3847/api/health` | SSE hub, frontend fallback for `/events` |
| go-gateway | 3850 | `GET http://127.0.0.1:3850/api/health` | MCP bridge proxy (Unity via gateway, Blender raw socket) |
| go-worker | 3849 | `GET http://127.0.0.1:3849/api/health` | Async sidecar writes for generated outputs |
| go-media | 3848 | `GET http://127.0.0.1:3848/api/health` | FFmpeg offload (`POST /run` probe/loudness/waveform/thumbnail) + async job runner |
| go-ports | 3851 | `GET http://127.0.0.1:3851/api/health` | Port availability checker |
| go-watcher | 3852 | `GET http://127.0.0.1:3852/api/health` | output/ dir watcher -> `/api/outputs/watch-event` -> `outputs_changed` SSE |
| go-mcp | 3853 | `GET http://127.0.0.1:3853/api/health` | Native MCP server (`POST /mcp`, stateless streamable HTTP): studio_status, list_media, media_probe, media_waveform, media_loudness, port_check |

### Python Environments

| Env | Path | Use |
|-----|------|-----|
| Primary (CUDA, backend) | `D:\conda-envs\nma-studio-cuda\Scripts\python.exe` — Python 3.11.9, PyTorch 2.14.0+cu126 | Backend, `tools/analyze_and_sync.py`, CUDA processor |
| System CUDA Toolkit | `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4` — nvcc 12.4 | `nvcc`, Nsight profiling, native CUDA builds |
| ComfyUI Runtime | `D:\conda-envs\comfyui-cuda\Scripts\python.exe` — PyTorch 2.14.0+cu126 | ComfyUI service only |
| Standalone tooling | `D:\conda-envs\studio-tools\Scripts\python.exe` — Python 3.14.x | Pure-tooling scripts that do NOT import backend/CUDA/ComfyUI code |
| Fallback (CPU) | `.\venv\Scripts\python.exe` | CPU-only fallback |

`nma-studio-cuda` and `comfyui-cuda` are standalone venvs built from `C:\Users\Aomega Imaging\AppData\Local\Programs\Python\Python311` (3.11.9), fully decoupled from `D:\conda-envs\space-analyzer-cuda` (different project — do not touch). `studio-tools` is a standalone venv built from `C:\Python314\python.exe` (3.14.x) for pure-tooling scripts. Former `runtime/venvs/.venvs/venv_*` 8-venv matrix was a draft plan and was never created — see `docs/setup/python-environments.md`.

### ComfyUI Location

External install at `D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI` (not `third_party/ComfyUI`).

| Model | Location | VRAM |
|-------|----------|------|
| SD 1.5 | `ComfyUI/models/checkpoints/v1-5-pruned-emaonly.safetensors` | 4GB |
| Hunyuan3D-2mini | `ComfyUI/models/diffusion_models/hunyuan3d-2mini` | ~5GB |
| Wan 2.2 5B | `ComfyUI/models/diffusion_models/wan2.2-5b` | 6-8GB 480p |
| AnimateDiff | `ComfyUI/custom_nodes/ComfyUI-AnimateDiff-Evolved` + motion modules | ~1.6GB |

### Generated Outputs

| Type | Location |
|------|----------|
| Images | `output/images/` + sidecar `.json` |
| Video | `output/video/*.mp4` |
| Audio | `output/audio/` + `analysis/` cache + `audio/{stem}.jpg` cover sidecar |
| 3D | `output/generated_3d/*.glb` |

---

### Clean-environment verification (2026-11-07)

The full stack was installed and run from a **fresh clone of main**
(`c02ef2c6`) on a clean Linux VM with none of the owner's
custom-configured tooling on PATH — no conda env, no CUDA, 8 GB RAM.
Backend booted on :8000 (**378 routes**, `/api/health` answering),
frontend served by Vite on :5173, and the API verified end-to-end
through the Vite proxy. ComfyUI and Ollama report offline and the
app degrades gracefully, as designed.

Verified recipe (deltas from the rig's setup) — now canonical in
`docs/setup/LINUX_VM.md`:

- **Backend**: Python 3.12 venv; `requirements.txt` **minus the
  three `opentelemetry-*` lines** (that pin stack does not resolve
  on Python 3.12 — it expects the rig's 3.11). `openai` is now in
  requirements.txt, so no extra install is needed.
- **Frontend**: `pnpm install --frozen-lockfile` at the **repo
  root** (pnpm 12.17.0 workspace; the frontend's `catalog:` deps
  mean npm cannot install this project at all).
- **Versions proven**: Python 3.12.3, Node 24.22, pnpm 12.17.0 —
  below the README's Node 26+ line, which reflects the rig, not a
  hard floor.

Known cold-boot gaps on main — **both resolved** (verified 2026-11-08):

1. ~~`app/main.py` imports `app/api/test_analytics.py`, which is not
   committed~~ — file is tracked now.
2. ~~`app/core/database.py`'s media re-export omits
   `get_all_item_collections` and `get_all_item_tags`~~ — both
   re-exported (database.py:157,396).

## 🚀 Quick Start (Current)

```powershell
# Start all services
pnpm start
# or: pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\start-studio.ps1

# Check status
pnpm servers status
# or: pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\manage-servers.ps1 -Action status

# Backend only (studio venv, CUDA) — dynamic port via port_manager.py
D:\conda-envs\nma-studio-cuda\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --app-dir packages/backend

# ComfyUI (own runtime env) — --enable-manager required for Manager queue API
D:\conda-envs\comfyui-cuda\Scripts\python.exe main.py --port 8188 --disable-pinned-memory --enable-manager
# WorkingDirectory: D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI
```

See `docs/setup/CONDA_SETUP.md`, `docs/setup/VIDEO_SETUP.md`, `docs/setup/MODEL_SETUP.md` for model-specific guides, and `docs/setup/SYSTEM_REQUIREMENTS.md` for system-level tools.

---

## 📁 Key Files Reference (Current)

### Configuration
- `config/ports.json` — Dynamic port map (backend 8004, frontend 5173, video 8080, comfyui 8188, SSE `events_url`/`sse_url`, legacy `ws_url`, go sidecars 3847–3851)
- `config/settings.json` — AppConfig
- `opencode.json` — MCP servers (6: ollama-tools, vision, remotion, comfyui --force-remote, blender 9876, unity 7800)
- `kilo.jsonc` — Kilo Code instructions (`AGENTS.md`, `Guidelines.md`)

### Scripts
- `scripts/start-studio.ps1` — Start all services (canonical)
- `scripts/manage-servers.ps1` — Individual control (start/stop/status/restart/health/update-comfyui)
- `scripts/start-services.ps1` — Detached background launcher (backend + frontend + Go sidecars)
- `scripts/check-env-health.ps1` — Python env decoupling & CUDA validation
- `scripts/capture-visualizer-frames.mjs` — Frame capture utility (→ `tools/vision/analyze.mjs` for analysis)
- `tools/resource-watchdog.py` — RAM/commit-charge monitor + orphan reaper (`status` / `watch` / `reap`); logs to `output/logs/resource-watchdog.jsonl`

### Output (gitignored)
- `output/images/`, `output/video/`, `output/audio/`, `output/generated_3d/`, `output/audio_analysis/`

### Knowledge Library
- `docs/knowledge-library/` — Vault: 79 md + 19 json + 1 canvas (see `index.md`, `README.md`)

---

## 🔧 Troubleshooting

### Backend won't start (Port 8004 in use)
```powershell
# Port manager auto-increments; check:
Get-NetTCPConnection -LocalPort 8004 -State Listen
# or kill orphan python from previous crash:
taskkill /F /IM python.exe
# prefer managed restart:
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\manage-servers.ps1 -Action restart -Services backend
```

### ComfyUI not responding
```powershell
curl http://127.0.0.1:8188/system_stats
# Restart
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\manage-servers.ps1 -Action restart -Services comfyui
```

### Media Library not loading
1. `curl http://127.0.0.1:8004/api/health`
2. Check `packages/frontend` Vite proxy (`vite.config.ts` → `/api` → 8004)
3. Refresh page; check `GET /api/outputs` response

---

## 📊 GTX 1070 Ti 8GB Notes

- Image 512x512 20 steps: ~14-20s, 6-7GB
- Hunyuan3D-2mini 15 steps: ~5GB, 2-3 min
- Wan 2.2 5B 480p: 6-8GB fits; 14B 720p needs 24GB (cloud)

---

## Archive Note

Previous Aug 2026 content referenced `frontend/src/...` (now `packages/frontend/src/...`), `third_party/ComfyUI` (now external), `http://localhost:3002` (now 5173/8080), and `WebSocket ws://.../ws` (now SSE `GET /api/events`). Those paths are preserved in git history.

*See also: `docs/implementation-summary.md` (Three.js Studio 2026-08-27), `docs/guides/MUSIC_VIDEO_GUIDE.md` (Wizard 5-step), `docs/guides/GPU_PIPELINE.md` (CUDA 12.4).*
