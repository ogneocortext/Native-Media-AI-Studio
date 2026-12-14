---
tags:
  - performance
  - hardware-8gb
  - cuda
aliases:
  - Pascal ComfyUI
  - GTX 1070 Ti ComfyUI
cssclasses:
  - performance-guide
date: 2026-11-28
type: concept
---

# ComfyUI Pascal GPU Performance Guide (November 2026)

> **Hardware baseline:** GTX 1070 Ti 8 GB VRAM / Pascal (sm_61) / Windows 11
> **ComfyUI version:** v0.48.x — installed instance is v0.48.0 + 28 local/upstream
> commits (`f07fc5e2a`, last touched 2026-12-13); latest stable release is
> v0.48.2 (2026-12-10), v0.48.1 the same day. Pascal-safe torch pins
> (2.14.0+cu126) preserved across the 0.47→0.48 roll-forward.
> **PyTorch:** 2.14.x+cu126 (last prebuilt Pascal wheel — corrected 2026-12-12; earlier revision said 2.8.0, which was stale. PyTorch 2.15 stops publishing CUDA 12.x wheels and CUDA 13.x drops Maxwell/Pascal/Volta entirely, so 2.14 is the final release with sm_61 binaries. Stay on `torch==2.14.1 --index-url https://download.pytorch.org/whl/cu126`.)
> **Companion doc:** [[pascal-gpu-optimization-2026|pascal-gpu-optimization-2026]] (general Pascal optimization)

---

### No iGPU Available (Single GTX 1070 Ti)

This rig has **no integrated GPU** — the GTX 1070 Ti is the sole display adapter. The desktop display burns ~1.4 GB VRAM that cannot be freed via iGPU offload. This makes VRAM even tighter:

- **Effective available VRAM:** ~6.6 GB (8 GB - 1.4 GB display)
- **Mitigation:** Use `--vram-headroom 2` (already in launch flags) to reserve space for the display + OS
- **Alternative:** If a second low-end GPU (e.g., GT 710) is available, install it for display output only — this frees the full 8 GB for inference
- **Reduce display overhead:** Lower desktop resolution, disable transparency effects, close browser tabs before generating

Since ComfyUI 0.43.0 (Oct 2026; the VAE guide dates default-on DynamicVRAM to that release), **Dynamic VRAM is enabled by default** on this stack — verified against the installed source: `comfy/cli_args.py::enables_dynamic_vram()` returns `True` unless `--disable-dynamic-vram`, `--highvram`, `--gpu-only`, `--novram` or `--cpu` is passed. (Two docs carry different version anchors for when it became default — `v0.16.0 / March 2026` here vs `0.43.0` in the VAE guide — but the behavior is verified on the installed 0.48.x: `--lowvram`'s own help text says "Doesn't do anything if dynamic vram is enabled".) This fundamentally changes how launch flags work:

- **`--lowvram` does nothing** when Dynamic VRAM is active (its own help text says so)
- **`--medvram` and `--medvram-sdxl` no longer exist** — they are argparse errors and ComfyUI won't launch
- **`--normalvram`** also no longer exists
- The valid VRAM flags are now: `--gpu-only | --highvram | --lowvram | --novram | --cpu`

**To use `--lowvram` manually**, you must first disable Dynamic VRAM:
```bash
python main.py --disable-dynamic-vram --lowvram
```

**Recommended approach for 8 GB Pascal:** Stay on Dynamic VRAM and add headroom:
```bash
python main.py --vram-headroom 2 --preview-method none
```

> [!warning] Do NOT pass `--fp16-vae` or `--force-fp16` on this card.
> Verified 2026-11-29: forcing fp16 VAE makes the FLUX `ae.safetensors`
> decode to solid black (its `working_dtypes` exclude fp16 by design —
> rectified-flow VAEs overflow the fp16 ceiling). With no flag,
> `vae_dtype()` picks per-model: FLUX → fp32, Wan/LTXV → fp16.
> See [[flux-vae-fp16-nan-black-images-pascal-2026]].

## 2. The `--reserve-vram` Trap

`--reserve-vram` predates Dynamic VRAM and **conflicts with it**. A maintainer explained in issue #15666 that its meaning was "sort-of preserved in dynamic-vram", and users reported that removing it fixed OOM errors. **Do not use both `--reserve-vram` and Dynamic VRAM together.**

Use `--vram-headroom N` instead (counts VRAM from other apps too).

## 3. Recommended Launch Command (8 GB Pascal, SDXL)

**Verified on this machine 2026-11-29** — actual args in `scripts/manage-servers.ps1`:

```bash
python main.py --port 8188 --vram-headroom 2 --preview-method none --disable-smart-memory --disable-pinned-memory --use-split-cross-attention
```

`--disable-smart-memory` was A/B-tested against smart-memory ON (4 back-to-back animagine-xl gens): identical speed (~36–46 s/gen), but smart-memory held ~4.5 GB resident between gens and peaked at 7173 MB vs 5684 MB — wrong trade on a card where no checkpoint fits resident anyway. Numbers recorded in [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]].

