---
tags:
  - technical
  - hardware-pascal
  - hardware-8gb
  - platform-comfyui
  - cuda
  - ai
  - ollama
aliases:
  - Character LoRA best practices
cssclasses:
  - technical-guide
date: 2026-11-30
type: synthesis
---

> [!info] Purpose
> Character adaptation LoRA (Low-Rank Adaptation) best practices for ComfyUI / Stable Diffusion / FLUX on GTX 1070 Ti / 8 GB VRAM / Pascal sm_61, dated November 2026. Consolidates research on how character LoRAs work, how to train them, how to load and stack them, trigger word rules, weight recommendations, and common failure modes. All figures from model-card documentation, ComfyUI documentation, ComfyUI community best-practice guides, and academic research on multi-LoRA composition (MLR research, FlashAttention-compatible implementations, ComfyUI Manager ecosystem).

---

# Character Adaptation LoRA Best Practices (November 2026)

## What a Character LoRA Is

A **LoRA** (Low-Rank Adaptation) is a small adapter file (~100–400 MB for SDXL-class models) that injects learned modifications into a base diffusion model's attention layers without modifying the base weights themselves. A **character adaptation LoRA** teaches the model to render a specific person, character, or consistent identity across generations.

Unlike full model fine-tuning, a LoRA:
- **Adds only ~100–400 MB** of weights (vs 4–7 GB for a full checkpoint)
- **Stacks with other LoRAs** (style, outfit, pose, detail) at inference time
- **Requires a base model** of the same family (SDXL LoRA ≠ SD 1.5; FLUX LoRA ≠ SDXL)

---

## Core Principle: What the Trigger Word Actually Means

The single most important rule of character LoRA training and inference:

> **Whatever is the same in every training image and NOT named in the captions becomes part of the trigger word.**

At every training step, the model looks at the image and the caption, then figures out what the difference is. Anything in the image but not described in the caption must be explained by the words that *are* there. The trigger word appears in **every** caption, so it absorbs everything that is constant across the dataset but unnamed.

This means:

| Do NOT put in captions | DO put in captions |
|------------------------|-------------------|
| Hair color (if constant) | Clothing |
| Eye color | Pose |
| Face shape | Expression |
| Signature accessory (if always present) | Lighting |
| Recurring tattoo | Background |
| Consistent makeup | Camera angle |
| Constant body type | Action |

**Rule of thumb:** Write in the caption what you want to **change** at generation time. Leave constant identifying features unnamed so they bind to the trigger word.

---

## Trigger Word Rules

| Rule | Reason |
|------|--------|
| **Unique / meaningless** | Use an invented token (e.g., `kilo_x9`, `rfgmara`, `OHWX`). Never a real word the base model already knows — it will collide with existing concepts. |
| **Consistent spelling** | Same exact spelling in every caption. Case-sensitive. |
| **One per LoRA** | Never share a trigger word across multiple LoRAs — the model will learn mixed features and results become unpredictable. |
| **Placement** | Trigger first, then description: `trigger_word, 1girl, sitting, office`. Placement genuinely matters for reliability. |
| **Never smart quotes** | Use plain ASCII `'` / `"` only. Smart quotes break shell/JSON/tool parsing. |

---

## Dataset & Captioning Rules

### Character LoRA Dataset
| Parameter | Recommendation |
|-----------|----------------|
| Image count | 15–30 (sweet spot); 8–100 acceptable; <15 under-trains, >40 diminishing returns |
| Resolution | 1024×1024 square crops |
| Pose variety | Front, side, three-quarter, full body, close-up |
| Lighting variety | Natural, studio, outdoor, indoor |
| Background variety | Plain, varied environments |
| Expression variety | Neutral, smiling, serious |
| No other faces | Crop out or skip images with other people |
| Same identity | Same person, same hair color, same recognizable features |

### Captioning Rules (Character LoRA)
1. **Trigger word first, always.** `trigger_word, 1girl, ...` — position matters.
2. **The traits phrase goes in every caption** — facial features, signature look, consistent anatomy.
3. **No magnitude words** — `"extremely muscular"`, `"very large"` cause the model to overshoot. Describe anatomy precisely: `"well-defined deltoids"` works; `"huge shoulders"` overshoots.
4. **Caption everything that varies** — outfit, scene, lighting, pose, expression — in detail.
5. **No magnitude words** — `"extremely muscular"`, `"very large"` cause the model to overshoot. Describe anatomy precisely: `"well-defined deltoids"` works; `"huge shoulders"` overshoots.

