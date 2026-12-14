---
tags:
  - technical
  - platform-comfyui
aliases:
  - ComfyUI Workflows
  - Custom Workflows
  - ComfyUI Integration
cssclasses:
  - technical-guide
date: 2026-09-29
type: entity
---

# 🎨 ComfyUI Workflows

> **Anti-patterns:** generation work here follows [[media-anti-patterns-2026]] — the canonical slop list: the brief discipline, the per-medium patterns, and the grading checklist live there only; nothing is copied here.

> **Currency (2026-11-07):** "Primary video for 8GB" below is a hardware-niche call for this studio's Pascal card (AnimateDiff's ecosystem-wide status is now legacy/niche; the general open center is Wan 2.x / HunyuanVideo 1.5). Sora, mentioned in older comparisons, was discontinued in 2026.

> [!info] Scope
> Custom ComfyUI workflows for music video production.
> Covers image generation, video generation, and 3D model creation.

> [!note] Code Integration
> This document covers ComfyUI workflows (JSON definitions, models, nodes). For the **code integration** — how the backend talks to ComfyUI, the adapter, and API routes — see [[agent-code-authoring-quick-reference-2026]] §1 (backend API endpoints) and §7 (where code lives). The ComfyUI adapter lives in `packages/backend/app/adapters/comfyui.py`; API routes live in `packages/backend/app/api/comfyui.py` and `packages/backend/app/api/integrations_comfyui.py`.

---

## System Overview

> [!note] ComfyUI Instance
>
> - **Location:** `D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI`
> - **Port:** 8188
> - **API:** REST API for programmatic control
> - **MCP Integration:** Available via `comfyui-mcp`

---

## Model Inventory — Updated Sep 2026 (8GB GTX 1070 Ti capped)

> **Nov 2026 update**: ComfyUI models folder cleaned (2026-11-12): removed 9.6 GB of `.incomplete` partial downloads from `.cache/huggingface/download/` and 3.6 GB exact duplicate (`hunyuan3d-2mini` turbo variant). **Total freed: 13.2 GB**. Post-cleanup models folder: **131.9 GB** (was 145.1 GB). Largest subfolders: `text_encoders` 45.1 GB, `checkpoints` 30.4 GB, `diffusion_models` 26.0 GB, `unet` 20.4 GB, `vae` 9.2 GB, `controlnet` 6.7 GB.

### Image checkpoints and LoRAs — live inventory 2026-12-12

Read live from the running backend on 2026-12-12 (`GET /api/integrations/comfyui/checkpoints`, `GET /api/integrations/comfyui/loras`). This table is the record to check before sending anyone to the filesystem: reference size is the publisher's file, on-disk status says what has actually been verified here.

| File | Family | Role | Reference size | On-disk status |
|---|---|---|---|---|
| `Illustrious-XL-v2.0.safetensors` | SDXL anime | Uncensored-capable image lane (canary candidate) | **6.94 GB** (publisher file; consistent across Hugging Face listings, checked 2026-12-12) | **CLEARED 2026-12-13.** The identical-payload A/B ran: `animagine-xl-4.0` produced the same mush, and a `--force-fp32` run on this file (2026-12-13) mushed too. The file is not the cause; the fault is in the shared runtime path. Full investigation state: see the silent-quality-degradation section of `comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026.md`. |
| `animagine-xl-4.0.safetensors` | SDXL anime | Primary image lane (settled, see below) | SDXL full-checkpoint class | Installed; the 2026-12-13 A/B control arm — produced the same mush as Illustrious, clearing both files |
| `v1-5-pruned-emaonly.safetensors` | SD 1.5 | AnimateDiff base | 4.3 GB | Audited on-disk 2026-09-22 |
| `triposr.ckpt` | 3D reconstruction | NOT an image checkpoint — excluded from the image selector by the `is_image_checkpoint()` keyword filter; lives in `checkpoints/` because `gen3d_service.py` references it by exact path | 1.6 GB | Audited on-disk (see Nov 2026 notes) |
| `sd3.5_large_turbo-Q4_0.gguf` | GGUF UNet | Draft / general-quality lanes via the GGUF graph | **4.5 GB** | On disk, verified 2026-12-13 |
| `flux1-dev-Q4_0.gguf` | GGUF UNet | Draft / general-quality lanes via the GGUF graph | **6.8 GB** | On disk, verified 2026-12-13 |
| `flux1-schnell-Q4_0.gguf` | GGUF UNet | Draft / general-quality lanes via the GGUF graph | **6.8 GB** | On disk, verified 2026-12-13 |
| `flux-2-klein-4b-Q4_K_M.gguf` | GGUF UNet | Compact draft lane via the dedicated Flux2 Klein graph (app-wired 2026-12-13, T-PLT-163) | **2.6 GB** | On disk, verified 2026-12-13 — 512² t2i completed in ~73 s incl. cold loads; TE `qwen3vl_4b_int8_convrot.safetensors` + VAE `flux2-vae.safetensors`. Note: this is **FLUX.2** Klein, a different model from the FLUX.3 Klein int8 safetensors above — do not mix their graphs |

Installed LoRAs (live-verified sizes, 2026-12-12; all SDXL-era — expect them to error or no-op on the Flux/SD3.5 GGUF graphs):

| LoRA | Size |
|---|---|
| `flaticon_v1_2` | 36 MB |
| `icon2` | 151 MB |
| `jacinta_arknights` | 171 MB |
| `modernlogo` | 172 MB |
| `vector_illustration` | 26 MB |

No character LoRA for the house character exists yet; the training run is parked at dataset curation (16 of 48).

### Installed Models (8GB-local only)

