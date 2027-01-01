---
tags:
  - ai
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
aliases:
  - 3D Generation on GTX 1070 Ti Pascal 8GB
  - Local 3D Generation 8GB VRAM
  - Hunyuan3D TripoSR ComfyUI Setup
cssclasses:
  - ai-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> Single source of truth for local 3D generation on GTX 1070 Ti / 8 GB VRAM / Pascal sm_61, dated November 2026. Consolidates four scattered docs (`3d-generation-options-2026`, `text-to-3d-options-2026`, `3d-generation-2026-updates`, `hunyuan3d-setup`) that covered overlapping territory — image-to-3D, text-to-3D, ComfyUI integration, VRAM budgets, and Hunyuan3D-2mini setup. If a fact here conflicts with a source doc, this document wins; the old docs now redirect here.

---

# 3D Generation on GTX 1070 Ti / 8 GB VRAM / Pascal (November 2026)

> **Hardware constraint:** GTX 1070 Ti, 8 GB GDDR5 VRAM, 256 GB/s bandwidth, Pascal sm_61. **~6.6 GB effective VRAM** after Windows WDDM reservation. PyTorch **2.14+cu126** is the last release with Pascal wheels — from 2.15 onward you must stay on 2.14 or build from source against CUDA 12.6 with `TORCH_CUDA_ARCH_LIST="6.1"`.

> **The 8 GB ceiling:** Full shape+texture (PBR) pipelines need **12–29 GB VRAM** depending on model. On 8 GB Pascal, **geometry-only generation is the practical ceiling**. Texturing requires offloading to CPU (very slow), a separate smaller texture pass, or a cloud API.

---

## Model Landscape — What Runs on 8 GB

### Tier 1: Geometry-Only (Fully Local, Recommended)

| Model | VRAM | Speed | Quality | ComfyUI | Best For |
|-------|------|-------|---------|---------|----------|
| **TripoSR** | ~4 GB | ~0.5 s | Good (instant mesh) | ComfyUI-3D-Pack / ComfyUI-TripoSR | Speed, props, simple objects |
| **Hunyuan3D-2mini** | ~5 GB | 30–60 s | Very good | Native ComfyUI | Quality/speed balance |
| **Hunyuan3D-2mini-turbo** | ~4 GB | ~15–30 s | Good | Native ComfyUI | Fast iteration |
| **Hunyuan3D-2mv** | ~6 GB | 60–120 s | Excellent (multi-view) | Native ComfyUI | Multiple angles |
| **Hunyuan3D-2 (standard)** | ~6 GB | 60–120 s | Excellent | Native ComfyUI / Kijai wrapper | Final geometry |
| **Stable Fast 3D (SF3D)** | ~6 GB | 0.5–2 s | Good + UVs | ComfyUI-3D-Pack | UV-unwrapped meshes |
| **MoGe depth** | ~6 GB | — | Depth → mesh | Native ComfyUI | Camera estimation |

### Tier 2: Full Textured Pipelines — NOT Feasible on 8 GB

| Model | VRAM (Full) | Why It Won't Fit |
|-------|-------------|------------------|
| Hunyuan3D-2.1 full | 29 GB | Texture stage alone is 21 GB |
| Hunyuan3D-2.0 full | 16 GB | Texture stage alone is 16 GB |
| Kijai Hunyuan3DWrapper | ~12 GB | Paint model + rasterizer + renderer |
| TRELLIS.2 (full) | 16–24 GB | 4B parameter model + VAE stages |
| Pixal3D | 12–16 GB | Shares TRELLIS.2 backbone |
| Hyper3D Rodin Gen-2 | 24 GB+ | API-only; local weights not released |

### Text-to-3D Models (Text Prompt → GLB)

