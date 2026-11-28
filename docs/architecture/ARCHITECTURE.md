# Architecture Overview

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Frontend (React + Vite)                   │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────────────┐  │
│  │Dashboard │ │Music Video│ │ Media Lib│ │ Visualizer (Three)│  │
│  └──────────┘ └──────────┘ └──────────┘ └───────────────────┘  │
│         │              │           │               │            │
│         └──────────────┴───────────┴───────────────┘            │
│                              │                                   │
│                    Zustand Stores + API Client                   │
│                              │                                   │
└──────────────────────────────┼───────────────────────────────────┘
                                │ HTTP + SSE
                                │

┌──────────────────────────────┼───────────────────────────────────┐
│                    Backend (FastAPI)                              │
│                              │                                   │
│  ┌───────────────────────────┴───────────────────────────────┐  │
│  │                      API Routers                            │  │
│  │  ┌─────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐  │  │
│  │  │ /api/jobs│ │/api/audio│ │/api/outputs│ │/api/health │  │  │
│  │  └─────────┘ └──────────┘ └──────────┘ └──────────────┘  │  │
│  └───────────────────────────────────────────────────────────┘  │
│                              │                                   │
│  ┌───────────────────────────┴───────────────────────────────┐  │
│  │                    Job Queue Manager                        │  │
│  │  ┌─────────────────────────────────────────────────────┐  │  │
│  │  │           Job Processor (Asyncio)              │  │  │
│  │  │  ┌─────────────┐ ┌──────────────┐ ┌──────────────┐ │  │  │
│  │  │  │AudioAnalysis│ │ MusicVideo   │ │ ImageGen     │ │  │  │
│  │  │  │  Handler    │ │  Handler     │ │  Handler     │ │  │  │
│  │  │  └─────────────┘ └──────────────┘ └──────────────┘ │  │  │
│  │  └─────────────────────────────────────────────────────┘  │  │
│  └───────────────────────────────────────────────────────────┘  │
│                              │                                   │
│  ┌───────────────────────────┴───────────────────────────────┐  │
│  │                    Data Layer                               │  │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────────────────┐  │  │
│  │  │ SQLite   │ │  Output  │ │  Config (ports.json)     │  │  │
│  │  │ Database │ │  Files   │ │                          │  │  │
│  │  └──────────┘ └──────────┘ └──────────────────────────┘  │  │
│  └───────────────────────────────────────────────────────────┘  │
│                                                                   │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │               External Adapters                            │  │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐                  │  │
│  │  │ ComfyUI  │ │ Ollama   │ │ Unity    │                  │  │
│  │  └──────────┘ └──────────┘ └──────────┘                  │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                      Go Sidecars (Infrastructure)                │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │ go-dashboard │  │ go-gateway   │  │ go-worker            │  │
│  │   :3847      │  │   :3850      │  │   :3849              │  │
│  │ SSE + health │  │ MCP bridge   │  │ Sidecar I/O + jobs   │  │
│  │              │  │ proxy        │  │                      │  │
│  └──────────────┘  └──────────────┘  └──────────────────────┘  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐           │
│  │ go-media     │  │ go-ports     │  │ go-watcher   │           │
│  │   :3848      │  │   :3851      │  │   :3852      │           │
│  │ FFmpeg jobs  │  │ Port checker │  │ Dir watcher  │           │
│  └──────────────┘  └──────────────┘  └──────────────┘           │
│                    ┌──────────────┐                              │
│                    │   go-mcp     │                              │
│                    │   :3853      │                              │
│                    │ MCP tools    │                              │
│                    └──────────────┘                              │
└─────────────────────────────────────────────────────────────────┘
```

## Music Video Pipeline

```
Audio Upload          Analysis           Job Queue          Rendering
─────────────        ─────────          ──────────          ──────────
                       
User selects    →    File saved     →   Job created    →   Audio analysis
audio file           to output/audio    with params          (librosa)
                       
