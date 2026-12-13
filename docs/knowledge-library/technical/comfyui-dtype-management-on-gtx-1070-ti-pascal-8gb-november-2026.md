---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
aliases:
  - ComfyUI dtype Pascal 8GB
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> ComfyUI dtype (fp16/bf16/fp32/fp8) management on a GTX 1070 Ti / 8 GB VRAM / Pascal sm_61 system, dated November 2026. Explains why dtype keeps coming up when debugging ComfyUI black images and NaN latents, which flags ComfyUI offers, what Pascal supports, and what Devin/Windsurf should look for when stepping through your comfyui files. Figures from ComfyUI source/docs, PyTorch docs, NVIDIA Pascal docs, and measured community reports; re-check before changing anything.

---

## Why dtype keeps coming up in your ComfyUI files

Dtype (the numerical precision each tensor uses) is the single most common source of two failure modes on your card:

1. **Black images** — the sampler or VAE produced `NaN`/`inf` values; when ComfyUI casts the result to 8-bit pixels, every `NaN` becomes 0, which is black. The console shows `RuntimeWarning: invalid value encountered in cast`.
2. **NaN latents** — the diffusion model itself emitted garbage tensors that then decode to black (or gray/green wash) video frames.

On a GTX 1070 Ti (Pascal, sm_61) dtype is not a cosmetic preference. Pascal has **no BF16 arithmetic, no FP8 support, and FP16 runs at 1/64th FP32 throughput** on GP104 (your 1070 Ti chip). Choosing the wrong dtype is the difference between a working render and a silent black frame.

## Pascal dtype capabilities (GTX 1070 Ti, sm_61)

| Format | Pascal support | Notes for your card |
|--------|---------------|---------------------|
| FP32 | ✅ Native | Safe, correct, slowest |
| FP16 | ⚠️ Native but slow | GP104 FP16 throughput is 1/64th FP32; cuBLAS reads FP16, computes in FP32, writes FP16 |
| BF16 | ❌ No arithmetic | PyTorch treats BF16 as storage only; matmuls run through magma_sgemmEx (read BF16, compute FP32); ~half FP32 rate for matmuls, ~1/5 for convolutions |
| FP8 | ❌ No support | Not available on Pascal at all |

**Measured (Tesla P40, same Pascal sm_60/61 class, PyTorch 2.6 + CUDA 12.4):**
- FP16 denoising step: 63.8 s vs FP32: 4.7 s (~14× slower on one model)
- FP16 convolution: 3.5 s vs FP32: 1.8 s for VAE decode (1024×1024)
- BF16 matmul: ~half FP32 rate; BF16 conv: ~1/5 FP32 rate; no efficient attention kernel → falls back to math backend, materializes full attention matrix
- BF16 VAE decode (1024×1024): 3.3 s vs FP32: 1.8 s — and decoded cleanly (0.03/255 avg diff from FP32)

**Bottom line for Pascal:** FP32 is often *faster* than FP16 on your card, and BF16 is storage-only (no speed win). Don't assume "lower precision = faster" like you would on Ampere+.

**PyTorch version constraint:** PyTorch 2.14 is the last Pascal wheel. PyTorch 2.15 (CUDA 13.x) drops Pascal binary support entirely. Your backend `nma-studio-cuda` env should stay on 2.14 / CUDA 12.6 (retained as Legacy in 2.14).

## How ComfyUI picks dtypes

ComfyUI decides dtype in this priority order (from `comfy/model_management.py`, `comfy/ops.py`, `comfy/cli_args.py`):

1. **Explicit launch overrides** — `--force-fp32`, `--force-fp16`, `--fp32-unet`, `--fp16-unet`, `--bf16-unet`, `--fp8_e4m3fn-unet`, `--fp8_e5m2-unet`, `--fp8_e8m0fnu-unet`, plus text-encoder (`--fp8_e4m3fn-text-enc`, `--fp16-text-enc`, `--fp32-text-enc`) and VAE (`--fp32-vae`, `--bf16-vae`, `--fp16-vae`, `--cpu-vae`) variants.
2. **Hardware probes** — `should_use_fp16()`, `should_use_bf16()`, `supports_fp8_compute()`, `get_supported_float8_types()`. On Pascal these correctly report: fp16 yes, bf16 no, fp8 no.
3. **Model's own preference** — `BaseModel.manual_cast_dtype` stored in the checkpoint.

