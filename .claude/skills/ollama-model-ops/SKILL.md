---
name: ollama-model-ops
description: >-
  Operating the local Ollama stack: which model to pick for which task, health
  checks, pre-warming the vision model to avoid MCP timeouts, VRAM management on
  the 8 GB GTX 1070 Ti, and the timeout budgets that make cold loads succeed.
  Use before any vision analysis, local inference, or when a model call times out.
---

# Ollama Model Ops

> [!warning] MCP vision tools time out on cold model loads. The inner fetch
> budget is 300s (`tools/vision/vision-common.mjs`), but a cold `minicpm-v:8b`
> load alone can take ~183s. Pre-warm the model before an MCP vision call, or
> run `node tools/vision/analyze.mjs` from the shell with a 300s+ timeout.

> [!warning] An interpreter having packages installed is not the same as it
> working. Verify by running the gate, never by inspecting imports.

## Environment

- Ollama **v0.40.18** (verified live 2026-11-24: `GET /api/version` ->
  `{"version":"0.40.18"}`). Background model upgrades were paused in 0.40.5 —
  do not try to force them; that is what wedged the stack before. 0.40.18 is
  engine-level only (llama.cpp b12651, MLX/Inkling — Apple-Silicon paths);
  this Windows `ggml`/`llamacpp` build's API surface is unchanged from
  0.40.17. Two 0.40.17
  behaviours to know:
  - **`tools` are validated against capabilities.** `/api/chat` returns
    HTTP 400 `<model> does not support tools` for a model whose `/api/show`
    `capabilities` lack `tools` (verified: `moondream` -> 400, `qwen3.5:4b`
    -> 200). Check `capabilities` before attaching tools; the backend adapter
    already does this, standalone callers must too.
  - **Tool schema keywords now reach the model.** `minimum`/`maximum`/
    `default`/`pattern`/`minLength`/... are preserved instead of dropped, so
    numeric bounds no longer need restating in the parameter description.
- GPU: GTX 1070 Ti, 8 GB (Pascal sm_61). 3 resident models ≈ 6.8 GB VRAM.
- Env (set in `.kilo/kilo.jsonc` MCP servers): `OLLAMA_CONTEXT_LENGTH=16384`,
  `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_GPU=true`, `OLLAMA_GPU_HOST=cuda`,
  `OLLAMA_GPU_LAYERS=999`, `OLLAMA_NUM_GPU=999`, `OLLAMA_KEEP_ALIVE=30m`,
  `OLLAMA_NEW_ENGINE=false`, `OLLAMA_MODELS=D:\AI\Models\Ollama\.ollama\models`.

## Model selection (measured, GPU-resident)

| Model | Size | Engine | Use | Speed |
|-------|------|--------|-----|-------|
| `gemma4:e2b-it-qat` | 4.3 GB | ggml | primary chat + vision | 49 tok/s, 30s load |
| `qwen3.5:4b` / `:9b` | — | llamacpp | coding / reasoning | 36 tok/s (4b) |
| `llama3.2:3b` | — | ggml | section-chain fallback | 17 tok/s |
| `bonsai-2:9b` | 3.2 GB | ggml | best local router + chat + vision | 97.5% routing eval |
| `bonsai-2:4b` | 1.6 GB | ggml | cheap router / section-chain slot | 87.5% routing eval |
| `moondream` | ~1.8 GB | ggml | **fast vision iterate tier** | ~1.5s warm describe |
| `nomic-embed-text:v1.5` | — | — | embeddings | — |

**Do not pull:** `ibm/granite4.2:3b` — evaluated 2026-11-29 via the
skill-routing eval (80% vs llama3.1:8b's 87.5%; under-triggers positives,
no vision, nothing references it) and removed. See
`docs/agents/local-model-inventory.md`.

**Do not pull:** `minicpm-v:8b` / `minicpm-v:latest` — deleted
2026-10-22 (D46): ~7.7 GB VRAM est. exceeds the 8 GB card's ~6.5 GB
safe budget; 183 s cold loads. Its OCR role is covered by gemma4
primary + `qwen3-vl:4b-instruct` fallback (`vision.py`).
`openbmb/minicpm-v4.6:q4_K_M` also rejected — invalid Blender API
output.

Cloud stubs (not local): `glm-5.3:cloud`, `deepseek-v4-flash:cloud`, `deepseek-v4.1:flash:cloud`.

## Vision task routing (measured 2026-11-08 on mesh-QA renders)

Pick the model for the task, not the biggest one available:

