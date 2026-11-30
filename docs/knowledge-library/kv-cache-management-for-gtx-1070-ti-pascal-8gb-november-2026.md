---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - cuda
  - platform-comfyui
aliases:
  - KV cache management Pascal 8GB
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> KV cache management for GTX 1070 Ti / 8 GB VRAM / Pascal sm_61, dated November 2026, scoped to the models you actually have installed. Explains why the KV cache is the #1 cause of OOM during long-context generation, how to size it per model, which quantization levels are safe (q8_0 first, q4 only if necessary), CPU offload trade-offs, sliding window attention, and llama.cpp / Ollama flags. Figures from llama.cpp docs, Ollama docs, model config.jsons, and measured community reports on this exact hardware class; re-check before changing runtime settings.

---

## Your installed models and their KV cache footprints

Ollama models currently on this machine:

| Model | Size | Architecture | KV cache layers | KV heads × dim | Per-token FP16 | Per-token q8_0 |
|-------|------|-------------|-----------------|----------------|----------------|----------------|
| gemma4:e2b-it-qat | 4.3 GB | Gemma 4 E2B, sliding+global, SW=512 | 15 global (shared KV) | 1 × 256 global | capped at window | capped at window |
| qwen3.5:4b | 3.4 GB | Qwen3.5 hybrid, 3:1 DeltaNet:attention | 8 of 32 (full-attn) | 4 × 256 | 32 KB | 16 KB |
| bonsai-2:4b | 1.6 GB | Prism ML ternary, arch qwen35 | 8 of 32 (full-attn) | 4 × 256 | 32 KB | 16 KB |
| bonsai-2:9b | 3.2 GB | Prism ML ternary ~9B, arch qwen35 | 8 of 32 (full-attn) | 4 × 256 | 32 KB | 16 KB |
| llama3.1:8b | 4.9 GB | Llama 3.1 dense, full attention | 32 of 32 | 8 × 128 | 128 KB | 64 KB |
| llama3.2:3b | 2.0 GB | Llama 3.2 dense, full attention | 28 of 28 | 8 × 128 | 112 KB | 56 KB |
| qwen3-vl:4b-instruct | 3.3 GB | Qwen3-VL | similar to qwen3.5 | similar | similar | similar |
| Bonsai-27B-GGUF:Q1_0 | 4.7 GB | 27B extreme quant | architecture-dependent | architecture-dependent | high | high |
| moondream:latest | 1.7 GB | Small vision | minimal | minimal | minimal | minimal |
| nomic-embed-text:* | 274 MB | Embedding (no generation) | none | none | none | none |

Embedding models (nomic-embed-text, embeddinggemma-2) produce vectors, not autoregressive text, so they have **no KV cache** and don't consume VRAM for context.

### What "per-token FP16" means

Each cached token stores one K and one V vector per KV cache layer. At FP16 (2 bytes per element):

```
bytes per token = 2 × cached_layers × kv_heads × head_dim × 2
```

The `2` is one K plus one V. q8_0 quantization halves this (1 byte per element).

### Critical constraint from your codebase

`vram_manager.py` documents: gemma4 ~6 GB + qwen3.5 ~4.8 GB = ~10.8 GB OOM. These two models **cannot be resident on the 8 GB card at the same time**. Switching between Ollama (gemma4) and Atomic Chat (qwen3.5) unloads one before loading the other.

---

## Model-specific KV cache budgets for 8 GB Pascal

Effective VRAM after Windows WDDM reservation: ~6.6 GB. Safe working budget: ~6.0 GB (leave headroom for activations and CUDA context).

### gemma4:e2b-it-qat (default model, 4.3 GB weights)

| Context | KV cache (FP16) | KV cache (q8_0) | Total VRAM (q8_0) | Verdict |
|---------|-----------------|-----------------|-------------------|---------|
| 512 (SWA window) | tiny | tiny | ~4.4 GB | ✅ Comfortable |
| 4K | ~100 MB | ~50 MB | ~4.5 GB | ✅ Comfortable |
| 8K | ~200 MB | ~100 MB | ~4.5 GB | ✅ Comfortable |
| 32K | ~400 MB | ~200 MB | ~4.6 GB | ✅ Comfortable |
| 131K (max) | 890 MB | ~450 MB | ~4.9 GB | ✅ Fits |

Gemma 4 E2B uses sliding-window attention (512 token window) for most layers, so KV cache is capped at the window for those layers. Only global layers grow with context. Full-context KV at 131K is 0.89 GiB FP16 per FitLLM. **Gemma 4 is the safest model for long context on this card.**

**Recommended:** `-c 131072 --cache-type-k q8_0 --cache-type-v q8_0` — fits easily.