> [!note] Two ComfyUI launch paths, different flags (verified 2026-12-12)
> `manage-servers.ps1 -Services comfyui` uses the args above. But the
> **frontend Start button** (`POST /api/services/comfyui/start`) goes through
> `comfyui_manager.start()`, which appends `EXTRA_ARGS` =
> `--disable-pinned-memory --force-fp32` (changed from `--force-fp16` on
> 2026-12-12 — see [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]]).
> So a backend-started ComfyUI runs fp32-forced while a script-started one
> auto-detects (fp16 on Windows Pascal). Same port, different dtype behavior —
> check `comfyui.log`/process cmdline if generation speed or black images
> differ between sessions.

| Flag | Why |
|------|-----|
| `--vram-headroom 2` | Keeps 2 GB free for OS/desktop (replaces `--reserve-vram`) |
| `--preview-method none` | Saves 0.5–1 GB VRAM (previews are a common OOM trigger) |
| ~~`--fp16-vae`~~ | **Removed 2026-11-29** — forces fp16 on VAEs that declare fp16 unsafe (FLUX `ae.safetensors` → black NaN decode). Omit the flag; per-model `working_dtypes` picks correctly. |
| `--disable-smart-memory` | Forces aggressive offloading to system RAM |
| `--disable-pinned-memory` | Avoids pinned-memory issues on Pascal |
| `--use-split-cross-attention` | Memory-efficient attention (recommended for Pascal) |

