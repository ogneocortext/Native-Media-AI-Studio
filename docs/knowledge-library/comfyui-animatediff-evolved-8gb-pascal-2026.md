---
tags:
  - technical
  - platform-comfyui
  - performance
  - music-video
  - video
aliases:
  - ComfyUI AnimateDiff Evolved on GTX 1070 Ti 8GB Pascal
  - AnimateDiff Evolved motion LoRA setup
  - stylized motion ComfyUI 8GB
cssclasses:
  - technical-guide
date: 2026-12-16
type: entity
---

# 🎬 ComfyUI AnimateDiff Evolved on GTX 1070 Ti 8GB Pascal

> [!info] Purpose
> Reference guide for running the Kosinkadink/ComfyUI-AnimateDiff-Evolved custom node on an 8 GB GTX 1070 Ti (Pascal sm_61) within the Native Media AI Studio stack. Covers motion module placement, Motion LoRA usage, keyframe scheduling, VRAM management, and music-video animation workflows.

## Overview

AnimateDiff-Evolved is an improved AnimateDiff integration for ComfyUI that turns Stable Diffusion 1.5 checkpoints into animation generators via motion modules. It is the primary path for stylized motion on 8 GB VRAM — faster and lighter than Wan 2.2 for short clips (2–16 s).

**Status:** Installed and verified on this rig (2026-12-16).
**Custom node:** `ComfyUI/custom_nodes/ComfyUI-AnimateDiff-Evolved/` (re-enabled from `.disabled` 2026-12-16)
**Motion modules:** `ComfyUI/models/animatediff_models/` or `custom_nodes/ComfyUI-AnimateDiff-Evolved/models/`
**Motion LoRAs:** `ComfyUI/models/animatediff_motion_lora/` or `custom_nodes/ComfyUI-AnimateDiff-Evolved/motion_lora/`

## Core Node Types

| Node | Purpose | Required? |
|---|---|---|
| `AnimateDiff Loader` | Loads motion module into model pipeline | Yes (only required node) |
| `Apply AnimateDiff Model` | Connects motion module to KSampler | Yes |
| `Load AnimateDiff LoRA` | Adds Motion LoRA for camera/object movement | Optional |
| `Context Options` | Sliding context window for >32 frames | Optional (for longer clips) |
| `Sample Settings` | Sampling settings + noise management | Optional |
| `AnimateDiff Keyframe` | Schedules scale/effect over time | Optional |

## Motion Module Placement

Place motion modules (`.ckpt` or `.safetensors`) in one of:

1. `ComfyUI/custom_nodes/ComfyUI-AnimateDiff-Evolved/models/`
2. `ComfyUI/models/animatediff_models/`
3. Custom path via `extra_model_paths.yaml` (id: `animatediff_models`)

**Recommended for 8 GB:** `mm_sd_v15_v2.ckpt` (~1.7 GB) — the v2 motion module with broad compatibility.

**Models can be renamed** — the system identifies them by content, not filename.

## Motion LoRA (camera/object movement)

Motion LoRAs influence movement style and only work reliably with v2-based motion models (`mm_sd_v15_v2`):

| Motion LoRA | Effect |
|---|---|
| `v2_lora_ZoomIn.ckpt` | Camera zooms in |
| `v2_lora_ZoomOut.ckpt` | Camera zooms out |
| `v2_lora_PanLeft.ckpt` | Camera pans left |
| `v2_lora_PanRight.ckpt` | Camera pans right |
| `v2_lora_TiltDown.ckpt` | Camera tilts down |
| `v2_lora_TiltUp.ckpt` | Camera tilts up |
| `v2_lora_RollingClockwise.ckpt` | Camera rolls clockwise |
| `v2_lora_RollingAnticlockwise.ckpt` | Camera rolls counter-clockwise |

Place in:
1. `ComfyUI/custom_nodes/ComfyUI-AnimateDiff-Evolved/motion_lora/`
2. `ComfyUI/models/animatediff_motion_lora/`

**Source:** [guoyww/animatediff on Hugging Face](https://huggingface.co/guoyww/animatediff)

**Strength:** Default 1.0. Too high can cause artifacts — tune per clip.

**Critical:** Motion LoRAs only work with v2-based motion models. Using them with v1 modules produces no movement.

## Frame Count & Context Options

Motion models have native frame limits:
- **v1:** 24 frames max
- **v2:** 32 frames max

For longer clips, use `Context Options` (sliding context window) to process in segments — theoretically unlimited length.

**Batch size** in Empty Latent Image = frame count. Don't set too high — VRAM and quality degrade with longer animations.

## VRAM & Pascal (8GB) Guidelines

| Setting | VRAM | Notes |
|---|---|---|
| 512×512, 32 frames @ 8 fps | ~5 GB | ✅ Primary on 1070 Ti (`--lowvram`) |
| 512×512, 32 frames @ 8 fps + Motion LoRA | ~5–6 GB | Still safe |
| 768×768 | ~6+ GB | Risky on 8 GB; use `--disable-pinned-memory` |

- **Motion modules are ~1.7 GB** — the dominant VRAM consumer after the base checkpoint.
- ComfyUI dynamic VRAM + async offload handle offloading by default.
- Add `--lowvram` to ComfyUI launch args if switching between many models in one session.
- **Motion LoRA does not affect sampling speed** — values are frozen after model load.

## Recommended Workflow Chain

```
Load Checkpoint (SD 1.5) → AnimateDiff Loader (motion module) → [Load AnimateDiff LoRA] → Apply AnimateDiff Model → Use Evolved Sampling → KSampler → VAE Decode → Video Combine (VHS)
```

**Optional additions:**
- `Context Options` / `View Options` for clips >32 frames
- `Sample Settings` for noise management
- `AnimateDiff Keyframe` + `ControlNet` for targeted animation control

## Known Issues & Mitigations

| Issue | Mitigation |
|---|---|
| No motion in output | Verify motion module is v2-based if using Motion LoRA; check base model is SD 1.5 |
| Motion LoRA not showing in dropdown | Place file in `motion_lora` directory and restart ComfyUI |
| VRAM OOM | Reduce frame count, lower resolution, add `--lowvram` |
| Output looks like still image | Motion module not loaded or not connected to Apply node |
| SDXL incompatibility | Main branch is SD 1.5 only; SDXL needs `sdxl-beta` branch or AnimateDiff-SDXL modules |

## Related Links

- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype Pascal 8GB]]: VRAM and dtype settings for Pascal
- [[comfyui-workflows|ComfyUI workflows]]: Studio workflow templates
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026|Model inventory system]]: Full model inventory for 8GB Pascal
- [[comfyui-rife-frame-interpolation-8gb-pascal-2026|RIFE Frame Interpolation 8GB Pascal]]: Post-processing for smoother AnimateDiff output
- Upstream: [Kosinkadink/ComfyUI-AnimateDiff-Evolved](https://github.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved)
- Motion modules/LoRAs: [guoyww/animatediff on Hugging Face](https://huggingface.co/guoyww/animatediff)
- DeepWiki guide: [Keyframes and Animation Control](https://deepwiki.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved/3.5-keyframes-and-animation-control)