### qwen3.5:4b (core pipeline model, 3.4 GB weights)

Qwen3.5-4B is a hybrid: 24 linear-attention (DeltaNet) layers keep no per-token KV cache; only 8 full-attention layers do.

| Context | KV cache (FP16) | KV cache (q8_0) | Total VRAM (q8_0) | Verdict |
|---------|-----------------|-----------------|-------------------|---------|
| 4K | 128 MB | 64 MB | ~3.5 GB | ✅ Comfortable |
| 8K | 256 MB | 128 MB | ~3.6 GB | ✅ Comfortable |
| 16K | 512 MB | 256 MB | ~3.8 GB | ✅ Comfortable |
| 32K | 1 GB | 512 MB | ~4.0 GB | ✅ Fits |
| 128K | 4 GB | 2 GB | ~5.5 GB | ⚠️ Tight |
| 262K (max) | 8.4 GB | 4.2 GB | ~7.7 GB | ❌ Won't fit |

**Recommended:** `-c 32768 --cache-type-k q8_0 --cache-type-v q8_0` — comfortable fit. Don't exceed 128K context.

### bonsai-2:4b (1.6 GB weights, qwen35 arch)

Same KV cache architecture as qwen3.5:4b (8 full-attention layers, 4 KV heads, head_dim 256).

| Context | KV cache (q8_0) | Total VRAM (q8_0) | Verdict |
|---------|-----------------|-------------------|---------|
| 8K | 128 MB | ~1.8 GB | ✅ Very comfortable |
| 32K | 512 MB | ~2.2 GB | ✅ Very comfortable |
| 128K | 2 GB | ~3.7 GB | ✅ Fits |

**Recommended:** `-c 65536 --cache-type-k q8_0 --cache-type-v q8_0` — fits with room to spare.

### bonsai-2:9b (3.2 GB weights, qwen35 arch)

Same KV cache architecture as qwen3.5:4b.

| Context | KV cache (q8_0) | Total VRAM (q8_0) | Verdict |
|---------|-----------------|-------------------|---------|
| 8K | 128 MB | ~3.4 GB | ✅ Comfortable |
| 32K | 512 MB | ~3.8 GB | ✅ Comfortable |
| 64K | 1 GB | ~4.3 GB | ✅ Fits |
| 128K | 2 GB | ~5.3 GB | ⚠️ Tight |

**Recommended:** `-c 32768 --cache-type-k q8_0 --cache-type-v q8_0` — comfortable fit.

### llama3.1:8b (4.9 GB weights, full attention)

All 32 layers keep a KV cache. GQA with 8 KV heads, head_dim 128.

| Context | KV cache (FP16) | KV cache (q8_0) | Total VRAM (q8_0) | Verdict |
|---------|-----------------|-----------------|-------------------|---------|
| 4K | 512 MB | 256 MB | ~5.3 GB | ✅ Comfortable |
| 8K | 1 GB | 512 MB | ~5.6 GB | ✅ Comfortable |
| 16K | 2 GB | 1 GB | ~6.0 GB | ⚠️ Tight |
| 32K | 4.3 GB | 2 GB | ~7.0 GB | ❌ Won't fit |

**Recommended:** `-c 8192 --cache-type-k q8_0 --cache-type-v q8_0` — comfortable fit. Don't exceed 16K context.

### llama3.2:3b (2.0 GB weights, full attention)

28 layers, 8 KV heads, head_dim 128.

| Context | KV cache (FP16) | KV cache (q8_0) | Total VRAM (q8_0) | Verdict |
|---------|-----------------|-----------------|-------------------|---------|
| 4K | 448 MB | 224 MB | ~2.3 GB | ✅ Very comfortable |
| 8K | 896 MB | 448 MB | ~2.5 GB | ✅ Very comfortable |
| 32K | 3.6 GB | 1.8 GB | ~3.9 GB | ✅ Fits |
| 131K (max) | 14 GiB | 7 GiB | ~9.1 GB | ❌ Won't fit |

**Recommended:** `-c 32768 --cache-type-k q8_0 --cache-type-v q8_0` — fits with headroom.

### Bonsai-27B-GGUF:Q1_0 (4.7 GB download, ~7.6 GB resident)

Already at the 8 GB limit from weights alone. Essentially no VRAM headroom for KV cache.

| Context | Verdict |
|---------|---------|
| Any | ❌ Batch/offline only. Weights consume ~7.6 GB; KV cache would push past 8 GB. Nothing else shares the card. |

**Recommended:** Use for offline reasoning only. Do not run alongside any other model. Reduce context to 2K–4K if you must generate.

---

## KV cache quantization — the #1 lever

