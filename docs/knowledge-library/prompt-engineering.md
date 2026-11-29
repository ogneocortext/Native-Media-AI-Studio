---
tags:
  - production
  - ai
aliases:
  - Prompt Engineering Guide
  - AI Prompt Guide
  - Generation Prompts
cssclasses:
  - production-guide
date: 2026-09-29
type: concept
---

# ✍️ Prompt Engineering

> [!info] Scope
> Effective prompts for AI music video generation.
> Covers text-to-image, text-to-video, and 3D model generation.
>
> [!warning] Model routing (2026-11-29)
> This doc's cinematic shot-language formula is for **video/storyboard
> prompts**. For still-image checkpoint prompting, the vocabulary is
> model-family-specific — do NOT apply this doc's syntax blindly. The
> governing principle (why dialect follows training data) is
> [[prompt-dialects-follow-training-data-2026]]:
>
> | Model family | Installed checkpoints | Prompt dialect | Authoritative doc |
> |---|---|---|---|
> | Anime / Danbooru-tag | `animagine-xl-4.0`, `Illustrious-XL-v2.0` | tags, not sentences; order is semantic | [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]] + [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] |
> | Natural-language distilled | FLUX.1-schnell GGUF, SD3.5 Turbo GGUF | prose sentences; **no weighting syntax, negatives dead at CFG≈1** | [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] |
> | Legacy SD 1.5 | `v1-5-pruned-emaonly` | A1111 `(word:1.3)` weighting + comma tags **do** apply here | this doc (below) |
> | Video (Wan2.2, LTXV) | `Wan2.2-TI2V-5B`, `ltxv-2b` | natural-language motion descriptions | [[comfyui-workflows]] |

---

## Prompt Structure

### Universal Formula

```
[Shot Size] + [Camera Angle] + [Subject] + [Action] + [Setting] + [Lighting] + [Mood] + [Style]
```

> [!example] Complete Prompt
> `Medium shot, eye-level angle, a joyful shrimp character dancing, underwater disco club, colorful neon lighting, energetic and fun, cinematic 35mm film`

---

## By Music Genre

### 🎉 Happy / Upbeat

**Keywords:** `upbeat`, `bright`, `colorful`, `energetic`, `joyful`, `vibrant`, `sunny`, `celebration`

**Examples:**

```
"A happy shrimp dancing in an underwater party, colorful coral reef,
bright sunlight filtering through water, bubbles and confetti,
joyful atmosphere, vibrant colors, cinematic 4k"

"Upbeat music festival, colorful lights, crowd silhouettes,
neon confetti, energetic atmosphere, wide angle lens,
golden hour lighting, 35mm film grain"
```

### 🌊 Calm / Chill

**Keywords:** `peaceful`, `serene`, `soft`, `gentle`, `relaxing`, `ambient`, `dreamy`, `ethereal`

**Examples:**

```
"Serene underwater scene, gentle currents, soft blue lighting,
a shrimp floating peacefully, ethereal atmosphere,
slow motion feel, shallow depth of field"

"Dreamy sunset over calm ocean, soft pastel colors,
gentle waves, peaceful atmosphere, anamorphic lens flare,
cinematic 24fps"
```

### 🌑 Dark / Moody

**Keywords:** `moody`, `atmospheric`, `cinematic`, `dramatic`, `intense`, `mysterious`, `noir`

**Examples:**

```
"Dark moody underwater scene, a shrimp silhouette against
deep blue abyss, single spotlight, cinematic noir lighting,
dramatic shadows, 35mm film"

"Stormy ocean surface, dark clouds, lightning in background,
dramatic atmosphere, high contrast, cinematic color grading,
teal and orange palette"
```

### 🤖 Electronic / Synthwave

**Keywords:** `neon`, `futuristic`, `cyberpunk`, `glitch`, `synth`, `digital`, `retrowave`

**Examples:**

```
"Cyberpunk underwater city, neon lights reflecting off
futuristic buildings, a shrimp with cybernetic enhancements,
synthwave color palette, pink and cyan lighting, digital art"

"Retro 80s music video aesthetic, neon grid floor,
chrome surfaces, laser lights, a shrimp DJ performing,
synthwave atmosphere, VHS tape grain"
```

### 🌿 Natural / Organic

