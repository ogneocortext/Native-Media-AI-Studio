---
tags:
  - technical
  - hardware-pascal
  - platform-comfyui
  - cuda
aliases:
  - FLUX VAE fp16 NaN on Pascal
cssclasses:
  - technical-guide
date: 2026-11-29
type: entity
---

# FLUX VAE fp16 NaN → black images on Pascal (sm_61) — root cause and fix

**Date:** 2026-11-29 · **Status:** FIXED (`--fp32-vae` → per-model auto dtype) · **Severity:** every FLUX GGUF/safetensors txt2img produced solid black PNGs

## Symptom

ComfyUI reports `execution_success`, sampling completes normally (~6 s/it for
flux-schnell Q4_0 GGUF at 512²), but `SaveImage` emits a ~2 KB PNG that is
uniformly `#000000` (mean RGB 0,0,0, std 0). Console shows:

```
nodes.py:1708: RuntimeWarning: invalid value encountered in cast
  img = Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))
```

SD3.5 GGUF and SD1.5/SDXL checkpoints on the same server were unaffected.

## Root cause — NOT a regression, a forced-dtype bug

`ae.safetensors` (the FLUX/SD3.5-family VAE) stores **F32 weights** and its
`working_dtypes` in `comfy/sd.py` is `[bfloat16, float32]` — **fp16 is
deliberately excluded** because the rectified-flow VAE overflows fp16's
65,504 ceiling and decodes NaN. This is documented upstream behavior:

- InvokeAI PR #7213 (2024-10): "The Flux VAE is broken if run using float16
  inputs returning black images due to NaNs — force bfloat16 or float32."
- ComfyUI issue #4673: same `invalid value encountered in cast` signature on
  fp8 FLUX.
- AMD MI50 deployment notes: "Flux `[bf16, fp32]` stays bf16; forcing Half
  Precision (FP16) on it can overflow."

Our launch flags included `--fp16-vae`, which makes
`model_management.vae_dtype()` return fp16 **unconditionally**, bypassing
`working_dtypes`. On sm_61 there is no bf16 hardware, so the only safe dtype
is fp32.

## Why it was confusing (the debug trail worth remembering)

Every naive suspect was eliminated by direct test:

| Hypothesis | Test | Result |
|---|---|---|
| Wrong Python env serving (system Python311 w/ kitchen 0.2.8 + torch 2.4 vs intended comfyui-cuda env) | killed stray process, relaunched via `manage-servers.ps1` | still black — env was fine |
| comfy-kitchen 0.2.42 regression | downgraded to 0.2.41, restarted, retested | still black |
| Latent NaN from UNET/conditioning | `SaveLatent` node → safetensors inspect | latent finite, absmax 14 |
| VAE math broken in fp16 | standalone `vae.decode()` on the real saved latent, fp16 + fp32 + tiled | all finite — works outside server |
| async weight offloading race | `--disable-async-offload` | still black |
| dynamic VRAM / aimdo weight streaming | `--disable-dynamic-vram` (aimdo not even initialized) | still black |
| **VAE on CPU** | `--cpu-vae` | **WORKS** (266 KB image) |
| **VAE fp32 on GPU** | `--fp32-vae` | **WORKS** (mean 76/44/27) |

Standalone decode worked because outside the server the full-precision path
and different memory/stream state avoided the overflow; inside the server the
fp16 downcast of F32 weights under dynamic-VRAM staging produces NaN. The
upstream-documented rule is simply: **never run the FLUX VAE in fp16 on
hardware without bf16.**

## Fix

`manage-servers.ps1` ComfyUI args: **removed the forced VAE dtype flag
entirely** (`--fp16-vae`/`--fp32-vae` both gone). With no flag,
`vae_dtype(device, working_dtypes)` picks per-model:

- FLUX `ae.safetensors` → `[bf16, fp32]` → bf16 unsupported on sm_61 → **fp32** (fixed)
- Wan2.2 / video VAEs declaring fp16 → stay **fp16** (no VRAM tax)
- SD3.5 `sd3_vae` (BF16 storage) → safe dtype per its list

This is the "Let ComfyUI decide" option from the MI50 guide — per-model
correctness instead of a global sledgehammer. `--fp32-vae` globally was
rejected because it upcasts `wan2.2_vae` (F16, 1.3 GB → ~2.7 GB fp32) and the
LTXV VAEs, a real OOM/slowness risk on 8 GB.

## Rules going forward

1. **Never pass `--fp16-vae` or `--force-fp16` on this card.** fp16 VAE is
   only safe for VAEs whose `working_dtypes` include fp16 (SD1.5/SDXL-era,
   Wan). When in doubt, omit the flag.
2. If a ComfyUI output is uniformly `#000000` with `invalid value encountered
   in cast`, check `working_dtypes` for that VAE before suspecting the model.
3. `SaveLatent` + safetensors inspection is the fastest way to localize
   NaN: finite latent + black PNG ⇒ decode-side, not sampling.
4. Two ComfyUI processes can race for port 8188 — a stray system-Python
   `main.py` once served requests with kitchen 0.2.8/torch 2.4 while the
   intended `comfyui-cuda` env idled. `Get-NetTCPConnection -LocalPort 8188`
   + parent-process check is the 30-second diagnosis.

## References

- InvokeAI PR #7213 — Flux VAE fp16 → black/NaN, force bf16/fp32
- ComfyUI issue #4673 — fp8 FLUX black + `clip missing: text_projection.weight`
  (that warning is benign for flux clip_l; it appeared in both good and bad runs)
- Comfy-Org/ComfyUI#17317 — kitchen VAE-fusion NaN (different bug, same signature)
- comfy-aimdo issue #94 — dynamic-VRAM NaN on offload (related class, not ours)
- `comfy/sd.py:527` — default `working_dtypes = [bfloat16, float32]`
- `comfy/model_management.py:1288` — `vae_dtype()` flag override logic

> [!note] `flux2-vae.safetensors` (Flux2-family VAE, used by FLUX.2/3
> Klein) is the same fp16-unsafe class: F32 storage, generic
> AutoencoderKL branch → `working_dtypes = [bfloat16, float32]`, so
> auto-dtype picks fp32 on Pascal. Verified decoding cleanly in the
> 2026-12-13 FLUX.2 Klein GGUF run (T-PLT-163). The "no fp16 flag"
> rule covers it.

## Related
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — LoRAs beneficial for current models on GTX 1070 Ti 8GB Pascal (November 2026)
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — ComfyUI dtype management on GTX 1070 Ti Pascal 8GB (November 2026)

- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — VAE nodes and low-VRAM decode strategies for ComfyUI on GTX 1070 Ti 8GB Pascal (November 2026)