> [!note] Audited on-disk 2026-09-22 (verified against live `/object_info`)
> **Image:** `checkpoints/v1-5-pruned-emaonly.safetensors` (4.3GB) ✅
> **Video:** Wan2.1 1.3B fp16 + `wan_2.1_vae` + `umt5_xxl` encoders ✅; Wan2.2 TI2V-5B `Q4_K_M.gguf` + `wan2.2_vae` ✅; AnimateDiff-Evolved `mm_sd_v15_v2`/`mm-Stabilized_high`/`mm_sd15_v3` + 8 camera LoRAs ✅
> **3D:** Hunyuan3D-2mini complete (DiT fast/turbo/base + VAE, `checkpoints/hunyuan3d-dit-v2-mini.safetensors` is now a hardlink to the `diffusion_models` copy) ✅; Kijai Hy3D wrapper deps installed (xatlas/pymeshlab/pygltflib/skimage/sklearn) ✅; `custom_rasterizer` wheel is cp312-only (env is py3.11) — texture baking unavailable, mesh gen unaffected
> **Upscale:** `4x-ClearRealityV1.safetensors` + `4x-UltraSharp.pth` in `models/upscale_models/` ✅ (were missing; service silently fell back to FFmpeg lanczos)
> **Kandinsky 5 Lite I2V:** 🗑️ **Removed 2026-12** — checkpoint deleted, `custom_nodes/kandinsky` disabled. Not viable on 8 GB (see coverage matrix).
> **`qwen_2.5_vl_7b_fp8_scaled.safetensors` (8.74 GB): 🗑️ Deleted 2026-12 (owner decision).** It was Kandinsky 5's text encoder and is also referenced by dormant Qwen-Image blueprints + zura HunyuanVideo workflow templates — all re-fetch on demand, and Qwen-Image/HunyuanVideo are above this card's VRAM floor anyway. **Do not re-provision it for Kandinsky** (see verdict below); only re-download if a Qwen-Image or HunyuanVideo DiT is ever actually installed.
> **Non-image checkpoints in `checkpoints/`:** `triposr.ckpt` (1.6 GB, 3D reconstruction) lives in `checkpoints/` because `gen3d_service.py` references it by exact path. Excluded from the image-generation selector via the `is_image_checkpoint()` keyword filter.
> **Deduped via hardlinks (8.9GB saved):** hunyuan3d DiT (3.8GB), legacy `stable-diffusion/` v1-5 (4.3GB) + mm_sd15_v3 (0.8GB).
>
> **2026-12 model sweep cleanup** (evidence: coverage matrix below): deleted `sd_xl_base_1.0` (6.46 GB), `kandinsky5lite_i2v_5s` (4.26 GB), `wan2.1_t2v_1.3B_fp16` (2.64 GB), `wan_2.1_vae` (0.24 GB), `qwen_2.5_vl_7b_fp8_scaled` (8.74 GB) — **~19.5 GB freed** (D: free 321.4→340.9 GB). `umt5_xxl_fp16.safetensors` (10.6 GB) was evaluated and KEPT: `adapters/comfyui.py` prefers it as the Wan2.2/LTXV text encoder.
>
> **Settled lanes (do not re-litigate):**
> - **Image:** Animagine XL 4.0 = primary (anime + explicit-capable). FLUX dev/schnell GGUF = general quality. SD3.5 Turbo GGUF = fast drafts. **FLUX 3 Image Klein int8** (added 2026-12-03) = newest-gen editor/multi-ref model — see [[flux-3-klein-local-vs-muse-image-division-of-labor-2026]] for prompting + Klein-vs-Muse split. **FLUX.2 [klein] 4B GGUF** (added 2026-12-13, app-wired same day) = compact draft lane, 2.6 GB, fits on 8 GB Pascal — a different, smaller model than FLUX.3 Klein; its prompting/spec notes live in [[flux-1-dev-and-flux-2-klein-4b-local-gguf-2026]].
> - **Upscale:** `4x-UltraSharp` = anime lane; `4x-ClearRealityV1` = photo-real lane only.
> - **Video:** Wan2.2 TI2V-5B GGUF = quality (~10 min/clip); LTXV-2B fp8 = speed (~90 s/clip). Video is auxiliary — primary pipeline is generated frames assembled stop-motion style.
> - **AnimateDiff:** `v1-5-pruned-emaonly` is its SD1.5 base ONLY — excluded from txt2img via `is_txt2img_checkpoint()`.

### Installed Models

| Model                         | Type                              | Path                                                           | VRAM Usage           | Status                                                      |
| ----------------------------- | --------------------------------- | -------------------------------------------------------------- | -------------------- | ----------------------------------------------------------- |
| hunyuan3D-2mini / **3.0 8GB** | 3D Diffusion                      | `models/diffusion_models/hunyuan3d-2mini/` or `hunyuan3d-3.0/` | ~4-5 GB              | ✅ Active (geometry, 3.0 adds segmentation/UV/optimization) |
| **Wan 2.2 TI2V-5B GGUF**      | Video T2V/I2V (MoE)               | `models/unet/` + GGUF loader                                   | **~6-8GB ✅**        | ✅ Active — 480p-720p with CPU T5 offload                   |
| Wan 2.2 14B                   | Video T2V/I2V MoE (dual)          | `models/diffusion_models/wan2.2_t2v_14B/`                      | 24 GB+ (A6000/48GB)  | **Cloud-only** — not for GTX 1070 Ti                        |
| **Gemma 4 E2B**               | LLM text encoder (ComfyUI native) | `models/text_encoders/gemma-4-E2B-it`                          | ~2.9 GB              | ✅ New Sep 2026 — fits 8GB, TextGenerate node               |
| [AnimateDiff Evolved]         | Stylized motion 2-16s             | `custom_nodes/ComfyUI-AnimateDiff-Evolved/models/`             | 8GB with `--lowvram` | ✅ Active — **primary video for 8GB**                       |
| [SVD]                         | Image→Video 2-4s                  | `models/checkpoints/`                                          | 12GB+                | ❌ Not for 8GB — exceeds                                    |
| [Add SD1.5/SDXL/SD3]          | Checkpoint                        | `models/checkpoints/`                                          | 2-7 GB               | ✅ Add as needed (8GB-safe)                                 |
| **BiRefNet**                  | Background removal (hair/fur)     | `models/background_removal/birefnet.safetensors`               | <2 GB                | ✅ New Sep 2026 — fits 8GB                                  |
| **VOID**                      | Video object deletion             | API node                                                       | <4 GB                | ✅ New Sep 2026 — fits 8GB                                  |
| **FLUX 3 Image Klein int8**   | Image T2I/edit/multi-ref (5.6B)   | `models/diffusion_models/flux3-image-klein-int8-convrot.safetensors` + `text_encoders/qwen3vl_4b_int8_convrot` + `qwen3.5_9b_..._w4a8` upsampler + `vae/flux2-vae` | ~5-7 GB | ✅ Added 2026-12-03 — 768px verified; 1024 needs idle GPU |

