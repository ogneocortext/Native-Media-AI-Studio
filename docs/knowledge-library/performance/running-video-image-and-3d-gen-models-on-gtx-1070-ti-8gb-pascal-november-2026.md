---
tags:
  - performance
  - hardware-8gb
  - hardware-pascal
  - platform-comfyui
  - cuda
aliases:
  - Gen models on 8GB Pascal
cssclasses:
  - performance-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> Consolidated cookbook for running video, image and 3D generative models on a GTX 1070 Ti (8 GB VRAM, Pascal sm_61) in November 2026. Pulls together the scattered domain docs into per-model VRAM, timing, and ComfyUI flags for this exact hardware class. Figures are dated November 2026 from model cards, ComfyUI docs, and measured community reports; re-check repositories before downloading.

---

## Overview

This rig is a **GTX 1070 Ti, 8 GB GDDR5 VRAM, 256 GB/s bandwidth, Pascal sm_61**. For local generative work the binding constraints are:

- **~6.6 GB effective VRAM** after Windows WDDM reservation (see `pascal-gpu-optimization-2026`).
- **No Tensor Cores, no BF16, no TF32, no FlashAttention, no Triton.** All inference runs on CUDA cores at FP16/FP32.
- **Driver ceiling 580.x** — 590+ drops Pascal. CUDA 12.x is both floor and ceiling.
- **PyTorch 2.14 is the last Pascal wheel**; 2.15+ requires a source build with `TORCH_CUDA_ARCH_LIST="6.1"`.
- ComfyUI VRAM modes: `--gpu-only | --highvram | --lowvram | --novram | --cpu`. This stack runs DynamicVRAM (default on ComfyUI 0.43.0+) with `--vram-headroom 2`; `--lowvram` is a no-op under DynamicVRAM. Add `--cpu-vae` to offload VAE decode to system RAM.

The practical rule for 8 GB Pascal: **small distilled models at quantized precision (GGUF Q4/Q5/Q8_0, FP8) with CPU text-encoder offload and tiled VAE decoding fit; full-precision 12B+ transformers and 14B+ video MoE models do not.**

## Video generation — what fits on 8 GB Pascal

