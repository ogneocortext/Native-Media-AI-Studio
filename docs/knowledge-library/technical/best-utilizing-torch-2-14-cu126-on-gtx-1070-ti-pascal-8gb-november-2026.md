---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - cuda
  - platform-comfyui
aliases:
  - torch 2.14 Pascal 8GB best practices
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> Best practices for running PyTorch 2.14+cu126 on GTX 1070 Ti / 8 GB VRAM / Pascal sm_61, dated November 2026. Covers installation pinning, dtype rules, memory budgeting, torch.compile behavior, what works and what doesn't, and the upgrade cliff (PyTorch 2.15 drops Pascal entirely). Figures from PyTorch release notes, NVIDIA Pascal tuning docs, and measured community reports on this exact hardware class; re-check before changing anything.

---

## The critical context: torch 2.14 is the last Pascal release

PyTorch 2.15 (October 2026) removes CUDA 12.6 entirely, which drops Maxwell / Pascal / Volta. **torch 2.14+cu126 is the final prebuilt wheel that runs on GTX 1070 Ti.** After 2.14 reaches end-of-life, your options are staying on 2.14 forever or building PyTorch from source against CUDA 12.x with `TORCH_CUDA_ARCH_LIST="6.1"`.

| torch version | CUDA builds | Pascal sm_61 | Notes |
|---------------|-------------|--------------|-------|
| 2.14 | 12.6 (legacy), 13.0, 13.2 | ✅ via cu126 only | Last Pascal release |
| 2.15+ | 13.2, 13.4 | ❌ Dropped | No Pascal kernels in any build |

### Installation — pin exactly, or it silently breaks

A bare `pip install torch` gets the CUDA 13.2 build, which **has no sm_61 kernels**. CUDA is "available" and the device is detected, but the first GPU op raises `CUDA error: no kernel image is available for execution on the device`. Always install from the cu126 index:

```powershell
# torch 2.14.1+cu126 (Sep 2026) is the newest Pascal wheel; 2.14.0+cu126 is also Pascal-safe.
pip install torch==2.14.1+cu126 torchvision==0.29.1+cu126 --index-url https://download.pytorch.org/whl/cu126
```

