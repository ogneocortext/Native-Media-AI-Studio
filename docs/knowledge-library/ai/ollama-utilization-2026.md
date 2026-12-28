---
tags:
  - ai
  - hardware-8gb
aliases:
  - Ollama Utilization 2026
  - Ollama Model Routing
  - Local LLM Utilization
cssclasses:
  - ai-guide
date: 2026-09-24
type: entity
---

# 🧠 Ollama Model Utilization 2026 — Native Media AI Studio

> [!info] Purpose
> Canonical guide for getting maximum value out of the local Ollama installation
> within the Native Media AI Studio application context. Covers **current
> utilization**, **installed model inventory**, **task → model routing**,
> **VRAM-aware scheduling**, **integration points**, **gaps**, and **expansion
> recommendations** specific to this codebase and hardware baseline.
>
> **Hardware baseline:** GTX 1070 Ti (8 GB VRAM, sm_61) / Ryzen 5 5500 /
> 32 GB RAM / Windows 11. All recommendations assume this constraint unless
> marked otherwise.
>
> [!warning] Live status correction (2026-10-10)
> Seven models were pruned on 2026-10-10 (25.81 GB freed): the
> entire `qwen3-vl` family (`2b`, `4b`, `-optimized`),
> `gemma4-vision-optimized`, `ornith-1.5:9b`, `deepseek-r1:7b`,
> and `openbmb/minicpm-v4.6:q4_K_M`. The qwen3-vl family suffered
> a degenerate reasoning loop (empty `content`, Ollama #17978) —
> see [[vision-model-reliability-2026]]. Every vision mode now
> routes to `gemma4:e2b-it-qat`; `minicpm-v:8b` was later pruned
> 2026-10-22 and `qwen3-vl:4b-instruct` re-pulled 2026-11-23 is the
> `vision.py` fallback. Sections below are corrected in place.
>
> [!warning] Live status correction (2026-11-29)
> `ibm/granite4.2:3b` was removed after scoring 80% on the
> skill-routing eval (vs llama3.1:8b's 87.5%) — do-not-re-pull, see
> `docs/agents/local-model-inventory.md`. `bonsai-2:9b` (3.2 GB
> ternary, 97.5% routing eval — best local) and `bonsai-2:4b`
> (1.6 GB, 87.5%) were added; all 8 chat-capable locals are verified
> in the studio chat picker. `qwen3-vl:4b-instruct` is installed as
> the vision fallback. Sections below are corrected in place.
>
> [!warning] Live status correction (2026-09-24)
> The gap list below is a historical snapshot. `mcp_validator.py` is now used by the MCP command-discovery validation path, and the browser AI Tools path now exposes an SSE tool-call loop plus a guarded fallback for explicit single-tool requests. Re-verify live behavior before treating a gap as current.
>
> [!warning] Live status correction (2026-12-04)
> Ollama server is now **0.40.21** (released 2026-12-04, verified via `GET /api/version`). Delta from 0.40.18 (the version this doc was last verified against): `licenses` field added to `/api/show` (v0.40.21), llama.cpp bump b12973 (v0.40.21), MLX/llama-server engine bumps (v0.40.19-v0.40.20, Apple Silicon / non-Windows). **No endpoint, capability, or field change affects this Windows `ggml`/`llamacpp` build's API surface** beyond the new `licenses` field — all `think: false`, capability-gating, tool-keyword-preservation, and `/api/show` behaviour below still stands. `tools/util/probe-ollama.py` now records `licenses` from `/api/show`.



> [!tip] How to Use
>
> - **AI agents:** Read §3 (Task → Model Routing) before invoking Ollama.
> - **Developers:** Read §4 (Integration Points) to understand where Ollama
>   is wired into the backend and frontend.
> - **Operators:** Read §5 (VRAM-Aware Scheduling) to prevent OOMs.

---

## 1. Current Utilization Snapshot

### 1.1 What's Already Wired

Ollama is the **central LLM layer** for Native Media AI Studio. It is used for:

| Use Case                                 | Entry Point                                                           | Model(s)                      | Status    |
| ---------------------------------------- | --------------------------------------------------------------------- | ----------------------------- | --------- |
| Storyboard generation                    | `POST /api/storyboard/generate` → `StoryboardGeneratorHandler`        | `gemma4:e2b-it-qat` (default) | ✅ Active |
| Three.js scene generation (agent loop)   | `packages/backend/app/adapters/ollama.py` built-in tools + MCP bridge | `qwen3.5:4b` (planner; `qwen3.5:9b` pruned) | ✅ Active |
| Vision analysis (screenshots, UI audits) | `tools/vision/analyze.mjs` → model-specific routing (gemma4 for fast audits, qwen3.5 via Atomic Chat for complex reasoning) | `gemma4:e2b-it-qat` / `qwen3.5:4b` | ✅ Active |
| Audio analysis section labeling          | `POST /api/audio/analysis/:filename`                                  | `gemma4:e2b-it-qat`           | ✅ Active |
| Embeddings                               | `POST /api/embed`                                                     | `nomic-embed-text:v1.5`       | ✅ Active |
| Hardware benchmarks                      | `POST /api/hardware/benchmark` → `HardwareBenchmarkRunner`            | First available model         | ✅ Active |
| Music prompt generation                  | `POST /api/music-prompts/generate`                                    | Configurable                  | ✅ Active |

### 1.2 What Is NOT Yet Utilized

| Capability                                                   | Evidence                                                                                                       | Opportunity                                                            |
| ------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| **ollama-tools MCP server tools are not wired into backend** | `tools/mcp/ollama-tools-mcp.mjs` is an external stdio bridge; FastAPI does not import the MCP process directly | Expose a deliberate backend bridge only where an API workflow needs it |
| **Video generation via Ollama**                              | `generate_video` in MCP returns a stub message                                                                 | No text-to-video path through Ollama                                   |
| **Music prompt generator not in wizard**                     | `music_prompt_generator.py` is a standalone page, wizard step missing                                          | Users context-switch instead of flowing                                |
| **Multi-model comparison**                                   | Benchmark runner uses the first available model only                                                           | No A/B testing of models for the same task                             |
| **Streaming responses to frontend**                          | SSE is exposed through `/api/integrations/ollama/chat`; route coverage is still partial                        | Add SSE coverage to remaining generation routes                        |

---

## 2. Installed Model Inventory

### 2.1 Live Ollama Registry (as of 2026-11-29; 10 local models, ~29 GB)

Authoritative table: `docs/agents/local-model-inventory.md` (gate-checked
against `ollama list`). Summary:

| Model | Size | Role |
| ----- | ---- | ---- |
| `gemma4:e2b-it-qat` | 4.3 GB | Default chat + vision primary; tools/thinking |
| `llama3.1:8b` | 4.9 GB | Best standard chat/reasoner (87.5% routing eval) |
| `hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0` | 4.7 GB | 27B extreme-quant (87.5% routing eval; batch only) |
| `qwen3-vl:4b-instruct` | 3.3 GB | Vision fallback (`vision.py` `FALLBACK_MODEL`) + heavyweight QA |
| `qwen3.5:4b` | 3.4 GB | Pipeline workhorse: storyboard/JSON/code/planning |
| `bonsai-2:9b` | 3.2 GB | **Best local router** (97.5% eval); ternary ~9B, vision+tools+thinking |
| `llama3.2:3b` | 2.0 GB | Lightweight fallback / section-chain |
| `bonsai-2:4b` | 1.6 GB | Cheap router (87.5%); section-chain slot |
| `moondream:latest` | 1.7 GB | Fast vision smoke checks only (hallucinates detail) |
| `nomic-embed-text:v1.5` (+ `:latest` alias) | 0.27 GB | Embeddings primary |
| `embeddinggemma-2:270m` | 0.29 GB | Embeddings fallback |

Cloud stubs (not local): `glm-5.3:cloud`.

**Pruned 2026-10-22 (too big for 8 GB VRAM or cloud-only, no paid key):**

| Model                            | Size    | Reason                                               |
| -------------------------------- | ------- | ---------------------------------------------------- |
| `glm-4.7-flash:latest`           | 18 GB   | 18 GB model — far exceeds 8 GB VRAM; OOM on load     |
| `qwen3.5:9b`                     | 6.30 GB | 9B model, ~9-10 GB VRAM est. — exceeds 6.5 GB budget |
| `minicpm-v:8b`                   | 5.22 GB | 8B model, ~7.7 GB VRAM est. — exceeds 6.5 GB budget  |
| `minicpm-v:latest`               | 0 GB    | alias tag for minicpm-v:8b; deleted with it          |
| `glm-5.3:cloud`                  | 0 GB    | cloud model, no paid key — /api/show returns 402     |
| `minimax-m3.1-flash:cloud`       | 0 GB    | cloud model, no paid key — /api/show returns 402     |
| `deepseek-v4.1-flash:cloud`      | 0 GB    | cloud model, no paid key — /api/show returns 402     |
| `deepseek-v4-flash:cloud`        | 0 GB    | cloud model, no paid key — /api/show returns 402     |

**Pruned 2026-10-10** (`ollama rm`, 25.81 GB freed): `qwen3-vl:2b`
(1.93 GB), `qwen3-vl:4b` (3.34 GB), `qwen3-vl-optimized:latest`
(3.34 GB), `gemma4-vision-optimized:latest` (4.34 GB),
`ornith-1.5:9b` (6.55 GB), `deepseek-r1:7b` (4.68 GB),
`openbmb/minicpm-v4.6:q4_K_M` (1.64 GB). The qwen3-vl family
returned empty `content` via a degenerate reasoning loop
([[vision-model-reliability-2026]]); the rest were unused or
duplicate-capability. Exception: `qwen3-vl:4b-instruct` was
re-pulled 2026-11-23 for heavyweight character QA and now serves
as the `vision.py` fallback.

**Removed 2026-11-29:** `ibm/granite4.2:3b` — skill-routing eval
80.0% vs llama3.1:8b's 87.5%; under-triggers positives, nothing
references it. Do-not-re-pull: `docs/agents/local-model-inventory.md`.

### 2.2 VRAM Budget on 8 GB Card

Conservative estimate with KV cache + overhead:

| Model Class    | Estimated VRAM | Safe? | Recommendation                                 |
| -------------- | -------------- | ----- | ---------------------------------------------- |
| 2B–3B          | 2.5–3.5 GB     | ✅    | Daily driver for simple tasks                  |
| 4B             | 4.5–5.5 GB     | ✅    | Good for most tasks with headroom              |
| 4B VL (vision) | 5.0–6.0 GB     | ✅    | Vision + tool calling                          |
| 7B             | 6.5–7.5 GB     | ⚠️    | Only one at a time; no concurrent GPU workload |
| 9B             | 8.5–10 GB      | ❌    | OOM unless CPU offload + swap                  |

**Rule of thumb:** Keep total VRAM allocation under 6.5 GB to leave headroom for
KV cache growth, ComfyUI/FFmpeg, and CUDA overhead.

---

## 3. Task → Model Routing

### 3.1 Routing Philosophy

The app follows **resident-model stickiness**: a cold load costs 30–100 s, so
we prefer the already-resident model unless the task explicitly requires
capabilities the resident lacks.

**Priority order:**

1. Explicit `--model` flag or config override
2. Task-mapped model if it is resident
3. Resident vision-capable model (for vision tasks)
4. Default model (`gemma4:e2b-it-qat`)

### 3.2 Task → Model Map

| Task                                             | Primary Model           | Fallback            | Why                                         |
| ------------------------------------------------ | ----------------------- | ------------------- | ------------------------------------------- |
| **Vision analysis (UI, responsive, regression)** | `gemma4:e2b-it-qat`     | `qwen3-vl:4b-instruct` | Primary + `vision.py` fallback (`minicpm-v:8b` pruned 2026-10-22) |
| **OCR / table / chart**                          | `gemma4:e2b-it-qat`     | `qwen3-vl:4b-instruct` | Gemma detailed; qwen3-vl fallback since 2026-11-23 |
| **Compare / multicomp images**                   | `gemma4:e2b-it-qat`     | `qwen3-vl:4b-instruct` | Handles multi-image sets at num_ctx 8192     |
| **Storyboard generation**                        | `qwen3.5:4b`            | `llama3.2:3b`       | `qwen3.5:9b` pruned 2026-10-22; 4b is the JSON workhorse |
| **Three.js scene planning**                      | `qwen3.5:4b`            | `llama3.2:3b`       | Strong tool calling + reasoning             |
| **Blender script planning**                      | `qwen3.5:4b`            | `llama3.2:3b`        | Same as above                               |
| **Code generation / backend tasks**              | `qwen3.5:4b`            | `llama3.2:3b`       | 4b best balance; 3b for quick edits         |
| **Reasoning / complex analysis**                 | `qwen3.5:4b`            | `qwen3.5:4b`        | `qwen3.5:9b` + deepseek-r1:7b both pruned   |
| **Music prompt generation**                      | `qwen3.5:4b`            | `gemma4:e2b-it-qat` | Fast multi-platform prompt generation       |
| **Embedding / semantic search**                  | `nomic-embed-text:v1.5` | —                   | Always resident; lightweight                |
| **Audio analysis (text tasks)**                  | `gemma4:e2b-it-qat`     | `qwen3.5:4b`        | Default; 4b if VRAM needed elsewhere        |
| **System health / quick status**                 | `llama3.2:3b`           | `bonsai-2:4b`       | Lightest capable models (`granite4.2:3b` removed 2026-11-29) |
| **Simple text completion / chat**                | `bonsai-2:4b`           | `llama3.2:3b`       | 87.5% routing eval; cheap direct output |

### 3.3 Vision Mode Routing (Implemented in `tools/vision/analyze.mjs`)

Vision analysis uses two backends and two prompt families, selected per mode:

| Mode          | Backend     | Model                            | Prompt Family   | Temperature | num_ctx | Max Dim | Notes                       |
| ------------- | ----------- | -------------------------------- | --------------- | ----------- | ------- | ------- | --------------------------- |
| `ui`          | Ollama      | `gemma4:e2b-it-qat`              | gemma4-ui       | 0.3         | 8192    | 1568    | Detailed UI audits; JSON output |
| `responsive`  | Ollama      | `gemma4:e2b-it-qat`              | gemma4-ui       | 0.3         | 8192    | 1568    | Layout issues; JSON output  |
| `ocr`         | Ollama      | `gemma4:e2b-it-qat`              | gemma4-ui       | 0           | 8192    | 1568    | Deterministic transcription |
| `table`       | Ollama      | `gemma4:e2b-it-qat`              | gemma4-ui       | 0           | 8192    | 1568    | Deterministic extraction    |
| `chart`       | Ollama      | `gemma4:e2b-it-qat`              | gemma4-ui       | 0           | 8192    | 1568    | Deterministic extraction    |
| `regression`  | Atomic Chat | `unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M` | qwen35-ui   | 0.3         | 8192    | 1280    | Code vs render diff; hybrid thinking |
| `compare`     | Atomic Chat | `unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M` | qwen35-ui   | 0.3         | 8192    | 1280    | Multi-image diff; hybrid thinking |
| `multicomp`   | Atomic Chat | `unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M` | qwen35-ui   | 0.3         | 8192    | 1280    | Multi-image sets; hybrid thinking |
| `music-video` | Atomic Chat | `unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M` | qwen35-ui   | 0.3         | 8192    | 1280    | Frame analysis; hybrid thinking |
| `depth`       | Atomic Chat | `unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M` | qwen35-ui   | 0.3         | 8192    | 1280    | Spatial depth; hybrid thinking |
| `consistency` | Atomic Chat | `unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M` | qwen35-ui   | 0.3         | 8192    | 1280    | Design system audit; hybrid thinking |

**Prompt families** live in `tools/vision/prompts/`:
- `gemma4-ui.mjs` — native JSON output (`format: "json"`), control tokens, four-layer structure
- `qwen35-ui.mjs` — hybrid-thinking reasoning (`enable_thinking`), structured text output

**Backends:**
- `ollama` — `http://localhost:11434` (direct Ollama API)
- `atomic` — `http://localhost:1337` (Atomic Chat wrapper around Ollama)

> **2026-10-10 correction:** `compare`/`multicomp` previously routed
> to `qwen3-vl:2b`. That family is pruned (degenerate reasoning
> loop, empty `content` — [[vision-model-reliability-2026]]); all
> modes now route through the model-specific router.
>
> **2026-10-24 addition:** Atomic Chat (port 1337) added as a backend for
> qwen3.5 hybrid-thinking analysis on complex modes (compare, regression,
> music-video, depth, consistency). Falls back to direct Ollama when
> Atomic Chat is unavailable.

### 3.4 VRAM-Aware Fallback Ladder

When the primary model is too large for concurrent workloads:

```
Primary (9B/7B) → CPU offload → 4B fallback → 3B fallback → mock
```

**Implementation:**

- Backend `ollama.py` `chat()` clamps `num_ctx` to 8192 for the 8 GB workstation; callers may request more, but the adapter applies the safety ceiling.
- `generate_with_fallback()` in `base.py` raises on service unavailability (no silent mock)
- `vram_manager.py` offloads Ollama during GPU-heavy jobs (ComfyUI, 3D)

### 3.5 Cold-Start Reliability Rule (owner finding, 2026-10-24; updated 2026-11-29)

Measured on this machine: the 4B class (`qwen3.5:4b`) is the most
reliable local model in agent pipelines — not on output quality, but
because its cold load fits inside a caller's patience. The 9B's cold
load (6.6 GB off SATA into 8 GB VRAM) runs long enough that cloud
models calling it through the vision scripts time out and record it
as broken. **In an agent pipeline, reliability is end-to-end latency
including the load, not benchmark quality.**

> [!note] 2026-11-29 update
> `qwen3.5:9b` (the fp16 9B this rule was measured on) was pruned
> 2026-10-22. The current heavy locals are `bonsai-2:9b` (3.2 GB
> ternary — loads far faster than the old fp16 9B but still pays a
> cold-load cost) and `Bonsai-27B-GGUF:Q1_0` (~7.6 GB resident at 8K
> ctx — strictly warm-only/batch). Apply the same rule to them:
> synchronous callers get the 4B class or smaller; the big models
> are warm-only, batch, or pre-warmed with `keep_alive`.

The rule:

1. **Anything a cloud agent waits on synchronously** (vision-script
   calls, agent tool calls) defaults to the 4B class or smaller —
   models that are resident or load in seconds.
2. **The 9B is warm-only or batch.** Use it when it is already
   resident, or when no caller blocks on the response (offline
   passes, queued jobs). The §3.2 rows naming `qwen3.5:9b` as
   primary stand for those lanes; for a synchronous external caller,
   the listed 4B fallback becomes the primary.
3. **If the 9B must serve a synchronous caller**, pay the load once,
   up front: fire a throwaway pre-warm request at pipeline start
   and pin the model with `keep_alive` on its calls, so no timed
   request ever eats the cold load.


---

## 4. Integration Points in the Codebase

### 4.1 Backend Adapter (`packages/backend/app/adapters/ollama.py`)

The `OllamaAdapter` is the **single entry point** for all backend Ollama calls:

| Method                                | Purpose                                             | Notes                                                 |
| ------------------------------------- | --------------------------------------------------- | ----------------------------------------------------- |
| `chat()`                              | Multi-turn with tools, streaming, structured output | VRAM-aware `num_ctx` clamp; `think` mode              |
| `generate()`                          | Single-turn text generation                         | Legacy path; no tools                                 |
| `generate_storyboard()`               | Structured JSON storyboard                          | Uses `format=json` + `think=false`                    |
| `health_check()`                      | Refresh model cache                                 | Called automatically on `/api/tags`                   |
| `list_models()`                       | Available models                                    | Cached in `_available_models`                         |
| `execute_tool_call()`                 | Built-in scene/system tools                         | Native tool calls plus guarded explicit-tool fallback |
| `get_tool_definitions()`              | JSON Schema for tools                               | OpenAI-compatible format                              |
| `set_activity()` / `clear_activity()` | VRAM coordination                                   | Used by `vram_manager.py`                             |

**Built-in tools exposed to agents:**

- Three.js scene: `scene_add_object`, `scene_add_light`, `scene_set_camera`,
  `scene_set_particles`, `scene_add_keyframe`, `scene_clear`,
  `scene_get_state`, `scene_set_bloom`, `scene_set_duration`
- Storyboard: `scene_add_storyboard_element`, `scene_set_camera_for_shot`,
  `scene_add_text`, `scene_add_environment`, `scene_link_to_storyboard`
- System: `get_project_structure`, `search_docs`, `get_system_health`,
  `list_jobs`, `get_job_status`, `generate_visualization`

### 4.2 MCP Bridge (`tools/mcp/ollama-tools-mcp.mjs`)

Exposes 19 MCP tools to agents (10 core + 9 `remix_*`; count corrected
2026-11-05):

| MCP Tool                  | Ollama Usage                  | Backend Call                     |
| ------------------------- | ----------------------------- | -------------------------------- |
| `analyze_image`           | `/api/chat` with vision model | Direct Ollama call               |
| `analyze_audio`           | —                             | `GET /api/audio/analysis/:file`  |
| `generate_image`          | —                             | `POST /comfyui/prompt`           |
| `generate_video`          | —                             | Stub (returns instructions)      |
| `list_audio_library`      | —                             | `GET /api/audio/files`           |
| `create_music_video_plan` | —                             | `GET /api/audio/analysis/:file`  |
| `suggest_3d_prompt`       | —                             | Template expansion (no LLM)      |
| `generate_3d_concept`     | —                             | Calls `generate_image`           |
| `plan_blender_script`     | `qwen3.5:4b` via `/api/chat`  | Direct Ollama call               |
| `update_mcp_context`      | —                             | Writes `output/mcp-context.json` |
| `remix_*` (9 tools)       | —                             | Remix build/preview/enhance jobs |

**Resolved gap (2026-11-05):** `analyze_image` no longer hardcodes
`qwen3-vl:4b` — it resolves via `resolveVisionModel()` (gemma4 default),
and `plan_blender_script` defaults to `qwen3.5:4b` (`qwen3.5:9b` pruned).

### 4.3 Vision Script (`tools/vision/analyze.mjs`)

Sophisticated task → model router with resident-model stickiness, two backends
(Ollama port 11434, Atomic Chat port 1337), and two prompt families:

```javascript
const MODEL_PROFILES = {
  "gemma4:e2b-it-qat": {
    temp: 0.3, tempExtract: 0, numCtx: 8192, maxDim: 1568,
    note: "detailed audits", jsonOutput: true, controlTokens: true,
  },
  "unsloth/Qwen3_5-4B-GGUF-Qwen3_5-4B-Q4_K_M": {
    temp: 0.3, tempExtract: 0, numCtx: 8192, maxDim: 1280,
    note: "resident fallback, reasoning model", jsonOutput: false, thinking: true,
  },
};
```

Prompt families live in `tools/vision/prompts/`:
- `gemma4-ui.mjs` — four-layer structure (Locate/Task/Steps/Output), native JSON
- `qwen35-ui.mjs` — think-then-act, named heuristics, structured text

**Key behaviors:**
- Text-extraction modes force `temperature: 0`
- All modes append `GROUNDING_SUFFIX` to prompts
- Images are resized to `maxDim` before sending
- `keep_alive: 10m` prevents cold loads
- Resident model stickiness: if a vision model is already loaded, reuse it
- A degenerate attempt (empty `content`, answer recovered from `thinking`)
  skips the same-model retry and falls back — the qwen3-vl reasoning-loop
  guard ([[vision-model-reliability-2026]])
- Qwen3.5 thinking mode: `enable_thinking: true` + `thinking_budget: 2048`;
  JSON output disabled while thinking is on (Ollama constraint)

### 4.4 Core HTTP Helpers (`packages/backend/app/core/ollama_client.py`)

Shared `aiohttp` session for stateless routes:

| Function             | Endpoint             | Purpose                |
| -------------------- | -------------------- | ---------------------- |
| `list_models()`      | `GET /api/tags`      | Model catalog          |
| `embed_text()`       | `POST /api/embed`    | Single-text embedding  |
| `chat_content()`     | `POST /api/chat`     | Non-streaming chat     |
| `generate_content()` | `POST /api/generate` | Non-streaming generate |

### 4.5 Queue Processor (`packages/backend/app/queue/processor.py`)

Registers `STORYBOARD_GENERATION` handler that calls `OllamaAdapter` via
`StoryboardGeneratorHandler`. Serial processing ensures only one Ollama job
runs at a time, preventing VRAM contention.

### 4.6 VRAM Manager (`packages/backend/app/services/vram_manager.py`)

Coordinates with Ollama via `adapter.set_activity()` / `clear_activity()` to:

- Track which model is resident
- Offload Ollama before GPU-heavy jobs (ComfyUI, 3D generation)
- Reload after GPU job completes

### 4.7 Hardware Benchmark (`packages/backend/app/services/hardware_benchmark.py`)

Runs repeatable Ollama benchmarks:

- Uses `num_ctx=4096` and `num_predict=900` (from `hardware-profile.json`)
- Disables thinking (`think=False`) for consistent timing
- Persists results to SQLite
- Enforces `max_concurrent_benchmarks=1` via semaphore

---

## 5. VRAM-Aware Scheduling Patterns

### 5.1 The 8 GB Reality

On a GTX 1070 Ti with 8 GB VRAM, the safe operating envelope is:

| Workload                         | VRAM Budget | Notes                       |
| -------------------------------- | ----------- | --------------------------- |
| Ollama resident model (4B class) | 4.5–5.5 GB  | Includes KV cache           |
| Ollama resident model (7B class) | 6.5–7.5 GB  | No concurrent GPU workload  |
| ComfyUI SD 1.5                   | 3.5–4.5 GB  | Depends on resolution/steps |
| Three.js / WebGL                 | 0.5–1.5 GB  | Browser-side; not CUDA      |
| FFmpeg NVENC                     | 0.2–0.5 GB  | Hardware encode             |
| CUDA overhead                    | 0.3–0.5 GB  | Driver, blas, cublas        |

**Safe concurrent pairings:**

- 4B Ollama + ComfyUI SD 1.5 @ 768×768 ✅
- 4B Ollama + Three.js ✅
- 7B Ollama alone ✅ (no ComfyUI simultaneously)
- 9B Ollama → **never** (OOM guaranteed under load)

### 5.2 Scheduling Rules

1. **One Ollama model resident at a time** — multiple models churn VRAM
   (unload + cold load = 30–100 s penalty).
2. **Offload before GPU jobs** — `vram_manager.py` calls `ollama_adapter`
   activity methods to free VRAM before ComfyUI/3D starts.
3. **Cap `num_ctx` at 16384** — 32K context on 9B models needs ~6 GB KV cache
   alone; clamp to 16K when free VRAM < 6 GB.
4. **Use `keep_alive` for sticky models** — `keep_alive: 10m` prevents cold
   loads between sequential calls.
5. **Disable thinking for structured output** — `think: false` on `gemma4`
   prevents silent constraint drops when using `format: json`.

### 5.3 Implementation: Context Capping in `OllamaAdapter.chat()`

```python
if "num_ctx" in options:
    requested = int(options["num_ctx"])
    if requested > 32768:
        options["num_ctx"] = 32768
    elif requested > 16384:
        logger.warning("num_ctx %d capped to 16384 for 8GB VRAM", requested)
        options["num_ctx"] = 16384
```

### 5.4 Ollama Runtime Tuning for 8 GB Pascal (new 2026-12-14)

Four levers from current research, applied in order. Each one frees
VRAM the next one needs. All are environment variables read by the
Ollama server at startup; set them before `ollama serve`.

| Lever | Env var | Value | Effect | Why first |
|-------|---------|-------|--------|-----------|
| **Pin model warm** | `OLLAMA_KEEP_ALIVE` | `-1` (or `5m` if sharing GPU) | Prevents cold-load latency on user requests. Cold-loading a 4B model takes 30–100 s. | Removes latency cliff |
| **Flash Attention** | `OLLAMA_FLASH_ATTENTION` | `1` | ~10–15% attention speedup at negligible quality cost; prerequisite for KV cache quantization | Prerequisite for lever 3 |
| **KV cache quantization** | `OLLAMA_KV_CACHE_TYPE` | `q8_0` | Roughly halves KV cache footprint; on 8 GB this is often the difference between all-layers-GPU and one layer on CPU | Creates headroom for lever 4 |
| **Full GPU offload** | Request `num_gpu: 999` | `999` | Forces all layers onto GPU; removes per-token CPU hop (the throughput ceiling) | Final unlock |

**Context-size trade-off:** The all-layers-GPU layout holds only up to
~4096 tokens on an 8 GB card. Beyond that, the KV cache expands past
the near-zero free margin and a layer spills to CPU. Design callers to
know which regime they're in (short prompts = fast path; long context
= one-time reload, slower).

**Ollama server version:** Verified `0.40.21` (2026-12-04). No endpoint
or capability change affects this Windows `ggml`/`llamacpp` build beyond
the new `licenses` field in `/api/show`.

**Num parallel:** `OLLAMA_NUM_PARALLEL=1` for single-user interactive
work; parallelism multiplies effective context allocation and can
consume the headroom that made a model stable.

---

## 6. Utilization Gaps & Opportunities

### 6.1 Gap (FIXED 2026-10-10): MCP Bridge Model Routing Was Hardcoded

**Was:** `tools/mcp/ollama-tools-mcp.mjs` hardcoded
`model: args.model || "qwen3-vl:4b"` regardless of task mode or
resident model, while the sophisticated router in
`tools/vision/analyze.mjs` was not reused.

**Fixed:** the default is now `gemma4:e2b-it-qat` (the qwen3-vl
family is pruned — [[vision-model-reliability-2026]]), and the
tool description no longer advertises deleted models. Full routing
reuse (importing `MODEL_PROFILES` / `residentVisionModels()` into
the bridge) remains the cleaner long-term shape if the bridge ever
gains mode awareness.

### 6.2 Gap: Backend Has No MCP Tool Registry Consumer

**Current:** `mcp_validator.py` defines 38 JSON Schema validators but is never
imported. The backend adapter exposes **22** built-in tool definitions in
`adapters/ollama_tools.py` (a mixin `ollama.py` imports — count corrected
2026-11-05), but no schema validation is enforced at runtime.

**Fix:** Wire `mcp_validator.py` into:

- `ollama-tools-mcp.mjs` `tools/call` handler
- `OllamaAdapter.execute_tool_call()`
- Backend API routes that accept tool definitions

### 6.3 Gap: Video Generation Stub

**Current:** `generate_video` MCP tool returns a markdown instruction string.
No actual text-to-video path through Ollama exists.

**Opportunity:** Ollama does not generate video natively. The gap is best filled
by:

1. ComfyUI Wan/LTX workflow (already exists)
2. Or a future Ollama plugin if released

### 6.4 Gap: Music Prompt Generator Isolated from Wizard

**Current:** `music_prompt_generator.py` (833 lines, 4 platforms) runs as a
standalone page at `/music-prompts`. The 5-step wizard (`/music-video-wizard`)
has no prompt-generation step.

**Impact:** Users manually context-switch. The wizard's "Style" step has a
textarea but no "Generate with AI" button.

**Fix:** Add a prompt-generation step to the wizard that calls
`music_prompt_generator.py` with the track's genre, mood, and analysis data.

### 6.5 Gap: No Multi-Model A/B Testing

**Current:** `HardwareBenchmarkRunner` runs one model per benchmark. No
comparison of `qwen3.5:9b` vs `qwen3.5:4b` for the same storyboard prompt.

**Opportunity:** Add a `model_candidates` field to `BenchmarkRequest` that runs
the same prompt against N models and returns a ranked comparison.

---

## 7. Best Practices for This App Context

### 7.1 Prompt Engineering

- **Use `/api/chat`, not `/api/generate`** — `/api/generate` does not support
  tools, system prompts reliably, or multimodal input.
- **Always include `think: false` for structured output** — prevents silent
  constraint drops on `gemma4` when using `format: json`.
- **Keep schemas FLAT** — deeply nested JSON degrades output quality for 4B–9B
  models (arXiv 2609.23742).
- **Temperature 0 for extraction** — OCR, table, chart modes need deterministic
  output, not creative variation.
- **Temperature 0.2–0.3 for generation** — storyboards, scene planning benefit
  from slight variation without losing coherence.
- **One negative example > paragraph of rules** — for small models (3B–4B),
  "do not do X" is more effective than "always do Y".

### 7.2 Tool Calling

- **Narrow the tool list per call** — send only the 5–10 tools relevant to the
  current step, not all 38. (Unity planner already does this: 14 commands.)
- **Flat arguments** — deeply nested tool arguments cause parser failures on
  `gemma4` and `qwen3`.
- **Enable thinking for tool parsing** — `think: true` or `think: "medium"`
  improves tool-call accuracy on small models.
- **Validate semantically after generation** — constrained decoding guarantees
  _valid_ JSON, not _correct_ values. Always parse and check required fields.

### 7.3 Vision

- **Match model to task** — gemma4 for fast element audits (native JSON output); qwen3.5 via Atomic Chat for complex reasoning (hybrid thinking, structured text)
- **Resize before sending** — screenshots > 1280 px waste tokens and may exceed context. Use `sharp` or equivalent to fit within `maxDim`.
- **Use mode-specific prompts** — `ui` mode asks for "list elements + issues"; `ocr` mode asks for verbatim transcription. Don't use generic "describe this".
- **Append grounding suffix** — the 4-line `GROUNDING_SUFFIX` in `analyze.mjs` converts silent hallucinations into routable uncertainty.
- **Enumerate before counting** — "count each item, then state the total" prevents confident wrong counts.
- **Backend selection** — `ollama` (port 11434) for gemma4 fast audits; `atomic` (port 1337) for qwen3.5 complex reasoning and for **Nemotron 3.5 Bolt E4B** ([[nemotron-3-5-bolt-e4b-2026]]:see-also), Atomic Chat's only loaded model — a 4 GB-class conversational agent strong at multi-turn tool use, instruction following, and structured output. Falls back to Ollama when Atomic Chat is unavailable.
- **Qwen3.5 thinking** — `enable_thinking: true` with `thinking_budget: 2048`; JSON output is NOT supported when thinking is enabled (Ollama constraint). Use structured text output instead.

### 7.4 Performance

- **`keep_alive: 10m` on resident models** — prevents 30–100 s cold loads.
- **`num_predict` cap at 4096** — short answers stop at EOS; 4096 costs nothing
  extra and avoids truncated generations.
- **Retry same model on `done_reason == "length"` only** — model swaps churn
  VRAM (unload + cold load = 30–100 s).
- **Stream for UX** — use `stream: true` for long generations; accumulate
  `thinking`, `content`, and `tool_calls` separately.
- **Batch embeddings** — use `/api/embed` with an array of inputs when possible
  (Ollama 0.33+ supports batching).

---

## 8. Recommended Expansion

### 8.1 Immediate (P0)

| Action                                                  | Why                                                                             | Effort |
| ------------------------------------------------------- | ------------------------------------------------------------------------------- | ------ |
| ~~Convert `qwen3.5:9b` to GGUF Q4_K_M~~ | **Obsolete** — `qwen3.5:9b` was pruned 2026-10-22 (D46); `qwen3.5:4b` is already the workhorse | — |
| Wire `mcp_validator.py` into MCP bridges                | Agents still invent invalid commands                                            | 2–4h   |
| Add prompt-generation step to wizard                    | Music prompt generator is an island                                             | 2h     |

### 8.2 Short-term (P1)

| Action                                                    | Why                                                           | Effort |
| --------------------------------------------------------- | ------------------------------------------------------------- | ------ |
| Share vision routing between MCP bridge and `analyze.mjs` | Bridge defaults to `gemma4:e2b-it-qat` but does not reuse the resident-stickiness logic | 2h     |
| Expose streaming SSE for Ollama chat endpoints            | Long generations block HTTP; streaming improves UX            | 4–6h   |
| Add multi-model benchmark comparison                      | No A/B testing for storyboard/scene quality                   | 4h     |
| Wire `generate_video` MCP tool to ComfyUI                 | Stub returns instructions, not a job                          | 2h     |

### 8.3 Medium-term (P2)

| Action                                                  | Why                                              | Effort |
| ------------------------------------------------------- | ------------------------------------------------ | ------ |
| Add `ollama-model` selector to frontend settings        | Currently hardcoded in `config/settings.json`    | 4h     |
| Build benchmark dashboard                               | Benchmark data stored but never aggregated in UI | 4–8h   |
| ~~Evaluate `minicpm-v:8b` for tool calling~~ | **Obsolete** — `minicpm-v:8b` pruned 2026-10-22; gemma4 is vision primary, `qwen3-vl:4b-instruct` fallback | — |
| ~~Test `qwen3.5:9b` GGUF Q4_K_M conversion~~ | **Obsolete** — model pruned 2026-10-22 | — |

---

## 9. Cross-References

- [[ollama-prompting-2026]] — Vision prompts, structured output, latency policy
- [[vision-model-reliability-2026]] — qwen3-vl reasoning loop, gemma4 primary, 2026-10-10 pruning
- [[ollama-benchmarks]] — Three.js scene generation benchmark
- [[integration-ollama]] — API endpoints, tool calling, agent loop patterns
- [[hardware-verified-models]] — 8GB VRAM model matrix, AnimateDiff LoRAs
- [[pascal-gpu-optimization-2026]] — GTX 1070 Ti constraints
- [[mcp-contracts-2026]] — 38-tool schema registry (not yet enforced)
- [[app-research-gaps-2026]] — Research priorities including model sweep
- [[feature-utilization-audit-2026]] — Dead code and orphaned capabilities

---

## 10. Quick Reference Card

### One-liner for Common Tasks

```bash
# List installed models
ollama list

# Pull a new model
ollama pull qwen3.5:4b

# Run with structured JSON output
ollama chat gemma4:e2b-it-qat --format json

# Run with thinking
ollama chat bonsai-2:9b --think high

# Check VRAM usage
nvidia-smi

# Check resident models
ollama ps
```

### Backend Code Patterns

```python
# Chat with VRAM-safe defaults
response = await adapter.chat(
    messages=[{"role": "user", "content": prompt}],
    model="qwen3.5:4b",
    think=False,
    num_ctx=8192,
    keep_alive="10m",
)

# Structured output (Ollama 0.33+)
response = await adapter.chat(
    messages=messages,
    model="gemma4:e2b-it-qat",
    format="json",
    think=False,
)

# Tool calling
response = await adapter.chat(
    messages=messages,
    model="qwen3.5:4b",
    tools=tool_definitions,
    think="medium",
)
```

### Frontend Code Patterns

```typescript
// Vision analysis (reuse analyze.mjs routing)
const model = await resolveModel({ mode: "ui" }, forcedModel);
const response = await fetch(`${OLLAMA_URL}/api/chat`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    model,
    messages: [{ role: "user", content: prompt, images: [imageData] }],
    stream: false,
    keep_alive: "10m",
    think: false,
  }),
});
```

---

_Last updated: 2026-12-04 (Ollama 0.40.21 — `licenses` field added to `/api/show`; llama.cpp b12973; no API surface change on this Windows ggml/llamacpp build beyond the new `licenses` field. Prior: 0.40.18 engine-level only, llama.cpp b12651, MLX runner helpers, Inkling 2 decode)_