| Model | Variant / Precision | VRAM | Output | Timing (8 GB) | Verdict |
|-------|---------------------|------|--------|---------------|---------|
| Wan 2.2 | TI2V-5B Q8_0 GGUF + CPU T5 offload | ~6–8 GB | 1280×704, 121 frames (5 s @ 24 fps) | ~10 min 20 s per 5 s clip (14 steps, UniPC, simple scheduler; source report launched with `--fast --disable-dynamic-vram`, this stack runs DynamicVRAM with `--vram-headroom 2`) | ✅ Fits — best video option |
| Wan 2.1 | T2V-1.3B fp16 | ~8.19 GB | 480p, 5 s clip | ~4 min per clip (makers' figure, RTX 4090) | ⚠️ Borderline — 8.19 GB exceeds usable VRAM; needs heavy offload |
| LTX-Video | 2B Q4 GGUF (community 8-bit fork) | ~8 GB | 720×480, 121 frames | — | ✅ Fits via community fork; audio supported |
| LTX | 2.3 Q4 GGUF | ~8 GB | ~960×544 with audio | seconds per frame | ✅ Fits |
| HunyuanVideo | 1.5 (8.3B) | 14 GB min with offload | 480p/720p | — | ❌ Won't fit — above 8 GB floor |
| Wan 2.2 | T2V/I2V-A14B | 80 GB official single-GPU | 720p | — | ❌ Won't fit — data-center class |
| Wan 2.2 | 14B GGUF Q5/Q3 | 21–25 GB | 480p/720p | — | ❌ Won't fit |

**Key ComfyUI settings for Wan 2.2 TI2V-5B on 8 GB** (from measured November 2026 reports): Q8_0 model, KSampler steps 14, cfg 5, sampler `uni_pc`, scheduler `simple`, ModelSamplingSD3 shift 8, VAE Decode (Tiled) tile_size 512 / overlap 32, temporal_size 64 / temporal_overlap 8, latent 1280×704×121. This stack launches ComfyUI with `--vram-headroom 2` and DynamicVRAM left on; the measured reports behind these settings used `--fast --disable-dynamic-vram`, so timings are the source's, not a local measurement. A lighter VAE (lighttaew2_2.safetensors from lightx2v/Autoencoders) cut time to ~86 s at the cost of blocky noise.

**Audio:** Wan models are silent; LTX-2.x generates synchronized audio with the picture.

## Image generation — what fits on 8 GB Pascal

| Model | Variant / Precision | VRAM | Output | Timing (8 GB Pascal) | Verdict |
|-------|---------------------|------|--------|----------------------|---------|
| FLUX.2 | klein 4B GGUF | ~7 GB (with model swapping) | 1024×1024 | ~138 s cold first image (torch 2.14.0+cu126, ComfyUI v0.48.x) | ✅ Fits — distilled, 4 steps |
| FLUX | GGUF Q4 + model swapping | ~7.3 GB | 1024×1024 | — | ✅ Fits with one-model-at-a-time loading + tiled VAE |
| Krea 2 Turbo | Q2_K GGUF | ~4.8 GB VRAM (text encoder on CPU) | 640×640 | ~155 s per frame, 20 refinement steps (GTX 1070 baseline; 1070 Ti similar) | ✅ Fits — text encoder on CPU |
| SDXL | base FP16 | ~7 GB weights | 1024×1024 | ~26.4 s per image | ✅ Fits — dependable baseline |
| FLUX.1 | Dev FP16 | ~24 GB | — | — | ❌ Won't fit |
| SD 3.5 | Large FP16 | — | — | — | ❌ Won't fit in any pleasant way |

**Key techniques:** GGUF quantization (city96 ComfyUI-GGUF nodes), `--vram-headroom 2` (DynamicVRAM on) + `--cpu-vae` when decode OOMs, load one model at a time (model swapping reloads text encoder/transformer between steps), tiled VAE decoding, restart ComfyUI every 10–15 generations to clear memory fragmentation. For FLUX, Q4/Q5 weights with an FP8 T5 encoder and model swapping; Q8_0 also fits with swapping but leaves little room for LoRAs.

**Note on Krea 2 Turbo:** runs on GTX 1070/1070 Ti 8 GB Pascal entirely on-device, no cloud. ~2.5 minutes per 640×640 image at 20 steps. Memory bandwidth (256 GB/s GDDR5) is the bottleneck — roughly 2× slower than an RTX 3060 Ti (448 GB/s) for the same quality.

## 3D generation — what fits on 8 GB Pascal

| Model | Variant | VRAM | Output | Timing | Verdict |
|-------|---------|------|--------|--------|---------|
| Hunyuan3D | 2mini / 2.1 shape | ~4–5 GB shape | GLB mesh (geometry) | — | ✅ Fits — kijai ComfyUI wrapper installed (`models/diffusion_models/hunyuan3d-2mini/`) |
| Hunyuan3D | 3.x (cloud) | N/A | GLB with PBR maps | — | ❌ cloud API only, no local weights |
| TripoSR | — | ~6 GB | GLB mesh | sub-second previews | ✅ Fits |
| Stable Fast 3D | — | ~6 GB | GLB mesh | — | ✅ Fits |
| TripoSG | — | 8 GB | GLB mesh (geometry only) | — | ⚠️ Fits at the floor — geometry only, bring your own texturing |
| SPAR3D | — | 7–10.5 GB | GLB mesh (better backsides) | — | ⚠️ Tight — 7–10.5 GB straddles usable VRAM |
| Pixal3D | int8 quantized | 4.1 GB file | GLB with PBR | — | ⚠️ Measured on 16 GB; 8 GB unconfirmed |
| TRELLIS.2 | 4B (MIT) | 24 GB official minimum | GLB with PBR materials | ~3 s at 512³ / ~60 s at 1536³ (H100) | ❌ Won't fit — 24 GB, Linux only |
| Hunyuan3D | 2.1 / 3.1 | 8–12 GB | GLB with PBR maps | 30–60 s | ⚠️ License excludes UK/EU/South Korea |

**Key notes:**
- Hunyuan3D-2mini/3.0 geometry-only output is the practical 3D path on this card; textures and back-side artifacts need a separate stage (Blender retopology/baking).
- TRELLIS.2 is the quality leader (PBR, GLB, open surfaces) but requires 24 GB and Linux — out of reach here.
- TripoSR/TripoSG are the best sub-8 GB geometry options; TripoSG outputs geometry only.
- ComfyUI-3D-Pack extension runs TRELLIS.2, Hunyuan3D, TripoSR, InstantMesh in one node graph with GLB preview.

## Shared low-VRAM playbook (all domains)

1. **Quantize first.** GGUF Q4/Q5/Q8_0 or FP8 weights are the single biggest VRAM saver. Quality loss ranges from invisible to noticeable; Q4 is the safe starting point.
2. **Offload the text encoder.** T5-XXL / CLIP encoders run on CPU (`--t5_cpu` for Wan, `--backend "llm=cpu"` for Krea) so only the diffusion body touches VRAM.
3. **Tiled VAE decode.** Tile size 512, overlap 32 — decodes in chunks instead of one full frame.
4. **Model swapping.** Load one component at a time; reloads between steps cost time but save GBs.
5. **ComfyUI flags.** `--vram-headroom 2` with DynamicVRAM on (the verified launch config), `--cpu-vae` as the decode-OOM fallback. `--lowvram` is a no-op under DynamicVRAM on 0.43.0+, and `--fast` / `--disable-dynamic-vram` appear only in outside reports, not in this stack's launch line.
6. **Restart periodically.** ComfyUI accumulates memory fragmentation — restart every 10–15 generations.

## Bottom line by domain

- **Video:** Wan 2.2 TI2V-5B Q8_0 GGUF via ComfyUI is the only practical local video path — ~10 min per 5 s clip at 1280×704. Expect long waits; quality trails cloud models but is usable for B-roll/social clips.
- **Image:** FLUX.2 klein 4B GGUF (~138 s/image) and SDXL FP16 (~26 s/image) both fit. FLUX.1 Dev and SD 3.5 Large do not.
- **3D:** Hunyuan3D-2mini (~4–5 GB) for geometry; TripoSR (~6 GB) or TripoSG (8 GB, geometry only) for lightweight meshes. TRELLIS.2 (24 GB) and Hunyuan3D-3.x (cloud-only, no local weights) are out of reach for local 8 GB; Hunyuan3D-2.1 texture stage needs ~21 GB and is cloud/offload territory.

## Related
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — ComfyUI dtype management on GTX 1070 Ti Pascal 8GB (November 2026)
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — LoRAs beneficial for current models on GTX 1070 Ti 8GB Pascal (November 2026)
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — VAE nodes and low-VRAM decode strategies for ComfyUI on GTX 1070 Ti 8GB Pascal (November 2026)

- [[3d-generation-options-2026|3d-generation-options-2026]] :see-also
- [[comfyui-pascal-gpu-performance-guide-november-2026|comfyui-pascal-gpu-performance-guide-november-2026]] :extends
- [[pascal-gpu-optimization-2026|pascal-gpu-optimization-2026]] :extends
- [[flux-vae-fp16-nan-black-images-pascal-2026|FLUX VAE fp16 NaN on Pascal]] :see-also
- [[backend-gpu-compute-layer-2026|backend-gpu-compute-layer-2026]] :see-also
- [[gemma4-comfyui-mcp-2026|gemma4-comfyui-mcp-2026]] :part-of
- [[video-generation-vram-2026|video-generation-vram-2026]] :see-also
- [[stable-diffusion-local-models-2026|stable-diffusion-local-models-2026]] :see-also
- [[text-to-3d-options-2026|text-to-3d-options-2026]] :see-also
- [[hunyuan3d-setup|hunyuan3d-setup]] :see-also
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Custom CUDA work possible on GTX 1070 Ti Pascal 8GB (November 2026)
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026]] :see-also — GPU compute avenues for GTX 1070 Ti Pascal 8GB scoped to current stack (November 2026)
