# Backend Package Guide

## Purpose
FastAPI backend for Native Media AI Studio with modular structure.

## Critical Dependency Rule (D32)
**Never reverse the dependency direction**: `api -> services -> adapters` only.
- `python tools/validation/check-import-cycles.py` is the `arch` gate
- Fails on any import cycle under `packages/backend/app`, plus any upward edge into `app.api`
- Baseline: 0 cycles, 0 inversions, 122 modules, 267 edges
- Two real cycles were removed via `services/vram_manager.py` - fix was to pass state in (`set_queue_provider`, `set_last_model_provider`) and wire in `main.py`

## Module Structure
```
packages/backend/app/
  api/          - Route definitions (routers registered in main.py)
    audio.py         - upload, analysis, cache, JSON index
    audio_stems.py   - stem separation
    audio_edit.py    - extract/rename/trim/file serving
    audio_analysis.py- result builder, suggestions, section labelling (no routes)
    audio_remix.py   - /api/audio/remix/* endpoints
    outputs_scanner.py - visible_outputs() choke point for NSFW filtering
    retrieval.py     - /api/retrieval/* (BM25 + vector + cross-encoder)
    and more...
  services/   - Business logic, never imports from api
  adapters/   - External service integrations (Ollama, Tailscale, etc.)
  core/       - Core configuration, settings, utilities
  models/     - Pydantic models/DTOs
```

## Audio System (D15)
The `/api/audio` endpoint is **four modules, not one**:
1. `audio.py` - upload, analysis endpoints, cache, JSON index
2. `audio_stems.py` - separation
3. `audio_edit.py` - extract/rename/trim/file serving
4. `audio_analysis.py` - result builder, suggestions, section labelling
5. `audio_remix.py` - `/api/audio/remix/*` endpoints

**Important**: Put new endpoints in the module matching their responsibility, not `audio.py` by default.

## Retrieval Subsystem
- `GET /api/retrieval/status`, `POST /api/retrieval/index`, `POST /api/retrieval/search`
- **Ollama must be running** (`http://127.0.0.1:11434`) or embedding fails → BM25-only
- Models: `nomic-embed-text:v1.5` (primary, 768-dim), `embeddinggemma-2:270m` (fallback)
- Reranker: `BAAI/bge-reranker-v2-m3`
- **Full cookbook**: `docs/agents/retrieval-cookbook.md`

## VRAM Rules (GTX 1070 Ti, 8 GB)
- **One heavy model at a time**
- `ollama stop <model>` when done
- Set `OLLAMA_KEEP_ALIVE=5m`
- Watch `nvidia-smi` before loading anything over ~2 GB
- Embeddings are cheap (<1 GB); vision and 8B chat models are not

## Quick Commands
- Run all gates: `python tools/run-gates.py`
- Check import cycles: `python tools/validation/check-import-cycles.py`
- Backend health: `curl -s http://127.0.0.1:8004/api/health`

## Related Knowledge Library Articles
- `docs/knowledge-library/technical/comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026.md` - Pascal dtype rules
- `docs/knowledge-library/fp32-precision-and-model-sizing-for-gtx-1070-ti-8gb-pascal-november-2026.md` - VRAM sizing per model
- `docs/knowledge-library/technical/kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026.md` - KV cache budgets
- `docs/knowledge-library/technical/best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026.md` - torch 2.14 best practices
- `docs/knowledge-library/technical/custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026.md` - Custom CUDA kernel guide
- `docs/knowledge-library/technical/character-adaptation-lora-best-practices-november-2026.md` - Character LoRA best practices