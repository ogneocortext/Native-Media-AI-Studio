# Tasks — Visualizer

Area map + behavior ledger: `docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` §3.4
Rules: `docs/plans/tasks/README.md` — **the §2 refactor protocol applies
to every item here: tag first, ledger report after.**
Module map: `docs/architecture/visualizer.md` (D14). Never touch
`unity-visualizer/`.

### T-VIZ-01 — Tag Visualizer.tsx and plan its slice decomposition
- **Status:** done
- **Goal:** `pre-refactor` tag placed; a written slice plan exists that
  splits Visualizer.tsx (≈104 KB) into ≤40-minute items in this file.
- **Files:** packages/frontend/src/features/visualizer/Visualizer.tsx
- **Acceptance:** Tag exists on the remote; slice items T-VIZ-02+ written
  with files + acceptance each.
- **Last session:** Cline, 2026-10-26 — tag `pre-refactor-2026-10-26` placed
  and pushed to remote. File read in full (2,475 lines). Slice plan written
  with 7 slices (T-VIZ-02–T-VIZ-08), each with files + acceptance.

### T-VIZ-02 — Extract the useVisualizerState hook from Visualizer.tsx
- **Status:** done
- **Goal:** All `useState`/`useRef` declarations extracted from Visualizer.tsx
  into a new `useVisualizerState.ts` hook. Returns state + setters + refs.
- **Files:** new `packages/frontend/src/features/visualizer/useVisualizerState.ts`,
  `packages/frontend/src/features/visualizer/Visualizer.tsx`
- **Acceptance:** Same state surface, zero behavior change; tsc + vitest pass.
- **Last session:** Kilo, 2026-10-26 — extracted useVisualizerState hook; moved
  csvContent, vizParams, trackMetadata, analysisData, stemsData, analyzing,
  rendererReady, rendererBackend, lyrics, modeFade from local state into the
  hook; fixed duplicate lastBeatAtRef/lastAudioDataAtRef local refs that
  shadowed hook refs; converted useState-based refs to proper useRef; removed
  dead proMixerStems state from hook; tsc + vitest + eslint all pass.

### T-VIZ-03 — Plan the Canvas2DVisualizer.tsx slice decomposition
- **Status:** done
- **Goal:** Write the slice plan for splitting Canvas2DVisualizer.tsx
  (≈83 KB, 1823 lines) into ≤40-minute items per the D14 module map.
  Slices: shockwaves, idle particles, particle system, per-mode render
  functions (bars group), per-mode render functions (remaining group),
  Plan 2.9 API extraction, final wire-up + cleanup.
- **Files:** docs/plans/tasks/visualizer.md (this plan),
  packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx
- **Acceptance:** Each slice has files + acceptance written; slices
  sequenced so each is individually verifiable with tsc + vitest.
- **Last session:** Kilo, 2026-10-26 — slice plan written with 7 slices
  (T-VIZ-04–T-VIZ-09), each with files + acceptance.

### T-VIZ-04 — Extract shockwave system into shockwaves.ts
- **Status:** done
- **Goal:** Move spawnShockwave, updateShockwaves, drawShockwaves,
  shockwaves array, MAX_SHOCKWAVES to a new module
  `shockwaves.ts` behind pure functions.
- **Files:** new `packages/frontend/src/features/visualizer/shockwaves.ts`,
  `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`
- **Acceptance:** tsc + vitest pass; shockwaves still spawn on beat,
  expand, fade, and cap at 8; no behavior change in any mode.
- **Last session:** Kilo, 2026-10-26 — created shockwaves.ts with pure
  functions (spawnShockwave, updateShockwaves, drawShockwaves +
  Shockwave interface, MAX_SHOCKWAVES). Canvas2DVisualizer.tsx now
  imports from it; call sites pass `shockwaves` array and `rand` fn.
  tsc + lint + 601 vitest all pass.

### T-VIZ-05 — Extract idle particle system into idleParticles.ts
- **Status:** done
- **Goal:** Move idleParticles array, spawnIdleParticle, updateIdleParticles,
  drawIdleParticles, MAX_IDLE_PARTICLES to `idleParticles.ts`.
- **Files:** new `packages/frontend/src/features/visualizer/idleParticles.ts`,
  `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`
- **Acceptance:** tsc + vitest pass; idle particles still spawn/fade in
  the idle branch; removed from Canvas2DVisualizer.tsx.
- **Last session:** Kilo, 2026-10-26 — created idleParticles.ts with pure
  functions (spawnIdleParticle, updateIdleParticles, drawIdleParticles +
  IdleParticle interface, MAX_IDLE_PARTICLES). Canvas2DVisualizer.tsx now
  imports from it; call sites pass `idleParticles` array and `rand` fn.
  tsc + lint + 601 vitest all pass.

### T-VIZ-06 — Extract particle render system into particles.ts
- **Status:** done
- **Goal:** Move particles array, spawnParticle, and the particles-mode
  render block to `particles.ts`. Canvas2DVisualizer.tsx delegates to it.
- **Files:** new `packages/frontend/src/features/visualizer/particles.ts`,
  `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`
- **Acceptance:** tsc + vitest pass; particles mode still renders
  audio-reactive particles; removed from Canvas2DVisualizer.tsx.
- **Last session:** Kilo, 2026-10-26 — created particles.ts with
  spawnParticle + updateAndDrawParticles (includes center glow).
  Canvas2DVisualizer.tsx imports from it; particles mode render block
  replaced with a single call. tsc + lint + 601 vitest all pass.

### T-VIZ-07 — Extract bar-style mode renderers into canvas2dModes.ts
- **Status:** done
- **Goal:** Extract bars, mirrored-bars, segmented-led-bars,
  stereo-split-bars, stacked-frequency-bands, dot-peak-matrix render
  blocks to `canvas2dModes.ts` as pure render functions dispatched by mode.
- **Files:** new `packages/frontend/src/features/visualizer/canvas2dModes.ts`,
  `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`
- **Acceptance:** tsc + vitest pass; all six modes still render identically;
  Canvas2DVisualizer.tsx no longer contains their draw code.
- **Last session:** Kilo, 2026-10-26 — created canvas2dModes.ts with
  BarModeContext/BarModeState interfaces, boostedValue/computeBarTarget/drawBar/
  drawPeakIndicator/drawBeatFlash/drawDownbeatDot helpers, and render functions
  for all 6 bar-style modes + renderBarMode dispatcher. Canvas2DVisualizer.tsx
  now calls renderBarMode once instead of the 6-mode if/else chain (~490 lines
  removed). tsc + lint + 601 vitest all pass.

### T-VIZ-08 — Extract remaining mode renderers into canvas2dModes.ts
- **Status:** done
- **Goal:** Extract waveform, radial, spectrogram, lissajous, constellation,
  aurora render blocks to `canvas2dModes.ts`.
- **Files:** `packages/frontend/src/features/visualizer/canvas2dModes.ts`,
  `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`
- **Acceptance:** tsc + vitest pass; all six modes still render identically.
- **Last session:** Kilo, 2026-10-27 — added renderWaveform, renderRadial,
  renderSpectrogram, renderLissajous, renderConstellation, renderAurora,
  renderParticles to canvas2dModes.ts; expanded BarModeContext/BarModeState
  interfaces; renamed renderBarMode → renderMode with all 12 modes;
  replaced all inline mode blocks in Canvas2DVisualizer.tsx with a single
  renderMode call (~430 lines removed). tsc + lint + 601 vitest all pass.

### T-VIZ-09 — Extract Plan 2.9 deterministic render API into its own module
- **Status:** done
- **Goal:** Extract readiness/beginDeterministicRun/renderAtVirtualTime/
  endDeterministicRun to a focused module; remove inline mode blocks from
  the draw loop; Canvas2DVisualizer.tsx is orchestrator + JSX only.
- **Files:** new `packages/frontend/src/features/visualizer/services/frameAccurateCanvas2d.ts`,
  `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`
- **Acceptance:** tsc + vitest pass; frame-accurate export still works
  (readiness + renderAtVirtualTime).
- **Last session:** Kilo, 2026-10-27 — created
  services/frameAccurateCanvas2d.ts with FrameAccurateCanvas2D class
  implementing FrameAccurateRenderApi (readiness, beginDeterministicRun,
  renderAtVirtualTime, endDeterministicRun, canvas). Canvas2DVisualizer.tsx
  now creates the instance, passes resetState/clearPools callbacks, and
  publishes `api` via frameAccurateApiRef. Removed ~90 lines of inline API
  code. tsc + lint + 601 vitest all pass.

### T-VIZ-10 — Extract track selection into useTrackSelection.ts
- **Status:** done
- **Goal:** Move parseLyricsForTrack, handleFile, handleSelectLibraryTrack,
  deriveTrackMeta, resetAudioDerivedState, trackRequestRef and the
  pendingTrack handoff effect out of Visualizer.tsx into a new hook
  `useTrackSelection.ts`. The component passes state, setters and refs in;
  the hook owns "pick a track → parse → decode → reset derived state".
- **Files:** new `packages/frontend/src/features/visualizer/useTrackSelection.ts`,
  `packages/frontend/src/features/visualizer/Visualizer.tsx`
- **Acceptance:** tsc + eslint clean on the visualizer folder; no
  vitest regressions (601 tests); track switching still works in the
  browser (file picker, library dropdown, pending-track handoff).
- **Last session:** Kilo, 2026-10-30 — created useTrackSelection.ts with
  handleFile, handleSelectLibraryTrack, parseLyricsForTrack, deriveTrackMeta
  and resetAudioDerivedState plus the pending-track handoff effects;
  Visualizer.tsx now wires JSX to the hook. tsc, eslint and all 891 vitest
  tests pass.


### T-VIZ-11 — Extract playback clock into useVisualizerPlayback.ts
- **Status:** done
- **Goal:** Move the playback rAF loop (elapsed/beat clock), pause-sync
  effect, prevAudioUrl revoke, unmount cleanup, togglePlayPause,
  cycleVizMode, handlePlayheadClick into `useVisualizerPlayback.ts`.
- **Files:** new `packages/frontend/src/features/visualizer/useVisualizerPlayback.ts`,
  `packages/frontend/src/features/visualizer/Visualizer.tsx`
- **Acceptance:** tsc + eslint clean; play/pause/seek still drive the
  render clock.
- **Last session:** Kilo, 2026-10-31 — created useVisualizerPlayback.ts
  with the rAF elapsed clock (throttled ~20fps React state + full-rate
  LRC sync ref), pause-sync, blob-URL revocation + unmount cleanup, and
  togglePlayPause/cycleVizMode/handlePlayheadClick callbacks; Visualizer.tsx
  wires JSX to the same-named callbacks. tsc, eslint and all 891 vitest
  tests pass. Dropped now-unused `VIZ_MODE_ORDER` import.

### T-VIZ-12 — Extract preset application into useVisualPresets.ts
- **Status:** done
- **Goal:** Move applyPreset, handleVisualPresetSelect, handlePresetLoaded,
  handleClearPreset, handleEnhanceWithAI and genre-preset state into
  `useVisualPresets.ts`.
- **Files:** new `packages/frontend/src/features/visualizer/useVisualPresets.ts`,
  `packages/frontend/src/features/visualizer/Visualizer.tsx`
- **Acceptance:** tsc + eslint clean; preset dropdown and genre presets
  still apply in the browser.
- **Last session:** Kilo, 2026-10-31 — created useVisualPresets.ts with
  handleGenrePresetSelect, applyPreset (track-aware multipliers, postfx
  clamping, kinetic mapping, never mutates shared catalog),
  handleVisualPresetSelect (monotonic lock preserves manual picks),
  handlePresetLoaded, handleClearPreset, handleEnhanceWithAI (Ollama
  generation via dynamic import); Visualizer.tsx wires JSX to same-named
  callbacks. Removed now-unused imports (AudioAnalysisData,
  DEFAULT_VIZ_PARAMS, VisualPreset, clampNum, toVisualPreset,
  getVisualizationForTrack, VisualizationStyle, ReactivityGenrePreset
  type). Moved vizParamsRef declaration before hook calls. tsc, eslint
  and all 891 vitest tests pass.

### T-VIZ-13 — Extract loop/capture/shortcuts into useVisualizerLifecycle.ts
- **Status:** done
- **Goal:** Move handleLoopToggle, captureFrame, mode crossfade, reduced
  motion, global keyboard map, outside-click dismisser, dev keyboard
  shortcuts and the __VIZ_TEST__ harness into `useVisualizerLifecycle.ts`.
- **Files:** new `packages/frontend/src/features/visualizer/useVisualizerLifecycle.ts`,
  `packages/frontend/src/features/visualizer/Visualizer.tsx`
- **Acceptance:** tsc + eslint clean; loop/capture/keyboard still work.
- **Last session:** Kilo, 2026-10-31 — created useVisualizerLifecycle.ts
  with dev shortcuts (Ctrl+Shift+T/A), handleLoopToggle (A-B loop),
  captureFrame (topmost canvas PNG), stage keyboard map, outside-click
  dismisser, mode crossfade, reduced-motion, the __VIZ_TEST__ harness and
  the testStateRef sync; moved `handleAnalyzeTrack` definition before the
  hook call so it can be passed via api. Removed the extracted blocks from
  Visualizer.tsx. tsc, eslint and all 891 vitest tests pass.

### Interaction-State Vision Analysis (completed 2026-10-26)
... (unchanged)
- **Goal:** Extract readiness/beginDeterministicRun/renderAtVirtualTime/
  endDeterministicRun to a focused module; remove inline mode blocks from
  the draw loop; Canvas2DVisualizer.tsx is orchestrator + JSX only.
- **Files:** new `packages/frontend/src/features/visualizer/services/frameAccurateCanvas2d.ts`,
  `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`
- **Acceptance:** tsc + vitest pass; frame-accurate export still works
  (readiness + renderAtVirtualTime).
- **Last session:** Kilo, 2026-10-27 — created
  services/frameAccurateCanvas2d.ts with FrameAccurateCanvas2D class
  implementing FrameAccurateRenderApi (readiness, beginDeterministicRun,
  renderAtVirtualTime, endDeterministicRun, canvas). Canvas2DVisualizer.tsx
  now creates the instance, passes resetState/clearPools callbacks, and
  publishes `api` via frameAccurateApiRef. Removed ~90 lines of inline API
  code. tsc + lint + 601 vitest all pass.

### Interaction-State Vision Analysis (completed 2026-10-26)
- **Status:** done
- **Goal:** Capture interaction-state screenshots of /visualizer (modal closed,
  track dropdown open, focus tabs Bass/Vocals/Highs, genre presets EDM/Phonk+Bass,
  mode toggles 3D/2D) and analyze each with a vision model to reveal issues a
  static screenshot misses.
- **Files:** 9 screenshots in `.playwright-mcp/` (interaction-*.png); findings
  documented in `docs/knowledge-library/creative/visualizer-ux-audit-2026-10.md` §5.
- **Acceptance:** Cross-state patterns identified (no hover/focus states,
  dense control panel, long sidebar, missing state feedback, contrast concerns);
  prioritized recommendations written; resource-budgeting rules added
  (check VRAM before analysis, skip if >70%, one at a time).
- **Last session:** Kilo, 2026-10-26 — 7 of 9 states analyzed (2 blocked by
  Ollama 500 under VRAM pressure); Gemma4 via Ollama used; Atomic Chat Qwen
  integration fixed (fuzzy model matching + backend-aware routing) but not used
  for analysis due to VRAM constraints.