> [!warning] Wan 2.2 5B/14B FP16 models deleted — too large for 8GB GPU
> The Wan 2.2 5B FP16 model (`wan2.2_ti2v_5B_fp16.safetensors`, 9.5GB), UMT5 XXL text encoder (`umt5_xxl_fp8_e4m3fn_scaled.safetensors`, 6.4GB), and associated text encoder (`model.safetensors`, 8.9GB) have been deleted. They require 16-24GB VRAM and will OOM on GTX 1070 Ti (8GB). **Do not re-download FP16 models.** Use **Wan 2.2 TI2V-5B GGUF** (Q4/Q5 + CPU T5 offload) for 8GB-quality video, or **AnimateDiff Evolved** for fastest iteration — both work with your 8GB GPU using `--lowvram` mode.

> [!note] **2026-11-12 cleanup**: Removed 9.6 GB of `.incomplete` partial downloads from `.cache/huggingface/download/` (unet, LatentSync, whisper), and 3.6 GB exact duplicate `hunyuan3d-2mini` turbo variant (kept `fast` variant). **Total freed: 13.2 GB**. Post-cleanup `models/` = 131.9 GB (was 145.1 GB). The `t5-xxl-fp8.safetensors` / `t5xxl_fp8_e4m3fn.safetensors` pair (4.6 GB each, exact duplicates) both retained — referenced by `cliploader_gguf.json` + `unetloader_gguf.json` (t5-xxl-fp8) and `calcuis_sd35_gguf_workflow.json` + `gguf_test_sd35_turbo_fixed.json` (t5xxl_fp8_e4m3fn). All `umt5-xxl` variants retained (referenced by workflows).

### Model Management

> [!tip] Adding Models
>
> 1. Download model file (`.safetensors`, `.ckpt`)
> 2. Place in appropriate `models/` subdirectory
> 3. Restart ComfyUI or refresh model list
> 4. Verify in ComfyUI web UI

### Test Coverage Matrix (2026-12 audit)

Per-model QA status on the GTX 1070 Ti rig. "Documented" means generation
results + gemma4 vision QA recorded in the knowledge library — not just an
inventory row.

| Model | Image/Video/3D | Tested on rig | QA doc |
|-------|---------------|---------------|--------|
| `animagine-xl-4.0` | Image (SDXL anime, uncensored) | ✅ SFW→explicit, cel + soft-shaded stacks, 8-pose matrix | [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]], [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] |
| `sd3.5_large_turbo` GGUF | Image | ✅ Smoke + img2img/inpaint | [[comfyui-sd3-5-turbo-gguf-on-8gb-vae-triple-text-encoders-and-what-actually-broke-2026]], [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] |
| `flux1-dev` / `flux1-schnell` GGUF | Image | ✅ Smoke + laugh-cycle inpaint | [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] |
| `flux-2-klein-4b-Q4_K_M` GGUF | Image | ✅ 512² t2i via the app's dedicated Flux2 graph, 2026-12-13 (~73 s incl. cold model loads; required ComfyUI patch_003 for the Qwen3-VL TE prefix strip — T-PLT-163) | [[flux-1-dev-and-flux-2-klein-4b-local-gguf-2026]] |
| FLUX 3 Image Klein int8 (distilled) | Image T2I/edit | ✅ 768×768 t2i verified 2026-12-03 (16 steps, cfg 1); 1024 OOM'd under GPU contention | [[flux-3-klein-local-vs-muse-image-division-of-labor-2026]] |
| Wan 2.1 1.3B fp16 | Video | 🗑️ **Deleted 2026-12 cleanup** — smoke test took ~25 min for 2 s with poor prompt adherence; superseded by Wan2.2 GGUF (quality) and LTXV (speed). `wan_2.1_vae` deleted with it. | this section |
| Wan 2.2 TI2V-5B GGUF | Video | ✅ Verified 2026-09-20 — 81f @ 832×480, ~6.5 GB VRAM, ~10 min, prompt-coherent | Wan 2.2 troubleshooting callout below |
| LTXV-2B distilled fp8 | Video | ✅ Benchmarked — 512×512 24f: 165 s; 832×480 24f: 90 s, both success | `docs/knowledge-library/benchmarks/video-model-8gb-2026.json` |
| Kandinsky 5 Lite I2V | Video | 🗑️ **Deleted 2026-12 cleanup** — checkpoint removed, `custom_nodes/kandinsky` renamed to `kandinsky.disabled` (pointer left in `DISABLED.txt`). Not viable: ~10–12 GB VRAM floor even with offload+NF4, zero 8 GB reports, nodes hard-load to `cuda:0` with no offload path, no bf16 on Pascal. | this section |
| AnimateDiff-Evolved (mm_sd15_v3 etc.) | Video | ✅ Motion LoRAs tested | [[animatediff-evolved-2026]] |
| Hunyuan3D-2mini / 3.0 | 3D | ✅ Mesh gen verified | [[hunyuan3d-setup]] |
| triposr.ckpt | 3D reconstruction | ✅ | [[text-to-3d-options-2026]] |
| `sd_xl_base_1.0` | Image (SDXL) | 🗑️ **Deleted 2026-12 cleanup** — smoke tested, prompt-drifted; Animagine XL covers the SDXL slot | this section |
| `v1-5-pruned-emaonly` | Image (SD1.5) | ⚠️ **AnimateDiff base ONLY** — kept on disk but excluded from txt2img: `is_txt2img_checkpoint()` in `adapters/comfyui.py` + frontend filter + generate-endpoint validation all reject it. Heavy prompt drift verified. | [[stable-diffusion-local-models-2026]] |
| `4x-UltraSharp` / `4x-ClearRealityV1` | Upscale | ✅ Both tested 4× on Animagine output (832×1216→3328×4864). UltraSharp: clean, slight waxy skin — best for anime. ClearReality: stronger detail hallucination but waxy skin + repeated-texture artifacts in hair/bedding — better for photo-style sources. | this section |

**Deletion guidance:** `sd_xl_base_1.0.safetensors` (6.46 GB) is safe to
remove — Animagine XL covers the SDXL slot. Do NOT remove
`v1-5-pruned-emaonly.safetensors` — AnimateDiff v3 motion modules are
SD1.5-based and need it as the base checkpoint (also hardlinked to the
legacy `stable-diffusion/` copy).

---

## Workflow Types

### 1. Text-to-Image (Txt2Img)

> [!example] Basic Image Generation
> Generate a single image from text prompt:

```python
# Via comfyui-mcp
comfyui_generate_image(
    action="image",
    prompt="a happy shrimp dancing, underwater disco, neon lights",
    negative_prompt="blurry, low quality",
    width=512,
    height=512,
    steps=20,
    cfg=7.0,
    sampler="euler",
    scheduler="normal"
)
```

**Parameters:**

| Parameter | Range    | Default | Effect                           |
| --------- | -------- | ------- | -------------------------------- |
| width     | 256-2048 | 512     | Image width (multiple of 64)     |
| height    | 256-2048 | 512     | Image height (multiple of 64)    |
| steps     | 1-100    | 20      | More = slower but better quality |
| cfg       | 1-20     | 7.0     | Higher = more prompt-faithful    |
| sampler   | varies   | euler   | Affects style/quality            |
| scheduler | varies   | normal  | Affects generation curve         |

### 2. Image-to-Image (Img2Img)

> [!example] Style Transfer
> Transform an existing image with new prompt:

```python
comfyui_generate_image(
    action="img2img",
    prompt="underwater disco, neon lights",
    image_path="input_frame.png",
    denoise=0.6,  # 0=original, 1=completely new
    steps=20,
    cfg=7.0
)
```

### 3. ControlNet

> [!tip] Controlled Generation
> Use ControlNet for pose/depth/edge guidance:

```python
comfyui_generate_image(
    action="controlnet",
    prompt="a shrimp dancing",
    control_image="pose_skeleton.png",
    controlnet_model="openpose",
    prompt="a happy shrimp dancing, colorful background"
)
```

### 4. 3D Model Generation (Hunyuan3D-2mini — existing)

> [!example] Text-to-3D
> Generate 3D models from text or images:

```python
# Via API endpoint
POST /api/3d/generate
{
    "prompt": "a futuristic robot",
    "steps": 15
}
```

### 4b. Video Generation — Wan 2.2 (New, 2026, fits 8GB via GGUF)

> [!important] Open-Weights, Apache 2.0 — weights on Hugging Face. MoE: high-noise expert (layout/motion) + low-noise expert (detail), handoff by SNR. +65.6% images / +83.2% videos training vs 2.1. Fixes motion artifacts, character drift, camera responsiveness.

**Modes (via official ComfyUI templates ≥0.3.46 + GGUF loader):**

| Mode                           | Input           | Template                | Frames          | Notes                                                               |
| ------------------------------ | --------------- | ----------------------- | --------------- | ------------------------------------------------------------------- |
| **T2V/I2V 5B GGUF**            | Text/Image      | `TI2V-5B` + GGUF loader | 81f @ 480p-720p | GGUF Q4/Q5 (~3-4GB UNet) + VAE (~1.3GB) + T5 CPU offload (~9GB RAM) |
| **T2V 14B GGUF**               | Text            | `T2V 14B` + GGUF loader | 81f @ 480-720p  | Dual GGUF experts; still tight on 8GB — 480p only, slow             |
| **I2V 5B/14B**                 | Image           | `I2V`                   | 81f             | Image-conditioned; better character consistency                     |
| **FLF2V (First-Last-Frame)**   | 2 images        | `FLF2V`                 | Interp          | Smooth continuous transforms; conservative on distant keyframes     |
| **ControlNet (WanFunControl)** | Video reference | `VideoX-Fun` node       | —               | Canny/Depth/OpenPose/MLSD drives motion, prompt drives appearance   |

**ComfyUI install (5B GGUF path — 8GB-safe):**

```bash
# ✅ GGUF path for 8GB GPUs (GTX 1070 Ti)
# 1. Install ComfyUI-GGUF or use Unet Loader (GGUF) node (bootleg category)
# 2. Download QuantStack/Wan2.2-TI2V-5B-GGUF Q4_K_M or Q5_K_S (~3-4GB)
# 3. Place in: models/unet/Wan2.2-TI2V-5B-Q4_K_M.gguf
# 4. Download VAE: models/vae/wan2.2_vae.safetensors (~1.3GB)
# 5. Text encoder stays on CPU: set --t5_cpu or use ComfyUI native offloading
# 6. In template: swap "Load Diffusion Model" for "Unet Loader (GGUF)"
#
# Peak VRAM: ~6-8GB at 480p, ~8-10GB at 720p (may need --lowvram)
# System RAM: 16GB+ recommended for T5 CPU offload
```

**ComfyUI install (FP16 path — ⚠️ NOT FOR 8GB GPUs):**

```bash
# ⚠️ WARNING: FP16 models require 16-24GB VRAM and will OOM on GTX 1070 Ti (8GB)
# DO NOT DOWNLOAD FP16 weights on this machine
# text_encoder/umt5_xxl_fp8_e4m3fn_scaled.safetensors  (6.4GB - TOO LARGE for 8GB)
# text_encoder/model.safetensors  (8.9GB - TOO LARGE)
# vae/wan2.2_vae.safetensors (5B) or vae/wan_2.1_vae.safetensors (14B)
# diffusion_models/wan2.2_ti2v_5B_fp16.safetensors  (9.5GB - TOO LARGE)
```

**For 8GB video generation:** Use **Wan 2.2 TI2V-5B GGUF** as quality upgrade over AnimateDiff; fall back to **AnimateDiff Evolved** for fastest iteration. For 720p+ production, use cloud (RTX A6000 48GB ~8-15 min/clip).

### 4c. Animation Alternatives — AnimateDiff & SVD (Stylized vs Realistic)

| Method                                | Duration  | Style             | Input                                                   | VRAM Comfort            | Use For                                                             |
| ------------------------------------- | --------- | ----------------- | ------------------------------------------------------- | ----------------------- | ------------------------------------------------------------------- |
| **AnimateDiff Evolved**               | 2-16s     | Stylized artistic | Text/image + motion model `mm_sd15_v3` / `mm_sd_v15_v2` | ✅ 8GB with `--lowvram` | Character loops, motion graphics — **primary video method for 8GB** |
| **SVD**                               | 2-4s      | Realistic natural | Static image                                            | 12GB+                   | Product/scene subtle motion                                         |
| **Frame-by-frame + FILM/RIFE interp** | Unlimited | Depends on base   | Prompts + prev frames                                   | Base model VRAM         | Long-form precise control                                           |

- ControlNet for animation: OpenPose (pose), Canny (structure), Depth (3D), Temporal variants.
- Motion LoRAs: camera, gesture, loop. Stack on motion model.
- FPS: 12 anime, 24 film, 30 smooth. Use closed-loop setting for perfect loops.