**Do NOT use:**
- `--lowvram` (no-op with Dynamic VRAM)
- `--medvram` / `--medvram-sdxl` (removed, argparse error)
- `--fast` (enables fp8/tensor-core paths that don't exist on Pascal)
- `--use-flash-attention` (requires sm_80+)
- `--use-sage-attention` (requires Ampere+)
- `--fp8_e4m3fn-unet` (may be ignored by SDXL; test carefully)

## 4. Environment Variables (Set Before Launch)

```powershell
$env:PYTORCH_CUDA_ALLOC_CONF = "max_split_size_mb:128,expandable_segments:True"
$env:TORCH_CUDA_ARCH_LIST = "6.1"
$env:TORCHINDUCTOR_USE_TRITON = "0"
$env:NVIDIA_TF32_OVERRIDE = "0"
```

## 5. VRAM Budget for SDXL on 8 GB Pascal

| Component | VRAM (approx) |
|-----------|---------------|
| CUDA context + cuDNN workspace | 400–800 MB |
| SDXL UNet weights (fp16) | ~5.0 GB |
| Text encoders (CLIP-L + CLIP-G) | ~1.6 GB |
| VAE | ~0.3 GB |
| Latents + activations (1024×1024) | 0.5–1.5 GB |
| VAE decode spike | 1–2 GB |
| Desktop (if GPU-driven) | 0.3–0.8 GB |
| **Total (naive, no offloading)** | **~9–11 GB** |

This exceeds 8 GB, so **offloading is mandatory**. Dynamic VRAM handles this automatically by streaming weights from system RAM.

## 6. Key Insights from November 2026 Research

### fp16 vs fp8 on Pascal
- On Pascal, **fp16 is often faster than fp8** for SDXL because fp8 paths may fall back to emulation. A GTX 1070 user reported fp16 outperforming fp8 after recent ComfyUI updates.
- GGUF quantization (Q4_K_M, Q5_K_S) is the best quantization route for Pascal — it loads instantly and uses less RAM during loading than fp8/fp16.
- `--force-fp16` forces global fp16 and can save 2–3 GB — **but it also forces the VAE path toward fp16-unsafe territory on FLUX models; prefer per-model auto dtype (no VAE flag) since 2026-11-29.**

### Tiled VAE is Critical
- The VAE decode at the end of generation is the #1 OOM trigger on 8 GB cards.
- Use `VAEDecodeTiled` node with `tile_size=512`, `overlap=64`.
- Standard VAE decode at 2048×2048 peaks ~8 GB; tiled at 512 drops to ~0.5 GB.

### Async Offload + Pinned Memory (Enabled by Default)
- ComfyUI enables async offloading and pinned memory by default on NVIDIA GPUs (since December 2025).
- Improves sampling speed 10–50% when weights must be offloaded.
- Gains scale with PCIe bandwidth — PCIe 4.0 16x gives the best results.
- **No action needed** — it's on by default. But `--disable-pinned-memory` may be needed on Pascal if pinned-memory allocation fails.

### VRAM Fragmentation
- SDXL on 8 GB Pascal tends to fragment VRAM over long sessions.
- After ~10–15 generations, OOM errors may appear that make no sense.
- **Fix:** Restart ComfyUI to clear fragmentation.

### System RAM Matters
- Offloaded model weights sit in system RAM. 16 GB is tight; 32 GB is comfortable.
- If the system swaps to SSD, generation crawls — keep weights in RAM, not paged to disk.

## 7. OOM Troubleshooting (Priority Order)

1. **Lower resolution:** 2048 → 1024 → 768 → 512
2. **Disable previews:** `--preview-method none`
3. **Switch to fp8/GGUF model:** Use Q4_K_M or Q5_K_S quants
4. **Use tiled VAE:** `VAEDecodeTiled` with tile_size=512
5. **Lower batch size:** batch_size=1, use batch_count for sequential
6. **Disable ControlNet/post-processing:** FaceDetailer, Hires Fix, Upscale
7. **Restart ComfyUI:** Clears VRAM fragmentation
8. **Last resort:** `--disable-dynamic-vram --novram` (50–70% slower)

## 8. What Does NOT Work on Pascal

| Feature | Why | Alternative |
|---------|-----|-------------|
| FlashAttention | Requires sm_80+ | SDPA math kernel (auto-selected) |
| SageAttention | Requires Ampere+ | Split cross-attention |
| torch.compile (Triton) | Requires sm_70+ | Disable entirely |
| BF16 | Emulated, ~10× slower | FP16 everywhere |
| TF32 | No TF32 units | Disable explicitly |
| NVFP4 | Requires Blackwell | GGUF quants |
| xformers | FP16 issues on Pascal | `--use-split-cross-attention` |
| ComfyUI Desktop app | Dropped Pascal support | Manual install only |

## 9. Sources (November 2026)

- Forge PC: "How to Run ComfyUI on a Low-VRAM Graphics Card" (Nov 15, 2026)
- The People Argue: "ComfyUI Setup Guide" (Sep 19, 2026, v0.36.0)
- Easton: "ComfyUI Low-VRAM Optimization for 6–8GB GPUs" (Jul 21, 2026)
- StableYogi: "Modern AI Image Models on 8GB VRAM" (Sep 6, 2026)
- Machinesoftworks: "Prompt-to-Image on 8 GB GTX 1080" (Aug 9, 2026)
- Samer Al-Qaisi: "Running Image Models on a 6GB GPU" (Oct 29, 2026)
- accyxx/comfyui-8gb-pipelines (GitHub)
- ComfyUI official blog: "New ComfyUI Optimizations for NVIDIA GPUs" (Jan 9, 2026)
- ComfyUI GitHub Discussion #4457 (Pascal-specific performance)
- ComfyUI Docker performance.md (pixeloven/ComfyUI-Docker)

## See Also

- [[pascal-gpu-optimization-2026|pascal-gpu-optimization-2026]] — General Pascal GPU optimization
- [[hardware-verified-models|hardware-verified-models]] — 8GB VRAM model compatibility
- [[backend-gpu-compute-layer-2026|backend-gpu-compute-layer-2026]] — Backend GPU compute layer

## Related

- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Running video, image and 3D gen models on GTX 1070 Ti 8GB Pascal (November 2026)
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — VAE nodes and low-VRAM decode strategies for ComfyUI on GTX 1070 Ti 8GB Pascal (November 2026)
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — LoRAs beneficial for current models on GTX 1070 Ti 8GB Pascal (November 2026)
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — ComfyUI dtype management on GTX 1070 Ti Pascal 8GB (November 2026)
