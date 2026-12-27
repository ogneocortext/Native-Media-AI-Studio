---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
aliases:
  - VAE nodes 8GB Pascal
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> VAE nodes and low-VRAM decode strategies that actually work on a GTX 1070 Ti / 8 GB VRAM / Pascal sm_61 system running ComfyUI, dated November 2026. Covers built-in tiled decode, custom-node alternatives, optimized VAE model files, and launch flags. Figures from model cards, ComfyUI docs, and measured community reports; re-check repositories before downloading.

---

## Why VAE decode is the OOM choke point on 8 GB Pascal

The VAE is usually a small model file, but it wants the **whole latent resident at once**. On a consumer card that is often the actual bottleneck at the end of a long generation: the sampler finishes every step cleanly, then `VAE Decode` throws CUDA out of memory on the very last operation. This is the failure mode every node below exists to fix.

Your hardware constraints (see [[gtx-1070-ti-pascal-hardware-reference-2026]] for the master hardware reference):
- [[gtx-1070-ti-pascal-hardware-reference-2026]] covers specs, precision (~6.6 GB effective VRAM after WDDM reservation, no iGPU, no BF16/FP8/tensor cores), driver ceiling (580.x), and torch pinning (torch 2.14+cu126).
- ComfyUI 0.43.0 enables **DynamicVRAM by default**, which makes `--lowvram` a no-op on NVIDIA GPUs (it does nothing when DynamicVRAM is active). Use `--vram-headroom 2` instead to hold back ~2 GB for the OS — `--reserve-vram` predates DynamicVRAM and conflicts with it (see [[comfyui-pascal-gpu-performance-guide-november-2026]] §2).

## Built-in ComfyUI nodes (no custom node install)

These ship with ComfyUI core and are the first things to try.

### VAE Decode (Tiled) / VAE Encode (Tiled)

Core nodes since ComfyUI v0.3.10 (added temporal tiling for video VAEs). They decode latents in overlapping spatial tiles plus temporal chunks for video, keeping peak VRAM under roughly 1 GB per megapixel instead of ~3 GB for a full-frame decode.

| Parameter | Default | 8 GB Pascal starting point | Notes |
|-----------|---------|---------------------------|-------|
| `tile_size` | 512 | 384–512 | Smaller tiles = less VRAM, slower decode. 384 is safer if 512 still OOMs. |
| `overlap` | 64 | 64 | Adjacent-tile overlap in pixels. Raising it reduces seam visibility; lowering saves a little VRAM. |
| `temporal_size` | 64 | 32–64 | Video only: frames decoded at once. Lower if long clips still OOM. |
| `temporal_overlap` | 8 | 4–8 | Video only: frame overlap between temporal chunks. |

**Usage:** Replace the stock `VAE Decode` node with `VAE Decode (Tiled)` and wire `samples` + `vae` into it the same way. For img2img, use `VAE Encode (Tiled)` instead of `VAE Encode`.

**Caveat:** Tiling re-decodes overlapping regions, so it is never faster than one clean decode. If your card has the VRAM for the whole latent, plain `VAE Decode` wins on time and quality. Tiling is the "my card can't" tool.

## Custom-node alternatives

| Custom node | Node(s) | Best for | VRAM behavior | Source |
|-------------|---------|----------|---------------|--------|
| ComfyUI-TiledVaeLite (hum-ma) | `🅛🅣 Tiled VAE Decode` | Large video latents, still images | Spatial tiling only; ran a 121-frame Wan clip on a GTX 970. Progress bar, per-tile timing, smarter tile sizing than core. No temporal tiling — very long clips may still OOM. | github.com/hum-ma/ComfyUI-TiledVaeLite |
| ComfyUI-LTXVideo (Lightricks) | `LTXVTiledVAEDecode`, `LTXVSpatioTemporalTiledVAEDecode` | LTX video decode | Spatial-only, or spatial+temporal for long/high-res clips where spatial-only still OOMs. `working_device` / `working_dtype` optional overrides. | github.com/Lightricks/ComfyUI-LTXVideo |
| ComfyUI-LightVAE (ModelTC) | `LightX2V VAE Decoder Loader`, `LightX2V VAE Decode` | Video VAE replacement | LightVAE ~50% less memory (~4–5 GB); LightTAE ~0.4 GB minimal, 10× faster than official VAE. Models: `lightvaew2_1`, `lighttaew2_1`, `lighttaew2_2`. | github.com/ModelTC/ComfyUI-LightVAE |
| ComfyUI-VAE-Float32 (AndreiOrehov / ANDRO) | `ANDRO VAE Decode` | Grading / EXR pipelines | Float32 decode, keeps out-of-range values, optional tiling (`tile_size` default 384). Reaches into non-public VAE APIs — may break on ComfyUI refactor. | github.com/AndreiOrehov/comfyui-vae-float32 |
| ComfyUI-TiledDiffusion (shiimizu) | `Tiled VAE Decode` | Drop-in stock replacement | Standalone tiled decode with `fast` toggle; `tile_size` default 512. Covers the decode half of the OOM problem separately from tiled sampling. | github.com/shiimizu/ComfyUI-TiledDiffusion |
| XB_ToolBox (WJLUOXIAO) | `XB_VAEDecode`, `XB_VAEDecodeTiled` | Plain vs tiled decode | Tiled variant adds spatial+temporal chunks for video VAEs. Plain node is just stock decode with a cleanup dropdown. | github.com/WJLUOXIAO/XB_ToolBox |

**Installation:** All install via ComfyUI Manager (search by name) or `git clone <repo>` into `ComfyUI/custom_nodes/`, then restart ComfyUI.

