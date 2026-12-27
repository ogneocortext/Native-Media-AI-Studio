---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - cuda
aliases:
  - GTX 1070 Ti Pascal Hardware Reference
cssclasses:
  - technical-guide
date: 2026-12-27
type: entity
---

# GTX 1070 Ti Pascal Hardware Reference (2026)

> **Hardware entity:** NVIDIA GeForce GTX 1070 Ti, GP104 Pascal, sm_61, 8 GB GDDR5
> **Role:** Sole GPU in the Native Media AI Studio workstation — shared by backend torch, ComfyUI, Ollama, FFmpeg/NVENC, and the desktop display
> **Status:** Active — all figures measured or verified on this rig, December 2026

---

## 1. Hardware Specifications

| Spec | Value | Implication for AI workloads |
|------|-------|------------------------------|
| Architecture | Pascal (GP104) | No Tensor Cores, no BF16 arithmetic, no TF32, no FP8 |
| Compute capability | sm_61 | CUDA 12.x max; CUDA 13.x drops sm_61 entirely |
| CUDA cores | 2,432 | All AI math runs on CUDA cores; no matrix acceleration |
| FP32 throughput | 8.2 TFLOPS | Native, fastest precision on this card |
| FP16 throughput | 128 GFLOPS (1/64th FP32) | Storage OK, compute slow; matmul-bound workloads see no speedup |
| Memory | 8 GB GDDR5 | ~6.6 GB effective after Windows WDDM reservation |
| Memory bandwidth | 256.3 GB/s | Binds token generation speed (~57 tok/s theoretical for 7B Q4_K_M) |
| TDP | 180 W | Desktop card; adequate cooling |
| Display | Sole display adapter (no iGPU) | Desktop burns ~1.4 GB VRAM permanently |

**Key precision facts:**

- **FP32 is native and fastest.** On consumer GP104, FP16 arithmetic runs at 1/64th FP32 throughput for most ops. cuBLAS mitigates this for matrix multiplies (reads FP16, computes FP32, writes FP16), but attention and other ops degrade dramatically.
- **No BF16 arithmetic.** BF16 is storage-only on Pascal; any runtime using it falls back to FP32 compute with no speed benefit.
- **No FP8.** Not supported at all.
- **No tensor cores.** No WMMA, no mma.sync, no ldmatrix. All GEMM-equivalent work uses scalar math.
- **INT8 `__dp4a`** is available and runs at FP32 throughput — the fast-lane optimization target if you ever write custom kernels.

---

## 2. Effective VRAM Budget

| Component | Approx. Size |
|-----------|--------------|
| Total GDDR5 | 8.0 GB |
| Windows WDDM reservation + desktop display (sole adapter, no iGPU offload) | ~1.4 GB |
| **Effective VRAM for workloads** | **~6.6 GB** |
| Safe working budget (leave headroom for activations + CUDA context) | ~6.0 GB |
| CUDA context + cuDNN workspace | 400–800 MB |

**VRAM arbitration:** All five GPU lanes (backend torch, ComfyUI, Ollama, FFmpeg/NVENC, frontend) share the ~6.6 GB effective VRAM. The backend's `vram_manager` evicts and offloads between Ollama and ComfyUI so generation does not OOM. **One heavy model at a time.**

---

## 3. Driver Ceiling

| Driver Branch | Pascal Support | Notes |
|---------------|----------------|-------|
| 525.x – 580.x | ✅ Supported | Last branch supporting Pascal |
| 590.x+ | ❌ Dropped | Pascal, Maxwell, Volta all dropped |

**Do not upgrade past 580.x.** If the host moves to 590+, the GTX 1070 Ti becomes unusable for CUDA workloads regardless of software. Recommended: NVIDIA Studio Driver 580.x branch (validated for stability on creative/AI workloads).

Current driver on this rig: **582.78** (above the last documented Pascal branch but below the confirmed 590+ drop — CUDA verified working; do not upgrade further).

---

## 4. PyTorch Version Pinning

PyTorch 2.15 removes CUDA 12.6 entirely, which drops Maxwell / Pascal / Volta. **torch 2.14+cu126 is the final prebuilt wheel that runs on GTX 1070 Ti.**

| torch version | CUDA builds | Pascal sm_61 | Notes |
|---------------|-------------|--------------|-------|
| 2.14 | 12.6 (legacy), 13.0, 13.2 | ✅ via cu126 only | Last Pascal release |
| 2.15+ | 13.2, 13.4 | ❌ Dropped | No Pascal kernels in any build |

**Install (pin exactly — a bare `pip install torch` gets the CUDA 13.2 build which has no sm_61 kernels):**

```powershell
# torch 2.14.1+cu126 (Sep 2026) is the newest Pascal wheel; torch 2.14.0+cu126
# is also Pascal-safe. Pin one version — do not mix.
pip install torch==2.14.1+cu126 torchvision==0.29.1+cu126 torchaudio==2.11.0+cu126 --index-url https://download.pytorch.org/whl/cu126
```

**Verify after install:**