| Model | VRAM | Open Source | License | Runs on 8 GB? | ComfyUI |
|-------|------|-------------|---------|---------------|---------|
| **Hunyuan3D-2mini** | ~5–6 GB | Yes | Tencent Community | ✅ shape only | ✅ native |
| **Hunyuan3D-2.1** | ~8–12 GB shape + ~21 GB texture | Yes | Tencent Community | ⚠️ shape tight; texture needs cloud/offload | ❌ Kijai wrapper only |
| **Hunyuan3D-2GP** | < 6 GB (profile 4) | Yes | Tencent Community | ✅ shape + low texture | ❌ standalone Gradio/API |
| **Hunyuan3D-3.0 / 3.1 / 3.5 / 3.6** | N/A (hosted) | No | Tencent Cloud | ❌ cloud API only, no local weights | ❌ partner nodes (Tripo H3.5) |
| **TRELLIS-text-large** | ~10–12 GB | Yes | MIT | ❌ cloud on 8 GB | ✅ Modly extension (cloud) |
| **Point-E** | ~4–6 GB | Yes | MIT | ✅ | ✅ `nma-3d-gen` (added 2026-12-31) |
| **Shap-E** | ~6–8 GB | Yes | MIT | ✅ tight | ✅ `nma-3d-gen` (added 2026-12-31) |
| **GSGEN** | ~8–12 GB | Yes | MIT | ❌ exceeds | ❌ cloud |
| **Super-3D-Pro** | 4 GB+ | Yes | MIT | ✅ (hybrid local/cloud) | ❌ |
| **MyMeshy (SDXL→TripoSR)** | ~5–7 GB | Yes | MIT | ✅ (2-stage) | ❌ |
| **ComfyUI-Lux3D** | Minimal | Yes | MIT | ✅ (cloud API) | ✅ custom node |
| **Tripo3.0 / Meshy 6 / Tripo H3.5** | N/A | No | Commercial | N/A (cloud) | ✅ ComfyUI-Tripo partner nodes |

---

## Hunyuan3D-2mini — Primary Path

### Model Files (installed in `models/diffusion_models/hunyuan3d-2mini/`)

- `hunyuan3d-dit-v2-mini/model.fp16.safetensors` — base shape model
- `hunyuan3d-dit-v2-mini-fast/model.fp16.safetensors` — fast variant
- `hunyuan3d-dit-v2-mini-turbo/model.fp16.safetensors` — turbo (fastest)
- `hunyuan3d-vae-v2-mini/model.fp16.safetensors` — VAE
- `hunyuan3d-vae-v2-mini-turbo/model.fp16.safetensors` — turbo VAE

### Multi-View Model

Use `hunyuan3d-dit-v2-mv/model.fp16.safetensors` with `Hy3DGenerateMeshMultiView` for front+side+back input — better geometry on unseen sides, slower inference.

### Node Chain (Single-Image → GLB)

```
Load Image → Hy3DModelLoader → Hy3DGenerateMesh → Hy3DVAEDecode → Hy3DExportMesh
```

### Key Node Settings

| Node | Key Settings | 8 GB Recommendation |
|------|-------------|---------------------|
| Hy3DModelLoader | model path | `hunyuan3d-2mini\hunyuan3d-dit-v2-mini\model.fp16.safetensors` |
| Hy3DGenerateMesh | guidance_scale, steps, seed | 5.5, 15–30, any int |
| Hy3DVAEDecode | box_v, octree_resolution, num_chunks, mc_level, mc_algo | 1.01, 256–384, 8000–10000, 0, "mc"/"dmc" |
| Hy3DExportMesh | filename_prefix, file_format | "output/3d/your_model", "glb" |

### Recommended Settings

**Fast Preview:**
```json
{"guidance_scale": 5.5, "steps": 15, "octree_resolution": 256, "num_chunks": 8000}
```

**Standard Quality:**
```json
{"guidance_scale": 5.5, "steps": 30, "octree_resolution": 384, "num_chunks": 10000}
```

### Multi-View Workflow (Better Geometry)

```
Front Image ─┐
Left Image ──┤
Back Image ──┼─→ Hy3DGenerateMeshMultiView → Hy3DVAEDecode → Export
Right Image ─┘              ↑
                    Hy3DModelLoader (use hunyuan3d-dit-v2-mv)
```

---

## Text-to-3D (Hunyuan3D-2 local, Hunyuan3D-3.x cloud)

### Hunyuan3D-2 — local text-to-3D on 8 GB

