---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - cuda
  - platform-comfyui
aliases:
  - FP32 model sizing Pascal 8GB
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> FP32 precision and model sizing guidance for GTX 1070 Ti / 8 GB VRAM / Pascal sm_61, dated November 2026. Explains why FP32 is often the better compute precision on Pascal (FP16 runs at 1/64th FP32 throughput on GP104), how GGUF quantization maps to VRAM, and which model sizes fit (4B Q8 near-lossless, 7B Q4_K_M ~4.5 GB, 9B Q4_K_M ~5.5 GB tight). Figures from NVIDIA Pascal docs, llama.cpp quantization tables, and measured community reports on this exact hardware class; re-check before downloading models.

---

## GTX 1070 Ti hardware baseline

| Spec | Value | Implication for AI inference |
|------|-------|------------------------------|
| Architecture | Pascal (GP104) | No Tensor Cores, no BF16, no FP8 |
| Compute capability | sm_61 | CUDA 12.x max; CUDA 13 drops support |
| CUDA cores | 2,432 | All AI math runs on CUDA cores |
| FP32 throughput | 8.2 TFLOPS | Native, fastest precision on this card |
| FP16 throughput | 128 GFLOPS (1:64 vs FP32) | Storage OK, compute slow |
| Memory | 8 GB GDDR5 | ~6.6 GB effective after WDDM reservation |
| Memory bandwidth | 256.3 GB/s | Binds token generation speed |
| TDP | 180 W | Desktop card, adequate cooling |

**Key Pascal precision facts:**

- **FP32 is native and fastest.** On consumer GP104, FP16 arithmetic runs at 1/64th FP32 throughput. cuBLAS mitigates this for matrix multiplies (reads FP16, computes FP32, writes FP16), but attention and other ops degrade dramatically — measured up to 25× slower than FP32 on Tesla P40 (same Pascal class). For most workloads on this card, **FP32 is the practical default.**
- **No BF16 arithmetic.** BF16 is storage-only on Pascal; any runtime using it falls back to FP32 compute with no speed benefit.
- **No FP8.** Not supported at all.
- **No tensor cores.** No WMMA, no mma.sync, no ldmatrix. All GEMM-equivalent work uses scalar math (F16×F16→F32 on Pascal, or F32×F32→F32).
- **INT8 `__dp4a`** is available and runs at FP32 throughput — the fast-lane optimization target if you ever write custom kernels.

---

## Why FP32 matters on this stack

On Ampere+ GPUs, the common advice is "use FP16 or BF16, it's faster and uses half the memory." That advice is wrong on Pascal GTX 1070 Ti:

| Claim on Ampere+ | Reality on Pascal GP104 |
|------------------|-------------------------|
| FP16 is 2× faster than FP32 | FP16 is ~1/64th FP32 throughput for most ops |
| BF16 is natively accelerated | BF16 is storage-only, computes in FP32 |
| Lower precision saves VRAM | Only weight storage shrinks; activations and KV cache stay at compute precision |

**Practical rule:** On GTX 1070 Ti, run inference in **FP32 unless you have a measured reason not to.** The VRAM savings from FP16 weight storage are small compared to the compute penalty, and activations/KV cache don't shrink anyway.

For GGUF-loaded models (llama.cpp, Ollama), weights are already quantized (Q4_K_M, Q8_0, etc.) and dequantized on the fly — the compute precision is whatever the runtime uses internally, typically FP32 accumulators on Pascal. That's the right default.

---

## GGUF quantization and VRAM sizing

GGUF (llama.cpp / Ollama format) stores weights at reduced bits-per-weight (bpw). The storage calculation is:

```
Weight size (GB) ≈ parameters × bpw ÷ 8 ÷ 1e9
```

| Quantization | bpw (approx) | What it means |
|--------------|--------------|---------------|
| Q8_0 | 8.5 | Nearly FP16 precision, ~1 GB per 1B params |
| Q6_K | 6.59 | Good balance |
| Q5_K_M | 5.5 | Strong quality |
| Q4_K_M | 4.85 | "Golden standard" quality vs size |
| Q4_0 | 4.5 | Faster, slightly more quality loss |
| Q3_K_M | 3.91 | Noticeable quality loss |
| Q2_K | 2.9 | High compression, significant loss |

Real files are 5–15% larger than the pure-weight estimate because token-embedding and output tensors stay at higher precision, and K-quant mixes shift which layers use larger blocks.

### Runtime VRAM = weights + KV cache + overhead

A running session needs more than the GGUF file size:

| Component | Typical size | Notes |
|-----------|-------------|-------|
| Quantized weights | per table below | The model itself |
| KV cache | context-length dependent | Grows linearly with context; ~1–2 GB for 32K on 7B–9B |
| CUDA context + runtime | ~0.5–1 GB | Driver and allocator overhead |
| Activations | model-dependent | Scales with batch (keep batch=1) |

**Rule:** add ~0.7–1 GB of runtime overhead to the weight size, then leave room for the KV cache you actually need. Don't judge fit from the GGUF file size alone — measure peak VRAM with `nvidia-smi` during a real generation.

---

## Model sizing table for 8 GB Pascal

