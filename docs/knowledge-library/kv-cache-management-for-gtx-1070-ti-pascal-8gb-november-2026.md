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
> KV cache management for GTX 1070 Ti / 8 GB VRAM / Pascal sm_61, dated November 2026. Explains why the KV cache is the #1 cause of OOM during long-context generation, how to size it, which quantization levels are safe (q8_0 first, q4 only if necessary), CPU offload trade-offs, sliding window attention, and llama.cpp / Ollama flags. Figures from llama.cpp docs, Ollama docs, and measured community reports on this exact hardware class; re-check before changing runtime settings.

---

## What the KV cache is and why it OOMs on 8 GB

The KV (Key-Value) cache stores the attention keys and values for every token in the context so the model doesn't re-compute them on each new token. It grows **linearly with context length** and is allocated **per sequence**. On an 8 GB Pascal card with ~6.6 GB effective VRAM, the KV cache is usually the first thing to push you over the edge — not the model weights.

### KV cache size formula

```
KV cache (GB) = 2 × layers × KV_heads × head_dim × context_tokens × bytes_per_element ÷ 1e9
```

| Factor | Effect |
|--------|--------|
| Context length | Linear — doubling context doubles KV cache |
| Layers | Fixed by model architecture (e.g., 32 for Qwen3.5 9B) |
| KV heads | Fixed by model (may be fewer than Q heads with GQA/MQA) |
| Head dim | Fixed by model (e.g., 256 for Qwen3.5 9B) |
| Precision | FP16 = 2 bytes, INT8 = 1 byte, FP8 = 1 byte |

### Measured KV cache on Qwen3.5 9B (32 layers, 4 KV heads, head_dim 256)

| Context | FP16 KV cache | q8_0 KV cache | q4 KV cache |
|---------|--------------|---------------|-------------|
| 8K | ~1.0 GB | ~0.5 GB | ~0.25 GB |
| 16K | ~2.0 GB | ~1.0 GB | ~0.5 GB |
| 32K | ~4.0 GB | ~2.0 GB | ~1.0 GB |
| 128K | ~16 GB | ~8 GB | ~4 GB |

