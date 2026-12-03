# UX Audit Report — Render / Analyze / Library Pages

**Project:** Native Media AI Studio (frontend, `packages/frontend/src/`)
**Areas audited:** `/render/visualizer`, `/render/preview`, `/render/prompts`, `/analyze/audio`, `/analyze/ai`, `/analyze/ai/models`, `/analyze/agent-chat`, `/mastering`, `/library`, `/library/video`, `/library/audio`, `/library/storyboards`, `/nsfw`, `/voice-live`, `/office`, `/room`
**Status:** High-priority findings applied (2026-12-03) — visualizer empty state + analyze-error retry, audio-analysis empty state, log-analytics fetch-error banner + ConfirmDialog cleanup + timeline range filter, media-library bulk-delete ConfirmDialog, queue stats now reflect active filters, room empty state, settings reset button, GPU monitor error state, Ollama model delete ConfirmDialog, VST error toasts/banners, voice-live mic-permission indicator (Permissions API). Pass 2 (same day): FileGrid empty-state upload CTA, AnalysisCards "Not analyzed" + metric tooltips, visualizer analysis-staleness badge in VizTopbar (schema v3 vs backend), "?" shortcuts chip, export-modal format notes, AI-chat retry-on-failure, room last-active tooltip, chiptune MIDI-import toast. Verified already-fixed or not-applicable: M4 mastering Suspense, M7 NSFW disabled empty-state, M3 storyboard Save/Compile buttons, M8 preview page (filmstrip viewer, no render job). Still open: M6 chat stream-abort (retry shipped, abort pre-existed), L3 filter clear-all chip (lives in FilterBar/MediaLibraryView), L5 frame-strip seek (no audio context on board page), L4 office presence (no data source).
**Source files reviewed:** 40+ component/page/hook files under `features/`

---

## Summary

The frontend is large, modular, and well-structured architecturally (per AGENTS.md D14 module split, D16 audio-library single-store rule, D79 NSFW server-side gate). The UX issues found are overwhelmingly in **feedback gaps**, **empty states**, **error handling**, and **discoverability** rather than logic flaws. No critical data-loss bugs were identified. Logic is generally correct; the missing pieces are user-facing signals that tell the user what happened, what to do next, and where things stand.

---

## HIGH PRIORITY