| Tier | Model | Warm latency | Use for | Do NOT use for |
|------|-------|--------------|---------|----------------|
| fast iterate | `gemma4:e2b-it-qat` (`--mode fast`/`describe`, default) | ~7 s | "did it render", gross composition, smoke checks | — |
| workhorse | `gemma4:e2b-it-qat` (default, `--mode ui`) | ~7 s | mesh/UI QA, structured findings, OCR-adjacent | — |
| vision reasoning | `bonsai-2:9b` (`--model bonsai-2:9b`) | ~20 s warm / ~90 s cold | subtle UI defect hunts, fine detail inspection; 3.2 GB fits alongside gemma4 on 8 GB card | back-to-back iteration loops |
| deep reasoning | `qwen3.5:4b` (`--model qwen3.5:4b`) | ~27 s warm / ~133 s cold | subtle defect hunts (caught thin-limb + disjointed-part issues gemma4 missed) | back-to-back iteration loops |
| opt-in only | `moondream` (`model:"moondream"` or `VISION_MODEL_FAST=moondream`) | ~1.5 s | trivial caption smoke checks | everything else — auto-routing excludes it (`AUTO_EXCLUDED_VISION_MODELS`): it loops on compound prompts and emits raw bbox coords (measured 2026-11-12/13) |

Routing mechanics: `tools/vision/analyze.mjs` `MODE_MODEL` maps modes
to models with resident-stickiness; `fast`/`describe` modes resolve to
`VISION_MODEL_FAST` env or the default workhorse — moondream is never
auto-selected (mode-map, resident-sticky, and fallback pools all filter
`AUTO_EXCLUDED_VISION_MODELS` in `tools/vision/vision-common.mjs`).
The MCP `vision_describe` tool accepts `mode:"fast"|"describe"` or an
explicit `model` param (forwarded as `--model`, and that model is warmed
instead of the primary). Override anything with `--model`/`VISION_MODEL`.

## Health check

```bash
# Ollama is up? /api/health returns 404 on v0.40.x (top-level status via backend gateway works fine)
curl -s http://127.0.0.1:11434/api/tags   # model inventory + capabilities (always works; residentVisionModels() reads this)
# Backend overall health
curl -s http://127.0.0.1:8000/api/health  # expect overall: healthy
```

## Pre-warm the vision model (avoid MCP timeout)

```bash
# Direct generate to load the model into VRAM before an MCP vision call
curl -s http://127.0.0.1:11434/api/generate -H "Content-Type: application/json" -d "{\"model\":\"gemma4:e2b-it-qat\",\"prompt\":\"warm\",\"stream\":false}"
# Or run the analyzer from the shell (300s+ timeout):
node tools/vision/analyze.mjs <image> "<prompt>" --backend ollama
```

## VRAM management

- The vision script auto-unloads other running models before loading the vision
  model (prevents OAM errors on 8 GB).
- Only 2–3 models can be resident at once. If you hit OAM, unload with
  `curl -X DELETE http://127.0.0.1:11434/api/ps` style eviction or wait for
  `OLLAMA_KEEP_ALIVE=30m` to expire.
- Windows WDDM reports `[N/A]` for compute apps in `nvidia-smi --query-compute-apps`
  on this machine — **VRAM deltas are the only reliable GPU signal**, not process lists.

## Timeout budgets (raised 2026-10-11, commit `1031891`)

Cold loads are slow on this hardware; these were raised from 120s → 300s:
- `adapters/ollama_adapter.py` — `generate()` timeout
- `api/vision.py` — OCR `_ollama_chat` timeout
- `tools/vision/vision-common.mjs` — MCP vision inner fetch

If a model call still times out, check whether the model is cold (first load)
versus wedged (Ollama process stuck). A wedge needs an Ollama restart; a cold
load just needs patience within the 300s budget.

## Thinking budgets (reasoning models)

Reasoning/thinking tokens spend from the SAME output budget as the answer.
A caller-sized budget (e.g. `max_tokens`/`num_predict` 60–700) is routinely
consumed entirely by the trace, returning HTTP 200 with empty content and
`done_reason="length"` — no error anywhere. This is the #1 local-LLM
empty-response failure (ollama/ollama#16184, #17978; fleet data: 1000-token
budgets empty, 4000 works on reasoning-heavy models).

Backend adapters handle this centrally (T-PLT-142) — do not re-add per-caller
headroom hacks:
- Thinking on + explicit budget → inflated to `max(requested*4, 1024)`
  (`BaseAdapter._thinking_budget`). Generation stops at the answer, so the
  larger ceiling costs nothing when thinking is short.
- Empty content + thinking present + `done_reason="length"` → one retry at
  double budget (floor 2048), warning-logged.
- Mechanical/format work: pass `think=False` explicitly instead of relying
  on inflation.
- Health probes: never probe reasoning models with sub-500-token budgets
  expecting content (false "down" readings); trivial ≥500, substantive ≥4000.

## See Also

- [[vision-page-analysis]] — the loop that depends on vision analysis
- [[vision-page-analysis]] — the capture + analyze commands
- [[gates-commit-push]] — commit protocol
