---
tags:
  - technical
  - documentation
  - tagging
aliases:
  - Agent Code Authoring Quick Reference
  - Code Authoring for Agents
  - Writing Code in this Repo
cssclasses:
  - technical-guide
date: 2026-12-01
type: concept
---

# Agent Code Authoring Quick Reference

> **Purpose:** A practical, code-level guide for AI agents writing code in the Native Media AI Studio repo. Use this when you're about to edit, add, or modify source code — not for high-level architecture (see [[technical-reference]]) or creative workflow (see [[music-video-production]]).

---

## 1. Backend: Adding a New API Endpoint

### Step 1: Choose the right module under `app/api/`

| Endpoint responsibility | Module | Example |
|-------------------------|--------|---------|
| Audio upload, analysis, cache, JSON index | `app/api/audio.py` | `audio.py` |
| Stem separation | `app/api/audio_stems.py` | `audio_stems.py` |
| Extract/rename/trim/file serving | `app/api/audio_edit.py` | `audio_edit.py` |
| Result builder, suggestions, section labelling (no routes) | `app/api/audio_analysis.py` | — |
| Remix build/enhance/file | `app/api/audio_remix.py` | `audio_remix.py` |

> **Rule:** Put the new endpoint in the module matching its responsibility. Do not default to `audio.py`.

### Step 2: Register the router in `main.py`

All three audio routers are registered in `packages/backend/app/main.py`. After adding routes, add the import and `app.include_router(...)`. If you forget, the routes vanish silently — OpenAPI is generated from decorators, not handler bodies.

Verify: `app.openapi()["paths"]` should contain your new path. `app.routes` reports 39 router groupings with zero `/api/audio` paths while all 286 operations are live — do not trust `app.routes` for route detection.

### Step 3: Follow the layering rule

```
api -> services -> adapters
```

- **`app/api/`** — HTTP handlers, request/response schemas, routing
- **`app/services/`** — Business logic, external integrations
- **`app/adapters/`** — Third-party API clients (Ollama, ComfyUI, Unity, Blender)

Services and adapters must **never** import `api`. Use deferred (function-local) imports only as a last resort — they hide cycles. Run `python tools/validation/check-import-cycles.py` to verify.

#### Example: A minimal new API endpoint

```python
# packages/backend/app/api/my_feature.py
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/my-feature", tags=["my-feature"])


class MyRequest(BaseModel):
    prompt: str
    output_name: str


class MyResponse(BaseModel):
    success: bool
    result_path: str | None = None


@router.post("/generate", response_model=MyResponse)
async def generate(request: MyRequest) -> MyResponse:
    """Generate something using the feature service."""
    try:
        # Call into services, never into adapters directly from api layer
        from ..services.my_service import generate_feature

        result = await generate_feature(request.prompt, request.output_name)
        return MyResponse(success=True, result_path=result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
```

Then register in `packages/backend/app/main.py`:

```python
from .api.my_feature import router as my_feature_router

# ... after other include_router calls
app.include_router(my_feature_router)
```

---

## 2. Backend: Adding a New Service

- Create the file in `packages/backend/app/services/`
- Keep it focused on one responsibility
- If it needs queue state or Ollama model state, pass it in via setter functions (e.g., `set_queue_provider`, `set_last_model_provider`) — do not reach back into `api` or `queue.manager`
- Add tests under `packages/backend/tests/`

---

## 3. Frontend: Adding a Component

- Source: `packages/frontend/src/features/<area>/`
- Use Tailwind v4 (`@theme/layers`, OKLCH theming)
- Follow existing component patterns in the same feature directory
- TypeScript strict mode — run `pnpm type-check` to check
- Run `pnpm lint` / `pnpm format` before committing

---

## 4. Running Gates and Tests

| Task | Command |
|------|---------|
| All gates (docs + lint + type + tests) | `python tools/run-gates.py` |
| Docs/hygiene only | `python tools/check-all.py` |
| Backend tests | `pytest` (from `packages/backend/`) |
| Frontend unit tests | `pnpm test:unit` |
| Ruff (Python lint) | `ruff check` / `ruff format` |
| TSC (TypeScript) | `pnpm type-check` |
| ESLint | `pnpm lint` |

**Important:** Run gates through `python tools/run-gates.py`, not by hand — it owns Windows exit-code and UTF-8 decoding problems that produce false passes/failures.

**Interpreter:** The correct Python is `D:\py-envs\nma-studio-cuda\Scripts\python.exe` (3.11.9, `nma-studio-cuda` venv). `C:\Python314` passes `ruff` and `pytest --version` but **fails the backend test suite** (temp cleanup `PermissionError`). Use `tools/run-gates.py` — it probes and caches the winner.

**Node:** `fnm default v26.14.0`. Do not hardcode a Node version — check `fnm list` if unsure.

**PowerShell:** Must be PowerShell 7+. `powershell` (5.1) is retired. Use `pwsh`. For scripts with newlines, backticks, `$`, or mixed quotes, write to a file and execute — never inline (enforced by `tools/hooks/check-exec-command.py`).

---

## 5. Adding a Knowledge Library Article

1. Scaffold: `python tools/kb-add.py --title "..." --category <primary> --type <type>`
   - Writes schema-compliant frontmatter (primary tag first, then `aliases:`, `cssclasses:`, `date:`, `type:`)
   - Auto-links related docs, registers in `index.md` + `knowledge-tracker.md` + `log.md`
   - Runs the validator
