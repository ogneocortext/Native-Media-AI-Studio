# UX Audit — Creation & Generation Section

**Date:** 2026-12-03
**Scope:** 12 routes under `packages/frontend/src/features/`:
`/create/music-video`, `/create/video`, `/create/3d`, `/create/image`, `/create/typography`,
`/create/music`, `/create/chiptune`, `/create/remix`, `/create/animation`, `/create/unity`,
`/create/hyperframes`, `/create/vst`

**Method:** Read full source of all 12 page orchestrator files plus key supporting
components/hooks. Issues are categorized as **Logic flaws**, **Missing feedback**,
**Unclear empty states**, **Broken handoffs**, **Missing error handling**, **Poor
discoverability**, and **Wizard-specific issues**. Each item has file path, line
numbers, and a concrete recommendation. Priorities: **High** (blocks task completion
or causes data loss/confusion), **Medium** (degrades flow or discoverability),
**Low** (polish).

**Status:** Largely applied 2026-12-03 — pass 1: progress-poll failure surfacing
(Image/Video generation), `fetchWithTimeout` on long submits, music-gen timeout
raised to 10 min (synchronous generation), VST error toasts + dismissible banner,
music-video analyze-step failure card with retry. Pass 2 (same day): H5 chiptune
transport driven by `timeupdate` (interval fallback only for silent preview),
H6 animation export progress bar + cancel, M1 I2V handoff restores the image via
`/output/images/` + dismissible banner (handoff key now consumed on read),
M2 Re-run restores full settings via `nma:videogen:rerun_settings` side table,
M3 lip-sync-no-chorus warning gets "Disable lip-sync and generate",
M4 pollJob timeout is recoverable (Keep waiting / Check Queue), M5 lyrics-load
failure notice, M6 kinetic-typography generate polls `/api/jobs/{id}` with live
status + Retry, M7 music-gen polling capped at 10 min + visibility-gated,
M8 hyperframes composition input (datalist from examples) + render note +
loadStatus-on-mount fix, M9 VST output link via `audioFileUrl()` helper,
L1 unity-control visibility-gated polling, L2 destructive-command ConfirmDialog,
L3 three.js export duration/FPS dialog, L4 texture-error card + retry,
L5 "Loading model weights…" busy label, L6 MIDI-import toast (verify), L7
examples-unavailable note, L8 VST presets "Coming soon", L9 remix pending-track
dismiss, L10 queue button disabled-in-flight + toasts (hook refactor deferred —
different job contract).

---

## Executive Summary

The Creation & Generation pages are well-built, feature-rich, and largely follow the
repo's design system. The strongest pages are Video Generation (excellent named-stage
progress, validation checklist, inspiration gallery) and Animation Studio (strong
toast feedback, clear preset/export model). The weakest areas are error surfacing
(many failures are `console.error`-only), silent polling (progress/status errors
swallowed), missing timeouts on long-running fetches, and several cross-page handoffs
that switch mode without carrying data. No data-loss bugs were found, but several
pages leave users on blank screens or unresponsive buttons when backend services are
unavailable.

---

## High Priority

### H1 — Blank screen when audio analysis returns no sections
**File:** `packages/frontend/src/features/music-video/MusicVideoWizard.tsx:478-484`

**Evidence:** `renderStep()` returns `null` when `currentStep === "analyze"` and
`analysis` is null. If `analyzeAudio()` throws (e.g. `data.sections.length === 0`
at line 191-192), the error is set via `setError()` but the wizard body renders
nothing — the user sees an error banner (if visible) above a blank card with no
retry path.

**Recommendation:** Render `AnalyzeStep` with a `hasError`/`error` prop and a retry
button that re-invokes `analyzeAudio()`, instead of returning `null`.

---

### H2 — No timeout on long-running generation POSTs
**Files:**
- `packages/frontend/src/features/video-generation/VideoGenerationPage.tsx:228`
- `packages/frontend/src/features/image-generation/ImageGeneration.tsx:344`
- `packages/frontend/src/features/music-gen/MusicGenPage.tsx:230`
- `packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx:762`

**Evidence:** All four pages call `fetch()` without `AbortSignal.timeout` or
`fetchWithTimeout`. If the backend hangs (ComfyUI busy, ACE-Step cold start, etc.),
the request stays in flight indefinitely with a spinner and no way to cancel.