The result flows into `pick_operations` in `comfy/ops.py`, which returns one of three module modes per layer:
- `disable_weight_init` — plain modules, loaded later from state dict
- `manual_cast_class` — cast weights on the fly when called (stored dtype ≠ compute dtype)
- `MixedPrecisionOps` — per-layer quantization

## VAE dtype — the black-image culprit

This is the dtype issue you will see most often. ComfyUI 0.41.x source (`comfy/sd.py`) lists VAE dtype candidates as **bf16 and fp32 only** — fp16 is *not* a default candidate because it overflows easily.

| VAE dtype | Max representable value | SDXL VAE result | Notes |
|-----------|------------------------|-----------------|-------|
| fp16 | 65,504 | ❌ Black (100% black pixels, avg 0.0) | Values exceed 65,504 → `inf` → `inf - inf = NaN` |
| bf16 | ~3.39×10^38 | ✅ Normal image | Same exponent range as FP32; no overflow |
| fp32 | ~3.40×10^38 | ✅ Normal image | Safest, slightly slower |

Measured: SDXL VAE at fp16 → all-black image with `RuntimeWarning: invalid value encountered in cast` at the `Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))` save step. SD 1.5 VAE at fp16 → fine (smaller latent values never exceed 65,504).

**On your Pascal card:** bf16 is storage-only, so `--bf16-vae` reads BF16 and computes in FP32 via magma_sgemmEx — it works but is slower than FP32 direct. The reliable fixes for black images, in order:
1. `--fp32-vae` — forces VAE to full precision; bulletproof, slowest decode
2. `--cpu-vae` — VAE on system RAM; zero GPU VRAM for VAE, very slow
3. Swap the model file (fp8 → fp16/bf16 build) rather than fighting with flags

ComfyUI's own help text for `--fp16-vae`: *"might cause black images"*. Forcing `--fp16-unet` on a model that expects bf16 is itself a way to manufacture a black image — change one thing at a time.

## ComfyUI Server Config dtype settings

The ComfyUI settings UI exposes (Server Config → Inference):
- **Global floating point precision** — FP16 saves VRAM, FP32 more precise
- **UNET precision** — auto / fp64 / fp32 / fp16 / bf16 (bf16 recommended for cards that support it — *not* Pascal)
- **VAE precision** — controls VAE compute precision
- **Text Encoder precision** — auto / fp16 / bf16 / fp32 variants
- **Run VAE on CPU** — saves VRAM, slow
- **Reserved VRAM (GB)** — `--reserve-vram N`, hold back headroom for OS/WDDM

On Pascal leave UNET/Text Encoder at `auto` (probes correctly report no bf16). Set VAE precision to `fp32` if you see black images.

## dtype by model family on 8 GB Pascal

| Model | Recommended dtype | Why |
|-------|------------------|-----|
| FLUX.2 Klein GGUF Q4_K_M | base Q4 + `--fp32-vae` | Small base leaves VRAM headroom; fp8 VAE black images are common on Pascal |
| FLUX.1 dev GGUF Q4_K_S | Q4 + `--fp32-vae` | ~6.8 GB base is tight; fp16 UNET on bf16-expecting model = black |
| FLUX.1 schnell GGUF Q4_K_S | Q4 + `--fp32-vae` | Apache 2.0, 4-step drafts |
| SDXL base FP16 | FP16 UNET + `--bf16-vae` or `--fp32-vae` | SDXL VAE overflows at fp16; UNET fp16 is fine |
| SD 1.5 | FP16 throughout | SD 1.5 VAE tolerates fp16 fine |
| Wan 2.2 TI2V-5B Q8_0 | Q8_0, **no VAE flag** (auto → fp16) | Video VAE NaN → black frames; SageAttention + fp16 accumulation is a common Wan black-frame cause. Verified 2026-11-29: blanket `--fp32-vae` upcasts Wan/LTXV VAEs to ~2.7 GB — only use it if black frames actually appear |
| LTX-Video 2B Q4 | Q4, **no VAE flag** (auto → fp16) | Fits at floor; avoid fp16 VAE *flag* — auto dtype already picks correctly per model |