2. **Never hand-roll frontmatter** — `tools/validation/validate-knowledge-tags.py` rejects it at commit (primary-tag-first rule, required fields, tracker/index count sync)
3. Full contract: `docs/knowledge-library/_schema.md`; tag taxonomy: `docs/knowledge-library/tagging-guide.md`

---

## 6. File Conventions (Hard Gates)

| Convention | Rule | Enforced by |
|------------|------|-------------|
| **Line endings** | Never flip a file's style. Use `tools/_ioutil.write_text_like(path, text)` for tracked text files — never `Path.write_text()` on Windows (it converts `\n` to `\r\n`) | `check-line-endings.py` |
| **Character hygiene** | ASCII punctuation in source only. No control characters, invisible/format characters, mojibake, or smart quotes in code/identifiers/paths | `check-banned-chars.py` |
| **Commit attribution** | Every commit ends with `Co-authored-by: Kilo <kilo@native-media-ai.studio>` | `commit-msg` hook / `agent-contribution-report.py --check` |
| **Move/rename** | Update every reference in the same commit | `check-path-references.py` |
| **Gitignored dirs** | `storage/` is gitignored (runtime data: transcriptions, voices, backups, queue, etc.) | `.gitignore` |

---

## 7. Pre-Commit Hooks (17 Total)

All run automatically on commit. The ones most likely to catch agent mistakes:

| Hook | What it catches |
|------|-----------------|
| `check-banned-chars` | Control chars, smart quotes, mojibake in tracked text |
| `check-line-endings` | CRLF/LF style flips on tracked files |
| `validate-knowledge-tags` | KB frontmatter, tracker/index count sync |
| `check-import-cycles` | Services/adapters importing `api` (upward edges) |
| `check-doc-facts` | Model inventory vs `ollama list`, doc counts |
| `check-path-references` | Dangling references to moved/renamed files |
| `nesting` | Indentation violations (e.g., 3→4 space) |

If a hook fails, fix the issue — do not bypass with `--no-verify` unless the failure is pre-existing and unrelated to your change.

---

## 9. Feature-to-Code Location Map

| Feature | API routes | Services | Adapters | Frontend |
|---------|-----------|----------|----------|----------|
| Audio upload/analysis | `app/api/audio.py` | `services/audio_analyzer.py`, `services/audio_analysis_handler.py` | — | `src/features/audio-analysis/` |
| Stem separation | `app/api/audio_stems.py` | `services/source_separation.py`, `services/stem_analysis.py` | — | `src/features/audio/` |
| Audio edit/trim/serve | `app/api/audio_edit.py` | `services/ffmpeg_tools.py`, `services/audio_edit.py` | — | `src/features/audio/` |
| Remix build/enhance | `app/api/audio_remix.py` | `services/stem_remixer.py`, `services/remix_*.py` | — | `src/features/remix/` |
| ComfyUI integration | `app/api/comfyui.py`, `app/api/integrations_comfyui.py` | `services/comfyui_bridge.py`, `services/comfyui_manager.py` | `adapters/comfyui.py` | `src/features/comfyui/` |
| Blender MCP | `app/api/blender.py` | `services/blender_service.py` | `adapters/blender_adapter.py` | `src/features/blender/` |
| Unity | `app/api/unity_control.py` | `services/unity_service.py` | `adapters/unity_adapter.py` | `src/features/unity/` |
| Ollama | `app/api/integrations_ollama.py` | — | `adapters/ollama_adapter.py` | `src/features/ollama/` |
| Queue/jobs | `app/api/jobs.py` | `services/queue/` | — | `src/features/queue/` |
| Outputs/media library | `app/api/outputs.py` | `services/media_covers.py`, `services/asset_registry.py` | — | `src/features/media/` |
| Video | `app/api/video.py` | `services/video_import.py`, `services/video_model_bench.py` | — | `src/features/video/` |
| 3D generation | `app/api/gen3d.py` | `services/gen3d/` | — | `src/features/generate3d/` |
| Storyboards | `app/api/storyboards.py` | `services/storyboard_*.py` | — | `src/features/storyboards/` |
| Retrieval/search | `app/api/retrieval.py` | `services/retrieval_service.py` | — | `src/features/retrieval/` |
| Local models | `app/api/local_models.py` | `services/model_inventory.py` | — | `src/features/models/` |

---

## 10. Quick Reference: Common "Where Is It?" Questions

| Question | Answer |
|----------|--------|
| Where do backend routes live? | `packages/backend/app/api/` |
| Where do backend services live? | `packages/backend/app/services/` |
| Where do backend adapters live? | `packages/backend/app/adapters/` |
| Where do frontend features live? | `packages/frontend/src/features/` |
| Where are KB articles? | `docs/knowledge-library/` |
| Where are tests? | `packages/backend/tests/`, `packages/frontend/tests/` |
| Where is the Python env? | `.python-env` (repo root, KEY=VALUE) |
| Where is port config? | `config/ports.json` |
| Where are logs? | `output/logs/` |
| Where is the gitignore? | `.gitignore` (root) |
| How do I check ports? | `scripts\check-ports.ps1` |
| How do I start services? | `scripts\start-services.ps1` |

---

## Related

- [[technical-reference]] — System architecture, API reference, service management
- [[backend-debugging-guide]] — Backend debugging patterns (port issues, ComfyUI, SSE)
- [[ai-agent-navigation]] — AI agent knowledge navigation
- `gates-commit-push` — Commit/push protocol with Co-authored-by trailer (Kilo Code skill)
- [[_schema]] — Knowledge library frontmatter schema and page types

Co-authored-by: Kilo <kilo@native-media-ai.studio>