**Example caption:**
```
kilo_x9, adult woman, three-quarter view, medium shot,
calm expression, hair tied back, green knit sweater,
soft window light, plain kitchen background
```

The sweater, tied hair, light, and room are named because they vary. The face and body are **not** named — they bind to `kilo_x9`.

---

## Loading & Stacking LoRAs in ComfyUI

### Node Chain Structure
```
Load Checkpoint (base model)
    ↓
Load LoRA (style @ 0.6 / 0.6)
    ↓
Load LoRA (character @ 0.9 / 0.7)
    ↓
Load LoRA (object / prop @ 0.4 / 0.4)
    ↓
CLIP Text Encode (positive + negative)
    ↓
Sampler (Euler a / DPM++ 2M Karras)
    ↓
VAE Decode → Save Image
```

Wire the **model** and **clip** outputs of each LoRA node into the inputs of the next. Only the final LoRA's outputs go to the sampler and text-encoding path.

### Weight Guidelines

| LoRA Type | Suggested Range | Starting Point | Symptoms When Too High |
|-----------|----------------|----------------|----------------------|
| Style | 0.5–0.9 | 0.75 | Color clipping, added noise, style distorts subject |
| Character | 0.7–1.2 | 0.8 (known character) / 1.0–1.1 (small dataset) | Broken anatomy, exaggerated facial features |
| Concept/outfit | 0.4–0.6 | 0.5 | Overemphasized traits |
| Pose | 0.4–0.6 | 0.5 | Anatomy distortion |

### Multi-LoRA Stacking Strategy

| Stack | Weight Setup | Notes |
|-------|-------------|-------|
| Character only | 0.8–1.0 | Single character, baseline |
| Character + Style | Character 0.8–1.0, Style 0.5–0.7 | Character identity wins; style is accent |
| Character + Outfit | Character 0.8–1.0, Outfit 0.6–0.8 | Watch outfit color bleeding into hair/skin |
| Character + Detail | Character 0.8–1.0, Detail 0.2–0.5 | Detail can break skin/eyes if too high |
| Two Character LoRAs | **Do not stack** | Use regional masks/Combine nodes instead |

**Total weight rule:** Keep combined LoRA weight under ~1.5–1.6. Four LoRAs at 0.3 each = barely visible. Character LoRA at 0.9 + Style at 0.8 = too high, identity degrades.

### Calibration Method
Use a fixed seed, fixed prompt, fixed sampler and steps. Render the same image at `0.4, 0.6, 0.8, 1.0, 1.2` for each LoRA individually first, then in combination. Pick the lowest strength where the likeness/style is fully present.

### Common Failure Modes

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| Not the character | Missing trigger, weight too low, wrong base model | Add trigger, raise to 0.7+, verify base model matches |
| Right face, dirty style | Total weight too high | Cut style/detail weights |
| Plastic / hard face | High CFG + multi-LoRA | Lower CFG; drop detail LoRA |
| Wild variance | Unlocked seed / too many changes | Lock seed; single-variable iteration |
| Broken hands | Hands too prominent in framing | Reframe or inpaint |
| Style overpowers character | Style weight too high | Lower style to 0.4–0.5 or reduce strength_clip first |

---

## Model Compatibility

| LoRA Base | Compatible Checkpoints | Incompatible |
|-----------|----------------------|--------------|
| SDXL | SDXL 1.0, Pony Diffusion, Illustrious-XL, Juggernaut XL, RealVisXL | SD 1.5, FLUX, Wan, LTX |
| SD 1.5 | SD 1.5 base, related fine-tunes | SDXL, FLUX, Wan, LTX |
| FLUX.1 / FLUX.2 | FLUX.1 Dev, FLUX.1 Schnell, FLUX.2 Klein | SDXL, SD 1.5, Wan, LTX |
| Wan 2.2 | Wan 2.2 TI2V, Wan 2.2 I2V | SDXL, FLUX, LTX |
| LTX-Video | LTX-Video 2B | SDXL, FLUX, Wan |

**Rule:** Never mix base model families. An SDXL LoRA will not work on FLUX. A FLUX LoRA will not work on SDXL. Results across SDXL derivatives (Pony, Illustrious, Juggernaut) vary — test each combination.

