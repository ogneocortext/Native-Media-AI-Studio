# API Reference

> **Partial guide.** Last full pass 2026-09-26. The authoritative API surface is the running backend's `/openapi.json`; see the freshness note below for undocumented surfaces.

> **Base URL:** `http://127.0.0.1:8004` (see `config/ports.json` for current port)
> **Last Updated:** 2026-09-26 (worker lifecycle, Vite 8.3.1, TypeScript check command)
> **Freshness note (2026-11-05):** this reference predates several API
> surfaces added since — remix jobs (`/api/audio/remix/*`), Remotion
> render, lipsync-batch, retrieval (`/api/retrieval/*`), sub-agent
> (`/api/sub-agent/*`), audio mastering, media-library, notifications,
> and mcp-validate are not fully documented here. For the authoritative
> live surface, read `app.openapi()["paths"]` on the running backend or
> fetch `/openapi.json`.

## Ollama / AI Integration Endpoints

### List installed Ollama models

```text
GET /api/integrations/ollama/models
```

The endpoint returns the live Ollama catalog with normalized model metadata. The response may be consumed as `{ "models": [...] }`; clients should accept both the wrapper and legacy array form. Embedding-only models should be excluded from chat selectors.

### Ollama chat

```text
POST /api/integrations/ollama/chat
```

The configured local default is `gemma4:e2b-it-qat`. Vision/tool requests should use a model that advertises `tools` and/or `vision` in Ollama's capability metadata.

### Vision OCR / chart analysis

```text
POST /api/vision/ocr
```

The default vision model is `gemma4:e2b-it-qat`, with `qwen3-vl:4b-instruct` as `FALLBACK_MODEL` in `vision.py` (re-pulled 2026-11-23; `minicpm-v:*` pruned 2026-10-22). `bonsai-2:9b` is a verified second vision option, opt-in via the `model` form field. The backend caps context at 8192 for the 8 GB workstation.


### List all jobs

```
GET /api/jobs?status={status}
```

Optional `status` filter: `pending`, `queued`, `running`, `retrying`, `completed`, `failed`, `dead`, `cancelled`.

### Create a job

```
POST /api/jobs
Content-Type: application/json

{
  "job_type": "music_video",
  "params": {
    "audio_path": "output/audio/abc123_song.mp3",
    "audio_filename": "song.mp3",
    "visualization": {
      "style": "abstract",
      "duration": "full",
      "resolution": "1080p",
      "fps": 30,
      "color_scheme": "auto",
      "quality": "standard"
    },
    "style_template": "cyberpunk_neon",
    "beat_markers": [{"time": 0.5, "intensity": "high", "type": "beat"}]
  },
  "max_retries": 3
}
```

### Get job details

```
GET /api/jobs/{job_id}
```

### Cancel a job

```
POST /api/jobs/{job_id}/cancel
```

### Retry a failed job

```
POST /api/jobs/{job_id}/retry
```

### Delete a job

```
DELETE /api/jobs/{job_id}
```

### Get queue statistics

```
GET /api/jobs/stats
```

### Clear completed jobs

```
POST /api/jobs/clear-completed
```

---

## Audio

### Upload an audio file

```
POST /api/audio/upload
Content-Type: multipart/form-data

file: <binary audio data>
```

Supported formats: MP3, WAV, FLAC, OGG, M4A, WMA, AAC. Max size: 500 MB.

**Response:**

```json
{
  "success": true,
  "filename": "my_song.mp3",
  "stored_path": "D:/.../output/audio/abc123_my_song.mp3",
  "size_bytes": 5242880,
  "message": "Audio file uploaded successfully (5120 KB)"
}
```

### List uploaded audio files

```
GET /api/audio/files
```

### Analyze audio (real)

```
POST /api/audio/analyze
Content-Type: multipart/form-data
file: <binary>

→ 200 {
  "tempo_bpm": 97.5,
  "duration_seconds": 234.12,
  "beat_count": 336,
  "beat_times": [20.329, 20.944, ...],
  "onset_times": [...],
  "energy_curve": [0.12, 0.34, ...], // 100 pts 0-1
  "confidence": 0.365,
  "sections": [{"type":"intro","start":0.0,"end":29.5,"energy":0.2}, ...], // 8 energy-aware, beat-snapped
  "stored_path": "D:/.../output/audio/85a406ef_...mp3",
  "job_id": "85a406ef"
}
```

