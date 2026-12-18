# Video Generation Setup Guide

> [!info] Rewritten 2026-11 to match on-disk reality
> ComfyUI is an external install at `D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI`
> (there is no `stable-diffusion/` or `third_party/ComfyUI` tree, and
> `scripts\setup-video-models.bat` does not exist). All models listed below are
> already downloaded — this is a reference, not a setup checklist.

## Overview

Video generation runs through the external ComfyUI instance (`http://127.0.0.1:8188`)
driven by the backend's ComfyUI adapter (`POST /api/integrations/comfyui/generate-video`)
and the WanVideoWrapper / AnimateDiff-Evolved custom nodes.

## What's on disk (verified)

| Model | Location | Size | Role |
|-------|----------|------|------|
| Wan 2.2 TI2V-5B GGUF Q4_K_M | `models/diffusion_models/` | 3.2 GB | Primary 8 GB video model (T2V/I2V, 480p–720p) |
| Wan 2.2 VAE | `models/vae/wan2.2_vae.safetensors` | — | Wan 2.2 decode |
| umt5-xxl text encoder (fp8) | `models/text_encoders/` | — | Wan 2.2 prompt encoding |
| AnimateDiff v2 motion module | `models/animatediff_models/mm_sd_v15_v2.ckpt` | 1.7 GB | SD1.5 motion (`--lowvram` friendly) |
| AnimateDiff v3 motion module | `models/animatediff_models/mm_sd15_v3.safetensors` | 798 MB | Newer motion module |
| SD 1.5 base | `models/checkpoints/v1-5-pruned-emaonly.safetensors` | ~4 GB | AnimateDiff base |
| AnimateDiff motion LoRAs ×8 | `custom_nodes/ComfyUI-AnimateDiff-Evolved/motion_lora/` | ~74 MB each | Camera moves (pan/tilt/zoom/roll) |
| LTX-2B distilled (fp8) | `models/diffusion_models/ltxv-2b-0.9.8-distilled-fp8.safetensors` | 4.5 GB | Fast 768×512 video (~4× Wan speed) |
| Wan 2.1 T2V 1.3B fp16 | `models/diffusion_models/` | ~3 GB | Lightweight fallback |
| Kandinsky5 lite i2v | `models/checkpoints/` | — | Alternate i2v path |
| LatentSync unet (1.5/256) | `LatentSync/checkpoints/latentsync_unet.pt` | 3.24 GB | Lip-sync (audio-driven) |
| LatentSync whisper tiny | `LatentSync/checkpoints/whisper/tiny.pt` | 74 MB | Audio transcription for lip-sync |

**Custom nodes installed:** `ComfyUI-AnimateDiff-Evolved`, `ComfyUI-VideoHelperSuite`,
`ComfyUI-GGUF`, `ComfyUI-WanVideoWrapper`, `ComfyUI-LTX-Video.disabled`, `ComfyUI-Hunyuan3DWrapper`,
`comfyui-feynobg`, `kandinsky`, `ComfyUI-LatentSync`. (`ComfyUI-Manager` is present but disabled.)

**Not on disk (and not runnable on 8 GB anyway):** SVD (needs 12 GB+), Wan 2.2 14B
(needs 24 GB+), Wan 2.5/2.6 (API-only), all closed models.

## Hardware notes (GTX 1070 Ti 8 GB)

- Wan 2.2 5B GGUF is the quality path: Q4_K_M + CPU T5 offload ≈ 6–8 GB at 480p.
- AnimateDiff on SD1.5 stays the fast daily driver; keep `--lowvram` behavior in mind.
- LTX-2B distilled is the speed option for short 768×512 clips.
- ControlNet suite on disk: canny / depth / openpose / lineart / scribble (SD1.5).
- LatentSync 1.5 lip-sync fits at the 8 GB floor (~8 GB VRAM); requires the upstream
  `bytedance/LatentSync` repo cloned to `D:\Backup of Important Data for Windows 11 Upgrade\LatentSync`
  plus local patches (CPU onnxruntime provider, quoted ffmpeg paths).

## Using video generation

```powershell
# Backend is already running on :8004; ComfyUI on :8188
curl -X POST http://localhost:8004/api/integrations/comfyui/generate-video `
  -H "Content-Type: application/json" `
  -d '{ "prompt": "a cat dancing", "steps": 20, "width": 512, "height": 512, "num_frames": 16, "fps": 8 }'
```

Generated videos land under `output/video/` (see `GET /api/outputs/video`).

## LatentSync lip-sync setup

LatentSync 1.5 (audio-driven lip sync, 256²) is installed and enabled but
requires an upstream dependency not bundled in the ComfyUI custom node:

1. **Clone the upstream repo:** `git clone https://github.com/bytedance/LatentSync` →
   `D:\Backup of Important Data for Windows 11 Upgrade\LatentSync` (the exact path
   `ComfyUI-LatentSync/nodes.py` probes at startup).
2. **Checkpoints already installed:** `LatentSync/checkpoints/latentsync_unet.pt`
   (3.24 GB, 1.5/256-res weights) and `LatentSync/checkpoints/whisper/tiny.pt`
   (74 MB).
3. **Wrapper dependencies:** `omegaconf`, `decord`, `insightface`, `onnxruntime`
   (CPU wheel on Windows), `diffusers`, `accelerate`, `imageio`, `soundfile`,
   `opencv-python`, `kornia`, `DeepCache`, `face-alignment`, `ffmpeg-python`
   — install into the ComfyUI Python env before restarting ComfyUI.

**Local patches (will be lost if the repo is re-cloned):**

- `latentsync/utils/face_detector.py` — upstream hardcodes
  `providers=["CUDAExecutionProvider"]`, but this env has CPU-only onnxruntime.
  Patched to probe available providers and use `ctx_id=-1` on CPU.
- `latentsync/utils/util.py::read_video` — ffmpeg shell string had unquoted paths;
  every path on this machine contains spaces (`D:\Backup of Important Data...`),
  causing silent failures. Paths are now quoted.
- `latentsync/pipelines/lipsync_pipeline.py:476` — same unquoted-path bug in the
  final audio+video merge ffmpeg call. All four paths are now quoted.

ComfyUI imports `latentsync.*` modules at startup, so a restart is required
after any patch change before it takes effect.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `CUDA out of memory` | Drop to 512×512 / fewer frames; prefer the 5B GGUF or AnimateDiff over FP16 packs |
| `AnimateDiffLoaderWithContext not found` | `ComfyUI-AnimateDiff-Evolved` is installed — restart ComfyUI |
| Wan 2.2 nodes missing | Requires `ComfyUI-GGUF` + `ComfyUI-WanVideoWrapper` (both installed) |
| ComfyUI unreachable | Start it separately; the backend never auto-starts it |
| LatentSync `IMPORT FAILED` on ComfyUI startup | Upstream `bytedance/LatentSync` repo not cloned to `D:\Backup of Important Data for Windows 11 Upgrade\LatentSync` (path `nodes.py` probes) |
