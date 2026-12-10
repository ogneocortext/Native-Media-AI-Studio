# Config Guide

## Purpose
Configuration files for Native Media AI Studio. All runtime configuration lives here. Ports, settings, and track metadata are the single source of truth — change them here, not in scripts or components.

## Critical Files

### `ports.json` - Single Source of Truth
- **Purpose**: Every local service port and URL in the studio
- **Vite proxies** `/api` and `/config` through these
- **Startup scripts** read from it
- **Frontend fetches** `/config/ports.json` at runtime
- **Convention**: Change a port HERE, not in a script or component
- **Two backend processes cannot bind the same port**
- **Run `scripts/check-ports.ps1`** before starting a second instance

**Conventions**:
- `*_port`: TCP port number only
- `*_host`: Bind address for a local server. Frontend host stays 127.0.0.1 (loopback only)
- `*_url`: Full base URL including scheme and host
- `comfyui_*`: ComfyUI, started separately. Never required for core app to boot
- `go_*_url`: Go sidecars (see `tools/go-*`). Optional: studio runs without them
- `sse_url / events_url`: Server-Sent Events feed. Shared with Go dashboard on 3847
- `ws_url`: WebSocket endpoint for bidirectional traffic (chat, live job control)
- `backend_events_url`: Backend's own event stream; distinct from Go dashboard's
- `ollama_url / atomic_chat_url`: Local AI services. `load_config` reads these from THIS file
- `atomic_chat_enabled`: Whether the Atomic Chat adapter is active. Also owned by this file

**Never override** these from `settings.json` - they are ignored on purpose (see `core/config.py`).

### `settings.json` - Application Settings
- `nsfw` (default: false) - visibility gate flag
  - When false: `/nsfw` is not served, no nav entry exists
  - `GET /api/outputs/nsfw` answers `[]` while it is off
  - Flagged items are excluded **server-side** from all library lists
  - `visible_outputs()` in `api/outputs_scanner.py` is the one choke point
  - **Never re-add client-only hiding** - flagged items leak if gate is skipped
- `show_nsfw` - governs whether `/nsfw` nav entry exists

**NSFW is a visibility gate, not a cleanup** (D79):
- The flag is the `nsfw` media tag
- Flagged items are excluded **server-side** from `/api/outputs`, `/recent`, `/{file_type}`
- and every path-only library list (favorites, collections, tags, trash, organization)
- `visible_outputs()` is the one choke point - a new general list endpoint that skips it leaks flagged items
- `show_nsfw` only governs whether `/nsfw` is served and whether its nav entry exists

### `tracks.json` - Track Metadata
- Track organization metadata
- Used for favorites, collections, tags, trash organization

## Quick Reference
- Read `ports.json` first when configuring any service
- Never hardcode port numbers - read from `config/ports.json`
- NSFW gate: server-side only, don't attempt client-only hiding
- One heavy model at a time on 8 GB GTX 1070 Ti

## Related Documentation
- `docs/knowledge-library/technical/comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026.md` - Pascal dtype rules
- `docs/knowledge-library/fp32-precision-and-model-sizing-for-gtx-1070-ti-8gb-pascal-november-2026.md` - Model VRAM sizing
- `docs/knowledge-library/technical/kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026.md` - KV cache budgets
- `docs/knowledge-library/technical/best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026.md` - torch 2.14 best practices
- `docs/knowledge-library/technical/custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026.md` - Custom CUDA kernel guide