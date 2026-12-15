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

## 2. PrismML Release Details (released 2026-10-15)

bonsai-2:9b and bonsai-2:4b were released October 15, 2026 by PrismML as part
of the Ternary Bonsai 2 family (2B / 4B / 9B / 27B). They are ternary rebuilds
of Qwen3.5 — architecture unchanged, language-model matrix weights quantized
to {-1, 0, +1} with FP16 group-wise scales and a fixed blockwise
Hadamard rotation folded into the stored weights. Released under Apache 2.0.

**GGUF packings** (Hugging Face: `prism-ml/Ternary-Bonsai-2-{SIZE}-gguf`):

| Size | PTQ1_0 (dense trits) | PQ2_0 (2-bit slots, demo default) | Q2_0 (upstream type) | Vision tower (mmproj Q8_0) |
|------|---------------------|----------------------------------|---------------------|---------------------------|
| 9B | 2.00 GB (~1.78 bpw) | 2.42 GB (~2.16 bpw) | 2.56 GB (~2.28 bpw) | 0.62 GB |
| 4B | 0.95 GB (~1.81 bpw) | 1.15 GB (~2.18 bpw) | 1.21 GB (~2.31 bpw) | 0.37 GB |

**Runtime requirement:** All three packings need PrismML's llama.cpp fork
(custom kernels for ternary packing). The `Q2_0` packing also runs on upstream
llama.cpp `b11556` or newer. The vision tower is a separate `mmproj` pack
loaded only when an image arrives — Ollama bundles language + vision, which is
why the reported Ollama size (3.2 GB / 1.6 GB) exceeds the language-only GGUF
file size.

**Benchmark retention vs Qwen3.5 baseline** (PrismML announcement, 19 benchmarks
across 6 skill sets):

| Skill set | bonsai-2:9b retention | bonsai-2:4b retention |
|-----------|----------------------|----------------------|
| Agentic & Tool Calling | 97.3% | 98.1% |
| Math | 99.6% | 99.3% |
| Instruction Following | 99.6% | 100.0% |
| Coding | 100.1% | 100.1% |
| Knowledge / Reasoning | ~82.9–93.0% | ~82.9–93.0% |
| Vision | ~89–92.5% | ~89–92.5% |

**Third-party VRAM measurement** (RTX 3060 Laptop, 6 GB VRAM, PrismML llama.cpp
fork, thinking off): bonsai-2:9b uses ~2,518 MiB VRAM at 4K context and
generates at ~95 tok/s; bonsai-2:4b uses ~1,476 MiB VRAM at 4K context and
generates at ~160 tok/s. Context, not weights, dominates memory — the 262K
context KV cache far exceeds model weight size.

**Measured on this rig** (GTX 1070 Ti, 8 GB VRAM, Pascal sm_61, Ollama 0.40.22,
2026-12-15): `packages/backend/tests/bench_bonsai_perf.py` — cold load via
`/api/generate` with `think: false`, `num_ctx 8192`, 512-token generation cap,
peak VRAM via `nvidia-smi`.

| Metric | bonsai-2:9b | bonsai-2:4b |
|--------|-------------|-------------|
| Peak VRAM | 5,056 MiB | 3,434 MiB |
| VRAM delta (cold load) | +3,924 MiB | +2,324 MiB |
| Short prompt (24 tok) processing | 82.4 tok/s | 181.3 tok/s |
| Short prompt eval | 31.6 tok/s | 49.5 tok/s |
| Short prompt wall (incl. cold load) | 18.8 s | 9.7 s |
| Long prompt (512 tok gen) eval | 32.2 tok/s | 50.2 tok/s |
| Long prompt overall | 31.7 tok/s | 49.4 tok/s |
| Long prompt wall | 16.2 s | 10.4 s |

**Interpretation:** The short-prompt wall time includes cold-load (model not
resident), so the long-prompt numbers better represent steady-state
performance. bonsai-2:4b is ~1.6x faster than bonsai-2:9b on generation and
uses ~32% less VRAM. Both fit comfortably on the 8 GB card with headroom for
concurrent workloads (e.g., ComfyUI offloaded first).

**Ollama invocation:** `ollama run hf.co/prism-ml/Ternary-Bonsai-2-{SIZE}-gguf:{packing}` — e.g.
`ollama run hf.co/prism-ml/Ternary-Bonsai-2-9B-gguf:Q2_0`. The Ollama
distribution bundles language model + vision projector together.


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