Hunyuan3D-2 (2mini / 2.1) is the latest **open-weights** line (Tencent publishes no 3.x weights). The local gradio app supports text→3D on the 2mini footprint:

```bash
python gradio_app.py   --model_path tencent/Hunyuan3D-2mini   --subfolder hunyuan3d-dit-v2-mini-turbo   --low_vram_mode   --enable_t23d   --profile 3
```

- `--enable_t23d` enables text→3D on Hunyuan3D-2 (shape only)
- `--profile 3` for geometry + segmentation + UV (fits 8 GB)
- `--profile 4` if you need <6 GB VRAM
- Texture generation still requires ~12 GB extra — skip locally, use cloud

Hunyuan3D-2.1 adds a separate paint stage for PBR materials (~8–12 GB shape + ~21 GB texture, beyond this card for the full pipeline).

### Hunyuan3D-3.x — cloud API only (no local weights)

Tencent's Hunyuan3D 3.x line (3.0, 3.1, 3.5, and 3.6 released Nov 30, 2026) is **hosted-only** on Tencent Cloud / TokenHub — there are no downloadable weights past Hunyuan3D-2.1. These run via API, not locally, so they don't consume your 8 GB VRAM but do require network access and credits.

| Version | Position | Weights | Access |
|---------|----------|---------|--------|
| Hunyuan3D-3.0 | Architecture baseline (Sep 2025) | Hosted only | Tencent Cloud Pro API |
| Hunyuan3D-3.1 | Better geometry + up to 8 input views (Jan 2026) | Hosted only | Tencent Cloud Pro API |
| Hunyuan3D-3.5 | ~60 s generation, 8K output | Hosted only | Tencent Cloud API |
| Hy3D 3.6 | Watertight meshes up to 2M faces, 8K PBR (Nov 30, 2026) | Hosted only | TokenHub |

### ComfyUI templates for Hunyuan3D

ComfyUI core ships native Hunyuan3D-2 nodes (geometry only). Hunyuan3D-3.x has **no native ComfyUI nodes** — it's reached via the Tripo partner-node family (ComfyUI-Tripo v2.0.0+, Tripo API v3) which offers Tripo H3.5 (`v3.5-20261108`) for text/image/multiview-to-3D through the cloud API.

| Goal | Hunyuan3D-2 Nodes (local) | Hunyuan3D-3.x / Tripo (cloud) |
|------|---------------------------|-------------------------------|
| Text → 3D | `EmptyImage` → `Hy3DGenerateMesh` (gradio `--enable_t23d`) | `TripoAPIDraft` mode `text_to_model` |
| Image → 3D | `Hy3DGenerateMesh` | `TripoAPIDraft` mode `image_to_model` |
| Multi-view → 3D | `Hy3DGenerateMeshMultiView` + `hunyuan3d-dit-v2-mv` | `TripoAPIDraft` mode `multiview_to_model` |
| Segmentation | — | `TripoMeshSegmentation` |
| UV prep | `Hy3DMeshUVWrap` | `TripoMeshUV` |
| Optimization | — | `TripoSmartLowPoly` |

**8 GB rule:** Hunyuan3D-2 geometry-only is **8 GB local**; Hunyuan3D-3.x texture/PBR and all Tripo cloud texture stages are remote-only.

---

## Texture Strategies for 8 GB

Since full PBR texture generation needs 12–29 GB VRAM, use one of these workarounds:

| Approach | How | VRAM Impact | Best For |
|----------|-----|-------------|----------|
| **Geometry-only local** | Generate shape locally, skip texture | ~5–6 GB | Fast iteration, props |
| **Cloud texture** | Generate geometry locally, upload to cloud for PBR texture, download | ~5–6 GB local + remote | Production quality |
| **Manual Blender painting** | Import GLB to Blender, paint textures or use procedural materials, render with EEVEE | ~5–6 GB local | Stylized/low-poly looks |
| **Simplified textures** | Basic materials, noise/pattern textures, image-based textures from AI generators | ~5–6 GB | Non-PBR styles |

---

## PyTorch 2.14 Optimizations (Pascal sm_61)

These are safe to enable on the GTX 1070 Ti:

