---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - cuda
aliases:
  - Custom CUDA Pascal 8GB
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> Custom CUDA work that is possible and practical on a GTX 1070 Ti / 8 GB VRAM / Pascal sm_61 system, dated November 2026: the verified build toolchain, the routes ranked by cost, the hardware limits that shape what a kernel may assume, and the evidence gate a kernel must pass before this stack adopts one. Companion to [[backend-gpu-compute-layer-2026]], which maps the GPU layer as built; this article maps what could be built.

---

## The short answer

Custom CUDA is possible on this card and the toolchain is verified working, but the studio currently authors **zero** custom kernels, and that is the correct posture (see [[backend-gpu-compute-layer-2026]] section 1). Every hot path is model inference or FFT/analysis work owned by a library's kernels, reached through PyTorch. This article is the capability map for the day a measured hotspot in studio-authored math justifies changing that.

## Toolchain (verified on this rig)

- **Runtime:** torch 2.14.0+cu126 (the last Pascal wheel; default PyPI wheels dropped sm_61 at torch 2.8). The wheel bundles its own CUDA runtime, so no system toolkit is needed to *run* torch.
- **Building extensions:** system toolkits live in `C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\` (v11.8 partial with no nvcc, v12.4, v12.9, v13.x). Build against **v12.4**: major-version match with the cu126 wheel is what matters.
  - `$env:CUDA_HOME = "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.4"`, nvcc **V12.4.99 verified working**, target `TORCH_CUDA_ARCH_LIST=6.1`.
  - Full recipe is recorded in `packages/backend/requirements-torch.txt` under CUSTOM CUDA WORK.
- **Never build with a v13.x toolkit**: CUDA 13 dropped Pascal support entirely, so its nvcc cannot target sm_61.

## What the hardware allows a kernel to assume

- **FP32 is the working precision.** Consumer Pascal FP16 runs at 1:64 of FP32 rate; a kernel written "for speed" in FP16 is slower than the FP32 version. No tensor cores, no TF32, no BF16, no FP8.
- **INT8 dot product (DP4A) exists** on sm_61, but torch does not route to it automatically; exploiting it means hand-written kernels for a quantized path, a large cost for a narrow win.
- **No Triton.** Triton requires sm_70+; it is unavailable on this GPU, full stop. The same limit kills the default `torch.compile` Inductor path (`GPUTooOldForTriton`); `backend="eager"` / `"aot_eager"` trace without fusing and are not a performance lever here.
- **~6.6 GB effective VRAM** after the Windows WDDM reservation. A kernel inherits the stack's VRAM arbitration (`vram_manager`); it does not get its own budget, and one heavy model at a time remains the rule.
- Unified-memory oversubscription works, but spills cross PCIe at system-RAM speeds; treat it as a correctness fallback, not a capacity plan.

## The routes, ranked by cost

| Route | Verdict on sm_61 | Cost shape |
|-------|------------------|------------|
| PyTorch ops (cuBLAS / cuFFT / cuDNN) | Default. Covers the studio's math today | None; settings discipline lives in [[pascal-gpu-optimization-2026]] |
| Library upgrades through torch (NPP, cuFFT callbacks, CUDA Graphs) | Reachable without authoring kernels; exhaust these first | Research + integration; see [[cuda-pytorch-directx-upgrades-2026]] |
| `numba.cuda` JIT | The one JIT route that still targets sm_61 with no C++ toolchain | Small, self-contained kernels only; unproven in this codebase |
| CUDA C++ via `cpp_extension` | Full control; the only route to DP4A or fused custom ops | Toolkit + MSVC build step in the backend env; a compiled artifact to maintain per torch version |

## Candidate work, if a hotspot is ever measured

The plausible first candidates, all in studio-authored (not model) math:

1. **Fused audio feature ops** around `packages/backend/app/services/cuda/processor.py` (spectral analysis, viz FFT, GPU resample), the one place the studio already owns GPU-shaped code.
2. **Image preprocessing kernels** for the backend's ComfyUI image-upload prep step (the consumer registered as T-PLT-48), if profiling shows the PIL-side prep costing real time.
3. **Small elementwise / reduction fusions** in analysis paths where a profile shows many tiny torch ops dominating launch overhead.

## The gate: what evidence a kernel must bring

From [[backend-gpu-compute-layer-2026]] section 6, all three, not any one:

1. A **profile of a user-visible path** showing a studio-authored torch-op sequence (not model inference) taking a material share of time or VRAM traffic.
2. A demonstration that the sequence **cannot be restructured** into existing library calls.
3. A **fixture** the candidate kernel is measured against, before and after, on the reference rig.

And one rule from the same doc's seam history: any GPU path keeps a CPU fallback that returns the **same result shape and features**. A fallback that silently degrades is the defect this stack already paid for once.

## Related

- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026|loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[pascal-gpu-optimization-2026|pascal-gpu-optimization-2026]] :extends
- [[backend-gpu-compute-layer-2026|backend-gpu-compute-layer-2026]] :see-also
