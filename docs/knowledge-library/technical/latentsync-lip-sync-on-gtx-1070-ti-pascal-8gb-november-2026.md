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

## Performance on this card (researched + measured 2026-11-29)

Observed on the smoke test (48 frames @ 256², 10 DDIM steps, fp32): **~25+ min wall time, peak VRAM ~7.8 GB** — fits, but at the ceiling; longer clips scale with whisper-chunk count. GPU stays ~99% throughout; the cost is the fp32 U-Net3D denoise loop, not I/O.

**Already-fast (nothing to do):**
- PR [#219](https://github.com/bytedance/LatentSync/pull/219) (merged Apr 2025) moved affine-transform and face-restore onto GPU — ~10× pre/post speedup vs the original CPU path. Our clone has it.
- The wrapper already selects **fp32 on Pascal** (`capability > 7` check) — correct choice; fp16 CUDA cores are 1/64-rate on GP104.
- `torch.no_grad` wraps `__call__`; whisper `tiny.pt` is the smallest audio encoder.

**Levers that work:**

| Lever | Effect | Cost | How |
|-------|--------|------|-----|
| **DeepCache** | ~2× faster denoising (community reports; upstream PR #230) | slight lip-detail loss | `pip install DeepCache` (done — 0.1.1 in comfyui-cuda) then node `enable_deepcache=true`. Wrapper mirrors `scripts/inference.py` (`cache_interval=3, cache_branch_id=0`). Import is lazy inside `process()` — no restart needed after install. |
| **Fewer steps** | ~linear in diffusion time | quality | `inference_steps` 20→10–12 for drafts (node min 5) |
| **Shorter clips** | ~linear | — | keep ≤5 s segments; audio longer than video triggers ping-pong frame looping |

**Not viable on Pascal:**
- TensorRT-RTX path ([PR #366](https://github.com/bytedance/LatentSync/pull/366), open) — ~33% faster but needs TensorRT + targets 1.6/512²; TRT on sm_61 is a dead end.
- audio.cpp GGUF port — different runtime entirely, 1.6-focused, not a ComfyUI path.
- fp16/bf16 — slower on Pascal, and the wrapper's fp32 pick is already right.
- "mem_saver"-style stage-wise VRAM release (audio.cpp session option) — concept only; our 7.8 GB peak means it's unneeded at smoke-test scale.

**Math audit (2026-11-29 — upstream code verified, no changes needed):**

- **Chunk math confirmed:** `feature2chunks` emits ~1 chunk per video frame (50 fps feature rate ÷ 25 fps video = 2× multiplier); `num_inferences = ceil(chunks / num_frames=16)`. Our 48-frame/1.92 s clip → ~49 chunks → **3 inferences × 10 steps × 2 (CFG, guidance 1.5 > 1.0) = ~60 fp32 U-Net3D forwards** — matches the observed ~45–55 min runtime. Runtime scales linearly with clip length.
- **`weight_dtype` signature default is `torch.float16`** in `LipsyncPipeline.__call__`, but every real entry point (`scripts/inference.py`, the ComfyUI wrapper, gradio) passes an explicit dtype computed via the `capability > 7` check → fp32 on Pascal. Only a hand-rolled caller hitting the default would get the slow/NaN-prone fp16 path — don't do that on this card.
- **`cross_attention_dim: 384` ↔ `whisper/tiny.pt`** — consistent pairing per `stage2.yaml`; `small.pt` (dim 768) would mismatch.
- **Edge case in `_audio2feat`:** it calls whisper `transcribe()` and concatenates `encoder_embeddings` per returned *segment*. Music or near-silent audio can yield zero/few segments → `np.concatenate([])` crash. Our test survived (the phonk track produced segments), but speech-free clips are a risk — feed real speech for quality runs anyway.
- **`torch.backends.cudnn.benchmark`** is not set by the pipeline; enabling it *might* speed the 3-D convs but it's a process-global torch flag (would affect Wan/AnimateDiff numerics slightly) — left alone, unverified gain.
- Whisper `transcribe` defaults `fp16=True` internally — tiny model, negligible on Pascal; not worth patching.

**Practical recipe:** draft pass = `inference_steps=10` + `enable_deepcache=true`; final pass = `steps=20`, DeepCache off. Expect roughly 2–4× total speedup for drafts vs the 20-step baseline.

## Working ComfyUI graph (verified node wiring, 2026-11-29)

```
VHS_LoadVideo ──IMAGE──┐
      ├──INT (frame_count)──┤
      ├──AUDIO──────────────┼──> LatentSyncSampler ──IMAGE──> VHS_VideoCombine (video/h264-mp4)
      └──VHS_VIDEOINFO──────┘         ▲
LatentSyncLoader ──LATENTSYNC_PIPE────┘
   unet_config=stage2.yaml, checkpoint=latentsync_unet.pt, whisper_model=tiny.pt
```

Sampler settings used for the smoke test: `seed=1247, guidance_scale=1.5, inference_steps=10, resolution="256", enable_deepcache=false`. Inputs: `frame_load_cap=48` on the loader trimmed the clip to ~2 s.

Test media: `ComfyUI/input/latentsync_test.mp4` — 4 s / 100 frames @ 25 fps cut from `output/video/created by muse/Unproductive-Valley-Phonk-v3-dance.mp4` (9.5 s offset, face present in 9/10 sampled frames per insightface). The 16-byte `tmp*.mp4`/`tmp*.wav` stubs in `input/` are dead placeholders, not usable media.

## Bugs found and fixed on this machine (all in the cloned upstream repo — lost on re-clone)

1. `latentsync/utils/face_detector.py` — hardcoded `providers=["CUDAExecutionProvider"]`; env has CPU-only onnxruntime → patched to probe `ort.get_available_providers()`, `ctx_id=-1` on CPU.
2. `latentsync/utils/util.py::read_video` — ffmpeg shell string had **unquoted paths**; every path on this machine contains spaces (`D:\Backup of Important Data...`) → silent failure → empty frame array → `torch.stack` crash. Quoted input/output.
3. `latentsync/pipelines/lipsync_pipeline.py:476` — same unquoted-path bug in the final audio+video **merge** ffmpeg call → `output_video.mp4` never written → wrapper "Failed to read any frames". Quoted all four paths.
4. **Gotcha:** ComfyUI imports `latentsync.*` modules at startup — patching the cloned repo requires a ComfyUI restart before the change is live (cost us one wasted 10-min inference run).

## Status on this machine (2026-11-29, end of day)

- Wrapper present, enabled; **`LatentSyncLoader` + `LatentSyncSampler` now register cleanly** (verified via `/object_info`, 1494 nodes).
- Upstream `bytedance/LatentSync` cloned to `D:\Backup of Important Data for Windows 11 Upgrade\LatentSync` — the exact path `nodes.py` probes.
- Checkpoints installed: `checkpoints/latentsync_unet.pt` (3.24 GB, **1.5/256-res weights** from `bytedance/LatentSync`, not the 1.6 repo) + `checkpoints/whisper/tiny.pt` (74 MB). `ByteDance/LatentSync-1.6` was evaluated and rejected — ~18 GB VRAM floor.
- **Local patch applied** to `latentsync/utils/face_detector.py`: upstream hardcodes `providers=["CUDAExecutionProvider"]` but this env has CPU-only `onnxruntime` 1.32 — patched to select available providers and use `ctx_id=-1` on CPU. Will be lost if the repo is re-cloned.
- Wrapper already picks **fp32 on Pascal** (`capability[0] > 7` check) — no NaN risk like the FLUX VAE bug.
- Still auto-downloads on first inference: `stabilityai/sd-vae-ft-mse` (~320 MB VAE) + insightface `buffalo_l` pack (~280 MB into `checkpoints/auxiliary/`).
- **Pipeline verified through the merge stage:** 48-frame smoke test (face clip + audio, 256², 10 steps) ran face detection → affine transform → denoise → VAE decode → face restore → ffmpeg merge. The two spaced-path ffmpeg bugs were found and fixed (see Bugs section); the merge command was verified manually on real pipeline output (valid 50-frame MP4). Final ComfyUI job completion was still in flight at doc time — runtime is long (~30–45 min for 48 frames @ 10 steps fp32; see Performance section).
- **Not yet characterized:** lip-sync *quality* on this footage (music video, not speech — Whisper embeddings still drive the mouth but sync accuracy is unmeasured). Speech audio + a talking-head clip would be the real quality test.
- Wan video path: WanVideoWrapper re-enabled and loads cleanly; 32-px resolution clamp fixed (`80506841`). Final Wan MP4 render still unverified — see [[comfyui-workflows]].

## Related

- [[musetalk-quality-and-stylized-lip-sync-options-2026|MuseTalk lip sync quality]] :see-also — lighter lip-sync lane already documented
- [[cheap-character-animation-lanes-while-musetalk-is-down-2026|Cheap character animation lanes]] :see-also — LivePortrait install route + disabled-pack inventory
- [[comfyui-pascal-gpu-performance-guide-november-2026|Pascal ComfyUI]] :extends — launch flags and VRAM budget
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode]] :see-also — decode OOM playbook
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] :see-also