```python
import torch

# 1. NVGEMM epilogue fusion (Inductor)
torch.backends.cuda.matmul.max_autotune_gemm_backends = ["NVGEMM", "CUTLASS", "TRITON"]

# 2. CUDA graphs for repeated inference
torch.backends.cuda.enable_cuda_sg = True


# 3. torch.compile on the generation loop
@torch.compile(mode="reduce-overhead")
def generate_shape(model, image, steps=15):
    pass


# 4. Dynamic shapes for varying batch size
from torch.fx.experimental.dynamic_spec import dynamic_spec


@dynamic_spec(batch=ShapeVar("batch", min=1, max=8))
def forward(model, image, batch):
    pass
```

**Pascal caveats:**
- `NVGEMM` epilogue fusion works, but some low-precision paths require Blackwell (sm_100).
- `torch.compile` graph capture is safe on sm_61, but kernel autotuning may target sm_70+.
- Test with `torch._dynamo.config.suppress_errors = True` first.

Expected ~10–20% speedup on shape generation from `@torch.compile`.

---

## Recommended Configurations

### Fast Iteration (under 1 min, geometry only)
```
Model: TripoSR or Hunyuan3D-2mini-turbo
Resolution: 512
VRAM: ~4–5 GB
Time: ~15–60 s
Output: Untextured GLB
```

### Standard Quality (geometry only)
```
Model: Hunyuan3D-2mv or Hunyuan3D-2
Resolution: 1024
Steps: 15–20
VRAM: ~6 GB
Time: ~60–120 s
Output: Clean untextured GLB
```

### High Quality (geometry local + cloud texture)
```
Stage 1: Hunyuan3D-2 shape (local, ~6 GB)
Stage 2: Lightweight texture pass (cloud API or CPU)
VRAM: 6 GB local + remote texture
Output: Textured GLB
```

---

## ComfyUI Integration

### Native Core Support (No Custom Nodes)

Hunyuan3D-2 shape nodes are built into ComfyUI core (verified on the installed v0.48.x instance, ComfyUI 0.43.0+ added the native Hunyuan3Dv2 nodes):

| Model | Nodes | Notes |
|-------|-------|-------|
| Hunyuan3D-2 | `Hunyuan3Dv2Conditioning`, `SaveGLB` | Geometry only |
| Hunyuan3D-2mv | `Hunyuan3Dv2ConditioningMultiView`, `SaveGLB` | Geometry only |
| TRELLIS.2 | `Trellis2ShapeStage`, `Trellis2TextureStage`, etc. | Requires 12 GB+ VRAM |
| Pixal3D | `Pixal3DConditioning` + shared TRELLIS stages | Requires 12 GB+ VRAM |
| MoGe depth | `LoadMoGeModel`, `MoGeInference`, `MoGePointMapToMesh` | Works on 8 GB |

Hunyuan3D-3.x has no native ComfyUI nodes (cloud-only weights) — reach it via ComfyUI-Tripo partner nodes instead.

### Custom Nodes Still Needed

| Node Pack | Models | Install |
|-----------|--------|---------|
| `ComfyUI-3D-Pack` | TripoSR, StableFast3D, CRM, InstantMesh | Manager or git clone |
| `ComfyUI-TripoSR` (flowty) | TripoSR only | Manager |
| `ComfyUI-Hunyuan3DWrapper` (Kijai) | Full Hunyuan3D texture pipeline | git clone + compile rasterizer |

### Performance Benchmarks on 8 GB

| Model | Resolution | Mode | Time (8 GB) |
|-------|-----------|------|-------------|
| Hunyuan3D-2mini | Geometry only | 8 GB | 2–5 min |
| TripoSR | 256 | 8 GB | 30–60 s |
| Super 3D Pro | 320 | Standard | 1–3 min |
| TIGON | 256 | Offloading | 2–4 min |

**Time impact of optimizations:**
- CPU offloading: +30–50% time
- Lower resolution: −40–60% time
- Cloud texture generation: +5–10 min (network dependent)

---

## Cloud Fallbacks (When Local Isn't Enough)

