---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
  - ai
  - ollama
aliases:
  - Bonsai 2 model family
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> Single source of truth for PrismML's bonsai-2 model family on this workstation (GTX 1070 Ti / 8 GB VRAM / Pascal sm_61), dated November 2026. Consolidates facts scattered across `docs/agents/local-model-inventory.md`, `docs/architecture/decision-log.md` (D89), `docs/knowledge-library/performance/hardware-verified-models.md`, `docs/knowledge-library/ai/ollama-utilization-2026.md`, `docs/knowledge-library/platform/integration-ollama.md`, `docs/knowledge-library/research/ollama-benchmarks.md`, `docs/knowledge-library/ai/ollama-prompting-2026.md`, `docs/knowledge-library/ai/ollama-thinking-structured-outputs.md`, `docs/knowledge-library/ai/vision-model-reliability-2026.md`, `docs/knowledge-library/technical/kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026.md`, `packages/backend/app/api/integrations_config.py`, and `packages/backend/app/api/audio_analysis.py`. If a fact here conflicts with a source doc, this document wins and the source doc should be corrected.

---

# Bonsai 2 — model family overview

**bonsai-2** is PrismML's family of ternary rebuilds of Qwen3.5, released ~October 2026. Weights are quantized to −1/0/+1 in a rotated basis — not a standard bitsandbytes/Unsloth quantization. The format runs on Ollama ≥0.40.6 (0.40.16–0.40.18 verified on this machine) or PrismML's llama.cpp fork; stock llama.cpp builds reject the PQ2_0/PTQ1_0 files or return gibberish on Q2_0. **bonsai-2 is inference-only — do not plan QLoRA/Unsloth fine-tuning on it.**

| Model | Size | Role | VRAM budget | Context | Status |
|-------|------|------|-------------|---------|--------|
| `bonsai-2:9b` | 3.2 GB | Best local router / reasoner | ~4 GB | 256K | ✅ Installed, verified 2026-11-29; live vision test 2026-12-15 (3/3 on PNG, WebP, JPG) |
| `bonsai-2:4b` | 1.6 GB | Cheap router / section-chain slot | ~2.2 GB | 256K | ✅ Installed, verified 2026-11-29; live vision test 2026-12-15 (3/3 on PNG, WebP, JPG) |
| `hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0` | 4.7 GB download (~7.6 GB resident) | 27B extreme-quant GGUF, batch/offline only | ~8 GB | 8192 | ✅ Installed, verified 2026-11-12 |

**Key hardware constraint:** gemma4 (~6 GB) + qwen3.5 (~4.8 GB) = ~10.8 GB — they cannot share the 8 GB card simultaneously. bonsai-2:9b at 3.2 GB is the sweet spot: 9B-class quality in a 3.2 GB footprint that leaves ~3 GB headroom for KV cache and activations.

## Routing evals — measured 2026-11-29

Skill-routing eval (`tools/evals/run-skill-routing-evals.py`, 40 cases):

| Model | Score | Size | Notes |
|-------|-------|------|-------|
| `bonsai-2:9b` | **97.5%** | 3.2 GB | **New best local**, ahead of llama3.1:8b and Bonsai-27B |
| `bonsai-2:4b` | **87.5%** | 1.6 GB | Ties llama3.1:8b at a third of the size |
| `llama3.1:8b` | 87.5% | 4.9 GB | Best standard quants |
| `llama3.2:3b` | 65% | 2.0 GB | Pipeline fallback only, never a router |
| `Bonsai-27B Q1_0` | 87.5% | ~7.6 GB resident | Batch/offline only, nothing else shares the card |

## Architecture & capabilities

