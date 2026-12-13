---
tags:
  - ai
  - platform-comfyui
  - technical
aliases:
  - FLUX.1 dev GGUF prompting
  - FLUX.2 Klein 4B local guide
  - flux-2-klein-4b GGUF
cssclasses:
  - technical-guide
date: 2026-12-13
type: concept
---

# FLUX.1 dev + FLUX.2 [klein] 4B — local GGUF notes

> [!info] Purpose
> Filling the two gaps the GGUF prompting guide doesn't cover: the
> installed `flux1-dev-Q4_0.gguf` (guidance-distilled, NOT step-distilled
> like schnell) and `flux-2-klein-4b-Q4_K_M.gguf` (FLUX.2 Klein 4B, a
> different model family from FLUX.3 Klein — see the warning in
> [[flux-3-klein-local-vs-muse-image-division-of-labor-2026]]). Specs
> below are from BFL docs/HF cards and ComfyUI PRs; local behavior
> verified on the GTX 1070 Ti 8 GB.

---

## 1. The two models side by side

| | `flux1-dev-Q4_0.gguf` | `flux-2-klein-4b-Q4_K_M.gguf` |
|---|---|---|
| Family | FLUX.1 [dev] | FLUX.2 [klein] 4B |
| Distillation | guidance only | step + guidance |
| Official inference | ~20–50 steps, guidance 3.5 | **4 steps**, guidance 1.0 |
| Text encoder | DualCLIP clip_l + t5 (GGUF) | `CLIPLoader type=flux2` → Qwen3-4B |
| VAE | `ae.safetensors` | `flux2-vae.safetensors` |
| License | FLUX non-commercial dev license | **Apache 2.0** |
| On this card | works, slow (full model) | works, ~73 s at 512² |

## 2. FLUX.1 [dev] — the model the LoRAs actually target

Dev is **guidance-distilled only** — unlike schnell it is not
step-distilled, so it wants a real sampling trajectory.

- **Steps:** 20–25 is the community/official-template sweet spot;
  dev tolerates up to ~50. More steps keep helping unlike schnell.
- **Sampler/scheduler:** `euler` + `simple` is the official ComfyUI
  template pairing. Karras schedulers bring no measurable benefit —
  the guidance-distilled architecture already shapes the noise curve.
- **Guidance:** `FluxGuidance` ≈ 3.5 (3.0–4.5 range; lower = more
  photographic/varied, higher = tighter prompt adherence). This is the
  distilled-guidance input, **not** sampler CFG.
- **CFG must stay 1.0.** Raising it runs real dual-pass CFG on top of
  distilled guidance — doubles compute and typically burns the image.
  Same trap as schnell/sd3.5-turbo.
- **Negative prompt is dead** at cfg 1.0 — there is no unconditional
  pass for it to replace.
- **T5 budget is 512 tokens** (schnell is capped at 256) — dev can take
  noticeably longer, denser prompts.
- **Speed:** dev is the full FLUX.1 model — much slower per step than
  schnell on this card. Use schnell for previews, dev for finals and
  for anything a FLUX.1 LoRA targets (most FLUX.1 LoRAs are trained on
  dev weights).

## 3. FLUX.2 [klein] 4B GGUF — verified working (T-PLT-163)

### Official specs (BFL)

- 4B rectified-flow transformer, **step- and guidance-distilled** →
  **4 inference steps**, guidance scale **1.0**.
- **Apache 2.0** — the only fully-open FLUX.2 tier (9B is FLUX
  Non-Commercial; max/pro/flex/dev are API or non-commercial).
- Official VRAM figure is ~13 GB, but that assumes fp16 weights + full
  TE. The GGUF path (2.6 GB Q4_K_M UNet + quantized TE + offload)
  runs it on this 8 GB card — verified 512² in ~73 s.
- Resolution: multiples of **16**, up to 4 MP. Multi-reference editing
  up to 4 images (not wired in our t2i graph).
- A **Base** (undistilled) 4B variant also exists under Apache 2.0 —
  our builder detects `*base*` in the filename and keeps caller
  cfg/negative for it; the shipped GGUF is the distilled one.
- FLUX.2 family also includes [max], [pro], [flex], and [dev] — none
  installed. Do not confuse any of these with **FLUX.3 Klein** (the
  int8 safetensors + prompt-upsampler stack documented in the sibling
  article).

### Files and graph (what the app builds)

| Piece | Ours | Notes |
|---|---|---|
| UNet | `flux-2-klein-4b-Q4_K_M.gguf` via `UnetLoaderGGUF` | unsloth dynamic quant |
| Text encoder | `qwen3vl_4b_int8_convrot.safetensors` via `CLIPLoader type=flux2` | shared with FLUX.3; see patch note |
| VAE | `flux2-vae.safetensors` | 128-ch Flux2 latents, NOT `ae.safetensors` |
| Latent | `EmptyFlux2LatentImage` | 16× spatial compression |
| Sampling | `KSamplerSelect` + `Flux2Scheduler` + `CFGGuider` + `ConditioningZeroOut` + `SamplerCustomAdvanced` | distilled recipe: euler-family, ~4 steps, cfg 1, negative zeroed |

The dedicated text-only alternative is `qwen_3_4b*.safetensors`
(BFL/unsloth ship fp4/fp8 variants; community reports the ~3.85 GB fp4
build is the practical choice on 8 GB — the full-precision Qwen3-4B is
~8 GB and does not fit alongside the UNet). The Qwen3-**VL**-4B file we
use works because its language-model weights ARE Qwen3-4B; the visual
tower is simply unused by `klein_te`.

