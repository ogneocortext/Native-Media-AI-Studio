---
tags:
  - technical
  - go
  - architecture
aliases:
  - Go sidecar expansion
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> Inventory of the Go executables in Native Media AI Studio (`tools/go-*`), what is live vs. reserved capacity, and ranked expansion opportunities from external research (Go media-pipeline patterns, NVML bindings). Dated November 2026; re-verify wiring status before acting — the codebase moves fast.

---

## Current inventory (verified 2026-11-29)

Six modules under `tools/`; **`go-studio` is the consolidated binary** (decision D70) hosting one loopback listener per legacy port, so callers never changed:

| Port | Role | Live surface | Status |
|------|------|--------------|--------|
| 3847 | go-dashboard | SSE fan-out mirror (`POST /publish` → `GET /events`) | Live but optional — frontend uses backend `/api/events` |
| 3848 | go-media | FFmpeg job runner: CLI + `POST /process`, `/jobs`, SSE `/events`, 4-way concurrency cap; **`POST /run` sync ops live** | `/run` ops live (probe/loudness/waveform/thumbnail via `ffmpeg_tools.py` + `outputs_scanner.py` posters, Python fallback); async `/process` job API still reserved |
| 3849 | go-worker | Job registry + `<name>.json` sidecar writer | Sidecar writes live (comfyui_workflow_handler, export_matrix, image_generator, storyboard_generator); job registry unused |
| 3850 | go-gateway | CORS-uniform `/proxy/{bridge}/*` to Unity/Blender/ComfyUI/Ollama | Only `unity` bridge used today |
| 3851 | go-ports | TCP port probe (`/check`, `/scan`) | Live fast path for `core/port_manager` |
| 3852 | go-watcher (in go-studio) | fsnotify watcher on `output/` → reports new files to backend | Live |
| 3853 | go-mcp (in go-studio) | MCP bridge surface | Live |

Legacy single-purpose binaries (`go-dashboard`, `go-gateway`, `go-media`, `go-ports`, `go-worker`) still exist as modules but the running service is `go-studio`.

## Research findings

- **Child-process FFmpeg, never linked libraries** — the dominant Go media-service pattern (Neuroclip "cockpit", Encore transcoding writeups): spawn `ffmpeg`/`ffprobe` as `exec.CommandContext` argv (no shell), stream capped logs, kill the tree on cancel. go-media already does this.
- **Async-by-default job API** — `202 + job id`, poll or webhook/SSE for completion. go-media's `/jobs` + `/events` already matches; the missing piece is a backend caller.
- **NVML from Go** — NVIDIA `go-nvml` claims Linux-only support, but `gpu-monitoring-tools` bindings carry Windows `LDFLAGS` (`-LC:/Program Files/NVIDIA Corporation/NVSMI -lnvml`). Needs a spike before relying on it; the zero-dependency fallback is polling `nvidia-smi --query-gpu` (already proven in this repo's scripts).
- **Event-driven media pipeline** — go-watcher already sees every file landing in `output/`; pairing it with go-media ops (thumbnail, waveform, scene/silence detection) gives previews and QC without backend polling.

## Ranked expansion opportunities

1. ~~**Wire `go-media_client.py` into real call sites**~~ — **done for `/run` ops** (probe, loudness, waveform, thumbnail were already routed through `ffmpeg_tools.py`; `outputs_scanner.extract_video_thumbnail` now uses probe+thumbnail for library posters too). Remaining: the async `/process` job API (normalize/concat/extract_audio) still has no caller — candidates: proxy transcodes for video playback, `silencedetect`/`scdet` for the music-video pipeline.
2. ~~**Watcher → go-media auto-pipeline**~~ — **partially done**: `POST /api/outputs/watch-event` now warms the poster frame for every settled video write (path contained to `output/`, background task, go-media thumbnail with ffmpeg fallback). Remaining: waveform peaks and probe metadata on the same trigger.
3. **GPU telemetry sidecar** — Go NVML (spike Windows support) or `nvidia-smi` polling at 1–5 s cadence, feeding the same `gpu_telemetry` table or a lighter channel. Would give finer power/temp resolution than the current 30 s Python loop — useful now that power cost metering exists.
4. **go-worker job registry activation** — it already persists job snapshots to `output/.go-worker-jobs.json`; wiring `create_job`/`get_job` gives async pipelines a durable status surface surviving backend restarts.
5. **go-gateway bridge expansion** — add authenticated proxy paths for ComfyUI (:8188) and Ollama (:11434) so external tools get one CORS-uniform, optionally-token-gated hop instead of hitting services directly.

## Non-goals / cautions

- Do **not** port Python ML work into Go — the research consensus and this repo's own split agree: Go owns process/orchestration/I/O, Python owns torch/onnx inference.
- go-media's 4-process concurrency cap is right for an 8 GB card shared with ComfyUI; don't raise it for "throughput" — VRAM contention is the real limit.
