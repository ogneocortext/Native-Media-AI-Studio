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

### Illustrious XL retune (2026-12-15)

Added an Illustrious-tuned generation preset to the Image Generation page
(`packages/frontend/src/features/image-generation/ImageGeneration.tsx`,
preset id `illustrious`), because Illustrious XL oversaturates at Animagine's
CFG 6 and its anatomy discipline improves at lower guidance:

| Setting | Animagine (head-to-head) | Illustrious tuned preset |
|---|---|---|
| CFG scale | 6.0 | **4.5** |
| Steps | 30 | 30 |
| Sampler | dpmpp_2m + karras | DPM++ 2M Karras + karras |
| Resolution | 768×512 | **832×1216** (portrait) |

The preset is model-agnostic in the UI — select it manually when generating
with Illustrious XL. It is not auto-applied by checkpoint name (the preset
highlight matches on settings, not model), so the owner must pick it
deliberately. Verify by generating the same scene with both presets and
comparing anatomy (arms, legs, eyes) against the head-to-head outputs
`NativeMediaAI_00016_.png` (Animagine) and `NativeMediaAI_00017_.png`
(Illustrious at Animagine's settings).

## Related

- [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026|danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] :see-also
- [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026|prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] :see-also
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also
