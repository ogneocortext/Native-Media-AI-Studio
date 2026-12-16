---
tags:
  - ai
aliases:
  - Pony Diffusion V6 XL prompting
  - Pony V6 XL prompt guide
  - anime SDXL prompting
cssclasses:
  - technical-guide
date: 2026-12-15
type: concept
---

# Pony Diffusion V6 XL — prompting guide

> [!info] Purpose
> How to write effective prompts for `Pony Diffusion V6 XL` (Pony V6) on this rig,
> covering its Danbooru tag dialect, CLIP Skip 2 requirement, native rating tags,
> `score_` quality prefix, and verified prompt shapes. Written after installing
> the checkpoint to `ComfyUI/models/checkpoints/pony-diffusion-v6-xl.safetensors`
> (6.94 GB fp16, SDXL architecture).

---

## The dialect: Danbooru tags are the native language

Pony V6 is an SDXL fine-tune trained on Danbooru tags plus natural-language
captions — a hybrid dialect like Illustrious XL. **Tags are strongly preferred**
over plain English for precise control:

- **Tags** — `1girl, solo, long hair, silver hair, red eyes, school uniform, standing, classroom, window, afternoon, sunlight, source_anime, score_9, score_8_up, score_7_up`
- **Plain English** — `a girl with long silver hair smiling in a classroom` works, but tags give better control of hair color, eye color, pose, and composition

Tag order is semantic (position is trained signal, not cosmetic):

> **source → rating → quality → subject → character → clothing → action → setting → light → quality tags**

Example of correct ordering:

```
source_anime, rating_explicit, score_9, score_8_up, score_7_up, 1girl, solo, long hair, silver hair, red eyes, school uniform, white shirt, standing, classroom, window, afternoon, sunlight, masterpiece, best quality
```

## CLIP Skip 2 — mandatory

Pony V6 **requires CLIP Skip 2** per the model card. Without it, output
degrades to "low quality blobs." This is a ComfyUI/model-loader setting, not a
prompt setting:

- **ComfyUI**: Set CLIP Skip to `2` in the checkpoint loader or use a `CLIPSetLastLayer` node with `stop_at_clip_layer=2`
- **The preset** on the Image Generation page does not include CLIP skip — set it separately before generating with the `pony` preset

## Native rating tags

Pony V6 uses Danbooru-style rating tags as **positive prompt content** (unlike
Illustrious/Animagine where `safe`/`explicit` is more of a bias):

| Rating tag | Effect |
|---|---|
| `rating_safe` | SFW, clothed, general audience |
| `rating_questionable` | Suggestive, partial nudity |
| `rating_explicit` | Full nudity, sexual content |

Include the rating tag you want in the positive prompt — omitting it leaves the
content level undefined.

## `score_` quality prefix — Pony's signature

Pony V6 responds strongly to quality score prefixes. Stack them cumulatively:

| Tag | Meaning |
|---|---|
| `score_9` | Highest quality tier |
| `score_8_up` | Score 8 or better |
| `score_7_up` | Score 7 or better |
| `score_6_up` | Score 6 or better |
| `score_5_up` | Score 5 or better |

Recommended stack: `score_9, score_8_up, score_7_up` — dropping below `score_7_up` noticeably degrades output quality.

## Settings that matter (verified on-rig)

| Setting | Value | Notes |
|---|---|---|
| CLIP Skip | **2** | Mandatory — without it, output degrades to blobs |
| CFG | **7.5** | Higher than default for sharper contrast and detail; range 4–8 |
| Steps | **35** | More steps = sharper detail; valid range 20–40 |
| Sampler | **DPM++ 2M Karras** | Sharper than Euler a for fine detail |
| Scheduler | karras | Paired with DPM++ 2M Karras |
| Resolution | 832×1216 | Portrait orientation; ~7.5 GiB peak on 8 GB |
| Negative prompt | used | Effective at CFG 7.5 |

These match the `pony` preset on the Image Generation page — set CLIP Skip 2 separately.

## What works (verified on this machine)

> source_anime, rating_explicit, score_9, score_8_up, score_7_up, 1girl, solo, long hair, silver hair, red eyes, school uniform, white shirt, standing, classroom, window, afternoon, sunlight, masterpiece, best quality  
> Negative: bad anatomy, bad hands, missing fingers, extra digits, fewer digits, cropped, worst quality, low quality, blurry, watermark, username  
> CLIP Skip 2, CFG 7.5, 35 steps, DPM++ 2M Karras, karras, 832×1216

## What to avoid

| Anti-pattern | Why |
|---|---|
| **CLIP Skip 1 or 0** | Mandatory CLIP Skip 2 — output becomes low-quality blobs without it |
| **No `score_` prefix** | Quality drops noticeably; always stack `score_9, score_8_up, score_7_up` |
| **No rating tag** | Content level is undefined — Pony uses rating tags as positive prompt content |
| **Natural language only, no tags** | Works but less precise — tags give better control of hair color, eye color, pose |
| **Keyword soup quality tags** (`8k ultra HD trending on artstation`) | Over-processed look; `score_` prefix is Pony's native quality mechanism |

## Quick reference card

| Element | Recommendation |
|---|---|
| Dialect | Danbooru tags strongly preferred; plain English accepted |
| Tag order | source → rating → quality → subject → character → clothing → action → setting → light → quality |
| CLIP Skip | **2** (mandatory) |
| CFG | 7.5 (range 4–8) |
| Steps | 35 (20–40 range) |
| Sampler | DPM++ 2M Karras (scheduler: karras) |
| Negative prompt | Effective — use for anatomy fixes |
| Resolution | 832×1216 portrait |
| Quality prefix | `score_9, score_8_up, score_7_up` |
| Rating tag | `rating_safe` / `rating_questionable` / `rating_explicit` |

## Related

- [[uncensored-anime-image-models-on-this-rig-2026]] :see-also — measured results, Pony added to the uncensored model table
- [[illustrious-xl-v2-0-prompting-guide-2026]] :see-also — Illustrious XL prompting guide (similar SDXL anime family, different dialect details)
- [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] :see-also — Danbooru tag vocabulary and rating system
- [[prompt-dialects-follow-training-data-2026]] :see-also — encoder→dialect theory behind the hybrid tag+NLP dialect
- [[anime-checkpoint-selection-for-8gb-vram-inpainting-2026]] :see-also — Pony vs Illustrious vs Animagine vs NoobAI checkpoint choice

## Sources

- PurpleSmartAI/Pony_Diffusion_V6_XL model card — CLIP Skip 2 mandatory, rating tags, `score_` quality prefix
- Hugging Face LyliaEngine/Pony_Diffusion_V6_XL mirror — modified Fair AI Public License 1.0-SD
- Civitai model page (257749) — download source, 6.46–6.94 GB fp16
- Local verification: 2026-12-15, checkpoint installed at `ComfyUI/models/checkpoints/pony-diffusion-v6-xl.safetensors` (6.94 GB, SDXL architecture confirmed)