| Model size | Quantization | Weight size | Fits 8 GB? | Notes |
|------------|-------------|-------------|------------|-------|
| 4B | Q8_0 | ~4.3 GB | ✅ Near-lossless | Best quality/size on 8 GB |
| 7B | Q4_K_M | ~4.5 GB | ✅ Comfortable | ~6 GB with KV cache + overhead |
| 7B | Q8_0 | ~7–8 GB | ⚠️ Tight | No room left for context |
| 9B | Q4_K_M | ~5.7 GB | ✅ Tight | ~6.6 GB with KV cache + overhead |
| 9B | Q8_0 | ~9.5 GB | ❌ Won't fit | Exceeds 8 GB before context |
| 12B–14B | Q4_K_M | ~7–8.5 GB | ⚠️ Tight / no | 14B needs ~11.9 GB at Q4; won't fit |
| 27B+ | Q4_K_M | ~16+ GB | ❌ Won't fit | Needs CPU offload; too slow |

**Measured on GTX 1070 Ti (from community reports):**
- Qwen3.5 9B at Q4_K_M: **26.2 tok/s** in **6.6 GB VRAM** — fits with ~1.4 GB headroom
- Qwen3.5 9B prompt processing: 191 tok/s; 4K-token prompt waits ~21 s for first token
- Qwen3 14B at Q4: **11.9 GB** — won't fit in 8 GB

### Recommended picks for 8 GB Pascal

| Use case | Model | Quantization | Why |
|----------|-------|-------------|-----|
| Best quality on 8 GB | 4B dense | Q8_0 | Near-lossless, fits comfortably |
| General chat | 7B–9B dense | Q4_K_M | Best quality/size trade-off; fits with room for context |
| Larger context | 7B dense | Q4_K_M + cap context | Leaves KV cache headroom |
| Avoid | 14B+ | any | Won't fit; CPU offload too slow |

---

## KV cache and context length on 8 GB

The KV cache stores attention history and grows linearly with context length. For Qwen3.5 9B:

| Context | 4-bit KV cache added | Total VRAM (weights 5.7 GB + cache + overhead) |
|---------|---------------------|-----------------------------------------------|
| 8K | ~1 GB | ~7.4 GB ✅ |
| 32K | ~2 GB | ~8.4 GB ⚠️ tight |
| 128K | ~4 GB | ~10.7 GB ❌ won't fit |
| 256K (max) | ~7 GB | ~13.7 GB ❌ won't fit |

**Practical guidance:** On 8 GB Pascal, cap context at 8K–16K for 9B models, 16K–32K for 7B models. Use a quantized KV cache (q8_0) if your runtime supports it — it roughly halves cache size with minimal quality loss.

---

## Measured performance on GTX 1070 Ti

| Model | Quantization | Speed | VRAM | Source |
|-------|-------------|-------|------|--------|
| Qwen3.5 9B | Q4_K_M | 26.2 tok/s | 6.6 GB | llmrun / willitrunai |
| Qwen3.5 9B | Q4_K_M (32K ctx) | ~first token 2.9 min | ~8.4 GB | llmrun |
| GLM-4.7-Flash (31B MoE) | UD-Q4_K_XL | ~26 tok/s | ~11 GiB + CPU offload | glm-pascal-setup (GTX 1080 Ti) |

**Bandwidth is the binding constraint.** At 256 GB/s, every generated token reads the full model once. A 7B Q4_K_M model (~4.5 GB weights) reads ~4.5 GB per token, so theoretical max is ~57 tok/s; real runs land at 20–30 tok/s after overhead. A 9B model reads ~5.7 GB per token, so real runs are ~15–26 tok/s.

---

## What NOT to do on this stack

| Don't | Why |
|-------|-----|
| Load FP16/BF16 models | 14 GB+ for a 7B model; won't fit, and FP16 compute is slow |
| Use vLLM / TGI | Require sm_70+ (Volta+); incompatible with Pascal |
| Use FlashAttention 2 / SageAttention | Pascal not in support lists |
| Batch > 1 | No VRAM headroom; OOM risk |
| Unbounded context | KV cache grows linearly; OOM |
| Assume Q8_0 fits a 7B | ~7–8 GB weights leaves no room for context |

---

## Quick sizing calculator

Before downloading, estimate total VRAM:

```
weights_GB = parameters × bpw ÷ 8 ÷ 1e9   (bpw: Q4_K_M=4.85, Q8_0=8.5)
kv_cache_GB ≈ 0.5 × context_K / 1024 × layers × head_dim × 2 bytes / 1e9
overhead_GB ≈ 0.7
total_GB = weights_GB + kv_cache_GB + overhead_GB
```

If `total_GB > 6.6` (effective VRAM on 8 GB card after WDDM reservation), reduce quantization, model size, or context.

---

## Related
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Model inventory system for GTX 1070 Ti 8GB Pascal (November 2026)
- [[bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Bonsai 2 model family on GTX 1070 Ti 8GB Pascal (November 2026)

- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026|torch 2.14+cu126 best practices]] :see-also — torch version pinning and dtype rules
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype management]] :see-also — VAE fp16 black-image issues on Pascal
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode strategies]] :see-also — VRAM-constrained decode
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026|Custom CUDA waveform peaks]] :see-also — PyTorch CUDA implementation in this repo
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026|GPU compute avenues scoped to current stack]] :see-also — broader GPU compute options
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends — hardware constraints baseline
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026|Custom CUDA work possible on GTX 1070 Ti Pascal 8GB]] :see-also — community Pascal kernel projects
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
