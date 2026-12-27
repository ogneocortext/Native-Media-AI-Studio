---
tags:
  - performance
  - hardware-pascal
  - hardware-8gb
  - cuda
aliases:
  - Pascal GPU Optimization 2026
  - GTX 1070 Ti Guide
  - sm_61 Constraints
cssclasses:
  - performance-guide
date: 2026-12-27
type: concept
---

# Pascal GPU Optimization Guide — GTX 1070 Ti / sm_61

> **Last Updated:** 2026-12-27
> **Hardware baseline:** GTX 1070 Ti 8 GB VRAM / Pascal (sm_61) / Windows 11 — see [[gtx-1070-ti-pascal-hardware-reference-2026]] for the master hardware reference (specs, precision, VRAM budget, torch pinning, driver ceiling)
> **Status:** Active — all recommendations verified against December 2026 toolchain

---

## 0. Hardware Baseline (see master reference)

[[gtx-1070-ti-pascal-hardware-reference-2026]] is the authoritative source for:
- Pascal architecture specs (GP104, sm_61, 8 GB GDDR5, 256 GB/s, 180 W TDP)
- Precision capabilities (FP32 native, FP16 at 1/64th FP32, no BF16/FP8/tensor cores)
- Effective VRAM (~6.6 GB after Windows WDDM reservation, no iGPU)
- Driver ceiling (580.x; 590+ drops Pascal)
- PyTorch version pinning (torch 2.14+cu126 is the last Pascal wheel)

This doc covers the **ComfyUI/PyTorch optimization layer** on top of that hardware baseline: launch flags, ACE-Step config, TorchAO INT8, llama.cpp setup, and Pascal-specific troubleshooting.

---

## 1. Driver Ceiling (applies before any GPU work)

**Do not upgrade past 580.x.** Pascal support was dropped in the 590.x branch. Current driver on this rig: 582.78 — above the last documented Pascal branch but below the confirmed 590+ drop; CUDA verified working, do not upgrade further.

```powershell
nvidia-smi --query-gpu=driver_version --format=csv,noheader
```

Recommended: NVIDIA Studio Driver 580.x branch.

---

## 2. PyTorch Version Pinning

**torch 2.14.1+cu126 (Sep 2026) is the newest Pascal wheel**; torch 2.14.0+cu126 is also Pascal-safe. PyTorch 2.15 removes CUDA 12.x wheels entirely and CUDA 13.x drops sm_61. A bare `pip install torch` will get a CUDA 13.x build with **no sm_61 kernels** — every GPU op will fail.

```powershell
# Verify Pascal support
python -c "import torch; print(torch.__version__); print(torch.version.cuda); print(torch.cuda.get_device_capability(0))"
# Expected: 2.14.1+cu126 or 2.14.0+cu126, 12.6, (6, 1)

# Install Pascal-compatible wheel
pip install torch==2.14.1 torchvision==0.29.1 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu126
```

Do not `pip install --upgrade torch` on this machine — it moves to CUDA 13.x and breaks every GPU op. Pin torch in `packages/backend/requirements-torch.txt` and match it.

**uv pip warning:** `uv pip install torch` with `--torch-backend=auto` can select a **cu128 wheel**, which has no sm_61 kernels and fails silently at runtime on Pascal. Always pin explicitly:

```powershell
uv pip install torch==2.14.1 torchvision==0.29.1 --torch-backend=cu126 --index https://download.pytorch.org/whl/cu126
```

When torch 2.14 reaches end-of-life: stay on it forever, or build PyTorch from source against CUDA 12.x with `TORCH_CUDA_ARCH_LIST="6.1"`.

---

## 3. Environment Variables (set before importing torch)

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

## 4. PyTorch Runtime Settings (apply after importing torch)

```python
import torch

# Pascal has no TF32 — disable explicitly
torch.backends.cuda.matmul.allow_tf32 = False
torch.backends.cudnn.allow_tf32 = False

# cuDNN autotuner: benchmark=True picks the best conv kernel for fixed sizes
# Disable if input sizes vary wildly (avoids per-shape autotune overhead)
torch.backends.cudnn.benchmark = True

# Create tensors directly on GPU (avoids host→device copy)
# Bad: torch.randn(1000, 1000).cuda()
# Good: torch.randn(1000, 1000, device="cuda")

# Use FP16 for storage, FP32 for compute on Pascal (see hardware reference §2)
dtype = torch.float16  # storage only; matmul accumulates in FP32
```

---

## 5. Attention Backend Selection

On Pascal, only the **math** SDPA kernel is available. FlashAttention and memory-efficient attention require sm_80+.

```python
import torch

# Force math kernel (auto-selected on Pascal, but be explicit)
with torch.nn.attention.sdpa_kernel(torch.nn.attention.SDPBackend.MATH):
    output = scaled_dot_product_attention(q, k, v)
```