No mocks — fails with `503 librosa not installed` or `500 Analysis failed` and surfaces in wizard.

### Get analysis result

```
GET /api/audio/analysis/{job_id}
```

Returns JSON analysis result with beat times, tempo, amplitude envelope.

### Get timing metadata (Remotion / AI-agent ready)

```
GET /api/audio/timing-metadata/{filename}
```

Returns a `TimingContract` optimized for Remotion compositions and AI-generated graphics:

```json
{
  "filename": "song.mp3",
  "duration": 234.12,
  "bpm": 97.5,
  "bpmConfidence": 0.86,
  "beats": [
    { "time": 20.329, "drumType": "kick", "energy": 0.92, "isDownbeat": true, "bpm": 98.0 }
  ],
  "sections": [
    { "type": "intro", "start": 0.0, "end": 29.5, "energy": 0.2, "bpm": 96.0 }
  ],
  "energyCurve": [{ "time": 0.0, "value": 0.12 }, ...],
  "amplitudeEnvelope": [0.12, 0.34, ...],
  "lyrics": [{ "start": 4.2, "end": 8.1, "text": "...", "phraseStart": true }],
  "suggestedVisualization": "particles",
  "suggestedKineticPreset": "phonk-drift",
  "suggestedThemeSeed": "synthwave"
}
```

Field notes:
- `beats` is throttled to ~200 events (one per ~Nth onset) to keep AI keyframing tractable.
- `sections` are beat-snapped, non-overlapping, and cover `[0, duration]`.
- `energyCurve` is sub-sampled for fast interpolation in Remotion `useCurrentFrame()` loops.
- `suggestedVisualization` / `suggestedKineticPreset` / `suggestedThemeSeed` are AI-friendly hints derived from track energy/spectral features.

### Generate video section (real queue)

```
POST /api/video/generate-section
{
  "prompt": "Medium shot ...",
  "negative_prompt": "blurry",
  "steps": 15, "cfg_scale": 7.0, "seed": 42,
  "section": "intro", "duration": 15.5,
  "vertical_first": false,
  "audio_path": "D:/.../output/audio/85a406ef_...mp3",
  "audio_filename": "Take the Crown.mp3"
}
→ 200 { "success": true, "job_id": "bd1b3516-...", "output_path": "output/video/intro_bd1b...mp4", "section": "intro" }
→ Poll GET /api/jobs/{job_id} until status completed/failed
```

### Lip-sync (MuseTalk, local GPU)

```
POST /api/video/lipsync        single clip/portrait -> queued LIPSYNC job
POST /api/video/lipsync-batch  long audio -> chunked jobs + stitch
GET  /api/video/lipsync-batch/{batch_id}          batch status
POST /api/video/lipsync-batch/{batch_id}/stitch   concatenate chunks
DELETE /api/video/lipsync-batch/{batch_id}        cleanup (409 while active)
```

Full external-caller contract (base URL, payloads, polling, download
route, tailnet access): `docs/guides/LIPSYNC_API.md`.

---

## Outputs

### List all outputs

```
GET /api/outputs?file_type={type}&search={query}&limit={n}&offset={n}
```

### Get recent outputs

```
GET /api/outputs?limit={n}&offset={n}   (the list endpoint above; there is no /recent route — `recent` would be swallowed by `/{file_type}`)
```

### Get outputs by type

```
GET /api/outputs/{file_type}
```

Where `file_type` is `images`, `video`, or `audio`.

### Outputs — covers, rename, bulk delete

Audio files with embedded art (ID3 `attached pic`, FLAC `PICTURE`) are extracted via FFmpeg on scan to `audio/{stem}.jpg` and returned as `cover_image: "audio/...jpg"` (skip-list prevents `*.jpg` sidecars from appearing as standalone images).