### ComfyUI patch status (patch_003)

`comfy/sd.py`'s Qwen3-VL→`klein_te` branch was the only Qwen3-VL
consumer missing `state_dict_prefix_replace` — the checkpoint's
`model.language_model.*`/`model.visual.*` prefixes were never stripped,
so `load_state_dict(strict=False)` silently produced an uninitialized
text encoder (`clip missing:` for every `model.layers.*` key) and the
run died on a matmul shape error. `scripts/comfyui-patches/
patch_003_comfy_sd.py.diff` adds the strip, mirroring the FLUX.3
branch. **The bug still exists upstream on master** — expect the patch
to be needed after `comfyui-safe-update.ps1`. Upstream PR
[Comfy-Org/ComfyUI#17163](https://github.com/Comfy-Org/ComfyUI/pull/17163)
(open, 2026-10) rewrites the same `load_text_encoder_state_dicts`
dispatch for other Qwen3 consumers — check for conflicts when it
merges. (History: PR #14526, 2026-06, added VL-as-klein-TE; PR #17121,
2026-10, shows the refactored branch.)

### Prompting (differs from FLUX.3 Klein!)

- **No prompt upsampler.** FLUX.3 Klein ships a 9B upsampler that
  rewrites your prompt; FLUX.2 [klein] does not — BFL explicitly says
  write the detailed prompt yourself.
- **Narrative prose, 40–70 words.** Describe the scene like a novelist:
  subject first (word order matters), then action, setting, lighting,
  mood. Front-load the subject.
- **Lighting is the highest-impact element** — name source, direction,
  quality ("warm spotlight from camera left", "overcast diffuse
  morning").
- **Hex colors work**: `#02eb3c` in the prompt is honored.
- **Structured JSON prompting** is supported by the BFL API/playground
  but our graph sends a flat string — stick to prose.
- At guidance 1.0 / distilled cfg there is no negative pass — phrase
  exclusions positively or accept them.

Verified-good prompt shape (produced a clean image on this machine,
512², 4 steps, ~73 s):

> a weathered fisherman mends his nets on a wooden dock at golden hour,
> calloused hands working methodically, seagulls circling overhead,
> warm light catching salt spray in the air, nostalgic 35mm film photo

## 4. Operational notes

- **`--preview-method` caveat:** community reports (unsloth GGUF
  discussions, 2026-01) that klein GGUF fails with mat1/mat2 shape
  errors under `--preview-method auto` and works with `none`. Our
  verified run used the backend-started instance, which passes
  `auto` (`comfyui_manager.py`), and succeeded on ComfyUI 0.47.0 — so
  this appears fixed upstream or version-specific. If klein ever fails
  with a sampler shape error, first check the launch args; the
  `manage-servers.ps1` path already uses `none` (which also disables
  the Live Preview websocket feature — a real trade-off).
- **8 GB text-encoder pressure:** klein's Qwen3-4B TE (~4.9 GB int8)
  plus the UNet is tight; expect offload churn. If generations crawl,
  the fp4 `qwen_3_4b` safetensors is the documented lighter option.
- **Steps:** the app clamps klein to ≤8 with cfg forced to 1.0 for the
  distilled checkpoint. Official is 4 — presets asking for more steps
  still work but waste time; Quick Preview (10→8) is the right preset
  family for this model.
- **LoRA:** wired through `LoraLoaderModelOnly` in the klein graph;
  FLUX.2 LoRAs are scarce vs FLUX.1, but the plumbing is there.

## 5. Quick reference

| | schnell | dev | klein 4B | sd3.5 turbo |
|---|---|---|---|---|
| Step-distilled | yes (1–4) | no (20–25+) | yes (4) | yes (4) |
| Guidance | ≈0 baked in | FluxGuidance 3.5 | 1.0 via CFGGuider | n/a |
| Sampler cfg | 1.0 | 1.0 | 1.0 | 1.0–1.2 |
| Negative | dead | dead | dead (zeroed) | ~dead |
| Text encoder | T5-XXL ≤256 tok | T5-XXL ≤512 tok | Qwen3-4B | triple CLIP |
| Prompt style | prose | prose | narrative prose 40–70w | prose |
| License | Apache | non-commercial | Apache | community |

## Sources

- BFL FLUX.2 overview + model table: https://docs.bfl.ml/flux_2/flux2_overview
- BFL klein fast-generation guide (prompting, limits): https://help.bfl.ai/articles/7592221790
- HF card `black-forest-labs/FLUX.2-klein-4B` + `unsloth/FLUX.2-klein-4B-GGUF` (TE pairing, quants)
- BFL skills repo `flux2-models.md` prompting rules
- ComfyUI PRs #14526 / #17121 / #17163 (`comfy/sd.py` klein TE dispatch)
- machinesoftworks.com ComfyUI-on-8GB klein GGUF writeup (fp4 TE, preview-method)
- Local verification: 2026-12-13, T-PLT-163 (512², 4 steps, ~73 s)

## Related

- [[flux-3-klein-local-vs-muse-image-division-of-labor-2026]] :see-also — FLUX.3 Klein is a different model; do not mix graphs
- [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] :see-also — schnell + sd3.5 turbo prompting
- [[comfyui-workflows]] :see-also — workflow inventory and coverage matrix
- [[flux-vae-fp16-nan-black-images-pascal-2026]] :see-also — flux2-vae fp16-unsafe class note
- [[prompt-dialects-follow-training-data-2026]] :see-also