> [!note] Audio: ComfyUI doesn't handle audio — export video then add audio in Remotion/FFmpeg. See [[technical-reference#audio-analysis-service]].

### 4d. Hunyuan3D (2 local, 3.x cloud)

> Hunyuan3D-2 (2mini / 2.1) is the latest **open-weights** line — native ComfyUI nodes `Hunyuan3Dv2Conditioning` / `Hunyuan3Dv2ConditioningMultiView` + `SaveGLB` ship in core, geometry-only, 8 GB-compatible. Download `hunyuan3d-dit-v2-0-fp16.safetensors` to `models/unet/`, `hunyuan3d-delight/paint-v2-0` to `models/diffusers/` (2.1 paint stage needs ~8–12 GB VRAM, beyond this card for the full pipeline).
>
> Hunyuan3D-3.x (3.0, 3.1, 3.5, 3.6) is **cloud API only** — Tencent publishes no 3.x weights. Reach it via ComfyUI-Tripo partner nodes (Tripo API v3, Tripo H3.5 `v3.5-20261108`) for text/image/multiview-to-3D through the cloud API. No native ComfyUI nodes exist for 3.x.

### 4e. Gemma 4 Native LLM (Sep 2026 — 8GB E2B)

> ComfyUI now includes Gemma 4 as built-in text encoder: `CLIPLoader` + `TextGenerate` node. **E2B (2.9GB) fits 8GB**; E4B (10GB) is cloud-only. Use for workflow description → JSON, image captioning (8 presets: tags/simple/detailed/cinematic/OCR), multimodal reasoning (image+audio+video context). Workflow: `Gemma4: Text Generation` template. Ollama alternative: `artokun/gemma4-comfyui-mcp:e2b` (8GB) for fine-tuning.

### 4f. Subgraphs & API Nodes (Sep 2026)

> **Subgraphs** (beta June 2026): collapse workflow to super-node with Input/Output slots, widget integration — replaces group nodes. **62 New API Nodes** (Flux Ultra, Veo2, etc.) — not for 8GB local but available via Comfy Cloud.

### 5. Upscaling

> [!note] Super-Resolution
> Upscale generated images for higher quality output:

```python
comfyui_generate_image(
    action="upscale",
    image="generated_image.png",
    model="4x-ClearRealityV1",
    scale=2  # or 4
)
```

### 6. Background Removal

> [!tip] Transparent Cutouts
> Remove backgrounds for compositing:

```python
comfyui_generate_image(
    action="remove_background",
    image="character_image.png"
)
```

---

## Sampler & Scheduler Guide

### Samplers

| Sampler         | Speed  | Quality   | Best For         |
| --------------- | ------ | --------- | ---------------- |
| euler           | Fast   | Good      | General purpose  |
| euler_ancestral | Fast   | Artistic  | Stylized images  |
| dpmpp_2m        | Medium | Very Good | Balanced         |
| dpmpp_3m_sde    | Slow   | Excellent | Maximum quality  |
| ddim            | Fast   | Good      | Quick iterations |
| uni_pc          | Fast   | Good      | Fast preview     |

### Schedulers

| Scheduler   | Effect               |
| ----------- | -------------------- |
| normal      | Standard generation  |
| karras      | Smoother noise curve |
| exponential | More detail at end   |
| sgm_uniform | Improved consistency |
| simple      | Fast, simple curve   |

---

## Memory Optimization

> [!warning] VRAM Management
> For 8GB VRAM (GTX 1070 Ti):

### Safe Settings — Updated Sep 2026 (8GB GTX 1070 Ti)

```python
# Images (8GB local)
# 512x512 - Always safe       ~4 GB  (Hunyuan3D-2mini, SD1.5, Gemma 4 E2B)
# 768x768 - With optimization ~6 GB  (use --disable-pinned-memory)
# 1024x1024 - Risky            ~8+ GB (only if nothing else on GPU)

# Video (8GB local)
# 512x512 32f @8fps — AnimateDiff ~5GB ✅ primary on 1070 Ti (--lowvram)
# 480p 832x480 81f — Wan 2.2 TI2V-5B GGUF ~6-8GB ✅ with CPU T5 offload + --lowvram
# 720p — Wan 2.2 TI2V-5B GGUF ~8-10GB ⚠️ tight; AnimateDiff safer
# Cloud: 3-5 min (480p) / 8-15 min (720p); $0.02-0.09/clip

# LLM (8GB local)
# Gemma 4 E2B QLoRA — 8GB ✅ (E4B 10GB ❌)
# Phi-4 mini QLoRA — ~5-6.5GB ✅
```

### Optimization Flags

```bash
# Start ComfyUI with memory optimization
python main.py --port 8188 --disable-pinned-memory

# For low VRAM (<8GB)
python main.py --lowvram

# For very low VRAM (<4GB)
python main.py --novram
```

---

## Batch Generation

> [!example] Generate Multiple Variations
> Create multiple versions to choose from:

```python
comfyui_batch(
    action="submit",
    workflow=base_workflow,
    sweep=[
        {"6.text": "happy shrimp dancing"},
        {"6.text": "happy shrimp singing"},
        {"6.text": "happy shrimp celebrating"},
    ]
)
```

---

## API Reference

### Queue Management

```python
# Check queue status
comfyui_queue(action="list")  # Show all jobs
comfyui_queue(action="status", prompt_id="...")  # Single job status
comfyui_queue(action="cancel", prompt_id="...")  # Cancel job
```

### History & Outputs

```python
# Get generation history
comfyui_get_history(action="list")  # All completed jobs

# Get specific output image
comfyui_get_image(action="get", filename="output_00001_.png")
```

### System Stats

```python
# Check GPU/CPU status
comfyui_get_system_stats(action="stats")
# Returns: GPU name, VRAM usage, PyTorch version, etc.
```

---

## Wan 2.2 Troubleshooting

| Issue                            | Cause                  | Solution                                                      |
| -------------------------------- | ---------------------- | ------------------------------------------------------------- |
| Needs C compiler + python3-devel | Wan 2.2 build on Linux | `sudo zypper install gcc python3-devel`                       |
| OOM at default 720×1280          | 14B default res        | Reduce to 832×480 for 8GB                                     |
| Want flash-attention speed       | Not installed          | Add flash-attn → 2-3× faster (see ComfyUI discussion 2026-01) |
| Two model nodes empty            | 14B MoE needs both     | Load high_noise + low_noise fp8_scaled                        |