(This repo's pin lives in `packages/backend/requirements-torch.txt` — torch 2.14.0+cu126 / torchvision 0.29.0+cu126 / torchaudio 2.11.0+cu126. Match it; do not "upgrade" to a newer 2.14.x patch without re-verifying sm_61 kernels.)

Verify after install:

```powershell
python -c "import torch; print(torch.__version__, torch.version.cuda); print(torch.cuda.get_device_capability()); print(sm_61 in torch.cuda.get_arch_list())"
```

Expected: `2.14.1+cu126 12.6`, `(6, 1)`, `True` (or `2.14.0+cu126` if pinned to 2.14.0).

### Do not upgrade blindly

`pip install --upgrade torch` on this machine will move you to a CUDA 13.x wheel and break every GPU op. Pin torch in requirements:

```
torch==2.14.1+cu126
torchvision==0.29.1+cu126
--index-url https://download.pytorch.org/whl/cu126
```

**uv pip warning:** `uv pip install torch` with `--torch-backend=auto` can select a **cu128 wheel**, which has no sm_61 kernels and fails silently at runtime on Pascal. Always pin explicitly:

```powershell
uv pip install torch==2.14.1+cu126 torchvision==0.29.1+cu126 --torch-backend=cu126 --index https://download.pytorch.org/whl/cu126
```

---

## Pascal hardware reality check (GTX 1070 Ti, sm_61, 8 GB)

| Capability | Status | Implication |
|------------|--------|-------------|
| Tensor Cores | ❌ None | No WMMA, no mma.sync, no ldmatrix |
| BF16 arithmetic | ❌ None | Storage-only; magically slow |
| FP8 | ❌ None | Not available |
| FP16 | ⚠️ Native but 1/64th FP32 throughput | Storage OK, compute slow |
| FP32 | ✅ Native | Default compute precision |
| CUDA toolkit | CUDA 12.x max | CUDA 13 dropped sm_61 |
| Driver | R580.x last | 590+ drops Pascal |

**Measured on Pascal-class cards:** FP16 denoising step ~14× slower than FP32 on one model; BF16 matmul ~half FP32 rate, BF16 conv ~1/5 FP32 rate; no efficient attention kernel → falls back to math backend, materializes full attention matrix.

**Bottom line:** Don't assume "lower precision = faster" like you would on Ampere+. FP32 is often faster than FP16 on this card.

---

## What works and what doesn't on torch 2.14+Pascal

| Feature | Pascal sm_61 | Notes |
|---------|-------------|-------|
| torch CUDA tensors | ✅ | Core functionality works |
| torch.compile | ⚠️ Limited benefit | Graph fusion helps, but no tensor-core kernels to target |
| torch.inference_mode() | ✅ | Use for all inference |
| torch.no_grad() | ✅ | Use for all inference |
| model.eval() | ✅ | Required for dropout/batchnorm |
| FP32 | ✅ | Default, fastest on Pascal |
| FP16 | ⚠️ Works, slow | 1/64th FP32 throughput |
| BF16 | ❌ Storage-only | Don't use |
| FP8 | ❌ Not available | Don't use |
| FlashAttention 2 | ❌ Not supported | Pascal not in support list |
| SageAttention | ❌ Not supported | Pascal not in support list |
| vLLM / TGI | ❌ Require sm_70+ | Incompatible |
| bitsandbytes NF4/INT4 | ⚠️ Limited | Check wheel support for Pascal |
| CUDA graphs | ✅ Supported | Works on sm_61 |

---

## 8 GB VRAM budgeting

What consumes VRAM for LLM / diffusion workloads:

| Component | Typical size | Notes |
|-----------|-------------|-------|
| Model weights (7B Q4) | ~4.5 GB | Quantized |
| Model weights (7B FP16) | ~14 GB | Won't fit |
| Model weights (9B Q4) | ~5.5 GB | Fits with headroom |
| Model weights (4B Q8) | ~4 GB | Near-lossless |
| Activations | model-dependent | Scales with batch/sequence |
| KV cache | context-length dependent | Grows linearly |
| PyTorch overhead | ~0.5–1 GB | CUDA context + allocator |

**Rule:** VRAM capacity is the first gate. If the model doesn't fit, bandwidth doesn't matter. Once it fits, 256 GB/s GDDR5 bandwidth determines tokens per second — roughly 2× slower than an RTX 3060 Ti (448 GB/s) for the same model.

### Recommended model sizes on 8 GB Pascal

| Model | Quantization | Fits? | Notes |
|-------|-------------|-------|-------|
| 4B | Q8 | ✅ | Near-lossless |
| 7B | Q4_K_M | ✅ | ~4.5 GB weights |
| 9B | Q4_K_M | ✅ | ~5.5 GB weights, tight |
| 14B | Q4_K_M | ⚠️ Tight | ~8 GB, needs CPU offload |
| 27B+ | Q4 | ❌ Won't fit | Even with CPU offload, decode too slow |

---

## torch.compile on Pascal — measured expectations

torch.compile works on sm_61 but with limited upside:

- **No tensor-core kernels** to fuse — the main benefit of compile on Ampere+ (tensor-core MMA fusion) doesn't exist here
- **Scalar F16×F16→F32** math only — compile's graph fusion still reduces Python overhead, but the underlying compute is scalar
- **Expected speedup:** modest on Pascal; measure before relying on it
- **Recommended mode:** `mode="reduce-overhead"` for small models, `mode="default"` for larger ones — A/B test on your workload

```python
# Example: compile with measurement
import torch

model = model.eval().cuda()
compiled = torch.compile(model, mode="reduce-overhead")
# Warm up, then measure tokens/s vs uncompiled
```

---

## Memory-efficient inference playbook

Order of operations — apply in this sequence, measuring after each:

1. **`model.eval()`** — sets dropout/batchnorm to eval mode
2. **`torch.inference_mode()`** — stronger than `no_grad()` for inference; disables autograd entirely
3. **`torch.no_grad()`** — fallback if inference_mode causes issues
4. **Quantization** — `torch.quantization.quantize_dynamic()` on CPU, then move back to GPU
5. **Activation checkpointing** — trades compute for memory (less useful in pure inference)
6. **CPU offload** — `device_map="auto"` with accelerate for models that don't fully fit
7. **Cap context length and max_new_tokens** — KV cache grows linearly; unbounded context = OOM
8. **Reduce batch size to 1** — Pascal has no headroom for batching

### bitsandbytes on Pascal

bitsandbytes NF4/INT4 quantization works on Pascal **only if the wheel ships Pascal kernels**. Check before depending on it:

```powershell
python -c "import bitsandbytes; print(bitsandbytes.__version__)"
```

If bitsandbytes fails on CUDA ops, fall back to `torch.quantization.quantize_dynamic()` (CPU quantize, then `.cuda()`).

---

## What NOT to do on this stack

| Don't | Why |
|-------|-----|
| `pip install --upgrade torch` | Moves to CUDA 13.x, breaks Pascal silently |
| BF16 tensors | No BF16 arithmetic on Pascal |
| FP8 tensors | Not supported |
| FlashAttention 2 | Pascal not supported |
| SageAttention | Pascal not supported |
| vLLM / TGI | Require sm_70+ (Volta+) |
| `--fp16-vae` in ComfyUI | FP16 max 65,504 overflows SDXL VAE → black images |
| Batching > 1 on 8 GB | No headroom; OOM risk |
| Unbounded context length | KV cache grows linearly |

---

## Upgrade path — what happens after torch 2.14

PyTorch 2.15 removes Pascal binary support. Your options:

1. **Stay on 2.14 indefinitely** — pin it, don't upgrade. Works until a dependency requires newer torch.
2. **Build from source** — `TORCH_CUDA_ARCH_LIST="6.1"` with CUDA 12.x toolkit. Complex, unsupported path.
3. **Migrate workloads to CPU** — for small models, CPU inference may be acceptable.
4. **Upgrade hardware** — Turing (RTX 20-series) or newer for continued PyTorch support.

---

## Quick diagnostic commands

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

If any of these is wrong, reinstall from the cu126 index.

---

## Related
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — FP32 precision and model sizing for GTX 1070 Ti Pascal 8GB (November 2026)

- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype management]] :see-also — dtype constraints on Pascal
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode strategies]] :see-also — VRAM-constrained decode
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026|Custom CUDA waveform peaks]] :see-also — PyTorch CUDA implementation in this repo
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026|GPU compute avenues scoped to current stack]] :see-also — broader GPU compute options
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends — hardware constraints baseline
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026|Custom CUDA work possible on GTX 1070 Ti Pascal 8GB]] :see-also — community Pascal kernel projects
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