## VAE model files that fit 8 GB Pascal

| VAE file | Size | Use case | Notes |
|----------|------|----------|-------|
| `ae.safetensors` | ~320 MB | FLUX / SD3.x VAE | Standard FLUX VAE. Required file for FLUX GGUF workflows (goes in `models/vae/`). |
| `lightvaew2_1.pth` | — | Wan 2.1/2.2 video VAE | LightX2V optimized; ~50% less memory than official, near-official quality. |
| `lighttaew2_1.pth` / `lighttaew2_2.pth` | — | Wan video VAE | Ultra-fast, ~0.4 GB decode memory, 10× faster than official VAE. |
| `taew2_1.pth` / `taew2_2.pth` | — | Wan video VAE | Open-source TAE alternative. |
| `taesd`, `taesdxl`, `taesd3`, `taef1`, `taef2` | tiny | Image approximate VAEs | Pseudo-VAE entries built into ComfyUI; fast previews, lower quality. |
| `lighttaehy1_5`, `taeltx_2` | tiny | Video approximate VAEs | Fast low-quality video previews. |

**Download source:** `huggingface.co/lightx2v/Autoencoders` for LightX2V models; `lightx2v/Wan2.1/2-Distill-Models` for distilled variants.

## Launch flags that matter for VAE on Pascal

| Flag | What it does | When to use on 8 GB Pascal |
|------|--------------|---------------------------|
| *(no VAE dtype flag)* | Per-model `working_dtypes` auto-pick: FLUX `ae.safetensors` → fp32, Wan/LTXV → fp16 | **Default — always prefer this** |
| `--fp16-vae` | Forces fp16 on ALL VAEs, ignoring `working_dtypes` | **Never** — FLUX VAE decodes NaN/black ([[flux-vae-fp16-nan-black-images-pascal-2026]]) |
| `--fp32-vae` | Forces fp32 on ALL VAEs (~2× VAE memory) | Only if a specific non-FLUX VAE needs it; upcasts Wan/LTXV video VAEs to ~2.7 GB |
| `--cpu-vae` | Runs VAE encode/decode on CPU; zero GPU VRAM for VAE | Last resort — very slow, but guarantees VAE won't OOM (verified working fallback for the FLUX fp16 NaN bug) |
| `--reserve-vram 1` | Holds back ~1 GB for OS/other apps | **Avoid** — conflicts with DynamicVRAM (default on NVIDIA); use `--vram-headroom 2` instead (what this stack runs) |
| `--novram` | Keeps model weights in CPU RAM, only active compute on GPU | Desperate measure; 50–70% speed penalty |
| `--lowvram` | Loads models in pieces from system RAM | **No-op on ComfyUI 0.43.0+** when DynamicVRAM is enabled (default on NVIDIA) |
| `--cache-none` | Re-executes every node instead of caching | Reduces VRAM fragmentation across long graphs |

## Recommended 8 GB Pascal VAE workflow

1. **Start ComfyUI with** `--vram-headroom 2` (and `--cpu-vae` only if you hit decode OOM after tiling). Do **not** use `--reserve-vram` — it conflicts with DynamicVRAM; `--vram-headroom` is the supported equivalent.
2. **Use `VAE Decode (Tiled)`** as the default decode node; start with `tile_size=512`, `overlap=64`. Drop to `tile_size=384` if you still OOM.
3. **For video (Wan/Hunyuan/LTX):** add `ComfyUI-TiledVaeLite` or `ComfyUI-LTXVideo` spatial+temporal tiled decode; swap in `lightvaew2_1` / `lighttaew2_1` VAE for ~50% memory reduction.
4. **Keep text encoder in FP8** (~4–5 GB) not FP16 (~9 GB) — the encoder dwarfs the VAE and crowds it out of VRAM.
5. **Batch size 1**, one model loaded at a time; restart ComfyUI every 10–15 generations to clear fragmentation.

## Decision tree

```
VAE Decode OOMs after sampling?
├─ Yes → Swap stock VAE Decode for VAE Decode (Tiled), tile_size 512
│  └─ Still OOMs → tile_size 384, or --cpu-vae, or LightX2V LightVAE
├─ Video decode OOMs on long clips
│  └─ ComfyUI-TiledVaeLite (spatial) or LTXV SpatioTemporalTiled (spatial+temporal)
└─ Never OOMs → Plain VAE Decode is faster and higher quality; keep it
```

## Related
- [[character-adaptation-lora-best-practices-november-2026]] :see-also — Character adaptation LoRA best practices (November 2026)
- [[bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Bonsai 2 model family on GTX 1070 Ti 8GB Pascal (November 2026)
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — FP32 precision and model sizing for GTX 1070 Ti Pascal 8GB (November 2026)
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026]] :see-also — Custom CUDA GPU-accelerated waveform peaks for audio DSP (November 2026)
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026]] :see-also — GPU compute avenues for GTX 1070 Ti Pascal 8GB scoped to current stack (November 2026)
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Custom CUDA work possible on GTX 1070 Ti Pascal 8GB (November 2026)
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — ComfyUI dtype management on GTX 1070 Ti Pascal 8GB (November 2026)
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — LoRAs beneficial for current models on GTX 1070 Ti 8GB Pascal (November 2026)
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)

- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] :see-also
- [[flux-vae-fp16-nan-black-images-pascal-2026|FLUX VAE fp16 NaN on Pascal]] :part-of
- [[comfyui-pascal-gpu-performance-guide-november-2026|Pascal ComfyUI]] :extends
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends
- [[3d-generation-options-2026|3D Generation Options 2026]] :see-also