| Feature | bonsai-2:9b | bonsai-2:4b | Bonsai-27B Q1_0 |
|---------|-------------|-------------|-----------------|
| Architecture | Prism ML ternary, arch qwen35 | Prism ML ternary, arch qwen35 | Qwen 3.6 27B at Q1_0 GGUF |
| Chat | ✅ | ✅ | ✅ |
| Vision | ✅ | ✅ | ✅ |
| Tools | Advertised by Ollama, loop unverified — treat as best-effort | Advertised by Ollama, loop unverified — treat as best-effort | Advertised, verified for chat only |
| Thinking | ✅ | ✅ | ✅ |
| Verified features | chat, vision (live tested 2026-12-15: 3/3 on PNG, WebP, JPG via `test_ollama_vision_live.py`) | chat, vision (live tested 2026-12-15: 3/3 on PNG, WebP, JPG via `test_ollama_vision_live.py`) | chat |
| PONG smoke test | ✅ | ✅ | ✅ |

**Thinking mode:** bonsai-2 is thinking-capable (same qwen3.5 architecture family). For code generation and structured output, use `/api/chat` with `think: false` — see `docs/knowledge-library/ai/ollama-thinking-structured-outputs.md`. Do not use `/api/generate` with `think: false` for Qwen3.5-family models; it does not reliably emit JSON.

## Model-specific usage guidance

### bonsai-2:9b — best local router/reasoner

- **Primary role:** Skill routing, chat, reasoning, vision (opt-in second vision option — never auto-routed). Live vision test 2026-12-15: 3/3 on PNG, WebP, and JPG via `test_ollama_vision_live.py`.
- **VRAM:** ~4 GB budget, leaves ~3 GB headroom on 8 GB card
- **Cold load:** 3.2 GB off SATA — loads far faster than the old fp16 9B but still pays a cold-load cost (tens of seconds)
- **Usage rule:** synchronous callers (vision-script calls, agent tool calls) default to the 4B class or smaller. The 9B is warm-only or batch — use when already resident, or pre-warm at pipeline start and pin with `keep_alive`.
- **Critical:** JSON-critical paths (storyboard, music prompts, sub-agent) stay on `qwen3.5:4b`/`gemma4` until bonsai-2 proves itself on structured output. Ternary degradation concentrates in long multi-step reasoning per independent reviews.

### bonsai-2:4b — cheap router / section-chain

- **Primary role:** Audio section-labeling chain (`audio_analysis.py::_section_models`, ahead of `qwen3.5:4b`, inside the 12 s per-model budget), cheap chat fallback, vision (live test 2026-12-15: 3/3 on PNG, WebP, JPG).
- **VRAM:** ~2.2 GB budget, very comfortable on 8 GB card
- **Known issue:** Over-triggers on negative prompts — do not use for gate/decision logic where false positives matter
- **Usage rule:** Fits alongside ComfyUI (~5.3 GB measured) if ComfyUI is offloaded first

### Bonsai-27B-GGUF:Q1_0 — extreme-quant 27B, offline only

- **VRAM:** ~7.6 GB resident at 8K context — nothing else shares the card while loaded
- **Usage:** Batch/offline reasoning only (e.g., verification passes where arithmetic is being checked). Speed (~23 tok/s) and thinking tax suit offline use, not interactive.
- **Thinking tax:** 1,100–3,300 eval tokens of reasoning per short answer with thinking on (~1–2.5 min wall). With `"think": false`, same test set ran 2.1 s / 26.0 s / 3.5 s wall at unchanged ~23–24 tok/s with zero correctness cost. **`think: false` is the default for Q&A/document work; reserve thinking-on for hard multi-step problems.**
- **Important:** Do not confuse with bonsai-2 ternary. Bonsai 27B's PQ2_0/PTQ1_0 files require PrismML's llama.cpp fork or xOllama; stock builds reject them.

## KV cache guidance (8 GB Pascal)

KV cache grows linearly with context. Recommended defaults (q8_0 quantization halves cache size with minimal quality loss):

