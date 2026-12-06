---
tags:
  - production
aliases:
  - AI Music Video Production: Stills-First Identity, Animation Drift, and the Short-Take Recipe
cssclasses:
  - production-guide
date: 2026-12-06
type: synthesis
---

> [!info] Purpose
> What a full AI music-video production (2026-12-05, frame-verified) measured about where generated footage keeps and loses identity, and the shooting and editing recipe that follows from it.

---

## Overview

The production shot the same song twice: once prompt-first (v1) and once stills-first (v2). The comparison isolates the variable that matters. Identity - the specific car, the specific location, the specific people - is a property of stills, not of motion. A shot composed from approved reference stills holds identity exactly. Animating that still spends identity over time, at a rate that depends on the shot type. The whole craft is budgeting that spend: put the long holds where drift is slowest, cut exteriors while they are still accurate, and never repair a timing problem by stretching footage.

## Stills first: identity is built, not prompted

The v2 reference set was four approved stills: a vehicle bible (one canonical car, front three-quarter), a location plate (empty road, no buildings or signs), a two-person cabin composition (both occupants placed, headrests separating them), and a character plate made by transferring the canonical character image into the scene's light and wardrobe rather than re-drawing her. Composed shot stills from those references held everything in one pass - the exact car, both occupants visible, the location clean - including the hero exterior that the prompt-first production needed seven revisions and a rescue pass to approximate. Rule: once references are attached, stop re-describing appearance in words; the references carry identity, the prompt carries composition and motion only.

## Animation drift: exteriors fast, interiors in the small print

Frame checks of the animated takes showed a consistent split:

- **Exterior shots drift within seconds.** In two consecutive hero animations the canonical car was re-drawn as a different, badged model (lettering on the nose, pop-up headlights raised), one take invented rain, and a locked-camera take had washed the passenger's two-tone hair to a single color by the 8 s mark. Camera travel accelerates the drift: a tracking move swung to a rear chase view and completed the model swap.
- **Interior locked shots hold the big shapes.** A 10 s cabin take kept both occupants, the road, and the composition for its full length - but leaked in the small print: the instrument cluster started with one low-fuel warning icon lit and had grown a second one by 8 s. Interiors are not drift-free; their drift is finer-grained and needs crop-level checks.

## The recipe

- Exterior takes are cut SHORT: 2-4 s from the head of a generation, before drift sets in.
- Cameras stay locked or near-locked outside; long holds live inside the cabin, where composition survives.
- Selection over re-rolls: generate, keep the accurate seconds, discard the rest. A famous reference point from production research: one widely seen AI video kept 55 clips of roughly 700 generated.
- Cut rates follow the song's sections (verse holds longer, chorus cuts faster, bridge holds longest), on the beat grid, with per-join placement verification - the beat-transition process covered by T-VID-55..61 in the video pipeline task file.

## Take windows in the assembler (T-VID-62)

The recipe is now expressible in the beat assembler itself. A manifest shot may declare `take_start_seconds` (default 0); its planned `duration_seconds` is the take length. When a shot declares a window - a nonzero start, or a planned length shorter than the probed source duration - the assembler materializes a trimmed temp clip at native speed (input seek + `-t`, re-encode h264/yuv420p, audio per the module's existing convention) and feeds the trimmed clip to the existing single-clip, concat, and xfade paths. Snapping and join-verification math is untouched, and a manifest with no windows behaves exactly as before.

The hard rule underneath: **never time-stretch a clip to fill its slot.** The v1 assembly stretched each ~10 s clip across its phrase (1.0x-2.4x, varying per shot); the duplicated frames read as judder and the speed changes announced every seam.

## Repairing an already-stretched assembly: interpolation

For an assembly that already exists in stretched form, motion-compensated interpolation is the repair: re-render each segment with synthesized in-between frames (ffmpeg `minterpolate`) instead of duplicated ones. On the v1 cut this removed the judder almost everywhere; one seam at a large speed change (a slow intimate shot dissolving into a faster one) stayed visible and was accepted as an artifact of the source method. Interpolation repairs stretched footage - it is not a substitute for shooting native-speed takes.

## Rules of thumb

1. Approve stills before animating anything; the still is the identity contract.
2. Budget drift by shot type: seconds for exteriors, composition-length for interiors, crop-checks for detail.
3. Cut takes from the head of a generation; the head is the most accurate footage.
4. Native speed only. If a slot is longer than the take, cut to another take - do not stretch.
5. Grade claims against frames, including crops of small regions (dashboards, badges, hands), not against the wide shot alone.

## Related

- [[audio-reactive-production|audio-reactive-production]] :see-also
- [[music-video-production|music-video-production]] :see-also
- [[music-video-vision-prompts|music-video-vision-prompts]] :cites
- [[video-intro-recipe-schema-2026-10|video-intro-recipe-schema-2026-10]] :extends
- [[youtube-optimization|youtube-optimization]] :extends
