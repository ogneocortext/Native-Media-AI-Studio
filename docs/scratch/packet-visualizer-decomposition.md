# Packet: Decompose Visualizer.tsx — the last >1,000-line visualizer file

Status: SPEC DRAFT — owner to mark READY TO FIRE. Lane suggestion: Devin (landed both prior splits; knows the seams).

## Owner-readable head

What this does: `Visualizer.tsx` (1,357 lines) — the visualizer's orchestrator component — gets decomposed into a page component plus extracted hooks and presentational components, in three independently committable slices. What stays identical: every behavior, every prop contract with children, every rendered pixel. What changes: where the code lives. Why: it is the last file over 1,000 lines in `features/visualizer/` and the only one needing real decomposition rather than a data move. What happens when it runs: three small commits (one per slice), type-check + vitest + lint quoted after each, and a browser smoke pass of the visualizer page at the end.

## Fixed inputs

- File: `packages/frontend/src/features/visualizer/Visualizer.tsx` (1,357 lines).
- Verified structure:
  - ~lines 32–250: imports + props.
  - ~lines 253–765: component body — refs/state/effects/handlers (~500 lines). Notable clusters: stage-chrome auto-hide (`chromePinned`, `chromeVisible`, `chromeIdleTimer`, `revealStageChrome` ~284–320), inspector drawer state (`inspectorOpen`, `inspectorTab`, `toggleOverlay`, `openOverlay`, outside-click effect ~287–370), audio element refs + retry listener (~405–435), `proMixerStems` memo (~394), storyboard/storyState memos (~442–455), `handleCanvasCreated` (~477–495), `handleAnalyzeTrack` (~644–728).
  - ~lines 766–1386: JSX — topbar+toolbar (~856–941), `AnimationDemo`, `TheatreStudioPanel` (~943–991), `.viz-content` (~992–1346) containing the always-mounted `Canvas`/`VisualizerScene` subtree (~1029–1189), `KineticLyricOverlay` (~1190), and the `VizInspector` `panels={{...}}` object (~1267–1345, ~80 lines of tab JSX), then `VizAudioBar`, `VizFooter`.
- Rules: D82 line endings; ASCII punctuation in new source comments where the file's neighbors use it (the file already contains em-dashes — match surrounding style, do not mass-convert); no behavior changes; props threading is expected and acceptable.
- Gates from `packages/frontend/`: `npm run type-check`, `npx vitest run` (full unit suite is ~50 files/1k tests — run it once at the end, and `vitest run src/features/visualizer` per slice if faster), `npx eslint` on touched files, `npx prettier --check`.

## Slice 1 — `useVisualizerPanels.ts` hook

Extract the chrome + inspector + overlay state cluster into `packages/frontend/src/features/visualizer/useVisualizerPanels.ts`:

- Move: `chromePinned`, `chromeVisible`, `chromeIdleTimer`, `revealStageChrome`, `inspectorOpen`, `inspectorTab`, `postfxEnabled` (if it belongs to this cluster — check coupling; otherwise leave), `openOverlay`, `showTestPanel`, `toggleOverlay`, `setInspectorOpen`, `setInspectorTab`, and the effects that serve them (outside-mousedown ~345, `viz-audio-ctx-retry` listener ~426–435 if panel-scoped).
- Return a single object the component destructures — match the existing hook style (`useVisualizerState.ts` is the local convention).
- Target: Visualizer.tsx loses ~100–150 lines. Commit 1.

## Slice 2 — `VizInspectorPanels.tsx` component

Extract the `panels={{ scene: ..., tuning: ..., mixer: ..., eq: ..., ai: ... }}` object into `components/VizInspectorPanels.tsx`:

- Props: everything the five tab bodies currently close over (vizParams/setVizParams, colors, demo/kinetic/style/mode/preset/perceptualScale setters, liveAudioData, isPlaying, reactivity triad/gain/focus + handlers, pro-mixer props, stemsMixerState setter, audioElRef/mainGainRef/eqRef/audioCtxRef, currentFilename/currentAnalysisData, preset handlers). Group into a typed props interface — one flat props object is fine; do not invent context.
- `VizInspector` usage becomes `<VizInspectorPanels {...panelProps} />` or `<VizInspector panels={<VizInspectorPanels .../>}>` — whichever matches the existing `VizInspector` API with the smallest diff.
- Target: Visualizer.tsx loses ~80–100 lines. Commit 2.

## Slice 3 — `VisualizerStage.tsx` component

Extract the `.viz-canvas-wrap` contents (empty state, `VizPlayhead`, `AudioFileBrowser`, `UploadPrompt`, the `Canvas` + `QualityGovernorProbe`/`RenderStatsProbe`/`VisualizerScene` subtree, `KineticLyricOverlay`) into `components/VisualizerStage.tsx`:

- This is the largest slice (~200 lines of JSX + the refs it touches: `containerRef`, `liveAudioDataRef`, `lastAudioDataAtRef`, `lastBeatAtRef`, `analyserRef`, `transientRef`, frame-accurate API refs, `adaptiveDpr`/`postfxEnabled` setters). Pass them as props; refs pass by identity, no copying.
- Keep the always-mounted `Canvas` inside this component — the comment at ~1028 documents why it must not unmount; preserve it verbatim.
- Target: Visualizer.tsx lands under ~900 lines. Commit 3.

## Out of scope

- `useVisualizerState.ts`, `Canvas2DVisualizer.tsx`, and all child components — read-only dependencies.
- Any visual, timing, or state-behavior change. If a slice seems to require one, stop and report instead of improvising.
- The 850–950-line borderline files (`useProfessionalMixer`, `VisualizationFX`, `ShaderVisualizer`, `ShaderCanvas`) — separate future packets if they cross 1,000.

## Acceptance (quote all of it)

- After slice 3: `Visualizer.tsx` under 900 lines; new files each under ~400 lines.
- `npm run type-check` — PASS after each slice.
- `npx vitest run src/features/visualizer` — all PASS (count quoted); full `npm run test:unit` once at the end.
- `npx eslint` + `npx prettier --check` on touched files — clean.
- `git diff` review: no logic edits — moves, prop threading, and import lines only.
- Live smoke: load the visualizer page, switch through at least three viz modes, open the inspector drawer tabs (scene/tuning/mixer/eq/ai), confirm chrome auto-hide still works — screenshots or description in the report.
- Three commits, one per slice, conventional messages + `Co-authored-by` trailer. If a concurrent session sweeps staged files into its own commit, report that honestly rather than claiming the hashes.
- Task ledger: add a `T-VIZ-60` entry to `docs/plans/tasks/visualizer.md` in the final commit (status done, files, acceptance, Last session line) — same commit as slice 3 per the AGENTS.md rule.

## Closing explainer (handover rule)

`Visualizer.tsx` was the visualizer's front door doing three jobs at once: remembering which panels are open, deciding what the inspector drawer contains, and laying out the stage. It is now a thin page that asks hooks what the UI state is and renders components that already existed or were extracted verbatim — the stage, the inspector tabs, the chrome. Nothing about how the visualizer looks or behaves changed; the same code runs in smaller rooms. With this, every file in `features/visualizer/` is under 1,000 lines, and the pattern is proven twice over: mechanical moves for data-and-dispatch files, honest decomposition for the orchestrator.
