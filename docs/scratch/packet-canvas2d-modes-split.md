# Packet: Split canvas2dModes.ts into per-mode render modules

Status: SPEC DRAFT — owner to mark READY TO FIRE. Lane suggestion: Devin (owns the visualizer thread).

## Owner-readable head

What this does: the Canvas2D visualizer's 1,777-line mode file becomes a small folder — one module per visual family plus a shared-kernel file and a thin index. What stays identical: every render function's body, the `renderMode` dispatcher signature, and every import path. What changes: where the code physically lives. Why: this file is the biggest first-party frontend file and the easiest safe split in the repo — the public surface is three exports and the modes are already independent functions. What happens when it runs: one scoped commit, type-check + unit tests + lint quoted, and a live visualizer spot-check that each mode still draws.

## Fixed inputs

- File: `packages/frontend/src/features/visualizer/canvas2dModes.ts` (1,777 lines).
- Public surface — the ONLY names external code may rely on:
  - `renderMode(mode, dpr, w, h, modeCtx, state)` — imported by `Canvas2DVisualizer.tsx:54`.
  - `BarModeContext`, `BarModeState` (types) — same importer, plus `canvas2dModes.test.ts`.
  - Individual render functions (`renderBars`, `renderMirroredBars`, `renderStackedFrequencyBands`, …) — imported by `canvas2dModes.test.ts` **from `"./canvas2dModes"`**. The new index must re-export every name the test imports, unchanged.
- Imports the file depends on (must keep working in whichever module needs them): `./canvas2dHelpers` (beatPhaseEnvelope, clamp, damp, dampDisplay, dampLambda, drawGlowSprite, easeOutBack, fbm, hexToRgb, hslToRgb, makeFreqMapper, sampleMappedBand, withAlpha, PerceptualScale) and `./particles` (updateAndDrawParticles, Particle).
- Test commands: `npm run test:unit` (vitest), `npm run type-check`, `npm run lint` — all from `packages/frontend/`.

## Item 1: Convert the file into a `canvas2dModes/` module directory

Replace `canvas2dModes.ts` with `packages/frontend/src/features/visualizer/canvas2dModes/` containing:

- `types.ts` — `BarModeContext` and `BarModeState` verbatim (imports for `Particle`, `PerceptualScale`, `CanvasRenderingContext2D` etc. move with them).
- `shared.ts` — the private helpers used by more than one mode: `PEAK_DECAY`, `boostedValue`, `computeBarTarget`, `drawBarBody`, `drawBar`, `drawPeakIndicator`, `drawBeatFlash`, `drawDownbeatDot` (verify actual usage; a helper used by exactly one mode moves with that mode instead).
- One module per visual family — suggested grouping (adjust only if a function's dependencies argue otherwise):
  - `bars.ts` — `renderBars`, `renderMirroredBars`, `renderSegmentedLedBars`, `renderStereoSplitBars`, `renderStackedFrequencyBands`, `renderDotPeakMatrix` (~640 lines)
  - `waveform.ts` — `renderWaveform` (~160 lines)
  - `scopes.ts` — `renderRadial`, `renderSpectrogram`, `renderLissajous`, `renderConstellation` (~330 lines)
  - `ambient.ts` — `renderAurora`, `renderParticles` (~160 lines)
  - `kinetic.ts` — `renderKineticType` (~185 lines)
- `index.ts` — the `renderMode` switch **verbatim** plus `export *` / named re-exports of `BarModeContext`, `BarModeState`, and every `render*` function the test file imports.

The specifier `"./canvas2dModes"` resolves to `canvas2dModes/index.ts` once the `.ts` file is gone — **no importer changes anywhere**. Do not rename the directory.

## Item 2: Prove it is a pure move

- `git diff` on function bodies must show moves only — no logic edits, no reformatting, no comment changes (D82 line-ending rule applies; preserve the file's existing style).
- If any helper turns out to be used by modes in different proposed files, it goes in `shared.ts` — do not duplicate it.

## Out of scope

- Any change to render behavior, the `BarModeContext`/`BarModeState` shapes, `canvas2dHelpers.ts`, `particles.ts`, `Canvas2DVisualizer.tsx`, or the test file.
- The other large visualizer files (`Visualizer.tsx`, `aiPresetCatalog.ts`) — separate packets.
- Performance work — this is code motion only.

## Acceptance (quote all of it)

- `canvas2dModes.ts` deleted; `canvas2dModes/` exists with the modules above; largest module under ~700 lines.
- `npm run type-check` — PASS, quoted.
- `npm run test:unit -- canvas2dModes` (or full `test:unit` if filtering is awkward) — all tests PASS, count quoted.
- `npm run lint` (or the repo's scoped equivalent) — clean on touched files.
- `grep`-level proof no importer changed: `Canvas2DVisualizer.tsx` and `canvas2dModes.test.ts` diffs are empty.
- One commit. Report the hash.
- Live spot-check: open the visualizer, step through at least three modes from different families (e.g. bars, waveform, kinetic-type) and confirm they draw — screenshot or description in the report.

## Closing explainer (handover rule)

The visualizer's render code was one 1,777-line file holding thirteen different ways of drawing the same audio. It is now a folder: a shared toolbox for the helpers every mode uses, one file per family of looks, and a single front door (`index.ts`) that keeps every existing import working untouched. Nothing about how the visualizer sounds or looks changed — the same functions run, they just live in smaller rooms. This is the template for the rest of the large-file list: pick the file, find the seams that already exist, move code without touching logic, prove it with the same gates.