> [!note] Installed-model check (2026-11-29)
> FLUX.2 Klein, Krea 2 Turbo, SDXL base, and Pony rows below are *candidate*
> models — not installed here. Installed image GGUFs are flux1-schnell/dev
> Q4_0 and sd3.5_large_turbo Q4_0; checkpoints are animagine-xl-4.0 and
> Illustrious-XL-v2.0. Actual launch config (`scripts/manage-servers.ps1`):
> `--vram-headroom 2 --preview-method none --disable-smart-memory
> --disable-pinned-memory --use-split-cross-attention`, **no VAE dtype flag**
> (auto per-model dtype — the verified fix for the FLUX fp16 black-image bug).

## Model management files to inspect when Devin steps through

When Devin (Windsurf) reasons through your comfyui files, these are the dtype-relevant locations:

| File | Lines / symbol | What it does |
|------|---------------|--------------|
| `comfy/model_management.py` | `vae_dtype()` | Picks VAE dtype from hardware probe + overrides |
| `comfy/model_management.py` | `should_use_fp16()`, `should_use_bf16()` | Hardware capability probes |
| `comfy/model_management.py` | `supports_fp8_compute()`, `get_supported_float8_types()` | FP8 probes (return false on Pascal) |
| `comfy/ops.py` | `pick_operations()` | Returns module mode per layer |
| `comfy/cli_args.py` | All `--fp*` / `--bf16*` / `--force-*` flags | Launch-time dtype overrides |
| `comfy/sd.py` | VAE dtype candidates (bf16, fp32) | Default VAE dtype list; fp16 excluded |
| `comfy/nodes.py` (~line 1708) | `Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))` | Save step where NaN→black becomes visible |

## Debug checklist when you see black images or NaN latents

```
1. Console shows "invalid value encountered in cast"?
   ├─ Yes → dtype problem. Go to 2.
   └─ No → check input image, empty latent, wrong VAE for model

2. Is --fp16-vae in your launch flags?
   ├─ Yes → remove it, or switch to --fp32-vae / --cpu-vae
   └─ No → ComfyUI default (bf16 or fp32) should be safe

3. Is --fp16-unet forcing a bf16-expecting model?
   ├─ Yes → remove --fp16-unet, let auto pick
   └─ No → go to 4

4. Try --force-fp32 as a one-time test
   ├─ Fixes it → dtype was the cause; narrow down which component
   └─ Doesn't fix → problem is upstream (bad checkpoint, wrong sampler/scheduler)

5. Isolate the stage:
   - Sampler output NaN → diffusion model dtype (try --fp32-unet)
   - Conditioning NaN → text encoder dtype (try --fp32-text-enc)
   - VAE decode NaN → VAE dtype (try --fp32-vae / --cpu-vae)

Change one flag at a time, same seed, so you know which change fixed it.
```

## Related
- [[comfyui-gguf-node-display-name-mappings-fix-2026-12]] :see-also — ComfyUI GGUF NODE_DISPLAY_NAME_MAPPINGS Fix 2026-12
- [[character-adaptation-lora-best-practices-november-2026]] :see-also — Character adaptation LoRA best practices (November 2026)
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Model inventory system for GTX 1070 Ti 8GB Pascal (November 2026)
- [[bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Bonsai 2 model family on GTX 1070 Ti 8GB Pascal (November 2026)
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — FP32 precision and model sizing for GTX 1070 Ti Pascal 8GB (November 2026)
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026]] :see-also — Custom CUDA GPU-accelerated waveform peaks for audio DSP (November 2026)
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026]] :see-also — GPU compute avenues for GTX 1070 Ti Pascal 8GB scoped to current stack (November 2026)
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Custom CUDA work possible on GTX 1070 Ti Pascal 8GB (November 2026)

- [[flux-vae-fp16-nan-black-images-pascal-2026|FLUX VAE fp16 NaN on Pascal]] :part-of
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode strategies]] :see-also
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026|LoRAs for current models 8GB Pascal]] :see-also
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] :see-also
- [[comfyui-pascal-gpu-performance-guide-november-2026|Pascal ComfyUI]] :extends
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