**Keywords:** `organic`, `earthy`, `warm`, `sunset`, `nature`, `flowing`, `botanical`

**Examples:**

```
"Underwater garden, bioluminescent plants, a shrimp exploring
coral formations, natural sunlight rays, warm golden tones,
National Garden photography style"

"Tropical ocean reef, vibrant coral ecosystem, a shrimp
swimming among sea turtles, natural lighting, National
Geographic documentary style, 4k detail"
```

---

## Camera Language

### Shot Sizes

| Shot Size              | Description                 | Emotional Effect      | Use Case              |
| ---------------------- | --------------------------- | --------------------- | --------------------- |
| EWS (Extreme Wide)     | Subject tiny in environment | Isolation, scale      | Establishing shots    |
| WS (Wide)              | Full subject + surroundings | Context, grandeur     | Scene setting         |
| MS (Medium)            | Subject from waist up       | Connection, emotion   | Dialogue, performance |
| CU (Close-up)          | Face or object detail       | Intensity, importance | Emotional moments     |
| ECU (Extreme Close-up) | Eyes, hands, objects        | Drama, intimacy       | Dramatic emphasis     |

### Camera Angles

| Angle       | Description                       | Effect                  |
| ----------- | --------------------------------- | ----------------------- |
| Eye Level   | Camera at subject height          | Neutral, relatable      |
| Low Angle   | Camera below subject looking up   | Power, dominance        |
| High Angle  | Camera above subject looking down | Vulnerability, overview |
| Bird's Eye  | Camera directly above             | God's view, pattern     |
| Dutch Angle | Camera tilted                     | Tension, unease         |

### Camera Movement

| Movement  | Description                 | When to Use                |
| --------- | --------------------------- | -------------------------- |
| Static    | No movement                 | Calm moments, performance  |
| Dolly In  | Camera moves toward subject | Building intensity         |
| Dolly Out | Camera moves away           | Revelation, ending         |
| Pan       | Camera rotates horizontally | Reveal, follow action      |
| Tilt      | Camera rotates vertically   | Reveal scale               |
| Tracking  | Camera follows subject      | Action, movement           |
| Orbit     | Camera circles subject      | Showcase, drama            |
| Crane     | Camera moves up/down        | Grand reveals, transitions |

---

## Prompt Quality Checklist

- [ ] **Shot size specified** — `medium shot`, `close-up`, `wide angle`
- [ ] **Camera angle specified** — `eye-level`, `low angle`, `bird's eye`
- [ ] **Subject clearly described** — Who/what is in the frame
- [ ] **Action/posing described** — What the subject is doing
- [ ] **Setting/location defined** — Where the scene takes place
- [ ] **Lighting described** — `golden hour`, `neon`, `soft ambient`
- [ ] **Mood/emotion conveyed** — `energetic`, `peaceful`, `dramatic`
- [ ] **Style reference** — `cinematic`, `35mm film`, `anime`, `photorealistic`
- [ ] **Present tense verbs** — `dancing` not `danced`
- [ ] **Single flowing paragraph** — No bullet points in final prompt
- [ ] **Detail matches shot scale** — Close-ups need more detail

---

## Negative Prompts

> **Defect vs pattern negatives:** the strings below fight *defects* (blur, deformity, watermarks). They do not fight *slop* — a flawless render can still be generic. Pattern negatives and the full anti-pattern canon live in [[media-anti-patterns-2026]] §2; a complete negative carries both classes.

### Universal Negative Prompt