## Troubleshooting

### Common Issues

| Issue                                                                             | Cause                                                                                                     | Solution                                                                                                                                             |
| --------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `CUDA out of memory`                                                              | Image too large                                                                                           | Reduce resolution                                                                                                                                    |
| `Model not found`                                                                 | Wrong path                                                                                                | Check model location                                                                                                                                 |
| Slow generation                                                                   | CPU fallback                                                                                              | Verify CUDA installation                                                                                                                             |
| Black output                                                                      | Wrong model                                                                                               | Check model compatibility                                                                                                                            |
| Import error                                                                      | Missing dependency                                                                                        | Install in correct env                                                                                                                               |
| `AnimateDiff ... upper limit of 32 frames`                                        | v2 motion module cap without context window (verified live 2026-09-20: 240f batch rejected)               | Generate ≤32-frame segments, concat/loop with FFmpeg; or use Wan GGUF path                                                                           |
| AnimateDiff abstract mush (verified live 2026-09-20)                              | Same prompt/seed gives coherent SD1.5 txt2img but structureless video; worse at 25 steps than 12          | Motion-module/context tuning needed (not step count) — try Evolved defaults, motion LoRA, or Wan GGUF                                                |
| Wan `precision: 'fp16' not in ['fp32','bf16']`                                    | T5 loader node only accepts fp32/bf16 (verified live)                                                     | Use `bf16` for `LoadWanVideoT5TextEncoder` (runs CPU-offloaded, no Pascal issue)                                                                     |
| Wan `latent` / `samples` / `image_embeds` / `riflex_freq_index` validation errors | Guessed node schema (verified live 2026-09-20)                                                            | Sampler takes `samples` (omit entirely per Kijai T2V example — it self-generates), `image_embeds` from `WanVideoEmptyEmbeds`, `riflex_freq_index: 6` |
| Wan `google/t5-xxl is not a local folder`                                         | Standard T5-XXL checkpoint triggers HF tokenizer fallback (repo 401s); `scaled_fp8` umt5 rejected by node | Use locally de-scaled plain-fp8 umt5 (`umt5-xxl-plain-fp8.safetensors`, marker key removed)                                                          |
| ComfyUI process vanishes mid-Wan-render                                           | `nvlddmkm` Event ID 153 driver fault under sustained DiT load                                             | Shrink envelope (480p/≤81f); if it recurs at small sizes, suspect sm_61 kernel/driver limits                                                         |

> [!success] Wan 2.2 TI2V-5B GGUF verified on GTX 1070 Ti 8GB (2026-09-20)
> 81f @ 832×480, 8 steps, Q4_K_M + CPU-offloaded umt5-plain-fp8 + tiled VAE decode:
> peak **~6.5GB VRAM**, ~10 min render, prompt-coherent output (neon-disco shrimp).
> Files: `models/diffusion_models/Wan2.2-TI2V-5B-Q4_K_M.gguf` (3.2GiB),
> `models/vae/wan2.2_vae.safetensors` (1.3GiB),
> `models/text_encoders/umt5-xxl-plain-fp8.safetensors` (6.3GiB, de-scaled, marker removed).
> NOTE: `comfyui-cuda` env ships CPU-only torch — ComfyUI must run under
> `nma-studio-cuda` (cu126) until that env is repaired; manager start refuses meanwhile.

> [!warning] Wan 2.2-5B resolution must be divisible by 32 (fixed 2026-11-29)
> `WanVideoWrapper` builds the TI2V-5B latent at `pixel//16` then patchifies 2×2,
> so pixel dims not divisible by **32** produce an odd latent dim and
> `WanVideoSampler` dies with `tensor a (33) vs b (32)` (verified live with
> 960×528 and 960×540 submissions). `adapters/comfyui.py::_clamp_wan_resolution`
> now aligns to 32 and the invalid `(960,540)` fallback returns `(960,512)`
> (commit `80506841`). Regression coverage in
> `packages/backend/tests/test_comfyui_adapter_video.py`.
>
> **Custom-node `.disabled` convention:** packs in `ComfyUI/custom_nodes/` are
> disabled by renaming the dir to `<name>.disabled` — ComfyUI skips them at
> import. Current state (2026-11-29): `ComfyUI-WanVideoWrapper` **re-enabled**
> and verified loading (111 WanVideo nodes); `ComfyUI-AnimateDiff-Evolved`
> still disabled (motion LoRAs live inside it); `ComfyUI-LTX-Video` disabled
> but unneeded (LTXV runs on core nodes); `ComfyUI-Hunyuan3DWrapper` disabled
> (deliberate minimal set — triposr + core `Hunyuan3Dv2` cover 3D);
> `custom_nodes/kandinsky.disabled` has a `DISABLED.txt` explaining itself —
> the others never got one, which is why the Wan/AnimateDiff disables were
> undocumented until now.

### Debug Commands

```bash
# Check CUDA availability
python -c "import torch; print(torch.cuda.is_available())"

# Check VRAM
python -c "import torch; print(f'{torch.cuda.mem_get_info()[0]/1024**3:.2f} GB free')"

# List ComfyUI models
curl http://localhost:8188/models
```

---

## See Also

- [[music-video-production]] — Full production workflow
- [[3d-rendering]] — GPU rendering optimization
- [[prompt-engineering]] — Better prompts for generation
- [[technical-reference]] — System architecture
- [[blender-mcp]] — Blender integration

---

## Backend API Integration

### Architecture

The application interacts with ComfyUI through multiple layers:

```
Frontend (React) → Backend (FastAPI) → ComfyUI REST API (port 8188)
                 ↘ Direct (browser) → ComfyUI REST API (port 8188)
```

**Frontend paths:**

- `packages/frontend/src/services/comfyui.ts` — Direct ComfyUI calls (image generation, model listing)
- `packages/video-editor/src/services/api.ts` — Backend-proxied calls (job queue, progress)

**Backend paths:**

- `packages/backend/app/adapters/comfyui.py` — Core adapter (health, generation, workflow building)
- `packages/backend/app/services/comfyui_manager.py` — Process lifecycle (start/stop/update)
- `packages/backend/app/services/gen3d/gen3d_service.py` — 3D generation via Kijai Wrapper
- `packages/backend/app/api/integrations_generation.py` — REST endpoints for generation
- `packages/backend/app/api/comfyui.py` — REST endpoints for process management

