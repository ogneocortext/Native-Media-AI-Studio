---
tags:
  - ai
aliases:
  - Illustrious XL prompting
  - Illustrious XL v2.0 prompt guide
  - anime SDXL prompting
cssclasses:
  - technical-guide
date: 2026-12-15
type: concept
---

# Illustrious XL v2.0 — prompting guide

> [!info] Purpose
> How to write effective prompts for `Illustrious-XL-v2.0.safetensors` on this rig,
> covering its hybrid tag + natural-language dialect, CFG sweet spot, negative
> prompt behavior, and verified prompt shapes. Written after live generation
> testing on the GTX 1070 Ti (see measured results in
> [[uncensored-anime-image-models-on-this-rig-2026]]).

---

## The dialect: tags preferred, prose accepted

Illustrious XL v2.0 is an SDXL-family anime checkpoint trained on Danbooru tags
plus natural-language captions — a **hybrid**. Per the encoder→dialect map in
[[prompt-dialects-follow-training-data-2026]], both syntaxes work, but
**Danbooru tags are preferred**:

- **Tags** — `1girl, long hair, silver hair, smile, classroom, masterpiece, best quality`
- **Plain English** — `a girl with long silver hair smiling in a classroom` also works, but tags are more reliable for precise control

Tag order is semantic (position is trained signal, not cosmetic):

> **subject → character → clothing → action → setting → light → quality**

Example of correct ordering:

```
1girl, solo, long hair, silver hair, red eyes, school uniform, white shirt, standing, classroom, window, afternoon, sunlight, masterpiece, best quality
```

Negatives **are effective** on Illustrious — unlike FLUX/SD3.5 Turbo where CFG ≈ 1 kills negatives entirely. Use them for anatomy fixes:

```
bad anatomy, bad hands, missing fingers, extra digits, fewer digits, cropped, worst quality, low quality, blurry, watermark, username
```

## Settings that matter (verified on-rig)

| Setting | Value | Notes |
|---|---|---|
| CFG | **4.5** | Sweet spot — below 6 avoids oversaturation; anatomy defects (merged arms, tube legs, mismatched eyes) worsen above CFG 6 |
| Steps | 30 | Valid range 20–40; more steps keep helping unlike Schnell |
| Sampler | **Euler a** | Preferred SDXL sampler per model card |
| Scheduler | normal | Paired with Euler a |
| Resolution | 832×1216 | Portrait orientation suits anime character composition; ~7.5 GiB peak on 8 GB |
| Negative prompt | used | Effective at CFG 4.5 — phrase exclusions here |

These match the `illustrious` preset on the Image Generation page — no need to hand-tune unless you want to experiment.

## What works (verified on this machine)

The head-to-head run at CFG 4.5 produced clean anatomy — no merged arms, no tube legs, no mismatched eyes — at 9/10 visual quality:

> 1girl, solo, long hair, silver hair, red eyes, school uniform, white shirt, standing, classroom, window, afternoon, sunlight, masterpiece, best quality  
> Negative: bad anatomy, bad hands, missing fingers, extra digits, fewer digits, cropped, worst quality, low quality, blurry, watermark, username  
> CFG 4.5, 30 steps, Euler a, normal, 832×1216, seed 1002 — `output/images/illustrious-xl-v2.0.png`

## What to avoid

| Anti-pattern | Why |
|---|---|
| **CFG 6+** | Oversaturates colors and degrades anatomy (observed in 2026-12-14 head-to-head: arms merged into torso, tube legs, mismatched eyes) |
| **Keyword soup quality tags** (`8k ultra HD trending on artstation`) | Over-processed look; Illustrious already produces clean base images — quality tags should be minimal (`masterpiece, best quality`) |
| **Natural language only, no tags** | Works but less precise — tags give better control of hair color, eye color, pose |
| **Rating tag as the only content signal** | `explicit` alone undershot in testing; combine with clothing negation for reliable nudity/sexual content (see rating dial in `[[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]]`) |
| **`streaked hair` tag** | Unstable — produced neon lime-green instead of intended violet in testing; avoid or specify exact color instead |

## Rating control

Illustrious uses the same `safe/sensitive/nsfw/explicit` rating ladder as Animagine (ancestor: Danbooru `g/s/q/e`). The dial is a bias, not a switch — `explicit` alone undershot until clothing terms were also negated. See the full ladder and SFW-hygiene recipe in `[[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]]`.

## Quick reference card

| Element | Recommendation |
|---|---|
| Dialect | Danbooru tags preferred; plain English accepted |
| Tag order | subject → character → clothing → action → setting → light → quality |
| CFG | 4.5 (avoid 6+) |
| Steps | 30 (20–40 range) |
| Sampler | Euler a |
| Negative prompt | Effective — use for anatomy fixes |
| Resolution | 832×1216 portrait |
| Quality tags | `masterpiece, best quality` only — avoid keyword soup |
| Rating tags | `safe` / `sensitive` / `nsfw` / `explicit` |

## Related

- [[uncensored-anime-image-models-on-this-rig-2026]] :see-also — measured results, head-to-head with Animagine, preset table
- [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] :see-also — Danbooru tag vocabulary and rating system
- [[prompt-dialects-follow-training-data-2026]] :see-also — encoder→dialect theory behind the hybrid tag+NLP dialect
- [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]] :see-also — rating dial, score tags, temporal tags
- [[anime-checkpoint-selection-for-8gb-vram-inpainting-2026]] :see-also — Illustrious vs Animagine vs Pony vs NoobAI checkpoint choice

## Sources

- OnomaAIResearch/Illustrious-XL-v2.0 model card — no official recommended settings published; community consensus is the source
- SeaArt — "Illustrious XL v2.0 Update And User Guide" (hybrid tags+NLP, negatives effective)
- bex's SD/Illustrious guide — tag-based vs natural-language prompting taxonomy
- huggingface.co/ling0322/libwaifu-illustrious-xl-v2.0 — danbooru-tag prompting note
- Local verification: 2026-12-15, `output/images/illustrious-xl-v2.0.png` (CFG 4.5, 30 steps, Euler a, 832×1216, 9/10)
