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

## Implementation: pascal-sage DP4A INT8 attention (2026-12-03)

The first concrete build against the DP4A route above: a drop-in `sageattention`
shim that accelerates DiT attention on sm_61 using `__dp4a` int8 QK^T. Lives in
`tools/pascal-sage/`. This is the worked example the next agent should finish.

**Why this and not upstream SageAttention:** upstream `setup.py` hard-rejects
compute capability < 8.0 and the dispatcher only routes sm80/86/89/90/120/121;
the Windows-wheels fork starts at sm75. Pascal has no tensor cores / MMA, which
every Triton and CUDA SageAttention kernel assumes. But sm_61 *does* have fast
INT8 DP4A (~2x FP32), so the algorithm is reachable in raw CUDA - which is what
this package does. (Corrects an earlier wrong claim that sageattention was a
drop-in Pascal lever; see `tools/model-reliability/observed.jsonl` 2026-12-03.)

**Integration contract (verified in ComfyUI source):** `comfy/ldm/modules/attention.py:29`
does `from sageattention import sageattn` and calls
`sageattn(q, k, v, is_causal=False, tensor_layout="NHD"|"HND", sm_scale=None, smooth_k=False, attn_mask=None)`
at line 745, returning `out` shaped like `q`. On ANY exception it falls back to
`attention_pytorch`, so a shim that throws is safe. Install the package under the
name `sageattention` (or symlink) and run ComfyUI with `--use-sage-attention`;
no core patching needed.

**What is built and working:**
- `pascal_sage/__init__.py` - full `sageattn()` API, normalises NHD<->HND,
  routes fp16/bf16 CUDA D=64/128 no-mask to the DP4A kernel, everything else to
  SDPA. Never breaks a run.
- `pascal_sage/csrc/dp4a_attention.cu` - correctness-first v1 kernel: per-row
  int8 quantize, QK^T via `__dp4a` + fp32 accumulate, online softmax, fp16 PV.
  One CTA per (batch,head,query-block). Intended for the next agent to tile and
  optimise (per-warp reductions, double buffering).
- `setup.py` + `build.bat` - sm_61 build via VS 2026 vcvars64 pinned to the
  v143 (14.44) toolset + CUDA 12.4 (see resolved build blocker below).
- `test_pascal_sage.py` - max-abs-error vs fp32 SDPA + latency across DiT shapes.

**Build blocker — RESOLVED (2026-12-03):** the earlier note assumed only the
VS 2026 v145 (14.52) toolset existed. In fact **VS 2026 ships the v143
(14.44) toolset as an optional component** — no VS 2022 product required.
Both installs now have it: Community (`D:\Microsoft Visual Studio\18\Community`,
already had `14.44.35207`) and BuildTools (`C:\Program Files (x86)\...\18\BuildTools`,
component `Microsoft.VisualStudio.Component.VC.14.44.17.14.x86.x64` added via
`setup.exe modify`). CUDA 12.4 nvcc still needs three things pointed at it:
`vcvars64.bat -vcvars_ver=14.44` for INCLUDE/LIB, `-ccbin=<v143 bin dir>` in the
nvcc flags (torch `cpp_extension` does not auto-select it), and sm_61 gencode.
`tools/pascal-sage/build.bat` + `setup.py` implement exactly this and the
extension now compiles clean. Do NOT build with a v13.x toolkit - CUDA 13
dropped sm_61.

**Kernel bugs fixed while getting the first build green:**
- `q.is_cuda` missing `()` in the host TORCH_CHECK (member-pointer error).
- `acc4 += __dp4a(qv, kv, acc4)` double-counted - `__dp4a` already accumulates
  into its third operand; must be `acc4 = __dp4a(...)`. This was the cause of
  the ~4.6 max-abs-error output.
- Static `__shared__` total was ~162 KB (128x128 tiles) > ptxas limit; retiled
  to QBLOCK=32 / KBLOCK=64 (~37 KB) with no opt-in needed.
- Causal edge case: a fully-masked key tile produced exp(0)=1 probs; now
  guarded to 0.

**Test status:** `test_pascal_sage.py` passes correctness - max abs error vs
fp32 SDPA is 0.003-0.009 across fp16/bf16 at S=1024/4096, D=64/128 (int8
quantization noise, expected). **But it is still ~4-9x SLOWER than SDPA**
(0.10-0.36x) - this is the documented correctness-first design; real
optimization is the open work before it could ever justify adoption.

**Optimization pass (2026-12-03, same session):** three measured iterations,
best config kept in the tree:

| Change | S=4096 D=64 fp16 | Verdict |
|--------|------------------|---------|
| v1 baseline (128 threads, V from global) | 329 ms | - |
| + V tile staged in `__shared__`, KBLOCK 64->48 (fits 48 KB static cap) | 289 ms | +12%, kept |
| QBLOCK 32->16 for 3 CTAs/SM occupancy | 331 ms | WORSE - reverted |
| blockDim 128->256 (512 threads/SM at 2 CTAs) | **232 ms** | +20%, kept |

Hardware facts that shape any further work (verified via
`torch.cuda.get_device_properties`): sm_61 has **96 KB shared/SM but only
48 KB max per block**, 19 SMs, 2048 threads/SM max. The current design
(CTA per query-block, serial key-tile loop, 4 `__syncthreads` per tile)
caps at ~25% occupancy and is latency-bound inside each CTA - occupancy
alone will not close a 4-9x gap. The remaining path to competitiveness is
a flash-attention-style redesign: warp-per-query-row work decomposition,
register-blocked QK^T/PV with online softmax in registers, and split-K
reduction across CTAs - i.e. reimplementing flash attention around
`__dp4a`, a multi-session project. Recommendation stands: keep the shim
opt-in; revisit only if a profile shows DiT attention dominating a real
ComfyUI run AND the redesign is staffed.

**Evidence gate status (per section above):** item 3 (fixture) is met by
`test_pascal_sage.py`. Items 1-2 (profile of a studio-authored path that cannot
be restructured) are NOT yet met - this is DiT *model* attention, not studio math,
so per the gate it stays opt-in and off by default until a profile justifies it.
The shim's SDPA fallback means adopting it changes nothing unless the kernel is
built AND `--use-sage-attention` is passed.

## Related

- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026|loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
- [[pascal-gpu-optimization-2026|pascal-gpu-optimization-2026]] :extends
- [[backend-gpu-compute-layer-2026|backend-gpu-compute-layer-2026]] :see-also