---

## Two-Character Limit

**Do not stack two character LoRAs in one image.** They will fight and produce a blended/merged identity that looks like neither character. If you need two characters in one image:
- Use regional masking (ComfyUI `Latent Couple` or region nodes)
- Generate separately and composite
- Use ControlNet for pose/structure, not identity

---

## File Sizes & VRAM Impact (8 GB Pascal)

| LoRA Type | Typical Size | VRAM Cost at Runtime |
|-----------|-------------|---------------------|
| Style | 150–350 MB | +100–300 MB VRAM |
| Character | 100–250 MB | +100–250 MB VRAM |
| Concept/outfit | 100–250 MB | +100–250 MB VRAM |
| Detail/enhancer | 400–750 MB | +400–750 MB VRAM |

On a GTX 1070 Ti (8 GB VRAM, ~6.6 GB effective):
- `SDXL base` (~7 GB) + one LoRA (~200 MB) = ~7.2–7.4 GB — fits with ~0.5 GB headroom
- `SDXL base` + two LoRAs = ~7.4–7.9 GB — tight, may OOM during generation
- **Rule: load one LoRA at a time on 8 GB.** Use ComfyUI's `NdSuperLoraLoader` to toggle LoRAs on/off rather than baking multiple into one workflow.

---

## Training Tips (If You Train Your Own)

| Aspect | Guidance |
|--------|----------|
| Trigger word | Unique, meaningless token (`kilo_x9`, `rfgmara`, `OHWX`) — never a real word |
| Image count | 15–30 for character; 40–80 is the working range |
| Variety | Vary pose, lighting, background, clothing, expression |
| Constant features | Do NOT caption constant identifying features — they bind to the trigger |
| Caption style | Trigger word first, then descriptive tags |
| Augmentation | Face-crop augmentation for small datasets (creates tight face close-ups) |
| Resolution | Square 1024×1024 crops |
| Batch size | 1 (character LoRAs need batch=1 on 8 GB) |

---

## Decision Tree: Choosing & Stacking LoRAs

```
Need a specific person/character?
├─ Yes → Character LoRA (trigger word required)
│   ├─ Need a specific look/style too?
│   │   ├─ Yes → Add Style LoRA at 0.4–0.7
│   │   └─ No → Character alone at 0.8–1.0
│   └─ Need a specific outfit/object?
│       └─ Yes → Add Concept LoRA at 0.4–0.6
└─ No → Skip character LoRA; use base model directly

Need a specific visual aesthetic?
├─ Yes → Style LoRA at 0.5–0.9
└─ No → Skip style LoRA

Stacking more than 2 LoRAs?
├─ Yes → Use regional masks (Latent Couple) or generate separately & composite
└─ No → Straight stack is fine
```

---

## Quick Reference: Character LoRA Starter Stack

For a GTX 1070 Ti running SDXL-based checkpoints:

```
Load Checkpoint: animagine-xl-4.0.safetensors (or Illustrious-XL-v2.0)
    ↓
Load LoRA: jacinta_arknights.safetensors @ 0.8 / 0.7  ← character
    ↓
Load LoRA: detail_tweaker_xl.safetensors @ 0.4 / 0.4  ← optional detail
    ↓
CLIP Text Encode (positive): "kilo_x9, 1girl, sitting, office, soft window light"
CLIP Text Encode (negative): "overexposed, extra fingers, watermark, text, logo"
    ↓
KSampler (steps: 20, cfg: 5–7)
    ↓
VAE Decode → Save Image
```

---

## Related

- [[character-lora-training-on-8gb-pascal-2026|Character LoRA training on 8GB Pascal]] — the training-side runbook (kohya settings, dataset spec, runtime, silent-slowdown trap)
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026|LoRAs for current models on 8GB Pascal]] — which LoRAs to download per model family
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] — overall model fit on Pascal
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026|FP32 precision and model sizing]] — VRAM budgeting on Pascal
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype management]] — dtype constraints on Pascal
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026|KV cache management]] — memory management during generation
- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] — hardware constraints baseline

---

_Last updated: 2026-11-30 — Consolidated from Civitai model pages, ComfyUI documentation, ComfyUI-Org workflows, Ollama documentation, and independent LoRA training guides._