> **Removed (2026-11-05):** `GET /api/outputs/duplicates/groups` does not
> exist — there is no duplicates-groups endpoint in the backend.

```
POST /api/outputs/{file_path}/rename
{"new_name": "My Renamed Track.mp3"}
→ 200 { "new_path": "audio/My Renamed Track.mp3" }  // also renames .json + cover .jpg sidecars
```

```
POST /api/outputs/bulk-delete
{"paths": ["audio/a...mp3", "video/b...mp4"]}
→ 200 { "deleted": [...], "failed": [], "deleted_count": 2 }
```

### Delete an output (now also removes sidecars)

```
DELETE /api/outputs/{file_path}
```

Removes file + `file.json`/`file.mp3.json` + cover `file.jpg` sidecars if inside `output/`.

### Watch events (go-watcher ingest, internal)

```
POST /api/outputs/watch-event
{"path": "<absolute path>", "event": "created|modified|deleted"}
→ 200 {"ok": true}   // 400 when path is outside output_dir
```

Called by the go-watcher sidecar (:3852) after a file's size settles. Invalidates the listing cache and broadcasts an `outputs_changed` SSE event; clients refetch rather than poll.

---

## Voice / Studio Call

The Studio call is a shared Maya <-> Nate line (state machine `idle -> ringing -> connected -> ended -> idle`). Browsers use the WebSocket `WS /api/voice/call` (control JSON frames + PCM16 binary audio); agents that cannot hold a socket — Maya's agent on the tailnet — use these HTTP endpoints, which share the same line state.

### Call state

```
GET /api/voice/call/state
→ {"state": "idle|ringing|connected|ended", "caller": "maya|nate|null",
   "callee": "maya|nate|null", "version": n,
   "started_at": ts|null, "answered_at": ts|null, "ended_at": ts|null}
```

### Place a call (ring the other side)

```
POST /api/voice/call/place        {"caller": "maya"}        // or "nate"
→ 200 line snapshot (state=ringing)   // 409 while a call is active, 422 bad caller
```

Either side may call; the callee answers or declines — over the WebSocket (`{"type":"answer"}` / `{"type":"decline"}`) or, for HTTP-only agents, via `POST /answer` and `POST /decline` below.

### Answer a ringing call

```
POST /api/voice/call/answer        {"role": "maya"}      // optional; omit to act as callee
→ 200 line snapshot (state=connected)   // 409 when not ringing, 403 when role is not the callee
```

### Decline a ringing call

```
POST /api/voice/call/decline       {"role": "maya"}      // optional; omit to act as callee
→ 200 line snapshot (state=idle)   // 409 when not ringing, 403 when role is not the callee
```

### End / cancel a call

```
POST /api/voice/call/end
→ 200 line snapshot (state=idle)      // 409 when the line is idle
```

### Speak a line to Nate (Pocket TTS)

```
POST /api/voice/call/speak          {"text": "...", "voice": "maya-blend65"}
→ 200 {"ok": true}                    // 409 unless connected, 422 empty text
```

Audio streams to Nate's rig as PCM16 24 kHz; it stops if the call ends mid-stream.

### Recent transcripts (Nate's utterances, oldest first)

```
GET /api/voice/call/transcripts
→ {"entries": [{"who": "nate", "text": "...", "at": ts}, ...]}   // newest 50
```

Nate's speech is buffered server-side whether or not anyone polls this; entries clear when the next call is placed.

---

## Health & System

### Ping

```
GET /api/health/ping
```

### Health check

```
GET /api/health
```

### Service status

```
GET /api/services/status
```

### Render health (system resources)

```
GET /api/render/health
```

---

## Image Generation

### Generate image (direct)

```
POST /api/integrations/{backend}/generate
Content-Type: application/json

{
  "prompt": "cyberpunk cityscape",
  "negative_prompt": "blurry, low quality",
  "steps": 20,
  "cfg_scale": 7.0,
  "width": 512,
  "height": 512,
  "seed": -1,
  "sampler": "Euler a"
}
```