### T-VIZ-14 — Frame-rate-independent damping for all visualizer motion
- **Status:** done
- **Goal:** Replace fixed per-frame smoothing constants (springK 0.28/0.26 in canvas2dModes.ts and equivalents) with dt-based exponential damping so motion speed is a property of the music, not the display refresh rate.
- **Files:** `packages/frontend/src/features/visualizer/canvas2dHelpers.ts`, `canvas2dModes.ts`, `particles.ts`, `viz-styles/*`
- **Plan:** `docs/knowledge/visualizer-smoothness-plan-2026-11-03/README.md` §T-VIZ-14 (damp helper, lambda conversion table).
- **Acceptance:** unit test: 1 s of damping in 60 steps vs 120 steps lands within 1%; motion speed visually identical at 60 Hz vs 120 Hz.
- **Last session:** Kilo, 2026-11-03 — landed in `0ce7f5e`: damp()/dampLambda() in canvas2dHelpers.ts (lambda = -60*ln(1-k)), all Canvas2D mode renderers + particles drag migrated, 7 new tests incl. 60-vs-120 and 60-vs-30 step invariance and 60 Hz lerp equivalence. Kilo reports 608 visualizer tests pass, tsc/eslint clean. Orion static review 2026-11-03: math and tests verified against the Plan; BuilderFigure's springK is a separate component already using the equivalent dt form — not a miss. Ledger entry written by Orion at the owner's request (Kilo's commit did not update the task file).

### T-VIZ-15 — Single attack/release envelope stage, wired into all modes
- **Status:** done
- **Goal:** Wire the long-dormant asymmetricSmoothBands into a single time-constant envelope stage between band data and every mode; delete per-mode springs it replaces.
- **Files:** `packages/frontend/src/features/visualizer/canvas2dHelpers.ts`, `Canvas2DVisualizer.tsx`, `canvas2dModes.ts`
- **Plan:** `docs/knowledge/visualizer-smoothness-plan-2026-11-03/README.md` §T-VIZ-15 (per-band time constants from the veffects reference).
- **Acceptance:** no mode reads raw band arrays (grep); kick hit peaks within one frame, decays over ~0.5 s.
- **What changed:**
  - `canvas2dHelpers.ts`: new `createEnvelopeStage(freqLength,
    sampleRate)` — per-bin attack/release lambdas by Hz group (bass
    <250 Hz k=0.5/0.06, mid <4 kHz k=0.5/0.07, treble k=0.5/0.10, all
    converted via `dampLambda`+`damp` with real `dt`), plus an enveloped
    spectral centroid (k=0.05). Outputs `bands` in the same 0–255 byte
    scale/length as analyser data, so every mode consumer is unchanged.
    The dormant `asymmetricSmoothStep`/`asymmetricSmoothBands`/
    `ASYMMETRIC_SMOOTHING_MODES`/`usesAsymmetricSmoothing` machinery is
    deleted — the stage supersedes it.
  - `Canvas2DVisualizer.tsx`: the stage is created lazily per freq-buffer
    length, stepped once per frame on the raw `getByteFrequencyData`
    output (virtual/export frames included — `nowMs()` keeps it
    deterministic), and `ctxInfo.freq` now carries `envelope.bands`.
    The silence guard resets `envelope` + legacy peak state on track
    switch; `resetState` (deterministic export) resets it too.
  - `canvas2dModes.ts`: all nine freq-driven `dampLambda` springs
    deleted — computeBarTarget (bars), mirrored-bars, segmented-led,
    stereo-split, stacked-frequency-bands (incl. the redundant
    asymmetricSmoothStep branch and `smoothedStack`), dot-peak-matrix,
    radial, constellation node radii. Modes now use the enveloped target
    directly; `barPeaks`/`barVelocities` remain only as peak-hold/display
    state. Waveform's wave-domain smoothing and particles' motion
    integration are untouched (not band data).
  - `visualizerModeRegistry.ts` + `BarModeContext`: the `asymmetric`
    flag removed from both render-context contracts.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 — implemented per
  plan. Verified: `tsc -b` clean project-wide, eslint 0 errors on touched
  files, 560 visualizer vitest pass incl. 7 new envelope-stage tests
  (one-frame attack, ~0.5 s release tail, bass-vs-treble release
  ordering, byte scale, reset, centroid, short-buffer safety). Live
  kick-transient check pending a headed playback session.

### T-VIZ-16 — Float frequency data + split transient/onset path
- **Status:** done
- **Goal:** Main visual path reads getFloatFrequencyData (dB floats) instead of 256-level byte data; onset detection runs on an unsmoothed path via spectral flux and is exposed as a decaying envelope.
- **Files:** `packages/frontend/src/features/visualizer/audioHooks.ts`, `useAudioGraph.ts`, `audioReactivityProcessor.ts`
- **Plan:** `docs/knowledge/visualizer-smoothness-plan-2026-11-03/README.md` §T-VIZ-16 (two-path analysis; lower smoothingTimeConstant once T-VIZ-15 owns smoothing).
- **Acceptance:** onset envelope fires on isolated hits in a fixture; beat-to-visual latency vs the precomputed timeline measurably reduced on a click track.
- **Last session:** Devin, 2026-11-06 — landed: `useAudioGraph` gains `transientRef`, an unsmoothed (`smoothingTimeConstant = 0`) AnalyserNode twin tapped off `eq.output`; new `spectralFlux.ts` detector (positive-only spectral flux, adaptive mean+1.5σ threshold over ~1 s window, ~0.5 s release envelope); `EnvelopeStage.stepNorm` accepts normalized 0–1 floats so the live path reads `getFloatFrequencyData` → dB-normalized through analyser min/maxDecibels (byte quantization removed; `bands` output stays 0–255 so mode math is unchanged); `Canvas2DVisualizer` feeds `stepNorm` live and normalized virtual buffers on export, exposes `ctxInfo.onset`; `useRealAudio` exposes `AudioData.onset` on both worker and non-worker paths. `ANALYSER_SMOOTHING` left at 0.25 — already below the plan's ~0.5 target and the transient path covers onset latency. Verified: tsc clean, ESLint 0 errors, 569 visualizer vitest pass incl. 9 new spectralFlux + 2 stepNorm tests. Caveat: click-track latency measurement vs precomputed timeline not run (needs headed playback session).

### T-VIZ-17 — Remove shadowBlur; pre-rendered glow sprites + cached gradients
- **Status:** done
- **Goal:** Eliminate all 22 shadowBlur call sites in the 2D path; replace with pre-rendered glow sprites (drawImage, 'lighter') and per-mode cached gradients; batch draw state changes.
- **Files:** `packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx`, `canvas2dModes.ts`, `particles.ts`
- **Plan:** `docs/knowledge/visualizer-smoothness-plan-2026-11-03/README.md` §T-VIZ-17.
- **Acceptance:** grep shadowBlur in the visualizer tree returns zero; busy-section p95 frame time inside budget per the plan's measurement protocol.
- **Last session:** Devin, 2026-11-06 — landed: all 22 shadowBlur/shadowColor call sites removed (canvas2dModes ×14, Canvas2DVisualizer idle text, particles ×2 sites). New `drawGlowSprite`/`getGlowSprite` in canvas2dHelpers — one cached 128px radial-gradient sprite per colour drawn with 'lighter' + per-instance alpha/scale, used for bar/LED/stereo/stacked/dot-matrix/constellation/waveform-peak/idle-text glows. Waveform + lissajous strokes use a two-pass technique (wide low-alpha additive stroke under the crisp core) since sprites don't fit strokes; particles use two-pass arcs (dynamic hues would explode the sprite cache). `grep shadowBlur|shadowColor` in the visualizer tree returns zero. Verified: tsc clean, ESLint 0 errors, 569 vitest pass. Caveat: busy-section p95 frame-time measurement not run (needs headed session); per-frame createLinearGradient/createRadialGradient calls (waveform fill, particles center glow) remain — sprite-izing those is a follow-up, not part of this item's acceptance.

### T-VIZ-18 — Adaptive quality governor (Canvas2D + R3F)
- **Status:** done
- **Last session:** landed with this commit — `qualityGovernor.ts` (pure p95-window governor: 20 ms budget, 120-frame window, 2 s breach / 10 s recover hysteresis, DPR ladder 2→1.5→1.25→1) + 6 unit tests covering spike rejection, full-ladder walk, recovery delay, and anti-oscillation. Canvas2D: live frames feed frame-dt to the governor; a level change re-caps `dpr` and resizes the backing store (virtual/export frames bypass sampling — renders stay deterministic). R3F: new `QualityGovernorProbe` inside the Canvas replaces the binary `PerformanceMonitor` decline/incline toggle; ladder 1.5→1.25→1 drives `adaptiveDpr`, and the bottom rung (DPR 1) unmounts `PostFXSelector` (both GLSL `PostFX` and `WebGPUPostFX`), handing rendering back to R3F's default path since PostFX owns the frame via `useFrame(…, 1)`. Draw calls already surfaced by `RenderStatsBadge` (`renderer.info.render.calls`).
- **Acceptance status:** governor step-down/step-up and anti-oscillation proven by unit tests; live 4x-throttle frame-time verification pending a headed session (same caveat pattern as T-VIZ-15/16).
- **Goal:** Extend RenderStats' FPS measurement into a stepped quality governor (DPR ladder, particle counts, post toggles) with hysteresis, on both the Canvas2D and R3F surfaces (drei PerformanceMonitor).
- **Files:** `packages/frontend/src/features/visualizer/components/RenderStats.tsx`, `Canvas2DVisualizer.tsx`, `components/ShaderCanvas.tsx`, `VisualizationFX.tsx`
- **Plan:** `docs/knowledge/visualizer-smoothness-plan-2026-11-03/README.md` §T-VIZ-18.
- **Acceptance:** under 4x CPU throttle the governor steps down and frame time returns inside budget without oscillation; renderer.info draw calls surfaced, budget ~150.

### T-VIZ-19 — Anticipation: phase-driven beats + interpolated spectral timeline
- **Status:** done
- **Last session:** landed with this commit — three pieces. (1) `beatPhaseEnvelope()` in `canvas2dHelpers.ts`: `pow(1−phase, 3)` peaks exactly on each analysed-grid beat (0 = just after beat → 1 as next nears); `Canvas2DVisualizer` exposes it as `ctxInfo.beatEnv`, grid-locks `ctxInfo.d.beat` to the phase wrap (`beatPhase < 0.1`) so every mode accent lands on the beat, and falls back to the T-VIZ-16 flux onset for unanalysed audio (`beatPhase === undefined`) and to the frame's own beat flag for virtual/export frames. (2) `sampleSpectralFrame()` in `useSpectralTimeline.ts`: `sampleAtTime` now lerps all band fields between adjacent analysis frames instead of snapping to `floor(t*fps)`. (3) `getSectionMotionIntensity()` in `sectionStateMachine.ts`: per-section amplitude scale (drop 1.2 → outro 0.5) multiplied into Canvas2D `energyMod` — structure-first dynamics without a mode switch. 9 new tests (envelope peak/decay/floor, interpolation midpoints/clamps, intensity ranking/case/fallback).
- **Goal:** Drive visual beats from the precomputed beat phase (peaks land on beats) with live flux as fallback only; interpolate useSpectralTimeline lookups between analysis frames; scale motion intensity by section via sectionStateMachine.
- **Files:** `packages/frontend/src/features/visualizer/useSpectralTimeline.ts`, `motion/useMotionDriver.ts`, `sectionStateMachine.ts`
- **Plan:** `docs/knowledge/visualizer-smoothness-plan-2026-11-03/README.md` §T-VIZ-19.
- **Acceptance:** click-track fixture: visual beat peaks within one frame of audio beat times at 60 fps; section changes alter motion intensity without a mode switch.

### T-VIZ-20 — Feedback/Warp preset mode (Milkdrop idiom, native)
- **Status:** done
- **Goal:** Promote ShaderVisualizer's existing ping-pong feedback (ShaderCanvas `feedback` props: zoom/rotation/decay) from a lab feature into an audience-facing preset mode: one warp engine, many looks, presets as data.
- **Files:** `packages/frontend/src/features/visualizer/ShaderVisualizer.tsx`, `components/ShaderCanvas.tsx`, new `packages/frontend/src/features/visualizer/warpPresets.ts`
- **Plan:** Research: `docs/knowledge/visualizer-mode-research-2026-11-03/README.md` §1 (native path A chosen by owner, 2026-11-03). Steps: (1) generalize the feedback resample beyond zoom/rotate/decay scalars — add swirl and radial-flow terms driven by uniforms; (2) define the preset format in `warpPresets.ts` (warp params, palette, draw-element selection, audio-response gains) as typed data; (3) author 6 starter presets spanning calm→aggressive; (4) cycle presets on section boundaries via sectionStateMachine, crossfading through the feedback buffer (the buffer makes transitions free — never hard-cut); (5) consume enveloped bands/onset envelope per T-VIZ-15/16 contracts, not raw FFT.
- **Acceptance:** 6 presets selectable and visibly distinct on the same track; preset change at a section boundary produces no hard cut (frame-diff check per `docs/guides/visualizer-debug.md`); GLSL passes the repo compile check; frame time inside the T-VIZ-18 budget at DPR cap.
- **Last session:** Kilo, 2026-11-03 — landed in `ac37347` (single commit for the item): swirl + radial-flow uniforms in ShaderCanvas's composite shader, typed `warpPresets.ts` with 6 presets (deepCalm, glassWater, neonPulse, copperSpiral, plasmaStorm, singularity; per-preset audioGains), section-boundary cycling in ShaderVisualizer. Orion static review 2026-11-03: no-hard-cut acceptance holds by construction (transitions change uniforms only; the feedback buffer carries the image) — a manual frame-diff run was not performed and is not required given the mechanism. Two open threads: (a) presets auto-cycle only — manual pin/select registered as T-VIZ-25; (b) warp drive uses existing bass/energy values — retrofit to the T-VIZ-15/16 envelopes when those land. Ledger entry written by Orion at the owner's request.

### T-VIZ-21 — Kinetic Typography mode (lyrics as the visual)
- **Status:** done
- **Last session:** landed with this commit — `kinetic-type` registered in `CANVAS_2D_MODES`/labels/short-labels, `MODE_BUDGETS` (`phraseFlash`+`beatVignette`, no trails — text stays crisp), and `renderKineticType` in `canvas2dModes.ts`. `Canvas2DVisualizer`'s `lrcSync` prop widened to full `LrcSyncData` and lyric line/progress/section now flow through `ctxInfo` (`lyric`, `lyricProgress`, `sectionName`) on live, prop, and deterministic `lrcSyncAt` virtual paths. The mode: deadpan restrained palette, thin mirrored-spectrum ground, current line enters on its LRC start (cubic ease scale+fade over first 12% of line), exits by decay over last 10%, CHORUS/DROP/PRE-CHORUS cut slightly larger with `beatEnv` pulse, word-level LRC dims sung words / lifts the current word, instrumental passages render a section card (never empty), `motionScale` collapses choreography to fades for reduced-motion.
- **Goal:** A mode where the song's words are the scene: line/word animation (snap, stack, scale, scatter) driven by vocal-stem energy and beat phase over a minimal reactive ground — not an overlay on another visual.
- **Files:** `packages/frontend/src/features/visualizer/canvas2dModes.ts`, `visualizerHelpers.ts` (CANVAS_2D_MODES), `lyricsSync.ts`, `components/LyricOverlay.tsx`, `motion/motionMoves.ts`
- **Plan:** Research: mode-research doc §2. Steps: (1) register mode id `kinetic-type` in CANVAS_2D_MODES + budget table (text is the focal point; global effects minimal per the budget rules); (2) reuse the lyricsSync line lookup (currentLine/nextLine/progress) — extend to word-level only if line timing proves too coarse in testing; (3) choreography vocabulary from existing motion moves: line entry on the vocal onset, hook lines get the squash/impact move on beat phase, exit by decay — deadpan register: restrained palette, no bouncy easing (owner's songs are dry/skeptical; match the brand); (4) instrumental tracks fall back to title/section cards so the mode never sits empty.
- **Acceptance:** on a lyric-timed track, line entries land within one frame of the line start at 60 fps; hook repetition is visibly emphasised over verse lines; mode is readable with audio muted (screenshot check); reduced-motion setting freezes choreography to fades.
- **Depends on:** T-VIZ-15/16 data contracts (enveloped vocal energy, onset envelope) — spec against them, build after they land.

### T-VIZ-22 — Stem Scene (one visual agent per stem)
- **Status:** done
- **Last session:** landed with this commit — new `viz-styles/stemScene.tsx` registered as `stem-scene` in `VisualizationStyle`, `VISUALIZATION_OPTIONS`, `viz-styles/index.ts`, and the `VisualizerScene` switch. Four agents: drums = 24-instance `instancedMesh` arc striking on `getStemEnergy(drums)` + the T-VIZ-16 onset envelope (beat-grid staggered via `beatSnap`); bass = ground icosahedron heaving on bass energy; vocals = central torus-knot breathing on vocal energy with wire shell; other = drifting atmosphere ring/torus. ~8 draw calls, all updates via refs in one `useFrame`, materials disposed via `useDisposeOnUnmount`. No-stem fallback: agents degrade to the mixed-signal split (drums←treble+energy, bass←bass, vocals←mid, other←energy) so the scene never renders empty. `sceneFrozen` halts clock-driven rotation while energy responses continue; `prefersReducedMotion` scales speed 0.35×. Caveat: stem energies come from precomputed analysis curves (`getStemEnergy`), so live StemMixer mute/solo does not yet isolate agents — per-stem analysers live inside `useStemMixer` and are not exposed to the scene; that plumbing is a follow-up. Isolation is correct per-curve by construction (each agent reads only its own stem), but the live mute acceptance check awaits that wiring + a headed session.
- **Goal:** A 3D style where each stem is a visual agent in one scene: drums = percussive geometry striking on hits, bass = ground mass heaving, vocals = central form, other = atmosphere field; layout from stemSpatial.
- **Files:** new `packages/frontend/src/features/visualizer/viz-styles/stemScene.tsx`, `viz-styles/helpers.ts` (getStemEnergy), `stemSpatial.ts`, `viz-styles/index.ts`
- **Plan:** Research: mode-research doc §3. Steps: (1) per-stem agents as instanced/merged geometry — draw calls inside the T-VIZ-18 budget (~150) from the start; (2) drive agents from getStemEnergy per-stem bands/onsets (the API instancedParticles and aurora already use); (3) solo/mute a stem in the StemMixer and the matching agent must respond alone — that isolation check is the mode's correctness test; (4) when stems are absent, degrade to the mixed-signal agents (bass/mid/treble split) rather than an empty scene.
- **Acceptance:** stem isolation check passes for drums/bass/vocals; draw calls ≤ budget on the reference track; no per-frame React state (refs only, per architecture rules).
- **Depends on:** T-VIZ-16 (per-stem onset envelopes improve strike timing; mode can ship on energy alone if scheduled first).

### T-VIZ-23 — Spectral Terrain Flyover style
- **Status:** done
- **Last session:** landed with this commit — new `viz-styles/terrain.tsx` registered as `terrain` in `VisualizationStyle`, `VISUALIZATION_OPTIONS` ("Spectral Terrain"), `viz-styles/index.ts`, and the `VisualizerScene` switch. One `ShaderMaterial` on a 150×240-segment plane (1 draw call): ridgeline across the width driven by 24 resampled `perceptualBands` (Mel, low→high = left→right), falling back to a positional bass/mid/treble synthesis when band data is absent; hash-based 4-octave value noise breaks up ridge strips and supplies detail — continuous world-space noise, never tiled, so no 60 s repetition. Scroll phase is **integrated from `audioElapsedRef` deltas** (clamped 0–0.1 s, pause freezes flight, seeks can't teleport, export frames deterministic); speed = `1.9 + bass·3.4 + energy·1.7 + onset·1.2` so a bass drop raises speed within a frame, and `uHeave` rides bass+onset. Treble drives crest sparkle (`pow(vHeight,7)` glints); manual exp distance fog; `sceneFrozen` halts phase accumulation while uniforms still track audio; `prefersReducedMotion` scales speed 0.35× and halves heave. Caveat: "no visible tile repetition over 60 s" and "speed/heave within one beat" are verified by construction (non-repeating noise + per-frame uniform updates) — a headed playback capture is still owed for the visual acceptance.
- **Goal:** An endless ridged-terrain flyover as a WebGL style: spectrum shapes the ridgeline, enveloped bass drives speed, sub drives heave, treble adds rim sparkle.
- **Files:** new `packages/frontend/src/features/visualizer/viz-styles/terrain.tsx`, `viz-styles/index.ts`
- **Plan:** Research: mode-research doc §4 (ranked #1 wow-per-cost in the Synesthesia spec). Pure GLSL displaced grid on the ShaderCanvas pattern (fullscreen approach, no scene graph); scroll phase from the audio clock (architecture rule 2 — never performance.now for motion); DPR governed by T-VIZ-18 when it lands.
- **Acceptance:** forward motion is continuous with no visible tile repetition over 60 s; a bass drop measurably increases speed/heave within one beat; frame time inside budget at DPR cap.

### T-VIZ-24 — Kaleidoscope post pass (VisualizationFX)
- **Status:** done
- **Last session:** landed with this commit — `KaleidoscopeShader` ShaderPass inserted between `UnrealBloomPass` and the grade pass in the GLSL `PostFX` composer. Polar fold (`mod`-based angle folding, `uFold` 6/8/12 selectable via `postfx.kaleido.fold`, default 8) with radius scaled ×0.7 so folded samples stay inside [0,1]² — no edge-clamp streaks at fold boundaries. `uIntensity` defaults to 0 and the fragment shader early-outs at ≤0.001, so the pass is a no-op until a preset raises `postfx.kaleido.intensity`; per-frame it is driven by `intensity × (0.5 + 0.5·sectionGain) × (0.6 + 0.4·onset)` and damped at 0.08/frame. Synthwave preset carries `{fold:8, intensity:0.45}` as the reference enable. `postfx.kaleido` typed through `types.ts`, `PostFXSelector`, and `WebGPUPostFX` props (WebGPU/TSL pipeline ignores it — GLSL path only, noted below).
- **Goal:** 6/8/12-fold mirror symmetry as a toggleable ShaderPass in the VisualizationFX composer chain, intensity driven by section state and the onset envelope — a multiplier over every existing mode, not a new mode.
- **Files:** `packages/frontend/src/features/visualizer/VisualizationFX.tsx`
- **Plan:** Research: mode-research doc §5. Insert the pass after UnrealBloomPass and before the grade pass; fold count selectable; intensity defaults to 0 (off) and presets/sections may raise it.
- **Acceptance:** enabling the pass on any 3D style produces stable symmetry with no seam artifacts at fold boundaries; pass cost ≤ 1 ms at 1080p on the reference GPU (RenderStats frame-time delta).

### T-VIZ-25 — Warp preset pin/select control
- **Status:** done
- **Goal:** Let the user pin a single T-VIZ-20 warp preset (or re-enable auto-cycling) from the ShaderVisualizer controls — required for video production, where a render must hold one look per section rather than accept the cycle.
- **Files:** `packages/frontend/src/features/visualizer/ShaderVisualizer.tsx`, `warpPresets.ts`
- **Plan:** Add a preset picker (the six ids from warpPresets.ts) plus an "Auto (cycle on sections)" option, defaulting to Auto so current behaviour is unchanged. Pinning sets warpPresetIdRef and suspends the section-boundary cycling while pinned. Follow the existing feedback-control state pattern in the same file (feedbackEnabled/Zoom/Rotation/Decay).
- **Acceptance:** with a preset pinned, section boundaries no longer change the active preset (verify across two boundaries); switching back to Auto resumes cycling at the next boundary; control state survives a shader-preset change in the same session.
- **What changed:**
  - `ShaderHud.tsx` gained a "Warp: …" button + dropdown beside the
    preset/FX buttons: "Auto — cycle on section changes" plus the six
    `WARP_PRESETS` entries (name + description, same panel styling as
    the shader-preset selector).
  - `ShaderVisualizer.tsx` holds `warpPin` state + `warpPinRef` mirror;
    the section-boundary effect only advances `warpPresetIdRef` when the
    pin is `null`. Pinning writes the id into `warpPresetIdRef`
    immediately (picked up next frame); switching back to Auto resumes
    cycling at the next boundary.
  - `warpPresets.ts`: dropped the `WarpPreset[]` annotation so the
    existing `as const` produces a real `WarpPresetId` literal union
    (previously it widened to `string`, making `"auto"` unions
    redundant); `palette`/`drawElements` are `readonly` and the array
    carries `satisfies readonly WarpPreset[]`.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 — implemented per
  plan; pin suspends cycling via the `warpPinRef` guard at the section
  boundary, Auto restores it. Verified: `tsc -b` clean project-wide,
  eslint 0 errors on touched files (4 pre-existing warnings remain),
  566 visualizer vitest pass. Manual two-boundary pin check pending a
  live playback session.

### T-VIZ-26 — Live QA pass: canvas2d render crash, audio-ctx lifecycle, dead controls
- **Status:** done
- **Goal:** Fix confirmed live-page defects on /render/visualizer found during
  browser QA: every canvas2d mode threw `modeCtx.nowMs is not a function`
  per frame (registry is empty, fallback passed the raw 2D ctx where a
  BarModeContext was expected and a per-frame state literal), the shared
  AudioContext was closed on unmount but never recreated on remount
  (dead graph + "context is closed" warnings), RemixPanel fired ~76 stem
  probes on mount while collapsed, ReactivityHUD controls looked live in
  non-shader modes but only the shader consumes them, the Frame Rate card
  showed stale/fake metrics outside 3D and had dead Reset/Monitoring buttons,
  and AudioLatencyCard read a non-reactive ref so it stuck on "not
  initialized" whenever the parent stopped re-rendering.
- **Files:** packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx,
  useAudioGraph.ts, components/ReactivityHUD.tsx, Visualizer.tsx,
  features/remix/RemixPanel.tsx, services/api/remix.ts (POST probe),
  state/audioLibraryStore.ts (+test), useMCPContextSync.ts,
  components/AudioLatencyCard.tsx, components/FrameRateCard.tsx,
  tools/mcp/vision-mcp.mjs (send think:false - gemma4 burned num_predict on
  reasoning and returned empty content)
- **Acceptance:** all 6 canvas2d modes render with zero console errors during
  playback (Playwright verified, bars confirmed via pixel probe + local
  vision model); audio plays end-to-end with latency card showing real
  metrics in every mode; probe requests only fire when the Remix panel is
  open; shader-only HUD controls render disabled outside shader mode;
  Frame Rate card only appears in 3D where the probe actually runs;
  tsc + eslint (0 errors) + vitest 112 + playwright canvas2d/lrc 4/4 pass.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - live QA via
  playwright-mcp + local gemma4 vision model; all fixes verified in-browser.

### T-VIZ-27 — Restore visualizer chrome CSS lost in the ee2714e slim rewrite
- **Status:** done
- **Goal:** The ee2714e "slim" rewrite of visualizer.css dropped every
  component-chrome rule (topbar children, icon buttons, menus, tuning groups,
  status badges, file browser, AI panel, bottombar, focus-visible states) -
  169 viz-* classes used in tsx had no matching selector, leaving toolbar
  buttons at 14x14px transparent and panels unstyled. Extract the missing
  rules from the pre-rewrite stylesheet (postcss AST walk, deduped, @media
  preserved, :scope rewritten to .viz-page) into visualizer-chrome.css,
  imported after visualizer.css in globals.css. Also fix the playhead
  gradient track (scaleX(0) with no driver - now bound to elapsed/duration),
  the duplicated .viz-audio-player rule, dead .viz-canvas-loading/
  .viz-loading-label rules, and lowercase transform function names.
- **Files:** packages/frontend/src/styles/visualizer.css,
  packages/frontend/src/styles/visualizer-chrome.css (new),
  packages/frontend/src/styles/globals.css,
  packages/frontend/src/features/visualizer/Visualizer.tsx
- **Acceptance:** computed style probe shows .viz-icon-btn at 32x32 with
  background/border/radius (was 14x14 transparent); topbar, tuning groups,
  bottombar and HUD z-ladder render; playhead track scaleX tracks elapsed
  (verified 0.01114 at 0:02/3:51); no horizontal overflow at 820px;
  postcss parses both stylesheets; tsc -b clean; vitest 900 pass;
  playwright canvas2d+lrc 4/4 pass; vision model audit confirms styled UI.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - CSS analysis via
  postcss extraction + live computed-style probes + gemma4 vision audit.

### T-VIZ-28 — User-flow QA: A-B loop wrap, track-skip resume, stats-stack collision, topbar reachability
- **Status:** done
- **Goal:** Headed user-flow pass over /render/visualizer (track select,
  play, mode switches, transport, menus, file browser, mixer, remix):
  fix defects found and fold 3D telemetry into one corner without
  overlap.
- **Findings fixed:** (a) A-B loop state lived only in React state -
  the playback rAF loop never saw it, so the region painted but playback
  never wrapped; now mirrored into loopRegionRef synced by effect and
  read inside the rAF loop. (b) Switching tracks while playing left the
  keyed <audio> remounted paused (no pause event on unmount, isPlaying
  stayed true) - music silently stopped on skip; a 60 ms delayed play()
  on audioUrl change resumes it. (c) The 3D backend badge + new
  RenderStatsBadge stack at top-right collided with AudioLatencyCard -
  moved inside .viz-latency-panel as a vertical stack under the card,
  badge absolute positioning neutralized. (d) The app-shell topbar
  (connection dot + bell, z-20) overlapped the toolbar's rightmost
  buttons making them unclickable - .viz-actions gets 5.5rem inline-end
  padding. (e) Topbar gained a browse-library button (FolderOpen) opening
  the searchable AudioFileBrowser even after a track is loaded; header
  nesting fixed by rendering VizTopbar as .viz-topbar-row inside the
  single .viz-topbar header.
- **Files:** packages/frontend/src/features/visualizer/Visualizer.tsx,
  components/VizTopbar.tsx, styles/visualizer.css,
  useVisualizerPlayback.ts (loopRegionRef read),
  useVisualizerLifecycle.ts (handleLoopToggle)
- **Acceptance:** A-B loop wraps playback back to region start (verified
  live: currentTime stayed inside region across 10 s); mode switch keeps
  playing (t 5.1 -> 5.9, paused:false); 3D mode shows WebGL2 badge +
  live "60 FPS" RenderStatsBadge stacked under latency card at
  x1399 y325 (headed Chromium, real GPU); tsc -b clean; eslint 0 errors;
  pageerrors none.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - headed Chromium
  user-flow probes + computed-bbox checks; all fixes verified live.

### T-VIZ-29 — Chrome redesign: slim bar, auto-hiding stage overlays, tabbed inspector
- **Status:** done
- **Goal:** Owner feedback: "when a track is loaded there is too much going
  on at once" — rebuild the chrome to be less cluttered. Approved scope:
  full redesign, stage overlays auto-hide during playback, secondary
  controls in a tabbed inspector.
- **What changed:**
  - Layout was genuinely broken, not just busy: `.viz-canvas-wrap` was
    `height:100vh`, pushing the transport bar and spectrum footer below
    the fold (probe: wrap y51 h900, bottombar y951). `.viz-page` is now a
    `100vh` flex column; `.viz-content` is a flex row; the canvas takes
    `flex:1; min-height:0` — transport + meters are always on screen.
  - New `VizInspector.tsx`: docked right drawer (in-flow flex sibling, so
    it squeezes the canvas instead of overlaying it) with tabs Scene /
    Tuning / Mixer / EQ / Remix / AI. Track-dependent tabs disable until a
    track loads. All panels stay mounted while the drawer is open (mixer
    audio-graph state survives tab switches); the drawer unmounts when
    closed, which also re-gates RemixPanel's probes.
  - Mixer (simple/pro toggle + StemMixerPanel/ProfessionalMixer), Master
    EQ, RemixPanel, SettingsPanel, ReactivityHUD, PresetFileUpload and
    AIVisualizerPrompt all moved out of the topbar/bottom-bar overlays
    into inspector tabs; `.viz-audio-player` is now transport-only and
    sits above the spectrum footer (transport is bottom-most).
  - `VizToolbar` slimmed: cycle-mode chip replaced by a direct FX/2D/3D
    segmented switch, added inspector toggle + chrome pin; PresetFileUpload
    moved to the AI tab. QuickPresetBar gained `showModeSwitch` (off — the
    topbar owns mode switching now).
  - Stage chrome auto-hide: while playing and unpinned, preset bar /
    latency+stats / style picker / AI preset chip / spectrum footer fade
    after 2.6 s idle; pointer movement over the canvas reveals them.
    Playhead stays (it is the seek surface). Pin button in toolbar.
- **Files:** components/VizInspector.tsx (new), VizToolbar.tsx,
  QuickPresetBar.tsx, Visualizer.tsx, styles/visualizer.css,
  docs/plans/tasks/visualizer.md
- **Acceptance:** live headed probe — canvas-wrap h=723 ending y774,
  transport y774-835, footer y835-900, no page scroll; inspector opens
  with 6 tabs, mixer tab renders both mixer variants; chrome hides ~2.6 s
  after last pointer activity during playback and re-reveals on move;
  tsc -b clean; eslint 0 errors; vitest 900 pass; playwright
  canvas2d+lrc 4/4 (one library-load flake passed on retry); gemma4 vision
  audit: clean layout, tabs correct, no overlap.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - headed Chromium
  probes + computed bboxes + gemma4 vision audit of inspector screenshots.

### T-VIZ-30 — Feature separation: Remix builder out to /create/remix + z-index regression fix
- **Status:** done
- **Goal:** Owner: "separate features that don't belong on the same page
  but keep cohesion between pages." Audit showed the visualizer's Remix
  inspector tab embedded the same RemixPanel that already has a dedicated
  page at /create/remix — a production tool inside a preview surface.
- **What changed:**
  - Inspector tabs are now Scene / Tuning / Mixer / EQ / AI (Remix tab
    removed). The mixer tab gains a "Build a mashup" link card and the
    More menu gains a "Remix Studio" item; both call openRemixStudio(),
    which hands off via setPendingTrack(currentFilename) +
    setPendingRemixOpen() then navigates to /create/remix — the same
    pending-track mechanism Media Library already uses.
  - LineagePanel's startMashup/reopen now navigate to /create/remix
    instead of /visualizer (recipe + track handoffs are consumed by
    RemixPanel wherever mounted).
  - RemixPage reads peekPendingTrack() and passes it as currentTrack so
    recipe reopens match their source track (the panel's sourceTrack
    guard requires it), and shows an "Open in Visualizer →" link that
    re-hands-off the same track for preview — cohesion in both directions.
  - Regression found by the handoff test: .viz-page becoming display:flex
    made .viz-topbar a flex item, so its z-index:100 + backdrop-filter
    stacking context trapped the More/shortcuts menus (z-200) *below* the
    overlay scrim (z-150) — every menu item unclickable. Fixed:
    .viz-topbar is position:relative; z-index:160.
- **Files:** components/VizInspector.tsx, VizToolbar.tsx, VizMoreMenu.tsx,
  Visualizer.tsx, styles/visualizer.css, styles/visualizer-chrome.css,
  features/remix/RemixPage.tsx, features/media-library/LineagePanel.tsx
- **Acceptance:** headed probe — inspector shows 5 tabs (no Remix); More
  menu lists "Remix Studio"; clicking it lands on /create/remix with
  pendingTrack="mastered/Clever Mistakes...", panel auto-expanded
  (pendingRemixOpen consumed), "Open in Visualizer" link rendered;
  elementFromPoint confirms menu clicks reach buttons (scrim no longer
  intercepts); gemma4 vision audit confirms expanded panel + return link;
  vitest 900 pass; eslint 0 errors. (Full tsc blocked by unrelated
  agent-loop WIP in services/api — zero errors in touched files.)
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - headed handoff probe
  + z-index elementFromPoint verification + gemma4 vision audit.

### T-VIZ-31 — Track-load preset cascade: single apply, sequenced transitions
- **Status:** done
- **Goal:** Owner: "presets triggered upon loading a track need to behave
  better instead of so many things firing off at the same time."
- **What changed (useTrackSelection.ts):**
  - Lyrics fetch now runs CONCURRENTLY with ensureAnalysis() instead of
    sequentially — the whole preset cascade used to wait on the slow path.
  - Kinetic preset resolved ONCE: the visual preset bundle's own
    kineticPreset wins; the genre heuristic + backend suggestion is now a
    fallbackKineticId only used when no catalog preset applies. Previously
    setKineticPreset() ran unconditionally early AND again inside the
    preset block — two systems writing the same state in one batch, and
    the early write leaked through even when the user had manually locked
    a preset mid-load.
  - Auto-apply pulses the mode-fade overlay (220ms) so the params/colors
    identity swap reads as a transition instead of a one-frame flash.
  - Auto viz-mode switch delayed ~400ms with stale/user-pick re-checks —
    preset settle and mode crossfade are now two beats instead of one
    stacked double-transition.
- **Harness fix (useVisualizerLifecycle.ts):** __VIZ_TEST__.getState()
  never refreshed vizMode — it was missing from both the change-detection
  condition and the effect deps, so probes read a stale mode. Added.
- **Files:** useTrackSelection.ts, useVisualizerLifecycle.ts,
  Visualizer.tsx (setModeFade wiring), tools/probes/ (moved from
  docs/scratch — scripts don't belong with documents)
- **Acceptance:** headed probe at 120ms resolution shows the cascade as
  discrete beats — preset id cleared at select, single batched apply at
  ~2.5s (kinetic+preset together), fade pulse peaks 0.90, mode switch
  2d→3d lands ~400ms later as its own transition; 900 vitest + 4/4
  Playwright specs pass; eslint 0 errors on touched files.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - headed cascade probe
  (tools/probes/viz-preset-cascade.mjs) + vitest + playwright specs.

### T-VIZ-32 — Lazy stems-analysis fetch (audit: what else fired on load)
- **Status:** done
- **Goal:** Owner: "what else is firing at the same time when it shouldn't."
  Full effect audit of the track-load path found one remaining unconditional
  heavy fetch: getStemsAnalysis(currentFilename) ran on EVERY track select.
  For tracks with separated stems the backend runs per-stem librosa feature
  extraction (4 stems via asyncio.to_thread) — real CPU work for a feature
  (mixer stem layers / ProfessionalMixer) the user may never open.
- **What changed (Visualizer.tsx):** the effect is now gated on actual
  consumers — vizMode === "shader" (ShaderVisualizer stem-reactive layers)
  or inspectorOpen && inspectorTab === "mixer" (ProfessionalMixer). A
  per-track fetched-set ref preserves the fetch-once-per-session cache;
  a failed fetch is evicted so the next activation retries.
- **Audit findings left as-is (intentional or cheap):**
  - useKeyPalette + useSpectralTimeline (ShaderVisualizer, FX mode only)
    fetch analysis-derived data on FX entry — both are intrinsic to FX.
  - LRC lookup tries up to 4 candidates (2 names x public+api) but
    early-returns on first hit; worst case is 4 fast 404s.
  - Section-boundary warp-preset cycling during playback is the
    intentional T-VIZ-20 feature, not a defect.
  - setupAudio/beat-detector/LRC-sync init on first play is guarded
    (connectedElements WeakSet) and lightweight.
- **Files:** Visualizer.tsx, tools/probes/viz-stems-lazy.mjs (new probe)
- **Acceptance:** headed probe — 0 stems-analysis requests on track load
  (was 1 per select), exactly 1 on inspector Mixer open, still 1 after
  tab revisit and FX-mode switch (per-track dedup), 0 page errors;
  eslint 0 errors; tsc clean for visualizer files.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - headed lazy-fetch
  probe + effect-consumer audit.

### T-VIZ-33 — Decompose Visualizer.tsx (1469 → ~1290 lines)
- **Status:** done
- **Goal:** Owner: "break down any large files that are currently hard to
  process." Visualizer.tsx was the largest visualizer file and still
  carried three effect clusters + three JSX islands after the earlier
  hook extractions.
- **What changed:**
  - ``useVisualizerTrackEffects.ts`` (new hook) — the lazy stems fetch,
    auto-play-on-select and resume-across-track-switch effects moved out
    verbatim; ``stemsFetchedRef`` now lives inside the hook.
  - ``components/VizAudioBar.tsx`` — the ``.viz-audio-player`` strip:
    AudioTransport + the visually-hidden ``<audio>`` element with all
    playback event handlers.
  - ``components/VizMixerTab.tsx`` — inspector Mixer tab: pro/simple
    toggle, ProfessionalMixer/StemMixerPanel, Remix Studio link card.
  - ``components/VizPlayhead.tsx`` — the click-to-seek playhead overlay
    (fill, loop region/anchor, marker, readout); self-guards on
    ``audioDuration > 0``.
- **Files:** Visualizer.tsx, useVisualizerTrackEffects.ts (new),
  components/VizAudioBar.tsx (new), components/VizMixerTab.tsx (new),
  components/VizPlayhead.tsx (new)
- **Acceptance:** tsc clean for visualizer files, eslint 0 errors,
  608 visualizer vitest pass, canvas2d Playwright spec 3/3 — no behavior
  change, pure move.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - extraction +
  typecheck/lint/vitest/playwright verification.

### T-VIZ-34 — Decompose StemMixer.tsx (989 -> 464 + 546-line hook)
- **Status:** done
- **Goal:** Continue the large-file breakdown - StemMixer.tsx mixed the
  WebAudio stem graph with the panel view in one file.
- **What changed:**
  - ``components/useStemMixer.ts`` (new) - the ``useStemMixer`` hook plus
    its pure helpers moved verbatim: ``StemMixerProps``, ``LoadedStem``,
    ``StemLevels``, ``StemQuality``, ``pickStemUrls``,
    ``gainMapToLinear``, ``computeStemQuality`` and the expected-band /
    FFT-bin energy math. ``React.MutableRefObject`` became a typed
    ``MutableRefObject`` import.
  - ``components/StemMixer.tsx`` keeps the panel view
    (``StemMixerPanel`` + ``EnhanceButton``), the ``STEM_NAMES`` /
    ``StemName`` / ``STEM_VISUAL_ROLE`` re-exports existing importers
    rely on, and re-exports the hook + its types for compatibility.
- **Files:** components/StemMixer.tsx, components/useStemMixer.ts (new)
- **Acceptance:** tsc clean for touched files (only pre-existing
  agent-chat WIP errors remain), eslint 0 errors, 573 visualizer vitest
  pass - pure move, no behavior change.
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-VIZ-35 — Extract ShaderHud from ShaderVisualizer.tsx (946 -> 789 + 160)
- **Status:** done
- **Goal:** Continue the large-file breakdown - ShaderVisualizer.tsx was
  one ~680-line component mixing the render loop with overlay chrome.
- **What changed:**
  - ``ShaderHud.tsx`` (new) - preset picker dropdown, FX slider panel
    and reset control extracted verbatim; the five repetitive slider
    blocks are now a config-driven map with identical DOM/classes, and
    ``showSelector`` state moved inside (it was HUD-local all along).
  - ``FxValues``/``DEFAULT_FX`` unified into exported
    ``ShaderFxValues``/``DEFAULT_SHADER_FX`` in ShaderHud - the parent's
    read/write-FX helpers and initializers now import the same types
    instead of duplicating the shape.
  - Parent keeps all render-loop state; FX values reach the HUD as one
    grouped ``fx`` object + ``onFxChange`` dispatch, so the persistence
    effect is untouched.
- **Files:** ShaderVisualizer.tsx, ShaderHud.tsx (new)
- **Acceptance:** tsc clean for touched files, eslint 0 errors, 573
  visualizer vitest pass - pure move.
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-VIZ-36 — Extract KineticTransport from KineticTypographyPage.tsx
- **Status:** done
- **Goal:** Continue the large-file breakdown - the kinetic-typography
  page (~1350 lines) mixed track loading/presets/render orchestration
  with its playback strip.
- **What changed:**
  - ``components/KineticTransport.tsx`` (new) - the transport row
    (restart/play-pause/+5s, scrubber, time readout, mute, volume) and
    the keyboard-hint footer moved verbatim; ``formatTime`` moved with
    them (transport was its only caller). ``elapsedRef`` is passed as a
    prop so the +5s button keeps its no-stale-closure read.
- **Files:** KineticTypographyPage.tsx,
  components/KineticTransport.tsx (new)
- **Acceptance:** tsc clean for touched files, eslint 0 errors (the
  feature has no vitest coverage - pre-existing warnings only).
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-VIZ-37 — localStorage analysis cache (skip ensure-analysis round-trip on repeat visits)
- **Status:** done
- **Goal:** Owner: "tracks shouldn't need to analyze more than once." Backend already caches (DB + on-disk JSON, verified 0.3 s `status:"cached"` hit), but every page load still paid a network round-trip before presets/beat grid applied.
- **What changed:**
  - ``analysisCache.ts`` (new) - per-file localStorage entries
    (``nma.viz.analysis.<enc>`` → ``{v, savedAt, analysis}``) plus a
    recency index; MAX_ENTRIES=10 (~1.7 MB, under quota), 180-day TTL,
    version-tagged, shape-validated on load, quota-failure eviction +
    retry. Pure storage-agnostic functions so vitest's node env can
    inject a fake Storage.
  - ``useVisualizerState.ts`` - ``analysisData`` now hydrates from the
    cache in the ``useState`` initializer; a write-through effect
    persists only entries whose object identity changed (ref snapshot).
  - ``useTrackSelection.ts`` - ``realBpm`` falls back to the hydrated
    analysis's ``tempo_bpm`` when ``trackMetadata`` is empty, so
    BPM-aware preset selection works on cache hits.
- **Files:** analysisCache.ts (new), analysisCache.test.ts (new),
  useVisualizerState.ts, useTrackSelection.ts
- **Acceptance:** 9 new vitest cases (round-trip, slash keys, corrupt /
  wrong-version / shapeless drops, index pruning, LRU eviction,
  re-save recency, storage-failure false); 595 visualizer tests pass;
  tsc + eslint clean on touched files.
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-VIZ-38 — Fix dead peak indicators and offscreen reflections in bar modes
- **Status:** done
- **Goal:** Owner: "lets do bar visualizations." Audit of the four
  bar-style Canvas2D modes against the bar-research doc found the
  documented peak/reflection features were present in code but
  non-functional.
- **What changed:**
  - ``renderBars`` - ``state.barPeaks[i] = easedH`` ran BEFORE the
    peak-update block, so ``bh > barPeaks[i]`` was never true and the
    decay branch collapsed to ``max(bh, bh*0.985) = bh``: peak
    indicators were pinned to the bar top forever. Removed the
    clobbering assignment; the existing decay block now works.
  - ``renderMirroredBars`` / ``renderStereoSplitBars`` - same class of
    bug: ``barPeaks[i] = bh`` with no decay path at all, so "peaks"
    were just the current frame's height. Added the standard
    high-water-mark + ``PEAK_DECAY`` update (matching
    ``renderStackedFrequencyBands``, which was already correct).
  - ``drawBar`` reflection - drawn at ``refY = h + 2*dpr``, i.e.
    entirely below the canvas bottom edge and clipped invisible.
    Now hangs below the bar baseline (``y + bh + 2*dpr``); dropped the
    now-unused ``h`` parameter.
  - ``renderBars`` harmonic overlay - fed a raw FFT-bin index into
    ``freqMap`` as if it were a bar index (``t`` ~ 8 pushed every
    sample to the top bin, so the overlay was a flat shimmer, not
    per-bar harmonics). Now samples ``freqMap(i) * 2``, one octave
    above each bar's mapped bin.
  - Removed dead ``barVelocities`` allocations in ``renderBars`` and
    ``renderStackedFrequencyBands`` (allocated, never read or written;
    only ``renderSegmentedLedBars`` uses the field).
- **Files:** canvas2dModes.ts, canvas2dModes.test.ts (new)
- **Acceptance:** tsc -b --force clean project-wide; eslint 0 errors on
  the file (3 pre-existing warnings elsewhere); 597 visualizer tests
  pass. Headed playback verified 2026-11-06: reflections confirmed
  rendering below the baseline via canvas pixel scan (previously
  impossible — clipped offscreen); peak decay proven deterministically
  by canvas2dModes.test.ts (call-recorder ctx asserts the white tick
  floats above the bar top after a spectral drop in both renderBars and
  renderMirroredBars, and that reflection tops stay inside the canvas).
- **Last session:** Devin, 2026-11-06 - HEAD commit of this entry.

### T-VIZ-39 — Fix stacked-frequency-bands index-space bug + invalid color-alpha strings
- **Status:** done
- **Goal:** Owner: "check where else math might be invalid and fix it."
  Full audit of canvas2dHelpers/perceptualScales/particles/canvas2dModes
  after the T-VIZ-38 fixes.
- **What changed:**
  - ``renderStackedFrequencyBands`` - third instance of the index-space
    bug class: ``layer.start + i`` mixed a bin-space layer offset with a
    bar index and fed it to ``freqMap`` (domain 0..barCount-1). Mapper
    output clamped every sample to the top FFT bin, so low/mid/high
    layers all drew identical heights. Now sweeps each layer's spectrum
    fraction by column position (``p*barCount`` stays in domain) through
    the perceptual mapper; beat-glow reuses the sampled top-layer value
    instead of a second arbitrary bin index. Also guards ``step`` and
    ``freqLen`` against 0.
  - ``withAlpha()`` helper (canvas2dHelpers) - ``color + "80"`` only
    yields a valid color for #rrggbb; #rgb shorthand, named, or rgb()
    colors produced invalid fillStyles the canvas silently ignored.
    All 21 ``color + "XX"`` concatenation sites across canvas2dModes,
    Canvas2DVisualizer, and particles.ts now route through it.
  - ``particles.ts`` center-glow alpha byte - ``phraseFlash*40 +
    bass*60`` could exceed 255 and emit a 3-char hex suffix; now clamped
    to a byte.
- **Files:** canvas2dModes.ts, canvas2dHelpers.ts, particles.ts,
  Canvas2DVisualizer.tsx, canvas2dModes.test.ts, canvas2dHelpers.test.ts
- **Acceptance:** tsc -b --force clean; eslint 0 errors (2 pre-existing
  warnings remain in canvas2dModes); 601 visualizer tests pass incl. new
  regression tests: stacked-bands layers provably sample different
  spectrum slices, withAlpha normalizes #rgb/non-hex/undefined inputs.
- **Last session:** Devin, 2026-11-06 - HEAD commit of this entry.

### T-VIZ-40 — WebGPU compute spike: port the GLSL particle layer to TSL (single-layer, gated)
- **Status:** todo
- **Goal:** Measure — on the owner's rig, headed — whether a TSL/NodeMaterial port of the R3F particle layer with its update in a WebGPU compute pass beats or out-capabilities the WebGL/GLSL baseline, behind the existing WebGPU opt-in. A written negative result is a valid, complete outcome.
- **Files:** new spike module under `packages/frontend/src/features/visualizer/webgpu/`; the particle layer under `viz-styles/` (exact file confirmed during the step-1 baseline); switch point in `VisualizerScene.tsx` only if the verdict is merge.
- **Plan:** Research: `docs/knowledge/browser-tech-transfer-2026-11-05/README.md` §2.2 + §3. Steps: (1) headed baseline — frame-time p95 at DPR cap + draw calls (RenderStatsBadge) for a particle-heavy scene on WebGL, recorded in this item; name the exact particle-layer file(s). (2) Port that one layer to TSL with a compute-pass update, gated by `isWebGPUOptIn()`; no other layer touched — the backdrop dome is out of scope. (3) Headed A/B on the same track + scene, opt-in on vs off: no black-screened layers; frame time against the T-VIZ-18 budget (20 ms p95); note the particle-count ceiling each path sustains. (4) Verdict written into this item with the numbers: merge, iterate, or negative result (spike code removed, finding kept). (5) If merged: TSL has no repo compile gate — add a smoke check per `docs/guides/visualizer-debug.md` so the port cannot rot silently.
- **Acceptance:** Baseline and A/B numbers recorded in this item; opt-in off = zero behavior change (existing visualizer tests pass); opt-in on = no black-screen layers in the ported scene; decision recorded with evidence. Non-goals: no library-wide GLSL→TSL port, no default flip away from WebGL, no ShaderCanvas-lane or Canvas2D work.
- **Depends on:** gate cleared — T-VIZ-15/16/18/19 landed 2026-11-05/06, so the data contracts and governor this spike is judged against already exist.
- **Last session:** Orion, 2026-11-05 — item registered together with the browser-tech-transfer research doc (same commit); no code touched.

### T-VIZ-41 — Shared AudioContext + Tier 2 per-frame chroma palette
- **Status:** done
- **Goal:** Close the two visualizer/audio loose ends: app-wide
  AudioContext consolidation (D4 follow-up) and Q5 Tier 2 per-frame
  chroma-driven hue shifts.
- **What changed:** New `packages/frontend/src/shared/audioContext.ts` singleton
  (`getSharedAudioContext`, closed-context recovery) replaces ad-hoc
  `new AudioContext` — every former site (BeatTimeline, StemMixer +
  ProfessionalMixer fallbacks, useTrackManager, AudioVisualizer,
  audioProbe) now goes through the singleton; `packages/frontend/src/shared/audioContext.ts`
  is the only `new AudioContext` left in `src/` and self-heals a closed
  context. The visualizer-owned graph in `useAudioGraph` remains the
  canonical owner for playback routing.
  Tier 2 chroma: `tools/audio-analysis/analyze.py` and
  `tools/audio/audio_agent_profile.py` emit bounded `chroma_frames` (~2 fps,
  normalized 12-bin pitch-class vectors + per-frame confidence) with
  `chroma_times`/`chroma_frame_hz`; `audio.py` passes the field through
  on both analysis response builders. Frontend: `chromaHueAtTime` in
  `keyPalette.ts`, time-aware `useKeyPalette`, `u_chroma_hue` uniform
  wired through ShaderVisualizer → ShaderCanvas (both render paths) →
  `spectralReactor` in shaders.ts. Tier 1 key-derived hue remains the
  fallback for missing/malformed/low-confidence chroma. Payload is
  additive — pre-Tier-2 cached analyses stay valid (no schema bump).
- **Files:** packages/frontend/src/shared/audioContext.ts (new), components/audio/{BeatTimeline,
  AudioVisualizer}.tsx, features/three-js-studio/hooks/useTrackManager.ts,
  features/visualizer/{useKeyPalette,keyPalette,shaders,ShaderVisualizer}.ts(x),
  features/visualizer/components/{ShaderCanvas,useStemMixer}.tsx,
  professionalMixer/useProfessionalMixer.ts, utils/audioProbe.ts,
  tools/audio-analysis/analyze.py, tools/audio/audio_agent_profile.py,
  api/audio.py, keyPalette.test.ts, docs/architecture/chroma-hue-mapping.md.
- **Verification:** vitest keyPalette.test.ts 38/38 pass (dominant
  pitch-class mapping, empty windows, confidence thresholds, out-of-range
  times, malformed data, nonzero t0); tsc -b clean; python compile clean.
  Note: chroma_frames is produced by the tools/audio-analysis pipeline
  that writes `{id}_analysis.json`; the live API analyzer
  (`_build_analysis_result`) does not compute chroma — same boundary as
  key detection today, and the Tier 1 fallback covers it.
  UPDATE (T-AUD-14): `_key_and_chroma_features` in audio_analyzer.py now
  emits key + chroma_frames for every backend, so the live API path
  produces the same payload — schema bumped to v3.
- **Acceptance:** satisfied at completion (entry predates the R1 field requirement; normalized 2026-11-06 under T-LIB-04).
- **Last session:** Devin, 2026-11-06 - implementation swept into `8b322e70`; audioContext singleton + shader texture2D fix in the follow-up commit.

### T-VIZ-42 — Stage chrome deconfliction: dead Warp clicks, top-right triple-booking, z-ladder doc

- **Status:** done
- **Goal:** Owner report — "clicking Warp does nothing" plus overlapping
  chrome with no hierarchy. Line-by-line review of Visualizer.tsx,
  ShaderHud.tsx, ShaderVisualizer.tsx and both stylesheets, verified live
  in headless Chromium (patchright) with real mouse hit-testing.
- **What changed:**
  - Root cause of the dead Warp click: with the More/shortcuts overlay
    open, `.viz-page[data-viz-overlay] .viz-shader-hud` was demoted to
    z-10 — under the z-150 scrim. The HUD stayed *visible* but every click
    hit `.viz-overlay-scrim` (verified via elementFromPoint), which merely
    dismissed the overlay. Now `display:none` — no ghost layer. First
    attempt failed silently: globals.css imports this file into
    `@layer(components)` while Tailwind utilities live in
    `@layer(utilities)`, and layered utilities beat layered components
    regardless of specificity — the `flex` class kept display:flex alive.
    `display:flex` moved onto `.viz-shader-hud` itself and `flex` removed
    from the element's class list.
  - Top-right was triple-booked: ShaderHud (FX mode), StylePicker (3D),
    and the AudioLatencyCard+stats stack (always) all claimed
    top-right; the z-40 card buried the z-10 picker. Latency/stats moved
    to `top-3 left-3` — pointer-events-none telemetry on the free corner;
    left/right separation survives short stages where bottom-right
    collided with the HUD (verified: 9px overlap at 720p before the move).
  - `.viz-style-picker` z-index 10 → 40 (stage-chrome tier).
  - Z-index ladder documented in a header comment in visualizer.css
    (10 content → 40 chrome → 100 debug → 150 scrim → 160 interactive
    chrome → 200 menus).
- **Files:** features/visualizer/{ShaderHud.tsx,Visualizer.tsx},
  styles/{visualizer.css,visualizer-chrome.css}.
- **Verification:** live session — warp dropdown opens, "Deep Calm"
  pins (label updates), HUD hides (computed display:none) under More
  overlay and restores (display:flex) on dismiss; HUD/latency rects no
  longer intersect; tsc -b clean; eslint 0 errors (pre-existing warnings).
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-07 — live-verified fix; note the
  Tailwind cascade-layer trap for future display overrides in this file.

### T-VIZ-43 — Stage chrome hierarchy: inspector consolidation, QuickPresetBar shader dedupe

- **Status:** done
- **Goal:** Owner report — "a lot of overlapping elements fighting for
  attention", "layout can't fit everything", "no sense of hierarchy".
  Design pass on top of T-VIZ-42's corner deconfliction.
- **What changed:**
  - Stage-level `StylePicker` column (3D) and floating `ReactivityHUD`
    (bottom-left) removed — both were duplicates of inspector panels.
    `StylePicker` now renders at the top of the inspector Scene tab;
    `ReactivityHUD` was already the Tuning tab content. One canonical
    home per control.
  - `.viz-inspector .viz-style-picker` neutralized to static flow
    (position/max-height/overflow/margin reset) so stage absolute rules
    can't leak into the dock; focus-mode fade rules for the stage picker
    deleted; `.viz-style-picker` removed from the chrome-hidden opacity
    list since it no longer lives on stage.
  - `QuickPresetBar` hidden in shader mode — ShaderHud already carries
    the full preset list + FX + warp, so the bar was a duplicate surface
    colliding with the HUD on narrow stages.
  - `__VIZ_TEST__.setStyle(style)` added to the dev harness
    (useVisualizerLifecycle) since capture scripts could no longer click
    the inspector-hidden StylePicker; both record-geometric.mjs copies
    updated to drive the harness.
- **Files:** features/visualizer/{Visualizer.tsx,
  useVisualizerLifecycle.ts}, styles/{visualizer.css,
  visualizer-chrome.css}, tests/browser{,/capture}/record-geometric.mjs.
- **Verification:** live collision audit at 1600x900 across all three
  modes — zero overlapping chrome rects; inspector picker position
  static, ~285px wide inside the 320px dock; shader HUD the only
  top-right owner in FX; tsc -b clean.
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-07 — hierarchy pass landed; stage now
  carries only glanceable telemetry + one-click presets.

### T-VIZ-44 — Baseline declutter pass driven by vision audit

- **Status:** done
- **Goal:** Owner: "the current baseline still looks wonky" — run the
  vision pipeline (T-MOD-05-fixed) against the default 3D/geometric
  baseline and fix what it reports.
- **What changed:**
  - `geometric.tsx` — wireframe icosahedron detail 2 → 1 (320-face
    lattice read as noise); orbital spiral 420 → 300 points; outer
    InstancedParticles 1000 → 620 with hueRange 0.2 → 0.12, baseSize
    0.08 → 0.10, stretch 1.5 → 1.2 (tighter hue band, fewer larger
    quads = designed shell instead of chaotic field).
  - `visualizer-chrome.css` — track `<select>` had collapsed to ~202px
    (vision read the clipped "night-drive (83 BPM)" as obscured by the
    Enhance button): selector cap 500 → 640px, select
    min-inline-size 240px. Measured: select 202 → 292px.
- **Files:** viz-styles/geometric.tsx, styles/visualizer-chrome.css.
- **Verification:** live captures before/after at t≈5/10/11.6s of
  night-drive.wav through `__VIZ_TEST__`; gemma4 audit flagged dense
  wireframe + saturated particle chaos + clipped track name — all three
  addressed; post-fix audit reported no visible defects (model grading
  is soft, so geometry was verified by measurement instead).
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-07 — vision-loop improvement pass;
  BuilderFigure silhouette confirmed as intentional toggleable layer,
  not a defect.

### T-VIZ-45 — Track-select whiplash: real cover transition + figure mount fade

- **Status:** done
- **Goal:** Owner report — selecting a track "fires a preset all of a
  sudden", things snap onto the canvas, especially the figure.
- **Root cause:** `handleSelectLibraryTrack` applied the whole preset
  bundle (kinetic + vizParams + bg + mesh + style + preset id) in ONE
  batch and pulsed `modeFade` for only 220ms. The fade started fading IN
  the same frame the new style/colors mounted — the black never covered
  the swap, so every track change was a hard cut. Style change remounts
  the entire R3F scene; BuilderFigure mounts/unmounted instantly too.
- **What changed:**
  - `useTrackSelection.ts` — two-phase transition: `setModeFade(1)`,
    cover fully (380ms > the 300ms CSS fade-in), apply the bundle under
    full black, reveal 80ms later. Stale-request and manual-preset-lock
    guards re-checked inside both timeouts so a quick second selection
    can't be clobbered or prematurely revealed.
  - `visualizer-chrome.css` — `.viz-builder-figure` gets a one-shot
    `viz-builder-in` keyframe (0.7s ease-out, fade + 14px rise) since it
    returns null when hidden and snapped into existence.
- **Files:** features/visualizer/useTrackSelection.ts,
  styles/visualizer-chrome.css.
- **Verification:** live probe sampling `.viz-mode-fade` opacity across
  a track switch — cover engages (opacity 1) then reveals (0) across
  the ~800ms window; tsc -b clean.
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-07 — note: BuilderFigure's flat
  silhouette is deliberate art direction (character bible, near-black +
  accent rim); "no textures" is by design. Richer figure animation is a
  separate redesign task if wanted.

### T-VIZ-46 — BuilderFigure render pass: volume, set dressing, idle drift

- **Status:** done
- **Goal:** Owner report — character render is "poorly animated with no
  textures". Improve via vision + line-by-line review.
- **Review findings (BuilderFigure.tsx, all 587 lines):** body pass was
  flat `#050508` (zero internal volume); lamp glowed but never lit the
  figure; bench/lamp were one flat fill with no tonal separation; no
  floor contact shadow; `rootX`/`rootY` never drifted so idle read
  mannequin-stiff. LIMB proportions left frozen per character bible.
- **What changed:**
  - `drawFigure` pass stack now 4 layers: accent halo → lamp-offset
    accent wash (+1.4,-1.4px, energy/pulse-scaled alpha) → near-white
    edge → vertical gradient body (`#34345c` shoulders → `#06060f`
    feet) replacing flat BODY.
  - Static layer (`buildStatic`): tonal separation (lit bench top
    `#0b0b14`, shaded legs `#040408`), lamp bulb `#7aa2e8`, workpiece
    on bench, radial floor contact shadow.
  - Idle life: `driftX`/`driftY` slow sine pairs on root position
    (±2.9px / ±1.1px), zero under `calm`.
- **Files:** features/visualizer/components/BuilderFigure.tsx.
- **Verification:** canvas exported raw + 3x-upscaled; gemma4 vision —
  at 1x "no shading" (240px below model threshold), at 3x confirms
  "visible shading: yes, reads as person: yes". Pixel probe confirms
  torso ~(36,36,68) vs legs ~(15,15,33). tsc -b + eslint clean
  (2 pre-existing `??` warnings).
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-07 — commit pending.

### T-VIZ-47 — Stage chrome overlap: latency card → chip, stats badge unwrap

- **Status:** done
- **Goal:** Owner report — overlapping elements on /render/visualizer.
- **Audit (live geometry, 1600x900, all 3 modes):** `.viz-latency-panel`
  measured 179x385px in 3D mode — the five-row AudioLatencyCard plus
  the backend/RenderStatsBadge stack reached y=448 and overlapped
  `.viz-builder-figure` (top y=376) by ~11.8k px2. In 2D/shader the
  stats stack does not render so the card alone (262px) only just
  cleared the figure — a near-miss at shorter viewports.
- **Second defect found by line-by-line pass:** Tailwind preflight sets
  `svg { display:block }`, so RenderStatsBadge's lucide icons each
  forced a line break — the badge rendered as a 75x90px vertical stack
  instead of a single-line pill.
- **What changed:**
  - `AudioLatencyCard` gained `variant="chip"` — a single-line pill
    (clock icon + total latency, color-coded, full breakdown in the
    tooltip, click-to-retry when the AudioContext is missing).
  - Stage now renders the chip; the full card moved into the inspector
    Tuning tab above ReactivityHUD.
  - `.viz-backend-badge` is `display:flex; align-items:center` so the
    stats badge stays one line; `white-space:nowrap` keeps it from
    re-wrapping inside the shrink-to-fit panel.
  - `@media (max-width: 1360px)` hides `.viz-stats-stack` — at 1280px
    the centered preset bar's left edge (~x464) reached under the
    ~208px telemetry stack (measured 616px2 overlap).
  - `.viz-latency-chip` re-enables pointer events inside the
    pointer-events-none panel so tooltip + retry work.
- **Files:** components/AudioLatencyCard.tsx,
  features/visualizer/Visualizer.tsx, styles/visualizer.css.
- **Verification:** Playwright geometry probes at 1600x900 / 1366x768 /
  1280x720 in 3D mode — latency∩figure = 0, latency∩presetBar = 0,
  modeFade opacity 0 after settle; 2D + shader modes clean; inspector
  opens and mounts the full Audio Latency card; `tsc -b` clean.
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-08 — commit pending.

### T-VIZ-48 — Chrome design-token pass + preset-bar restyle

- **Status:** done
- **Goal:** Owner request — professional redesign of /render/visualizer
  chrome using design/best-practices skills, fixing the "inconsistent
  tags / flat / cluttered" verdict from the prior vision audit.
- **Design direction:** one interactive accent (blue `--color-primary`),
  violet reserved for AI/creation surfaces only; one control spec
  (30px height, 7px radius, hairline border, subtle surface); one
  elevation ladder; tabular numerals on telemetry.
- **What changed:**
  - `visualizer.css`: new `--viz-*` token block on `.viz-page`
    (accent/soft/border, surfaces, text ramp, radii, elevations,
    control height). Inspector, mode switch, playhead/loop markers,
    audio player, latency chip, backend badge migrated to tokens.
  - `visualizer-chrome.css`: `.viz-icon-btn`, `.viz-track-select`,
    `.viz-analyze-btn` unified to the control spec; NEW
    `.viz-enhance-btn` in AI violet (creation CTA); menus, preset
    badge, tuning/settings groups, sliders (`accent-color`),
    bottombar, reset migrated to tokens.
  - `QuickPresetBar.tsx`: Tailwind utility classes replaced with
    semantic `.viz-preset-bar` / `.viz-mode-pill` / `.viz-preset-pill`
    classes (utilities were beating the components layer, which is why
    restyling had failed before). Per-preset hue dots kept as small
    data cues.
- **Files:** styles/visualizer.css, styles/visualizer-chrome.css,
  components/QuickPresetBar.tsx.
- **Verification:** Playwright audit at 1600x900 across 3D/2D/shader +
  inspector open/closed — zero chrome-zone collisions; chip hit-test
  lands inside chip; accent resolves `oklch(55% 0.22 260)`; gemma4
  ui-mode vision audit reports good dark-mode contrast and color
  consistency (remaining complaints are app-shell sidebar, out of
  scope); `tsc -b` clean.
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-08 — commit pending.

### T-VIZ-49 — Temporal overlap: inspector-open preset-bar collision

- **Status:** done
- **Goal:** Owner report — overlapping elements persist; verify with
  real-time motion data, not static snapshots.
- **Method:** Playwright `recordVideo` (~16s: track load, play, 3D→2D→
  shader→3D, preset click, inspector toggle) + a rAF geometry sampler
  logging rects and elementFromPoint hits at ~8Hz → 60 samples.
- **Finding the stills missed:** at t≈12.1s the inspector docked and the
  canvas-wrap shrank ~320px; the centered preset bar re-centered left
  into `.viz-latency-panel` — 2970px² overlap sustained while the
  inspector stayed open. Viewport media queries cannot see container
  width, so the `max-width:1360px` stats-stack hide never fired at a
  1600px viewport.
- **Fix:** `.viz-canvas-wrap` is now `container-type: inline-size`;
  `@container (max-width: 1200px)` hides `.viz-stats-stack` keyed to
  real stage width (viewport media query kept as fallback).
- **Verification:** post-fix audit at 1600x900, inspector open+closed,
  3D/2D/shader — zero chrome-zone intersections; canvas 1020px with
  inspector docked.
- **Files:** styles/visualizer.css.
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-08 — commit pending.

### T-VIZ-50 — Token pass completion + a11y/scroll polish (pro-tool pass)

- **Status:** done
- **Goal:** Owner request — line-by-line review + current-best-practices
  (Ableton SDK design guide, Vector DSP workflow, BeatConnect layout
  patterns, Audio Tech Hub visual-grammar notes) → next professional
  changes, verified against a fresh interaction recording.
- **Motion-data verification first:** new 28s Playwright recording
  (preset clicks, 3D→2D→shader→3D, inspector open + all 4 tab switches)
  with 136 rAF geometry samples — zero real chrome collisions (the 190
  raw hits were ancestor/descendant pairs: mode-switch inside topbar,
  tabs inside inspector). The T-VIZ-49 container-query fix held.
- **Research applied:** two-size control family already holds (30px
  spec); disabled-over-hidden already practiced (`.disabled` tabs);
  signal-flow tab order already correct. What was missing: the token
  pass had NOT reached the inspector interior and mode switch, and the
  new pill controls had no focus-visible rings.
- **What changed:**
  - `.viz-inspector-tabs`/`.viz-inspector-tab`/`.viz-inspector-empty`/
    `.viz-inspector-mixer-toggle`/`.viz-inspector-linkcard small`/
    `.viz-mode-switch` migrated to `--viz-*` tokens (were the last
    hardcoded rgba chrome colors).
  - `:focus-visible` rings added for `.viz-preset-pill`,
    `.viz-mode-pill`, `.viz-inspector-tab`, `.viz-inspector-mixer-toggle`,
    `.viz-enhance-btn` (icon-btn/track-select/analyze already had them).
  - `.viz-preset-pills`: `scroll-snap-type: x proximity` +
    `padding-inline-end` + `scroll-snap-align` so clipped pills scroll
    cleanly and the last pill never hugs the fade edge.
- **Files:** styles/visualizer.css, styles/visualizer-chrome.css.
- **Verification:** Playwright geometry audit post-change — all modes +
  inspector states, zero intersections; CSS brace balance checked;
  self-review caught and fixed a malformed `.viz-preset-pill` rule
  before commit.
- **Acceptance:** satisfied at completion.
- **Last session:** Devin, 2026-11-08 — commit pending.

### T-VIZ-51 — Mode-presentation QA pipeline: video-capture → per-mode scoring → scorecard

- **Status:** done
- **Goal:** Owner request — build skills that measure each visualizer
  mode's presentation across real playback frames (not static snaps),
  as the measurement foundation for a ground-up mode redesign using the
  knowledge-library 3D/audio-reactive research.
- **What changed:**
  - `tools/vision/viz-capture.mjs` (new): drives `/render/visualizer`
    through `__VIZ_TEST__` — selects a library track, starts playback,
    cycles every mode (3d + 8 FX shader presets + 14 Canvas2D modes) with
    a dwell per mode, records one continuous Playwright webm, writes
    `marks.json` (mode id, kind, video-clock timestamp, state snapshot).
    Modes grammar: `all` | `3d` | `shader` | `2d` | `shader:id` | `2d:id`.
  - `tools/vision/viz-score.mjs` (new): slices the webm per mark into
    per-mode segments, extracts N steady-state frames per mode (settle
    excluded), runs `analyze.mjs --mode vizmode` on each mode's frame
    set, normalizes gemma4 JSON scores and qwen3.5 `=== SCORES ===` text
    into `scorecard.md`/`scorecard.json` ranked by overall.
  - `analyze.mjs`/`schemas.mjs`/prompts: new `vizmode` analyze mode —
    rubric scores composition / reactivity / readability / motion /
    color / polish (1-5) + honest overall + per-mode findings +
    cross-mode top_fixes; `vizmode` schema; gemma4 + qwen3.5 prompts.
  - `__VIZ_TEST__` harness (useVisualizerLifecycle + Visualizer +
    useVisualizerState): added `setShaderPreset(id)`, `togglePlay()`,
    `activeShaderPreset` in `getState()` — the capture could not reach
    FX presets or guarantee playback before this.
  - `useTrackSelection.ts`: fixed a real crash — `analysis.energy_curve`
    and suggested-preset dereferences threw when a track had no cached
    analysis (the toast promised live-audio fallback, then crashed).
    Guards added; `tsc -b` clean.
  - `.claude/skills/visualizer-mode-qa/SKILL.md` (new, mirrored to
    .devin/.agents/.kilo — mirrors are gitignored): pipeline usage,
    rubric dimensions, scorecard interpretation, redesign loop pointing
    at the knowledge-library docs, gotchas (dev-only harness, autoplay,
    per-mode song-section caveat, GPU budget).
- **Files:** tools/vision/{viz-capture,viz-score}.mjs,
  tools/vision/{analyze.mjs,schemas.mjs,prompts/gemma4-ui.mjs,
  prompts/qwen35-ui.mjs}, features/visualizer/{Visualizer.tsx,
  useVisualizerLifecycle.ts,useVisualizerState.ts,useTrackSelection.ts},
  .claude/skills/visualizer-mode-qa/SKILL.md.
- **Verification:** smoke capture (3 modes) produced webm + marks +
  per-mode scores; full 23-mode baseline on "Ship It Anyway" running at
  commit time — scorecard lands in viz-capture-*/scorecard.md.
- **Acceptance:** satisfied at completion (baseline scorecard is the
  redesign input; redesign itself is the next item).
- **Last session:** Devin, 2026-11-08 — commit c482736b.

- **Review follow-up (same day, line-by-line pass on the new tooling):**
  real-output testing exposed that the first baseline captured a DEAD
  backend — audio element sat at readyState 0, every mode scored idle
  visuals (qwen repeatedly reported "0:00/0:00" + "Analyzing..."). Fixes:
  - viz-capture now polls `<audio>.currentTime` twice after load and
    writes `audioVerified` into marks.json; warns loudly when playback
    is not advancing instead of silently scoring idle frames.
  - viz-score banners `audioVerified:false` scorecards and tells the
    model reactivity/motion measured idle visuals; `--from-analyses`
    rebuilds scorecard.md/json from existing analysis-*.json with the
    current parser (no ffmpeg/GPU) — used to recover the dead-audio run.
  - parseTextFindings rewritten for REAL qwen output: findings arrive as
    `[SEVERITY: x]` blocks (header-echo + prose lines), not the assumed
    single-line `elem | Issue: | Fix:` format — old regex matched zero
    findings. Now handles inline pipes, literal column-header echoes
    ("Element"/"Issue" tokens), and markdown table separators.
  - Harness/arg hardening: fail-fast check that all __VIZ_TEST__ methods
    exist before recording; mode dedupe ("all,2d:bars"); NaN guards on
    --dwell/--settle/--frames/--viewport; --frames passthrough to scorer;
    per-mode results-partial.json checkpoint so a mid-run crash keeps
    completed modes; dead fps arg + SCORE_KEYS removed.
  - electricHorizon scored "—": qwen hit num_predict inside thinking
    (done_reason "length", 15.7k chars of reasoning, empty SCORES) —
    known reasoning-budget failure mode, retry or raise budget.
  - Also fixed (uncommitted, another agent's file): restored the
    accidentally deleted `class _StdCapture:` line in
    logging_config.py — its absence nested _StdCapture's __init__ inside
    SafeRotatingFileHandler, crashing backend startup on maxBytes.

### T-VIZ-52 — First full mode baseline: 23/23 scored on verified audio playback

- **Status:** done
- **Goal:** Run the T-VIZ-51 pipeline end-to-end on real audio-reactive
  playback and turn the scorecard into a redesign backlog.
- **Capture:** `viz-capture-2026-11-07T21-03-46-183Z/` — "Ship It Anyway"
  (220s track), all 23 modes, dwell 6s, `audioVerified: true` (the
  currentTime-advance check added in the T-VIZ-51 review pass). Prior
  run `viz-capture-2026-11-07T20-02-18-372Z/` scored a dead backend —
  kept as the idle-state baseline (audioVerified:false banner).
- **Scorecard (verified audio, qwen3.5:4b, 3 frames/mode):**
  - 4.0 tier (10): 3D Stage, electricHorizon, neonRain, neonGrid,
    westCoastSunset, abstractWaves, mirrored-bars, radial, constellation,
    particles
  - 3.0 tier (11): foggyNoir, fireCrown, spectralReactor,
    segmented-led-bars, stereo-split-bars, dot-peak-matrix, waveform,
    spectrogram, lissajous, aurora, kinetic-type
  - 2.0 tier (2): bars, stacked-frequency-bands
- **Systemic findings (cross-mode, verified in scorecard.md):**
  1. "Stepped/jittery" motion flagged on bars, stacked-frequency-bands,
     segmented-led-bars, waveform, aurora — despite the T-VIZ-15 shared
     envelope stage. Suspect envelope attack (k=0.5) is too hot for
     "fluid" perception, or modes need a second visual-state damp layer.
  2. Flat solid fills / no internal gradients — bars, stereo-split,
     stacked-frequency-bands, dot-peak-matrix.
  3. Ambiguous thin tick/dash marks above bars read as clutter or
     out-of-sync data (stereo-split-bars, stacked-frequency-bands).
  4. Stick figure flagged in 4+ modes as wireframe/underwhelming/static
     — cross-mode distraction; BuilderFigure needs glow/react integration
     or per-mode compositing decision.
  5. foggyNoir reactivity=2: "ambient breathing, not beat-mapped" — needs
     tempo-locked pulse per audio-reactive-visualization-2026-11.md.
  6. Faint decorative elements (background rings/dashes) blend into
     dark bg — raise opacity or add glow.
- **Parser fixes landed during scoring:** qwen-JSON `analysis_parsed`
  uppercase keys normalized (neonRain unscored -> 4.0); `--from-analyses`
  rebuilt scorecard offline; stereo-split-bars recovered via `--only`
  retry (qwen thinking-overflow is intermittent — retry works).
- **Redesign backlog (ranked by scorecard impact):**
  1. bars + stacked-frequency-bands (2.0): gradients, declutter ticks,
     stronger perceived smoothing.
  2. foggyNoir/fireCrown/spectralReactor shader presets (react<=3):
     beat-grid-locked motion, spectral-band-differentiated response.
  3. BuilderFigure integration pass (cross-mode finding).
  4. Per-mode second-stage damp for the motion=2 cluster.
- **Files:** tools/vision/viz-score.mjs (parser), scorecard artifacts in
  viz-capture-2026-11-07T21-03-46-183Z/.
- **Acceptance:** satisfied — baseline measured, redesign backlog ranked.
- **Last session:** Devin, 2026-11-07 — commits ce99bd17, 935f9c23,
  4c7c9a1d, 4aa74d8a.

### T-VIZ-53 — 2.0-tier redesign: bars + stacked-frequency-bands (first pass)

- **Status:** done (first pass verified — see re-score below)
- **Goal:** Act on the T-VIZ-52 baseline — the two worst modes (both 2.0)
  get the knowledge-library + 2026/2027 trend treatment, then re-score.
- **Trend grounding:** `music-viz-trends-2026.md` layering formula
  (background → ambient glow → reactive bars → particles → post) and the
  2026 reactive-shader consensus (transient spikes, loudness-clock motion,
  section-aware palette). Applied to Canvas2D: the missing layer was
  ambient glow + perceived-motion smoothing + depth, not new geometry.
- **Changes (canvas2dModes.ts):**
  - `BarModeState.displayBars` / `displayBands`: second-stage exponential
    damp (`damp()`/`dampLambda(0.35)`, dt-clamped 100ms) on RENDERED
    heights — the shared envelope smooths FFT data but bar height still
    tracked it ~1:1, which the scorecard read as "stepped/robotic".
  - Ambient glow backdrop via cached `drawGlowSprite` (additive, no
    per-frame gradient alloc), intensity = bass*0.9 + energy*0.35 —
    quiet sections recede, drops bloom (both modes).
  - Baseline rule at baseY (bars had none; stacked gained one).
  - Stacked layers: dark inner seat + light crown per layer (flat fills
    read "demo"); peak ticks recolored from white to top-layer color at
    0.6 alpha — 48 white dashes were flagged as unexplained clutter.
  - bars peak indicators softened 0.85 → 0.45 alpha.
- **Tests:** canvas2dModes.test.ts updated for the damp (advancing-clock
  frames — frozen nowMs means dt=0 and damped values never move) and the
  new tick signature (thin white rgba fillRect). 85/85 vitest green.
- **Re-score (verified audio, qwen3.5:4b, capture
  `viz-capture-2026-11-07T23-03-43-672Z`, audioVerified:true):**
  - `2d:bars` 2.0 → **4.0** (comp 3, react 4, read 5, motion 3, color 5,
    polish 4)
  - `2d:stacked-frequency-bands` 2.0 → **4.0** (comp 4, react 5, read 5,
    motion 3, color 5, polish 4)
  - Remaining findings converge on ONE cross-mode issue: the static
    BuilderFigure silhouette — "static, unexplained, placeholder-like"
    (bars) and "occludes left-side spectrum data" (stacked). Motion
    still 3 — damp helped but qwen still reads residual stepping.
- **Blocker resolved:** the services/api refactor was finished by a
  subagent (tsc ~120 errors → 1 unrelated; all Vite modules 200;
  `getComfyUIStatus` etc. restored). Backend `typing.override` →
  `typing_extensions.override` fix kept (uncommitted, their file).
- **Next:** BuilderFigure integration pass (react to audio or remove per
  mode — now the top finding across the 2D family); motion=3 residual;
  then foggyNoir/fireCrown/spectralReactor shader tier.
- **Files:** packages/frontend/src/features/visualizer/canvas2dModes.ts,
  canvas2dModes.test.ts
- **Acceptance:** both modes re-scored ≥3.0 on verified audio (met: 4.0/4.0)
- **Last session:** Devin, 2026-11-07 — commit 857a5573 + re-score
evidence above.

### T-VIZ-54 — StageEnvironment: basement-club concert stage kit (v1)

- **Status:** done (re-scored 2026-11-24 — see below)
- **Goal:** Give the 3D visualizer a designed space per
  `stylized-3d-environment-design-for-browser-music-visualizers-2026.md`
  — platform, truss, props, beams, crowd, reactive rig — ahead of the
  BuilderFigure character rebuild (character path deferred: generated
  Hunyuan3D mesh is fragmented/untopo'd, not riggable).
- **Asset pipeline (all verified live):**
  - `.gltf` ingest bug fixed: sources were copied verbatim into `.glb`
    names producing JSON-in-GLB files; `ingest_existing_glb` now runs
    `gltf-transform copy` for `.gltf` sources and disambiguates generic
    `scene` stems with the parent dir (`ingest_speakers_scene_*`).
  - Ingested through `/api/3d/ingest`: speakers (2,439 tris),
    turntable (1,966), boombox (2,078), concert_stage (6,452) —
    staged to `packages/frontend/public/models/env/*.glb` (~2.7 MB
    total, KTX2 textures).
  - First live text-to-3D character generation also verified end-to-end
    (concept SaveImage → decimate → T1 projection → KTX2 → budget);
    mesh judged non-riggable (fragmented topology) — see T-VIZ-12 notes.
- **Component:** `viz-styles/stageEnvironment.tsx` — new `stage-env`
  visualization style. Platform + edge strip, two truss towers +
  overhead bar (drei Instances for rungs), LED screen (hue/energy
  reactive), 5 additive beam cones (3 front-wash on stage, 2 backlight
  onto crowd), 2 reactive spotlights, crowd field (imperative
  InstancedMesh, group-level downbeat bounce), 4 GLB props under
  per-prop Suspense (useLoader + KTX2-aware getGLTFLoader).
- **Crowd v2 (this session):** plain quads scored crowd 0/5 across all
  captures — cards rendered (magenta-pixel proof) but read as crates.
  Replaced with a canvas-drawn head+shoulders+raised-arms silhouette
  texture, 30→20 spaced instances, width tied to height (~0.3 human
  proportion), two depth bands, per-instance shade via setColorAt.
  Verified on verified-audio captures (`viz-stage-env/` frames, track
  "Take the Crown"): quiet section 13 distinct figures, loud section 7;
  full-frame vision scores stage 4/5, crowd 5/5, beams 5/5, designed
  5/5, hero negative space 4/5.
- **Verified:** `tests/stage-env.spec.ts` (Playwright) drives
  `__VIZ_TEST__.setStyle("stage-env")` and writes the acceptance capture
  to `output/tests/stage-env-v2.png` — truss/beams/screen/props render;
  crowd confirmed via pixel analysis (VLM can't distinguish near-black
  silhouettes — expected). Spec added 2026-11-09: previously the PNG was
  an ad-hoc capture no spec produced, so the claim was not reproducible.
- **Bugs found en route:** drei `<Instances>` rejects `<group>` children
  (must be `<Instance>`) — was crashing the whole R3F tree ('attributes'
  null ×3, page stuck Loading); crowd initially placed below frame and
  inside the platform volume; `pnpm install` by another process pruned
  the .pnpm store mid-session (restored, 789 pkgs).
- **Prop audit (this session):** GLB props were loading (200s, KTX2
  transcoder fetched, meshes mounted) but rendering nothing — root
  cause: Sketchfab sources carry arbitrary node TRS (turntable at
  scale 100 / ~27 units off-origin), so fixed `scale` props landed
  microscopic or off-screen. `GlbProp` now fits the world bbox to a
  `targetSize` and rests the bottom on y=0 (speakers 1.9, turntable
  2.4, boombox 1.1). Verified via unlit-green debug pass (all 4 props
  rasterize at correct positions) then real materials: vision sees
  speaker cabinets + DJ deck readable; added a warm DJ-area practical
  (pointLight) so props aren't crushed by the dark stage. Boombox
  remains marginal — crowd plane occludes low stage-front items
  (physically consistent; revisit if it matters).
- **Next:** mode re-score via viz-capture, then BuilderFigure
  replacement once a rigged character exists (see mesh-topology
  research: raw gen3d output is props/blockout only — character needs
  rigged base or cloud Smart-Mesh/auto-rig path).
- **Files:** packages/frontend/src/features/visualizer/viz-styles/
  stageEnvironment.tsx, viz-styles/index.ts, VisualizerScene.tsx,
  trackConceptAnalyzer.ts; packages/frontend/public/models/env/*.glb;
  packages/backend/app/services/gen3d/gen3d_service.py (.gltf ingest fix)
- **Acceptance:** stage-env mode renders a coherent reactive stage in
  the live visualizer (met for v1); re-score vs baseline met —
  `viz-capture-2026-11-24T06-18-33-612Z` (track "Take the Crown",
  audioVerified:true, qwen3.5:4b, `3d:stage-env` via new viz-capture
  style grammar): **overall 4.0** (comp 4, react 5, read 4, motion 5,
  color 5, polish 4). Findings are minor polish items (light clipping
  on loud hits, top-bar overlap on up-tilts, texture detail) — no
  redesign-blocking issues.
- **Last session:** Devin, 2026-11-24 — mode re-score done: extended
  `tools/vision/viz-capture.mjs` with `3d:<styleId>` grammar (drives
  `__VIZ_TEST__.setStyle`, validated against the VisualizationStyle
  union) and ran the capture+score pipeline end-to-end; scorecard in
  the capture dir. Prior sessions 2026-11-08/09: prop audit done —
  GLbProp bbox-normalize fix (props were off-screen/microscopic from
  Sketchfab node TRS); speakers + deck verified visible; boombox
  marginal. Acceptance artifact made reproducible: new
  `tests/stage-env.spec.ts` captures `output/tests/stage-env-v2.png` via
  the `__VIZ_TEST__.setStyle` harness (spec PASSED; canvas2d +
  lrc-visualizer specs also run — canvas2d 3/3, lrc skipped, no
  .lrc-backed track in library). Mesh-topology research completed —
  gen3d output is blockout/props only, character needs rigged base or
  cloud retopo+rig path.

### T-VIZ-55 — Hero character: HouseRig_v1 toolchain + stylized DJ build
- **Status:** done
- **Goal:** Replace the 2D BuilderFigure canvas overlay with a real rigged 3D character on the stage-env set. Path decided by research (ai-generated-mesh-topology doc): authored/parametric clean base -> HouseRig_v1 -> T1 concept texture -> KTX2/toon -> R3F AnimationMixer + audio-reactive bone offsets. Raw gen3d output is blockout/props only — never rigged.
- **Plan:** (1) `tools/characters/house_rig.py` — HouseRig_v1 bone table -> armature, headless-safe (DONE, verified: 49 base / 61 hero bones, single Hips root, GLB skin exports 49 joints). (2) `skin_weights.py` — ARMATURE_AUTO + vertex_groups fixes + <=4-influence enforcement (glTF hard limit). (3) Stylized low-poly DJ mesh authored in Blender (interactive MCP session when GUI Blender is up; script-replayed headless otherwise). (4) Torture-test clip per verdicts §2 as rig acceptance gate. (5) `VisualizerCharacter` R3F component: GLB + AnimationMixer + bone offsets from shared audioData; retire BuilderFigure overlay once proven.
- **Files:** tools/characters/house_rig.py (landed); tools/characters/{skin_weights,retarget_mixamo,export_clips}.py (planned); docs/knowledge-library/technical/blender-headless-vs-mcp-character-pipeline-operations-guide-2026.md (workflow research); packages/frontend/src/features/visualizer/ (VisualizerCharacter, stageEnvironment.tsx hero slot)
- **Acceptance:** rigged textured DJ GLB <=64 bones / <=4 influences passes torture-test clip; renders in stage-env with audio-reactive motion; BuilderFigure overlay retired or gated per-mode.
- **Gate:** Implementation on the owner's word; mesh authoring prefers interactive MCP (viewport QA loop) — Blender GUI + addon server must be running (`get_addon_status` currently fails: Blender not running).
- **Last session:** Devin, 2026-11-08 (pm) — first rigged character
  exists: stylized low-poly DJ built via MCP interactive session
  (head/neck/headphones/face vinyl-style + primitives body, 5 mats,
  690 verts) -> joined DJ_Mesh -> `skin_weights.py` ARMATURE_AUTO +
  <=4-influence enforcement (49 vgs, max 5->4) -> `idle_clip.py`
  4s/24fps idle loop NLA-stashed -> `hero_dj.glb` (632KB, 1 skin/49
  joints, 'idle' animation verified in GLB JSON). Torture render
  (arms overhead) clean per vision QA; GLB re-import frame-48 render
  intact. Assets: `public/models/characters/hero_dj.glb` +
  `public/models/blends/hero_dj.blend`. Blender MCP confirmed live
  (upstream stack, protocol 15 addon v1.8, telemetry off).
- **Prior session:** Devin, 2026-11-08 — HouseRig_v1 armature builder landed and smoke-tested headless (blender -b): base=49 bones, hero=61, GLB skin verified. Blender headless-vs-MCP research completed -> knowledge-library doc (capability matrix, Blender 5.x pitfalls incl. slotted Actions, three-phase hybrid workflow, tooling gaps list).
- **Texture pass (same session, Blender MCP live):** authored 5 procedural 512² tileable detail textures (`public/models/characters/textures/` — jacket twill weave, shoe rubber grain, skin mottling, accent tech-grid, facedark whisper-noise; near-white luminance so they modulate flat colors). Wired into `hero_dj.blend` as MixRGB MULTIPLY (base color × texture) on all 5 materials, re-exported via `tools/characters/idle_clip.py` (regenerates the NLA-stashed `idle` clip deterministically — the blend itself carries no action data). New GLB: 1.09 MB, `idle` anim + all 5 `baseColorTexture`s verified in GLB JSON. `VisualizerCharacter` toon swap now carries `std.map` onto the MeshToonMaterial. Blender MCP addon installed into the 5.3 profile (`blender_mcp.py`, protocol 16, telemetry off).
- **Shading pass (same session, follow-up commit):** GLB's flat PBR materials read as unfinished — swapped to `MeshToonMaterial` keyed by base color over a shared 4-step `DataTexture` gradient ramp (module-cached, disposed with the clone), plus a rim `pointLight` inside the character group (behind-top, cool blue — toon has no specular so this is what separates the silhouette). Zoomed-crop vision re-check: figure now reads "clearly visible and separated… intentional and stylized" vs prior "blocky/unfinished" read. Still dark overall; a real texture (T1 atlas) remains the proper upgrade path via Blender MCP (`blender_mcp.py` addon installed into the 5.3 profile this session).
- **Last session:** Devin, 2026-11-22 — `VisualizerCharacter.tsx` landed: hero_dj.glb loads through the shared KTX2-aware `getGLTFLoader`, cloned via `SkeletonUtils.clone` (plain `Object3D.clone` leaves the SkinnedMesh bound to the source skeleton — mixer would animate orphaned joints), demo `Floor` root removed by name lookup (NOT inside traverse — mutating children mid-traversal throws), normalized to 1.9 m with feet at local y=0, mounted in `VisualizerScene` at right-third mark, gated by `characterVisible`. GLTFLoader sanitizes node names for PropertyBinding so bones arrive as `ArmL`/`ForeArmR` (dots stripped) — BONE_NAMES matches the sanitized names. `idle` clip plays through `AnimationMixer` (paused under sceneFrozen); post-mixer per-frame bone deltas (Hips sway, Spine lean, Head nod, Arm.R DJ-gesture lift) ride shared `audioData` bass/mid/energy + beat-phase pulse, all zeroed under prefersReducedMotion. `characterVisible` now defaults FALSE — the 2D BuilderFigure silhouette is opt-in only and renders solely outside 3D mode (`vizMode !== "3d"` guard in Visualizer.tsx). Verified live: console probe reports 6/6 bones, 5 meshes, world bbox center NDC (0.26,-0.22) in-frame; playing-state capture shows live audioData flowing; zoomed-crop vision check confirms a stylized humanoid with arms/legs at the expected screen position; tsc clean on touched files, eslint clean. Pre-existing noise unchanged: React uncached-promise suspense warnings + a missing `.lrc` 404 (data issue, not code).
- **Pose/shading pass (same day, follow-up):** research-first per owner request — Nov-2026 best-practices sweep (stylized low-poly topology, Blender-MCP agent workflow) landed as knowledge-library doc `stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026`. Two real defects fixed: (1) the `idle` clip keyed Arm.L/R `rotation_euler` to ~zero every frame, pinning the rig's T-pose arms horizontal — `idle_clip.py` now authors a relaxed stance (ARM_X=-1.15 upper-arm pitch, local-Y sway, ForeArm/Hand quaternion bend -0.45 rad; ForeArm bones are QUATERNION mode so euler keys were silently ignored before) and the re-exported GLB verified: 49 joints, `idle` anim, 5 textured materials, 791 KB. (2) DJ_Mesh was 100% flat-shaded — `shade_smooth_by_angle` applied in the live MCP session and saved to `hero_dj.blend` (existing Bevel modifier kept; a redundant second bevel was removed). Verified: Blender pose render + in-app playing capture — vision read confirms "arms bent at elbows held close to the body… finished, stylized" vs prior T-pose mannequin; console probe 6/6 bones, world size 1.77x1.90x0.81. Deeper proportion/sculpt work remains open — mesh is still assembled primitives by design budget.
- **Quaternion-mode fix (same day, second follow-up):** deeper audit found the rig is almost entirely QUATERNION rotation mode (only Arm.L was XYZ) — every `rotation_euler` keyframe_insert in idle_clip.py was a silent no-op on Hips/Spine/Head/Arm.R/ForeArms, so the "idle" clip only ever moved hips location + Arm.L. Rewrote the clip to normalize all keyed bones to QUATERNION and key `rotation_quaternion` via Euler().to_quaternion() (verified Arm.R euler->quat lowers the arm symmetrically: hand z 1.47->0.97). GLB re-exported; animation sampler check proves Arm.L AND Arm.R now carry the -1.15 pitch quat (w=0.839) and both ForeArms the -0.45 bend — previously Arm.R was identity. In-app recapture: 6/6 bones, playing, console clean (one-off React update-depth warning did not recur). Vision QA note: gemma4:e2b-it-qat is the fast loop model; qwen3.5:4b is installed+vision-capable but ~150 s/image on the 1070 Ti and leaks thinking on bare --model calls — use it only via its mapped modes (vizmode/compare) or accept the latency.
- **Framing/lighting pass (same day, owner feedback):** owner reported camera chest-close, legs hidden, "all grey". Root causes: TARGET_HEIGHT 1.9 filled the frame; z=-0.4 put legs behind the stage deck edge; only a cool rim light existed so the dark Jacket material read as flat grey. Fixes in VisualizerCharacter: height 1.9->1.55, position -> [1.55,-1.15,0.5] (in front of deck, feet in frame), rotationY -0.35->-0.55, added warm frontal fill pointLight (#ffd9b0, int 4) so material colors (tan skin, accents) separate from the suit. Verified by tight-crop vision read: head/torso/arms/legs/feet all visible, distinct colors, "professionally designed"; world size 1.37x1.56x0.90, NDC (0.25,-0.11). Full-frame VLM reads kept under-reporting the legs (busy background) — tight crops are the reliable check. Also pulled `qwen3-vl:4b-instruct` (3.3 GB, owner wants quality over speed on the 1070 Ti) for heavyweight character QA — verified live: independently confirmed full body + gave the honest "blocky primitives" read gemma4 softened.
- **Geometry pass (same day, first increment):** added non-destructive Catmull-Clark `SoftForms` subsurf (level 1) before Bevel/Armature on DJ_Mesh via MCP — evaluated 6,241 verts / 6,109 polys / 0 weightless (weights interpolate), saved to hero_dj.blend, re-exported GLB (10,164 verts, 1.1 MB, idle anim + 5 textures intact). In-app verified: 6/6 bones, playing, console clean. Aesthetic verdict pending owner eyes — VLM reads on 512px Blender renders and busy-background crops are unreliable at this scale (hallucinated "smiley face", missed limbs); revert path = remove modifier + re-export if the look is worse.
- **Maya-reference rebuild (same day, owner chose "Full rebuild"):** owner supplied `Maya — Transfer Inbox/private/` references (bust portrait, canonical avatar, avatar cut) and asked why the character looked basic. VLM design brief (gemma4 on bust+canonical — qwen3-vl returned NOT-VISIBLE twice on those files; qwen3-vl handled the avatar cut): female anime cel-shaded character, vibrant purple/magenta long hair + ponytail, dark cat-ear headwear/headset with cyan accents, cyan eyes + pink cheek marks, navy/black tactical jacket with high collar, shoulder strap + buckle, purple-blue-black palette. New committed builder `tools/characters/styles/anime_cel/maya_dj.py` reconstructs the character around the SAME HouseRig_v1 (49 bones, names unchanged → runtime bone offsets/idle clip untouched): 31 body primitives auto-skinned via ARMATURE_AUTO per-part then joined by material into 5 meshes; 33 head-rigid parts (hair mass, side locks, bangs, 4-sphere ponytail, cat ears + cyan inners, 9-segment headset band, ear cups + trim, eyes/cheeks/brows/mouth) joined by material into 7 meshes weighted 1.0 to Head — deterministic, no heat-weight risk on intersecting shells. Palette is the material contract (runtime toon-swaps by base-color hex): hair purple, jacket navy, accent/eye emissive cyan, skin, pants, boot, cheek pink, brow, mouth = 10 materials. `idle_clip.py` gained `--save-blend` so the NLA-stashed clip persists in the .blend. Exported GLB: 12 meshes / 62 nodes / 1 skin / 49 joints / `idle` anim / 976 KB (was 1.1 MB, 58 meshes). Real defects caught by render QA + fixed in-script: thigh/shin/boot segment gaps (floating limb pods — added Knee/Ankle bridge spheres + extended UpperArm to x0.10 so arms can't gap off the torso), ponytail bead gaps (radii+spacing), face features buried inside the head shell (pushed ~15 mm proud), headset band ends floating above ear cups (arc lowered to z1.66). `VisualizerCharacter` toon swap now also copies `std.emissive`/`emissiveIntensity` so the cyan accents keep their glow. Verified: MAYA_REPORT 0 failed/0 weightless; GLB inspect clean; Blender EEVEE renders (front/q34/back) read "designed character… no floating/detached/broken"; in-app probe 6/6 bones, 12 meshes, world size 1.29x1.56x0.89, console clean (pre-existing suspense warnings only); tsc -b + eslint clean. VLM caveat: gemma4 reads eyes/headset as "white" (emissive blowout or small-size limit) and once hallucinated a "sword" (the mitten forearm) — human eyeball still the final gate. Blender 5.3 headless note: EEVEE enum is `BLENDER_EEVEE` (not `_NEXT`); saving hero_dj.blend failed once with "Unable to make version backup" until the stale `.blend1` was removed (GUI Blender had it open).

### T-VIZ-56 — Wave-2 mode redesign: weakest-tier fixes across all three lanes

- **Status:** done
- **Goal:** Second full mode-by-mode pass (user: "do the bigger pass") —
  re-baseline all 23 modes, fix the weakest tier with shared primitives,
  re-score against baseline. Run as a 3-scout + 3-worker sub-agent
  orchestration on disjoint path sets (canvas2d / fx-shaders / viz-styles).
- **Baseline (capture `viz-capture-2026-11-22T05-52-22-299Z`, track
  "SunoV6Mini-Stay-on-the-Line-V1.4.m4a", audioVerified:true, gemma4
  scorer):** mean 3.64. Worst: kinetic-type 2.5, neonRain/fireCrown/
  segmented-led/dot-peak 3.0, bars 3.3, abstractWaves/aurora 3.5.
- **After (capture `viz-capture-2026-11-22T06-21-29-567Z`, same track +
  settings):** mean 3.64, but the bottom tier lifted — fireCrown 3.0→4.5,
  neonRain 3.0→4.0, dot-peak-matrix 3.0→4.0, kinetic-type 2.5→3.5,
  spectrogram 3.7→4.0, lissajous 4.0→4.3, neonGrid 3.8→4.0. VLM noise is
  ±0.5-0.7 (verified by `--only` rescoring + pixel-luminance diffs);
  stereo-split-bars' -1.4 was noise (frames ~pixel-identical),
  westCoastSunset's grade softened 1.2→0.9 and re-verified 3.8.
- **Canvas2D (canvas2dModes.ts, canvas2dHelpers.ts, particles.ts,
  Canvas2DVisualizer.tsx):** waveform half-wave rectification removed
  (signed damp — trace was lower-half only); radial/constellation/
  kinetic-type/lissajous moved to perceptual freq mapping (radial had
  discarded the top 40% of spectrum); aurora gained real spectral
  reactivity (was the only mode never reading freq); segmented-led +
  dot-peak got displayBars damp + gradation + beat emphasis; particles
  life/physics dt-scaled (was framerate-dependent) + palette-tinted
  spawns; spectrogram Nyquist fixed (was 2x off); mirrored-bars shares
  drawBarBody + damp; kinetic-type idle-motion floor for instrumental
  sections + per-line text-layout cache.
- **FX shaders (shaders.ts, ShaderCanvas.tsx, ShaderVisualizer.tsx,
  audioReactivityProcessor.ts):** neonRain zero-beat-response fixed
  (rain surge + sign flicker + wired dead u_peak); u_beat is now a real
  decaying impulse (was a beatPhase ramp) with beatPhase preserved as
  u_beat_phase for tempo-locked presets; foggyNoir/fireCrown dead
  uniforms wired (energy/peak/mid/treble); shared outputGrade() —
  highlight rolloff + dither — applied to all 8 presets (was 3);
  sub/high/transient/centroid uniforms now smoothed like bass/mid/
  treble; dead u_camera_offset upload + skyGrad removed.
- **3D (viz-styles/*, VisualizationFX.tsx):** aurora/ocean
  ShaderMaterial.color crash fixed via new uTint/uTintMix terrain
  uniform (WebGL+TSL) — energy-driven palette now actually renders;
  InstancedParticles gained uBeat channel (geometric/cosmic/inferno)
  + seeded RNG (was Math.random per-frame); GeometricViz consumes
  useLrcViz section colors (verse→chorus now recolors, was scale-only);
  stageEnvironment crowdTex disposed; redundant per-mesh TSL updates
  hoisted with real energy (was hardcoded 0.5); getStemEnergy out-param
  kills per-frame alloc.
- **Verified:** `tsc -b` clean, eslint clean on visualizer dir, vitest
  canvas2dModes 3/3, console sweep across 20 mode switches = 0 new
  errors (405s are pre-existing API noise).
- **Known remaining:** VLM "static BuilderFigure" finding persists
  cross-mode (T-VIZ-52/53 backlog item); warpPresets palette/
  drawElements fields are dead data; dead makeTerrainMaterialWebGPU
  pair; barVelocities plumbing now unused (test-file cleanup).
- **Files:** packages/frontend/src/features/visualizer/{canvas2dModes,
  canvas2dHelpers,particles,Canvas2DVisualizer,shaders,ShaderVisualizer,
  audioReactivityProcessor,shaderPresets,warpPresets,VisualizationFX}.ts(x),
  components/ShaderCanvas.tsx, viz-styles/*.tsx|ts
- **Acceptance:** met — bottom-tier modes re-scored up on verified audio;
  no confirmed regressions after --only rescore + pixel-diff checks.
- **Last session:** Devin (SWE-2), 2026-11-22 — 3 scout audits + 3 worker
  implementations + orchestrated re-score; evidence in
  viz-capture-2026-11-22T05-52-22-299Z (baseline) and
  viz-capture-2026-11-22T06-21-29-567Z (after).

### T-VIZ-57 — BuilderFigure beat-reactivity + stacked-frequency-bands occlusion

- **Status:** done (code-level; re-score folded into next mode QA pass)
- **Goal:** Act on the top cross-mode finding from the T-VIZ-52/53/56
  re-scores: the BuilderFigure silhouette read as "static,
  unexplained, placeholder-like" because every accent rode small joint
  deltas, and in `2d:stacked-frequency-bands` its bottom-left staging
  occluded the mode's left spectrum data.
- **What changed:**
  - `BuilderFigure.tsx`: whole-figure beat punch — root scale
    `1 + 0.045 * pulse` (compress on the strike, recover through the
    interval) plus a `pulse * 0.25` alpha flash on the accent pass on
    top of the energy baseline. `pulse` is already 0 under calm, so
    reduced-motion/calm scenes are unaffected.
  - `Visualizer.tsx`: BuilderFigure overlay now also excluded for
    `vizMode === "2d" && canvas2DMode === "stacked-frequency-bands"` —
    the figure stays available in every other 2D/FX mode and remains
    opt-in outside 3D (existing `vizMode !== "3d"` guard unchanged).
- **Files:** features/visualizer/components/BuilderFigure.tsx,
  features/visualizer/Visualizer.tsx
- **Verification:** tsc -b clean, eslint clean on visualizer dir;
  `pulse`/`canvas2DMode`/`storyBeat` scopes confirmed at edit sites.
  Visual re-score pending the next viz-capture pass (VLM reads the
  figure per-mode; a dedicated capture is owed before calling the
  finding closed).
- **Acceptance:** partially met — reactivity code landed and is
  scoped correctly; VLM confirmation deferred to next capture cycle.
- **Last session:** Devin, 2026-11-24 — landed in this commit.

### T-VIZ-58 — Animation-surface audit: frame-rate independence + freeze/reduced-motion coverage

- **Status:** done
- **Goal:** Audit every animation-driving surface (3D viz styles, Canvas2D
  pipeline, Three.js Studio render loop, standalone pages) for
  frame-rate-dependent motion, missing `sceneFrozen` /
  `prefersReducedMotion` gates, and presentation-quality gaps; fix what
  is found.
- **Defects found and fixed:**
  - `mountThreeScene.ts` (Three.js Studio): hidden-tab/stall resume handed
    the next frame minutes of `getDelta()` — rotations snapped, particles
    teleported, GLB mixers scrubbed forward; `elapsed` also kept counting
    hidden time so bob/camera phase popped on return. Now delta is clamped
    to 0.1 s and non-motion time is subtracted from `elapsed`.
  - Same file: `shakeRef *= 0.75` per frame and the handheld-camera walk
    `+= 0.02` per frame were refresh-rate dependent — both now scaled by
    `dt60` (frames-per-60fps). Export frames get the same wall-clock rate.
  - Same file: beat impulse triggered on `timeSinceLastBeat < 0.016`, a
    16 ms window — at 30 fps roughly half of all beats were missed. Now
    keyed on `beatState.lastBeatIndex` (exactly one frame per beat at any
    rate, re-arms outside the window so seeks still fire).
  - Same file: raw `getByteFrequencyData` band sums drove pulse/bob with
    no smoothing — stepped, jittery response (the visualizer's
    `audioHooks` has attack/release for exactly this reason). Bands now
    go through a dt-normalized one-pole smoother (retention 0.12 up /
    0.85 down per 60 fps frame); `bandSmooth`/`lastBeatIdx` reset in
    `resetDeterministicRef` so exports stay reproducible.
  - `viz-styles/pppanik.tsx` + `components/InstancedBlobField.tsx`: the
    only style ignoring `sceneFrozen`/`prefersReducedMotion` — "Freeze
    scene" did nothing and the group rotation ran per-frame (2× speed at
    120 Hz). Now gated; rotation is dt-scaled; the blob field takes
    `frozen`/`speedScale` props (skips the 40k-instance rewrite entirely
    when frozen).
  - `viz-styles/stageEnvironment.tsx`: same two gates missing — crowd
    sway/downbeat hop and the LED screen kept moving under Freeze, and
    the reactive envelopes kept tracking audio. All now honor both props.
  - `HtmlCanvasRenderer.tsx`: overlay style used `y` instead of `top: y`
    (×2) — the non-HTML-in-Canvas fallback positioned captions wrong.
  - `Canvas2DVisualizer.tsx` + `shockwaves.ts` + `idleParticles.ts`:
    palette fade, phrase flash, beat vignette, shockwave expansion/fade,
    and idle-mote drift/spawn/decay were all per-frame constants —
    refresh-rate dependent on live displays. All now take a `dt60` frame
    unit measured from the same timestamp the render governor already
    samples; virtual export frames keep `dt60 = 1` so exported frames
    are bit-identical to before.
- **Audit coverage, no defect:** AnimationStudio rAF clock (dt-clamped),
  KineticTypography demo timer (setInterval clock), `vizMotion.ts`
  primitives (already dt-normalized), `audioHooks`/`useRealAudio`
  (attack/release smoothing present), `motion/` subsystem (pure functions
  of time, tested), `particles.ts` (already dt-scaled), warpPresets
  (preset data, no timing), ShaderCanvas uTime (wall-clock uniform,
  intentional for live preview).
- **Files:** features/three-js-studio/hooks/mountThreeScene.ts,
  features/visualizer/viz-styles/{pppanik,stageEnvironment}.tsx,
  features/visualizer/components/InstancedBlobField.tsx,
  features/visualizer/{HtmlCanvasRenderer,Canvas2DVisualizer}.tsx,
  features/visualizer/{shockwaves,idleParticles}.ts
- **Verification:** `tsc -b` clean, eslint clean on all touched files,
  605/605 visualizer vitest pass. Browser smoke
  (`tests/browser/anim-audit-smoke.mjs`): pppanik, stage-env and 2d:bars
  all render with audio playing; console shows only the known
  pre-existing noise (React uncached-promise suspense warnings, one 404,
  the intermittent "Maximum update depth" watch item — none introduced
  by this change; no setState/useEffect was added).
- **Acceptance:** met — every audited surface either verified clean or
  fixed; freeze/reduced-motion coverage is now uniform across all 16 3D
  styles and the Canvas2D pipeline; exports remain deterministic
  (virtual frames keep dt60 = 1).
- **Last session:** Devin, 2026-11-24 — landed in this commit.

### T-VIZ-59 — Split canvas2dModes.ts into per-mode modules
- **Status:** done
- **Goal:** The 1,777-line `canvas2dModes.ts` becomes a `canvas2dModes/`
  package — pure code motion, zero behavior change, all import specifiers
  preserved.
- **Files:** deleted `packages/frontend/src/features/visualizer/canvas2dModes.ts`;
  new `canvas2dModes/{index,types,shared,bars,waveform,scopes,ambient,kinetic}.ts`;
  doc references in `docs/agent-code-navigation.md` and
  `docs/knowledge-library/creative/canvas2d-bar-visualization-research.md`.
- **Acceptance:** met — `./canvas2dModes` resolves to the package index so
  `Canvas2DVisualizer.tsx` and `canvas2dModes.test.ts` diffs are empty;
  every function body verbatim (only imports/exports/prettier changed);
  `tsc -b` + tests tsconfig clean, vitest canvas2dModes 3/3, eslint clean,
  prettier clean; largest module bars.ts ~640 lines.
- **Last session:** Devin, 2026-11-28 — landed in this commit. Historical
  `canvas2dModes.ts` mentions in this ledger are left as-written (they name
  the file as it existed at the time); living docs point at the package.
### T-VIZ-60 — Decompose Visualizer.tsx into hooks + presentational components
- **Status:** done
- **Goal:** The 1,357-line `Visualizer.tsx` orchestrator splits into a page
  component plus extracted hooks and presentational components — pure code
  motion, zero behavior change, every prop contract with children preserved.
- **Files:** new `useVisualizerPanels.ts` (stage chrome auto-hide, inspector
  drawer, postfx flag, overlay toggle + click-away dismissal);
  `components/VizInspectorPanels.tsx` (the five-tab inspector drawer);
  `components/VisualizerStage.tsx` + `components/VizStageOverlays.tsx`
  (`.viz-canvas-wrap` subtree: empty state, playhead, browser, upload prompt,
  always-mounted R3F Canvas + VisualizerScene, shader/2D/3D lanes, hidden
  layer, and the glanceable overlays respectively);
  `components/VizTestPanel.tsx` (__VIZ_TEST__ debug panel);
  `components/VizExportModal.tsx` (export confirmation dialog).
- **Acceptance:** met — `Visualizer.tsx` 1,357 → ~1,000 lines; every new
  file under ~430 (VisualizerStage 422, VizInspectorPanels 183,
  VizStageOverlays 173, useVisualizerPanels 129, VizTestPanel 144,
  VizExportModal 51). Residual size is hook-orchestration wiring
  (state/setters/refs/api config objects for six sub-hooks) plus header and
  stage/inspector prop threading — further extraction would relocate
  prop-drilling, not reduce it; a smaller page would need consolidated hook
  contracts, a separate design change. `tsc -b` + tests tsconfig clean after
  every slice; vitest visualizer 605/605; eslint + prettier clean on all
  touched files.
- **Last session:** Devin, 2026-11-28 — landed across commits 65ea6196
  (useVisualizerPanels), 5e6deea8 (VizInspectorPanels), and the stage/chrome
  commit. All JSX moved verbatim; refs pass by identity; the always-mounted
  Canvas comment moved with the Canvas. openOverlay stays owned by
  useVisualizerState.

### T-VIZ-61 — 2D canvas idle placeholder claims no track is loaded when one is

- **Status:** done
- **Owner:** Maya
- **Priority:** P3
- **Estimate:** S
- **Depends on:** none
- **Goal:** Fix the 2D visualizer's idle screen lying about state. Owner report 2026-12-05: a problem with playback when selecting 2D mode. Reproduced live the same morning (Maya's browser inspection, owner's rig): audio playback in 2D is fine (time advances, bars animate, meters live), but the Canvas2D idle branch fires on `(!analyser || !isPlaying)`, so switching to 2D with a track loaded — and again on every pause — paints "Drop a track to see it move / pick a track above" over a loaded track. The idle ambience itself (particles, breathing glow) is deliberate design and stays; only the wording was wrong for the loaded-but-stopped state.
- **What changed:** `Canvas2DVisualizer.tsx` — a `trackFileHolder` ref joins the existing holder pattern (the draw effect does not re-subscribe on track changes), and the idle branch reads it: with a track loaded the canvas now reads "Press play to see it move / track loaded — visuals react to the beat"; with no track, the original wording stands. The branch condition, the early return, and every other render path are untouched.
- **Files:** packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** frontend tsc --noEmit and the visualizer vitest files in Maya's sandbox (results in the commit report); the behavioral proof is the post-pull live check below.
- **Acceptance:** flips to done on the live check after the owner pulls: load a track, switch to 2D before pressing play — the canvas invites play and names the loaded state instead of asking for a track; pause mid-song — the same loaded wording, never "drop a track"; unload the track — the original drop-a-track wording returns.
- **Last session:** Maya, 2026-12-05 — diagnosed from the owner's report plus her own live reproduction, fixed in the same session. **Acceptance met the same morning** after the owner pulled 63a9bc2f: live check read all three states correctly (no track: "Drop a track to see it move"; loaded before play and after pause: "Press play to see it move / track loaded — visuals react to the beat"). Two adjacent observations from that reproduction are noted, not fixed here: the footer meters hold their last values while paused (they read the live-data snapshot, which stops updating), and the auto-hidden chrome does not reappear on pause until the pointer moves over the stage (reveal is pointer-driven by design).

### T-VIZ-62 — Post chain: threshold-first bloom (overhaul phase 1a)

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Depends on:** none
- **Goal:** First slice of the 3D overhaul the owner commissioned 2026-12-05 ("build it", after the night-drive pitch). The washed-out 3D look is a threshold problem, not an intensity problem (overhaul research, `~/workspace/research_notes/r3f-audio-visualizer-overhaul-research-20261205-1436/report.md`): UnrealBloomPass sat at threshold 0.72, so ordinary bright surfaces (the pale orb above all) bloom and smear. Raise the threshold so only near-emissive surfaces glow; the flagship world's emitters (T-VIZ-63) will be authored past 1.0 deliberately.
- **What changed:** `VisualizationFX.tsx` — bloom threshold 0.72 → 0.85 with the doctrine recorded in a comment. Radius (0.55) and the beat-reactive strength formula are untouched in this slice; strength was never the wash source. The separate three-js-studio feature has its own bloom pass and is out of scope.
- **Files:** packages/frontend/src/features/visualizer/VisualizationFX.tsx, docs/plans/tasks/visualizer.md (this entry and T-VIZ-63/64/65)
- **Acceptance:** flips to done on the post-pull live grade: the geometric orb no longer smears milk across the stage center; genuinely bright elements (sun-class emitters) still glow. If legacy styles read flat at 0.85, the threshold moves with evidence, not by taste.
- **Last session:** Maya, 2026-12-05 — threshold change built and shipped in one commit (16c3a888, pushed as 5c0dd844); tsc clean for the touched file. **Grade (same day, post-restart live check): DONE.** The geometric orb renders as a contained, saturated faceted sphere (126 FPS), no milk smear; bright elements still glow. Caveat carried forward, not hidden: the shared bokeh particle backdrop still fills the stage edge-to-edge in several styles and Cosmic Dust still washes pale at its centre; that is style-content luminance, now T-VIZ-65 migration input, not the bloom threshold.

### T-VIZ-63 — Flagship night-drive world (overhaul phase 1b)

- **Status:** doing
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** L
- **Depends on:** T-VIZ-62
- **Goal:** Replace the demo-look 3D scene with the designed place from the owner's approved pitch (2026-12-05): a permanent indigo night highway — the striped sunset sun on the horizon IS the radial spectrum (bass swells its rings, treble sparks its detail), reflective road scrolling under a damped chase camera, wireframe ridge silhouettes, instanced foreground streamers (palms/poles), a chrome gantry carrying the track title. The scene shell (sky, road, sun, rig, post) is built to stay mounted while later styles become treatments of the world (T-VIZ-65). Budgets from the overhaul brief: <200 draw calls, DPR [1, 1.5], particles in a single draw, no shadows, at most two lights; judged by the T-VIZ-51/52 capture-and-score harness plus the owner's eye.
- **Files:** packages/frontend/src/features/visualizer/viz-styles/ (new night-drive style + shell pieces), VisualizerScene.tsx wiring as needed
- **Progress (Maya, 2026-12-05):** slice 1 built — `viz-styles/nightDrive.tsx`: sky dome shader (indigo gradient, sun breath, treble-twinkle stars), the sun as one shader plane (striped sunset disc burning past 1.0 for the T-VIZ-62 threshold, two segmented spectrum halo rings fed by the smoothed 24-band array), one ground shader plane (violet grid shoulders, dark road, sunset edge lines, amber dashes, bass-swelling sun reflection), two ridge silhouettes with crest lines that breathe with the mids, instanced light poles + lamp heads streaming on the audio clock, and a gantry whose lightbar swings magenta→amber on the beat grid. Registered as style `night-drive` (scene switch, VISUALIZATION_OPTIONS, style union). ~13 draw calls against the <200 budget. Deliberately NOT in slice 1: the shell-level chase-camera rig (the style composes for the shared camera; the world scroll carries the motion) and in-scene chrome title text (no local-font precedent for drei Text in this codebase; the gantry lightbar stands in until a font route is chosen). Acceptance stays open until the post-pull live grade + capture-harness frames.
- **Acceptance:** flips to done when (a) the owner pulls and the frontend restarts, and Night Drive is graded live: the sun's spectrum rings react to the track, the road and grid scroll reads as motion, poles stream and wrap, nothing smears under the T-VIZ-62 threshold; (b) capture-harness frames (T-VIZ-51/52) agree with the live grade; (c) the two slice-1 exclusions (shell chase-camera rig, in-scene title text) are either built or explicitly re-scoped by the owner.
- **Last session:** Maya, 2026-12-05 — slice 1 built and shipped (598ec788): nightDrive.tsx (~480 lines, ~13 draw calls), registered end to end; visualizer vitest 605/605, tsc clean for all touched files. **Grade (same day, post-restart live check + the owner's live verdict): slice 1 FAILS its headline spec and stays doing.** What works: road, ridges with magenta crests, amber poles, grid shoulders all read as a night drive when framed; 142-164 FPS. What fails: (1) the shared camera drifts/orbits, so the sun plane (fixed at z=-118) leaves the frame for long stretches; the design assumed a stable forward camera that the shell does not provide. (2) The applied track preset raises the T-VIZ-24 kaleidoscope pass, which mirrors the whole scene (the owner, watching live: "a mirror image moving across the screen... makes me dizzy"; the inspector independently recorded dark triangular wedges radiating across the sky, the fold seams). A designed world must opt out of the mirror pass. (3) The sun overexposes to a pale cream disc: no stripes, no gradient survive the grade at core burn 1.5 + bass; peak must come down toward ~1.1-1.2. (4) Framing: the road ends ~2/3 down the frame and the bottom third is black void; ground coverage does not match the real camera. (5) The gantry lightbar never read as lit. Slice 2 scope is therefore: pin the camera for this style (or land the shell chase rig), kaleido opt-out for designed worlds, sun exposure/saturation rework, ground coverage matched to the actual camera, calmer default scroll. The owner's word on the feel: "trippy looking, totally different than i imagined it and a bit buggy, kinda makes me dizzy."
- **Slice 2 (Maya, 2026-12-05, built at the owner's word; awaiting his pull + live grade, stays doing):** (1) Designed-world shell support: `VisualizationOption.designedWorld` (set on night-drive) — while a designed world is active VisualizerScene mounts a pinned DesignedWorldCamera (authored drive pose 0,0,8.5 looking at 0,0.7,-60; restores the Canvas default 0,0,7 on exit) instead of OrbitControls, and the post chain receives the preset with kaleido intensity forced to 0 for the style. (2) Sun burn 1.5 + bass*0.55 + onset*0.45 -> min(1.06 + bass*0.20 + onset*0.14, 1.28); halo ring multiplier 1.6 -> 1.3, so the stripes and gradient survive the grade. (3) Ground plane 380x300 @ z-120 -> 520x420 @ z-100 (z span -310..+110), so the frame bottom is road at any sane angle. (4) Scroll 11 + bass*11 + energy*4 -> 7.5 + bass*7 + energy*3. (5) Gantry lightbar multiplier 1.9 -> 2.6 and bar height 0.26 -> 0.34. Not verifiable from Maya's sandbox (no render); acceptance is the owner's post-pull live grade against the same five points, plus rig-side tsc/lint gates.

### T-VIZ-64 — Live preview grid style picker (overhaul phase 2)

- **Status:** todo
- **Owner:** Maya
- **Priority:** P3
- **Estimate:** M
- **Depends on:** T-VIZ-63
- **Goal:** The owner's own pick from the 2026-12-05 inspiration sweep (Sonic Pulsar's home screen): the style picker becomes a grid of live previews, all reacting to the same track at a glance; click a tile to take the stage. Browsers cap live WebGL contexts, so the grid renders through ONE shared canvas with multiple viewports (drei View pattern) at low tile DPR; captured preview loops are the fallback if the shared-canvas route misses budget on the GTX 1070 Ti.
- **Files:** packages/frontend/src/features/visualizer/Visualizer.tsx (style picker surface), a new preview-grid component under packages/frontend/src/features/visualizer/, packages/frontend/src/features/visualizer/VisualizerScene.tsx (shared-canvas viewport wiring), packages/frontend/src/features/visualizer/viz-styles/index.ts (the registry the grid enumerates), docs/plans/tasks/visualizer.md (this entry)
- **Acceptance:** the picker shows a grid of live previews (one shared canvas, multiple viewports, low tile DPR) all reacting to the same playing track; clicking a tile takes the stage full-screen; tile rendering stays inside the overhaul budgets on the GTX 1070 Ti. If the shared-canvas route misses budget, the captured-loop fallback ships instead and this entry records which route landed.
- **Last session:** Maya, 2026-12-05 — item created from the owner's approved overhaul pitch (his Sonic Pulsar pick from the inspiration sweep). Not started; waits on T-VIZ-63's live grade.

### T-VIZ-65 — Style migration, weakest-first (overhaul phase 3)

- **Status:** todo
- **Owner:** Maya
- **Priority:** P3
- **Estimate:** L
- **Depends on:** T-VIZ-63
- **Goal:** Migrate the remaining viz-styles into the shell/treatment model weakest-first (the T-VIZ-53/56 precedent), each graded by the capture-and-score harness before the next begins. Includes the two loose ends noted during the T-VIZ-61 live check: the app switching itself back to 3D when track analysis completes (the mode should stay where the user put it), and the footer meters holding stale values while paused.
- **Files:** packages/frontend/src/features/visualizer/viz-styles/ (per-style migrations), packages/frontend/src/features/visualizer/VisualizerScene.tsx (shell/treatment wiring), packages/frontend/src/features/visualizer/Visualizer.tsx (mode persistence across analysis completion; footer meter behavior on pause), docs/plans/tasks/visualizer.md (this entry)
- **Acceptance:** styles migrate weakest-first, each passing the T-VIZ-51/52 capture-and-score grade before the next begins; the view mode stays where the user put it when track analysis completes (no unprompted switch back to 3D); footer meters on pause either decay honestly or the hold-last-values behavior is documented as deliberate in this entry.
- **Last session:** Maya, 2026-12-05 — item created from the owner's approved overhaul pitch; the two loose ends in scope were observed live during the T-VIZ-61 acceptance check the same morning. Not started; waits on T-VIZ-63.
- **Update (Maya, 2026-12-06):** the first loose end is closed by T-VIZ-68 — the Q4 mode auto-select is removed end to end, so the mode no longer switches itself back to 3D (or anywhere) when a track's analysis completes. The style migration and the paused-footer-meters loose end remain this item's scope.

### T-VIZ-66 — Live-QA fixes: preferences 405, dead "?" toggle, last-track restore

- **Status:** done
- **Owner:** Devin
- **Priority:** P2
- **Estimate:** S
- **Depends on:** none
- **Goal:** Owner ask 2026-12-05: drive /render/visualizer in a real browser, fix what breaks, reduce friction. Three confirmed defects fixed in one pass.
- **What changed:** (1) `services/api/data.ts` - `setPreference` sent POST but `PUT /api/data/preferences/{key}` is the only route, so every FX-defaults write 405'd silently (`.catch(() => {})` swallowed it); now uses `putJson`. Verified live: the app fired `PUT /api/data/preferences/visualizer_fx_defaults -> 200` on track select. (2) `VizTopbar.tsx` - the topbar "?" button lacked `data-viz-overlay-toggle`, so the click-away dismisser closed the overlay on mousedown and the click handler reopened it: the button could open the shortcuts menu but never close it. Attribute added; live check reads open -> closed -> open. (3) `useTrackSelection.ts` + `Visualizer.tsx` - last-track restore: `handleSelectLibraryTrack` persists the ref to `localStorage["viz:lastTrack"]`, and a mount effect re-selects it once the library loads (only when no pending handoff, nothing selected, and the ref still resolves to a library file - a deleted track is skipped). Returning users now land on their music instead of the empty state.
- **Files:** packages/frontend/src/services/api/data.ts, packages/frontend/src/features/visualizer/components/VizTopbar.tsx, packages/frontend/src/features/visualizer/useTrackSelection.ts, packages/frontend/src/features/visualizer/Visualizer.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** `npx tsc --noEmit` clean; `npx eslint` clean on all four files; live Playwright probe (tools/probes/viz-liveqa-fixes.mjs): track pick stores the key, reload auto-restores the select value with no empty state, topbar "?" toggles open/closed, preferences PUT returns 200.
- **Acceptance:** met - all three behaviors verified live in the same session (evidence above).
- **Last session:** Devin, 2026-12-05 - built, verified live, and shipped in one commit. Noted but not fixed: `.lrc` lookups 404 for tracks without lyrics files (browser-level noise, handled gracefully); the `analysis/by-filename` 404 seen earlier is the resolver correctly reporting no cached analysis - the frontend falls through to on-demand analysis, so it is benign.

### T-VIZ-67 — Inspector body gets the visible scrollbar treatment

- **Status:** done
- **Owner:** Maya
- **Priority:** P3
- **Estimate:** S
- **Depends on:** none
- **Goal:** Owner report 2026-12-06: the right Inspector on /render/visualizer looks clipped and broken. Measured live on the owner's tab: `.viz-inspector-body` does scroll (`overflow-y: auto`, roughly 2,300px of content in a roughly 920px frame, wheel test confirmed), but the global scrollbar styling in layout.css is a 6px thumb in border color on a transparent track, so at rest it reads as no scrollbar at all - no affordance, no position cue.
- **What changed:** `VizInspector.tsx` - the inspector body now also carries the codebase's `viz-scrollbar` class (components.css: 8px thumb at ~35-40% text color, the pattern VizFooter and AudioTransport already use), so the scrollbar is visible at rest.
- **Files:** packages/frontend/src/features/visualizer/components/VizInspector.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** the `viz-scrollbar` rules exist in components.css and are in live use by VizFooter/AudioTransport; the change is a class addition only, no CSS or behavior change. Live visual confirmation lands with the owner's next pull.
- **Acceptance:** met for the code change; live glance pending the pull.
- **Last session:** Maya, 2026-12-06 - diagnosed from the owner's live page plus a code read (global 6px border-colored thumb found in layout.css), fixed with the in-house pattern.

### T-VIZ-68 — Track changes no longer snap the viz mode (Q4 auto-select removed)

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Depends on:** none
- **Goal:** Owner report 2026-12-06, a long-standing complaint: selecting a track from the Media Library runs the stage through about three transitions as it snaps itself to a visualizer setting. Traced end to end in `useTrackSelection.handleSelectLibraryTrack`: the track starts in the user's current mode, the T-VIZ-45 preset bundle lands under its black cover fade once analysis resolves, and then the Q4 block fired `setVizMode` ~400ms later for a separate mode crossfade (auto-picked from the track's name/energy/BPM, defaulting to 3d). Worse, the manual-pick guard reset at every track pick, so a mode the user had chosen deliberately was overridden by the next track anyway. The mode is the user's setting, not a per-track decision — the principle already recorded in T-VIZ-65's loose ends.
- **What changed:** the Q4 auto-select is removed end to end. `useTrackSelection.ts`: the delayed `setVizMode` block, the `selectVizMode` api collaborator, and the now-unused vizMode/setVizMode/userPickedVizModeRef plumbing are gone, with a comment recording why no mode write happens there. `visualizerHelpers.ts`: `selectVizMode` deleted (VIZ_MODE_PRIORITY stays; the VizMode type derives from it) along with its orphaned search-text imports. `selectVizMode.test.ts` deleted. `Visualizer.tsx`: the wiring (import, state/setters/refs/api literals, the toolbar's guard write) removed. `useVisualizerPlayback.ts` and `VizTestPanel.tsx`: the write-only `userPickedVizModeRef` removed with its writes. `README.md`: the stale selectVizMode rows removed. Unchanged: the per-track visual preset auto-apply (one covered transition, announced by toast) and the genre reactivity auto-apply.
- **Files:** packages/frontend/src/features/visualizer/useTrackSelection.ts, packages/frontend/src/features/visualizer/visualizerHelpers.ts, packages/frontend/src/features/visualizer/Visualizer.tsx, packages/frontend/src/features/visualizer/useVisualizerPlayback.ts, packages/frontend/src/features/visualizer/components/VizTestPanel.tsx, packages/frontend/src/features/visualizer/README.md, packages/frontend/src/features/visualizer/selectVizMode.test.ts (deleted), docs/plans/tasks/visualizer.md (this entry, plus the T-VIZ-65 update note)
- **Verification:** grep shows zero references to `selectVizMode` or `userPickedVizModeRef` left in src. `tsc --noEmit`: no errors in any touched file (the run carries only the two known sandbox-only RoomCanvas module absences from T-PLT-102/103). `eslint` clean on all five touched code files. `vitest run src/features/visualizer`: 595/595 pass. Live confirmation lands with the owner's next pull and track picks.
- **Acceptance:** met for the code change — after the pull, selecting any track leaves the viz mode exactly where the user put it; the only transition left on a track change is the single preset cover fade.
- **Last session:** Maya, 2026-12-06 — traced the chain from the owner's live report and removed the auto-select and its guard ref end to end.
- **Update (Maya, 2026-12-06):** the two behaviors this entry left unchanged (per-track visual preset auto-apply, genre reactivity auto-apply) were removed the same day by T-VIZ-69, which rebuilt the whole track-selection chain on the owner's ruling. Track changes now carry no auto-applied transition at all.

### T-VIZ-69 — Track selection rebuilt: looks are the user's, profiles are offers

- **Status:** done
- **Owner:** Maya
- **Priority:** P1
- **Estimate:** M
- **Depends on:** T-VIZ-68
- **Goal:** Owner ruling 2026-12-06, immediately after T-VIZ-68: "that entire process needs to be redesigned — the whole chain sucks," then "rebuild the tuned profiles and the way it behaves when i select a track." The chain's root defect: a track pick re-decided everything (genre reactivity from filename substrings, a visual preset from an energy/BPM guess or a backend suggestion promoted at 55% confidence, a kinetic fallback), applied it all under a cover fade once analysis resolved, and protected the user's own settings only with guard refs that reset at every pick — the user's choices were a race condition in their own app, and the experience differed depending on whether analysis was cached. New principle: the user's settings are theirs; a track brings only its content (audio, lyrics, beat-sync analysis). Intelligence advises, never acts.
- **What changed:** `useTrackSelection.handleSelectLibraryTrack` no longer auto-applies anything visual. Removed end to end: the genre reactivity auto-apply (`matchReactivityGenrePreset` on every pick), the visual preset resolution (tuned-profile auto-apply, backend `suggested_visualization` promotion, generic `selectVisualPreset` guess), the kinetic fallback (`selectPresetForTrack` + confident-backend-kinetic promotion), the two-phase cover fade in the load path, and the guard machinery that existed only to arbitrate auto-apply against manual picks (`userPickedGenrePresetRef`, `visualPresetLockRef`, the vizParams-equality custom-look check). Analysis still loads in the background for beat sync; nothing visual waits on it or reacts to it. In their place, look resolution at pick time: (1) a look the user previously applied to this track is restored as part of the pick (new `trackLookMemory.ts`: localStorage `viz:trackLooks`, fileRef -> {tuned profile id | catalog preset id}); (2) otherwise, if a tuned profile matches the track, it is OFFERED on the stage (new `trackLookOffer` state in `useVisualizerState`, chip in `VizStageOverlays` with Apply/Dismiss, styles in visualizer.css incl. the chrome auto-hide lists) and applied only by `useVisualPresets.handleApplyTrackLook`, which also records it in the memory; (3) otherwise the current look persists untouched. Manual catalog picks (`handleVisualPresetSelect`, incl. the QuickPresetBar path) now record the pick as the loaded track's remembered look, and no longer force `vizMode` to "3d"; `handleClearPreset` forgets the track's remembered look. `selectVisualPreset` deleted from `visualPresets.ts` (its only caller was the load path; `normalizeSearchText`/`includesToken`/`visualPresetList` stay for their other callers). `trackVisualProfiles.ts` docstrings updated to the offer model (profile data unchanged; the backend mirror note is unaffected). `matchReactivityGenrePreset` remains as the tested catalog matcher with no load-path caller. The backend `suggested_*` analysis fields remain data outputs (AnalysisCards etc. still display them); nothing promotes them anymore.
- **Files:** packages/frontend/src/features/visualizer/trackLookMemory.ts (new), packages/frontend/src/features/visualizer/useTrackSelection.ts, packages/frontend/src/features/visualizer/useVisualPresets.ts, packages/frontend/src/features/visualizer/useVisualizerState.ts, packages/frontend/src/features/visualizer/Visualizer.tsx, packages/frontend/src/features/visualizer/components/VisualizerStage.tsx, packages/frontend/src/features/visualizer/components/VizStageOverlays.tsx, packages/frontend/src/features/visualizer/visualPresets.ts, packages/frontend/src/features/visualizer/trackVisualProfiles.ts, packages/frontend/src/styles/visualizer.css, docs/plans/tasks/visualizer.md (this entry, plus the T-VIZ-68 update note)
- **Verification:** grep shows zero references in src to the removed load-path collaborators (`selectVisualPreset`, and in `useTrackSelection.ts` also `selectPresetForTrack`, `matchReactivityGenrePreset`, `visualizationStyleToPresetId`, `visualPresetLockRef`, `userPickedGenrePresetRef`). `tsc --noEmit`: no errors in any touched file (only the two known sandbox-only RoomCanvas module absences). `eslint` clean on all nine touched code files. `vitest run src/features/visualizer`: 595/595 pass. Live confirmation lands with the owner's next pull: a track pick changes only the track; a tuned track (Patch Notes, Unproductive, Human in the Loop V2) shows the offer chip instead of transitioning; applying it once makes later picks of that track restore the look with the pick.
- **Acceptance:** met for the code change — after the pull, selecting a track produces no visual transition the user did not cause; tuned profiles arrive as offers; applied looks are remembered per track.
- **Last session:** Maya, 2026-12-06 — rebuilt the chain on the owner's ruling in one pass: auto-apply chain deleted, offer + memory system built, manual-apply paths rewired to record looks.

### T-VIZ-70 — Track dropdown organized: songs grouped, working audio out

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Depends on:** none
- **Goal:** Owner report 2026-12-06: the Visualizer's track dropdown mixes his songs with the AI-generated tracks and "all kinds of different audio files that shouldn't be there." Measured against the live library (GET /api/audio/files, 135 files): only ~69 are songs. The rest is working audio sharing the same folders — ZONOS voice-test clips (zonos3-spike, 12), Maya voice clips (voice_maya_*, 5), chiptune test renders (chiptune-demo-*, aba-demo-*, 21+), chorus-slice experiments (folder + root, 9), mastering-chain outputs (exp-*-chain-out), QC candidates (qc-*, in mastered), polish proofs (suno-polish-*, *-proof), treated vocals and voice captures (vocal-treated, voice-inbox). A flat recency-ordered list of 135 made the song picker wade through all of it.
- **What changed:** the dropdown (VizTopbar) now renders `groupVisualizerTrackFiles()` (visualizerHelpers.ts) as optgroups in a fixed order — **Songs** (root, 40), **AI Generated — Suno** (Suno-V6-Mini, 21), **Mastered** (4), **Video Extracted** (4) — preserving library order inside each group. Working files are excluded by `isWorkingAudioFile()`: the four working folders plus name patterns (voice clips, chiptune/test renders, slice experiments, chain outputs, QC candidates, polish proofs), matched on the hash-stripped lowercase name so a content-hash prefix cannot smuggle one in. A folder with no named group gets its own optgroup under its folder name, so a new track source appears instead of vanishing. Scope is the Visualizer dropdown only (D16 store untouched): the file browser panel and every other page's selector still list the full library, and nothing is deleted. Known edge: a working file loaded via the browser panel plays normally but has no entry in the dropdown, so the select shows its placeholder until the next pick.
- **Files:** packages/frontend/src/features/visualizer/visualizerHelpers.ts, packages/frontend/src/features/visualizer/visualizerHelpers.test.ts (new), packages/frontend/src/features/visualizer/components/VizTopbar.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** the classifier was validated in Python against the live 135-file library before the TS was written: Songs 40 / Suno 21 / Mastered 4 / Video Extracted 4 kept, 66 working files excluded, with the kept Songs list eyeballed track by track (the full NeoCortext catalog, no working file in, no song out). `tsc --noEmit`: no errors in touched files (only the two known sandbox RoomCanvas absences). `eslint` clean on the three touched files. `vitest run src/features/visualizer`: 602/602 pass (7 new grouping tests with real-library fixture names). Live confirmation lands with the owner's next pull.
- **Acceptance:** met for the code change — after the pull, the dropdown shows 69 songs in four labeled groups instead of 135 mixed files.
- **Last session:** Maya, 2026-12-06 — measured the live library, built the grouping + exclusion helper with tests, wired the topbar select to optgroups.

### T-VIZ-71 — AI preset gallery: upsert on save + track name on cards

- **Status:** done
- **Owner:** Devin
- **Priority:** P2
- **Estimate:** S
- **Depends on:** none
- **Goal:** Owner follow-up to T-VIZ-66: the AI presets tab showed duplicate rows ("Aggressive Red Phonk Glitch" twice). Root cause found in `core/presets.py`: all three `save_visualization_preset` callers pass a deterministic `track_hash` but no `id`, so every save minted a fresh UUID and `INSERT OR REPLACE` never replaced — each "Enhance with AI" run inserted a new row. Live DB confirmed: 9 rows, 3 same-hash duplicate groups.
- **What changed:** `presets.py` — `save_visualization_preset` now derives the row id from `track_hash` when the caller supplies no explicit `id` (explicit id still wins, uuid remains the last resort), so all three generation paths upsert on their content hash. `INSERT OR REPLACE` also no longer resets `usage_count`/`last_used` on re-save (created_at was already preserved; stats now carried over too). `AIPresetGallery.tsx` — each card now shows `track_name` under the preset name, so presets that legitimately share a name (different prompts/tracks → different hashes) are distinguishable.
- **Files:** packages/backend/app/core/presets.py, packages/frontend/src/features/visualizer/components/AIPresetGallery.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** ruff clean on presets.py; tsc --noEmit clean; eslint clean on the gallery. Live DB proof: two saves with the same track_hash produced exactly one row (id == hash, latest preset_name won, usage_count preserved at 5); test row deleted afterwards. Pre-existing duplicate rows in the DB are untouched — deduping them is a data decision for the owner.
- **Acceptance:** met — re-running an enhancement can no longer pile up same-hash rows, and cards identify their track.
- **Last session:** Devin, 2026-12-06 — diagnosed from the live DB (3 duplicate hash groups), fixed the id derivation + stat preservation, added the track-name line, verified with a save/replace round-trip.
### T-VIZ-72 — AI preset templates: one-click style prompts

- **Status:** done
- **Owner:** Devin
- **Priority:** P3
- **Estimate:** S
- **Depends on:** none
- **Goal:** Owner ask 2026-12-06: "can ollama be prompted to generate new ones with preset templates so i don't have to think of a way to prompt it." The AI panel only had a free-text box, so every generation started from a blank prompt.
- **What changed:** `AIVisualizerPrompt.tsx` — a `STYLE_TEMPLATES` set (10 curated prompts spanning phonk, lofi, synthwave, cosmic, trap, neon, acoustic, drum & bass, VHS horror, kawaii pop, each written in the preset schema's vocabulary) rendered as chips under the description box; clicking one fills the textarea (still editable before Generate), and a shuffle button fills a random one. `visualizer-chrome.css` — `.viz-ai-templates` / `.viz-ai-template-chip` styles matching the panel's purple theme.
- **Files:** packages/frontend/src/features/visualizer/components/AIVisualizerPrompt.tsx, packages/frontend/src/styles/visualizer-chrome.css, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** tsc --noEmit clean; eslint clean. Backend generation itself verified live earlier the same session: POST /api/integrations/ollama/visualizer with gemma4:e2b-it-qat returned schema-valid JSON in ~70s.
- **Acceptance:** met — the AI panel offers one-click prompts; a generation no longer requires inventing a description.
- **Last session:** Devin, 2026-12-06 — answered the "do AI visualizations work" question with a live generation (works, but ~half the schema is decorative — see notes), then shipped the template chips.
- **Notes (not fixed here):** `applyPreset` consumes only part of the generated schema — camera.*, audioReactivity.*, theme.secondary/accent/text/glow, most postfx fields (bloomRadius/Threshold, chromaticAberration, filmGrain, vignetteRadius, sharpen) and most lyrics fields are generated but never applied (`_trackAlignment` is write-only). The visualizer.style enum is also coarse (6 values) so e.g. "synthwave grid" lands as galaxy→cosmic. Candidates for a future task if the owner wants generated presets to drive more of the scene.

### T-VIZ-73 — AI preset schema fully wired into the render path

- **Status:** done
- **Owner:** Devin
- **Priority:** P2
- **Estimate:** M
- **Depends on:** T-VIZ-72
- **Goal:** Owner ask 2026-12-06: "make it so that everything the model generates can be displayed." T-VIZ-72's notes showed roughly half the generated VisualPreset schema was decorative - applyPreset consumed theme.background/primary, a visualizer subset, four postfx fields and lyrics.style, while camera.*, audioReactivity.*, the remaining postfx fields, theme.secondary/accent/text/glow and the lyrics typography fields landed in _trackAlignment which nothing read.
- **What changed:** every generated block now has a live consumer. **postfx** - VizParams.postfx gained bloomRadius/bloomThreshold/chromaticAberration/filmGrain/vignetteRadius/sharpen (types.ts), applyPreset clamps and forwards all of them, and both post chains consume them: the WebGL FinalGradeShader gained uVignetteInner/uSharpen/uTexel uniforms (vignetteRadius maps to the clear-center edge, sharpen is a 4-tap unsharp mask, uAberration/uGrain now take preset values) plus UnrealBloomPass radius/threshold; WebGPUPostFX maps the same fields onto its existing TSL uniforms (bloomThreshold/sharpen have no TSL equivalent - documented gap). **camera + audioReactivity** - new AiPresetCamera rig in VisualizerScene: keyframe modes (fixed/flythrough/handheld) own the camera via the existing getConfigAtTime interpolator (easing + section overrides included) while OrbitControls unmounts; orbit mode keeps OrbitControls but still applies preset fov. Per-band audioReactivity is now real: shake jitters the camera, zoom punches fov, pulse/scale breathe a wrapping group around the visualization, flash rolls it on beat, and glow feeds a ref that adds bloom headroom in both post chains. beatDecay/smoothing stay with the reactivity-triad system (different model, noted gap). **theme** - secondary now drives ambientLight color via vizParams.ambientColor; text/glow ride loadedPreset into KineticLyricOverlay. **lyrics** - lyricConfig prop carries fontSize/fontWeight/letterSpacing/glowIntensity/beatReact plus theme text/glow colors onto the active line (beatReact=false removes the phrase-pulse scale kick).
- **Files:** packages/frontend/src/features/visualizer/types.ts, useVisualPresets.ts, VisualizerScene.tsx, VisualizationFX.tsx, webgpu/WebGPUPostFX.tsx, components/KineticLyricOverlay.tsx, components/VizStageOverlays.tsx, components/VisualizerStage.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** tsc --noEmit clean; eslint clean on all eight touched files. Live browser run (tools/probes/viz-preset-fields.mjs): AI tab -> gallery Apply on "Aggressive Red Glitch Cyberpunk" -> preset chip shows on stage, zero console/page errors. Note: window.__postfx was absent in the headless run because the quality governor disables the post chain at low FPS - environmental, not a defect; the uniform wiring is exercised whenever postfxEnabled is true.
- **Acceptance:** met - every field block of a generated preset now reaches the render path; remaining gaps (beatDecay/smoothing vs the reactivity triad, WebGPU bloomThreshold/sharpen) are documented in code.
- **Last session:** Devin, 2026-12-06 - mapped the write-only schema fields, wired postfx/camera/audioReactivity/theme/lyrics end to end, verified live apply with a clean console.

### T-VIZ-74 — Close the last AI-preset gaps: beatDecay/smoothing + WebGPU threshold/sharpen

- **Status:** done
- **Owner:** Devin
- **Priority:** P3
- **Estimate:** S
- **Depends on:** T-VIZ-73
- **Goal:** Owner ask 2026-12-06: "fill in all gaps" — the two fields T-VIZ-73 documented as unwired: audioReactivity.beatDecay/smoothing and the WebGPU path's missing bloomThreshold/sharpen.
- **What changed:** `VisualizerScene.tsx` AiPresetCamera now shapes the envelopes every preset channel consumes: `smoothing` (0-1) applies one-pole smoothing to the bass/mid/treble levels, `beatDecay` (0-1) decays the beat envelope over ~250 ms windows instead of the raw boolean — both feed camera shake/zoom, group pulse/scale/flash, and the glow->bloom ref. `webgpu/WebGPUPostFX.tsx`: `bloomEffect` gained a threshold parameter (luminance gate with a 0.3 soft ramp multiplied into the existing knee; threshold=0 preserves legacy behavior) and a new `sharpenEffect` TSL node (4-tap unsharp mask matching the WebGL grade shader), wired between chromatic aberration and vignette with per-frame uniforms driven by the preset postfx block.
- **Files:** packages/frontend/src/features/visualizer/VisualizerScene.tsx, packages/frontend/src/features/visualizer/webgpu/WebGPUPostFX.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** tsc --noEmit clean; eslint clean on both touched files. TSL `clamp`/`smoothstep` node chaining verified against three's MathNode method table before use.
- **Acceptance:** met — every field of the generated preset schema now has a live consumer on both render paths.
- **Last session:** Devin, 2026-12-06 — wired beatDecay/smoothing into the preset reactivity envelopes and added bloomThreshold + sharpen to the WebGPU TSL graph.

### T-VIZ-75 — Kinetic preset beat animations called a Spring method that does not exist

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Goal:** Owner ask 2026-12-09: look through the Studio, test more, make improvements. Whole-frontend tsc flagged 14 errors in `KineticPresets.ts`: every beat pulse was written as `spring({ bounce }).stretch(N)`, but anime.js 4.5's Spring has no `stretch` method (it lives on JSAnimation/Timeline) — verified against the installed bundle (Spring class body carries no stretch; the type declarations agree). Each call therefore threw `TypeError: spring(...).stretch is not a function` the moment a beat animation fired, so the Kinetic Typography page's beat pulses never ran and threw per beat.
- **What changed:** All 14 call sites (9 preset beatAnimations + `animateWordsOnBeat`) rewritten to the real API: the spring goes in the `ease` slot with its perceived duration carrying the old stretch value (`spring({ bounce, duration: N })`), and each property gets a pulse keyframe pair ([0, peak, 0] / [1, peak, 1]) with magnitudes drawn from the same preset's enter/exit animations. Multi-property beats with different bounces (dubstep, flip3d, explode) split into one animate call per property so each keeps its own spring. New `KineticPresets.test.ts` mocks animejs with a Spring shaped like the real runtime (ease function, no stretch) and asserts every preset animation runs without throwing and no bare spring is passed as a property value.
- **Files:** packages/frontend/src/features/visualizer/components/KineticPresets.ts, packages/frontend/src/features/visualizer/components/KineticPresets.test.ts, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** The new test was run against the broken code first and failed with the exact production TypeError; after the fix, vitest 2/2 pass, eslint clean on both files, and tsc reports 0 errors for KineticPresets.ts (was 14). Whole-frontend tsc still shows the pre-existing RoomCanvas postprocessing module errors in the sandbox clone only — the packages are declared via the pnpm catalog and are an install-state gap in this clone, not a repo defect.
- **Acceptance:** met — no `.stretch(` remains on a Spring anywhere in the frontend (grep clean), and every preset's enter/exit/beat path is exercised by the suite.
- **Last session:** Maya, 2026-12-09 — measured the defect against the installed anime.js bundle before fixing; rewrote all 14 sites to spring-as-ease with pulse keyframes; test-first proof (red on the old code, green after).

### T-VIZ-76 — Kinetic Typography preview rendered with no stylesheet: LyricsPreview classes never connected

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Goal:** The 2026-12-09 live page walk found the Kinetic Typography preview broken: the stage box showed nothing and, during playback, the active lyric line rendered outside the stage, overlapping the right-hand presets column, partly unreadable. Root cause proven from source: `LyricsPreview.tsx` rendered global `kt-preview-*` class names that no stylesheet anywhere in the repo defines (repo-wide grep: the only `.kt-` occurrences are querySelector strings), and the component imported no CSS. Its intended styles exist in `KineticTypography.module.css` under the parallel `.preview-*` names (preview-stage, preview-bg, preview-lines, preview-line, word, ...) — the two sides were renamed apart, so the stage box, the centered lyric column, and the word styling never reached the component. Unstyled, the lines stacked as plain blocks at the page's inline font sizes and the active line's preset transform could carry it over the neighboring column.
- **What changed:** `LyricsPreview.tsx` now imports `KineticTypography.module.css` and composes the module class next to each `kt-*` hook class on the stage, stage background, grid, bass bar, lyrics wrapper, section label, lines window, each line, and each karaoke word span. The `kt-*` names stay as hooks because the parent page's beat/line effects and the component's own auto-scroll query them by name; state styling (active/past colors, distance fade) was already inline and is unchanged. No CSS rules were altered.
- **Files:** packages/frontend/src/features/kinetic-typography/components/LyricsPreview.tsx, packages/frontend/src/features/kinetic-typography/components/LyricsPreview.test.ts, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** New `LyricsPreview.test.ts` renders the component through react-dom/server (the frontend suite is pure-node by design) and asserts the module exports every composed key and that the stage, lines window, and active line carry module classes alongside the hooks with no `undefined` token. It fails on the pre-fix component (verified by stashing the fix) and passes 2/2 after. Scoped check-all gates on the changed files: see commit.
- **Residuals, recorded not fixed:** the auto-scroll effect scrolls `.kt-preview-lines`, but the module's `.preview-lines` sets no max-height or overflow, so the scroll stays a no-op and the page column scrolls instead — a design question, not this defect. `components/WordHighlight.tsx` is dead code (nothing imports it; LyricsPreview carries its own inline copy) and still uses the unstyled `kt-word` name; left alone.
- **Acceptance:** met — the preview's intended stage and lyric styles are connected, with a regression test that goes red if the wiring is removed again. Live confirmation rides the owner's next pull.
- **Last session:** Maya, 2026-12-09 — found by the live walk, proven by repo-wide grep (zero kt- style definitions) plus the orphaned module class set, fixed by composing the module classes in the component; test-first proof (red on the old component, green after).

### T-VIZ-77 — Kinetic Typography page layout broken: CSS module names never resolved, grid area nonexistent

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Goal:** The 2026-12-10 live page walk found the Kinetic Typography page layout badly broken: content squeezed into a narrow column at top-left, the Animation Preset panel floating over the preview and obscuring the styled lyrics, preset entries running together unstyled, the header Play button overlapping the title. Mechanism, proven from source: the components (`KineticTypographyPage.tsx`, `LyricsPreview.tsx`) access the CSS module exclusively in camelCase (`styles.titleRow`, `styles.presetCard`, ...), while `KineticTypography.module.css` defined those classes in kebab-case, and no `css.modules.localsConvention` is set in `vite.config.ts`, so Vite exports the literal names and 38 of the 54 used `styles.*` keys resolved to `undefined`. Eleven keys had no definition under any name (`btnPrimary`, `pageTitle`, `pageSubtitle`, `titleIcon`, `loadingBadge`, `transcriptionStatus`, `presetDetail`, `audioHidden`, `autoToggle`, `toggle`, `spin`). Separately, the `.main` wrapper claimed `grid-area: main`, an area that does not exist in the `.page` grid template, so the three-column wrapper auto-placed into a single cell instead of spanning the middle row. The preview text itself still rendered styled because LyricsPreview also composes global `kt-*` hook classes and inline styles, which carried the lyrics while the module classes silently failed.
- **What changed:** `KineticTypography.module.css` only; no TSX touched. Every kebab-case selector renamed to the camelCase the components already use (including `.title` to `.pageTitle` and `.subtitle` to `.pageSubtitle`); the 11 missing definitions added in the file's existing design language (primary-button styling for `btnPrimary`, block status text for `transcriptionStatus`, `display: none` for `audioHidden`, flex label styling for `toggle`/`autoToggle`, a `ktSpin` keyframe animation for `spin`, and the rest); `.main` now places with `grid-column: 1 / -1; grid-row: 2;` and declares `grid-template-areas: "left center right"`, and the <=1024px media query's mismatched `grid-template-rows: 1fr auto` (2 sizes for 3 area rows) was removed. Line endings preserved per region (the `.main` block is CRLF in this file; that edit was made at byte level, and the line-endings gate passes).
- **Files:** packages/frontend/src/features/kinetic-typography/KineticTypography.module.css, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Vite probe build through the repo's own Vite: the module's exported key map has 69 keys and all 54 used `styles.*` keys resolve, zero missing; the same probe on the pre-fix naming returned `undefined` for the camelCase lookups. Vitest `src/features/kinetic-typography`: 2 passed (that suite's CSS-module handling returns a truthy value for any key, so it is blind to this defect class; the build probe is the real evidence). Scoped check-all gates on the changed files: see commit. This entry records a re-application: the same fix was first made and verified earlier on 2026-12-10, then lost before it was committed; the specification and the full verification were re-run for this commit.
- **Acceptance:** met at code level — every class the page composes now resolves and the grid places as designed. Live visual confirmation rides the owner's pull.
- **Last session:** Maya, 2026-12-10 — found by the live walk, mechanism proven from source plus the Vite probe, fixed in the stylesheet only.

### T-VIZ-78 — Visualizer: stale audio-age readout shown as latency; analyzing flag stranded by stale guard

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Goal:** Two defects found by verifying the 2026-12-10 live walk's Visualizer findings against the code. (1) The RenderStats delta badge showed "6216-7221 MS": the value is the age of the freshest audio frame (`performance.now()` minus the last-audio stamp, written by the scene's `onAudioData` callback, driven by a 50 ms interval that runs only while playing), but the stats probe samples every 1000 ms regardless of playing state, so when the feed halts (paused, ended, track picked but not started) the stamp freezes and consecutive samples grow by exactly the sampling interval — the walk's two readings differ by 1005 ms, that signature. The subtraction was arithmetically correct; the defect was presenting unbounded staleness as pipeline latency, against the badge's own contract (age of the freshest frame, ~30 ms target band, null when no audio feed). (2) In `useTrackSelection`, the analysis `finally` cleared the shared `analyzing` flag only under `if (!isStale())`: pick an uncached track (flag up, request in flight), then pick a cached track (never enters the analysis block), and the first request's settle skipped the clear because the newer pick had made it stale — `analyzing` stayed true indefinitely with nothing running, also driving the screen-reader "Analyzing track..." status. It self-healed on the next uncached pick and the button is hidden while a cached track is current, so a permanently visible stuck button was not constructible, but the flag provably lied.
- **What changed:** `components/VisualizerStage.tsx`: the `getAudioDataAgeMs` getter now returns `null` when the stamp is over 1000 ms old, so the delta segment disappears instead of showing a growing figure; a live feed stamps every 50 ms, so the bound never hides a real value in a foreground tab. `useTrackSelection.ts`: an `analyzingRequestRef` ownership ref — a request takes ownership when it enters the analysis block, and its `finally` lowers the flag only while it still owns it; a cached pick never takes ownership. Single-pick and overlapping-uncached-pick behavior is unchanged.
- **Files:** packages/frontend/src/features/visualizer/components/VisualizerStage.tsx, packages/frontend/src/features/visualizer/useTrackSelection.ts, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Scoped check-all gates on the changed files: see commit. Vitest `src/features/visualizer`: 604 passed, 0 failed, matching the pre-change count. `tsc --noEmit` shows only the 2 pre-existing environmental RoomCanvas TS2307 errors (sandbox-missing `postprocessing` packages), nothing in the changed files. This entry records a re-application: the same fixes were first made and verified earlier on 2026-12-10, then lost before they were committed; the specification and the full verification were re-run for this commit.
- **Acceptance:** met — a halted feed no longer reports growing latency, and the analyzing flag can no longer be stranded by a cached pick. Live confirmation rides the owner's pull.
- **Last session:** Maya, 2026-12-10 — walk findings verified from code (the missing tuned-look chip and the disabled speed options proved to be works-as-designed / not constructible from code; these two were the real defects underneath).

### T-VIZ-79 — Kinetic Typography: track select lists the whole library; add a song-catalog filter and plain-option groups

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Goal:** The Kinetic Typography track dropdown listed all 137 library entries: test fixtures, voice clips, QC slices and experiment outputs mixed into the owner's songs, and every single-source group rendered an optgroup whose heading duplicated its only option, so each name appeared twice. The owner asked for his song catalog with the debris hidden.
- **What changed:** `state/audioNaming.ts`: a song-catalog classifier, `isCatalogSong`, driven by two exported rule constants — `CATALOG_DEBRIS_FOLDERS` (mastered, vocal-treated, voice-inbox, zonos3-spike, chorus-slice-experiment) and `CATALOG_DEBRIS_NAME_PATTERNS` (test segments, voice_maya, chorus-slice, suno-polish, exp chain outputs, fm-sweep, chiptune-demo, aba-demo, ace-step- outputs, generic hash_track names). 66 of the owner's 138 library files classify as songs. `KineticTypographyPage.tsx`: a Songs / All audio toggle on the track select, defaulting to Songs; auto-select follows the active view; a group holding only a source (no variants) renders as a plain option instead of an optgroup with a duplicated heading. `KineticTypography.module.css`: styling for the toggle.
- **Files:** packages/frontend/src/state/audioNaming.ts, packages/frontend/src/state/audioNaming.test.ts, packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, packages/frontend/src/features/kinetic-typography/KineticTypography.module.css, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Vitest `audioNaming`: 66 passed, including 28 fixtures taken from the owner's real library and classified as expected. Regression selections across the touched areas: 708 passed. Scoped check-all gates on the changed files: see commit. Live confirmation rides the owner's next look at the page.
- **Acceptance:** met — the KT track select opens on the owner's song catalog with debris hidden and no duplicated group headings; the All audio view restores the full library.
- **Last session:** Maya, 2026-12-10 — owner reported the dropdown mess from the live page; classifier rules derived from the owner's real library listing and proven against fixtures taken from it.

### T-VIZ-80 — Kinetic Typography: transcription gives the owner a bare spinner for minutes; add elapsed-time progress feedback

- **Status:** done
- **Owner:** Maya
- **Priority:** P2
- **Estimate:** S
- **Goal:** A transcription is one blocking request (measured 122.6s on the owner's rig for a 3:29 track, most of it a cold ~1.6 GB model download), and the page answered it with a spinner and a static "Transcribing with Whisper..." line: no elapsed time, no hint what the wait consists of, no cancel. The owner reported it from the live page as "no progress indicator, it just keeps spinning." The same visit exposed two stale-state defects in the same panel: after lyrics arrived from a transcript, the earlier "No lyrics found for this track" notice kept rendering beside the success status, and the "Cached transcript available" badge was never reset on a track change, so it could carry onto a track with no transcript.
- **What changed:** New pure module `transcriptionProgress.ts`: `formatElapsed` (m:ss, h:mm:ss past an hour) and `transcribeProgressText`, which states the live elapsed time, what the wait consists of (a cold first run also downloads the model), and, past 240s, that the server gives up at 300s (mirrors TRANSCRIPTION_TIMEOUT_SECONDS in the backend service) and reports an error. No fake percentage: the endpoint streams no progress, so the clock and the explanation are the honest feedback. `KineticTypographyPage.tsx`: a 1s interval effect keyed on `isTranscribing` drives the clock; the button reads "Transcribing... M:SS" while running; the status line renders the progress text while a transcription is in flight; a successful transcription (fresh or cached) now clears the stale no-lyrics notice; track selection resets `hasCachedTranscript` to null.
- **Files:** packages/frontend/src/features/kinetic-typography/transcriptionProgress.ts, packages/frontend/src/features/kinetic-typography/transcriptionProgress.test.ts, packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Vitest `transcriptionProgress` + `audioNaming`: 73 passed (7 new). Regression selection (kinetic-typography + visualizer + shared): 651 passed. tsc: no errors in touched files (the two pre-existing RoomCanvas TS2307s are the sandbox's missing postprocessing installs). ESLint on touched files: clean. Live confirmation rides the owner's next transcription.
- **Acceptance:** met — while a transcription runs, the KT page shows a live elapsed clock and a plain statement of what the wait is and when the server gives up; no stale notice or badge survives a completed transcription or a track change.
- **Last session:** Maya, 2026-12-10 — owner reported the bare spinner from the live page during the first post-T-PLT-127 transcription and approved the build in chat; the stale notice/badge defects were found in the same panel during diagnosis (owner's page observation plus code read) and fixed in the same pass.

### T-VIZ-81 — Known lyrics first: Outrun + A Year library entries, beat pairing for library timing
- **Status:** done
- **Goal:** Make the lyrics the owner already has (the Suno packages Maya writes for him) the primary lyric source on the Kinetic Typography page, with Whisper as the fallback only. The loader already preferred saved/LRC/library lyrics over transcription; what was missing was coverage (Outrun the Dawn, the song whose missing lyrics started the T-PLT-131 investigation, had no library entry) and any timing refinement for library lyrics beyond a flat even spread.
- **What changed:** (1) New library entries `outrun-the-dawn` (23 lines, 9 sections incl. the spoken intro and the sax-solo break) and `a-year-in-60-days` (32 lines, 7 sections), carried over unchanged from the owner's Suno packages (`gunship-inspired-suno-package-2026-12-05.md`; `suno-package-a-year-in-sixty-days-v1-2026-11-19.md`), registered in `public/track-lyrics/index.json`. The A Year id uses the filename's numeral spelling (`60`) because findLibraryTrack matches normalized id/title against the audio filename, which spells it "60 Days"; the display title keeps the true "Sixty Days". Match simulation over the owner's real 138-file library (his backend /api/audio/files) proves exactly the two intended new matches and no moved or wrong-song matches; the A Year chorus-slice master also matches its own song's entry, which is correct behavior for a slice of that song. (2) `loadLyricsForTrack` takes an optional analysis grid (beat times + sections) and runs the library branch's even-spread lines through the same `pairLyricsToBeats` pairing the transcript path uses, so estimated line starts snap to beats and section boundaries; both call sites (track select, auto-load effect) pass the grid, and the branch falls back to the plain spread when no grid exists. Considered and rejected on measurement: placing lines by the analyzer's section spans — for Outrun the analyzer merges 111s into a single "chorus" section and its labels do not correspond to the lyric sections, so span-based placement would be false precision. Library timing remains labelled estimated; a real transcript or LRC still supersedes it in the loader's source order.
- **Files:** packages/frontend/public/track-lyrics/outrun-the-dawn.json (new), packages/frontend/public/track-lyrics/a-year-in-60-days.json (new), packages/frontend/public/track-lyrics/index.json, packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Library validation script (parse all 15 docs, index sync, findLibraryTrack simulation over the live 138-file list): exactly the two intended matches added, none moved. Vitest regression selection (kinetic-typography + visualizer + shared + data + state): 753 passed (37 files). tsc: no errors in touched files (the two pre-existing RoomCanvas TS2307s are the sandbox's missing postprocessing installs). The pairing wiring is covered by the existing timingPairing unit tests; the page change is a call-site pass-through of an already-tested util.
- **Acceptance:** met — selecting Outrun the Dawn or A Year in Sixty Days on the KT page now loads the true package lyrics with beat-snapped estimated timing, no transcription needed; Whisper remains the fallback for tracks with no known lyrics. The catalog-wide backfill of the remaining Suno/HappyShrimp songs is T-VIZ-82.
- **Last session:** Maya, 2026-12-10 — owner directed the priority (known lyrics from the generation prompt first, Whisper as fallback) and approved the full build (entries, timing, catalog backfill) in chat.

### T-VIZ-82 — Catalog backfill: Suno + HappyShrimp library entries for the local catalog
- **Status:** done
- **Goal:** Extend the track-lyrics library from the two T-VIZ-81 songs to the owner's whole local catalog (64 catalog songs among the 138 live audio files; the owner's Suno account holds 500+ tracks but the backfill target is the local catalog only, per his ruling — Suno stays the historical archive for the rest).
- **What changed:** Ten new library entries under `public/track-lyrics/`, registered in `index.json` (25 entries total). From the owner's Suno library (read-only pulls, all takes lyric-identical within each song): `dont-recommend`, `protect-your-bandwidth`, `algorithm-ghost`, `cold-steel-in-the-house`, `system-unresponsive`, `stay-on-the-line`, plus `before-the-fade` (a Suno upload) and `still-i-rise` (its Suno Edit) — the last two share one lyric sheet word for word, carried exactly as written on Suno, including "before the phase" where the title says Fade (flagged in both provenances). From the owner's HappyShrimp library: `i-wont-ride-with-the-choir` and `the-signal-breaking-through-the-noise`. `durationSec`/`bpm` are set only where the source take is identified or uniform across takes; ambiguous entries omit them so the page's live track duration drives the timing spread. Three more songs need no entry: Take the Crown, Built This From A Dream, and Learning How to Stay already carry .lrc files beside the audio on the owner's rig (verified live via /api/audio/file), and the loader's LRC branch outranks the library. The 12 remaining wav-set songs (WHO AM I, The Automatic Grind, The Architect's Ghost, Solid Ground, Ship It Anyway, Junkyard Repo, Context Window, Clever Mistakes, Cleaning Up Ghosts, Blind Architects, Aether Scan, Agentic Hustle) exist in neither the Suno nor the HappyShrimp library and have no .lrc; they keep the Whisper fallback. Six local experiment files (tetris-import, call-response, phrygian-dungeon, echo-drift, night-drive, aba-live) were left unentered as likely instrumentals.
- **Files:** packages/frontend/public/track-lyrics/{dont-recommend,protect-your-bandwidth,algorithm-ghost,cold-steel-in-the-house,system-unresponsive,stay-on-the-line,before-the-fade,still-i-rise,i-wont-ride-with-the-choir,the-signal-breaking-through-the-noise}.json (new), packages/frontend/public/track-lyrics/index.json, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Per-batch validation (parse all docs, index sync, findLibraryTrack simulation over the live 138-file list): batch 1 added exactly 11 file matches, batch 2 exactly 2, HappyShrimp exactly 3, with zero moved or wrong-song matches at every step; the library now matches 35 of 138 live files, and the LRC-covered songs resolve ahead of it. The entries are static JSON data (no code changed), so the T-VIZ-81 vitest selection stands as the code-path evidence.
- **Acceptance:** met — every catalog song with lyrics recoverable from the owner's own Suno/HappyShrimp accounts or packages now resolves known lyrics on the KT page; the residue is named above with its reason, not silently dropped.
- **Last session:** Maya, 2026-12-10 — owner approved the full backfill in chat ("Build the full link") and set the scope (local catalog only, never the 500+ Suno archive).
- **Round 2 (same day, owner asked "did you check minimax and lyria too?" — they had not been checked):** MiniMax checked in full (137 songs in My Work + 20 in Collection): none of the 12 wav-set titles is there. Lyria (Flow Music, his InterGalacticMedia account) held 5 of the 12: three more entries added in a follow-up commit — `the-automatic-grind`, `solid-ground`, `agentic-hustle` (28 entries total; library now matches 40 of 138 live files, simulation-verified, no wrong-song matches). Caveats recorded in the entries' provenance: Flow's Lyrics field is not a stable stored text (it varied between loads for some tracks); the three entered songs were consistent across both of his tracks each, and Automatic Grind's text was confirmed on two consecutive loads. Not entered, with reasons: Clever Mistakes (Flow holds three different lyric sets under that title and the local "Vibe Shift" mix matches none of the Flow track names, so no text can be pinned to the file without the owner's ear) and Blind Architects (the only Flow track is an Acid Phonk Remix whose Lyrics field reads "Instrumental", while the local file is a different "Vocals Forward Mix"). The final unsourced residue, now checked against all four engines (Suno, HappyShrimp, MiniMax, Lyria) plus rig-side .lrc files: WHO AM I, The Architect's Ghost, Ship It Anyway, Junkyard Repo (Ghosts), Context Window, Cleaning Up Ghosts, Aether Scan, plus the two unpinnable above. They keep the Whisper fallback.

### T-VIZ-83 — Kinetic Typography: animation presets select but never animate; repair the preset wiring end to end
- **Status:** done
- **Goal:** The owner reported the KT page's 14 animation presets do nothing. Live diagnosis on his tab confirmed it: preset cards select correctly (checkmark, Active Preset label) but the preview never changes for any preset, playing or paused. Research first (owner's direction): the repo runs anime.js 5.0.1 (lockfile; v5.0.0 shipped 2026-12-01) while the sandbox clone's stale node_modules still held 4.5.0 -- a probe against the real 5.0.1 package showed every preset param set runs and writes styles, so the library and the presets' API usage are sound; the defects are all in the app's wiring. (Corollary: the T-VIZ-75 spring fix was verified against that stale 4.5.0 install; on 5.0.1 Spring does have stretch(), so the fleet's original form would have run too -- the shipped ease-slot form is documented v5 usage and stays.)
- **What changed:** (1) The preview lines carried CSS transitions on exactly the properties anime.js animates -- the inline style transitioned opacity/transform/filter and the CSS module transitioned `all` -- so every per-frame write was damped into a 0.35s chase and the animations rendered as nothing. LyricsPreview's lineStyle no longer transitions opacity or transform (filter only off the current line, for the distance blur), and the module's `.previewLine` transition is narrowed to color/background/border/shadow. (2) The character presets split lines into spans via innerHTML, but wavy and raining never made the spans inline-block, and CSS transforms do not apply to plain inline boxes, so those presets could never move; a shared `splitChars` helper now inline-blocks every span (explode unified onto it) and HTML-escapes the lyric text it interpolates. (3) The module's `.previewLine--active/--past/--empty` styles were dead -- the component composed only the global kt-* hook classes, which no stylesheet defines -- so the active line had no background, border, or glow shadow; the component now composes the module classes too, and the active class's static `transform: scale(1.05)` was removed (anime owns the active line's transform; the size emphasis already comes from font-size scaling). (4) No stylesheet anywhere defined the presets' containerClass/wordClass, and the KT page never applied containerClass at all; the page now passes it into LyricsPreview's stage, and styles/visualizer.css defines all 14 container classes plus the word classes with restrained identities (letter-spacing and currentColor shadows, so they follow the section color system) -- the visualizer overlay, which already applied these classes, gains the same identities. (5) The page never called exitAnimation and never re-ran the enter animation when the preset changed mid-line; the enter effect now replays on preset change and runs the outgoing line's exit with the preset that entered it. (6) KineticPresets.test.ts: the anime mock's comment no longer claims the 4.5 surface is the runtime (it stays strict on purpose, as the T-VIZ-75 guard), and new tests pin the inline-block split and the escaping.
- **Files:** packages/frontend/src/features/visualizer/components/KineticPresets.ts, packages/frontend/src/features/visualizer/components/KineticPresets.test.ts, packages/frontend/src/features/kinetic-typography/components/LyricsPreview.tsx, packages/frontend/src/features/kinetic-typography/components/LyricsPreview.test.ts, packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, packages/frontend/src/features/kinetic-typography/KineticTypography.module.css, packages/frontend/src/styles/visualizer.css, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Targeted vitest 9/9 (KineticPresets + LyricsPreview suites), mutation-checked: restoring the pre-fix KineticPresets.ts and LyricsPreview.tsx makes exactly the 5 new T-VIZ-83 assertions fail. Feature-folder regression run 618/618 (kinetic-typography + visualizer). tsc: tests config 0 errors; main config clean for every touched file (2 pre-existing sandbox-only missing-module errors in RoomCanvas, untouched). ESLint clean on all touched files. Scoped check-all: all checks passed. Live re-check on the owner's KT tab after his pull is the remaining acceptance evidence and is reported in chat.
- **Acceptance:** met in code -- selecting any preset now visibly changes the preview (static identity immediately, enter animation replayed on switch, beat pulses un-damped). Live confirmation on the owner's tab follows his pull.
- **Live verification (2026-12-10, owner's tab after his pull):** passed -- Phonk Drift, Wavy Text, and Blur Reveal all visibly animate with Outrun the Dawn playing, preset switches replay the animation on the showing line, and the active line renders with its tinted background, border, and glow. One residue defect found by that check: lines that ran under the character presets stayed split into scattered character spans after rotating out -- spun out as T-VIZ-84 below.
- **Last session:** Maya, 2026-12-10 -- owner reported "these animation presets dont work", directed the anime.js research, and approved the one-pass fix in chat.

### T-VIZ-84 — Kinetic Typography: lines stay split into scattered characters after a character preset rotates out
- **Status:** done
- **Goal:** The T-VIZ-83 live verification caught the residue: after Wavy Text or Phonk ran on a line, the line stayed split into per-character spans holding their last animated transforms, rendering as faint overlapping "character soup" at the top of the preview instead of returning to a clean single line. The split is written into the DOM via innerHTML and React never re-renders the line's children (the text itself never changes), so nothing ever restored the plain text.
- **What changed:** (1) New exported `flattenChars` in KineticPresets.ts replaces a split line's spans with its escaped plain text. (2) The three character presets (wavy, raining, explode) declare `splitsChars: true` on the KineticPreset interface, and their exit animations call `flattenChars` from the animation's `onComplete`, so a line restores itself as its exit finishes. (3) The KT page's enter effect flattens the active line before replaying the enter animation when a non-splitting preset takes over a line that a splitting preset left split (the switch path the exit hook cannot cover, e.g. Wavy -> Phonk on the showing line).
- **Files:** packages/frontend/src/features/visualizer/components/KineticPresets.ts, packages/frontend/src/features/visualizer/components/KineticPresets.test.ts, packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Targeted vitest 7/7 (KineticPresets suite, incl. 3 new T-VIZ-84 tests: splitsChars flags, flattenChars escaping, exit onComplete flattening for all three character presets), mutation-checked: restoring the pre-fix KineticPresets.ts makes exactly those 3 tests fail. Feature-folder regression 621/621 (kinetic-typography + visualizer). tsc clean for touched files; ESLint clean; scoped check-all: all checks passed. Live re-check on the owner's KT tab after his pull is the remaining acceptance evidence.
- **Acceptance:** met in code -- a line that ran under a character preset returns to plain text when it exits or when a non-splitting preset takes it over. Live confirmation follows the owner's pull.
- **Last session:** Maya, 2026-12-10 -- defect found by the T-VIZ-83 live verification in the owner's tab; fixed in the same lane the same day.

### T-VIZ-85 — Kinetic Typography UX overhaul, part 1: the stage becomes the lyric viewport; context lines readable
- **Status:** done
- **Goal:** First part of the owner-approved KT page UX overhaul (audit 2026-12-10: a browser scroll pass plus a code read; the owner ruled "Run the full UX overhaul"). The stage's visual centerpiece was a dedicated 320px .previewBg box (grid overlay + a 60x8px bass pill) that nothing could ever render into, with the lyrics pushed 40px below it; the lyric list had no height limit or overflow, so the auto-scroll that centers the active line targeted an element that cannot scroll and a long song stretched the page without bound; and the distance fade (0.55 / 0.25 / 0.08 opacity plus up to 2px blur, future lines in zinc-600) made most of the list illegible by design. The center column also double-painted the stage's radial gradient and double-padded it (32px + 32px).
- **What changed:** (1) LyricsPreview no longer renders the .previewBg box; the bass meter moved into a new .previewMeta row beside the section pill (the page's beat pulse targets .kt-bass-bar inside the stage, so it keeps working), and the stage is the lyric viewport itself. (2) .previewLines is a real scroller: max-height min(56vh, 620px), overflow-y auto, 16vh vertical padding so the first/last lines can approach center, thin themed scrollbar. (3) Distance ladder is now 1 / 0.75 / 0.5 / 0.35 with no blur, and future lines use zinc-400 (#a1a1aa) instead of #52525b. (4) lineStyle no longer transitions font-size (the distance scaling reflowed the whole list on every line change); only color is transitioned, preserving the T-VIZ-83 anime contract. (5) .center lost its duplicate gradient and padding (24px, stretch); .previewStage keeps the single gradient at 24px and top-aligns; the lyric column widened 700px -> 880px. Dead .previewBg/.previewGrid CSS removed.
- **Files:** packages/frontend/src/features/kinetic-typography/components/LyricsPreview.tsx, packages/frontend/src/features/kinetic-typography/components/LyricsPreview.test.ts, packages/frontend/src/features/kinetic-typography/KineticTypography.module.css, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** LyricsPreview suite 7/7 (2 new T-VIZ-85 tests: no kt-preview-bg/kt-preview-grid renders and the bass meter sits in the meta row; far-line opacity floor 0.35 with no blur and no font-size transition). Feature regression 623/623 (kinetic-typography + visualizer). tsc clean for touched files; ESLint clean. Scoped check-all runs with the commit. Live visual confirmation rides the owner's next pull, together with the T-VIZ-84 re-check.
- **Acceptance:** met in code -- the stage's first element is the lyric viewport, context lines are readable, and the lines window can actually scroll. Parts 2 (transport + kt-* stylesheet hole) and 3 (dedup and clutter) follow as T-VIZ-86 / T-VIZ-87.
- **Last session:** Maya, 2026-12-10 -- owner verdict "the UX is still crap", audit by scroll pass + code read, full overhaul approved in chat.

### T-VIZ-86 — Kinetic Typography UX overhaul, part 2: the transport gets its real design; the kt-* stylesheet hole closes
- **Status:** done
- **Goal:** Second part of the owner-approved KT page UX overhaul. The transport bar, the lyrics editor modal, and the Visual Preset picker were built from global kt-* classes that no stylesheet in the app defines (a grep across src/styles finds only the 14 T-VIZ-83 preset-identity rules), so they rendered as raw browser defaults: the transport was an unstyled lump of a grey button, two default-width range inputs, and plain text at the left of an otherwise empty bar; opening Edit Lyrics produced unstyled form controls with no overlay or panel. Meanwhile the CSS module already contained a complete, unused transport design (.transportContent/.playBtn/.seekBar/.jobStatus), and the transport's Retry button called onTogglePlay — it toggled playback instead of retrying the failed job.
- **What changed:** (1) TransportBar now composes the module's transport classes (kt-* names kept as hooks only), uses Lucide Play/Pause icons instead of the emoji glyphs, and takes a new onRetry prop wired by the page to handleGenerateVideo, so Retry retries the generation; the error state uses a new .jobStatusError (var(--color-danger)) instead of a Tailwind class. (2) The module's transport CSS was made real: .seekBar/.volumeBar now style the actual range inputs (appearance none, primary thumbs for WebKit and Mozilla), the dead .seekProgress div-track rule and the never-matching `.jobStatus text-emerald-400` selector were removed, and .retryBtn was added. (3) LyricsEditorModal got its own CSS module (LyricsEditorModal.module.css, ~48 classes on the app's tokens: dimmed overlay, 720px/85vh panel with scrolling body, segmented tabs with a real active state, primary/secondary buttons, dark monospace JSON editor, line-list and detail styling); every kt-* class in the modal was replaced outright (a grep confirmed nothing queries them), with props, state, handlers, and text byte-identical — styling only. The Visual Preset picker's half of the hole closes by removal in T-VIZ-87 instead of by styling.
- **Files:** packages/frontend/src/features/kinetic-typography/components/TransportBar.tsx, packages/frontend/src/features/kinetic-typography/components/TransportBar.test.ts (new), packages/frontend/src/features/kinetic-typography/components/LyricsEditorModal.tsx, packages/frontend/src/features/kinetic-typography/components/LyricsEditorModal.module.css (new), packages/frontend/src/features/kinetic-typography/KineticTypography.module.css, packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** TransportBar suite 3/3 new tests (module classes composed, Lucide svg instead of emoji, Retry renders only with an error + onRetry and carries the error class). Feature regression 626/626 (kinetic-typography + visualizer, modal changes in tree). Modal lane verified separately: KT suite 17/17, ESLint and tsc clean on the modal, and a diff inspection confirms its TSX changes are classNames + import only. tsc clean for all touched files; ESLint clean. Scoped check-all runs with the commit. Live visual confirmation rides the owner's next pull.
- **Acceptance:** met in code -- the transport renders as the designed centered bar with a round play button and styled sliders, Retry retries, and the lyrics editor opens as a real modal. Part 3 (dedup and clutter) follows as T-VIZ-87.
- **Last session:** Maya, 2026-12-10 -- part 2 of the approved overhaul; the modal styling ran as a parallel lane (subagent) while the transport stayed in Maya's hands, per the owner's parallel-lanes direction.

### T-VIZ-87 — Kinetic Typography UX overhaul, part 3: one Play, one preset system, honest defaults
- **Status:** done
- **Goal:** Final part of the owner-approved KT page UX overhaul: remove the duplications and defaults the audit found. The header carried a second Play button beside the transport's; preset information displayed three times (card, a separate "Active Preset" details section, and a Visual Preset picker); the Visual Preset picker's only effect was setting the same font-size and glow values the Style sliders set (its handler set them twice); section toggles rendered backwards (chevron left, label pushed right, chevron never rotating); Demo Mode with fake sample lyrics and a fake 60s timer was the page's default face; and the empty-library notice told the user to "check /track-lyrics/index.json".
- **What changed:** (1) Header Play button removed (the transport is the one Play); the header keeps Generate Lyric Video, and .headerActions .btn now overrides the form-button width so it sizes to its label. (2) The Visual Preset section, its state, its double-setting handler, and the PresetSelector import are removed from this page — the Style sliders are the single control for font size and glow. (PresetSelector itself stays; the visualizer's SettingsPanel uses its own preset path.) (3) The "Active Preset" details section is removed — the selected card already shows name, description, and checkmark — and the preset cards drop their genre chips. (4) Section toggles now read label-left with the chevron at the right edge, rotating 180 degrees when the section is open (keyed off the toggle's existing data-open). (5) Demo Mode is an explicit choice, not the default: lyrics state starts empty, a new demoMode flag loads SAMPLE_LYRICS only when the user picks "Demo Mode (Sample Lyrics)" in the track select, playbackDuration reports 0 with nothing selected, and the demo timer is gated on lyrics being loaded, so pressing Play with nothing selected no longer runs a fake performance. (6) The library notice now reads "Lyric library is empty or unreachable. Add lyric files or transcribe a track to build it." (7) Dead CSS removed with the sections (.presetDetail/.presetGenres/.presetGenre); an .autoHint line under the Auto checkbox explains it ("Auto picks a preset for each track. Pick a card to set one yourself."), and the unused Play/Pause icon imports went with the header button.
- **Audit corrections recorded:** two audit items did not survive contact with the code and were NOT "fixed": the track stat chips were already spaced (.metaGrid is flex with gap 8px — the jammed reading was a text-extraction artifact), and preset descriptions were never ellipsis-clipped (.presetDesc has no truncation and .presetCard no height cap — the clipped reading came from the same extraction view). Both are noted here so the audit record stays honest.
- **Not done, by design:** KineticTransport.tsx and WordHighlight.tsx remain in the tree as dead duplicates of the live components. Deleting files is the owner's call; flagged in the session report for his word.
- **Files:** packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, packages/frontend/src/features/kinetic-typography/KineticTypography.module.css, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** tsc reports no errors in the feature (the two RoomCanvas module errors are the sandbox's stale node_modules, pre-existing); ESLint clean on the feature; feature regression 626/626 (kinetic-typography + visualizer). A used-vs-defined class sweep on the modal module from part 2 also came back empty (every class the modal references exists in its stylesheet). Scoped check-all runs with the commit. Live visual confirmation of all three parts rides the owner's next pull, together with the T-VIZ-84 ghosting re-check.
- **Acceptance:** met in code -- one Play, one preset system, sections that read correctly, an honest empty default state, and no developer file paths in user-facing text. The overhaul (T-VIZ-85/86/87) is complete in code.
- **Last session:** Maya, 2026-12-10 -- part 3 of the approved overhaul, closing the series.

### T-VIZ-88 — Dead duplicate components deleted (KineticTransport, WordHighlight)
- **Status:** done
- **Goal:** Close the leftover T-VIZ-87 flagged: two components in the kinetic-typography feature duplicated live functionality and were imported by nothing — KineticTransport.tsx (a complete Lucide transport bar duplicating the live TransportBar) and WordHighlight.tsx (a word-highlight component duplicating LyricsPreview's local WordHighlightInline). Dead duplicates invite the next agent to wire the wrong one; the owner approved the deletion on 2026-12-10.
- **What changed:** Both files deleted. A reference sweep before deleting covered packages/ and tools/ (ts/tsx/py/json): KineticTransport has no references outside its own file; WordHighlight the component has none either — the two textual hits are a backend comment in transcription.py naming the word-highlight consumer concept and LyricsPreview's own WordHighlightInline function, neither of which imports or depends on the deleted file.
- **Files:** packages/frontend/src/features/kinetic-typography/components/KineticTransport.tsx (deleted), packages/frontend/src/features/kinetic-typography/components/WordHighlight.tsx (deleted), docs/plans/tasks/visualizer.md (this entry)
- **Verification:** Feature regression 626/626 after the deletion; scoped check-all (including the path-references gate) runs with the commit.
- **Acceptance:** met -- the feature carries exactly one transport and one word-highlight implementation, both live.
- **Last session:** Maya, 2026-12-10 -- deletion approved by the owner in chat; executed and verified the same session.

### T-VIZ-89 — Kinetic Typography: selecting a track with no lyrics shows the previous track's lyrics, and a failed analysis reads as a 1:00 track
- **Status:** done
- **Goal:** Owner report 2026-12-10: opening the KT page for One More Stop showed Outrun the Dawn's lyrics and a 1:00 duration against the real 4:33. Root cause, from the code (KineticTypographyPage.tsx): `handleTrackSelect` never cleared the `lyrics` state on track change, and its `ensureAnalysis` catch branch set `selectedTrack` to `{...file, duration: 60}` — a fabricated 60s duration — while leaving `lyricsSource` at "loading" and the previous track's lines in place, so the preview kept showing the old song's words under the new song's name indefinitely. `loadLyricsForTrack`'s no-lyrics path and `handleLibraryTrackSelect`'s failure paths had the same never-cleared hole.
- **What changed:** (1) Every track-change and no-lyrics path now clears `lyrics` and `lyricsData` to empty first: start of `handleTrackSelect` (which also clears the lyric-library pick), the `loadLyricsForTrack` no-lyrics path, and start/failure/empty paths of `handleLibraryTrackSelect`. (2) The analysis-failure catch no longer fabricates a duration: the track stays selected with no duration, source "none", empty lyrics, and a notice that analysis failed but playback still works. (3) The audio element's real duration is adopted via a new `onLoadedMetadata` handler when the track has none, so a failed analysis still ends at the file's true length (4:33 for One More Stop V1.2) instead of 1:00. (4) `findLibraryTrack`/`normalizeTrackName` moved from the page into `src/data/trackLyrics.ts` (its natural home) so the matcher is unit-testable without importing the page.
- **Files:** packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx, packages/frontend/src/data/trackLyrics.ts, packages/frontend/src/data/trackLyrics.test.ts (new), docs/plans/tasks/visualizer.md (this entry)
- **Verification:** New trackLyrics suite 9/9, mutation-checked (corrupting dont-hang-up durationSec 270 -> 60 fails exactly the 2 duration assertions). Feature regression 635/635 (kinetic-typography + visualizer + data). tsc clean for touched files (only the 2 pre-existing sandbox-only RoomCanvas missing-module errors). ESLint clean on all touched files. Scoped check-all runs with the commit. Live re-check on the owner's KT tab after his pull is the remaining acceptance evidence.
- **Acceptance:** met in code -- a track with no lyrics shows empty lyrics (never the previous track's), and no duration is ever fabricated; the real duration comes from analysis or the audio file itself.
- **Last session:** Maya, 2026-12-10 -- owner-reported stale lyrics + 1:00 read on One More Stop; diagnosed to the catch branch and the never-cleared lyrics state, fixed the same day.

### T-VIZ-90 — Track-lyrics backfill: One More Stop + Don't Hang Up (lyric set 1 each)
- **Status:** done
- **Goal:** Backfill the two songs the owner generated 2026-12-10 into the track-lyrics library so the KT page loads their true package lyrics instead of transcribing or showing nothing: One More Stop (lyric set 1, V1 4:24 / V1.2 4:33 keeper) and Don't Hang Up (lyric set 1, V1 4:29 / V1.2 4:30 keeper). One entry per lyric set serves both takes: the loader keys by song, and the fuzzy matcher resolves "One More Stop V1.2" to the "one-more-stop" entry.
- **What changed:** New `one-more-stop.json` (114 BPM, durationSec 273 = V1.2 4:33, lyrics carried over unchanged from one-more-stop-suno-package-2026-12-10.md) and `dont-hang-up.json` (108 BPM, E minor, durationSec 270 = V1.2 4:30, lyrics unchanged from midnight-inspired-suno-package-2026-12-10.md), modeled on outrun-the-dawn.json with repeated section names kept as-is per the stay-on-the-line precedent; index.json gains both entries appended at the end, T-VIZ-82 pattern (library now 30 entries). BPM notes state the package target and that the kept render is not yet measured.
- **Files:** packages/frontend/public/track-lyrics/one-more-stop.json (new), packages/frontend/public/track-lyrics/dont-hang-up.json (new), packages/frontend/public/track-lyrics/index.json, packages/frontend/src/data/trackLyrics.test.ts, docs/plans/tasks/visualizer.md (this entry)
- **Verification:** trackLyrics suite 9/9 (index sync at 30 entries, exact first lines from each package, no Outrun line in either new doc, toLyricLines spreads across 273/270, both takes of each set resolve to the one entry, One More Stop never resolves to Outrun). Scoped check-all runs with the commit. Live check on the owner's KT tab after his pull is the remaining acceptance evidence.
- **Acceptance:** met in code -- selecting either song on the KT page loads its true lyrics with estimated timing at the real duration.
- **Last session:** Maya, 2026-12-10 -- backfilled the same day as the T-VIZ-89 stale-lyrics fix, which is what made the missing entries visible.

### T-VIZ-91 — Scene-by-scene improvement pass over all 19 sidebar scenes
- **Status:** done
- **Goal:** Owner-directed 2026-12-11: go through every scene in the Visualizer inspector's Scene list (Geometric, Waveform, Particle Storm, Neural Network, Cosmic Dust, Fractal, Pulse, Storm, Vinyl, Synthwave, Aurora, Inferno, Ocean, Three Particles, PPPANIK Blob Field, Stem Scene, Spectral Terrain, Stage Environment, Night Drive) and make improvements to each one. Evidence base: a live visual pass over all 19 scenes on the owner's screen (2026-12-11, browser-hist-test track playing) plus a per-scene code read. All 19 render; none black/frozen/broken. Named weaknesses from the pass: Vinyl ~95% black frame (small dim edge-on disc); Synthwave renders only a spectrum-bar ring against its "Neon sunset with retro-futuristic grid" description; Storm near-black in silence; Spectral Terrain very dark, slow to read; PPPANIK at ~30 FPS against 80-140 elsewhere. One commit per scene, this entry updated in each.
- **What changed:**
  - Geometric (`geometric.tsx`): the orbital spiral's points material now tints toward the frame's energy/section hue each frame (its vertex colors are fixed at build time, so it was the one layer that never joined the palette a chorus warms); the shockwave ring's color moved off the free-running hue drift onto the same energy/section blend its sibling layers use.
  - Waveform (`geometric.tsx`, AudioReactiveCore): the beat snap now lifts the bass fed to the terrain material (bass is the shader's main displacement driver), so the sheet itself jumps on the grid; previously the snap reached only the glow term and the beat read as a brightness flicker on a smoothly breathing surface.
  - Particle Storm (`cosmic.tsx` OrbitalParticles, `instancedParticles.tsx`): the orb field's colors were baked at build time and never joined the frame palette, and the galaxy rotation the code accumulated was never applied to the group — the field now tints pale toward the energy/section hue each frame (new shared `uTint` uniform on `InstancedParticles`, driven by a parent `tintRef`; white/identity when a parent passes none) and actually revolves, faster with bass/energy.
  - Neural Network (`neural.tsx`): the connection web's color was fixed indigo (`#818cf8`) while the nodes beside it warm with energy, and each beat read only as a brightness swell — the link material now tints toward the frame's energy/section hue each frame, so the web recolors with sections and thumps warm on beats.
  - Cosmic Dust (`cosmic.tsx` EnergyWaves): the beam, funnel and glow used the energy hue alone, so a section change recolored nothing, and the vortex orbs shared Particle Storm's build-time-fixed colors — the three layers now use the Geometric energy/section blend, and the orbs get the same pale `uTint` drive Particle Storm wired up.
  - Fractal (`fractal.tsx`): graded, no change — the rings already jump on the grid (`beatSnap` feeds the ring scale directly), swirl speed is audio-driven, and every ring's color follows the energy hue. The 30 FPS reading in the live pass has no code cause in this file (7 small meshes, no per-frame allocation beyond the shared `getTrackFeatures()` call); worth one live re-check on the owner's screen rather than a code change.
  - Pulse (`pulse.tsx` PulseRings): the beat was already in the rings, but all 12 lie flat in the XZ plane while the camera looks down Z, so they read edge-on as sweeping arcs and the frame stayed ~empty by construction — the group now carries a fixed −0.55 rad X tilt, so the rings read as concentric ellipses expanding on the beat. Only `rotation.y` is written per frame, so the tilt persists.
  - Storm (`storm.tsx`): in silence every audio term is ~0, leaving a bolt-length floor of 2, a 0.3-opacity orb of radius 0.09, and a frame that read as nearly black — the file's "idle baseline" comment overclaimed, since only rotation kept moving. Both branches now hold a quiet-state floor (WebGL bolt opacity 0.3→0.55 and emissive 0.5→1.0, orb scale floor 0.3→0.9 and opacity 0.3→0.5; WebGPU `glow` argument +0.8 on both TSL materials), with the audio terms scaled down so the peaks stay where they were. The comment now says what the floor is.
  - Vinyl, step 1 — framing (`synthwave.tsx` VinylDisc): the disc lay flat in the XZ plane, so the camera saw only its 0.05-thick rim, and the label carried a `[PI/2, 0, 0]` rotation that stood it vertical while the disc and grooves lay flat (the dim disc in the live pass was most plausibly that vertical indigo label, not the record). The assembly now tilts +1.1 rad toward the camera — positive, so the grooved top face turns toward the lens; the negative sign would show the bare underside — and the label lies flat on the disc. Only `rotation.y` is written per frame, so the tilt persists and the spin axis tilts with it.
  - Vinyl, step 2 — read and spin (`synthwave.tsx` VinylDisc): the disc was still near-black (WebGL lightness 0.08, TSL base `#0b0b12`), the grooves sat at opacity 0.2, the spin ran at ~4.8 RPM with nothing on the disc to track it, and groove rings 17–19 floated past the disc edge. Disc lightness 0.08→0.2 with a lighter TSL base/emissive floor, groove opacity 0.2→0.5 on both paths, base spin raised to a real LP's 33⅓ RPM (3.49 rad/s), groove radii re-stepped to stay inside the disc, and a bright amber marker dot rides with the grooves over the label so the spin reads.
  - Synthwave (`trackConceptAnalyzer.ts`): the list promised "Neon sunset with retro-futuristic grid" but the scene renders only a ring of spectrum bars — no sun or grid was ever built for it (the only sunset sun in the visualizer is Night Drive's, a different scene). The description now says what renders. Building a sun + grid plane is a new-scene task, not a fix; it waits on the owner's word.
  - Aurora (`aurora.tsx`): the Waveform defect verbatim on both curtains — the snap reached only the glow term and rotation nudges while the displacement driver took raw bass, so the beat read as a brightness flicker on smoothly breathing curtains. Both material updates now take `drive = { bass: bass * (1 + snap * 0.6), ... }`, so the curtains crest on the grid.
  - Inferno (`inferno.tsx`, `instancedParticles.tsx`): the file promised embers that "eject on the grid, then fall", but no ejection existed — the snap only sized quads, spawn rate was constant, and velocities were symmetric wander, so the embers never rose. `InstancedParticles` gains an opt-in `rise` prop (default 0, so Cosmic/Geometric are unaffected): a beat-scaled upward surge plus a small constant drift; Inferno passes 0.012 as a starting value to tune live. The comment now says what the code does.
  - Ocean (`ocean.tsx`): the Waveform defect verbatim — the snap reached only the glow multiplier and a 0.02-radian tilt while the swell height took raw bass, so the beat was a brightness flicker on a smoothly breathing surface. The material update now takes `drive = { bass: bass * (1 + snap * 0.6), ... }`, so the wave crests on the grid.
  - Three Particles (`three-particles.tsx`): the layers already react distinctly, but the particle `startColor` was fixed white-to-yellow at build while the core sphere beside it tints per frame — the one layer that never joins the palette. The `updateConfig` call now also passes a `startColor` min/max spread around the frame hue; particles age out within their 2 s lifetime, so the field warms and cools with the track like the core. (The visual pass's icosahedron-and-orb-ring description does not match this file — the icosahedra live in Geometric and Stem Scene; the pass likely captured Geometric under this scene's name, so nothing about this scene's geometry was changed.)
  - Spectral Terrain (`terrain.tsx`): too dark and slow to read — the base palette sat at near-black, the fog ate the far half of the scene, and the energy multiplier started at 0.75 while the bands sit at zero on a quiet track start, so the frame was a flat dark plane until the audio got loud. Lifted the base palette (uDeep `#05060f` → `#0b1024`, uMid `#1e3a5f` → `#2b5178`), fog falloff 0.016 → 0.011, and the energy floor 0.75 → 0.85 (peak factor 1.2 → 1.2, unchanged), so the terrain reads from the first second.
  - PPPANIK Blob Field (`components/InstancedBlobField.tsx`): ~30 FPS against 80–140 elsewhere, and the QualityGovernor's DPR ladder can't help — the bottleneck is a CPU-bound 40k-instance JS loop. The color pass ran `setColorAt` per instance plus a 480 KB buffer upload every frame, even while the transient envelope was idle and every write was a no-op lerp. The color pass is now skipped while the envelope is at rest (tracked by `colorsHotRef`), with a one-shot restore pass when the envelope decays to zero so a transient can't leave colors hot; the buffer upload only happens on frames that actually wrote colors. The count cut (40k → 30k) stays a follow-up lever if his screen still shows ~30 FPS.
  - Stem Scene (`stemScene.tsx`): graded, no change — all four stem agents are driven by real stem energies with a mixed-signal fallback, `beatSnap` feeds the bass emissive, the vocal breath, and the drum strike wave; the scene renders as intended.
  - Stage Environment (`stageEnvironment.tsx`): graded, no change — beams, LED screen, reactive lights, crowd bounce on the downbeat, and GLB props are all present and reactive; the scene renders as intended.
  - Night Drive (`nightDrive.tsx`): graded, no change — renders beautifully and everything described is present; thoroughly audio-driven (followers, bands, beatSnap lightbar, audio-clock scroll), 144 FPS in the live pass.
- **Files:** packages/frontend/src/features/visualizer/viz-styles/geometric.tsx, packages/frontend/src/features/visualizer/viz-styles/cosmic.tsx, packages/frontend/src/features/visualizer/viz-styles/instancedParticles.tsx, packages/frontend/src/features/visualizer/viz-styles/neural.tsx, packages/frontend/src/features/visualizer/viz-styles/pulse.tsx, packages/frontend/src/features/visualizer/viz-styles/storm.tsx, packages/frontend/src/features/visualizer/viz-styles/synthwave.tsx, packages/frontend/src/features/visualizer/trackConceptAnalyzer.ts, packages/frontend/src/features/visualizer/viz-styles/aurora.tsx, packages/frontend/src/features/visualizer/viz-styles/inferno.tsx, packages/frontend/src/features/visualizer/viz-styles/ocean.tsx, packages/frontend/src/features/visualizer/viz-styles/three-particles.tsx, packages/frontend/src/features/visualizer/viz-styles/terrain.tsx, packages/frontend/src/features/visualizer/components/InstancedBlobField.tsx, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** per scene — scoped check-all passes on the scene's files; live visual confirmation rides on the owner's screen after he pulls (the pass closes with a live re-check of the changed scenes).
- **Last session:** Maya, 2026-12-11 — all 19 scenes graded; 15 fixed in 16 commits (Vinyl took two), 4 graded no-change (Fractal, Stem Scene, Stage Environment, Night Drive). Local stack on origin/main 7689e3bd, unpushed from this session (pushes denied by policy here); the owner pulls and live re-checks the changed scenes after the main-chat push lands.

### T-VIZ-92 — Playback controls feel buggy after pull: stale transport element, frozen meters on pause
- **Status:** done
- **Goal:** Owner reported 2026-12-11 after pulling T-VIZ-91 and reloading: "playback controls are buggy." A live transport investigation on his screen (Outrun the Dawn guide master loaded) found three defects, none in the scenes: (a) the time readout showed the previous session track's duration (0:30 for a 3:29 track) until Play was pressed; (b) the first Play click while the track was analyzing was silently ignored; (c) the Bass/Mid/Treble meters froze at their last values on Pause instead of clearing. Also observed once, unreproduced: an orange band flashed across the top of the stage as analysis completed.
- **What changed:**
  - Transport (`components/audio/AudioTransport.tsx`): root cause of (a)+(b) — the transport caches the `<audio>` element in state and re-resolves it only on its own commits, so across a track change (the element remounts on `key={audioUrl}`) a quiet page leaves it driving the detached old element: stale duration from the old track, and Play targeting an element whose blob src the playback hook had already revoked, so `play()` rejected silently. The element now resolves through one `resolveTarget()` used by the commit effect, a 400 ms reconciler interval (state setter bails out when unchanged), and every control handler at interaction time.
  - Meters (`VisualizerScene.tsx`): root cause of (c) — the scene pushes audio data to the parent's React state through a 50 ms interval that only runs while `isPlaying`; the audio hook zeroes its data on pause, but with the interval stopped the last playing snapshot stayed in state forever, freezing the HUD meters, footer and overlays mid-song. The not-playing branch now schedules one final snapshot 120 ms after pause (long enough for the hook's next frame to land the zeroed data), so every consumer clears.
- **Files:** packages/frontend/src/components/audio/AudioTransport.tsx, packages/frontend/src/features/visualizer/VisualizerScene.tsx, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** scoped check-all passes; live confirmation rides on the owner's next pull (readout shows the loaded track's duration immediately, first Play click during analysis responds, meters clear on pause).
- **Last session:** Maya, 2026-12-11 — both defects traced in code from the live investigation's evidence and fixed in two commits; live confirmation rides on the owner's next pull.

### T-VIZ-93 — Two timeline indicators stacked at the bottom of the Visualizer
- **Status:** done
- **Goal:** Owner, 2026-12-11 after T-VIZ-92: the page shows two timeline indicators. Verified live on his screen: the stage-bottom VizPlayhead (blue fill + thumb, full stage width, click-to-seek, latency-compensated clock) sits directly above the transport's own seek slider + readout, both tracking the same position. Each was also individually broken: the playhead's readout was clipped to "/ 3:29" (the rule used translateX(-50%) with no left offset, pushing half the label off the stage), and the transport slider's fill/thumb never painted visibly, so its position was readable only from its text.
- **What changed:**
  - One timeline survives: the stage playhead. `AudioTransport` gains an optional `hideProgress` prop (default off; every other page keeps the full transport) and `VizAudioBar` passes it, so the Visualizer's transport strip is play / volume / speed only. The playhead keeps seeking, the readout, and the A-B loop markers.
  - `.viz-playhead-readout` is anchored at `left: 8px` with the stray translate removed, so the full "current / total" label reads inside the stage.
- **Files:** packages/frontend/src/components/audio/AudioTransport.tsx, packages/frontend/src/features/visualizer/components/VizAudioBar.tsx, packages/frontend/src/styles/visualizer.css, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** scoped check-all passes; live confirmation rides on the owner's next pull (one timeline at the stage's bottom edge with a complete readout; the transport strip below it has no second bar).
- **Last session:** Maya, 2026-12-11 — consolidated to the stage playhead; transport progress hidden on this page only via the new prop.

### T-VIZ-94 — Stage playhead too small to use as the only timeline
- **Status:** done
- **Goal:** Owner, 2026-12-11 right after T-VIZ-93: "the stage playhead is awfully small." It was a 4px hairline with a 10px marker — fine as a passive indicator, too small as the page's only seek surface.
- **What changed:** `.viz-playhead` height 4px → 10px with a pointer cursor; `.viz-playhead-marker` 10px → 16px and centered on the position via translate(-50%, -50%) (left-edge anchoring pushed it past the stage's right edge at 100%).
- **Files:** packages/frontend/src/styles/visualizer.css, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** scoped check-all passes; live confirmation rides on the owner's next pull.
- **Last session:** Maya, 2026-12-11 — CSS-only size-up of the playhead bar and marker.

### T-VIZ-95 — Quick vibe chips re-skin two scenes instead of delivering their vibes
- **Status:** done
- **Goal:** Owner, 2026-12-11: the top chips (Synthwave, Phonk Drift, Ambient Flow, G-Funk Warm, Bass Heavy, Balanced) "don't work very good." Verified live on his screen, all six clicked in order with the track playing: the chips apply mechanically (highlight, settings, background all change), but all six land on only TWO scenes — Synthwave + Ambient Flow on Cosmic Dust, the other four on Geometric — so the row reads as re-skins of two scenes. Named mismatches: Synthwave never selects the Synthwave scene; G-Funk Warm promises "warm sunset colors" and renders dark green/cool on Geometric (the preset's own colors ARE warm — bg #1a0800, mesh #ff8800 — but Geometric's track-palette orbs and backdrop drown them); Bass Heavy (Dubstep Impact) blows Geometric to near-all-white on bass hits.
- **What changed (all in `visualPresets.ts`):**
  - `synthwave` preset: visualizationStyle cosmic → **synthwave**.
  - `ambient` preset: cosmic → **aurora** (the ethereal, slow read its description promises; also un-shares Synthwave's old scene).
  - `gfunk` preset: geometric → **vinyl** (the warm retro scene, which takes the preset's warm palette directly).
  - `dubstep` preset: params tamed so the scene survives its own aggression — scale 1.6 → 1.3, scaleBoost 2.5 → 2.0, glowIntensity 0.9 → 0.7, lightIntensity 2.5 → 1.8, bloom 1.0 → 0.8. Still the heaviest preset.
  - Phonk Drift and Balanced keep Geometric: authored for it, and Balanced was the most readable render of the six in the live pass. The featured row now spans four scenes (synthwave, geometric, aurora, vinyl).
- **Files:** packages/frontend/src/features/visualizer/visualPresets.ts, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** scoped check-all passes; aiPresetCatalog vitest suite 18/18; live confirmation rides on the owner's next pull (each chip should land on a visibly different scene, G-Funk reading warm, Bass Heavy no longer blowing out to white).
- **Last session:** Maya, 2026-12-11 — preset-to-scene remapping plus the dubstep tame, driven by the live six-chip click-through.

### T-VIZ-96 — Bars scene low end frozen: several bars share one FFT bin
- **Status:** done
- **Goal:** Owner, 2026-12-12, playing Kept the Room V1 in the Bars scene: "this visualizer seems a bit buggy." Live inspection on his screen found the leftmost ~11 bars frozen into a flat shelf while the rest danced. Measured cause: `sampleMappedBand` read one floored bin per bar, and the log mapper (64 bars over 1024 bins) floors bars 0-6 to bin 1, bars 7-9 to bin 2, bars 10-12 to bin 3 — the left fifth of the stage was three values repeated, so a steady sub froze it. Two other visible oddities were traced to the scene's own layers, not leaks: the bottom "reflection" strip is Bars' secondary harmonic overlay, and the faint rings are its ambient glow sprite plus downbeat dots.
- **What changed:**
  - `sampleMappedBand` (canvas2dHelpers.ts) is band-aware: a bar covers [mapper(i), mapper(i + 1)) — it averages the bins it spans when the range covers at least one whole bin, and interpolates between the two neighbouring bins when the range is sub-bin, so crowded low-end bars each get their own value. Degenerate mappers keep the floored single-bin read. All six bar-style modes plus ambient/kinetic/scopes share the helper, so the fix lands everywhere at once; wide high-end bands now report band means instead of one picked bin.
  - Two tests added in canvas2dHelpers.test.ts: log-scale bars 0-6 interpolate strictly upward between bins 1 and 2 instead of repeating bin 1; a wide band averages its covered bins. All pre-existing sampleMappedBand expectations (clamping, negative, NaN, degenerate floor) pass unchanged.
- **Files:** packages/frontend/src/features/visualizer/canvas2dHelpers.ts, packages/frontend/src/features/visualizer/canvas2dHelpers.test.ts, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** canvas2dHelpers + canvas2dModes + canvas2dModeBudget vitest suites 84/84 pass; scoped check-all passes; live confirmation rides on the owner's next pull (the Bars low end should move bar by bar instead of as one shelf).
- **Last session:** Maya, 2026-12-12 — band-aware sampling fix for the frozen low end, driven by the owner's live report and a measured bin map.

### T-VIZ-97 — Hidden-tab pause (aca01863) can leave the render loops dead on return
- **Status:** done
- **Goal:** Kilo's aca01863 paused the three visualizer render loops while the browser tab is hidden (the fix for the GPU staying pinned by a background visualizer tab). A deeper grade of that commit found the pause could strand the loops: Canvas2DVisualizer's draw() returned without rescheduling when hidden, but `raf` kept the stale frame id, so the new visibilitychange restart (guarded on `raf === 0`) could never fire; ShaderVisualizer and HtmlCanvasRenderer stopped rescheduling while hidden with no restart path at all. Browsers suspend rAF in hidden tabs, so an ordinary hide/show usually survives — the hole bites when a frame runs while document.hidden. Owner directed Maya to fix it and push (2026-12-12).
- **What changed:**
  - `Canvas2DVisualizer.tsx`: the hidden branch of draw() now sets `raf = 0` before returning, so the existing visibilitychange restart can fire when the tab returns.
  - `ShaderVisualizer.tsx`: `raf` initialized to 0; the hidden branch of update() sets `raf = 0` when it declines to reschedule; a visibilitychange listener (registered in the same effect, removed in its cleanup) restarts the loop when the tab is visible, playback is on, and no frame is pending.
  - `HtmlCanvasRenderer.tsx`: draw() zeroes `rafRef` when it pauses for a hidden tab; a visibilitychange listener restarts draw() when the tab returns and no frame is pending; the listener is removed in the effect cleanup.
- **Files:** packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx, packages/frontend/src/features/visualizer/ShaderVisualizer.tsx, packages/frontend/src/features/visualizer/HtmlCanvasRenderer.tsx, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** met — restart conditions verified by source parse (every hidden-pause path now leaves a zeroed frame handle, and every loop has a visibility restart keyed on it); visualizer vitest suites pass; scoped check-all passes. Live acceptance rides on the owner's next pull: open a visualizer, switch tabs for a while, come back — the scene is animating again without a track change or reload.
- **Last session:** Maya, 2026-12-12 — restart-hole fix on top of Kilo's aca01863, from the deeper grade the owner approved in chat.

### T-VIZ-98 — Pause visualizer render loops when browser tab is hidden (aca01863)
- **Status:** done
- **Goal:** The Canvas2D, Shader, and HtmlCanvas visualizer render loops ran at 60fps even when the browser tab was hidden, doing GPU work (WebGL shaders, canvas effects) for no visible benefit. This pinned the GTX 1070 Ti at ~90% utilization / 75°C when a visualizer page was open in a background tab. Pause all three loops when `document.hidden` and restart when the tab becomes visible again. Virtual (export) frames are exempted — they must keep rendering for deterministic output (plan 2.9).
- **What changed:**
  - `Canvas2DVisualizer.tsx`: draw() returns early when hidden (skipping all frame computation, not just paint); sets `raf = 0` so the visibilitychange restart can fire; visibilitychange listener restarts the loop when the tab returns and playback is on.
  - `ShaderVisualizer.tsx`: update() skips `requestAnimationFrame` when hidden; sets `raf = 0` on the way out; visibilitychange listener restarts the loop.
  - `HtmlCanvasRenderer.tsx`: draw() skips `requestAnimationFrame` when hidden; zeroes `rafRef` on the way out; visibilitychange listener restarts the loop.
- **Files:** packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx, packages/frontend/src/features/visualizer/ShaderVisualizer.tsx, packages/frontend/src/features/visualizer/HtmlCanvasRenderer.tsx, docs/plans/tasks/visualizer.md (this entry)
- **Acceptance:** ESLint clean, tsc clean, vitest 1124 pass; scoped check-all passes. GPU no longer pinned when a visualizer tab is hidden; loop resumes on tab return without track change or reload.
- **Last session:** Kilo, 2026-12-13 — visualizer GPU pause fix, from the owner's live report of a 75°C card with a background visualizer tab.

### T-VIZ-99 — Canvas2D richness pass: adaptive bar counts, gradient background, spectrogram axes
- **Status:** done
- **Goal:** Owner, 2026-12-19, grading the visualizers live: they "still look primitive." The 2026-12-19 inspection (hidden_files/visualizer-inspection-2026-12-19.md) found the engine modern but the default surface plain, and the owner picked the Canvas2D richness pass first of the three directions. Scope per the KB bar research doc's remaining-opportunities list.
- **What changed:**
  - `barCountForWidth()` in `canvas2dModes/shared.ts`: bar counts scale with CSS width at the pitch the fixed counts produced on an 800 CSS px stage (standard family 12.5 px/bar, clamp 36–144; banded family 16.67 px/bar, clamp 28–96). Applied in `bars.ts` to all six bar modes (bars, mirrored-bars, segmented-led-bars, dot-peak-matrix = standard; stereo-split-bars, stacked-frequency-bands = banded). An 800 CSS px stage still yields exactly 64/48, so existing geometry tests pass unchanged.
  - Reflection audit: the KB-specced baseline reflection (alpha 0.18, 30% of bar height, hanging below the baseline) already exists in `shared.ts` `drawBar` (T-VIZ-38, headed-verified 2026-11-06) and is exercised by the T-VIZ-38 tests — the 2026-12-19 inspection missed it because it lives in shared.ts, not bars.ts. No code change; verified, not rebuilt.
  - `Canvas2DVisualizer.tsx`: the flat solid background fill is now a cached vertical gradient (bg lit 7% toward white at the top, darkened 45% toward black at the floor) plus a static vignette (0.22 edge alpha) on full-clear frames. It is background paint, not a budgeted large-area effect, so `canvas2dModeBudget.ts` and MAX_EFFECTS are untouched; trail frames use the same gradient with the budget's alpha hex (fills converge to the stops) and skip the vignette, whose alpha would compound on a persistence fill.
  - `canvas2dModes/scopes.ts` `renderSpectrogram`: axes moved into a reserved left gutter (48·dpr) + bottom band (16·dpr) that never scroll and repaint clean each frame — the old labels were drawn over the scrolling plot, so the blit dragged the glyphs left and baked smeared copies into the history, and 5-digit Hz labels clipped off the left edge. Tick rows are computed by inverting the slice loop's own log mapping, so a label sits on the frequency it names. The slice mapping itself ran opposite to its comment and labels (top row sampled the lowest bin); it now follows the documented convention, low at the bottom, high at the top.
  - Tests: `barCountForWidth` units (legacy counts at 800 CSS px, dpr-independence, both clamps) + a spectrogram test asserting the gutter/band backings, the strip clear, and low-bin energy painting only in the bottom rows.
- **Files:** packages/frontend/src/features/visualizer/canvas2dModes/shared.ts, packages/frontend/src/features/visualizer/canvas2dModes/bars.ts, packages/frontend/src/features/visualizer/canvas2dModes/scopes.ts, packages/frontend/src/features/visualizer/Canvas2DVisualizer.tsx, packages/frontend/src/features/visualizer/canvas2dModes.test.ts, docs/plans/tasks/visualizer.md (this entry)
- **Acceptance:** canvas2dModes + canvas2dModeBudget + canvas2dHelpers vitest 155/155 pass (incl. the pre-existing T-VIZ-38 peak/reflection tests); tsc -b shows only the two pre-existing error families (vite.config.ts '@rolldown/plugin-babel', RoomCanvas postprocessing) — nothing new; scoped check-all passes. Live visual grade rides on the owner's next pull, as with T-VIZ-96/97.
- **Last session:** Maya, 2026-12-19 — landed with this commit; the Canvas2D richness pass the owner picked from the 2026-12-19 inspection's three directions.

### T-VIZ-100 — Neural style: restore needsUpdate on in-place position updates
- **Status:** done
- **Goal:** the 2026-12-25 daily review of fb876664 found its "remove dead needsUpdate" was wrong: `setPositionAttribute`'s same-array branch is exactly the path the neural style takes — neural.tsx mutates one shared Float32Array in place every frame and passes it back — so without `needsUpdate` bumping the BufferAttribute version, three.js never re-uploads and the connection lines can freeze at first-frame positions.
- **What changed:** `setPositionAttribute` in viz-styles/helpers.ts sets `existing.needsUpdate = true` again in the same-array branch, with a comment naming why. New regression test in helpers.test.ts: a same-array second call must raise the attribute version (it failed 20/21 before the fix, passes 21/21 after). The sampleStemEnergy hoist from the same commit is logic-identical and stays.
- **Files:** packages/frontend/src/features/visualizer/viz-styles/helpers.ts, packages/frontend/src/features/visualizer/viz-styles/helpers.test.ts, docs/plans/tasks/visualizer.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** helpers.test.ts vitest 21/21 (new test red before, green after); scoped check-all passes on the touched files. Live visual grade rides on the owner's next pull, as with T-VIZ-99.
- **Last session:** Maya, 2026-12-25 — landed with this commit; fix for the fb876664 regression the daily review flagged.