**Recommendation:** Wrap all generation submissions in `fetchWithTimeout` (already
used in `VSTPage.tsx`) or pass `signal: AbortSignal.timeout(ms)` with a user-visible
"Request timed out — retry?" error. Wire cancel through `useGeneration`'s existing
`isCancellable` path.

---

### H3 — Progress polling errors silently swallowed
**Files:**
- `packages/frontend/src/features/video-generation/VideoGenerationPage.tsx:249-251`
- `packages/frontend/src/features/image-generation/ImageGeneration.tsx:369-374`

**Evidence:** `progressFn` catches all errors and returns `null`, so when the
progress endpoint fails the progress bar freezes and the user has no indication
why. Video page: `getGenerationProgress(promptId).catch(() => null)`. Image page:
same pattern plus a second custom poll loop (lines 456-527) that also swallows
errors at lines 502-504 and 510-514.

**Recommendation:** Surface polling failures as a non-fatal status note ("Progress
unavailable — generation may still be running") rather than silent failure. Dedupe
the two polling paths on Image Generation so the hook and the page poll don't race.

---

### H4 — VST scan/process failures logged to console only
**Files:**
- `packages/frontend/src/features/vst/VSTPage.tsx:56-60` (loadAll)
- `packages/frontend/src/features/vst/VSTPage.tsx:63-74` (scanPlugins)
- `packages/frontend/src/features/vst/VSTPage.tsx:102-121` (handleProcessChain)

**Evidence:** `loadAll` catches and `console.error`s (line 57). `scanPlugins`
catches and `console.error`s (line 69) with a 30s timeout and no progress indicator.
`handleProcessChain` catches and `console.error`s (line 116) — the user clicks
Process, nothing happens, no toast, no error banner.

**Recommendation:** Add `setError`/`showToast` paths with retry buttons for all
three. Show a scanning spinner with cancel for `scanPlugins`.

---

### H5 — Chiptune transport clock drifts and burns CPU
**File:** `packages/frontend/src/features/chiptune/ChiptunePage.tsx:209-226`

**Evidence:** A `setInterval` at 50ms advances the playhead independently of the
audio element's `currentTime`. When real audio is playing, `posRef` is overridden
by `audio.currentTime / rowDur` (line 218), so the interval does unnecessary work
and can drift 1-2 frames ahead/behind the heard audio.

**Recommendation:** Drive the playhead from `audio.ontimeupdate` when audio is
playing, and only fall back to the interval timer in silent/preview mode. Increase
the interval to 100ms or use `requestAnimationFrame`.

---

### H6 — Animation Studio video export has no progress, no cancel, blocks main thread
**File:** `packages/frontend/src/features/animation-studio/AnimationStudio.tsx:594-657`

**Evidence:** `handleExportVideo` steps through `totalFrames` with
`await new Promise((r) => setTimeout(r, 1000 / FPS))` (line 640) — a blocking
loop with no progress UI, no cancel button, and no indication of completion other
than the toast at the end. For a 4s clip at 24 FPS that's 96 synchronous-ish
frames.

**Recommendation:** Add a progress bar (`currentFrame / totalFrames`), a cancel
flag that aborts the loop, and move the frame loop off the main thread (or at
least yield between frames) so the UI stays responsive.

---

## Medium Priority

### M1 — Video Generation: pending I2V image switches mode without loading data
**File:** `packages/frontend/src/features/video-generation/VideoGenerationPage.tsx:315-325`

**Evidence:** The `useEffect` at line 316 reads `localStorage.getItem("nma:i2v:image")`
and sets `mode = "i2v"` (line 319-321) but never sets `uploadedImagePath` or
`inputImagePreview`. The user lands in I2V mode with no image, an empty upload
zone, and a validation error ("Upload a start image") with no hint why.

**Recommendation:** When the pending image key is present, also store the image
path/preview and set both `mode` and `uploadedImagePath`, or at minimum show a
banner: "An image was sent from Image Generation — upload it to start I2V."

---

### M2 — Video Generation history "Re-run" restores only model, not full settings
**File:** `packages/frontend/src/features/video-generation/VideoGenerationPage.tsx:1017-1020`

**Evidence:** The Re-run button (line 1079-1089) sets `prompt` and `selectedModel`
but does not restore `duration`, `fps`, `resolution`, `cameraMotion`,
`motionStrength`, or `imageRole`. The user clicks Re-run and gets a different
video than the history entry shows.

**Recommendation:** Store the full settings snapshot on each history entry and
restore all of them on Re-run, or label the button "Re-run with same prompt +
model (other settings unchanged)."

---

### M3 — Music Video Wizard: lip-sync "no chorus" warning doesn't offer to disable
**File:** `packages/frontend/src/features/music-video/MusicVideoWizard.tsx:215-230, 241-248`

**Evidence:** `lipSyncNote` (line 215-230) and `generateVideo` (line 241-248) both
warn that lip-sync is enabled but no chorus exists. Neither offers a one-click
"Turn off lip-sync and continue" — the user must navigate back to Configure and
uncheck the box manually.

**Recommendation:** Make the warning an actionable banner with a "Disable lip-sync
and generate" button that sets `config.lipSyncChorus = false` and proceeds.

---

### M4 — Music Video Wizard: `pollJob` timeout aborts but job may still run
**File:** `packages/frontend/src/features/music-video/MusicVideoWizard.tsx:251-293`

**Evidence:** `pollJob` has a hard `maxWaitSeconds ?? 120` (line 259). On timeout
it throws (line 290-292) suggesting the user check the Queue page, but there is no
link/button to the Queue page, no way to resume polling, and the job may still be
completing on the backend.

**Recommendation:** On timeout, set a recoverable state with a "Keep waiting" /
"Check Queue" button that re-attaches to the same `jobId`, plus a direct link to
the Queue page.

---

### M5 — Kinetic Typography: lyrics load failures are silent
**File:** `packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx:460-477, 492-505`

**Evidence:** `getLyricsByFilename` errors are caught with an empty catch block
(line 475-477). The LRC/CSV fallback chain (lines 492-505) tries multiple fetches
with no user feedback if all fail — the user just sees sample lyrics or an empty
preview with no explanation.

**Recommendation:** Surface a non-fatal notice: "No lyrics found for this track —
you can edit them manually or transcribe." Show which source was attempted.

---

### M6 — Kinetic Typography: generate has no retry or job polling
**File:** `packages/frontend/src/features/kinetic-typography/KineticTypographyPage.tsx:756-776`

**Evidence:** `handleGenerateVideo` fires and forgets — errors are stored in
`videoJobError` but there is no retry button, no job status polling, and no
indication of where in the pipeline the render is.

**Recommendation:** Add a "Retry" button next to the error and poll the job
endpoint until completion, mirroring the pattern used in MusicVideoWizard.

---

### M7 — Music Gen: no timeout on status/progress polling, no max duration
**File:** `packages/frontend/src/features/music-gen/MusicGenPage.tsx:107-111, 125-145`

**Evidence:** Status polls every 10s indefinitely; progress polls every 1.5s while
`busy` with no cap. If the service dies mid-generation, `busy` stays true forever
and the user sees a stuck spinner.

**Recommendation:** Cap polling at e.g. 10 minutes, then show "Generation taking
longer than expected — check service status" with a refresh button. Stop polling
when the tab is hidden (pattern already used in Video Generation and Unity Control).

---

### M8 — HyperFrames: render uses hardcoded composition, no progress
**File:** `packages/frontend/src/features/hyperframes/HyperFramesPage.tsx:83-102, 191-208`

**Evidence:** `handleRender` hardcodes `composition: "index.html"` with no user
selection of composition or output path. No progress indicator during render — just
a spinner and a raw JSON dump when done. Preview and Render buttons are adjacent
with no explanation of the difference.

**Recommendation:** Add a composition selector, a progress indicator (poll the
render job), and a tooltip/help text distinguishing Preview (live dev server) from
Render (baked MP4).

---

### M9 — VST: output link URL construction is fragile
**File:** `packages/frontend/src/features/vst/VSTPage.tsx:270, 297`

**Evidence:** The output link is built with
`processingResult.output_path.replace(/^.*output[\\/]audio[\\/]/, '')` — a regex
that assumes the path contains `output/audio/`. If the backend returns a different
layout, the link breaks or points to the wrong file.

**Recommendation:** Have the backend return a directly-servable URL (or a
`file_id`) and use it as-is, rather than reconstructing via regex.

---

## Low Priority

### L1 — Unity Control: no visibility-change handling on status poll
**File:** `packages/frontend/src/features/unity-control/UnityControlPage.tsx:145-152`

**Evidence:** Status polls every 15s unconditionally, including while the tab is
hidden. Video Generation and Unity Control both poll, but only Video Generation
checks `document.visibilityState` (Video Generation line 259-265; Unity Control
has the check inside `refreshStatus` at line 111 but the interval is not gated on
it — line 148 runs `refreshStatus()` regardless).

**Recommendation:** Gate the interval on `document.visibilityState !== "hidden"`,
matching the pattern already used in Video Generation.

---

### L2 — Unity Control: custom command runs on Enter with no confirmation
**File:** `packages/frontend/src/features/unity-control/UnityControlPage.tsx:868-870`

**Evidence:** Pressing Enter in the command input immediately executes
`handleCustomCommand`. Destructive commands (e.g. `delete_gameobject`) could be
triggered accidentally.

**Recommendation:** Require explicit "Run Command" click, or add a confirmation
dialog for commands matching a destructive list.

---

### L3 — ThreeJS Studio: export duration/fps hardcoded
**File:** `packages/frontend/src/features/three-js-studio/ThreeJSStudio.tsx:294`

**Evidence:** `planExport(10, 30)` — 10 seconds at 30 FPS is baked in with no UI to
change it. Users who want a longer or shorter export must edit code.

**Recommendation:** Add duration and FPS controls to the export dialog with
8GB-VRAM-safe defaults.

---

### L4 — ThreeJS Studio: texture generation failure not surfaced to user
**File:** `packages/frontend/src/features/three-js-studio/ThreeJSStudio.tsx:59-91`

**Evidence:** `generateTexture` catches errors, logs to `console.error`, re-throws,
and sets `setGeneratingTexture(false)` — but the user sees only a spinner that
stops with no explanation.

**Recommendation:** Add a `setTextureError` state and show it in the drawer with a
retry button.

---

### L5 — MusicGen: "Load model" button has no progress
**File:** `packages/frontend/src/features/music-gen/MusicGenPage.tsx:186-199`

**Evidence:** `warmModel` calls `/api/music-gen/reload` which can take minutes on
first load, but the UI shows only the generic `busy` spinner with no progress or
ETA.

**Recommendation:** Poll the status endpoint during warm-up and show model-load
progress (weights loaded / total), or at least a distinct "Loading model weights…"
message.

---

### L6 — Chiptune: MIDI import has no success feedback
**File:** `packages/frontend/src/features/chiptune/ChiptunePage.tsx:349-365`

**Evidence:** `importMidi` sets `busy = "preview"` but on success only updates the
pattern text — no toast, no indication the import worked.

**Recommendation:** Add `showToast("MIDI imported — pattern updated", "success")`
on success.

---

### L7 — HyperFrames: example load errors are silent
**File:** `packages/frontend/src/features/hyperframes/HyperFramesPage.tsx:61-67`

**Evidence:** `loadExamples` catches all errors with an empty catch block — if the
examples endpoint fails, the user sees nothing wrong.

**Recommendation:** Show a subtle "Examples unavailable" note rather than silence.

---

### L8 — VST: Presets tab is a stub
**File:** `packages/frontend/src/features/vst/VSTPage.tsx:250-261`

**Evidence:** The Presets tab renders a card with `{null}` inside and text saying
"select a plugin in the Plugins tab to manage its presets" — but no preset list,
save, or load controls exist.

**Recommendation:** Either remove the tab until implemented, or mark it "Coming
soon" so users don't expect functionality.

---

### L9 — RemixPage: pending track read once, no clear/dismiss
**File:** `packages/frontend/src/features/remix/RemixPage.tsx:28, 31`

**Evidence:** `peekPendingTrack()` is read once via `useMemo` (line 28). If the
pending value changes while on the page it won't be picked up. `setPendingTrack(pendingTrack)`
(line 31) re-sets the same value — a no-op. There is no way to dismiss the pending
track if the user doesn't want to use it.

**Recommendation:** Read pending track on every render (use `useState` + `useEffect`
or just call `peekPendingTrack()` in render), and add a "Dismiss" button that
clears the pending track.

---

### L10 — Image Generation: "Queue" button bypasses the generation hook
**File:** `packages/frontend/src/features/image-generation/ImageGeneration.tsx:906-925`

**Evidence:** The "Queue" button calls `api.queueImageJob` directly instead of
`generation.start()`, so it has no progress tracking, no cancel, and no error
surfacing through the shared UI.

**Recommendation:** Route the Queue button through the same `useGeneration`
lifecycle so it shares progress, cancel, and error handling with Generate.

---

## Issue Summary by Category

| Category | Count | Priority distribution |
|---|---|---|
| Logic flaws | M1, M4, L3, L9, L10 | 1 Medium, 4 Low |
| Missing feedback | H4, L2, L6, L8 | 1 High, 3 Low |
| Unclear empty states | H1 | 1 High |
| Broken handoffs | M1 | 1 Medium |
| Missing error handling | H2, H3, H4, M5, M6, M7, L4, L7, L10 | 2 High, 7 Medium |
| Poor discoverability | M8 | 1 Medium |
| Wizard-specific | M2, M3, M4 | 2 Medium, 1 High |

**Totals:** 4 High, 8 Medium, 16 Low = 28 issues.

---

## Recommended Fix Order

1. **H2** — Add timeouts to all generation POSTs (4 files, shared pattern).
2. **H1** — Render AnalyzeStep with error/retry instead of null (MusicVideoWizard).
3. **H3** — Surface progress-poll failures (Video + Image pages).
4. **H4** — Surface VST scan/process errors with toasts (VSTPage).
5. **H5** — Fix Chiptune transport clock drift.
6. **H6** — Add progress/cancel to Animation Studio video export.
7. **M1** — Fix pending I2V image handoff (Video Generation).
8. **M3** — Make lip-sync no-chorus warning actionable (MusicVideoWizard).
9. **M8** — Add composition selector + render progress (HyperFrames).

---

## Files Audited (full source read)

| Page | File | Lines |
|---|---|---|
| Music Video Wizard | `features/music-video/MusicVideoWizard.tsx` | 663 |
| Video Generation | `features/video-generation/VideoGenerationPage.tsx` | 1102 |
| 3D Studio | `features/three-js-studio/ThreeJSStudio.tsx` | 617 |
| Image Generation | `features/image-generation/ImageGeneration.tsx` | 1113 |
| Kinetic Typography | `features/kinetic-typography/KineticTypographyPage.tsx` | 1291 |
| Music Generation | `features/music-gen/MusicGenPage.tsx` | 594 |
| Chiptune | `features/chiptune/ChiptunePage.tsx` | 889 |
| Animation Studio | `features/animation-studio/AnimationStudio.tsx` | 1228 |
| Unity Control | `features/unity-control/UnityControlPage.tsx` | 986 |
| HyperFrames | `features/hyperframes/HyperFramesPage.tsx` | 263 |
| Remix | `features/remix/RemixPage.tsx` | 69 |
| VST Host | `features/vst/VSTPage.tsx` | 302 |

Supporting files also reviewed: `music-video/steps/*.tsx`, `remix/RemixPanel.tsx`,
`remix/RemixWizardFlow.tsx`, `remix/remixWizard.ts`, `vst/components/VSTChainBuilder.tsx`,
`vst/components/VSTPluginCard.tsx`, `kinetic-typography/components/KineticTransport.tsx`,
`kinetic-typography/components/LyricsEditorModal.tsx`, `three-js-studio/hooks/useTrackManager.ts`,
`three-js-studio/hooks/useThreeScene.ts`, `three-js-studio/components/AISceneGenerator.tsx`,
`video-generation/components/AdvancedSettings.tsx`, `video-generation/components/ModelSelector.tsx`,
`video-generation/components/QueueStatus.tsx`, `video-generation/hooks/useVideoModels.ts`,
`video-generation/hooks/useQueueStatus.ts`, `video-generation/hooks/useJobProgress.ts`,
`video-generation/hooks/index.ts`, `animation-studio/animationCore.ts`.