Quantizing the KV cache stores each cached token at lower precision, typically cutting cache size 2–4× with minimal quality impact.

| KV precision | Size reduction | Quality impact | llama.cpp flag | Ollama support |
|--------------|---------------|----------------|----------------|----------------|
| FP16 (default) | 1× | None | none | default |
| q8_0 (INT8) | ~2× | Minimal | `--cache-type-k q8_0 --cache-type-v q8_0` | `KV_CACHE_TYPE=q8_0` in Modelfile |
| q4_0 | ~4× | Noticeable on long contexts | `--cache-type-k q4_0 --cache-type-v q4_0` | `KV_CACHE_TYPE=q4_0` in Modelfile |
| TurboQuant | ~4–8× | Experimental | Not yet stable in mainline llama.cpp | Not available |

**Recommended starting point: q8_0.** It halves KV cache size with essentially invisible quality loss for chat and coding workloads. Drop to q4 only if you still OOM after q8_0 — q4 can degrade long-context reasoning and coherence.

### llama.cpp KV cache quantization flags

```powershell
# Start with q8_0 (recommended)
llama-server -m model.Q4_K_M.gguf -c 8192 --cache-type-k q8_0 --cache-type-v q8_0

# Aggressive: q4 only if q8_0 still OOMs
llama-server -m model.Q4_K_M.gguf -c 8192 --cache-type-k q4_0 --cache-type-v q4_0
```

### Ollama KV cache quantization (Modelfile)

```
FROM gemma4:e2b-it-qat
PARAMETER num_ctx 8192
```

Check current settings: `ollama show gemma4:e2b-it-qat --modelfile`

Then create a custom model:
```powershell
ollama create gemma4-e2b-kv8 -f Modelfile
ollama run gemma4-e2b-kv8
```

Ollama's KV cache quantization support varies by version — check the Modelfile output for `KV_CACHE_TYPE` or equivalent.

---

## CPU offload — trade speed for capacity

llama.cpp can offload the KV cache to system RAM instead of VRAM. This prevents OOM but every token generation requires copying the KV cache between RAM and VRAM over PCIe, which is slow.

| Setting | Where KV lives | Speed impact | When to use |
|---------|---------------|--------------|-------------|
| KV in VRAM (default) | GPU VRAM | Fastest | Default; only change if OOM |
| KV offload to RAM | System RAM | 2–10× slower per token | Last resort before reducing context or model size |

**On your machine:** 256 GB/s GPU memory bandwidth vs ~30–50 GB/s PCIe 3.0 x16. Offloading KV to RAM cuts generation speed roughly in line with that ratio. Use only for long-context sessions where you can't reduce context or model size.

---

## Sliding Window Attention (SWA)

Models with Sliding Window Attention (Gemma 4, Qwen3-VL) only attend to a recent window of tokens instead of the full context. This caps KV cache growth at the window size regardless of total context.

| Model | SWA window | KV cache impact |
|-------|-----------|-----------------|
| gemma4:e2b-it-qat | 512 tokens | KV cache capped at window for sliding layers |
| qwen3-vl:4b-instruct | model-dependent | Check model config |

**On Pascal:** SWA is a major win — it prevents unbounded KV cache growth. Gemma 4 E2B is your safest long-context model on this card because of SWA.

---

## Context length management

The most reliable way to avoid KV cache OOM is to bound context length.

| Technique | How it works | VRAM impact |
|-----------|-------------|-------------|
| `-c 4096` / `--ctx-size 4096` | Hard cap on context tokens | Linear reduction |
| `num_ctx` in Ollama Modelfile | Same | Same |
| Sliding window | Model-native cap on attended tokens | Best reduction for SWA models |
| Summarize / trim history | Drop old turns from context | Reduces effective context |

**Recommended defaults for your models on 8 GB Pascal:**

| Model | Context | KV precision | Expected KV cache | Verdict |
|-------|---------|-------------|-------------------|---------|
| gemma4:e2b-it-qat | 131072 | q8_0 | ~450 MB | ✅ Fits easily |
| qwen3.5:4b | 32768 | q8_0 | ~512 MB | ✅ Comfortable |
| bonsai-2:4b | 65536 | q8_0 | ~1 GB | ✅ Comfortable |
| bonsai-2:9b | 32768 | q8_0 | ~512 MB | ✅ Comfortable |
| llama3.1:8b | 8192 | q8_0 | ~512 MB | ✅ Comfortable |
| llama3.2:3b | 32768 | q8_0 | ~1.8 GB | ✅ Fits |
| Bonsai-27B Q1_0 | 2048–4096 | q8_0 | minimal | ⚠️ Weights at limit |

---

## llama.cpp runtime flags quick reference

