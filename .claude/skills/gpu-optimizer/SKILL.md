---
name: gpu-optimizer
description: >-
  Optimize a Pascal (sm_61) GPU — GTX 1070 Ti — for maximum AI inference
  speed on 8 GB VRAM. Detects the GPU, checks the driver ceiling, applies
  PyTorch Pascal runtime settings, and reports VRAM/optimization status.
  Based on docs/knowledge-library/performance/pascal-gpu-optimization-2026.md (October
  2026 research).
---

# GPU Optimizer — Pascal (GTX 1070 Ti / sm_61)

Use this skill when you need to optimize a Pascal GPU for AI workloads.
It covers driver constraints, PyTorch version pinning, runtime settings,
VRAM optimization, and quantization strategy.

## When to use

- A GTX 1070 Ti (or any Pascal sm_61 card) is the primary GPU
- AI inference (ComfyUI, ACE-Step, llama.cpp, Ollama) is slow or OOMing
- You need to verify the GPU is configured correctly before generation
- You want to apply Pascal-specific PyTorch settings programmatically

## The Pascal Reality (October 2026)

| Constraint | Detail | Impact |
|------------|--------|--------|
| No Tensor Cores | sm_61 predates them | No FP16/INT8 matrix acceleration |
| No FlashAttention | Requires sm_80+ | SDPA math kernel only |
| No torch.compile (Triton) | Requires sm_70+ | Disable, use eager backend only |
| No BF16 / TF32 | Not in hardware | Use FP16 (2x FP32 on regular cores) |
| Driver ceiling | 580.x last documented branch | 590+ drops Pascal entirely |
| PyTorch pin | 2.14.0+cu126 (project pin) | default PyPI wheels dropped sm_61 at 2.8.0 — use the cu126 index |

**Key insight:** FP16 elementwise ops on Pascal run at 2× FP32 throughput on
regular CUDA cores, but FP16 matmul/GEMM has **no Tensor Core acceleration** —
compute falls through to FP32 accumulators, so matmul-bound workloads (denoise,
rerankers) see no FP16 speedup and can be slower due to conversion overhead.
Don't assume "lower precision = faster" like you would on Ampere+.

## The Optimization Module

**`tools/gpu_optimizer.py`** — import-safe module that detects and optimizes
Pascal GPUs.

### CLI

```powershell
python tools/gpu_optimizer.py
```

Outputs a GPU status report and applies Pascal optimizations if torch is
available. Exits non-zero if the driver exceeds the Pascal ceiling.

### Python API

```python
from tools.gpu.gpu_optimizer import detect_gpu, optimize_for_pascal, report_gpu_status

# Just inspect
info = detect_gpu()
print(info.name, info.compute_capability, info.is_pascal)

# Apply optimizations (safe without torch)
report = optimize_for_pascal(info)
for item in report.applied:
    print(f"OK: {item}")
for item in report.recommendations:
    print(f"REC: {item}")
for e in report.errors:
    print(f"ERROR: {e}")

# Full status report
print(report_gpu_status(info))
```

## What the Optimizer Does

1. **Detects GPU** via nvidia-smi (name, driver, VRAM, compute capability)
2. **Checks driver ceiling** — errors if driver >= 590.x (Pascal dropped);
   warns for 581–589 (above the last documented 580.x branch)
3. **Detects torch** lazily — import-safe without torch installed
4. **Applies Pascal runtime settings:**
   - Disables TF32 (no TF32 units on Pascal)
   - Enables cuDNN benchmark autotuner
   **Recommends** (not applied programmatically):
   - `torch.float16` dtype (2× FP32 elementwise throughput; FP16 matmul has NO tensor-core speedup on sm_61)
   - Disables torch.compile (Triton requires sm_70+)
   - Avoids BF16 (bitwise-emulated, ~10× slower)

## VRAM Optimization for 8GB

**This rig has no iGPU** — the GTX 1070 Ti is the sole display adapter
(verified 2026-12-22: `Win32_VideoController` lists one adapter). The
desktop burns ~1.4 GB VRAM permanently; the generic iGPU-offload advice does
not apply. Mitigate with ComfyUI `--vram-headroom 2` instead.

| Optimization | VRAM Saved | Priority |
|--------------|------------|----------|
| iGPU for display | ~1.4 GB | N/A — no iGPU on this rig |
| INT8 quantization | ~2–4 GB | High |
| CPU offload (DiT/model) | 4–5 GB | High |
| CPU offload (VAE) | 0.5–1 GB | Medium |
| Tiled VAE decode | Variable | Medium |
| Batch size = 1 | Required | Critical |

## Driver Management

**Do not upgrade past the 580.x branch.** Driver 590+ drops Pascal,
Maxwell, and Volta support. This rig runs 582.78 — above the last
documented Pascal branch but below the confirmed 590+ drop, with CUDA
verified working; treat it as the ceiling and do not upgrade further.

```powershell
# Check current driver
nvidia-smi --query-gpu=driver_version --format=csv,noheader

# If >= 590.x, roll back to a 580.x-branch Studio Driver
```

## PyTorch Installation for Pascal

Use the project pin — `torch==2.14.0+cu126` from the cu126 wheel index
(`packages/backend/requirements-torch.txt`). Default PyPI wheels dropped
sm_61 starting with torch 2.8.0, which is why `comfyui-cuda` must never be
installed from plain PyPI.

```powershell
pip install torch==2.14.0 torchvision==0.29.0 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu126
```

For custom CUDA extensions, build against the CUDA v12.4 toolkit with
`TORCH_CUDA_ARCH_LIST=6.1` (v13.x toolkits dropped Pascal entirely).

## LLM Inference on Pascal

**llama.cpp is the only maintainable path.** vLLM, SGLang, and TGI require
sm_70+. Build llama.cpp:

```bash
cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=61
cmake --build build --config Release -j
```

Runtime flags for 8GB: `-ngl 35` (layers on GPU), `-c 4096` (context).

Ollama wraps llama.cpp but hides KV-cache/batch knobs — prefer direct
llama.cpp or build Ollama from source with flash attention disabled.

## Related Documentation

- [[pascal-gpu-optimization-2026]] — Full Pascal optimization guide
- [[video-generation-vram-2026]] — 8GB video model feasibility
- [[ollama-model-ops]] — Ollama model selection and VRAM budgets
- [[python-environment-management]] — Python environment selection

## Verification

Run the optimizer CLI and confirm:
- GPU detected as GTX 1070 Ti / sm_61 (name-match fallback works even under
  a CPU-only torch interpreter)
- Driver below 590.x
- Torch 2.14.0+cu126 in `D:\py-envs\nma-studio-cuda` (the default `python`
  may be CPU-only — the tool now says so instead of reporting non-Pascal)
- No errors reported by `optimize_for_pascal()`