`backend` can be `comfyui` or `sd_webui`.

### Queue image job

```
POST /api/integrations/{backend}/job
Content-Type: application/json

{
  "prompt": "cyberpunk cityscape",
  "steps": 20,
  "cfg_scale": 7.0,
  "width": 512,
  "height": 512
}
```

### Compile Storyboard to HyperFrames

```http
POST /api/hyperframes/compile-storyboard
Content-Type: application/json
```

```json
{
  "name": "my-storyboard",
  "title": "My Storyboard",
  "storyboard": {
    "track": "My Track",
    "duration": 10,
    "scenes": [
      {"title": "Opening", "description": "Establishing shot", "duration_seconds": 4},
      {"title": "Payoff", "description": "Resolution", "duration_seconds": 6}
    ]
  }
}
```

Returns generated composition and manifest paths, scene count, and duration.
The compiler accepts both the current Ollama `duration_seconds` scene contract
and legacy `start`/`end` or `time_range` contracts.

---



### GPU Snapshot

```
GET /api/health/gpu
```

Returns real-time GPU stats including VRAM, utilization, temperature, and per-process breakdown.

**Response:**

```json
{
  "available": true,
  "name": "NVIDIA GeForce GTX 1070 Ti",
  "memory_used_mb": 7881,
  "memory_free_mb": 311,
  "memory_total_mb": 8192,
  "memory_percent": 96.2,
  "gpu_utilization": 38,
  "memory_controller_utilization": 26,
  "temperature_c": 45,
  "processes": [
    { "pid": 1234, "name": "blender.exe", "used_mb": 2048, "kind": "compute" }
  ]
}
```

### 3D Generation Status

```
GET /api/3d/status
```

Returns 3D generation service status and model availability.

### Generate 3D Model

```
POST /api/3d/generate
Content-Type: application/json

{
  "prompt": "a futuristic robot",
  "output_name": "robot_model",
  "steps": 15,
  "seed": 42
}
```

Generates a 3D model from text prompt using Hunyuan3D-2mini. Returns `{success, model_path}`.

---

## Real-Time Events (SSE — canonical)

### Connect

```
GET http://127.0.0.1:8004/api/events
Accept: text/event-stream
# Browser: const es = new EventSource('/api/events'); es.onmessage = (e) => { JSON.parse(e.data) }
```

Legacy `ws://127.0.0.1:8004/ws` returns `426 Upgrade Required` (compat shim for old clients) — use SSE `events_url`/`sse_url` from `config/ports.json`. Vite proxy `/ws` entry is legacy compat.

### Event types received

- `job.queued` — Job added to queue
- `job.started` — Job started processing
- `job.progress` — Progress update (0.0 to 1.0)
- `job.completed` — Job finished successfully
- `job.failed` — Job failed with error
- `job.cancelled` — Job was cancelled
- `system.health_changed` — Health status changed
- `system.resource_warning` — VRAM/resource warning (`system.resource_warning`)
- `heartbeat` — Keep-alive ping (every 30s)

### Go-dashboard SSE fallback

If backend SSE is unavailable, the frontend falls back to `http://127.0.0.1:3847/events` (go-dashboard). The backend also fans out events to go-dashboard via `POST /publish` so subscribers on either stream see the same updates.

## Transcription & Lyrics

### Transcribe audio → LRC (faster-whisper)

```
POST /api/audio/transcribe                (JSON: {filename, language?, model_size?})

GET  /api/audio/transcript/{filename:path}          → raw transcript JSON
GET  /api/audio/transcript/lrc/{filename:path}      → LRC text
GET  /api/audio/transcript/lrc-word/{filename:path} → word-level JSON
GET  /api/audio/transcript/lyrics/{filename:path}   → lyrics payload
```

The router mounts at `/api/audio` (`api/transcription.py`), not
`/api/transcription`. Engine is **faster-whisper** (`services/transcription.py`),
not WhisperX.

### Lyrics CRUD