Upload via      →    Librosa         →   Job queued     →   FFmpeg renders
multipart form       extracts beats      in SQLite           frames with
                     tempo, onset                          visualization
                                                           filters
                                                        →
                                                   Frames + audio
                                                   composited into
                                                   final MP4
```

## Job Lifecycle

```
CREATED → QUEUED → RUNNING → COMPLETED
                         ↘
                          FAILED → RETRYING → QUEUED
                                   ↘
                                    CANCELLED
```

## Data Flow

1. **Frontend** uploads audio via `POST /api/audio/upload`
2. **Backend** stores file, returns `stored_path`
3. **Frontend** creates job via `POST /api/jobs` with `stored_path` in params
4. **Queue Manager** enqueues job, broadcasts `job.queued` via SSE
5. **Job Processor** picks up job, calls appropriate handler
6. **Handler** processes job, updates progress via SSE
7. **On completion**, output file is saved to `output/video/` or `output/previews/`
8. **Frontend** receives `job.completed` with output path via SSE

## Media Data Alignment Principle

**Rule:** All media-derived data (track lists, filenames, BPM, duration, metadata) must come from the media library API (`/api/audio/files` and `/api/audio/analysis`). No hardcoded track lists, filenames, or metadata in frontend code.

This ensures the frontend always reflects what's actually in the library, eliminates duplicate sources of truth, and removes stale hardcoded values.

### Aligned Components
- `features/three-js-studio/ThreeJSStudio.tsx` — Track dropdown reads `useAudioLibrary()` (the single store per D16); BPM from analysis API
- `features/visualizer/Visualizer.tsx` — Track selection via `useAudioLibrary()`
- `features/audio-analysis/AudioAnalysisPage.tsx` — Track listing via `useAudioLibrary()`

`listAudioFiles()` has exactly one caller — `state/audioLibraryStore.ts`.
Components must not call it directly (D16).

### Misaligned Components (Needs Refactor)
_(None — all components now source media data from the library API)_

## Key Components

### Frontend Stores (Zustand)
- `jobStore` — Job queue state, SSE connection
- `healthStore` — System health, adapter status (15/30s polls, SSE primary)
- `outputStore` — Generated media files, filters
- `gpuStore` — GPU snapshot polling
- `uiStore` — Shared UI state (focus mode toggle)

### Go Sidecar Services
- `go-studio` — consolidated sidecar binary (D70; watcher added D87, MCP server added D88) hosting seven loopback listeners: `go-dashboard` SSE stream hub (`/events`) + health on `:3847`, `go-gateway` MCP bridge proxy on `:3850` (Unity bridge in use; Blender/ComfyUI/Ollama configured), `go-worker` async sidecar I/O on `:3849`, `go-media` FFmpeg offload on `:3848` (`POST /run` sync ops — probe/loudness/waveform/thumbnail — used by `ffmpeg_tools.py` with in-process fallback; async `/process` still reserved), `go-ports` port checker on `:3851`, `go-watcher` `output/` directory watcher on `:3852` (fsnotify → `POST /api/outputs/watch-event` → `outputs_changed` SSE → Media Library live refresh), `go-mcp` native MCP tool server on `:3853` (official `modelcontextprotocol/go-sdk`, stateless streamable HTTP at `POST /mcp`; tools: `studio_status`, `list_media`, `media_probe`, `media_waveform`, `media_loudness`, `port_check`). Ports and routes are unchanged; only the process boundary merged.

### Frontend UX (2026-09-08 polish)
- `Sidebar.tsx` — Progressive disclosure: `Generate`/`System` collapsible (System default closed, auto-opens on active route), External demoted to footer link. `GoServicesCard` throttled 5s→15s.
- `MusicVideoWizard/steps.tsx` — `ConfigureStep` Steps/CFG/Seed hidden in `<details>` (summary shows live values); vertical-first checkbox retains safe-zone hint.
- `Visualizer.tsx` + `globals.css` — Empty hero overlay when no library tracks (3-step guide, CTA browse, radial violet backdrop).
- `vite.config.ts` — `three/addons` alias + `dedupe: [three, three-stdlib]` eliminates duplicate loaders (~100KB gz).
- `video-editor/Root.tsx` — Vertical-first compositions `*Vertical` at `1080×1920` for Shorts/Canvas per `ai-video-trends-2026.md`.

### Three.js Studio
- **Paste Code Panel** — Insert AI-generated JavaScript or JSON directly into the 3D scene. Supports `function applyScene(scene, camera, renderer) { ... }` or JSON scene descriptions.
- **Focus Mode** — Hides all UI (sidebar, header, panels, drawer, playback controls) for unobstructed canvas view. Toggle via header button or `Escape` key. Canvas auto-resizes to fill viewport.
- **Media Data** — Track list sourced from `useAudioLibrary()` (D16 single store); BPM/duration from analysis API. No hardcoded track data.

### Visualizer
- **Focus Mode** — Hides all UI with floating controls overlay (record, save, exit). Toggle via header button or `Escape` key.
- **Video Recording** — Captures canvas via `MediaRecorder` API (VP9/VP8/WebM fallback). Saves to `.webm` file.
- **Track Metadata** — Dropdown shows BPM and duration fetched from analysis API.
- **Object URL Cleanup** — Properly revokes `URL.createObjectURL` to prevent memory leaks.

### Backend API
- `/api/audio/files` — Deduplicated file listing (by display name, strips hash prefix)
- `/api/audio/analysis/by-filename/{filename}` — Cached analysis lookup by filename
- `/api/data/audio/` — Database-backed listing with optional `distinct` parameter
- `save_audio_file` — Prevents duplicate entries by checking existing filenames
- `cleanup_old_system_resources` — Purges system snapshots older than 7 days

The `/api/audio` prefix is served by seven modules registered in `main.py`
(updated 2026-11-05): `audio.py` (upload, analysis endpoints, cache, JSON
index), `audio_stems.py` (separation), `audio_edit.py`
(extract/rename/trim/file serving), `audio_analysis.py` (result builder,
suggestions, section labelling — no routes), `audio_remix.py`
(`/api/audio/remix/*`), `audio_mastering.py` (mastering chain), and
`transcription.py` (faster-whisper). See D15 in the decision log;
`tools/snapshot-audio-routes.py --check` guards the route surface.

### Backend Services
- `AudioAnalyzer` — Librosa-based feature extraction
- `MusicVideoHandler` — FFmpeg video rendering with visualization filters
- `ImageGenerationHandler` — ComfyUI integration
- `ComfyUIWorkflowHandler` — Custom workflow execution
- `VRAMManager` — GPU memory coordination between Ollama and ComfyUI
- `CUDAProcessor` — GPU-accelerated FFT and audio analysis
- `Gen3DService` — 3D model generation (Hunyuan3D-2mini)
- `GoGatewayClient` — Async HTTP client for `go-gateway` proxy calls (Unity/Blender/ComfyUI/Ollama)
- `GoWorkerClient` — Async HTTP client for `go-worker` sidecar writes (image/video/audio JSON metadata)
- **Tooling** (moved to `tools/`): `audio_analysis_agent`, `audio_fingerprinting`, `structure_analysis`, `blender/builder`, `blender/lyrics_sync`, `coding_benchmark`, `ollama_benchmark`

### Shared Timing Layer (`shared/timing.ts`)
Single source of truth for beat/section/energy timing contracts across backend, frontend, Remotion, and AI agents:
- `TimingContract` — normalized beat events, sections, energy curve, lyrics
- `getSectionAtTime()` / `getBeatNearTime()` / `getNextBeatIn()` — binary-search helpers
- `generateTimingHints()` — throttled beat pulses + section-change/drop/build_up hints for AI renderers
- Array variants (`getBeatNearTimeFromArray`, `getNextBeatInFromArray`) for legacy flat `beat_times[]`

### Database Schema (SQLite)
- `jobs` — Job records with status, progress, params, results
- `job_events` — Event log for auditing