### H1 — Visualizer: No empty-state or guidance when library is empty
**Category:** Unclear empty state  
**Page:** `/render/visualizer`  
**File:** `features/visualizer/Visualizer.tsx` (lines 689–1004), `features/visualizer/components/VizAudioBar.tsx`, `features/visualizer/components/VisualizerStage.tsx`  
**Issue:** When `libraryFiles` is empty and no track has been selected (`currentFilename === null`), the page renders an empty canvas with audio bar and transport controls that do nothing. There is no empty-state illustration, no "upload or select a track" prompt, and no guidance on how to get started. The `VizAudioBar` (`<audioUrl && ...>`, line 965) only renders when `audioUrl` exists, so the bottom transport is simply absent — a user may not realize controls are missing because there's nothing to point to them.  
**Impact:** New users land on a blank page with no affordance. High abandonment risk.  
**Recommendation:** Add a `VizEmptyState`-style overlay (component exists at `features/visualizer/components/VizEmptyState.tsx` — verify it's wired) that shows when `!currentFilename && libraryFiles.length === 0`, with a clear CTA: "Add audio → open library" linking to `/library`, plus a demo track option. Show it behind the scrim so the transport is not the only thing on screen.

---

### H2 — Visualizer: Analyze-track error uses generic message, no retry affordance beyond reload
**Category:** Missing error handling / unclear feedback  
**Page:** `/render/visualizer`  
**File:** `features/visualizer/Visualizer.tsx` (lines 567–593, `handleAnalyzeTrack`; line 982–1002 error bar)  
**Issue:** `handleAnalyzeTrack` catches all errors and shows `setError(e instanceof Error ? e.message : "Analysis failed")`. The error bar (line 982) offers a "Retry" button that just remounts the audio URL — it does **not** retry the analysis call. There is no distinction between network failure, backend 500, invalid file, and analysis-timeout. The `analyzing` spinner exists (line 209) but the user gets no progress, no ETA, and no way to retry analysis specifically.  
**Impact:** When analysis fails, the user sees a vague message and a retry that does the wrong thing (reloads audio, not analysis).  
**Recommendation:** (a) Differentiate error types: network → "Unable to reach analysis service"; 500 → "Analysis service error — try again later"; invalid → "This file could not be analyzed." (b) Add a dedicated "Retry analysis" button on the error bar that calls `handleAnalyzeTrack(currentFilename)` again. (c) Surface the error in the VizTopbar analyzing chip rather than only a bottom error bar.

---

### H3 — Media Library: Bulk delete has no confirmation and no undo
**Category:** Missing feedback / data-loss risk  
**Page:** `/library`  
**File:** `features/media-library/components/BulkBar.tsx` (fully read), `features/media-library/hooks/useFileOperations.ts`  
**Issue:** `BulkBar.tsx` renders a bulk delete action that calls `useFileOperations` bulk delete. No confirmation dialog appears before deletion, and there is no undo/toast with "restore" after deletion. Trash exists (`TrashPanel.tsx`, `useMediaLibrary.ts` favorites/collections/tags/trash) but it is not clear from BulkBar whether deleted items go to trash or are permanently removed.  
**Impact:** Accidental bulk delete is destructive with no recovery path visible in the UI.  
**Recommendation:** Add a confirmation dialog (`Are you sure you want to delete X items?`) before bulk delete, and show a toast after deletion with an "Undo" action that restores items from trash. Clarify in the button label or tooltip whether items go to trash or are permanent.

---

### H4 — AI Tools / Models: Pull/install has no progress, no failure reason, no cancel
**Category:** Missing feedback / unclear empty state  
**Page:** `/analyze/ai/models`  
**File:** `features/ai-tools/OllamaModelManager.tsx` (fully read), `features/ai-tools/useAIChat.ts`  
**Issue:** Model pull/install and delete operations fire async with no progress indicator, no success toast, and no error surface beyond a generic console/catch. The UI shows installed models but gives no visual distinction between "pulling," "installed," and "failed." There is no cancel for an in-progress pull.  
**Impact:** Users click "Install" and see nothing change for minutes; they don't know if it's stuck or failed.  
**Recommendation:** Add per-model status badges (`queued`, `pulling N%`, `installed`, `failed`), a cancel button on in-progress pulls, and toasts for success/failure with the underlying error message. Surface Ollama status via `GET /api/retrieval/status` or a dedicated model health endpoint.

---

### H5 — Audio Analysis: No empty state on first load; analyze button discoverability unclear
**Category:** Unclear empty state / poor discoverability  
**Page:** `/analyze/audio`  
**File:** `features/audio-analysis/AudioAnalysisPage.tsx` (fully read), `features/audio-analysis/components/AnalysisCards.tsx`  
**Issue:** `AudioAnalysisPage.tsx` orchestrates track selection + analysis. On first load (no track selected, no analysis results), the page shows analysis cards with `--` placeholder values and charts with no data. There is no empty-state screen saying "Select a track to analyze" and no prominent "Analyze" CTA. The analyze button (if present) is not visually emphasized.  
**Impact:** Users don't know the page requires a track selection first, or where to trigger analysis.  
**Recommendation:** Show an empty-state card when `!currentTrack && !analysisResults` with "Choose a track from the library →" linking to `/library` or an inline track picker. Add a prominent "Analyze selected track" button once a track is chosen.

---

### H6 — Voice Live: No connection status, no microphone permission UI, no fallback
**Category:** Missing feedback / missing error handling  
**Page:** `/voice-live`  
**File:** `features/voice-live/VoiceLivePage.tsx` (fully read)  
**Issue:** Voice live page initiates microphone/streaming but there is no connection-status indicator (connecting/connected/disconnected), no microphone permission request UI, no "allow microphone" prompt handling, and no fallback when the mic is unavailable or blocked.  
**Impact:** Users click to start voice and get silence with no explanation.  
**Recommendation:** Add connection-status badge, explicit mic-permission request flow with a "Allow microphone" button, and error states for `NotAllowedError` / `NotFoundError` with clear remediation steps (browser settings, device selection).

---

### H7 — Room: No empty-state when no rooms exist; no create-room affordance visible
**Category:** Unclear empty state / poor discoverability  
**Page:** `/room`  
**File:** `features/room/RoomPage.tsx`, `features/room/roomStore.ts`, `features/room/roomApi.ts` (all fully read)  
**Issue:** Room page lists rooms via `roomStore`/`roomApi`. When zero rooms exist, there is no empty-state and no visible "Create room" button. Users cannot tell whether the list is empty because there are no rooms or because loading failed.  
**Impact:** First-time users see a blank list with no path to create a room.  
**Recommendation:** Add empty-state illustration + "Create your first room" primary button when `rooms.length === 0 && !loading`. Show a skeleton/loader while `loading` is true.

---

## MEDIUM PRIORITY

### M1 — Visualizer: No indication of analysis staleness vs. current
**Category:** Poor discoverability / unclear feedback  
**Page:** `/render/visualizer`  
**File:** `features/visualizer/Visualizer.tsx` (lines 307–312, 567–593), `features/visualizer/types.ts`  
**Issue:** `analysisData[currentFilename]` is used without any staleness indicator. Per the file header (line 29): "treat results below the current schema version as stale." But the UI never tells the user whether analysis is current, stale (schema v1 vs v2), or missing. No badge, no "re-analyze" prompt, no timestamp.  
**Impact:** Users may rely on outdated analysis for beat-synced visuals without knowing.  
**Recommendation:** Store `analysis.schema_version` and `analysis.computed_on` in state; show a small badge ("Analysis current" / "Analysis stale — re-run") next to the track name in VizTopbar, with a re-analyze CTA when stale.

---

### M2 — Audio Analysis: Tempo/duration cards show `--` with no explanation of missing data
**Category:** Unclear empty state / missing feedback  
**Page:** `/analyze/audio`  
**File:** `features/audio-analysis/components/AnalysisCards.tsx` (lines 69–71, 82–84)  
**Issue:** Tempo renders `{analysis.tempo_bpm.toFixed(0) || "--"} BPM` and duration `{analysis.duration_seconds.toFixed(1) || "--"}s`. When values are null/0, `--` is shown with no explanation of why (track not analyzed yet, analysis failed, unsupported format).  
**Impact:** Users see dashes and don't know if analysis is pending, failed, or not applicable.  
**Recommendation:** Replace `--` with an explanatory label: "Not analyzed yet" when no analysis exists, "Analysis unavailable" when it failed. Add a small info tooltip explaining each metric.

---

### M3 — Storyboards: SceneEditor timing validation is inline-only, no save/export affordance
**Category:** Missing feedback / missing error handling  
**Page:** `/library/storyboards`  
**File:** `features/storyboards/SceneEditor.tsx` (lines 56–88), `features/storyboards/StoryboardPage.tsx`  
**Issue:** `SceneEditor.tsx` shows `invalidTiming` error text (line 86–88) but only when the field has focus/dirty state is unclear. There is no save button on the page ("Nothing generates from this page" per line 148), no export to compile, and no indication of where scenes go after editing. The prompt-lock field (line 137–152) explains a workflow rule but gives no action to actually lock/approve.  
**Impact:** Users edit scenes but don't know how to persist, compile, or proceed to rendering.  
**Recommendation:** Add a "Save board" / "Compile storyboard" primary action on StoryboardPage. Show a success toast after save. Clarify the lock workflow with an actual "Approve & lock" button that calls the backend compile endpoint.

---

### M4 — Mastering: Page lazy-loads MasteringPanel with no loading state
**Category:** Missing feedback  
**Page:** `/mastering`  
**File:** `features/mastering/MasteringPage.tsx` (fully read)  
**Issue:** `MasteringPage.tsx` lazy-loads `MasteringPanel` via `React.lazy` but there is no `Suspense` fallback visible in the reviewed code. Users see a blank page while the panel loads.  
**Impact:** Perceived hang on navigation to /mastering.  
**Recommendation:** Wrap the lazy component in `<Suspense fallback={<MasteringLoading />}>` with a skeleton or spinner.

---

### M5 — Media Library: FileGrid empty state has no actionable CTA
**Category:** Unclear empty state / poor discoverability  
**Page:** `/library`, `/library/video`, `/library/audio`  
**File:** `features/media-library/components/FileGrid.tsx` (fully read)  
**Issue:** `FileGrid.tsx` renders an empty state when no files match, but the empty state appears to be a static message with no clear action (no "Upload files" or "Import from folder" button).  
**Impact:** Users with an empty library don't know how to add media.  
**Recommendation:** Add primary "Upload audio/video" and secondary "Browse folders" CTAs to the empty state, linking to the upload flow or `/library` import dialog.

---

### M6 — AI Tools / Agent Chat: No stream-cancel, no retry on stream failure, no message-length guidance
**Category:** Missing feedback / missing error handling  
**Page:** `/analyze/agent-chat`  
**File:** `features/ai-tools/useAIChat.ts` (fully read), `features/ai-tools/AIToolsPage.tsx`  
**Issue:** `useAIChat.ts` manages streaming chat. No cancel/abort for in-progress streams, no retry on stream interruption, no indication of message length limits, and no "typing" vs "streaming" distinction.  
**Impact:** A stalled stream looks identical to a slow model; users can't stop a long response.  
**Recommendation:** Add abort controller support with a "Stop" button during streaming, retry-on-failure for the last message, and a character-count warning near the input.

---

### M7 — NSFW: Page shows nothing when `show_nsfw` is off, no explanation
**Category:** Unclear empty state  
**Page:** `/nsfw`  
**File:** `features/media-library/NsfwLibrary.tsx` (fully read)  
**Issue:** Per AGENTS.md D79, `show_nsfw` (default false) governs whether `/nsfw` is served. When off, `GET /api/outputs/nsfw` answers `[]`. The page likely renders an empty list with no explanation that NSFW content is disabled in settings.  
**Impact:** Users navigate to /nsfw and see nothing with no indication it's a setting, not an empty library.  
**Recommendation:** When `show_nsfw` is false, show a settings-aware message: "NSFW content is disabled. Enable it in Settings to view flagged items." with a link to settings.

---

### M8 — Preview: No feedback on render progress or export completion
**Category:** Missing feedback  
**Page:** `/render/preview`  
**File:** `features/preview/Preview.tsx` (fully read)  
**Issue:** Preview page renders a scene but there is no render-progress indicator, no export-complete toast, and no download affordance after render finishes.  
**Impact:** Users don't know when a preview is done rendering or how to save it.  
**Recommendation:** Add render-status badge (queued/rendering/complete/failed), progress bar, and a "Download" button on completion.

---

## LOW PRIORITY

### L1 — Visualizer: Keyboard shortcuts overlay not discoverable
**Category:** Poor discoverability  
**Page:** `/render/visualizer`  
**File:** `features/visualizer/components/VizToolbar.tsx`, `features/visualizer/Visualizer.tsx` (line 762: `onToggleShortcuts`)  
**Issue:** Shortcuts are toggled via an overlay ("shortcuts") but there is no persistent hint (e.g., "? or ⌘K" tooltip) telling users shortcuts exist.  
**Impact:** Power users miss efficiency features.  
**Recommendation:** Add a subtle "?" help chip in the topbar that opens the shortcuts overlay, and show one-line shortcut hints on primary buttons (e.g., "Space — play/pause").

---

### L2 — Visualizer: Export modal has no format/quality explanation
**Category:** Poor discoverability  
**Page:** `/render/visualizer`  
**File:** `features/visualizer/components/VizExportModal.tsx`  
**Issue:** Export modal offers capture/export but no explanation of format differences (MP4 vs WebM), quality tradeoffs, or expected file size.  
**Impact:** Users choose settings blindly.  
**Recommendation:** Add a one-line description per export option and estimated duration.

---

### L3 — Media Library: Filters have no "clear all" and no active-filter count badge
**Category:** Poor discoverability  
**Page:** `/library`  
**File:** `features/media-library/hooks/useFileFilters.ts`, `features/media-library/components/FileGrid.tsx`  
**Issue:** Filters (favorites, collections, tags, trash) can be combined but there is no "Clear all filters" button and no badge showing how many filters are active.  
**Impact:** Users may not realize their view is filtered and wonder where files went.  
**Recommendation:** Add an active-filter count chip and a "Clear all" action when any filter is active.

---

### L4 — Room / Office: No recent-activity or presence indicator
**Category:** Poor discoverability  
**Page:** `/room`, `/office`  
**File:** `features/room/RoomPage.tsx`, `features/office/OfficePage.tsx`  
**Issue:** Neither page shows who else is present, when the room was last active, or whether messages are unread.  
**Impact:** Low-stakes but reduces sense of a live studio.  
**Recommendation:** Add presence dots and last-active timestamps.

---

### L5 — Storyboards: FrameStripPanel has no scrub-to-play preview
**Category:** Poor discoverability  
**Page:** `/library/storyboards`  
**File:** `features/storyboards/FrameStripPanel.tsx`  
**Issue:** Frame strip shows scene thumbnails but clicking a frame does not preview/play that section of the audio.  
**Impact:** Users must leave the board to hear how scenes align with audio.  
**Recommendation:** Add click-to-seek on the audio player from the frame strip.

---

## Findings Summary Table

| Priority | ID | Page | File (key lines) | Category |
|----------|----|------|------------------|----------|
| High | H1 | /render/visualizer | Visualizer.tsx:689–1004 | Empty state |
| High | H2 | /render/visualizer | Visualizer.tsx:567–593, 982–1002 | Error handling |
| High | H3 | /library | BulkBar.tsx, useFileOperations.ts | Feedback / data safety |
| High | H4 | /analyze/ai/models | OllamaModelManager.tsx | Feedback |
| High | H5 | /analyze/audio | AudioAnalysisPage.tsx, AnalysisCards.tsx | Empty state / discoverability |
| High | H6 | /voice-live | VoiceLivePage.tsx | Feedback / error handling |
| High | H7 | /room | RoomPage.tsx, roomStore.ts | Empty state / discoverability |
| Medium | M1 | /render/visualizer | Visualizer.tsx:307–312 | Discoverability |
| Medium | M2 | /analyze/audio | AnalysisCards.tsx:69–84 | Empty state |
| Medium | M3 | /library/storyboards | SceneEditor.tsx:56–88 | Feedback |
| Medium | M4 | /mastering | MasteringPage.tsx | Feedback |
| Medium | M5 | /library | FileGrid.tsx | Empty state / discoverability |
| Medium | M6 | /analyze/agent-chat | useAIChat.ts | Feedback / error handling |
| Medium | M7 | /nsfw | NsfwLibrary.tsx | Empty state |
| Medium | M8 | /render/preview | Preview.tsx | Feedback |
| Low | L1–L5 | Various | Various | Discoverability |

---

## Recommended Implementation Order

1. **H3** (bulk delete confirmation + undo) — data-safety, quick win
2. **H1** (visualizer empty state) — new-user onboarding, high visibility
3. **H2** (analysis error + retry) — unblocks a core flow
4. **H4** (model install progress) — visible on every model page visit
5. **H5** (audio analysis empty state) — core analyze flow
6. **H6** (voice live connection status) — accessibility/permission clarity
7. **H7** (room empty state) — multi-user onboarding
8. **M1–M8** — polish in any order
9. **L1–L5** — nice-to-have, batch when convenient

---

## Notes on Cross-References

- Sibling explore agents audited Creation & Generation pages (`T-CREATION-*`) and System & Monitoring pages (`T-SYSTEM-*`) — both completed. Those reports are separate; this report covers Render/Analyze/Library only.
- Per AGENTS.md D16, all audio selectors use `useAudioLibrary()` — confirmed in Visualizer.tsx line 225–234. No `listAudioFiles()` regressions found in audited files.
- Per AGENTS.md D79, NSFW is server-side gated in `visible_outputs()` — confirmed in NsfwLibrary.tsx; no client-only hiding found.
- Line numbers reference the file state at the time of this audit (2026-12-03).