| Flag | Meaning | 8 GB Pascal recommendation |
|------|---------|---------------------------|
| `-c N` / `--ctx-size N` | Max context tokens | See per-model table above |
| `--cache-type-k q8_0` | K cache quantization | q8_0 (start here) |
| `--cache-type-v q8_0` | V cache quantization | q8_0 (start here) |
| `-ngl N` | GPU layers to offload | As many as fit; leave room for KV |
| `-nkvo` / `--no-kv-offload` | Keep KV in VRAM (don't offload to RAM) | Default; remove only if OOM |
| `-b 512` | Batch size | 512 for prompt processing |
| `-tb 512` | Timing batch | Same |

### Example llama-server commands for your models

```powershell
# gemma4:e2b-it-qat — long context, safe
llama-server -m gemma4-e2b-it-qat -c 131072 --cache-type-k q8_0 --cache-type-v q8_0 -ngl 99 --host 127.0.0.1 --port 11434

# qwen3.5:4b — pipeline model
llama-server -m qwen3.5-4b -c 32768 --cache-type-k q8_0 --cache-type-v q8_0 -ngl 99 --host 127.0.0.1 --port 11434

# llama3.1:8b — reasoner, moderate context
llama-server -m llama3.1-8b -c 8192 --cache-type-k q8_0 --cache-type-v q8_0 -ngl 99 --host 127.0.0.1 --port 11434

# llama3.2:3b — fallback, generous context
llama-server -m llama3.2-3b -c 32768 --cache-type-k q8_0 --cache-type-v q8_0 -ngl 99 --host 127.0.0.1 --port 11434
```

`-ngl 99` offloads all layers to GPU; llama.cpp will report how many actually fit. If it OOMs, reduce `-ngl` or reduce `-c`.

---

## Ollama configuration

Check current settings:

```powershell
ollama show gemma4:e2b-it-qat --modelfile
```

Create a custom model with KV cache quantization:

```
FROM gemma4:e2b-it-qat
PARAMETER num_ctx 8192
```

Then:
```powershell
ollama create gemma4-e2b-kv8 -f Modelfile
ollama run gemma4-e2b-kv8
```

Ollama's KV cache quantization support varies by version — check the Modelfile output for `KV_CACHE_TYPE` or equivalent.

---

## Monitoring KV cache usage

Watch VRAM during generation:

```powershell
# Windows Task Manager or nvidia-smi loop
nvidia-smi -l 1
```

In llama.cpp, enable verbose logging to see KV cache allocation:

```powershell
llama-server -m model.gguf -c 8192 --verbose
```

Look for `kv self size` in the log — it reports the KV cache buffer size in MB.

---

## Decision tree when you OOM during generation

```
OOM during generation?
├─ Which model?
│  ├─ Bonsai-27B Q1_0 → weights at 8 GB limit; use offline only, reduce context to 2K–4K
│  └─ Other model → Go to next
├─ Is context above recommended?
│  ├─ Yes → Reduce -c to the per-model recommended value
│  └─ No → Go to next
├─ Is KV cache FP16?
│  ├─ Yes → Add --cache-type-k q8_0 --cache-type-v q8_0
│  └─ No → Go to next
├─ Is -ngl set too high?
│  ├─ Yes → Reduce GPU layers; leave VRAM headroom for KV
│  └─ No → Go to next
└─ Still OOM → Enable KV cache offload to RAM as last resort
```

---

## What NOT to do on this stack

| Don't | Why |
|-------|-----|
| Unbounded context | KV cache grows linearly; OOM guaranteed on long chats |
| BF16 KV cache | Pascal has no BF16; falls back to FP16 anyway |
| Large batch size | Doesn't reduce KV cache; increases peak VRAM during prompt |
| q4 KV cache as first choice | Quality degradation on long contexts; try q8_0 first |
| gemma4 + qwen3.5 simultaneously | ~10.8 GB combined — OOM guaranteed (per vram_manager.py) |
| Bonsai-27B alongside anything else | Weights alone consume ~7.6 GB of 8 GB |

---

## Related

- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026|torch 2.14+cu126 best practices]] :see-also — torch version pinning and dtype rules
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026|FP32 precision and model sizing]] :see-also — model fit context and VRAM budgeting
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype management]] :see-also — VAE fp16 black-image issues on Pascal
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode strategies]] :see-also — another VRAM-constrained GPU workload
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026|Custom CUDA waveform peaks]] :see-also — PyTorch CUDA implementation in this repo
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026|GPU compute avenues scoped to current stack]] :see-also — broader GPU compute options
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends — hardware constraints baseline
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026|Custom CUDA work possible on GTX 1070 Ti Pascal 8GB]] :see-also — community Pascal kernel projects
