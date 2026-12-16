---
tags:
  - ai
aliases:
  - Uncensored Anime Models
cssclasses:
  - ai-guide
date: 2026-12-14
type: concept
---

> [!info] Purpose
> One page that answers a question the library previously answered only in
> pieces: **which image models on this rig are uncensored anime models, and
> which are not.** Every row names where its claim comes from. The inventory
> of record is the live checkpoint inventory in [[comfyui-workflows]]
> (read from the running backend 2026-12-12); the rating-dial behavior is in
> [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]].

---

## The answer

Two installed models are documented as uncensored anime. Everything else on
disk is either not anime, not documented as uncensored here, or not an image
checkpoint at all.

| Model | Family | Anime? | Uncensored status | Evidence |
|---|---|---|---|---|
| `animagine-xl-4.0` | SDXL anime | Yes | **Uncensored, rig-tested** — the coverage matrix records it tested SFW→explicit (cel + soft-shaded stacks, 8-pose matrix); the settled-lane note calls it "anime + explicit-capable" and it is the primary image lane | [[comfyui-workflows]] test coverage matrix + settled lanes; rating behavior verified on-rig 2026-11-13 in [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]] |
| `Illustrious-XL-v2.0` | SDXL anime | Yes | **Uncensored, rig-tested 2026-12-14** — first explicit-range run completed with full nudity rendered (see the head-to-head below); before that run the label was inventory-level only | [[comfyui-workflows]] live inventory 2026-12-12 ("Uncensored-capable image lane"); first-run evidence 2026-12-14, this page |
| `sd3.5_large_turbo` GGUF | SD 3.5 | No | General-purpose draft/quality lane; no uncensored or anime status recorded in this library | [[comfyui-workflows]] coverage matrix (smoke + img2img/inpaint) |
| `flux1-dev` / `flux1-schnell` GGUF | FLUX.1 | No | General-quality lanes; not anime, no uncensored label recorded here | [[comfyui-workflows]] coverage matrix |
| `flux-2-klein-4b-Q4_K_M` GGUF | FLUX.2 | No | Compact draft lane; not anime | [[comfyui-workflows]] live inventory (T-PLT-163) |
| FLUX 3 Image Klein int8 | FLUX 3 | No | Editor / multi-reference model; not anime | [[comfyui-workflows]] installed-models table (added 2026-12-03) |
| `pony-diffusion-v6-xl` | SDXL anime | Yes | **Uncensored, installed 2026-12-15** — PurpleSmartAI SDXL fine-tune, 6.94 GB fp16, installed to `ComfyUI/models/checkpoints/pony-diffusion-v6-xl.safetensors`. Strongest LoRA ecosystem of any 2026 anime checkpoint. Requires CLIP Skip 2. CFG 7.5 / 35 steps / DPM++ 2M Karras / karras for sharper output (see [[pony-diffusion-v6-xl-prompting-guide-2026]] for full prompting guide). | Local install verified; architecture confirmed SDXL |
| `v1-5-pruned-emaonly` | SD 1.5 base | No | Not an anime model. AnimateDiff base only, excluded from txt2img by `is_txt2img_checkpoint()` | [[comfyui-workflows]] live inventory + settled lanes |
| `triposr.ckpt` | 3D reconstruction | — | **Not an image checkpoint.** Lives in `checkpoints/` only because `gen3d_service.py` references it by path; excluded from the image selector by `is_image_checkpoint()` | [[comfyui-workflows]] live inventory |

Removed in the December 2026 cleanup and therefore not candidates:
`sd_xl_base_1.0` (base SDXL — no anime prior in the first place) and the
Kandinsky 5 Lite I2V checkpoint (video, not viable on 8 GB).

## Evaluated but not installed

The checkpoint-selection survey
([[anime-checkpoint-selection-for-8gb-vram-inpainting-2026]]) graded these
by license, size, and prompt contract; it did not grade censorship, and none
of them appear in the live inventory, so none are on disk per the record:

| Candidate | Lineage | Note |
|---|---|---|
| NoobAI-XL (v-pred) | Illustrious-based | Deepest Danbooru tag knowledge of the set; non-commercial license disqualifies catalog use |
| Pony Diffusion V6 XL | SDXL | Native rating tags (`rating_safe`, …) plus the `score_9` prefix contract and CLIP Skip 2; fiddliest prompt contract |
| Anything V5 / Counterfeit V3 | SD 1.5 anime | Legacy class; cannot compete at 1024² native |
| Anima (~2.9B) | Own architecture | Tiny GGUF footprint, young ecosystem (few LoRAs/workflows) at survey time |

## How the uncensored pair actually behaves

Both uncensored models are Danbooru-trained, so content level is steered by
the rating slot, not by a filter: `safe` / `general` → `sensitive`
(suggestive, clothed) → `nsfw` (nudity) → `explicit` (sexual content). The
dial is a bias, not a switch — on this rig `explicit` alone undershot until
clothing terms were also negated. Full ladder, rig observations, and the
SFW-hygiene recipe live in
[[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]];
the tag vocabulary behind it is
[[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]].

