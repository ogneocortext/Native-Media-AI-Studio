---
tags:
  - platform
  - go
  - architecture
aliases:
  - Go Studio Operator Summary
  - Go Sidecar Quick Reference
cssclasses:
  - platform-guide
date: 2026-12-05
type: entity
---

> [!info] Purpose
> The one-page operator reference for the Studio's Go tools: what runs,
> on which ports, what breaks if it stops, and which document owns the
> details. Written for the moment an agent (or the owner) needs the Go
> layer explained fast, without reading three long documents.

---

## The short version

One Go process, `go-studio`, does all the Go work in the app. It hosts
eight loopback listeners on ports 3847-3854, each keeping the port and
routes of the single-purpose binary it replaced (decision D70), so no
caller ever changed. It is built with one `go build` command and started
as the `go-studio` service by `scripts/start-services.ps1`. If it stops,
three listeners degrade real features (worker, gateway, ports); the rest
are accelerators or spare capacity, and the app is designed to run
without them.

## The eight listeners

| Port | Listener | What it does, in plain words | Status |
|------|----------|------------------------------|--------|
| 3847 | dashboard | Mirrors every backend SSE event onto its own `/events` stream for external subscribers. The frontend reads the backend's `/api/events` directly, so nothing in the app consumes this today. | optional |
| 3848 | media | Runs FFmpeg work off the Python event loop: sync ops (probe, loudness, waveform, thumbnail) that `ffmpeg_tools.py` prefers, with a Python fallback when it is down, plus an async job runner whose first real caller is scene detection for edit analysis. | live |
| 3849 | worker | Writes the `<name>.json` metadata sidecars (prompt, seed, model, params) next to generated media. This is what makes prompts and seeds visible in the Media Library. Four backend callers. | live |
| 3850 | gateway | One proxy hop, `/proxy/{bridge}/*`, to the Unity (7800), Blender (9876), ComfyUI (8188) and Ollama (11434) MCP bridges. Only the Unity bridge has real callers today. | live |
| 3851 | ports | Primary TCP port checker for `core/port_manager` — Go TCP connect, off the Python event loop, with Python socket probe fallback. Also exposes `/scan` for up to 100 ports in parallel. | live |
| 3852 | watcher | Watches `output/`, waits for each file's size to settle, then tells the backend so the Media Library refreshes live over SSE. | optional |
| 3853 | mcp | A native MCP server agents can call directly, no Python hop. Tools: `studio_status`, `list_media`, `media_probe`, `media_waveform`, `media_loudness`, `port_check`. No production caller yet. | reserved |
| 3854 | gpu | Polls `nvidia-smi` every 2 seconds into a ring buffer and serves `/api/health`, `/latest`, `/samples`. A read-only mirror; the backend `gpu_telemetry` table stays the persisted history. | live |

## Build and run

- Toolchain: Go 1.27 (`tools/go-studio/go.mod`).
- Build: from `tools/go-studio`, `go build -o ../../bin/go-studio.exe .`
- Test: `go test ./...` in `tools/go-studio` (`main_test.go`).
- Run: the `go-studio` service in `scripts/start-services.ps1` /
  `scripts/manage-servers.ps1`, which launches `bin\go-studio.exe`.
- The five legacy sidecar modules (`go-dashboard`, `go-media`, `go-worker`,
  `go-gateway`, `go-ports`) were consolidated into `go-studio` under
  decision D70 and their source directories removed. Their ports and routes
  are unchanged — go-studio hosts the same listeners.

## Configuration

Per-listener port overrides: `GO_DASHBOARD_PORT`, `GO_MEDIA_PORT`,
`GO_WORKER_PORT`, `GO_GATEWAY_PORT`, `GO_PORTS_PORT`, `GO_WATCHER_PORT`,
`GO_MCP_PORT`, `GO_GPU_PORT`. The ones that matter day to day:

- `PROJECT_ROOT` — where the worker writes sidecars and the watcher
  watches (`<root>/output`).
- `BACKEND_URL` — the watcher's event target (default
  `http://127.0.0.1:8004`).
- `MCP_BRIDGE_ENDPOINTS` / `MCP_BRIDGE_HEALTH_PATHS` — the gateway's
  bridge table and health probe paths.
- `GPU_POLL_MS` / `GPU_HISTORY_CAP` — gpu poller cadence and ring size.
- `GO_GATEWAY_TOKEN` — optional bearer gate on the gateway's `/proxy/*`.

## If it stops

Sidecar metadata stops being written (worker) and Unity control loses
its proxy hop (gateway). Everything else degrades to a slower built-in
path or does nothing at all, which is why the Health page does not count
these listeners against the app's overall status.

## Which document owns what

- `tools/go-studio/README.md` — the route-level contract for every
  listener. Canonical for endpoints and payloads.
- This page — the operator summary: inventory, status, failure impact.
- [[go-benefits-deep-dive-2026]] — architecture and measured benefits
  (memory, latency, why Go owns these jobs and Python does not).
- [[go-integration-2026]] — the adoption history and lessons learned.
- [[go-sidecar-expansion-opportunities-november-2026]] — what could move
  into Go next, ranked, with wiring status.

## Related

- [[go-benefits-deep-dive-2026|go-benefits-deep-dive-2026]] :see-also
- [[go-integration-2026|go-integration-2026]] :see-also
- [[go-sidecar-expansion-opportunities-november-2026|go-sidecar-expansion-opportunities-november-2026]] :see-also
