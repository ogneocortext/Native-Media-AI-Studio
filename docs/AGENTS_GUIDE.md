# AI Agent Navigation Guide

## Root Directory Purpose
This is Native Media AI Studio, a full-stack music-video creation suite with:
- **React/Vite/TypeScript frontend** (packages/frontend)
- **FastAPI backend** (packages/backend)
- **MCP bridges and Go sidecars** (tools/)
- **Unity/Blender/Remotion integrations**
- **Audio analysis and stem separation**

## Key Directories

### `packages/frontend/`
- React + Vite + TypeScript + Remotion music video generation
- Entry point: `packages/frontend/src/`
- Key: `useAudioLibrary()` hook, `state/audioLibraryStore.ts`
- Audio selectors read from one store only
- Remix UI: `features/remix/` 
- Visualizer: `unity-visualizer/` (separate project)

### `packages/backend/`
- FastAPI backend with modular structure
- **Critical**: `api -> services -> adapters` dependency flow (never reverse)
- 122 modules, 267 edges, 0 import cycles (D32 gate)
- Key modules: `api/`, `services/`, `adapters/`, `core/`
- Audio system: 4 modules (`audio.py`, `audio_stems.py`, `audio_edit.py`, `audio_analysis.py`) + `audio_remix.py`
- Retrieval: hybrid BM25 + vector with Ollama reranking
- **Never restart running services** - use `scripts/manage-servers.ps1`

### `tools/`
- MCP bridges (stdio/REST) 
- Go sidecars (`tools/go-*`)
- Audio: `music-gen`, `vision`, `blender`, `ollama`, `demos`
- **System note**: `context-store.mjs` is a library, not a server
- `unity-mcp-bridge` ships disabled (needs Unity Editor)

### `scripts/`
- **Start/manage studio**: `scripts/start-services.ps1`, `scripts/start-studio.ps1`
- **Port management**: `scripts/check-ports.ps1`
- **Service control**: `scripts/manage-servers.ps1`
- **Never use bash/sh** - use PowerShell 7 (pwsh)
- **Fall back to Python** on PowerShell failures

### `docs/`
- **Authoritative documentation** - never hand-roll frontmatter
- `knowledge-library/` - research library (100+ tagged articles)
- `architecture/` - decision log (D1-D79), visualizer module map
- `guides/` - production guides, testing workflows
- `setup/` - environment setup, Python environments
- **Key**: `python tools/run-gates.py` runs all gates

### `config/`
- `ports.json` - Single source of truth for all ports/URLs
- `settings.json` - Application settings (NSFW gate, show_nsfw)
- `tracks.json` - Track metadata and organization

### `output/`
- Generative outputs + logs (gitignored)
- `output/audio/` - processed audio files
- `output/remixes/` - generated remixes
- `output/logs/` - service logs

### `unity-project-mcp/`
- Unity project for music video generation (do not delete/move)

### `unity-visualizer/`
- Native Media Visualizer - standalone Unity audio visualization
- **Critical**: `cleanTrackName()` in `visualizerHelpers.ts`
- Audio naming: `state/audioNaming.ts`, `cleanTrackName()`
- **NSFW gate**: server-side exclusion, not client-side hiding

### `shared/`
- Shared TypeScript types used across frontend and backend

## Quick Reference Commands

| Task | Command |
|------|---------|
| Run all gates | `python tools/run-gates.py` |
| Check ports | `scripts\check-ports.ps1` |
| Start services | `scripts\start-services.ps1` |
| Status check | `scripts\manage-servers.ps1 -Action status` |
| Backend health | `curl -s http://127.0.0.1:8004/api/health` |
| Frontend dev | Vite at `http://127.0.0.1:5173` |

## For AI Agents

### Finding Code
- **Backend routes**: Check `packages/backend/app/main.py` router registrations
- **Frontend components**: `packages/frontend/src/components/`
- **Audio endpoints**: `/api/audio/` has 4 modules + remix
- **Retrieval**: `/api/retrieval/` (requires Ollama running)

### Common Pitfalls
1. **CRLF line endings**: `tools/check-line-endings.py` is a hard gate
2. **Banned characters**: Control chars, invisible chars, smart quotes in code
3. **PowerShell version**: Scripts require 7.6+; agent shell is 7.6.6
4. **Ollama must be running** for retrieval/embedding endpoints
5. **One heavy model at a time** on 8 GB GTX 1070 Ti

### Before Starting Work
1. Read `AGENTS_GUIDE.md` (this file)
2. Run `python tools/run-gates.py --only type lint` to verify build
3. Check `scripts/check-ports.ps1`
4. Verify Ollama is running if working with retrieval

## Trailer Attribution
Every commit must include `Co-authored-by: <Agent Name>` trailer
- Kilo: `Co-authored-by: Kilo <kilo@native-media-ai.studio>`
- Cline: `Co-authored-by: Cline <cline@cline.bot>`
- etc.

See `tools/agent-contribution-report.py` for commit tracking.