| Service | Free Tier | Max Quality | Latency | Best For |
|---------|-----------|-------------|---------|----------|
| Hunyuan 3.0 Partner Nodes | Yes (via ComfyUI Templates) | Production PBR | ~2–5 min | Best quality, no local VRAM |
| Hyper3D (Rodin Gen-2) | Credits upon signup | 10M poly, 12K textures | ~90 s | API-accessible, high fidelity |
| Tripo AI | Limited free | Auto-rigged, game-ready | ~2 min | Character generation |

**Hybrid workflow:** generate geometry locally (instant, free), send to cloud for texturing only. This maximizes your 8 GB VRAM for iteration, then gets PBR materials when needed.

---

## Installation Checklist

### Immediate (Geometry Only)

1. **Native ComfyUI Hunyuan3D nodes** — already in core, update ComfyUI to latest
2. **TripoSR** — install via ComfyUI Manager (`ComfyUI-3D-Pack` or `ComfyUI-TripoSR`)
3. **Stable Fast 3D** — install via ComfyUI Manager (`ComfyUI-3D-Pack`)

### Optional (Advanced)

4. **Kijai Hunyuan3DWrapper** — full texture pipeline (requires 12 GB+, compile `custom_rasterizer` CUDA module)
   - **ABI note:** Use `custom_rasterizer-0.1-cp312-cp312-win_amd64.whl` — compiled against torch 2.14.0+cu126. Do not use torch 2.6.0/2.7.0 wheels unless torch is upgraded to match.
   - Always `import torch` **before** `import custom_rasterizer` on Windows.
5. **MoGe depth nodes** — native, lightweight, useful for camera estimation

### Models to Download

| Path | Purpose |
|------|---------|
| `models/diffusion_models/hunyuan3d-2mini/hunyuan3d-dit-v2-mini/model.fp16.safetensors` | Base shape model |
| `models/diffusion_models/hunyuan3d-2mini/hunyuan3d-dit-v2-mini-turbo/model.fp16.safetensors` | Fast variant |
| `models/diffusion_models/hunyuan3d-2mini/hunyuan3d-vae-v2-mini/model.fp16.safetensors` | VAE |
| `models/diffusion_models/hunyuan3d-dit-v2-mv/model.fp16.safetensors` | Multi-view variant |
| `models/unet/hunyuan3d-dit-v2-0-fp16.safetensors` | Hunyuan3D-2 shape (open weights, local) |
| `models/diffusers/hunyuan3d-delight/paint-v2-0` | Hunyuan3D-2.1 paint texture (open weights, local; ~8–12 GB VRAM for full pipeline) |

---

## Troubleshooting

| Error | Cause | Solution |
|-------|-------|----------|
| `CUDA out of memory` | Image too large or too many steps | Reduce resolution to 512, reduce steps to 15 |
| `custom_rasterizer not found` | Texture module not compiled | Install wheel or compile from source |
| `ImportError: cannot import name 'Hunyuan3DDiTPipeline'` | Wrong pipeline class | Use Kijai wrapper nodes (`Hy3DGenerateMesh`) |
| Black mesh | Bad input image | Use clean background, center subject |
| Flat back (single-view) | AI guessing unseen geometry | Use multi-view workflow |
| Texture wheel import fails | ABI mismatch with torch version | Match wheel to torch 2.14.0+cu126 |
| `Cannot handle this data type` | Tensor format mismatch | Permute `[B,C,H,W]` → `[B,H,W,C]`, `[-1,1]` → `[0,1]` |

---

## Next Steps

> [!note] Update 2026-12-31
> Point-E and Shap-E text-to-3D are now **working** via the vendored
> `nma-3d-gen` custom node pack (`PointETextTo3D`/`PointECloudToMesh`,
> `ShapETextTo3D`/`ShapEMeshExtract`), registered in `gen3d_backends.py`
> and `text_to_3d_backends`. Workflows are built programmatically in
> `gen3d_workflows.py` — no standalone `.json` files needed. Both
> verified end-to-end on the GTX 1070 Ti. See
> [[comfyui-custom-node-audit-2026-12]] for the vendoring details.

