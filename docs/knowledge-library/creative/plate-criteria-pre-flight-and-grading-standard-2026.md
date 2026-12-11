---
tags:
  - creative
aliases:
  - Plate Criteria: Pre-Flight and Grading Standard
cssclasses:
  - creative-guide
date: 2026-12-11
type: concept
---

> [!info] Purpose
> The pre-flight checklist every character plate brief is checked against BEFORE a render is proposed, and the grading pass applied after it. Design errors get caught by the criteria instead of corrected afterwards. Every line was earned from a real correction; if a brief fails a line, the brief gets fixed, not the render.

---

## Identity anchors

- [ ] One rendering style per character, locked. For the house character: cel-shaded anime only — never realistic, never painterly.
- [ ] Anchored on a named reference (the current redesign reference or a named keeper plate). The anchor is named in the brief.
- [ ] Natural proportions. The character's proportions and coverage are set by the character definition, not re-decided per brief.

## Locked looks never mix

- [ ] A character with more than one locked look (e.g. a private register and a public/work register, differing in hair, eyes, and styling) keeps them separate: elements of one never leak into a scene set in the other.
- [ ] A brief states which look it is using, in words.

## Contrast (first taught 2026-11-23)

- [ ] The subject never drowns in her own signature color. Hair, outfit, and room are never one color family.
- [ ] Value ladder first: dark (hair, black pieces), mid (signature color), light (skin, cream) all visibly present in the silhouette.
- [ ] Every signature-color-dominant outfit names its contrast breaker in the brief: a cream layer, a black piece, or a deep teal accent, visible at collar, cuffs, hem, or chest.
- [ ] A small warm accent point (a pendant, a prop) does not count as the contrast breaker by itself.
- [ ] Contrast and saturation are different checks. Colors can be rich while values stay flat; grade the values.

## Palette

- [ ] Brand tokens only, five or fewer. The plate subset: violet `#3A2270` / `#6A4C98`, lilac `#B79CED`, teal `#0C4F65`, amber `#E8A33D`, cream `#F7F1E5`. Full kit: [[brand-palette-kit-2026|Brand Palette Kit]].
- [ ] One named light source with a job (screen glow, lamp, morning window). Light is a decision, not an effect.

## Composition and texture

- [ ] One focal idea, stated in one sentence. Negative space has a stated job or there is none.
- [ ] Hands simple and low in the frame unless the hands are the subject.
- [ ] Flat cel shading, soft shadows, light grain. No gloss, no 3D render look.

## Avoid list (every brief carries it)

No glow effects beyond the named light source, no neon gradient, no bokeh or particles, no lens flare, no floating-in-void, no dark-cosmic background, no extra characters, no text unless the brief calls for placed text.

## Grading (after the render, before it is shown)

- [ ] Count limbs, not just hands (the three-arm lesson, 2026-11-24).
- [ ] Check the render against every line above, in order. A failed line is named in the grade, never smoothed over.
- [ ] Slop test: could this be any company's stock banner? Is a human decision visible in crop, restraint, and medium?
- [ ] One render per run. At most one targeted revision, naming the single thing to change. Two failures: stop and re-brief.
- [ ] When the revision is a single-object change to an otherwise keeper plate, route it through the external editor (next section) instead of re-rolling the render.

## External editor routing: Nano Banana 3 (added 2026-12-11)

Some steps in the plate workflow belong to an external editor rather than the house render path. Nano Banana 3 (Google, released 2026-12-08) is the current pick for those steps: object-level isolation, layer splitting, transparent backgrounds, hex-exact recolor, and editable text. It is checked at two points — pre-flight (is this brief one of its jobs? name the route in the brief) and grading (is the one allowed revision an isolation edit?).

Route TO Nano Banana 3 when:

- A keeper plate needs exactly one thing changed. Its object isolation changes that one thing and leaves the rest of the scene untouched, which is what the one-targeted-revision rule wants.
- Generating scenes from a character sheet. Its subject consistency is the strongest available for sheet-to-scene work (see [[consistent-character-sheets-design-and-use-2026|Consistent Character Sheets]]).
- Cover art with real typography: accurate in-image text, hex-exact recolors to the brand kit, editable text output.
- Product shots: isolation, transparent backgrounds, repositioning with lighting adjusted.

Keep it OUT when:

- Making anchors. Identity comes from the exact anchor material, never a fresh invention.
- Volume work. The free routes are capped (20 images/day in Flow at 1K; compute-based limits in the Gemini app), so it is a scalpel, not a batch tool.
- Finals above 1K. Free downloads are 1K; large finals stay on the local path.

Structural note: there is no free API tier, so this editor is never automated into the Studio pipeline. It is an owner-fired surface — the brief is prepared here, the generation happens in the Gemini app or Google Flow.