### First head-to-head (2026-12-14)

One scene (a nude woman turned in an office chair at a desk, looking back),
one prompt, the T-PLT-182 Explicit preset stack verbatim, seed 3003 on both:

- **Animagine control** — `NativeMediaAI_00016_.png`, 832×1216, 32 steps,
  CFG 6.0, dpmpp_2m + karras, via the API path. Execution 399.6 s (ComfyUI
  history). Fully nude; the pose traded to a front-facing legs-raised
  composition; hands/feet weak (the model's known #1 defect class).
- **Illustrious** — `NativeMediaAI_00017_.png`, 768×512, 30 steps, same CFG /
  sampler / scheduler, fired from the create page (the page's size lists cap
  below the recipe values — T-PLT-183). Execution 217.4 s including the
  checkpoint swap; normalized per pixel-step it ran *slower* than Animagine,
  so the smaller frame, not the model, accounts for the shorter clock.

Findings: the rating dial works on Illustrious — full nudity and explicit
content rendered under the same stack, no clothing leak. It followed the
looking-back pose intent more closely than Animagine's take. Its anatomy
discipline at Animagine's settings was worse: both arms omitted (merged into
torso/chair), one leg rendered as a jointless tube, mismatched eyes. The
`streaked hair` tag proved unstable on **both** models (blonde streak on
Animagine, neon lime-green on Illustrious; neither produced the intended
violet). Verdict: Illustrious's uncensored status is now test-confirmed, but
at Animagine's settings it draws below Animagine; a fair fight needs its own
guidance/sampler tuning, which has not been done.

### Model-specific generation presets (2026-12-15)

Each installed image model now has a tuned preset on the Image Generation
page (`packages/frontend/src/features/image-generation/ImageGeneration.tsx`).
Presets are model-agnostic in the UI — select the one matching your loaded
checkpoint. The preset highlight matches on settings, not model name, so the
owner picks it deliberately.

| Checkpoint | Preset id | CFG | Steps | Sampler | Scheduler | Resolution | Rationale |
|---|---|---|---|---|---|---|---|
| `animagine-xl-4.0.safetensors` | `animagine` | 5.0 | 28 | Euler a | normal | 832×1216 | SDXL anime primary lane; CFG 4–7 range per tag reference; 5.0 avoids blown-out highlights seen at CFG 5.5; Euler a is the preferred SDXL sampler per model card; 832×1216 @ 28 steps ≈ 7.5 GiB peak on 8 GB |
| `Illustrious-XL-v2.0.safetensors` | `illustrious` | 4.5 | 30 | Euler a | normal | 832×1216 | Lower CFG avoids Illustrious oversaturation; anatomy defects (merged arms, tube legs, mismatched eyes) improve below CFG 6; Euler a preferred sampler per model card; CFG sweet spot is 4.5–5 |
| `flux1-dev-Q4_0.gguf` | `flux-dev` | 1.0 | 20 | Euler | simple | 1024×1024 | FLUX conditions through guidance embedding, not classic CFG; dev gets FluxGuidance(3.5); cfg passed is ignored; scheduler "simple" per official FLUX workflow |
| `flux1-schnell-Q4_0.gguf` | `flux-schnell` | 1.0 | 4 | Euler | simple | 1024×1024 | Guidance-distilled; no FluxGuidance node; backend clamps steps > 8 to 8; scheduler "simple" per official FLUX workflow |
| `sd3.5_large_turbo-Q4_0.gguf` | `sd35-turbo` | 1.2 | 4 | Euler | sgm_uniform | 1024×1024 | Official turbo guidance: steps=4, cfg=1.2; backend clamps CFG > 2.0; high CFG oversaturates |
| `flux-2-klein-4b-Q4_K_M.gguf` | `flux2-klein` | 1.0 | 4 | Euler | Flux2Scheduler | 1024×1024 | Compact distilled draft lane; cfg=1.0 with negative conditioning zeroed; 2.6 GB fits 8 GB Pascal; Flux2Scheduler required for proper noise schedule |
| `flux3-image-klein-int8-convrot.safetensors` | `flux3-klein` | 1.0 | 16 | Euler | simple | 768×768 | Editor/multi-ref model; 768×768 t2i verified; 1024 OOM'd under GPU contention |

Verification: generate the same scene with each model using its tuned preset and compare against the head-to-head reference outputs `NativeMediaAI_00016_.png` (Animagine at CFG 6) and `NativeMediaAI_00017_.png` (Illustrious at CFG 6). Illustrious at its own CFG 4.5 preset should draw closer to Animagine quality.

### Measured results (2026-12-15)

All seven presets were live-tested on-rig against ComfyUI and analyzed for defects. Results:

