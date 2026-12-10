---
tags:
  - ai
  - prompt-engineering
  - comfyui
aliases:
  - Prompt Dialect Theory
  - Caption Style vs Prompt Style
cssclasses:
  - ai-guide
date: 2026-11-29
type: concept
---

> [!info] Purpose
> The unifying principle behind every model-specific prompting doc in this
> library: **a checkpoint's prompt dialect is determined by its text
> encoder architecture and its training caption distribution — not by
> universal prompt craft.** Researched 2026-11-29; this is the concept
> doc that the per-model guides implement.

---

## The principle

A diffusion model learns `P(image | caption)`. At inference, your prompt
is a caption sampled from whatever distribution the training set used.
Speak a dialect the model never saw and the conditioning signal is
noise — the model falls back to priors, produces drift, or ignores the
instruction entirely.

Two factors fix the dialect:

1. **Text encoder architecture** — determines what input *format* the
   encoder can even represent.
2. **Training caption distribution** — determines what *vocabulary and
   ordering* the UNet learned to bind to visual concepts.

They usually agree, but not always — and the interesting cases (SDXL,
Illustrious v2.0) are exactly where they diverge.

## Text encoder → dialect map

| Encoder | Architecture | Trained on | Working dialect |
|---|---|---|---|
| CLIP-L (SD 1.5) | contrastive image-text | short comma tags, booru-style for anime finetunes | comma tags; `(word:1.3)` weighting is an **A1111 frontend extension**, not model-native |
| CLIP-L + OpenCLIP-G (SDXL) | dual CLIP | mixed short captions + tags | tags OR short sentences; position still matters for anime checkpoints |
| T5-XXL (FLUX, SD3.5, SD3) | LLM-style text encoder | full natural-language sentences | prose; **no weighting syntax, no tag ordering semantics**; FLUX truncates at 256 tokens |
| Danbooru-tag captioning (anime SDXL: Animagine, Illustrious, NoobAI, Pony) | CLIP variants | ~8M booru-tagged images | tags with **semantic ordering** (tag position is trained signal, not cosmetic) |
| Hybrid (Illustrious XL v2.0) | CLIP | Danbooru tags **+** natural-language captions | both syntaxes work; tags still preferred; negatives unusually effective |

## Why "universal" prompt rules break

- **`(word:1.3)` weighting** is parsed by the A1111/ComfyUI frontend into
  per-token embeddings — it is not something the UNet understands. On
  SD3.5/FLUX there is no parser, so the parentheses are literal text.
  It only "works" where a node implements it.
- **Negative prompts** need CFG > 1 (a real unconditional pass to push
  against). Distilled turbo/schnell models run CFG ≈ 1 → negatives are
  multiplied by zero. The "universal negative prompt" is dead weight there.
- **Tag order** is load-bearing only for tag-ordering-trained models
  (Animagine v4 documents canonical order; scrambling degrades
  identity/style). Prose-trained models don't care about comma order —
  they care about sentence position (start/end carry weight in SD3.5).
- **Quality-tag spam** (`masterpiece, best quality, 8k, trending on
  artstation`) helps tag-trained anime models (it's in their caption
  distribution) and *hurts* prose-trained models (unnatural caption →
  over-processed look).

## The LoRA corollary: caption what stays promptable

The same principle inverts for training your own LoRA: **the trigger
word IS whatever you leave uncaptioned.** If every training image has a
red scarf and you never caption it, the scarf binds to the trigger. If
you caption "red scarf", it stays independently promptable. Match the
caption *style* to the base model's encoder — tags for SD1.5/anime
checkpoints, sentences for SDXL-general/FLUX/Qwen-Image. Sources:
Civitai Flux dataset guide, imgtagger.com tags-vs-captions analysis,
Andrews Notebook LoRA guide.

## Per-checkpoint map (this rig's ComfyUI models)

| Checkpoint | Encoder family | Dialect | Authoritative doc |
|---|---|---|---|
| `animagine-xl-4.0` | SDXL + Danbooru tags | tags, canonical order, rating/score/year tags | [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]] |
| `Illustrious-XL-v2.0` | SDXL + **hybrid** tags+NLP | Danbooru tags preferred; plain English works; negatives effective | [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] + SeaArt v2.0 guide (see checkpoint-selection doc) |
| `flux1-schnell` GGUF | T5-XXL | prose ≤256 tokens; negatives dead (CFG=1) | [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] |
| `sd3.5_large_turbo` GGUF | CLIP-L+OpenCLIP-G+T5 | prose, no weighting; negatives optional at CFG≈1 | same |
| `v1-5-pruned-emaonly` | CLIP-L | comma tags + `(word:1.3)` — the only place weighting syntax is real | [[prompt-engineering]] (legacy canon) |
| `Wan2.2-TI2V-5B`, `ltxv-2b` | video T5/LLM | natural-language motion descriptions | [[comfyui-workflows]] |
| Pony Diffusion (not installed) | SDXL + tags | **requires** `score_9…` prefix + `source_anime`/`rating_safe` + CLIP skip 2 — wrong contract = garbage | [[anime-checkpoint-selection-for-8gb-vram-inpainting-2026]] |

## Practical rules for agents

1. **Identify the checkpoint before writing the prompt.** The dialect
   follows the model, not the task.
2. **When in doubt, check the model card / guide** — Illustrious v2.0's
   official card publishes *no* recommended settings; community
   consensus is the only source.
3. **Don't port syntax across families.** Tags in FLUX underperform;
   sentences in Animagine underperform; weighting syntax anywhere but
   SD1.5-era graphs is literal text.
4. **For anime models, find the exact tag** — Danbooru's vocabulary is
   finite and searchable; WD14 auto-taggers turn reference images into
   prompt-ready tags.

## Sources

- imgtagger.com — "Booru Tags vs Natural-Language Captions" (encoder→dialect framing)
- Civitai — "Detailed Flux Training Guide: Dataset Preparation" (caption-the-promptable corollary)
- Andrews Notebook — LoRA Training Guide (caption style must match base text encoder table)
- SeaArt — "Illustrious XL v2.0 Update And User Guide" (hybrid tags+NLP, negatives effective, no official settings)
- bex's SD/Illustrious guide — tag-based vs natural-language prompting taxonomy
- OnomaAIResearch/Illustrious-XL-v2.0 model card (no recommended settings published)
- huggingface.co/ling0322/libwaifu-illustrious-xl-v2.0 (danbooru-tag prompting note)

## Related

- [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026|animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]] :implements
- [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026|danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] :see-also
- [[ollama-prompting-2026|ollama-prompting-2026]] :see-also
- [[animatediff-evolved-2026|animatediff-evolved-2026]] :cites
- [[comfyui-sd3-5-turbo-gguf-on-8gb-vae-triple-text-encoders-and-what-actually-broke-2026|comfyui-sd3-5-turbo-gguf-on-8gb-vae-triple-text-encoders-and-what-actually-broke-2026]] :see-also