### REST API Endpoints

| Endpoint                                         | Method | Description                                  |
| ------------------------------------------------ | ------ | -------------------------------------------- |
| `/api/services/comfyui/status`                   | GET    | Process status (installed, running, version) |
| `/api/services/comfyui/start`                    | POST   | Start ComfyUI headlessly                     |
| `/api/services/comfyui/stop`                     | POST   | Stop ComfyUI                                 |
| `/api/services/comfyui/restart`                  | POST   | Restart ComfyUI                              |
| `/api/services/comfyui/update`                   | POST   | Git pull + restart                           |
| `/api/services/comfyui/version`                  | GET    | Git version info                             |
| `/api/services/comfyui/interrupt`                | POST   | Interrupt/cancel running prompt              |
| `/api/services/comfyui/input`                    | GET    | List files in ComfyUI `input/` directory     |
| `/api/services/comfyui/output`                   | GET    | List files in ComfyUI `output/` directory    |
| `/api/integrations/{service}/generate`           | POST   | Submit image generation job                  |
| `/api/integrations/{service}/result/{prompt_id}` | GET    | Get completed result                         |
| `/api/integrations/comfyui/progress/{prompt_id}` | GET    | Poll generation progress                     |
| `/api/integrations/{service}/generate-video`     | POST   | Submit video generation job                  |
| `/api/integrations/comfyui/checkpoints`          | GET    | List available checkpoints                   |
| `/api/integrations/comfyui/video-models`         | GET    | List video motion modules                    |
| `/api/integrations/comfyui/upload-audio`         | POST   | Upload audio file to ComfyUI `input/`        |
| `/api/integrations/comfyui/upload-video`         | POST   | Upload video file to ComfyUI `input/`        |

### Input Validation

Generation requests are validated at the API layer:

| Parameter     | Range                  | Notes                    |
| ------------- | ---------------------- | ------------------------ |
| steps         | 1-150                  | Sampler steps            |
| cfg_scale     | 0.0-30.0               | Classifier-free guidance |
| width, height | 64-4096, multiple of 8 | Image dimensions         |
| num_frames    | 1-256                  | Video frames             |
| fps           | 1-60                   | Video frame rate         |

### Error Handling

- All ComfyUI API calls use `async`/`await` with proper timeout handling
- Failed requests return structured error responses with `status: "error"`
- The `ComfyUIError` class (frontend) provides typed error handling
- Blocking I/O is avoided in async contexts
- External ComfyUI processes (not started by manager) are detected and reported

---

## Backend Integration Fixes — 2026-09-04

> [!note] Scope
> Hardening pass over the ComfyUI integration: adapter, manager, API routes,
> workflow handler, and frontend service. All fixes verified with
> `packages/backend/tests/test_comfyui_manager.py`.

### Adapter (`app/adapters/comfyui.py`)

- **Path traversal fixed**: `/view` filenames from ComfyUI history are sanitized
  via `_sanitize_filename()` before download; the video writer additionally
  verifies the resolved output path stays inside `output/video/`.
- **Video timeout fixed**: was `num_frames * fps * 2` (the clip duration —
  guaranteed timeout for any real generation); now `max(600, num_frames * fps * 2)`.
- **Seed handling**: `seed = 0` is respected as a fixed seed (`_resolve_seed`),
  not silently treated as "random". Sampler names are normalized via
  `_map_sampler()` / `SAMPLER_MAP`.
- **Dead AnimateDiff node removed**: the unused
  `ADE_AnimateDiffUniformContextOptions` node ("6") is no longer emitted.
