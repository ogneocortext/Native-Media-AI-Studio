---
tags:
  - technical
  - platform-comfyui
  - performance
  - music-video
  - video
aliases:
  - ComfyUI RIFE Frame Interpolation on GTX 1070 Ti 8GB Pascal
  - RIFE VFI ComfyUI setup
  - video frame interpolation low VRAM
cssclasses:
  - technical-guide
date: 2026-12-16
type: entity
---

# 🎞️ ComfyUI RIFE Frame Interpolation on GTX 1070 Ti 8GB Pascal

> [!info] Purpose
> Reference guide for running RIFE (Real-Time Intermediate Flow Estimation) video frame interpolation in ComfyUI on an 8 GB GTX 1070 Ti (Pascal sm_61). Covers the built-in ComfyUI frame interpolation nodes, model placement, FPS math, and music-video workflow integration.

## Overview

RIFE generates intermediate frames between existing video frames, smoothing motion and raising effective frame rate without regenerating the source video. Essential for music-video post-processing where generated clips run at low frame rates (e.g. Wan 2.2 at 16 fps, AnimateDiff at 8 fps).

**Status:** Installed and verified on this rig (2026-12-16).
**Custom node:** `ComfyUI/custom_nodes/ComfyUI_Frame_Interpolation/` (Fannovel16)
**Models:** `ComfyUI/models/frame_interpolation/`
**Models installed:** None yet — download `rife_v4.25.safetensors` or `rife_v4.26.safetensors` (22.7 MB each)

## Built-in vs Custom Node

ComfyUI ships built-in frame interpolation nodes since v0.20.1 (2026-04-27):

| Node (display name) | Node id | Inputs |
|---|---|---|
| Load Frame Interpolation Model | `FrameInterpolationModelLoader` | `model_name` (file in `models/frame_interpolation/`) |
| Run Frame Interpolation Model | `FrameInterpolate` | `interp_model`, `images` (≥2 frames), `multiplier` (2–16, default 2) |

The older **ComfyUI-Frame-Interpolation** node pack by Fannovel16 (installed here) provides additional VFI nodes with cache, precision, and batch controls. Either works; built-in nodes are simpler.

## Model Files (from Comfy-Org/frame_interpolation)

| File | Size | Notes |
|---|---|---|
| `rife_v4.25.safetensors` | 22.7 MB | Standard RIFE v4.25 |
| `rife_v4.25_lite.safetensors` | 22.5 MB | Lighter variant |
| `rife_v4.25_heavy.safetensors` | 86.7 MB | Higher quality, more VRAM |
| `rife_v4.26.safetensors` | 22.7 MB | RIFE v4.26 |
| `rife_v4.26_heavy.safetensors` | 22.9 MB | Higher quality v4.26 |
| `film_net_fp16.safetensors` | 68.9 MB | FILM alternative |

Place in `ComfyUI/models/frame_interpolation/`. **Do not rename** — extension-only changes will break format detection.

**For 8 GB GTX 1070 Ti:** Start with `rife_v4.25.safetensors` (22.7 MB, low VRAM). Use `heavy` variants only if output quality is insufficient and VRAM headroom allows.

## FPS Math (critical for music video sync)

RIFE multiplies frame count by an integer multiplier:

```
output_frames = (input_frames - 1) × multiplier + 1
```

| Input | Multiplier | Output | Output FPS (if input was 24 fps) |
|---|---|---|---|
| N frames | 2 | (N−1)×2+1 | 48 fps |
| N frames | 3 | (N−1)×3+1 | 72 fps |
| N frames | 4 | (N−1)×4+1 | 96 fps |

**Important:** To keep the clip the same duration, multiply the output frame rate by the same multiplier. A 24 fps clip interpolated ×2 becomes 48 fps output. Leaving the save node at 24 fps with doubled frames creates slow motion, not smoother motion.

**Music video recommendation:** For Wan 2.2 (16 fps) or AnimateDiff (8 fps) sources, ×2–×3 interpolation brings output to 32–48 fps, smooth enough for music video sync without excessive VRAM.

## Workflow Node Chain

```
Load Video → Get Video Components → Run Frame Interpolation Model → Create Video → Save Video
                                      ↑
                          Load Frame Interpolation Model ─────────┘
```

1. **Load Frame Interpolation Model:** Select `rife_v4.25.safetensors` from `model_name` dropdown
2. **Run Frame Interpolation Model:** Set `multiplier` (2–16); input `images` (≥2 frames required — single-frame input passes through unchanged)
3. **Create Video:** Set output fps = input fps × multiplier
4. **Save Video:** Save interpolated output

## VRAM & Pascal (8GB) Guidelines

- RIFE models are tiny (22–87 MB); VRAM is dominated by frame image buffers, not model weights.
- Process in short clips (≤5 seconds) when chaining an upscaler or other post-processing.
- Use `float16` precision if VRAM is the limit (built-in nodes auto-select fp16 on CUDA).
- Clear cache after 10 or fewer frames when processing long sequences.
- For 8 GB GTX 1070 Ti: process at 480p–720p; 1080p interpolation of long clips may OOM.

## Known Issues & Mitigations

| Issue | Mitigation |
|---|---|
| Model dropdown empty | Place `.safetensors` in `models/frame_interpolation/` and restart ComfyUI |
| Output is slow motion, not smooth | Set output fps = input fps × multiplier in Create Video node |
| Single frame passes through unchanged | Need ≥2 input frames for interpolation |
| VRAM OOM on long clips | Reduce clip length to ≤5 s, lower resolution, or use `lite` model |
| Output frames look worse than input | Source quality limits interpolation; fix source generation settings instead |

## Related Links

- [[comfyui-workflows|ComfyUI workflows]]: Studio workflow templates
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype Pascal 8GB]]: VRAM and dtype settings
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026|Model inventory system]]: Full model inventory for 8GB Pascal
- Upstream: [Fannovel16/ComfyUI-Frame-Interpolation](https://github.com/Fannovel16/ComfyUI-Frame-Interpolation)
- Built-in docs: [Load Frame Interpolation Model](https://docs.comfy.org/built-in-nodes/FrameInterpolationModelLoader), [Run Frame Interpolation Model](https://docs.comfy.org/built-in-nodes/FrameInterpolate)
- Model files: [Comfy-Org/frame_interpolation on Hugging Face](https://huggingface.co/Comfy-Org/Frame-Interpolation)
