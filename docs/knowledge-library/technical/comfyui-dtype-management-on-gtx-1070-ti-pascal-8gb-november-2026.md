---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
aliases:
  - ComfyUI dtype Pascal 8GB
cssclasses:
  - technical-guide
date: 2026-11-29
type: synthesis
---

> [!info] Purpose
> ComfyUI dtype (fp16/bf16/fp32/fp8) management on a GTX 1070 Ti / 8 GB VRAM / Pascal sm_61 system, dated November 2026. Explains why dtype keeps coming up when debugging ComfyUI black images and NaN latents, which flags ComfyUI offers, what Pascal supports, and what Devin/Windsurf should look for when stepping through your comfyui files. Figures from ComfyUI source/docs, PyTorch docs, NVIDIA Pascal docs, and measured community reports; re-check before changing anything.

---

## Why dtype keeps coming up in your ComfyUI files

Dtype (the numerical precision each tensor uses) is the single most common source of two failure modes on your card:

1. **Black images** — the sampler or VAE produced `NaN`/`inf` values; when ComfyUI casts the result to 8-bit pixels, every `NaN` becomes 0, which is black. The console shows `RuntimeWarning: invalid value encountered in cast`.
2. **NaN latents** — the diffusion model itself emitted garbage tensors that then decode to black (or gray/green wash) video frames.

On a GTX 1070 Ti (Pascal, sm_61) dtype is not a cosmetic preference. Pascal has **no BF16 arithmetic, no FP8 support, and FP16 runs at 1/64th FP32 throughput** on GP104 (your 1070 Ti chip). Choosing the wrong dtype is the difference between a working render and a silent black frame.

## Pascal dtype capabilities (GTX 1070 Ti, sm_61)

| Format | Pascal support | Notes for your card |
|--------|---------------|---------------------|
| FP32 | ✅ Native | Safe, correct, slowest |
| FP16 | ⚠️ Native but slow | GP104 FP16 throughput is 1/64th FP32; cuBLAS reads FP16, computes in FP32, writes FP16 |
| BF16 | ❌ No arithmetic | PyTorch treats BF16 as storage only; matmuls run through magma_sgemmEx (read BF16, compute FP32); ~half FP32 rate for matmuls, ~1/5 for convolutions |
| FP8 | ❌ No support | Not available on Pascal at all |

**Measured (Tesla P40, same Pascal sm_60/61 class, PyTorch 2.6 + CUDA 12.4):**
- FP16 denoising step: 63.8 s vs FP32: 4.7 s (~14× slower on one model)
- FP16 convolution: 3.5 s vs FP32: 1.8 s for VAE decode (1024×1024)
- BF16 matmul: ~half FP32 rate; BF16 conv: ~1/5 FP32 rate; no efficient attention kernel → falls back to math backend, materializes full attention matrix
- BF16 VAE decode (1024×1024): 3.3 s vs FP32: 1.8 s — and decoded cleanly (0.03/255 avg diff from FP32)

**Bottom line for Pascal:** FP32 is often *faster* than FP16 on your card, and BF16 is storage-only (no speed win). Don't assume "lower precision = faster" like you would on Ampere+.

### Windows vs Linux fp16 auto-detection divergence

ComfyUI's `should_use_fp16()` (comfy/model_management.py) behaves differently on Windows vs Linux for Pascal 10-series cards:

| Platform | Pascal 10-series fp16 | Reason |
|----------|----------------------|--------|
| Windows | `True` — fp16 is preferred when `manual_cast` | `should_use_fp16()` returns `True` on Windows for 10-series GPUs |
| Linux | `False` — fp32 is preferred | Same function returns `False` on Linux ("weird linux behavior where fp32 is faster") |

**What this means for you:** On your Windows 11 machine, ComfyUI may auto-select fp16 for the UNet even on a GTX 1070 Ti, because `should_use_fp16()` treats Windows Pascal 10-series as fp16-capable. On Linux the same card would use fp32. If you're debugging dtype issues across platforms, this divergence is the first thing to check — identical ComfyUI version, identical model, different OS, different dtype.

