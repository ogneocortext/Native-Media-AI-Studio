---
tags:
  - technical
  - audio
  - visualizer
aliases:
  - visualizer EQ
  - audioEQ biquad
cssclasses:
  - technical-guide
date: 2026-12-11
type: concept
---

> [!info] Purpose
> Visualizer EQ baseline: bands, smoothing, and auto-preamp headroom — purpose of this document.

---

## Overview

The Visualizer page carries a per-track parametric EQ
(`packages/frontend/src/features/visualizer/audioEQ.ts`, UI in
`components/EqualizerPanel.tsx`) on the shared Web Audio graph
(`useAudioGraph.ts`): MediaElementSource → EQ → analyser(s) →
mainGain → destination, with the same engine reused per-stem in the
stem mixer and professional mixer. This article records the
research baseline that engine was audited against on 2026-12-11
(T-PLT-143), the gaps found, and what was changed. It is the EQ
counterpart to the reactivity/baseline work in
[[audio-reactive-best-practices-2026]].

## Baseline shapes (what "correct" looks like)

- **Series topology, shelves at the ends.** The canonical Web Audio EQ
  (Chris Wilson's widely-cited design) is a lowshelf at the bottom, a
  highshelf at the top, and peaking filters between — all in series,
  never parallel bandpass bands (phase recombination artifacts).
  Graphic EQs space centers by octaves (ISO: 31.5 … 16k); a 5-band
  musical subset (80 / 250 / 1k / 4k / 12k) with shelves at both ends
  is the standard compact form. Peaking Q ≈ 1.4 gives octave-ish
  graphic-equalizer bandwidths (Audio EQ Cookbook relations).
- **Parameter smoothing is mandatory, not optional.** Chromium
  removed built-in dezippering in 2015-era spec cleanup: assigning
  `AudioParam.value` directly now steps instantly, and stepped
  changes during slider drags or preset jumps produce zipper noise
  and clicks. The recommended replacement is
  `setTargetAtTime(value, currentTime, timeConstant)` with a
  0.01–0.05 s constant (0.02 s consensus in current references).
- **Boosts stack; headroom must be bought back.** Series filters add
  in dB where they overlap: two adjacent +6 dB bands peak near
  +12 dB at the overlap, and an all-up curve peaks well above nominal
  (measured ~+15 dB in the classic DSP.SE analysis). Delivered to a
  destination that clips at ±1.0, stacked boosts distort. Standard
  remedies, in order of preference for a playback EQ: (1) a preamp
  gain at the chain head sized from the *combined* response peak
  (`getFrequencyResponse` per filter, magnitudes multiplied, peak
  inverted — Raymond Toy's formulation); (2) a brickwall limiter
  (audible dynamics change, heavier-handed). "Cut before you boost"
  is the mixing-desk version of the same arithmetic.
- **Shelf Q is slope, not "unused".** MDN's table marks Q unused for
  shelves, but the Audio EQ Cookbook defines shelf slope S related to
  Q; most UIs fix it (0.7 here) and expose only frequency + gain.

## Audit findings (2026-12-11, code-read against the baseline)

1. **No parameter smoothing anywhere.** `syncFilters` assigned
   `.value` directly on frequency/Q/gain for reused nodes — every
   slider tick and preset jump stepped audibly. (The graph's main
   gain reset already used `setTargetAtTime`; the EQ did not.)
2. **No headroom management.** `input` was a plain unity GainNode.
   `bassBoost` (+6 shelf +4 peaking stacking at 60–120 Hz) and any
   user all-up curve could exceed ceiling into the destination.
3. **Partial sanitization.** Gain was clamped (±12 dB — correct),
   frequency only NaN-guarded (0 or 999999 passed through to the
   node), Q had no upper clamp.
4. **Misleading Q comment** ("Ignored for shelf types") — see above.

Verified sound, deliberately unchanged: series topology with
shelves at the ends in every preset; analyser tapped *after* the EQ
(visuals intentionally follow the toned signal — documented in
`useAudioGraph.ts`); ±12 dB UI range; preset band sets keyed by
stable ids so index-based panel mapping stays aligned.

## Fixes shipped (T-PLT-143)

- **Smoothing:** reused-filter updates now use
  `setTargetAtTime(…, ctx.currentTime, EQ_SMOOTH_TIME_CONSTANT=0.02)`
  for frequency, Q, and gain. Filter creation still sets initial
  values in the constructor (no prior signal to click against).
- **Auto-preamp:** on every `setBands`, the combined magnitude
  response is sampled at 64 log-spaced points (20 Hz–20 kHz) and the
  input gain is set (smoothed) to `1/peak` when peak > 1, else 1.
  Cuts-only settings measure peak ≤ 1, so preamp stays unity and
  loudness is untouched; boosts keep their relative shape with the
  program peak held at ceiling. This is makeup compensation, not a
  limiter — no dynamics are altered.
- **Sanitization:** frequency clamped to
  `[10, min(20000, 0.49·sampleRate)]`, Q to `[0.0001, 40]`, gain to
  ±12 dB, all in one `sanitizeBand` used by `setBands` (presets route
  through it, so the duplicated sanitize map in `applyPreset` was
  deleted).
- **Tests:** `audioEQ.test.ts` (fake Web Audio graph) pins smoothing
  calls, clamp behavior, preamp arithmetic for stacked boosts and
  cuts-only unity, and preset application.

## Panel interface (2026-12-12 follow-up, T-PLT-147)

The engine improvements are invisible without surfacing them, so
`EqualizerPanel` gained three small affordances:

- **Auto-preamp readout.** When the compensated preamp is below
  −0.1 dB, an amber `Preamp −X.X dB` chip appears next to the panel
  title (master-EQ mode, from `EQInstance.getPreampDb()`). Users
  boosting see *why* overall level dropped — otherwise the
  compensation reads as a bug ("it got quieter").
- **Center detent.** Slider gains within ±0.4 dB of zero snap to
  exact 0 (`snapGainToCenter`), so returning a band to flat by ear
  is reliable. The engine still accepts any in-range gain; snap is
  purely a UI affordance in `handleBandChange`.
- **Double-click a slider to reset that band to 0 dB** — standard
  mixer UX, works on every band row.

Verified live in the browser (Pro view → EQ tab → bassBoost):
chip reads `Preamp -6.1 dB` for Sub +6 / Low +4 / High −3, and the
panel layout holds at drawer width. The stem/pro-mixer EQs share
the engine (smoothing/clamps/preamp) but have no readout chip —
their strips are gain-staged per channel already.

## Sources

- MDN, BiquadFilterNode (filter-type parameter table).
- W3C, Audio EQ Cookbook (peaking/shelf coefficients, Q/BW/S relations).
- Greg Rickaby, "How to build a Web Audio API equalizer" (2026-11-10) —
  decade-band graphic EQ, shelf ends, cumulative-boost clipping, preamp fix.
- Stack Overflow, Chris Wilson (accepted) on series topology and Q tuning.
- Stack Overflow, Raymond Toy (accepted) on combined-response peak via
  `getFrequencyResponse` — the basis for the auto-preamp.
- DSP Stack Exchange, "Programming a parametric equalizer — preventing
  clipping" (adjacent-band stacking measured ~+15 dB worst case).
- Chromium intent-to-ship, "WebAudio: Remove Dezippering" (2017) —
  direct `.value` assignment is instantaneous; `setTargetAtTime` is
  the sanctioned de-zipper.
- SynthEngineer, "Building Modular Synths in the Browser" (2025-11-27) —
  1–5 ms smoothing for audio-rate modulation, 10–50 ms for UI controls.

## Related

- [[audio-reactive-best-practices-2026|audio-reactive-best-practices-2026]] :see-also
- [[audio-reactive-production|audio-reactive-production]] :see-also
- [[hyperframes-audio-reactive-2026|hyperframes-audio-reactive-2026]] :see-also
- [[unity-audio-reactive-shader-research-2026|unity-audio-reactive-shader-research-2026]] :cites
- [[unity-audio-visualization-2026|unity-audio-visualization-2026]] :cites