| Model | Context | KV precision | Expected KV cache | Total VRAM | Verdict |
|-------|---------|-------------|-------------------|------------|---------|
| bonsai-2:9b | 32K | q8_0 | ~512 MB | ~3.8 GB | ✅ Comfortable |
| bonsai-2:4b | 65K | q8_0 | ~1 GB | ~2.7 GB | ✅ Very comfortable |
| Bonsai-27B Q1_0 | 2K–4K | q8_0 | minimal | ~7.6 GB | ⚠️ Weights at limit |

**Never run bonsai-2:9b alongside gemma4:** 3.2 GB + 6 GB = 9.2 GB > 6.6 GB effective VRAM. Use `vram_manager.switch_backend_model()` to coordinate switches; never load both simultaneously.

## Wiring in the codebase

| Location | Wiring | Notes |
|----------|--------|-------|
| `packages/backend/app/api/integrations_config.py` | `VERIFIED_WORKING_MODELS["bonsai-2:9b"]` / `["bonsai-2:4b"]` | Verified features: chat, vision. Tools advertised but loop unverified. |
| `packages/backend/app/api/audio_analysis.py` | `_section_models` | `bonsai-2:4b` wired ahead of `qwen3.5:4b` for audio section labeling |
| `packages/backend/app/adapters/ollama.py` | `OllamaAdapter` | Single entry point for all backend Ollama calls; `set_activity()`/`clear_activity()` coordinate with `vram_manager.py` |
| `packages/backend/app/services/vram_config.py` | `KV_CACHE_MODEL_SPECS` | KV cache specs for bonsai-2:4b/9b (8 full-attn layers, 4 KV heads, head_dim 256) |
| `packages/backend/app/services/vram_manager.py` | `estimate_kv_cache_mb()`, `preflight_check()`, `preflight_lookahead()`, `switch_backend_model()` | KV cache headroom reservation per model + context |

## Ollama invocation examples

```powershell
# Chat with bonsai-2:9b (thinking off for structured output)
ollama chat bonsai-2:9b --think false

# Pre-warm bonsai-2:9b at pipeline start (warm-only model)
curl -X POST http://127.0.0.1:11434/api/generate -d '{"model":"bonsai-2:9b","prompt":"","keep_alive":3600}'

# Audio section labeling (via backend API)
curl -X POST http://127.0.0.1:8004/api/audio/analysis/<filename>

# Opt-in second vision opinion (never auto-routed)
ollama chat bonsai-2:9b --think false --image <path>
```

## What NOT to do

| Don't | Why |
|-------|-----|
| Fine-tune with QLoRA/Unsloth | Ternary (−1/0/+1) weights in rotated basis; no bitsandbytes/Unsloth path; needs PrismML's llama.cpp fork or Ollama ≥0.40.6 |
| Run bonsai-2:9b with gemma4 resident | ~9.2 GB > 6.6 GB effective VRAM — OOM guaranteed |
| Auto-route vision to bonsai-2:9b | Opt-in second vision only — never auto-routed; gemma4 is vision primary |
| Use bonsai-2:4b for gate/decision logic | Over-triggers on negative prompts — false positives |
| Load Bonsai-27B alongside anything else | ~7.6 GB resident weights leave ~0.4 GB headroom |
| Use `/api/generate` with `think: false` for Qwen3.5 family | Does not reliably emit JSON — use `/api/chat` |

## Related
- [[character-adaptation-lora-best-practices-november-2026]] :see-also — Character adaptation LoRA best practices (November 2026)
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Model inventory system for GTX 1070 Ti 8GB Pascal (November 2026)

- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026|KV cache management]] — per-model KV cache budgets
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype management]] — Pascal dtype constraints
- [[ollama-utilization-2026|Ollama utilization]] — task → model routing map
- [[integration-ollama|Ollama integration]] — tool calling, streaming, agent loops
- [[ollama-thinking-structured-outputs|Thinking & structured outputs]] — `think` flag reliability per model
- [[hardware-verified-models|Hardware verified models]] — Bonsai 27B Q1_0 verification (§8)