This matters because the doc above measures FP16 at 1/64th FP32 throughput on GP104 — that hardware truth doesn't change by OS. ComfyUI's Windows preference is a *software* heuristic, not a hardware improvement. If you see faster generation on Linux with fp32 where Windows chose fp16, that's why.

**If you want to force fp32 on Windows Pascal:** pass `--force-fp32` or `--fp32-unet` explicitly. Don't rely on auto-detection.

#### `--force-fp32` semantics (verified against installed ComfyUI source, 2026-12-12)

`--force-fp32` sets a global `FORCE_FP32` flag in `comfy/model_management.py`. It is **not** an absolute override — it disables the fp16/bf16 *auto-selection probes*:

- `should_use_fp16()` → `False`, `should_use_bf16()` → `False` everywhere they are consulted.
- `unet_dtype()` falls through to `torch.float32`; `vae_dtype()` skips fp16/bf16 entries in the model's `allowed_dtypes` → fp32; `unet_manual_cast()` → fp32.
- **Explicit per-component flags still win**: `--fp16-vae`, `--fp16-unet`, `--fp32-text-enc`, etc. are checked *before* the probe cascade, so `--force-fp32 --fp16-vae` still gives an fp16 VAE.
- **`text_encoder_dtype()` does NOT consult `FORCE_FP32`** — text-encoder weights stay fp16 unless `--fp32-text-enc`/`--bf16-text-enc` is passed. "Force fp32" is global for UNet+VAE decisions, not literally every component.
- **Side effect — text encoder device:** `text_encoder_device()` uses `should_use_fp16(prioritize_performance=False)` to choose GPU vs CPU on NORMAL_VRAM. Under `--force-fp32` that returns `False`, so the text encoder can be pushed to **CPU** (unless `--gpu-only` or aimdo memory management is active). Watch prompt-encoding latency after enabling it.
- **Weight storage:** `unet_manual_cast() → fp32` means fp16 checkpoint weights are materialized/stored at fp32 — roughly **2× the weight memory** of an fp16 path, i.e. ~2× the offload/PCIe traffic on an 8 GB card. That is the real cost, more than "activations".
- `--fp16-intermediates` is unaffected (separate flag, not probed through `FORCE_FP32`).

