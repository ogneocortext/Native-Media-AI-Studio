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
| 3848 | go-media | FFmpeg job runner: CLI + `POST /process`, `/jobs`, SSE `/events`, 4-way concurrency cap; **`POST /run` sync ops live** | `/run` ops live; **`/process` live for `scene_detect`** (edit-analysis cut/silence detection → JSON, first real async caller); thumbnail/normalize/concat/extract_audio remain available |
| 3849 | go-worker | Job registry + `<name>.json` sidecar writer | Sidecar writes live; **job registry live** — backend queue mirrors every job upsert via `PUT /jobs/{id}` (`queue/manager.py::_post_job_mirror`, fire-and-forget, SQLite stays source of truth) |
| 3850 | go-gateway | CORS-uniform `/proxy/{bridge}/*` to Unity/Blender/ComfyUI/Ollama | All four bridges in table; `/proxy/*` optionally gated by `GO_GATEWAY_TOKEN` bearer; verified `/proxy/ollama/api/tags` → 200 |
| 3851 | go-ports | TCP port probe (`/check`, `/scan`) | Live fast path for `core/port_manager` |
| 3852 | go-watcher (in go-studio) | fsnotify watcher on `output/` → reports new files to backend | Live; settled video/audio writes trigger thumbnail + probe/loudness/waveform sidecar warm |
| 3853 | go-mcp (in go-studio) | MCP bridge surface | Live |
| 3854 | go-gpu (in go-studio) | `nvidia-smi --query-gpu` poller, 2 s cadence, 8192-sample ring | Live — `/api/health`, `/latest`, `/samples`; verified on GTX 1070 Ti (42 °C, ~40 W). Read-only mirror; backend `gpu_telemetry` table remains the persisted history |

Legacy single-purpose binaries (`go-dashboard`, `go-gateway`, `go-media`, `go-ports`, `go-worker`) still exist as modules but the running service is `go-studio`.

## Research findings

- **Child-process FFmpeg, never linked libraries** — the dominant Go media-service pattern (Neuroclip "cockpit", Encore transcoding writeups): spawn `ffmpeg`/`ffprobe` as `exec.CommandContext` argv (no shell), stream capped logs, kill the tree on cancel. go-media already does this.
- **Async-by-default job API** — `202 + job id`, poll or webhook/SSE for completion. go-media's `/jobs` + `/events` already matches; the missing piece is a backend caller.
- **NVML from Go** — NVIDIA `go-nvml` claims Linux-only support, but `gpu-monitoring-tools` bindings carry Windows `LDFLAGS` (`-LC:/Program Files/NVIDIA Corporation/NVSMI -lnvml`). Needs a spike before relying on it; the zero-dependency fallback is polling `nvidia-smi --query-gpu` (already proven in this repo's scripts).
- **Event-driven media pipeline** — go-watcher already sees every file landing in `output/`; pairing it with go-media ops (thumbnail, waveform, scene/silence detection) gives previews and QC without backend polling.

## Ranked expansion opportunities

1. ~~**Wire `go-media_client.py` into real call sites**~~ — **done**: `/run` ops live via `ffmpeg_tools.py` + `outputs_scanner.py`; the async `/process` API now has its first real caller — `scene_detect` powers `POST /api/media/edit-analysis` (see [[ai-video-editing-scene-detection-december-2026]]). Remaining `/process` ops (normalize/concat/extract_audio) still have no caller — candidates: proxy transcodes for video playback.
2. ~~**Watcher → go-media auto-pipeline**~~ — **done**: `POST /api/outputs/watch-event` warms, for every settled video/audio write inside `output/`: poster frame (video only) plus probe duration, LUFS loudness, and waveform peaks merged into the file's `<stem>.json` sidecar (`analyzed_mtime` stamp makes repeat events free). All ops route through go-media `/run` with ffmpeg fallback; scanner picks the sidecar fields up on next listing.
3. ~~**GPU telemetry sidecar**~~ — **done via `nvidia-smi` polling** (the zero-dependency fallback; no NVML spike needed): `tools/go-studio/gpu.go` polls every `GPU_POLL_MS` (default 2000) into an 8192-sample ring, served at `:3854` (`/api/health`, `/api/gpu/latest`, `/api/gpu/history`). Backend `go_gpu_url` config added and health fan-in reports it as the "GPU telemetry poller" sidecar. Persisted history still lives in `gpu_telemetry` (30 s Python loop); go-gpu is the high-resolution live channel.
4. ~~**go-worker job registry activation**~~ — **done**: `PUT /jobs/{id}` upsert on :3849; `queue/manager.py` mirrors create/update/dead-letter/retry/delete transitions fire-and-forget via `go_worker_client.put_job`. Verified live: a failing `image_generation` job shows `dead` in both SQLite-backed API and the Go registry. `GET /jobs/{id}` / `GET /jobs` on the sidecar survive backend restarts.
5. ~~**go-gateway bridge expansion**~~ — **done**: bridge table covers unity/blender/comfyui/ollama; optional `GO_GATEWAY_TOKEN` bearer gates `/proxy/*` (health/bridges stay open). CORS `PUT` added for the worker upsert path.

## Follow-through: the 2026-12-15 consult round (T-PLT-186..190)

A second review round (external consult, graded against the codebase and
implemented by Maya directly) landed four changes and three verdicts:

- **Media jobs are crash-safe and cancel-true** (T-PLT-186): MediaJob
  carries lifecycle state; terminal jobs stay queryable in a bounded
  history; cancel kills the ffmpeg process tree (taskkill /T /F on
  Windows, process-group kill on Unix); the worker registry reconciles
  restored non-terminal jobs to "interrupted" on startup.
- **Structured observability** (T-PLT-187): JSON logs to stdout plus a
  rotating file at `output/logs/go-studio.jsonl` (5 MiB, one backup), a
  startup banner (pid, Go version, ffmpeg path, listener ports), and
  health payloads reporting live job/slot/status counts.
- **Watcher report retry** (T-PLT-188): a failed `/api/outputs/watch-event`
  report retries with backoff (2s/5s/15s/30s/60s) instead of dropping;
  `/status` counts retried/recovered/dropped events.
- **GPU window aggregates** (T-PLT-189): `GET /api/gpu/summary?minutes=N`
  returns avg/max for temp, util, memory and power from the ring buffer.
  Persisted history still lives in `gpu_telemetry`; no VRAM lifecycle
  ownership moved into Go.

Verdicts recorded in T-PLT-190, so they stop resurfacing as open items:

- The async `/process` operations normalize/concat/extract_audio (and
  async thumbnail) are **available-but-unused, formally shelved**. Wiring
  a first caller (proxy transcodes for playback) is a product decision.
- The **gateway already meets the bar**: 15 s proxy timeout, 2 s health
  timeout, per-bridge status and latency. No code change; it stays thin.
- Python's FFmpeg subprocess **fallback stays by design**: it is
  resilience for when the sidecar is down, not residue, so "Go is the
  only process that runs FFmpeg" is rejected as a goal.

## Non-goals / cautions

- Do **not** port Python ML work into Go — the research consensus and this repo's own split agree: Go owns process/orchestration/I/O, Python owns torch/onnx inference.
- go-media's 4-process concurrency cap is right for an 8 GB card shared with ComfyUI; don't raise it for "throughput" — VRAM contention is the real limit.

## Related

- [[go-tools-operator-summary-2026]] :see-also — Go Tools Operator Summary