```
GET  /api/lyrics/track/{track_id}                  → lyrics for a track
POST /api/lyrics/track/{track_id}  {lrc: string}   → save lyrics
GET  /api/lyrics/by-filename/{filename:path}       → lyrics by audio filename
POST /api/lyrics/import-lrc  (multipart LRC file)
GET  /api/lyrics/tracks-with-lyrics                → tracks that have lyrics
GET  /api/lyrics/visual-preset/{track_id}          → visual preset per track
POST /api/lyrics/visual-preset/{track_id}          → save preset mapping
```

LRC sync surfaced via `useLrcSync` + `Canvas2DVisualizer`/`VisualizerScene`/`KineticLyricOverlay`; parser fixes `offset`/multi-stamp/60.00 rollover at `services/lyricsParser.py:8` + `lyricsParser.ts:84`.

## ComfyUI Process Management

```
GET  /api/services/comfyui/status           → managed ComfyUI status
POST /api/services/comfyui/start?port=8188
POST /api/services/comfyui/stop
POST /api/services/comfyui/restart
POST /api/services/comfyui/update           → git pull + requirements reinstall (when local)
GET  /api/services/comfyui/version
POST /api/services/comfyui/interrupt
```

Plus the bridge surface under the same prefix: `/bridge/status`,
`/bridge/link`, `/bridge/unlink`, `/bridge/nodes`, `/bridge/workflows`,
`/bridge/integrity`, `/bridge/models`, `/input`, `/output`. (Prefix
corrected 2026-11-05 — the router mounts at `/api/services/comfyui`,
`api/comfyui.py:17`.)

Native ComfyUI HTTP API is also directly reachable at `http://127.0.0.1:8188` (`/prompt`, `/queue`, `/history`, `/view`, `/system_stats`).

## Docs & Knowledge Library

```
GET /api/docs/list?search={q}&vault_only={bool}   → list vault + guide docs
GET /api/docs/file?path=knowledge-library/index.md → raw markdown / JSON
GET /api/docs/vault                                → vault-only shortcut
GET /api/docs/manifest  → agent.manifest.json
GET /api/docs/prompts   → prompts.json
GET /api/docs/codebase  → codebase.json
GET /api/docs/api-registry → api-registry.json
GET /api/docs/mcp-registry → mcp-registry.json
GET /api/docs/bootstrap → single-call bootstrap (manifest + codebase + API + MCP + vault index)
GET /api/docs/search?q={q}                        → ranked full-text search
GET /api/docs/structure?depth={n}                 → directory tree
```

Frontend `Documentation.tsx` renders these live; JSON badges + copy buttons.

## Logs

```
GET  /api/logs/                         → log file info (rotation: 10MB × 5)
GET  /api/logs/{log_name}?lines={n}     → tail (app.log, error.log, comfyui.log, queue.log, ollama.log)
POST /api/logs/clear                    → clear all logs
POST /api/logs/frontend                 → ingest frontend console logs
```

## Data — Tracks / Prompts / Visuals / Sessions / Preferences

```
GET    /api/data/tracks/?search=&status=&artist=&limit=         → list tracks (CSV import via POST /api/data/tracks/import)
POST   /api/data/tracks/  |  PATCH /api/data/sessions/{id} | DELETE /api/data/{prompt_id}
GET    /api/data/  (prompts, favorite/use toggles)
GET    /api/data/audio/ | visuals/ | sessions/ | preferences/
PUT    /api/data/preferences/{key}
```

Frontend `TrackManager` + `StoryboardPage` consume these.

## Audio — Extended

Beyond `POST /api/audio/analyze` + `GET /api/audio/analysis/{job_id}` documented above:

```
POST /api/audio/analyze-cuda          → CUDA-accelerated variant
GET  /api/audio/analysis/by-filename/{filename} → cached result by original filename (Three.js beat timeline)
GET  /api/audio/file/{filename:path}  → serve raw audio file
POST /api/audio/separate              → stem separation (vocals/drums/bass/other → stems/, auto-encodes MP3 copies)
GET  /api/audio/stems/{filename:path} → stems (WAV URLs) + stems_mp3 (MP3 URLs)
GET  /api/audio/stem-file/{track}/{stem}?format=wav|mp3 → serve stem; mp3 lazily encoded from WAV on first request (a WAV-only stem is never served as `audio/mpeg`)
POST /api/audio/analyze               → {tempo_bpm, duration_seconds, beat_count, beat_times[≤4000],
                                         downbeat_times, onset_times[≤800], energy_curve[100],
                                         amplitude_envelope[≤1024], spectral, sections, confidence, timing_contract}
GET  /api/audio/analysis/summary/{filename} → compact agent view (incl. has_downbeats, spectral, beats_truncated)
POST /api/audio/ensure-analysis       → ensure cached analysis else trigger
POST /api/audio/analyze-all           → batch analyze library
```

## Health — Extended

Beyond `GET /api/health` + `GET /api/health/gpu`:

```
GET  /api/health/gpu/history?range=1h&limit=2000&include_processes=false → DB-backed trending history (5m|15m|1h|6h|12h|24h|7d or since_ms)
GET  /api/health/gpu/stats?range=1h    → aggregated avg/min/max/cur + linear-regression trend (flat|up|down) over window
DELETE /api/health/gpu/history?keep_days=0 → purge (0 = wipe all, else keep N days; 14-day auto-retention)
GET  /api/health/gpu/processes         → per-process VRAM via Windows Performance Counters (GeForce WDDM, no admin)
GET  /api/health/ffmpeg                → FFmpeg 8.1 probe
GET  /api/3d/models             → list Hunyuan3D/Wan 2.2 model availability
POST /api/3d/generate-image     → image-to-3D variant
GET  /api/health/diagnostics           → full diagnostics
GET  /api/health/diagnostics/services  → service status including Go sidecars (go-dashboard, go-gateway, go-worker, go-media, go-ports, go-watcher, go-mcp)
GET  /api/health/diagnostics/system    → CPU/RAM/disk + system memory breakdown
POST /api/health/diagnostics/memory/cleanup
GET  /api/health/context               → agent context snapshot
POST /api/health/context
GET  /api/health/ollama/models         → loaded Ollama models + VRAM
POST /api/health/ollama/clear-activity
GET  /api/health/ping
```

### `/api/health/diagnostics/services` response shape

```json
{
  "backend": { "status": "ok", "port": 8004 },
  "frontend": { "status": "ok", "port": 5173 },
  "comfyui": { "status": "ok", "port": 8188 },
  "unity": { "status": "ok", "port": 7800 },
  "blender": { "status": "ok", "port": 9876 },
  "ollama": { "status": "ok", "port": 11434 },
  "sidecars": {
    "go-dashboard": { "status": "ok", "port": 3847 },
    "go-gateway":   { "status": "ok", "port": 3850 },
    "go-worker":    { "status": "ok", "port": 3849 },
    "go-media":     { "status": "ok", "port": 3848 },
    "go-ports":     { "status": "ok", "port": 3851 },
    "go-watcher":   { "status": "ok", "port": 3852 },
    "go-mcp":       { "status": "ok", "port": 3853 }
  }
}
```

### go-mcp native MCP endpoint (go-studio :3853)

`POST /mcp` speaks MCP streamable HTTP in stateless JSON mode (official
`modelcontextprotocol/go-sdk`). Clients must send
`Accept: application/json, text/event-stream`. Methods: `initialize`,
`tools/list`, `tools/call` — plus `GET /api/health`, `GET /version`,
`GET /status` for diagnostics. Tools: `studio_status` (fleet health),
`list_media` (library files under `output/`), `media_probe`,
`media_waveform`, `media_loudness` (ffprobe/ffmpeg via the media listener's
`runOp`), `port_check` (TCP probe).

---

## Unity control

The backend exposes a stable control plane for custom frontends and automation:

```http
GET  /api/unity/status
GET  /api/unity/commands
POST /api/unity/command
```