`--force-fp16` is the mirror image: `should_use_fp16()` → `True` globally, so UNet, VAE (when the model's `working_dtypes` allow fp16), and manual-cast all pick fp16 — the ~14× denoise slowdown plus fp16-VAE overflow risk documented above. Never combine the two (they are mutually exclusive in `cli_args`).

---

### GTX 16-series FP16 blacklist

ComfyUI explicitly blacklists GTX 16-series cards (1660, 1650, 1630, T500, T550, T600, MX550, MX450, CMP 30HX, T2000, T1000, T1200) from fp16 — their fp16 is described as "just broken" in `should_use_fp16()`.

Your GTX 1070 Ti (GP104, sm_61) is *not* on this blacklist. On Windows, ComfyUI will consider fp16 for it. On Linux, it won't. This is distinct from the 16-series blacklist — don't confuse the two.


**PyTorch version constraint:** PyTorch 2.14 is the last Pascal wheel. PyTorch 2.15 (CUDA 13.x) drops Pascal binary support entirely. Your backend `nma-studio-cuda` env should stay on 2.14 / CUDA 12.6 (retained as Legacy in 2.14).

## How ComfyUI picks dtypes

ComfyUI decides dtype in this priority order (from `comfy/model_management.py`, `comfy/ops.py`, `comfy/cli_args.py`):

1. **Explicit launch overrides** — `--force-fp32`, `--force-fp16`, `--fp32-unet`, `--fp16-unet`, `--bf16-unet`, `--fp8_e4m3fn-unet`, `--fp8_e5m2-unet`, `--fp8_e8m0fnu-unet`, plus text-encoder (`--fp8_e4m3fn-text-enc`, `--fp16-text-enc`, `--fp32-text-enc`) and VAE (`--fp32-vae`, `--bf16-vae`, `--fp16-vae`, `--cpu-vae`) variants.
2. **Hardware probes** — `should_use_fp16()`, `should_use_bf16()`, `supports_fp8_compute()`, `get_supported_float8_types()`. On Pascal these correctly report: fp16 yes, bf16 no, fp8 no.
3. **Model's own preference** — `BaseModel.manual_cast_dtype` stored in the checkpoint.

The result flows into `pick_operations` in `comfy/ops.py`, which returns one of three module modes per layer:
- `disable_weight_init` — plain modules, loaded later from state dict
- `manual_cast_class` — cast weights on the fly when called (stored dtype ≠ compute dtype)
- `MixedPrecisionOps` — per-layer quantization

### Detailed dtype cascade (comfy/model_management.py)

The `unet_dtype()` function implements this exact priority order:

1. **CLI overrides** — `--fp32-unet`, `--bf16-unet`, `--fp16-unet`, `--fp8_e4m3fn-unet`, etc. — win immediately if present
2. **FP8 check** — If model weights are FP8 and either FP8 compute is supported or the model is too large for FP16 VRAM budget, use FP8 (never on Pascal — no FP8 support)
3. **FP16 with performance priority** — If `PRIORITIZE_FP16` is set (via `--fast` flag) and the device supports fp16
4. **FP16/BF16 by support** — Check `should_use_fp16()` and `should_use_bf16()` in priority order
   - On Windows Pascal 10-series: `should_use_fp16()` returns `True` (fp16 preferred on Windows)
   - On Linux Pascal 10-series: `should_use_fp16()` returns `False` (fp32 preferred)
5. **Manual cast FP16/BF16** — Second pass with `manual_cast=True`, allowing devices that need weight-to-compute dtype upcasting
6. **Fallback** — `torch.float32`

### cuBLAS mixed-precision behavior on Pascal

When ComfyUI loads fp16 weights, cuBLAS does **not** compute in fp16 on Pascal GP104. Instead it:
- **Reads** FP16 weights from memory
- **Computes** in FP32 accumulators
- **Writes** FP16 results back to memory

This means the memory bandwidth savings of fp16 weights are real (2× less VRAM traffic for weights), but the compute speedup is not — the GPU still does FP32 arithmetic. On Pascal GP104, the dedicated FP16 unit handles only 2 FMAs per clock per SM vs 128 for FP32 — hence the 1/64th ratio for pure fp16 ops outside cuBLAS.

### should_use_fp16() per-GPU logic on Pascal

The function contains card-specific logic:
- **GTX 10-series (GP104, sm_61):** `True` on Windows, `False` on Linux
- **GTX 16-series:** Explicitly blacklisted — returns `False` ("FP16 is just broken on these cards")
- **Cards with major < 6:** `False`
- **Cards with major < 7 after manual_cast:** Returns `True` if free VRAM is insufficient for fp32 weights


## VAE dtype — the black-image culprit

This is the dtype issue you will see most often. ComfyUI 0.41.x source (`comfy/sd.py`) lists VAE dtype candidates as **bf16 and fp32 only** — fp16 is *not* a default candidate because it overflows easily.

| VAE dtype | Max representable value | SDXL VAE result | Notes |
|-----------|------------------------|-----------------|-------|
| fp16 | 65,504 | ❌ Black (100% black pixels, avg 0.0) | Values exceed 65,504 → `inf` → `inf - inf = NaN` |
| bf16 | ~3.39×10^38 | ✅ Normal image | Same exponent range as FP32; no overflow |
| fp32 | ~3.40×10^38 | ✅ Normal image | Safest, slightly slower |

Measured: SDXL VAE at fp16 → all-black image with `RuntimeWarning: invalid value encountered in cast` at the `Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))` save step. SD 1.5 VAE at fp16 → fine (smaller latent values never exceed 65,504).

**On your Pascal card:** bf16 is storage-only, so `--bf16-vae` reads BF16 and computes in FP32 via magma_sgemmEx — it works but is slower than FP32 direct. The reliable fixes for black images, in order:
1. `--fp32-vae` — forces VAE to full precision; bulletproof, slowest decode
2. `--cpu-vae` — VAE on system RAM; zero GPU VRAM for VAE, very slow
3. Swap the model file (fp8 → fp16/bf16 build) rather than fighting with flags

ComfyUI's own help text for `--fp16-vae`: *"might cause black images"*. Forcing `--fp16-unet` on a model that expects bf16 is itself a way to manufacture a black image — change one thing at a time.

## ComfyUI Server Config dtype settings

The ComfyUI settings UI exposes (Server Config → Inference):
- **Global floating point precision** — FP16 saves VRAM, FP32 more precise
- **UNET precision** — auto / fp64 / fp32 / fp16 / bf16 (bf16 recommended for cards that support it — *not* Pascal)
- **VAE precision** — controls VAE compute precision
- **Text Encoder precision** — auto / fp16 / bf16 / fp32 variants
- **Run VAE on CPU** — saves VRAM, slow
- **Reserved VRAM (GB)** — `--reserve-vram N`, hold back headroom for OS/WDDM

On Pascal leave UNET/Text Encoder at `auto` (probes correctly report no bf16). Set VAE precision to `fp32` if you see black images.

## dtype by model family on 8 GB Pascal

| Model | Recommended dtype | Why |
|-------|------------------|-----|
| FLUX.2 Klein GGUF Q4_K_M | base Q4 + `--fp32-vae` | Small base leaves VRAM headroom; fp8 VAE black images are common on Pascal |
| FLUX.1 dev GGUF Q4_K_S | Q4 + `--fp32-vae` | ~6.8 GB base is tight; fp16 UNET on bf16-expecting model = black |
| FLUX.1 schnell GGUF Q4_K_S | Q4 + `--fp32-vae` | Apache 2.0, 4-step drafts |
| SDXL base FP16 | FP16 UNET + `--bf16-vae` or `--fp32-vae` | SDXL VAE overflows at fp16; UNET fp16 is fine |
| SD 1.5 | FP16 throughout | SD 1.5 VAE tolerates fp16 fine |
| Wan 2.2 TI2V-5B Q8_0 | Q8_0, **no VAE flag** (auto → fp16) | Video VAE NaN → black frames; SageAttention + fp16 accumulation is a common Wan black-frame cause. Verified 2026-11-29: blanket `--fp32-vae` upcasts Wan/LTXV VAEs to ~2.7 GB — only use it if black frames actually appear |
| LTX-Video 2B Q4 | Q4, **no VAE flag** (auto → fp16) | Fits at floor; avoid fp16 VAE *flag* — auto dtype already picks correctly per model |

## VAE dtype handoff issues — ACE-Step / MusicDCAE

A newer class of dtype bug on Pascal 10-series is the **latent-to-VAE dtype handoff**, first reported in ComfyUI issue #16403 (2026-09-18). The symptom is not a black image — it's a hard runtime error:

```
RuntimeError: expected scalar type Half but found BFloat16
```

**What happens:** The VAE (e.g., MusicDCAE used by ACE-Step) is loaded as `torch.float16`, but one of its internal decoder layers has `bfloat16` weights. When ComfyUI casts the latent to fp16 and hands it into the decoder, the first linear layer encounters bf16 weights against fp16 activations — a type mismatch that crashes.

**Root cause:** The VAE's `working_dtypes` lists `torch.float16`, but an internal submodule was stored as bf16. ComfyUI casts the incoming latent to the VAE's declared dtype (fp16) but doesn't recursively cast the model's internal weights to match.

**Diagnosis:** Capture two values right before `VAEDecode`:
- `samples["samples"].dtype` / device
- dtype / device of the first decoder weight

If you see **fp16 latent + bf16 decoder weights**, the fix is to either:
1. Force the whole pipeline to fp32 (`--force-fp32`), which upcasts everything consistently, or
2. Convert the VAE weights to fp16 so they match the latent dtype

**On Pascal:** `--force-fp32` is the safest first test. It removes all dtype mismatches at the cost of ~2× weight memory (fp32 materialization) plus activations — on 8 GB that mostly means more offload traffic, not a hard OOM. If that fixes it but you OOM, convert the VAE weights instead.

---

> [!note] Installed-model check (2026-12-13; launch config updated 2026-12-13)
> Krea 2 Turbo, SDXL base, and Pony rows below are *candidate* models —
> not installed here. Installed image GGUFs are flux1-schnell/dev
> Q4_0, sd3.5_large_turbo Q4_0, and **flux-2-klein-4b Q4_K_M** (added +
> verified 2026-12-13, T-PLT-163); checkpoints are animagine-xl-4.0 and
> Illustrious-XL-v2.0. Since commit b837ddd5 (2026-12-13) both start paths
> run `--force-fp32`; the remaining difference is that
> `scripts/manage-servers.ps1` also appends `--vram-headroom 2
> --preview-method none --disable-smart-memory --use-split-cross-attention`,
> while `comfyui_manager.py` `EXTRA_ARGS` is just
> `--disable-pinned-memory --force-fp32` (since 2026-12-12; was
> `--force-fp16`). ComfyUI version reference: installed instance is
> v0.48.0-based (`f07fc5e2a`, touched 2026-12-13); latest stable release is
> v0.48.2 (2026-12-10). No VAE dtype flag is passed anywhere — VAE dtype is
> per-model `working_dtypes` (FLUX `ae.safetensors` → bf16/fp32,
> Wan/LTXV → fp16/fp32), which is the verified fix for the FLUX fp16
> black-image bug.

## Model management files to inspect when Devin steps through

When Devin (Windsurf) reasons through your comfyui files, these are the dtype-relevant locations:

| File | Lines / symbol | What it does |
|------|---------------|--------------|
| `comfy/model_management.py` | `vae_dtype()` | Picks VAE dtype from hardware probe + overrides |
| `comfy/model_management.py` | `should_use_fp16()`, `should_use_bf16()` | Hardware capability probes |
| `comfy/model_management.py` | `supports_fp8_compute()`, `get_supported_float8_types()` | FP8 probes (return false on Pascal) |
| `comfy/ops.py` | `pick_operations()` | Returns module mode per layer |
| `comfy/cli_args.py` | All `--fp*` / `--bf16*` / `--force-*` flags | Launch-time dtype overrides |
| `comfy/sd.py` | VAE dtype candidates (bf16, fp32) | Default VAE dtype list; fp16 excluded |
| `comfy/nodes.py` (~line 1708) | `Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))` | Save step where NaN→black becomes visible |

## Debug checklist when you see black images or NaN latents

```
1. Console shows "invalid value encountered in cast"?
   ├─ Yes → dtype problem. Go to 2.
   └─ No → check input image, empty latent, wrong VAE for model

2. Is --fp16-vae in your launch flags?
   ├─ Yes → remove it, or switch to --fp32-vae / --cpu-vae
   └─ No → ComfyUI default (bf16 or fp32) should be safe

3. Is --fp16-unet forcing a bf16-expecting model?
   ├─ Yes → remove --fp16-unet, let auto pick
   └─ No → go to 4

4. Try --force-fp32 as a one-time test
   ├─ Fixes it → dtype was the cause; narrow down which component
   └─ Doesn't fix → problem is upstream (bad checkpoint, wrong sampler/scheduler)

5. Isolate the stage:
   - Sampler output NaN → diffusion model dtype (try --fp32-unet)
   - Conditioning NaN → text encoder dtype (try --fp32-text-enc)
   - VAE decode NaN → VAE dtype (try --fp32-vae / --cpu-vae)

Change one flag at a time, same seed, so you know which change fixed it.
```

## Silent quality degradation (mush) — investigation state 2026-12-13

A different failure from the black-image/NaN family above: SDXL generations complete with `execution_success`, no warnings, prompt semantics intact (subject, hair, eyes, setting all land), but fine detail smears, hands merge, and irregular white torn-paper patches with chromatic fringing appear. Observed on this rig's install: ComfyUI 0.47.0, comfy-aimdo 0.6.0, PyTorch 2.14.0+cu126, launch line `--vram-headroom 2 --preview-method none --disable-smart-memory --disable-pinned-memory --use-split-cross-attention` (script path), with `--force-fp32` appended on the current instance.

**Cleared by direct test (do not re-suspect without new evidence):**

- Both SDXL checkpoint files — identical payload on `animagine-xl-4.0` mushed the same as `Illustrious-XL-v2.0`.
- The Studio's workflow graph — read in full; textbook SDXL.
- Sampler/scheduler mapping — fixed in T-PLT-158; submit proven live.
- Runtime precision — the `--force-fp32` run (2026-12-13) mushed identically. The checklist above ends at "fp32 doesn't fix → bad checkpoint or wrong sampler"; both of those are cleared here, so this failure lives below that map.
- Text encoders / conditioning — prompt semantics land in the output.
- PyTorch build — 2.14.0+cu126 is the correct, recommended, and last Pascal-capable line. CUDA 13 (cu130) dropped sm_61 and cannot run on this card; do not "fix" anything by moving to cu130.

**Prime suspect, unconvicted: Dynamic VRAM (comfy-aimdo).** It is enabled in the running instance (the launch line carries none of `--disable-dynamic-vram` / `--highvram` / `--gpu-only` / `--novram` / `--cpu`), it touches every weight of every model on every run, and `--vram-headroom 2` on 8 GB caps usable VRAM near 6 GB against a 6.94 GB checkpoint, so the fault-in path is exercised constantly. A sourced research pass (2026-12-13, `~/workspace/research_notes/comfyui-aimdo-dynamic-vram-quality-20261213-1005/`) found **no documented case** of Dynamic VRAM causing this subtle quality loss on NVIDIA: every documented DV quality failure is gross corruption (static/false colour/black), on AMD, or the ModelSampling schedule leak fixed in ComfyUI 0.46.0. A controlled 51-job 8 GB test (RTX 2080 SUPER, Turing) found no quality difference with DV on vs off. Two open tensions: aimdo's own support matrix states **CUDA 12.8+** while this stack runs cu126 (unresolved whether that means driver or torch runtime), and **no aimdo test on any Pascal card exists** in the public record.

**Second suspect: `--use-split-cross-attention`.** The only flag in the line that changes the math rather than memory handling: it suppresses auto-selected PyTorch SDPA and forces the split attention path for every layer. No documented SDXL quality case; strongest remaining single-flag A/B after Dynamic VRAM itself.

**Diagnostic ladder (same pinned seed, identical payload, one variable per run):**

1. Add `--disable-dynamic-vram` to the launch line; fire.
2. All optional flags removed; fire.
3. Only `--use-split-cross-attention` removed; fire.
4. Check the ComfyUI log for a tiled-VAE fallback line (its signature is grid-aligned seams, not this pattern — a mismatch would itself be informative).
5. If every software A/B is negative, test VRAM hardware integrity (e.g. OCCT) — at least one public cross-model corruption report traced back to failing VRAM.

aimdo latest is 0.6.2 (in ComfyUI 0.48.0, with comfy-kitchen 0.2.43); 0.48.0's notes contain no SDXL/image-quality fix, so an upgrade is an A/B variable, not an evidence-backed remedy.

**Update 2026-12-13 (same day, later): the A/B variable is now live.** ComfyUI updated 0.47.0 → 0.48.0 (+78 upstream commits, merge `f07fc5e2a`) with comfy-aimdo 0.6.0→0.6.2, comfy-kitchen 0.2.42→0.2.43, frontend 1.60.3→1.61.17; all Pascal pins preserved. The upgrade surfaced an upstream bug: comfy-aimdo 0.6.2's `model_vbar.py` snapshots `control.lib` at import time, but `init_devices()` only loads the DLL later, so `lib` stayed `None` and every prompt died in `vbars_reset_watermark_limits` (`AttributeError`, then `OverflowError` once lookups went lazy — the ctypes signatures were never bound either). Patched the installed `site-packages/comfy_aimdo/model_vbar.py`: `lib` is now a `_LibProxy` resolving `control.lib` lazily and binding argtypes/restypes on first use — same pattern as the existing `getattr(control, "lib", None)` in `close()`. **This patch lives in the venv, not the ComfyUI repo — it is lost on venv rebuild or `pip install --force-reinstall comfy-aimdo`.** Re-apply if prompts start failing on `vbars_reset_watermark_limits`; check whether a newer comfy-aimdo fixed it first (0.6.2 was latest as of 2026-12-13). FLUX.2 Klein GGUF t2i re-verified end-to-end on 0.48.0 after the fix.

**A/B arms run 2026-12-13 (same embedded prompt graph resubmitted verbatim — animagine-xl-4.0, dpmpp_2m/karras, 25 steps, cfg 7, seed 2929419419, 512×768; payload recovered from the PNG `prompt` chunk of mushed output `NativeMediaAI_00141_.png`):**

| Output | Config | gradE | Vision verdict |
|---|---|---|---|
| 00141 (old) | 0.47.0, script-path flags + force-fp32 | 0.011180 | mush, 5/10 |
| 00147 | 0.48.0, `--preview-method auto --lowvram --force-fp32` (backend args, DV on) | 0.011582 | mush, 5/10 — identical defect signature |
| 00148 | 0.48.0, script-path flags **+ `--disable-dynamic-vram`** | 0.011579 | mush, 6/10 — Dynamic VRAM **cleared** |
| 00149 | 0.48.0, script-path flags **without `--use-split-cross-attention`** | 0.011582 | mush, 6/10 — split attention **cleared** |

All three new arms produced near bit-identical gradient energy (0.01158 vs 0.01118 baseline) — the launch flags are not the differentiator; the mush is invariant across Dynamic VRAM on/off, split-attention on/off, and both flag sets. The upgrade (0.47→0.48, aimdo 0.6.0→0.6.2) changed nothing measurable. Remaining suspects per the ladder: "all optional flags removed" (would drop `--force-fp32` → fp16 auto-selection → likely the known fp16 black-image failure rather than useful mush data), tiled-VAE fallback check in the log, and VRAM hardware integrity (OCCT). Honest alternative: this may be the model/style's native output for this prompt at 512×768 cel-shaded — the "mush" verdict rests on owner comparison, and no config has yet produced a sharper arm to compare against.

## Related
- [[comfyui-gguf-node-display-name-mappings-fix-2026-12]] :see-also — ComfyUI GGUF NODE_DISPLAY_NAME_MAPPINGS Fix 2026-12
- [[character-adaptation-lora-best-practices-november-2026]] :see-also — Character adaptation LoRA best practices (November 2026)
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Model inventory system for GTX 1070 Ti 8GB Pascal (November 2026)
- [[bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — Bonsai 2 model family on GTX 1070 Ti 8GB Pascal (November 2026)
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — FP32 precision and model sizing for GTX 1070 Ti Pascal 8GB (November 2026)
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026]] :see-also — Custom CUDA GPU-accelerated waveform peaks for audio DSP (November 2026)
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026]] :see-also — GPU compute avenues for GTX 1070 Ti Pascal 8GB scoped to current stack (November 2026)
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Custom CUDA work possible on GTX 1070 Ti Pascal 8GB (November 2026)

- [[flux-vae-fp16-nan-black-images-pascal-2026|FLUX VAE fp16 NaN on Pascal]] :part-of
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes and low-VRAM decode strategies]] :see-also
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026|LoRAs for current models 8GB Pascal]] :see-also
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] :see-also
- [[comfyui-pascal-gpu-performance-guide-november-2026|Pascal ComfyUI]] :extends
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] :extends
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