> [!warning] SD 1.5-era baseline — verify the target model first
> The strings below are the A1111/SD1.5 defect-negative canon. They apply
> to `v1-5-pruned-emaonly` and partially to anime checkpoints (see the
> Animagine doc's own negative canon). They are **dead weight on
> FLUX/SD3.5** (CFG≈1 → no negative pass) and **wrong vocabulary on
> anime models** (use the model doc's tag canon instead). Check the
> routing table above before using this list.

```
blurry, low quality, distorted, deformed, ugly, bad anatomy,
bad proportions, extra limbs, disfigured, poorly drawn face,
mutation, mutated, watermark, text, signature, out of frame,
oversaturated, underexposed, overexposed, grainy, noisy
```

### Genre-Specific Negatives

| Genre      | Additional Negatives                        |
| ---------- | ------------------------------------------- |
| Happy      | `dark`, `gloomy`, `sad`, `depressing`       |
| Electronic | `organic`, `natural`, `rustic`, `vintage`   |
| Natural    | `artificial`, `synthetic`, `digital`, `CGI` |
| Dark       | `bright`, `cheerful`, `colorful`, `happy`   |

---

## Common Mistakes

> [!warning] Avoid These

| Mistake            | Why It Fails                                    | Fix                                     |
| ------------------ | ----------------------------------------------- | --------------------------------------- |
| Generic adjectives | "beautiful", "atmospheric" give AI no direction | Use specific descriptions               |
| No shot size       | AI doesn't know framing                         | Add `medium shot` or `close-up`         |
| Too many subjects  | AI gets confused                                | One main subject per shot               |
| Inconsistent style | Mixing `anime` and `photorealistic`             | Pick one style and stick with it        |
| Past tense         | "the shrimp danced"                             | Use present tense: "the shrimp dancing" |
| Too long           | 200+ word prompts get diluted                   | Keep under 75 words for most models     |

---

## Advanced Techniques

### Weighted Prompts

> [!warning] Checkpoint-dependent syntax (2026-11-29 note)
> `(word:1.3)` emphasis is **A1111/SD1.5-era syntax**. It does not apply to the models this repo actually runs — SD3.5, Flux, and anime checkpoints (Animagine/Illustrious) use different mechanisms: tag ordering + rating/depth tags for Danbooru-trained models, and natural-language weighting for Flux/SD3.5. For model-specific prompting see [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]], [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]], and [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]].

> [!note] Emphasis (legacy checkpoints only)
> Use `(word:1.3)` to increase importance or `(word:0.7)` to decrease:

```
a joyful shrimp (dancing:1.3), underwater disco club,
(colorful neon lighting:1.2), (energetic:1.1),
cinematic 35mm film, 4k detail
```

### Style Anchoring

> [!tip] Reference Styles
> Start with a style reference for consistency:

```
[in the style of Spider-Verse], a shrimp character swinging
through a neon city, comic book aesthetic, bold outlines,
vibrant colors, dynamic action pose
```

```
[in the style of Studio Ghibli], a peaceful shrimp floating
through an underwater forest, soft pastel colors, hand-drawn
aesthetic, gentle lighting, dreamy atmosphere
```

### Seed Locking

> [!important] Reproducibility
> Use the same seed to reproduce similar results across generations:

```python
# Good seed for happy shrimp character
seed = 42

# Generate variations with same seed but different prompts
# This maintains character consistency
```

---

## Character Consistency

> [!tip] Maintain Character Identity
> For a recurring character (like your happy shrimp):

1. **Create a character bible** with detailed description
2. **Use reference images** for face lock
3. **Include character name** in every prompt
4. **Lock seed** for similar starting points
5. **Use same base prompt structure** across shots

**Example Character Bible:**

```
Character: "Happy Shrimp"
- Species: Cartoon shrimp
- Color: Bright orange with pink accents
- Expression: Big smile, sparkly eyes
- Outfit: Tiny sunglasses, Hawaiian shirt
- Personality: Energetic, friendly, dance-loving
- Signature move: The "shrimp shuffle" dance
```

---

## See Also

- [[prompt-dialects-follow-training-data-2026]] — why prompt dialect follows the checkpoint's text encoder + training captions
- [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026]] — FLUX/SD3.5 GGUF prompting (natural language, no weighting)
- [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026]] — Animagine XL 4.0 tag reference (canonical order, rating/score/temporal tags)
- [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026]] — why anime models speak Danbooru tags
- [[anime-checkpoint-selection-for-8gb-vram-inpainting-2026]] — which anime checkpoint for which job (Animagine vs Illustrious vs Pony)
- [[media-anti-patterns-2026]] — defect vs pattern negatives canon
- [[music-video-production]] — Full production workflow
- [[3d-rendering]] — 3D model generation prompts
- [[comfyui-workflows]] — ComfyUI-specific prompting
- [[youtube-optimization]] — Title/description optimization
- [[remix-prompt-architecture-2026]] — Remix prompt architecture & dependency DAG

---

_Last updated: 2026-08-24_