Start the Unity project once in persistent batch mode with GPU rendering:

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\start-unity-headless.ps1
```

The launcher keeps `unity-project-mcp` in Edit mode so shader/material authoring commands remain available. The Unity Pipeline descriptor is written to `unity-project-mcp/Library/Pipeline/.unity-pipeline-port` and the backend automatically handles authentication and gateway/direct fallback.

Typical shader workflow:

```json
{"command":"create_asset","parameters":{"path":"Materials/Visualizer.mat","type":"Material","shader":"NativeMedia/AudioSyncMediaLibrary"}}
{"command":"set_material_properties","parameters":{"material":"Assets/Materials/Visualizer.mat","properties":{"_Bass":0.82,"_Mid":0.56,"_Treble":0.38,"_Beat":1,"_Energy":0.84,"_AudioTime":8.0,"_Progress":0.038,"_Intensity":1.35}}}
{"command":"set_component_properties","parameters":{"target":"/ShaderTarget","type":"MeshRenderer","properties":{"m_Materials":["Assets/Materials/Visualizer.mat"]}}}
{"command":"capture_game_view","parameters":{"source":"camera","width":800,"height":450,"save_path":"output/media_library_audio_sync.png"}}
```

`NativeMedia/AudioSyncMediaLibrary` is the Unity-side shader intended for media-library tracks. It consumes the same normalized concepts as the browser visualizer: bass, mid, treble, beat, energy, audio time, and playback progress. The frontend helper `syncUnityAudioFrame({ material, frame })` maps a visualizer `AudioData` snapshot to these shader properties and sends them through `set_material_properties`. Use the track's relative path when requesting cached analysis, for example `Suno-V6-Mini/SunoV6Mini-Ad-Nauseam.m4a`.


`capture_game_view` requires a camera. A custom scene can create one with `create_gameobject`, then `add_component` using `Camera`, and position it with `set_transform`. The command returns `{ok: true, data: ...}` on success or `{ok: false, error: "..."}` on a Unity/runtime error.

This is a headless Unity Editor process, not a standalone player. The Unity project process must remain running, but the Editor GUI does not need to remain open. A standalone runtime/player with the same command surface would be required to remove the Unity process dependency entirely.

---

## Media

### Probe media file

```
GET /api/media/probe?path={relative_path}
```

Returns FFprobe metadata for a file under the output directory.

### Get waveform peaks

```
GET /api/media/waveform?path={relative_path}&max_points={n}
```

Returns a downsampled amplitude envelope for waveform visualization:

```json
{
  "path": "output/audio/abc123_song.mp3",
  "peaks": [0.12, 0.34, ...],
  "duration": 234.12,
  "sample_rate": 22050,
  "max_points": 200
}
```

`max_points` defaults to 200 and controls the number of returned amplitude buckets.

### Get loudness

```
GET /api/media/loudness?path={relative_path}
```

Returns EBU R128 loudness metrics (LUFS).

### Extract thumbnail

```
POST /api/media/thumbnail
Content-Type: application/json

{ "path": "output/video/abc123_clip.mp4", "timestamp": 5.0 }
```

Extracts a frame at the given timestamp.

### Regenerate cover

```
POST /api/media/cover
Content-Type: application/json

{ "path": "output/audio/abc123_song.mp3" }
```

Re-extracts embedded cover art (`attached pic`) via FFmpeg.

---

## Error Handling

**Format:**

```json
{
  "detail": "Error message",
  "status_code": 500
}
```

**Common Errors:**
| Code | Description |
|------|-------------|
| 400 | Bad Request - Invalid parameters or file type |
| 404 | Not Found - Resource does not exist |
| 413 | Payload Too Large - File exceeds size limit |
| 500 | Internal Server Error - Processing failed |
| 503 | Service Unavailable - Required dependency missing |

---

## Agent Guidelines

### Best Practices

 - Always URL-encode filenames when using them in API paths
 - Handle multipart/form-data for file uploads (don't set Content-Type header manually)
 - Check job status before attempting to retrieve results
 - Use SSE (`GET /api/events`) for real-time updates instead of polling; `ws://…/ws` is a legacy shim
 - Cache analysis results to avoid re-analyzing the same file

### Rate Limiting

No rate limiting for local development.

### Retry Strategy

Exponential backoff for 5xx errors, max 3 retries.