```powershell
python -c "import torch; print(torch.__version__, torch.version.cuda); print(torch.cuda.get_device_capability())"
```

Expected: `2.14.1+cu126 12.6`, `(6, 1)` (or `2.14.0+cu126 12.6` if you pinned 2.14.0).

**Do not upgrade blindly:** `pip install --upgrade torch` on this machine moves to a CUDA 13.x wheel and breaks every GPU op. Pin torch in `packages/backend/requirements-torch.txt` and match it; do not "upgrade" to a newer 2.14.x patch without re-verifying sm_61 kernels.

**uv pip warning:** `uv pip install torch` with `--torch-backend=auto` (or no backend specified) can select a **cu128 wheel**, which has **no sm_61 kernels** and will fail silently at runtime on Pascal. Always pin explicitly:

```powershell
uv pip install torch==2.14.1+cu126 torchvision==0.29.1+cu126 --torch-backend=cu126 --index https://download.pytorch.org/whl/cu126
```

**After torch 2.14 reaches end-of-life:** stay on 2.14 forever, or build PyTorch from source against CUDA 12.x with `TORCH_CUDA_ARCH_LIST="6.1"`.

---

## 5. Environment Variables (set before importing torch)

```powershell
# Target Pascal compute capability for any JIT kernels
$env:TORCH_CUDA_ARCH_LIST = "6.1"

# Reduce allocator fragmentation on 8 GB cards
$env:PYTORCH_CUDA_ALLOC_CONF = "max_split_size_mb:128,expandable_segments:True"

# Disable Triton (required — torch.compile Triton requires sm_70+)
$env:TORCHINDUCTOR_USE_TRITON = "0"

# Persistent cuBLAS workspaces (avoids per-op allocation)
$env:TORCH_CUBLAS_WORKSPACE_CACHE = "1"

# TF32 is a no-op on Pascal — explicitly disable
$env:NVIDIA_TF32_OVERRIDE = "0"
```

---

## 6. Key Operational Rules

| Rule | Reason |
|------|--------|
| **One heavy model at a time** | ~6.6 GB effective VRAM is shared by all lanes; `vram_manager` arbitrates between Ollama and ComfyUI |
| **Batch size = 1** | Pascal has no headroom for batching; batch >1 OOMs on 8 GB |
| **Cap context length** | KV cache grows linearly with context; unbounded context = OOM |
| **`OLLAMA_KEEP_ALIVE=5m`** | Keeps models resident but reclaimable when another lane needs VRAM |
| **`--force-fp32` for ComfyUI** | FP16 VAE overflows to solid black on Pascal; removing forced VAE dtype flags lets `vae_dtype()` pick per-model |
| **Never pass `--fp16-vae` or `--force-fp16`** | FP16 VAE decode produces NaN → black images on Pascal |
| **Close browser tabs before inference** | Browser HW acceleration uses the shared GPU pool |
| **Disable desktop transparency effects** | Minor VRAM savings on the sole display adapter |

---

## 7. Quick Diagnostic Commands

Run these whenever a GPU op fails on this machine:

```powershell
python -c "import torch; print(torch.__version__, torch.version.cuda)"
python -c "import torch; print(torch.cuda.get_device_capability())"
python -c "import torch; print(torch.cuda.get_arch_list())"
nvidia-smi
```

- `torch.version.cuda` must be `12.6` (not 13.x)
- `get_device_capability()` must return `(6, 1)`
- `get_arch_list()` must include `sm_61`

If any of these is wrong, reinstall torch from the cu126 index.

---

## 8. Contradictions Resolved (2026-12-27)

Two older docs carried stale or conflicting hardware facts. This document is the authoritative source:

| Topic | Stale claim (older doc) | Corrected claim (this doc) | Source of truth |
|-------|------------------------|---------------------------|-----------------|
| Last Pascal torch wheel | `torch==2.5.0+cu124` | `torch==2.14.0+cu126` | `best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026.md`, AGENTS.md, comfyui-performance-guide |
| FP16 throughput | "FP16 elementwise 2× FP32" | FP16 runs at 1/64th FP32 throughput | `fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026.md`, `comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026.md`, AGENTS.md |

---

## Related

- [[pascal-gpu-optimization-2026]] — ComfyUI/PyTorch optimization settings for Pascal (launch flags, ACE-Step config, TorchAO INT8, llama.cpp)
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] — ComfyUI dtype (fp16/bf16/fp32/fp8) management and black-image debugging
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026]] — FP32 precision rationale, GGUF quantization → VRAM sizing, model fit tables
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] — KV cache management per installed Ollama model
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026]] — Five GPU lanes and VRAM arbitration in the current stack
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026]] — VAE tiled decode and low-VRAM decode strategies
- [[flux-vae-fp16-nan-black-images-pascal-2026]] — FLUX VAE fp16 → black images root cause and fix
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] — Custom CUDA / DP4A SageAttention shim on Pascal
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] — torch 2.14+cu126 best practices (version pinning, dtype rules, memory budgeting)
