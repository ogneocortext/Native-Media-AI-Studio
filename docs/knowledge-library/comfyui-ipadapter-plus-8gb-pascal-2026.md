---
tags:
  - technical
  - platform-comfyui
  - performance
  - ai
  - music-video
aliases:
  - ComfyUI IP-Adapter Plus on GTX 1070 Ti 8GB Pascal
  - IP-Adapter Plus 8GB VRAM guide
  - style conditioning ComfyUI low VRAM
cssclasses:
  - technical-guide
date: 2026-12-16
type: entity
---

# 🖼️ ComfyUI IP-Adapter Plus on GTX 1070 Ti 8GB Pascal

> [!info] Purpose
> Reference guide for running the cubiq/ComfyUI_IPAdapter_plus custom node on an 8 GB GTX 1070 Ti (Pascal sm_61) within the Native Media AI Studio stack. Covers model/encoder pairing, VRAM management, weight settings, and known constraints on Pascal hardware.

## Overview

IP-Adapter Plus is a custom node pack that conditions Stable Diffusion generation with a reference image — style transfer, character consistency, or composition guidance without training a LoRA. It is the primary path for keeping a consistent look across music-video frames on 8 GB VRAM.

**Status:** Installed and verified on this rig (2026-12-16).
**Location:** `ComfyUI/custom_nodes/ComfyUI_IPAdapter_plus/`
**Models:** `ComfyUI/models/ipadapter/`
**Image encoders:** `ComfyUI/models/clip_vision/`

## Model + Encoder Pairing (critical)

IP-Adapter files and image encoders must be matched correctly — mismatched pairs fail with `size mismatch` errors:

| Unified Loader preset | SDXL adapter file | CLIP Vision encoder |
|---|---|---|
| `STANDARD (medium strength)` | `ip-adapter_sdxl_vit-h.safetensors` | `CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors` |
| `PLUS (high strength)` | `ip-adapter-plus_sdxl_vit-h.safetensors` | `CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors` |
| `VIT-G (medium strength)` | `ip-adapter_sdxl.safetensors` | `CLIP-ViT-bigG-14-laion2B-39B-b160k.safetensors` |

**Rule:** Do not mix `plus` adapter with `bigG` encoder, or plain `ip-adapter_sdxl` with `ViT-H` encoder. Both produce `proj.weight` size-mismatch errors.

**Note:** The upstream pack was marked "maintenance only" as of 2025-04-14, but loads cleanly on ComfyUI v0.46.0 (verified 2026-11-24). No additional packages required.

## VRAM & Pascal (8GB) Guidelines

- **IP-Adapter checkpoints are ~100–850 MB** (adapter weights only, not a full model).
- The **image encoder** (ViT-H ~2.5 GB or bigG ~1.8 GB) is the dominant VRAM consumer.
- For 8 GB GTX 1070 Ti: prefer **ViT-H + PLUS adapter** (~3.5 GB combined) over bigG (~2.6 GB + adapter).
- ComfyUI dynamic VRAM + async offload handle offloading by default; no `--lowvram` flag needed unless switching between many models.
- If switching between IP-Adapter and other checkpoints in one session, add `--disable-pinned-memory` to ComfyUI launch args.
- **Avoid stacking two IP-Adapter instances** in one workflow — measured VRAM jumps from ~7.9 GB to ~11.6 GB with two adapters (cubiq/ComfyUI_IPAdapter_plus#592). Reuse the same `ipadapter` pipeline output via the Unified Loader instead.

## Recommended Settings

| Parameter | Recommended value | Notes |
|---|---|---|
| `weight` | 0.8 (start) | Range -1 to 5; higher = more reference influence |
| `weight_type` | `linear` | Default; `ease-in` weights input blocks more |
| `combine_embeds` | `concat` | Use `average` for multiple reference images on low-spec GPU |
| `start_at` / `end_at` | 0.0 / 1.0 | Full interval; use 0.3+ for light conditioning |
| `embeds_scaling` | `V only` | Small impact on text-prompt interaction |

**Weight behavior (measured 2026-11):** At weight 0.25, reference style/subject transfers lightly. At 1.0, the output closely matches the reference but may ignore text prompt details. `style transfer (SDXL)` weight type transfers style only, not content — works with SDXL only.

## Reference Image Rules

- **Use square images.** Non-square images are center-cropped to 224×224 by the CLIP vision encoder (ComfyUI 0.41.0+).
- Full-body shots make facial features small; use upper-body crops when transferring face/hair detail.
- Unintended background elements (e.g. flooring, sky at frame edges) can leak into output as style features.

## Known Issues & Mitigations

| Issue | Mitigation |
|---|---|
| Pack is "maintenance only" | Verified working on ComfyUI v0.46.0 without extra packages; monitor for breakage on ComfyUI version bumps |
| `proj.weight` size mismatch | Match adapter + encoder preset pair per table above |
| VRAM exhaustion | Use `average` for multiple images; avoid stacking two IP-Adapters; add `--disable-pinned-memory` |
| Reference detail not transferring | Raise weight toward 1.0; use upper-body reference crops |

## Related Links

- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype Pascal 8GB]]: VRAM and dtype settings for Pascal
- [[comfyui-workflows|ComfyUI workflows]]: Studio workflow templates
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026|Model inventory system]]: Full model inventory for 8GB Pascal
- Upstream: [cubiq/ComfyUI_IPAdapter_plus](https://github.com/cubiq/ComfyUI_IPAdapter_plus)
- Model files: [h94/IP-Adapter on Hugging Face](https://huggingface.co/h94/IP-Adapter)
