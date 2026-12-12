---
tags:
  - creative
aliases:
  - Color Scripting for Music Videos — Palette as an Arc 2026
cssclasses:
  - creative-guide
date: 2026-12-11
type: concept
---

> [!info] Purpose
> The handbook chapter the 2026-12-05 craft audit found missing: palette planned as an arc across a song, not chosen per look. The house style system ([[visual-style-system-2026]]) defines palettes per look; this chapter defines how a palette changes from section to section and how that plan is written down. Researched 2026-12-11 from Pixar's primary color-script material and practitioner sources; numeric rules are single-source unless marked, and one genuine doctrinal conflict is kept unresolved on purpose.

---

## Overview

A color script is one document: a chronological strip of small frames, one per section, showing only dominant hue, value, saturation, temperature, and lighting state, so the whole song's emotional arc can be seen at a glance before production. Pixar's definition (Feinberg / Cone, via Khan Academy): "a snapshot of the whole movie with a frame painted from each scene… it shows the progression of light and color throughout the movie." The device exists because animation is made out of order by separate teams; a generation pipeline has the same problem, which is why it transfers.

## Building one (Pixar's procedure)

1. **Graph the emotional beats first.** On Coco they plotted highs and lows, then started from the key tentpole moments (the most evocative scenes) plus, deliberately, one most-regular scene given bland baseline lighting (the Department of Family Reunions, lit like a DMV) as the state everything else departs from.
2. **Differentiate worlds by palette system, not by shot.** Coco: the Land of the Living is warm, sun-drenched, dusty; the Land of the Dead rests on cool moonlight purples and blues.
3. **Keep it brutally small.** Bill Cone: boil it down to under 20 frames, about 12 is ideal, roughly four per act. Do not get involved in detail.

**Transfer to a song:** a 3–4 minute track has 7–9 sections, so one color key per section is the direct analogue. Label each frame with: section and timecode, dramatic purpose, intended feeling, dominant palette, light source, brightness and contrast, and the change from the preceding frame ("warm home → colder, flatter hospital → warmth returns, less saturated"). A practical guide (ToTheCut, single source) suggests the first pass in grayscale, value and contrast arc before hue.

## Documented arcs

- **Up (2009), color script by Lou Romano:** opening bright and saturated, warming through courtship and marriage, then draining to muted beige and flat after Ellie's death.
- **WALL·E (2008):** the canonical scarce-color case. Eggleston's plan kept green entirely off Earth for roughly 30 minutes, so the single plant's green lands as a visual event. Earth is texture and abandonment tones; the Axiom is airbrushed, fully saturated color.
- **Cars 3:** bright sunny career → darker, shadowy losses → crash → winter light. A four-state arc told in value and temperature alone.
- **Beck, "Colors" (2018, dir. Edgar Wright), the best documented music-video arc:** the palette is the structure and it escalates by addition. From the album sleeve (black-and-white portrait, a blue splodge, a yellow splodge): the video starts blue, goes black-and-white, color enters in parts, yellow arrives, and it ends fully multicolored. Rule: introduce one palette element per stage; reserve the full palette for the ending.
- **The Weeknd, After Hours era (counterpoint):** not an arc but a held constant — neon red, baby blue, deep black, and the same red suit across the whole campaign, so color functions as artist brand. A held constant is what makes any later deviation read (compare WALL·E).

## Section recipes (all single-source; use as starting points)

- **Nyza Studios:** verses cooler and flatter; at the chorus, contrast up ~20% and saturation boosted in the set's primary colors. Their named device is the **Graded Transition**: saturation drains during the bridge, then pops back to full at the chorus. Also: keyframe lift, offset, and hue to rise with a filter sweep.
- **AAA Presets (commercial):** intro restrained, cool shadows, lowered saturation; chorus vibrant saturation, warm highlights, punchy contrast; outro soft contrast, filmic warmth. Field notes: verse at 65–75% LUT intensity; keyframe the LUT mix during the pre-chorus to pre-warm the image; blend creative LUTs at 40–80%, never 100%.
- **Research anchor (Palmer et al., PNAS 2013):** faster, major-key music drew color choices that were more saturated, lighter, and yellower from listeners; slower, minor-key the opposite (desaturated, darker, bluer). A mood sheet belongs per section, not per song: a whole-track average "averages a grieving verse and a defiant chorus into something middling" (Soundverse).