1. Create ComfyUI workflow JSONs:
   - `hunyuan3d-2mini-text-to-3d.json`
   - `trellis-text-base.json`
   - `point-e-text-to-3d.json`
2. Update `gen3d_service.py` to register text-to-3D backends
3. Document API endpoints for text-to-3D in backend docs
4. Consider Hunyuan3D 3.0 migration for text-to-3D on 8 GB

---

## Related
- [[comfyui-gguf-node-display-name-mappings-fix-2026-12]] :see-also — ComfyUI GGUF NODE_DISPLAY_NAME_MAPPINGS Fix 2026-12

- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] — GTX 1070 Ti constraints and PyTorch version requirements
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026|torch 2.14 best practices]] — torch version pinning and dtype rules
- [[comfyui-workflows|ComfyUI Workflows]] — General ComfyUI workflows
- [[blender-mcp|Blender MCP]] — Import meshes to Blender for cleanup
- [[3d-rendering|3D Rendering]] — GPU rendering, Blender EEVEE Next / Cycles CUDA
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026|KV cache management]] — VRAM-constrained decode strategies
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes]] — Low-VRAM decode for ComfyUI
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] — Broader model fit context

---

## Sources

- [PyTorch 2.14 Release Blog](https://pytorch.org/blog/pytorch-2-14-release-blog/)
- [PyTorch 2.14 CUDA Support Matrix RFC](https://github.com/pytorch/pytorch/issues/190355)
- [Pascal deprecation notice (2.15)](https://dev-discuss.pytorch.org/t/notice-cuda-12-6-wheels-will-no-longer-be-published-from-pytorch-2-15-drops-maxwell-pascal-volta/3432)
- [ComfyUI Hunyuan3D-2 Tutorial](https://docs.comfy.org/tutorials/3d/hunyuan3D-2)
- [ComfyUI TRELLIS.2 + Pixal3D Native (Aug 2026)](https://comfyui-wiki.com/en/news/2026-08-22-trellis2-pixal3d-native-comfyui)
- [Hunyuan3D-2.1 VRAM Requirements](https://cpu3d.com/en/ai3d/hunyuan3d-2-1/)
- [TripoSR ComfyUI Guide](https://www.triposrai.com/posts/triposr-comfyui-node-guide/)
- [Stable Fast 3D GitHub](https://github.com/Stability-AI/stable-fast-3d)
- [TIGON GitHub](https://github.com/Jumpat/tigon)
- [Super 3D Pro GitHub](https://github.com/ceil-z/super-3d-pro)
- [Kijai ComfyUI-Hunyuan3DWrapper](https://github.com/kijai/ComfyUI-Hunyuan3DWrapper)
- [DeepWiki - Kijai Wrapper](https://deepwiki.com/kijai/ComfyUI-Hunyuan3DWrapper)
- [SupaVoxel Hunyuan3D versions & specs (checked Dec 2026)](https://supavoxel.com/models/hunyuan3d) — open weights stop at 2.1; 3.x hosted-only
- [Tencent Cloud Hy3D 3.1 API Guide (updated 2026-11-30)](https://www.tencentcloud.com/document/product/1300/86355)
- [ComfyUI-Tripo v2.0.0 changelog — Tripo API v3, Tripo H3.5 `v3.5-20261108`](https://developers.tripo3d.com/en/docs/comfyui-nodes)
- [ComfyUI Changelog](https://docs.comfy.org/changelog/index) — v0.48.x release series (Dec 2026)

---

_Last updated: 2026-12-14 — Consolidated from 3d-generation-options-2026, text-to-3d-options-2026, 3d-generation-2026-updates, and hunyuan3d-setup. Hunyuan3D 3.x clarified as cloud-only (open weights stop at 2.1); Hy3D 3.6 (Nov 30, 2026) and ComfyUI-Tripo 2.0.0 added._

## Related

- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends — hardware constraints baseline
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026|torch 2.14 Pascal 8GB best practices]] :see-also — torch version pinning
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype management]] :see-also — dtype constraints on Pascal
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] :see-also — broader model fit context
- [[blender-mcp|Blender MCP]] :see-also — import meshes to Blender for cleanup
