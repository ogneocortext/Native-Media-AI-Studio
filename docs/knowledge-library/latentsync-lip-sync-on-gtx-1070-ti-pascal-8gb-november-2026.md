---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
aliases:
  - LatentSync lip sync Pascal 8GB
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> LatentSync (ByteDance audio-driven lip-sync) on GTX 1070 Ti / 8 GB VRAM / Pascal sm_61, dated November 2026. Covers what LatentSync is, the 1.5-vs-1.6 VRAM cliff, the ComfyUI wrapper's hidden upstream-repo requirement (the reason it currently fails to import on this machine), model files needed, and honest fit verdicts for this card. Figures from the ByteDance repo README, ComfyUI wrapper docs, and community reports; re-check before downloading multi-GB checkpoints.

---

## What LatentSync is

ByteDance's end-to-end lip-sync model: audio → Whisper mel-spectrogram embedding → cross-attention into a Stable-Diffusion-derived U-Net that edits only the mouth region of each frame. No intermediate motion representation — it directly models audio-visual correlation in latent space. Trained with TREPA + LPIPS + SyncNet losses.

Two released versions, same code:

| Version | Training res | Inference VRAM (official) | Config | Verdict on 8 GB Pascal |
|---------|---------------|---------------------------|--------|------------------------|
| **LatentSync 1.5** (2025-03) | 256²-centric | **~8 GB minimum** | `configs/unet/stage2.yaml` family | ⚠️ Fits at the floor only |
| **LatentSync 1.6** (2025-06) | 512² | **~18 GB minimum** | `configs/unet/stage2_512.yaml` | ❌ Does not fit |

1.6 is "just" 1.5 retrained at 512² to fix blurry teeth/mouth — same architecture. On this card, **1.5 is the only viable version**, and it leaves essentially zero headroom: ~8 GB minimum on a card with ~6.6 GB effective VRAM after WDDM reservation. Real-world fit is doubtful without aggressive offload; treat as experimental.

## Why the ComfyUI node currently fails to import

`ComfyUI/custom_nodes/ComfyUI-LatentSync` (community wrapper by `lvqunx`) **is installed and enabled**, but ComfyUI logs `IMPORT FAILED` on every startup:

```
RuntimeError: Could not locate LatentSync source directory.
Please ensure LatentSync is installed.
```

The wrapper is **not self-contained**. `nodes.py` requires a separate clone of the upstream ByteDance repo at one of:

1. `/workspace/LatentSync` (Linux path — useless here)
2. `<parent-of-ComfyUI>/LatentSync` → on this machine `D:\Backup of Important Data for Windows 11 Upgrade\LatentSync`

It validates by checking `<root>/latentsync/` is a directory, then inserts the root into `sys.path` so `from latentsync.models.unet import UNet3DConditionModel` and `from latentsync.pipelines.lipsync_pipeline import LipsyncPipeline` resolve.

The `latentsync/` folder *bundled inside the wrapper* is **incomplete** — it has `pipelines/`, `utils/`, `whisper/`, `trepa/`, `data/` but **no `models/` and no `__init__.py`**, so it cannot satisfy the import even if pointed at. The upstream clone is mandatory.

## What a working install needs

1. **Upstream repo:** `git clone https://github.com/bytedance/LatentSync` → `D:\Backup of Important Data for Windows 11 Upgrade\LatentSync` (exact path the wrapper probes).
2. **Wrapper deps** (`custom_nodes/ComfyUI-LatentSync/requirements.txt`): omegaconf, decord, insightface, onnxruntime (CPU wheel on Windows — the `onnxruntime-gpu` pin is Linux-only), diffusers, accelerate, imageio, soundfile, opencv-python, kornia, DeepCache, face-alignment, ffmpeg-python. Plus the upstream repo's own `requirements.txt`.
3. **Checkpoints** (HF `bytedance/LatentSync`, into `<repo>/checkpoints/`):
   - `latentsync_unet.pt` (~1.5–5 GB depending on version)
   - `whisper/tiny.pt` (~72 MB)
   - `auxiliary/` — face detector + related ONNX models