**Design rule (synthesis, supported by WALL·E, Beck, and Nyza):** change one lever per section boundary (saturation OR temperature OR contrast OR one new hue), keep the others constant, and place the single biggest palette break at the bridge or final chorus, not at chorus 1, or there is nowhere left to go.

## Practical rules

- **How many palette states:** no music-video standard exists in the sources. The defensible synthesis, scaled from Pixar's practice, is **3–5 states for 3–4 minutes** (verse state, chorus state, bridge state, final-chorus state, outro state), with choruses 1 and 2 usually reusing states at higher intensity rather than inventing new ones. Labelled synthesis, not a sourced rule.
- **Proportions (Muvora, single source):** dominant ≈60% / supporting ≈30% / accent ≈10% or less; most strong palettes keep one color far more saturated than the rest. Hold 3–5 named colors stable across all shots.
- **The look map (Moozix, single source):** three levers with numeric targets (temperature target, saturation ceiling, contrast ambition), a 5-shot color bible with Kelvin targets per setup, and a 3-color palette card (skin tones / mid-tones / highlights).
- **The color-intent card per section** (Moozix): {look name, target temperature in K, saturation cap, contrast preference, notes for special cases such as red wardrobe or neon signs}, plus one reference still per section and the show LUT name. For a generation pipeline the same card becomes the repeated prompt line: the same 3–5 palette colors and look line in every shot prompt (Soundverse).

## The skin-tone conflict (kept, not resolved)

Two documented positions disagree, and both are real practice:

1. **Protect skin (colourist orthodoxy):** correction pass first (white balance, exposure, skin on scopes), creative pass second; isolate flesh with HSL qualifiers and the vectorscope skin-tone line so a stylized grade does not push faces orange or green; build the palette in pre-production and camera-test skin, wardrobe, and location together under a show LUT, so the on-set monitor already shows the final look. Teal-and-orange works because orange sits near skin and teal pushes the background away from it. (ImageStudio; colourist Luis Taveras.)
2. **Flood skin deliberately (Nyza Studios):** if the video is set in a club with heavy red light, skin tones should be red; let the palette color bleed into the midtones. They pushed skin into a heavy cyan glow for a synthwave track. The attached condition: it must read as intentional.

House rule drawn from the conflict: pick one doctrine per video, write it on the color script, and test the exact wardrobe color against the exact background color. A red wardrobe under a red palette state under doctrine 1 is the classic failure.

## House application

- Our looks already carry 5-token palettes ([[visual-style-system-2026]]); the color script is the missing layer above them: one frame per song section stating which look-state applies and what changed from the previous section.
- The Outrun the Dawn board (2026-12-05) already ran an informal color script: the dawn meter, one sky grade per chorus, the bridge dimming back down. This chapter makes that device a named, planned document instead of an improvisation.
- For Muse Video generation, the color-intent card is the prompt discipline: the same palette colors and look line repeated verbatim in every prompt for a section.

## Sources

Khan Academy / Pixar, Color scripts (primary) · Colorsift, Pixar colour scripts (Up, WALL·E) · SlashFilm, Edgar Wright on Beck "Colors" (primary interview) · Nyza Studios, grading guide · AAA Presets, mood-LUT walkthrough · Soundverse, mood matching (citing Palmer et al., PNAS 2013) · Muvora, MV colour palettes · Moozix, colour-grading cohesion / look map · ImageStudio, MV colour grading workflow · ToTheCut, colour script guide. Full research report: workspace research notes, mv-color-scripting-performance-direction (2026-12-11).

## Related

- [[visual-style-system-2026]]:see-also
- [[chorus-payoff-design-withholding-release-escalation-2026]]:see-also
- [[full-song-pacing-architecture-shot-length-curves-and-development-2026]]:see-also
