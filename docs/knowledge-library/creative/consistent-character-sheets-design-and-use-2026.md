---
tags:
  - creative
aliases:
  - Consistent Character Sheets: Design and Use
cssclasses:
  - creative-guide
date: 2026-12-11
type: source
---

> [!info] Purpose
> The design of a character reference sheet that actually holds a character consistent across AI image and video generations: the layout, the prompt structure that builds it, and the downstream discipline for using it. Extracted from Tao Prompts, "If You Want Consistent AI Characters, Watch This" (YouTube; original upload 2025-10-29, reposted 2026-12-09), and graded against Studio practice.

---

## Overview

Consistency fails when each generation re-invents the character. The fix is to make identity a solved input before any scene work starts: build one reference sheet that carries the character's full geometry, then treat every scene as a placement problem. The sheet design below is the transferable part of the method; the tool names around it date quickly (the source video still recommends Sora, discontinued in 2026), but the layout and discipline do not.

## The sheet

One single image, four views of the same character on one canvas:

- **Front view** — full character, facing camera
- **Side view** — full profile
- **Three-quarter view** — full character at an angle
- **Face close-up** — head and shoulders, detail panel

Presentation rules:

- Clean **white background** — no environment, nothing the model can confuse with the character
- **Studio lighting** — flat and even, no dramatic shadows baked into the identity
- Style stated explicitly in the prompt (photorealistic in the source; swap for the target style)
- Neutral, everyday outfit on the base sheet; outfits change downstream, identity does not

## The prompt that builds it

Structure, in order:

1. Name the deliverable: a character reference sheet
2. Dense character description (fields below)
3. The four views named explicitly
4. Background, lighting, and style as separate clauses

Description fields — each one removes a guess the model would otherwise re-roll per generation: **age, ethnicity, body type, hairstyle, hair color, eye color, expression, outfit, overall look** (the source's example look: natural and everyday, not too glamorous, not too plain).

## Downstream use

- **Image editors (ChatGPT image model, Nano Banana):** upload the whole sheet, prompt the new scene. Nano Banana is called out as strongest at holding the face through outfit and hairstyle changes.
- **Midjourney:** do not feed the whole sheet. Use one clear front-facing image with `--cref`. The `--cw` weight is the lock dial: **100** locks face, hair, and outfit; **0** keeps the face only and frees the outfit.
- **Video:** never text-to-video for a character scene. Generate a still per scene from the sheet, then use the still as the first frame (image-to-video). One locked still per scene, every scene.
- **Two characters:** one sheet per character, built separately. Combine only at the scene stage — Midjourney Omni Reference (`--oref` with both images) or multi-reference upload in Nano Banana.

## Known error in the source

The closing tip claims reusing the same seed works in ChatGPT and Nano Banana. It does not — neither exposes seed control. Seeds are a Midjourney and local-diffusion feature only.

## Studio application

- The source method is **text-first**: its four views are four fresh generations that resemble each other. Acceptable for invented characters.
- Studio practice for an established character is **anchor-first**: the exact anchor material is the identity input and is never remade from a description. Stronger than text-first; keep it.
- What transfers from this method: the four-view single-canvas layout with a dedicated face close-up panel, and the white-background / flat-light presentation standard — identity with zero scene contamination. Match this format when a character sheet is built or rebuilt.
- Adopt the `--cw` habit conceptually on any tool: state per generation what is locked (face only vs face plus outfit) instead of accepting the tool's default.

## Related

- [[silhouette-character-animation|silhouette-character-animation]] :see-also
- [[stylized-3d-character-design-for-audio-reactive-visualization-2026|stylized-3d-character-design-for-audio-reactive-visualization-2026]] :see-also