4. **Use `stage2.yaml` (256²) config**, not the README's `stage2_512.yaml` recommendation — 512² is the 1.6 path and needs ~18 GB.

## Pascal-specific risks

- **VRAM floor:** ~8 GB official minimum vs ~6.6 GB effective — expect OOM unless the pipeline offloads; DeepCache (in requirements) is the intended lever but costs quality.
- **FP16 is 1/64th FP32 on GP104** — if the pipeline defaults to fp16 it will be *slow*, not fast; fp32 may actually be quicker. Verify dtype behavior on first run.
- **CPU-heavy front-end:** insightface/face-alignment/ONNX face detection runs per frame batch; on this machine CPU is shared with everything else.
- **Speed expectation:** even on datacenter GPUs LatentSync is minutes-per-clip; on Pascal expect tens of minutes for short clips. Fine for offline pipeline use, not interactive.

## Alternatives worth knowing

| Option | Fit on 8 GB | Notes |
|--------|-------------|-------|
| **LatentSync 1.5 via this wrapper** | ⚠️ Floor | Needs upstream clone + checkpoints; unverified on Pascal |
| `GuardSkill/ComfyUI-LatentSyncEnhanced` | ❌ targets 1.6/24 GB | Self-contained (bundles latentsync lib), OOM chunking, ComfyUI-standard model path — but built for 24 GB cards |
| `ShmuelRonen/ComfyUI-LatentSyncWrapper` | ⚠️ claims ~4 GB base | Different wrapper, same upstream requirement |
| **MuseTalk** | ✅ already documented | See [[musetalk-quality-and-stylized-lip-sync-options-2026]] — lighter lane, quality trade-offs known |
| **LivePortraitKJ** | ⚠️ | From [[cheap-character-animation-lanes-while-musetalk-is-down-2026]] — animation lane, not true lip-sync |

## Status on this machine (2026-11-29, end of day)

- Wrapper present, enabled; **`LatentSyncLoader` + `LatentSyncSampler` now register cleanly** (verified via `/object_info`, 1494 nodes).
- Upstream `bytedance/LatentSync` cloned to `D:\Backup of Important Data for Windows 11 Upgrade\LatentSync` — the exact path `nodes.py` probes.
- Checkpoints installed: `checkpoints/latentsync_unet.pt` (3.24 GB, **1.5/256-res weights** from `bytedance/LatentSync`, not the 1.6 repo) + `checkpoints/whisper/tiny.pt` (74 MB). `ByteDance/LatentSync-1.6` was evaluated and rejected — ~18 GB VRAM floor.
- **Local patch applied** to `latentsync/utils/face_detector.py`: upstream hardcodes `providers=["CUDAExecutionProvider"]` but this env has CPU-only `onnxruntime` 1.32 — patched to select available providers and use `ctx_id=-1` on CPU. Will be lost if the repo is re-cloned.
- Wrapper already picks **fp32 on Pascal** (`capability[0] > 7` check) — no NaN risk like the FLUX VAE bug.
- Still auto-downloads on first inference: `stabilityai/sd-vae-ft-mse` (~320 MB VAE) + insightface `buffalo_l` pack (~280 MB into `checkpoints/auxiliary/`).
- **Not yet verified:** an actual end-to-end lip-sync run. The open question is VRAM — fp32 UNet (~3.4 GB) + VAE + activations on ~6.6 GB effective. If it OOMs, options are DeepCache, shorter clips, or accepting CPU offload slowness.
- Wan video path re-verified same day (WanVideoWrapper re-enabled, 32-px clamp fix `80506841`); see [[comfyui-workflows]].

## Related

- [[musetalk-quality-and-stylized-lip-sync-options-2026|MuseTalk lip sync quality]] :see-also — lighter lip-sync lane already documented
- [[cheap-character-animation-lanes-while-musetalk-is-down-2026|Cheap character animation lanes]] :see-also — LivePortrait install route + disabled-pack inventory
- [[comfyui-pascal-gpu-performance-guide-november-2026|Pascal ComfyUI]] :extends — launch flags and VRAM budget
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode]] :see-also — decode OOM playbook
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] :see-also