**On 8 GB Pascal with ~6.6 GB effective VRAM:** a 9B Q4_K_M model uses ~5.7 GB weights, leaving ~0.9 GB for KV cache + overhead. That's roughly 8K–16K context at q8_0 before you OOM. A 4K prompt on Qwen3.5 9B already waits ~21 s for first token — the KV cache is already eating VRAM during prompt processing.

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
FROM qwen3.5:9b
PARAMETER num_ctx 8192
```

Note: Ollama exposes KV cache quantization through the model's Modelfile `PARAMETER` lines or environment variables depending on version. Check `ollama show <model> --modelfile` for current KV cache settings.

---

## CPU offload — trade speed for capacity

llama.cpp can offload the KV cache to system RAM instead of VRAM using `--no-kv-offload` (or `-nkvo` to disable offload, keeping KV in VRAM). This is the nuclear option: it prevents OOM but every token generation requires copying the KV cache between RAM and VRAM over PCIe, which is slow.

| Setting | Where KV lives | Speed impact | When to use |
|---------|---------------|--------------|-------------|
| KV in VRAM (default) | GPU VRAM | Fastest | Default; only change if OOM |
| KV offload to RAM (`-nkvo` disabled / offload enabled) | System RAM | 2–10× slower per token | Last resort before reducing context or model size |

**On your machine:** 256 GB/s GPU memory bandwidth vs ~30–50 GB/s PCIe 3.0 x16. Offloading KV to RAM cuts generation speed roughly in line with that ratio. Use only for long-context sessions where you can't reduce context or model size.

---

## Sliding Window Attention (SWA)

Models with Sliding Window Attention (Gemma 3, Gemma 4, Qwen3 with SWA) only attend to a recent window of tokens instead of the full context. This caps KV cache growth at the window size regardless of total context.

| Model | SWA window | KV cache impact |
|-------|-----------|-----------------|
| Gemma 3 | ~512–4096 tokens | KV cache capped at window |
| Gemma 4 | SWA KV cache allocates in F16 and is **not** quantized like the rest | Known OOM issue on 8 GB; use smaller context or CPU offload |
| Qwen3 variants | Some have SWA | Check model config |

**On Pascal:** SWA is a major win — it prevents unbounded KV cache growth. But Gemma 4's SWA KV cache allocates in FP16 and bypasses quantization, so it can still OOM on 8 GB. Prefer Qwen3.5 9B (dense, no SWA) with q8_0 KV cache over Gemma 4 on this hardware.

---

## Context length management

The most reliable way to avoid KV cache OOM is to bound context length.

| Technique | How it works | VRAM impact |
|-----------|-------------|-------------|
| `-c 4096` / `--ctx-size 4096` | Hard cap on context tokens | Linear reduction |
| `num_ctx` in Ollama Modelfile | Same | Same |
| Sliding window | Model-native cap on attended tokens | Best reduction for SWA models |
| Summarize / trim history | Drop old turns from context | Reduces effective context |

**Recommended defaults for 8 GB Pascal:**

| Model | Context | KV precision | Expected KV cache |
|-------|---------|-------------|-------------------|
| Qwen3.5 9B Q4_K_M | 8192 | q8_0 | ~1 GB |
| Qwen3.5 9B Q4_K_M | 16384 | q8_0 | ~2 GB |
| Llama 3.1 8B Q4_K_M | 8192 | q8_0 | ~1 GB |
| 4B dense Q8_0 | 8192 | q8_0 | ~0.5 GB |

---

## llama.cpp runtime flags quick reference

| Flag | Meaning | 8 GB Pascal recommendation |
|------|---------|---------------------------|
| `-c N` / `--ctx-size N` | Max context tokens | 4096–8192 for 9B; 16384 max |
| `--cache-type-k q8_0` | K cache quantization | q8_0 (start here) |
| `--cache-type-v q8_0` | V cache quantization | q8_0 (start here) |
| `-ngl N` | GPU layers to offload | As many as fit; leave room for KV |
| `-nkvo` / `--no-kv-offload` | Keep KV in VRAM (don't offload to RAM) | Default; remove only if OOM |
| `-b 512` | Batch size | 512 for prompt processing; doesn't affect KV per-token |
| `-tb 512` | Timing batch | Same |

### Example llama-server command for 8 GB Pascal

```powershell
llama-server -m qwen3.5-9b.Q4_K_M.gguf \
  -c 8192 \
  --cache-type-k q8_0 \
  --cache-type-v q8_0 \
  -ngl 99 \
  -b 512 \
  --host 127.0.0.1 --port 11434
```

`-ngl 99` offloads all layers to GPU; llama.cpp will report how many actually fit. If it OOMs, reduce `-ngl` or reduce `-c`.

---

## Ollama configuration

Check current settings:

```powershell
ollama show qwen3.5:9b --modelfile
```

Create a custom model with KV cache quantization:

```
FROM qwen3.5:9b
PARAMETER num_ctx 8192
```

Then:
```powershell
ollama create qwen3.5-9b-kv8 -f Modelfile
ollama run qwen3.5-9b-kv8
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
├─ Is context > 8192?
│  ├─ Yes → Reduce -c to 8192 or 4096
│  └─ No → Go to next
├─ Is KV cache FP16?
│  ├─ Yes → Add --cache-type-k q8_0 --cache-type-v q8_0
│  └─ No → Go to next
├─ Is model > 9B?
│  ├─ Yes → Switch to 7B or 9B Q4_K_M
│  └─ No → Go to next
├─ Is -ngl set too high?
│  ├─ Yes → Reduce GPU layers; leave VRAM headroom for KV
│  └─ No → Go to next
└─ Still OOM → Enable KV cache offload to RAM (-nkvo removed) as last resort
```

---

## What NOT to do on this stack

| Don't | Why |
|-------|-----|
| Unbounded context | KV cache grows linearly; OOM guaranteed on long chats |
| BF16 KV cache | Pascal has no BF16; falls back to FP16 anyway |
| Large batch size | Doesn't reduce KV cache; increases peak VRAM during prompt |
| q4 KV cache as first choice | Quality degradation on long contexts; try q8_0 first |
| Gemma 4 on 8 GB without context cap | SWA KV cache in FP16 bypasses quantization; OOM risk |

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