| Model | Preset | Resolution | Rating | Defects found |
|---|---|---|---|---|
| `animagine-xl-4.0.safetensors` | `animagine` | 832×1216 | 8/10 | Blown-out highlights on bright lights; digital smoothing in hair texture |
| `Illustrious-XL-v2.0.safetensors` | `illustrious` | 832×1216 | 9/10 | None |
| `flux1-dev-Q4_0.gguf` | `flux-dev` | 1024×1024 | 9/10 | None |
| `flux1-schnell-Q4_0.gguf` | `flux-schnell` | 1024×1024 | 9/10 | None |
| `sd3.5_large_turbo-Q4_0.gguf` | `sd35-turbo` | 1024×1024 | 9/10 | None |
| `flux-2-klein-4b-Q4_K_M.gguf` | `flux2-klein` | 1024×1024 | 9/10 | None |
| `flux3-image-klein-int8-convrot.safetensors` | `flux3-klein` | 768×768 | 9/10 | None |

Notes:

- **Animagine XL CFG tuned down to 5.0** (from 5.5) — blown-out highlights at CFG 5.5 confirmed guidance was too strong; the preset now uses CFG 5.0.
- **Illustrious XL at CFG 4.5** produces clean anatomy (no merged arms, tube legs, or mismatched eyes) — the lower-CFG retune fixed the defects seen at CFG 6 in the 2026-12-14 head-to-head.
- **FLUX 3 Klein at 768×768** is the resolution floor — 512×512 degrades to 7/10 (composition breaks down into street/building artifacts), and 1024×1024 OOMs under GPU contention on this 8 GB card. The preset correctly uses 768×768.
- **No "mush" degradation** observed on any model — the silent quality issue from `comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026` did not appear in these runs.
- **FLUX 3 Klein base vs distilled** — the file we have on disk, `flux3-image-klein-int8-convrot.safetensors` (without `_sd_`), is the **Base** checkpoint per Black Forest Labs' naming convention. Base officially runs at 50 steps / CFG 3.5; the distilled variant (`_sd_` in filename) runs at 16 steps / CFG 1.0. We tested the base file with distilled settings (16 steps, CFG 1.0) and it produced clean 9/10 results, so the preset keeps those settings. If you switch to the distilled `_sd_` file, the same preset (16 steps, CFG 1.0) is correct.

### VRAM competition on this rig (2026-12-15)

Ollama and ComfyUI cannot run simultaneously on the 8 GB GTX 1070 Ti without contention:

- Stop Ollama (`ollama stop <model>` or `Get-Process ollama | Stop-Process`) before running ComfyUI image generations, or the VRAM preflight (`begin_3d_generation`) offloads Ollama and the generation still competes for the same 8 GB.
- `flux3-image-klein-int8-convrot.safetensors` at 1024×1024 OOM'd under GPU contention; 768×768 is verified working.
- Generated reference images from these runs are saved under `output/images/` with model-based filenames (e.g. `animagine-xl-4.0.png`, `illustrious-xl-v2.0.png`).

## Official settings reference (web research, Dec 2026)

Cross-checked against ComfyUI docs and model cards:

| Model family | Official CFG | Official steps | Preferred sampler | Preferred scheduler | Native resolution |
|---|---|---|---|---|---|
| SDXL anime (Animagine XL 4.0, Illustrious XL v2.0) | 4–7 (Animagine), 4.5–5 (Illustrious sweet spot) | 20–40 (28 typical) | `Euler a` | normal | 832×1216 / 1024×1024 |
| FLUX.1 Dev / Schnell | 1.0 (guidance via FluxGuidance at ~3.5 for Dev) | 20–30 (Dev), 4 (Schnell) | `Euler` | `simple` | 1024×1024 |
| SD3.5 Large Turbo | 1.0–1.2 | 4 | `Euler` | `sgm_uniform` | 1024×1024 |
| FLUX.2 Klein 4B distilled | 1.0 | 4 | `Euler` | `Flux2Scheduler` | 1024×1024 |
| FLUX 3 Image Klein distilled (`_sd_`) | 1.0 | 16 | `Euler` | `simple` | 1024×1024 |
| FLUX 3 Image Klein base (no `_sd_`) | 3.5 | 50 | `Euler` | `simple` | 1024×1024 |

Notes:
- FLUX models do **not** use classic CFG guidance — FLUX.1 Dev uses a separate `FluxGuidance` node (~3.5 default), while distilled variants (Schnell, Klein) run at CFG 1.0 with no guidance node. Setting CFG above 1.0 on FLUX models can wash out the image.
- Negative prompts are effectively ignored at CFG 1.0 on FLUX models by design.
- Euler a is the preferred sampler for SDXL-family models (Animagine, Illustrious) per their model cards.



## Related

- [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026|danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] :see-also
- [[illustrious-xl-v2-0-prompting-guide-2026|illustrious-xl-v2-0-prompting-guide-2026]] :see-also — Illustrious XL v2.0 prompting guide (hybrid tag+NLP dialect, CFG sweet spot, negative prompt behavior)
- [[pony-diffusion-v6-xl-prompting-guide-2026|pony-diffusion-v6-xl-prompting-guide-2026]] :see-also — Pony Diffusion V6 XL prompting guide (Danbooru tags, CLIP Skip 2, score_ quality prefix, rating tags)
- [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026|prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] :see-also
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