**Never** enable FlashAttention or cuDNN attention on Pascal — runtime failure.

---

## 6. torch.compile on Pascal

`torch.compile()` **does not work** on Pascal with default settings:

```
GPUTooOldForTriton: Found NVIDIA GeForce GTX 1070 Ti which is too old
to be supported by the triton GPU compiler, which requires sm >= 7.0
```

**Safe alternatives:**

- `torch.compile(model, backend="eager")` — traces, no kernel fusion
- `torch.compile(model, backend="aot_eager")` — minimal graph optimization

**Recommendation:** Disable `torch.compile` entirely on Pascal. Tracing overhead outweighs eager-mode benefits on small models.

---

## 7. ComfyUI Dynamic VRAM (v0.18+, 2026-03-25+)

ComfyUI v0.18.0+ ships **Dynamic VRAM** by default on NVIDIA GPUs — a custom
PyTorch VRAM allocator that replaces the old model-offloading approach:

| Aspect | Old model management | Dynamic VRAM |
|--------|---------------------|--------------|
| Unloading | `POST /free` to drop weights from VRAM to RAM | Uncommitted memory allocations held for model lifetime |
| `--lowvram` | Splits model loading, streams parts from RAM | **Ignored** (no effect when Dynamic VRAM is active) |
| `--novram` | Keeps weights in CPU, moves active compute to GPU | Last resort, 50–70% slower |
| `--normalvram` | Forces standard mode | Use only when Dynamic VRAM causes fragmentation OOM |
| `--reserve-vram N` | Reserves N GB for OS | Still works, reserve 2–4 GB recommended |
| `--preview-method none` | Disables preview generation | Still recommended (~0.5–1 GB saved) |

**Behavioral changes on Pascal:**

- ComfyUI no longer unloads models from VRAM back to RAM. Instead, weights
  are held in uncommitted (pageable) memory. Windows can reclaim this memory
  when needed, but ComfyUI doesn't push to pagefile.
- Model loaders execute almost instantly (safetensors mapped to uncommitted
  memory, assigned by pointer).
- VRAM utilization appears higher — this is normal, indicating effective use.
- OOM from insufficient weight offloading "should be fully resolved" per
  ComfyUI blog, but fragmentation-related OOM is still possible on some
  workflows.

**Launch flag guidance for this rig:**

```
--vram-headroom 2 --preview-method none --disable-smart-memory
--disable-pinned-memory --use-split-cross-attention --force-fp32
```

- `--force-fp32` is required (FP16 VAE overflows to black images on Pascal;
  see [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]])
- `--disable-smart-memory` was A/B-verified 2026-11-29: same speed,
  ~1.5 GB lower peak VRAM, ~4.5 GB lower idle VRAM vs smart-memory ON
- Do **not** pass `--lowvram` — it's ignored when Dynamic VRAM is active
- Do **not** pass `--fp16-vae` or `--force-fp16` — FLUX `ae.safetensors`
  decode to solid black; `vae_dtype()` picks per-model without flags

---

## 8. ACE-Step Tier 3 Configuration (GTX 1070 Ti)

```python
# Server-side overrides for Pascal
config = {
    "device": "cuda:0",
    "use_flash_attention": False,  # Pascal → SDPA math kernel
    "compile_model": False,  # Triton unavailable on sm_61
    "offload_to_cpu": True,  # Required for 8GB budget
    "offload_dit_to_cpu": True,  # Offload DiT when LM runs
    "quantization": "int8",  # Essential for weight fit
    "max_batch_size": 1,  # OOM guard
    "dtype": "float16",  # storage on Pascal; matmul accumulates in FP32
}
```

---

## 9. TorchAO Quantization (INT8 Only)

TorchAO supports INT8 weight-only and INT8 dynamic quantization on Pascal. FP8/MXFP8 require sm_80+ and are **not** available.

```python
from torchao.quantization import Int8WeightOnlyConfig, quantize_

quantize_(model, Int8WeightOnlyConfig())
```

| Config | Memory Reduction | Speed | Pascal? |
|--------|-----------------|-------|---------|
| INT8 weight-only | ~2× | High | ✅ Yes |
| INT8 dynamic (weight + activation) | ~2× | Very High | ✅ Yes |
| FP8 weight-only | ~2× | Very High | ❌ No (sm_80+) |
| MXFP8 dynamic | ~2× | Very High | ❌ No (sm_80+) |

**Recommendation:** Use INT8 weight-only via TorchAO. The ACE-Step `quantization="int8"` config is sufficient for most workloads.

---

## 10. llama.cpp for LLM Inference (Pascal-Optimized)

llama.cpp is the **only maintainable LLM inference path** for Pascal. vLLM, SGLang, and TGI require sm_70+.