- **`_wait_for_video_result`** also checks output under `"videos"`
  (VideoHelperSuite nodes don't always report under `"gifs"`).
- **Prompt submit errors** include the response body (first 500 chars).

### Manager (`app/services/comfyui_manager.py`)

- **`start(extra_args=...)` is honored** — appended after the built-in
  `EXTRA_ARGS`.
- **Git executable discovery cached** (`_find_git()`); version checks no longer
  fail when `git` is only available at a known install path.
- **Version info cached 30s** (`VERSION_CACHE_TTL`) — the UI polls `/status`
  frequently and each check previously spawned git subprocesses including a
  network `git fetch`.
- **Ahead/behind fixed**: now `HEAD...@{upstream}` (with `origin/master`
  fallback) — the previous `origin/master...HEAD` comparison labeled "behind"
  as "ahead".
- **stderr reader task is stored** (`self._stderr_task`) and cancelled on stop —
  unreferenced asyncio tasks can be garbage-collected mid-flight.
- **`is_running()` recovers**: after a managed process dies, the dead handle is
  cleared and the port check runs, so an externally-started ComfyUI is
  detected again.
- **Video download fixed**: `/view` uses proper query params
  (filename/subfolder/`type=output`) instead of a raw unencoded URL, and keeps
  the real file extension instead of forcing `.mp4`.

### API (`app/api/comfyui.py`)

- All blocking calls (`get_status`, `get_version`, `stop`, restart's stop step)
  run via `asyncio.to_thread` — previously they blocked the event loop on every
  UI status poll.

### Workflow Handler (`app/services/comfyui_workflow_handler.py`)

- **Images are written to disk**: the adapter's base64 result is decoded to
  `output/images/<timestamp>_<uuid>.png`. Previously the job reported an
  `output_path` that was never created.
- **Videos honor the adapter's `video_path`** (the file actually written by
  `_fetch_video`) instead of fabricating a nonexistent `.mp4` path.
- Raises a clear error when the adapter returns no image data.

### Frontend (`services/comfyui.ts`)

- **`queuePrompt` surfaces ComfyUI's error JSON**: `error` and a per-node
  summary of `node_errors` are included in the thrown `ComfyUIError`.
- **Object URL leak fixed**: `revokeImage()` helper added for `useEffect`
  cleanup of URLs created by `getImage()`.

### Test Suite

- `packages/backend/tests/test_comfyui_manager.py` is now tracked in git
  (the blanket `test_*.py` ignore rule was hiding it) and mocks
  `is_running()` so it passes even while ComfyUI is running on port 8188.

---

## Bridge Linking Fix — 2026-10-28

### Problem

Custom node linking from `config/comfyui/custom_nodes/` into ComfyUI's
`custom_nodes/` directory was failing with "source not found" for all three
configured nodes (NMA Audio Sync, NMA Stem Router, NMA Remix Controller).

### Root Cause

`comfyui_bridge.py` used `source_path.parent.name` as the link target name.
Since the source files are flat `.py` files (not in subdirectories),
`source_path.parent.name` resolved to `"custom_nodes"` — the directory name,
not the actual filename.

### Fix

Changed `BRIDGE_CUSTOM_NODES_DIR`, `BRIDGE_WORKFLOWS_DIR`, and
`BRIDGE_MODELS_DIR` from `BRIDGE_DIR / "custom_nodes"` etc. (which nested
`config/comfyui/` twice) to just `Path("custom_nodes")`, `Path("workflows")`,
`Path("models")` — joined correctly with `self.bridge_dir` to resolve
`config/comfyui/custom_nodes/` as intended.

### Result

All three custom nodes now link successfully on ComfyUI startup:

```
"linked": ["audio_sync_node.py", "stem_router_node.py", "remix_controller_node.py"],
"failed": []
```

---

## Atomic Chat ↔ ComfyUI Mutual Exclusion — 2026-10-28

### Problem

ComfyUI and Atomic Chat both compete for the same GTX 1070 Ti GPU VRAM
(8GB). Running both simultaneously causes OOM errors and generation failures.

### Solution

Added automatic mutual exclusion in `healthStore.ts` (frontend state):

- **`startComfyUI()`** → disables Atomic Chat (`atomic_chat_enabled: false`)
  via `updateSettings()` POST
- **`stopComfyUI()`** → re-enables Atomic Chat (`atomic_chat_enabled: true`)
- **`restartComfyUI()`** → disables Atomic Chat

Best-effort: settings sync failures are silently ignored so ComfyUI lifecycle
is never blocked. Info toasts notify the user on each change.

### Files

- `packages/frontend/src/state/healthStore.ts` — `syncAtomicChat()` helper +
  lifecycle action wiring
- `packages/frontend/src/services/api/settings.ts` — `updateSettings()`
  partial-update API function
- `packages/frontend/src/services/api/index.ts` — exports `updateSettings`

---

## New API Endpoints — 2026-10-28

| Endpoint                                         | Method | Description                                  |
| ------------------------------------------------ | ------ | -------------------------------------------- |
| `/api/services/comfyui/interrupt`                | POST   | Interrupt/cancel running ComfyUI prompt      |
| `/api/services/comfyui/input`                    | GET    | List files in ComfyUI `input/` directory     |
| `/api/services/comfyui/output`                   | GET    | List files in ComfyUI `output/` directory    |
| `/api/integrations/comfyui/upload-audio`         | POST   | Upload audio file to ComfyUI `input/`        |
| `/api/integrations/comfyui/upload-video`         | POST   | Upload video file to ComfyUI `input/`        |

Audio/video uploads write directly to ComfyUI's `input/` directory (filesystem
copy) because ComfyUI v0.46.0 only exposes `/upload/image` via HTTP —
`/upload/audio` and `/upload/video` are not supported by the native API.
Uploaded files are immediately referenceable by `LoadAudio` / `LoadVideo`
nodes in ComfyUI workflows.

---

_Last updated: 2026-11-28 — Updated ComfyUI version reference to v0.46.0 after upstream update (da8bd08e4→5f0d863aa). Pascal-safe torch pins (2.14.0+cu126) preserved._

---

## Prompt Submission Format

Prompts are sent to ComfyUI via `POST /prompt` with a workflow JSON payload.

The workflow follows ComfyUI's numbered node format:

```json
{
  "3": { "class_type": "KSampler",
    "inputs": {
      "seed": <int>, "steps": <int>, "cfg": <float>,
      "sampler_name": "<str>", "scheduler": "<str>"
    }
  },
  "4": { "class_type": "CheckpointLoaderSimple",
    "inputs": {"ckpt_name": "<checkpoint>"}
  },
  "5": { "class_type": "EmptyLatentImage",
    "inputs": {"batch_size": 1, "height": <int>, "width": <int>}
  },
  "6": { "class_type": "CLIPTextEncode",
    "inputs": {"clip": ["4", 1], "text": "<prompt_text>"}
  },
  "7": { "class_type": "CLIPTextEncode",
    "inputs": {"clip": ["4", 1], "text": "<negative_prompt>"}
  }
}
```

Key fields:
- `seed`: Random seed or specific integer (-1 for random)
- `steps`: Number of sampling steps (default: 20)
- `cfg` (CFG scale): Guidance scale (default: 7.0)
- `sampler_name`: Sampler algorithm (default: "euler_ancestral")
- `scheduler`: Scheduler type (default: "normal")
- `prompt_text`: Positive prompt text (encoded via CLIPTextEncode)
- `negative_prompt`: Negative prompt text

## Backlog Timeout Mechanism

When a prompt is queued behind other work in ComfyUI, the deadline
is automatically extended from the default 300s (5 minutes) to
_QUEUE_BACKLOG_TIMEOUT (1800s / 30 minutes). This prevents premature
cancellation of prompts that are waiting in the queue.

The extension works as follows:
- Initial timeout: 300s (configurable per-generation)
- If prompt enters queue phase: timeout extended to 1800s
- Comparison: `elapsed_ms = current_time - start_time`
- If `elapsed_ms > QUEUE_BACKLOG_TIMEOUT`: prompt is cancelled

This ensures that prompts with long queues get sufficient time,
while prompts that have been running for a while still get cancelled
if they exceed the total threshold.

## Prompt Cancellation Flow

When a generation times out or fails, the following steps occur:

1. `_wait_for_result()` detects non-success exit status
2. Best-effort attempt to cancel the prompt via `cancel_prompt()`
3. `cancel_prompt()` uses `GET /queue` to check prompt status
4. If found, sends `POST /queue {"delete": [prompt_id]}` to ComfyUI
5. Never uses `DELETE /queue` (returns 405 on this ComfyUI build)
6. Any original error is preserved and not masked by cancellation

This design ensures that:
- Abandoned prompts are cleaned up from ComfyUI's queue
- The original error is always reported to the user
- No prompt leaks into the next generation cycle

---## Related
- [[texture-pipeline-ktx2-authoring-and-ingest-2026]] :see-also — Texture Pipeline — KTX2 Authoring and Ingest

- [[playwright-e2e-2026]] :see-also — Playwright E2E 2026
- [[animatediff-evolved-2026]] :see-also — AnimateDiff Evolved node contract and 8 GB VRAM fit notes
