---
tags:
  - technical
  - platform-comfyui
  - performance
  - music-video
  - ai
aliases:
  - ComfyUI CodeFormer Face Restoration on GTX 1070 Ti 8GB Pascal
  - CodeFormer facerestore_cf setup
  - face restoration ComfyUI 8GB
cssclasses:
  - technical-guide
date: 2026-12-16
type: entity
---

# 👤 ComfyUI CodeFormer Face Restoration on GTX 1070 Ti 8GB Pascal

> [!info] Purpose
> Reference guide for running the mav-rik/facerestore_cf CodeFormer face restoration custom node in ComfyUI on an 8 GB GTX 1070 Ti (Pascal sm_61). Covers model placement, fidelity settings, face detector selection, and workflow integration.

## Overview

CodeFormer is a blind face restoration model (codebook lookup transformer) that sharpens blurry, low-resolution, or artifacted faces in images — post-processing only, not face swapping or diffusion re-generation. Ideal for cleaning up faces in generated music-video frames after upscaling or face-swap steps.

**Status:** Installed and verified on this rig (2026-12-16).
**Custom node:** `ComfyUI/custom_nodes/ComfyUI_CodeFormer/` (mav-rik/facerestore_cf)
**Model:** `ComfyUI/models/facerestore_models/codeformer.pth` (376 MB, downloaded 2026-12-16)
**Face detectors:** Auto-download to `ComfyUI/models/facedetection/` on first use

## Node Types

| Node | Purpose | Key inputs |
|---|---|---|
| `FaceRestoreModelLoader` | Loads a restoration model (CodeFormer or GFPGAN) into memory | `model_name` (dropdown from files in `models/facerestore_models/`) |
| `FaceRestoreCFWithModel` | Detects faces, runs restoration, pastes back into image | `facerestore_model`, `image`, `facedetection`, `codeformer_fidelity` |

## Model Placement (manual — required)

The pack does **not** auto-download restoration models. You must place them manually:

| Model | Source | Path | Size |
|---|---|---|---|
| `codeformer.pth` | [sczhou/CodeFormer v0.1.0](https://github.com/sczhou/CodeFormer/releases/download/v0.1.0/codeformer.pth) | `models/facerestore_models/` | ~376 MB ✅ installed |
| `GFPGANv1.4.pth` | [TencentARC/GFPGAN v1.3.4](https://github.com/TencentARC/GFPGAN/releases/download/v1.3.4/GFPGANv1.4.pth) | `models/facerestore_models/` | ~338 MB |

**Critical:** The `model_name` dropdown in `FaceRestoreModelLoader` only populates from files present at ComfyUI startup. Add models, then restart ComfyUI before the dropdown shows them.

Face detection models (`detection_Resnet50_Final.pth`, `yolov5l-face.pth`, etc.) auto-download to `models/facedetection/` on first use — no manual download needed.

## Fidelity Setting (codeformer_fidelity)

The fidelity dial controls how aggressively CodeFormer changes the face:

| Value | Effect | Best for |
|---|---|---|
| `0.0` | High restoration — changes more | Badly damaged faces |
| `0.5` | Medium restoration (default) | General face cleanup |
| `1.0` | Low restoration — preserves more original | Minor cleanup, preserve identity |

**Rule of thumb:** Start at 0.7 for photos of known people. Go to 0.5 if the face still looks soft. Go lower only when faces are badly damaged — expect the model to "guess" more of the facial structure.

## Face Detector Selection

| Detector | Accuracy | Speed | Best for |
|---|---|---|---|
| `retinaface_resnet50` | High | Slower | General-purpose default |
| `retinaface_mobile0.25` | Medium | Faster | Batch processing |
| `YOLOv5l` | High | Medium | Odd angles, partial occlusion |
| `YOLOv5n` | Medium | Fastest | Small faces, wide shots |

If a face isn't found, try a different detector — each catches different angles and occlusions.

## VRAM & Pascal (8GB) Guidelines

- **CodeFormer model:** ~376 MB weights — negligible VRAM impact.
- The restoration runs in **pixel space** (after VAE decode), not latent space — place CodeFormer nodes **after** the VAE Decode node in text-to-image workflows.
- Face detection adds a small VRAM overhead; use `retinaface_mobile0.25` or `YOLOv5n` for batch processing.
- Process frames individually or in small batches; CodeFormer does not benefit from large batch sizes on Pascal.

## Workflow Node Chain

```
Load Image → FaceRestoreModelLoader → FaceRestoreCFWithModel → Save Image
                                      ↑
                              (connect model output to facerestore_model)
```

**For text-to-image integration:** Attach CodeFormer **after VAE Decode** — CodeFormer works on pixel-space images, not latents.

## Known Issues & Mitigations

| Issue | Mitigation |
|---|---|
| `model_name` dropdown empty | Place `codeformer.pth` in `models/facerestore_models/` and restart ComfyUI |
| Face not found at all | Try a different `facedetection` option (YOLOv5l/yolov5n vs retinaface_resnet50) |
| Node red / "not found" | Install facerestore_cf custom node — Manager's "install missing nodes" doesn't always catch the full dependency chain |
| Body/background stays blurry | CodeFormer only restores faces — expected; upscale separately if needed |
| `cv2 not found` error | Run `install.bat` from the custom node folder (not just git clone) |

## Related Links

- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype Pascal 8GB]]: VRAM and dtype settings for Pascal
- [[comfyui-workflows|ComfyUI workflows]]: Studio workflow templates
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026|Model inventory system]]: Full model inventory for 8GB Pascal
- Upstream: [mav-rik/facerestore_cf](https://github.com/mav-rik/facerestore_cf)
- Original: [sczhou/CodeFormer](https://github.com/sczhou/CodeFormer)
- Model weights: [codeformer.pth v0.1.0](https://github.com/sczhou/CodeFormer/releases/download/v0.1.0/codeformer.pth)