```bash
# Build llama.cpp for Pascal against CUDA 12.x
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=61 -DCUDA_TOOLKIT_ROOT_DIR="/usr/local/cuda-12.2"
cmake --build build --config Release -j
```

**Runtime flags for 8GB:**
- `-ngl 35` (offload as many layers as fit — experiment)
- `-c 4096` (context size — Pascal memory bandwidth makes long context slow)
- `--main-gpu 0`

**Ollama note:** Ollama wraps llama.cpp but hides KV-cache/batch knobs. For Pascal, prefer direct llama.cpp or build Ollama from source with flash attention disabled (see [[ollama-utilization-2026|ollama model utilization]]).

---

## 11. Windows-Specific Considerations

| Setting | Effect on Pascal |
|---------|------------------|
| HAGS (Hardware GPU Scheduling) | ❌ No VRAM benefit — scheduling only |
| Browser HW acceleration | ⚠️ Uses shared GPU pool — close tabs before inference |
| Transparency effects | ⚠️ Minimal VRAM impact |
| Driver version | ✅ Use Studio Driver 580.x (590+ drops Pascal) |
| iGPU for display | N/A — this rig has no iGPU; GTX 1070 Ti is the sole display adapter |

---

## 12. Performance Expectations (GTX 1070 Ti, 8GB)

| Operation | Expected Time |
|-----------|---------------|
| Model load (INT8 + CPU offload) | 30–60s |
| LTX-2.3 25f 768×512 | ~210s (~3.5 min) |
| Wan 2.2 5B GGUF 480p 81f | 2–10 min per clip |
| AnimateDiff 512×512 16f | 30–60s |
| VAE decode (tiled) | 5–15s |
| LLM token generation (llama.cpp) | 10–30s |

**Total music video generation:** ~2–5 minutes per 30s audio clip at 8 steps.

---

## 13. Troubleshooting

### "CUDA error: no kernel image is available for execution on the device"

- Cause: PyTorch version dropped Pascal support
- Fix: Stay on `torch==2.14.0+cu126` or build from source with `TORCH_CUDA_ARCH_LIST="6.1"`

### "GPUTooOldForTriton"

- Cause: `torch.compile()` invoked on Pascal
- Fix: Set `compile_model=False` or `backend="eager"`

### OOM during generation

- Cause: Batch size >1 or insufficient CPU offload
- Fix: Set `max_batch_size=1`, enable CPU offload, close other GPU lanes

### Slow inference (>10 min for short clip)

- Cause: Missing INT8 quantization, FP16 compute instead of FP32 storage, or excessive offload thrashing
- Fix: Verify `quantization="int8"`, `dtype="float16"` (storage), `use_flash_attention=False`

### Driver 590+ breaks CUDA

- Cause: Pascal support dropped in 590+
- Fix: Roll back to 580.x branch Studio Driver

---

## Sources

- NVIDIA Pascal Tuning Guide (docs.nvidia.com/cuda/pdf/Pascal_Tuning_Guide.pdf)
- PyTorch CUDA Environment Variables (docs.pytorch.org, updated Sep 2026)
- eric-cgn/inference-engine — PyTorch 2.5.1 from source for sm_61 (May 2026)
- killollik/obsolete-gpu-ai-lab — Pascal inference engine matrix (2026)
- ndelor.me — Practical Local AI, VRAM budgeting, iGPU display offload (Jan 2026)
- alexanderharte.com — Wan 2.2 on 8GB VRAM with GGUF (Oct 2026)
- lilys.ai — Wan 2.2 GGUF + Lightx2v ComfyUI tutorial (Oct 2026)
- insiderllm.com — Local AI video generation guide (2026)
- [[python-environment-management]] — PyTorch wheel matrix and environment decoupling
- [[video-generation-vram-2026]] — 8GB video model feasibility
- [[ollama-utilization-2026|ollama model selection]] — Ollama model selection and VRAM management
- [[hardware-verified-models]] — 8GB VRAM model matrix

---

## See Also

- [[gtx-1070-ti-pascal-hardware-reference-2026]] — master hardware reference (specs, precision, VRAM budget, torch pinning, driver ceiling)
- [[video-generation-vram-2026]] — Video model VRAM requirements for 8GB
- [[ollama-utilization-2026|ollama model utilization]] — Ollama model selection, VRAM budgets, timeout budgets
- [[python-environment-management]] — Python environment selection for Pascal
- [[hardware-verified-models]] — 8GB VRAM model compatibility matrix
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] — ComfyUI dtype management on GTX 1070 Ti Pascal 8GB
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] — Custom CUDA work possible on GTX 1070 Ti Pascal 8GB
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026]] — GPU compute avenues for GTX 1070 Ti Pascal 8GB scoped to current stack

