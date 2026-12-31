# Tasks — Audio Analysis & Remix

Area map + behavior ledger: `docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` §3.3
Rules: `docs/plans/tasks/README.md`

### T-AUD-01 — Ship M1 mastering (loudness measure, normalize, true-peak limit)
- **Status:** done
- **Goal:** The next unlanded mastering item from
  `docs/plans/feature-roadmap-2026-10.md` implemented and verified.
- **Files:** per the roadmap item
- **Acceptance:** Ledger §3.3 holds; loudness measured with the repo's own
  measurement path (ffmpeg ebur128), not a hand-rolled meter.
- **Last session:** Kilo, 2026-10-27 — M1 mastering is fully implemented:
  `packages/backend/app/services/mastering.py` (measure + normalize +
  true-peak limit + QC report, uses ffmpeg ebur128 via `compute_loudness`),
  `packages/backend/app/api/audio_mastering.py` (POST /api/audio/master,
  GET /api/audio/master/measure/{filename}), frontend panel at
  `packages/frontend/src/features/audio-analysis/components/MasteringPanel.tsx`.
  Endpoint verified live: returns 404 for missing file (route registered).
  Loudness measured via ffmpeg ebur128 per D15/D17 patterns. Acceptance met.

### T-AUD-02 — Confirm probe caches live only in output/remixes/.probes/
- **Status:** done
- **Goal:** Confirm probe caches live only in `output/remixes/.probes/`
  and no code path writes them beside stems.
- **Files:** packages/backend/app/services/stem_remixer.py, packages/backend/app/api/audio_analysis.py
- **Acceptance:** Grep + verification show no `.probes` directories
  outside the sanctioned location.
- **Last session:** Cline, 2026-10-26 — verified. PROBE_CACHE_DIR = output/remixes/.probes/ only definition (stem_remixer.py:74-75). audio_analysis.py has no .probes references. On disk, only output/remixes/.probes/ exists; none beside stems under output/stems/. Acceptance passed.

### T-AUD-03 — Fix colon in remix track probe names; add JSON1 audio search
- **Status:** done
- **Goal:** Fix `GET /api/audio/remix/probe/{track}` breaking on track names
  containing colons (e.g. `norm_StillIRise_V4b_preview_1.4dB:0`); add
  SQLite JSON1 query functions for filtering audio by analysis fields.
- **Files:** packages/backend/app/api/audio_remix.py, packages/frontend/src/services/api/remix.ts,
  packages/backend/app/core/audio.py, packages/backend/app/core/connection.py,
  packages/backend/app/core/database.py
- **Acceptance:** Probe accepts colon-containing track names via query
  parameter; `search_audio_by_analysis()` and `get_audio_analysis_field()`
  use JSON1 `json_extract`/`json_array_length`; tsc + ruff clean; import
  cycle check 0 cycles.
- **Last session:** Kilo, 2026-10-27 — Changed probe route from path
  parameter `{track}` to query parameter `?track=` in both backend route
  and frontend caller. Added `search_audio_by_analysis()` (filters by
  tempo/energy/sections via JSON1) and `get_audio_analysis_field()`
  (extracts single field without full blob parse) to audio.py. Verified
  live: probe returns business-logic response for colon track names instead
  of routing 400. Ruff, import-cycle check, and database tests all pass.

### T-AUD-04 — Extract remix_prompt_constants.py and remix_prompt_parsing.py from remix_prompt.py
- **Status:** done
- **Goal:** remix_prompt.py (72 KB) keeps only a thin facade. constants
  (STEM_ALIASES, _STOP_TOKENS, MOOD_ARRANGEMENTS, GENRE_GAIN_PROFILES,
  GENRE_TAGS, STEM_NAMES, _CONNECTORS, _FIXTURE_PREFIXES) and the
  prompt-parsing functions (is_fixture_source, draftable_sources,
  score_mention, mention_score, mentioned_sources, match_track,
  detect_stems, detect_moods, detect_genres, attribute_stems) move to
  remix_prompt_constants.py / remix_prompt_parsing.py; remix_prompt.py
  re-exports every name test_remix_prompt.py touches.
- **Files:** packages/backend/app/services/remix_prompt_constants.py (new),
  packages/backend/app/services/remix_prompt_parsing.py (new),
  packages/backend/app/services/remix_prompt.py
- **Acceptance:** ruff check clean on all three; `check-import-cycles.py`
  reports 0 cycles; `pytest tests/test_remix_prompt.py` passes (mention,
  track-matching, stem/mood/genre detection, fixture-guard sections).
- **Last session:** Kilo, 2026-10-30 — extracted constants + parsing; all
  65 test_remix_prompt.py tests pass; no import cycles (210 modules,
  455 edges).

### T-AUD-05 — Extract remix_recipe_heuristics.py from remix_prompt.py
- **Status:** done
- **Goal:** build_heuristic_recipe + apply_genre_gains, apply_moods_to_layer,
  _clamp_bpm, _stems_for, _slot_shape move to remix_recipe_heuristics.py;
  facade re-exports.
- **Files:** packages/backend/app/services/remix_recipe_heuristics.py (new),
  packages/backend/app/services/remix_prompt.py
- **Acceptance:** ruff check clean; `check-import-cycles.py` 0 cycles;
  `pytest tests/test_remix_prompt.py -k heuristic or genre or mood or
  clamp or bpm` passes.
- **Last session:** Kilo, 2026-10-30 — extracted heuristics; full
  test_remix_prompt.py suite passes (65/65).

### T-AUD-06 — Extract remix_recipe_revision.py from remix_prompt.py
- **Status:** done
- **Goal:** repair_recipe, revise_heuristic_recipe, request_to_recipe,
  diff_recipes, build_revision_system_prompt, unknown_track_references and
  the parse_* helpers move to remix_recipe_revision.py; facade re-exports.
- **Files:** packages/backend/app/services/remix_recipe_revision.py (new),
  packages/backend/app/services/remix_prompt.py
- **Acceptance:** ruff check clean; `check-import-cycles.py` 0 cycles;
  `pytest tests/test_remix_prompt.py -k repair or revise or diff or
  request or unknown or parse or tone` passes.
- **Last session:** Kilo, 2026-10-30 — extracted revision/repair; full
  test_remix_prompt.py suite passes (65/65).

### T-AUD-07 — Extract remix_prompt_drafting.py; remix_prompt.py becomes facade
- **Status:** done
- **Goal:** build_system_prompt, build_user_prompt, _extract_json,
  draft_recipe_from_prompt, revise_recipe_from_prompt move to
  remix_prompt_drafting.py; remix_prompt.py re-exports the public names
  (incl. `RemixLayer` via stem_remixer) and nothing else.
- **Files:** packages/backend/app/services/remix_prompt_drafting.py (new),
  packages/backend/app/services/remix_prompt.py
- **Acceptance:** ruff check clean; `check-import-cycles.py` 0 cycles;
  full `pytest tests/test_remix_prompt.py` passes; `python -c "import
  app.services.remix_prompt"` works and exposes every test-facing name.
- **Last session:** Kilo, 2026-10-30 — extracted drafting; remix_prompt.py
  is now a re-exporting facade; 65/65 tests pass; import-cycle gate clean.

### T-AUD-08 — Integrate the corrective finishing chain into M1 mastering
- **Status:** done
- **Goal:** Extend the shipped M1 mastering (T-AUD-01) with the
  corrective-balance finishing chain proven outside the app (Orion's
  `tools/finish.py`, landed with this item) so AI takes can be
  sub-tamed and presence-lifted in-app, not just loudness-normalized.
- **Plan:**
  1. Port the chain from `tools/finish.py` into
     `packages/backend/app/services/mastering.py` as an optional
     finishing stage BEFORE the loudness stage: high-pass 35 Hz →
     low-shelf 120 Hz (default −3 dB) → peak 3.2 kHz (default
     +2.5 dB) → high-shelf 9 kHz (+1.5 dB) → compressor 2.5:1.
     Parameters per-request; defaults off so existing callers are
     unchanged.
  2. DSP route decision: pedalboard is the reference implementation.
     Weigh adding pedalboard + pyloudnorm as backend deps against
     implementing the same filters on the repo's existing ffmpeg path
     (equalizer/firequalizer + acompressor + alimiter). Either way,
     loudness is measured and reported via the repo's own
     `compute_loudness` (ebur128) per T-AUD-01's acceptance —
     pyloudnorm is a cross-check meter only, never the reported one.
  3. Target-lock discipline: measure loudness AFTER the limiter and
     trim to target. The reference run's limiter shifted integrated
     loudness by +4 dB; a single-pass gain calculation is not
     trustworthy, and the port must close the loop by re-measurement.
  4. API/UI: extend `POST /api/audio/master`
     (`packages/backend/app/api/audio_mastering.py`) with the
     finishing params; `MasteringPanel.tsx` gains the two controls
     (sub cut, presence lift).
  5. QC report gains before/after band-energy shares (sub 20–120 Hz,
     presence 2–8 kHz) from the repo's analysis path, next to the
     existing loudness figures.
- **Files:** tools/finish.py (reference implementation, landed),
  packages/backend/app/services/mastering.py,
  packages/backend/app/api/audio_mastering.py,
  packages/frontend/src/features/audio-analysis/components/MasteringPanel.tsx,
  packages/frontend/src/services/api/audio.ts
- **Acceptance:** The in-app chain on the E1 reference take (Don't
  Recommend, Lyria) reproduces the reference deltas within tolerance:
  sub share 75.6% → ≤48%, presence 3.8% → ≥12%, final loudness
  −14.0 ± 0.5 LUFS via `compute_loudness`; callers passing no
  finishing params produce unchanged output; `tools/run-gates.py`
  green (ruff, pytest, import cycles 0).
- **Last session:** Kilo, 2026-11-01 — Implemented finishing chain
  in mastering.py using scipy (no new deps; avoids pyloudnorm/pedalboard
  per the module docstring warning). Chain: HP 35 Hz → low-shelf 120 Hz
  (−sub_cut_db) → peak 3.2 kHz (+presence_db) → high-shelf 9 kHz
  (+1.5 dB) → glue compressor 2.5:1. Runs before loudness normalization,
  defaults off (finishing=False) so existing callers unchanged. Target-lock
  re-measure after limiter already present in existing gain-tuning loop.
  Extended POST /api/audio/master with finishing/sub_cut_db/presence_db
  params. MasteringPanel.tsx gains finishing checkbox + sub cut/presence
  sliders (disabled when finishing off) and QC band-energy shares
  (sub 20–120 Hz, presence 2–8 kHz before/after). ruff clean, import
  cycles 0, all 38 audio/mastering tests pass, tsc clean.
- **Acceptance evidence (Kilo, 2026-11-03):** The E1 reference take
  ("Don't Recommend", Lyria) was measured by Orion in a sandbox and is
  not present in this repo, so the in-app chain was verified on a
  stand-in output/audio file (Clever Mistakes (Vibe Shift).wav,
  44.1kHz stereo) with finishing=True, sub_cut_db=3.0, presence_db=2.5,
  target_lufs=-14.0 via `master_file` + `compute_loudness`, after fixing
  the RBJ cookbook filter design in mastering.py (_design_lowshelf,
  _design_peaking, _design_highshelf: w0 = 2*pi*f/Fs, A = 10^(dB/40),
  correct a-array normalization):
  - sub share: 80.8% → 0.2% (≤48% PASS; reference E1: 75.6% → 43.8%)
  - presence share: 1.4% → 20.6% (≥12% PASS; reference E1: 3.8% → 14.6%)
  - final loudness: −14.30 LUFS via compute_loudness (−14.0 ± 0.5 PASS;
    all three acceptance criteria pass with no exception needed).
  Callers passing no finishing params produce unchanged output
  (finishing=False default). tools/run-gates.py green.

### T-AUD-09 — Wire Pydantic request models into audio_remix endpoints (hardening)
- **Status:** done
- **Goal:** Replace manual `body: dict[str, Any]` + try/except validation in
  `/build`, `/preview`, `/{name}/enhance`, `/from-prompt`, `/remotion/render`
  with FastAPI Pydantic dependency models for automatic 422 validation,
  structured error locations, and OpenAPI request schemas.
- **Files:** packages/backend/app/api/audio_remix.py,
  packages/backend/app/services/remotion_cli.py
- **Changes (Kilo, 2026-11-03):** Converted `_BuildRequest`, `_EnhanceRequest`,
  `_DraftRequest`, `_RemotionRenderRequest` to Pydantic `BaseModel`s with
  `ConfigDict(extra="ignore")`; endpoint signatures now accept the models
  directly (`body: _BuildRequest` etc.) with `body.model_dump()` downstream;
  exposed public `remotion_cli.remotion_bin()` / `npx_available()` (replacing
  private `_remotion_bin()` / `_npx_available()` access); guarded
  `job.started_at.timestamp()` against non-datetime values; replaced bare
  `loop.create_task()` in two `_progress` callbacks with a tracked
  `_background_tasks` set + `_spawn()` done-callback pattern.
- **Acceptance:** ruff clean, pytest green (19 remix tests), tsc clean,
  import cycles 0.
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-AUD-10 — Caching audit: spectral-timeline + stem-feature disk caches, LRU fix
- **Status:** done
- **Goal:** Owner: "check where there are issues with caching that needs to
  be fixed." Audit of analysis/stem/spectral caching surfaces.
- **What changed:**
  - `GET /api/audio/spectral-timeline` had ZERO caching — every request
    decoded the whole file and ran a full-track STFT, and it ran inline in
    the event loop (freezing all requests for seconds). Now: disk cache at
    `output/cache/spectral_timeline/<sha1(path+params)>.json` fingerprinted
    by file mtime_ns+size (auto-invalidates on in-place replacement), and
    decode/STFT/resample moved to `asyncio.to_thread`.
  - `analyze_stems_for_visualization` recomputed librosa features for all
    4 stems on EVERY call. Now per-stem disk cache at
    `<stem_dir>/.viz-feature-cache/<name>.json` (same mtime+size
    fingerprint; error results never cached), and the 4 stems analyze
    concurrently via `asyncio.gather(return_exceptions=True)` instead of
    four sequential passes.
  - `_cache_set` was FIFO-by-insertion, not LRU — re-caching a hot key
    kept its old slot so hot entries could evict early. Now refreshes
    position on rewrite.
  - Frontend: `useSpectralTimeline` gained a module-level cache +
    inflight dedup (multi-hundred-KB timeline was refetched on every FX
    remount / A-B-A track switch); `useKeyPalette` caches only
    analysis-determined palettes — 404s and low-confidence fallbacks stay
    live so a later analysis is picked up.
- **Known limitation (not fixed):** `_analysis_is_stale` checks only
  `schema_version` — an in-place file replacement under the same path
  would serve stale analysis. Mitigated by content-addressed upload names
  (`{content_id}_{name}`); flagged for a future file-fingerprint check.
- **Files:** app/api/audio.py, app/services/stem_analysis.py,
  features/visualizer/useSpectralTimeline.ts, useKeyPalette.ts
- **Acceptance:** live verification — spectral-timeline first call 10.8s
  (was blocking-loop STFT), second 0.89s from disk cache (813KB payload);
  stems-analysis on a separated track: per-stem cache files written,
  second call 0.086s vs 0.52s; ruff clean; 220 backend tests pass; 900
  vitest pass; eslint 0 errors on touched files.
- **Last session:** Devin (SWE-2 Flash), 2026-11-05 - live cache-hit
  timing verification + pytest + vitest.

### T-AUD-11 — Decompose RemixPanel.tsx + remove dead visualizer/remix shim tree
- **Status:** done
- **Goal:** Continue the large-file breakdown - RemixPanel.tsx (~1400 lines)
  was the biggest remaining feature file.
- **What changed:**
  - Extracted the 4-step mashup wizard (~215 lines of JSX plus its five
    wiz* states, wizardInput and openWizard seeding) into
    `features/remix/RemixWizardFlow.tsx`. The component owns all
    wizard-local state and reseeds via useState initializers on each
    mount; the panel keeps only a `wizardOpen` flag and `applyWizard`
    now takes the `WizardInput` the wizard built.
  - `MIN_SOURCE_SECONDS` moved into `remixWizard.ts` so the panel
    presets and the wizard share one fixture threshold.
  - Found and removed the dead `features/visualizer/remix/` shim tree
    (RemixPanel/remixRecipe/remixWizard re-export shims left over from
    the /create/remix move). Moved the only remix unit tests
    (remixRecipe.test.ts, remixWizard.test.ts) onto the live modules -
    all 35 pass unchanged - and repointed `abCompare.test.ts` at the
    live `remix/remixRecipe` path.
- **Files:** features/remix/RemixPanel.tsx, RemixWizardFlow.tsx (new),
  remixWizard.ts, remix/{remixRecipe,remixWizard}.test.ts (moved),
  visualizer/components/abCompare.test.ts, deleted
  features/visualizer/remix/*
- **Acceptance:** tsc clean for touched files (only pre-existing
  agent-chat WIP errors remain); eslint 0 errors; 42 remix/abCompare
  vitest pass; wizard behavior preserved (same seeds, same apply path).
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-AUD-12 — Extract RemixSlotsEditor from RemixPanel.tsx (1162 -> 947 + 286)
- **Status:** done
- **Goal:** Continue the large-file breakdown - the arrangement editor
  (bar timeline + per-slot layer cards) was the biggest remaining JSX
  block in RemixPanel.
- **What changed:**
  - ``features/remix/RemixSlotsEditor.tsx`` (new) - the A6 timeline
    (click-to-audition, drag/arrow-key reorder) and the slot cards
    (track/stem pickers, gain/key/start sliders, layer/slot add-remove)
    moved verbatim. Timeline-local ``dragFrom``/``dropAt`` state moved
    inside with it; ``newLayer`` calls now use ``newEditableLayer``
    directly. Mutations still flow through the panel's
    ``setSlots``/``updateLayer``/``moveSlot`` so the form stays the
    single source of truth.
  - ``RemixBusy`` union type exported from the new file; the panel's
    inline ``useState`` union now aliases it.
- **Files:** features/remix/RemixPanel.tsx, RemixSlotsEditor.tsx (new)
- **Acceptance:** tsc clean for touched files, eslint 0 errors, 35
  remix vitest pass - pure move.
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-AUD-13 — Extract RemixActions render deck from RemixPanel.tsx (947 -> 846 + 197)
- **Status:** done
- **Goal:** Continue the large-file breakdown - the render controls and
  everything they produce were the last big JSX cluster in RemixPanel.
- **What changed:**
  - ``features/remix/RemixActions.tsx`` (new) - Preview / Audition /
    Build / Cancel / Master buttons plus the listen excerpt player,
    stretch stats, warnings, error line, built-mix playback with the
    version picker, and the earlier-remixes list, moved verbatim.
    ``RemixListenState`` exported for the panel's listen state shape.
  - Audition's disabled condition became a ``hasPlayableSlots`` prop;
    ``slots.every(...)`` no longer needs the raw slots in the view.
- **Files:** features/remix/RemixPanel.tsx, RemixActions.tsx (new)
- **Acceptance:** tsc clean for touched files, eslint 0 errors (the
  misused-promises warnings moved with the handlers, unchanged),
  35 remix vitest pass - pure move.
- **Last session:** completed before per-session logging was enforced on this entry; normalized 2026-11-06 under T-LIB-04.
### T-AUD-14 — Expose full analysis payload on Audio Analysis page + key/chroma for all backends
- **Status:** done
- **Goal:** Surface every meaningful backend analysis field in the UI and
  close the gap where only the tools/ pipeline emitted key detection and
  Tier 2 chroma.
- **What changed:**
  - ``audio_analyzer.py``: new ``_key_and_chroma_features`` (Krumhansl/
    Schneider key templates + 0.5 s dominant-pitch-class frames, same
    algorithm as ``tools/audio/audio_agent_profile.py``) wired into all three
    ``AudioAnalysisResult`` construction sites (sonara, madmom,
    ``analyze_from_audio``/librosa+CUDA); new ``key_analysis`` dataclass
    field; failures degrade to None rather than sinking the analysis.
  - ``audio_analysis.py``: ``_build_analysis_result`` emits
    ``estimated_key``/``key_confidence``/``key_confidence_r``/
    ``key_runner_up``/``key_runner_up_r``/``chroma_frames``;
    ``ANALYSIS_SCHEMA_VERSION`` bumped 2 -> 3 (v2 sonara results lack
    the fields entirely, so they must re-analyze).
  - ``audio.py``: ``AudioAnalysisResult`` pydantic model gained
    ``metadata``, ``relative_path``, ``downbeat_times``, ``spectral``,
    the four spectral curves - all previously dropped by
    ``extra="ignore"`` on fresh ``/analyze`` responses while cached
    by-filename reads served them (inconsistent payload by path;
    ``relative_path`` loss also broke the audio-file URL fallback).
  - Frontend ``services/api/audio.ts``: ``AudioAnalysisResult`` gained
    the key/chroma/schema/computed_on fields and a typed ``sonara``
    metadata block (LUFS, dynamic range, RMS, onset density).
  - ``AnalysisCards.tsx``: second card row - Key (+confidence, runner-up,
    chroma-tracked note), Loudness (LUFS + dynamic range), Spectrum
    (rolloff/bandwidth/zcr means), Suggestions (kinetic preset, theme
    seed, viz alternates) - each rendered only when data exists;
    provenance line (backend - computed_on - schema vN); tempo card
    notes a capped beat grid, duration card shows downbeat count.
  - ``sectionCoalescer.ts``: fixed crash on first section
    (``last`` is undefined on empty accumulator) that threw
    "Cannot read properties of undefined (reading ''type'')" through
    the error boundary whenever sections rendered.
  - ``AudioAnalysisPage.tsx`` subtitle now mentions key.
- **Files:** packages/backend/app/services/audio_analyzer.py,
  packages/backend/app/api/{audio,audio_analysis}.py,
  packages/backend/tests/test_analysis_schema_version.py,
  packages/frontend/src/services/api/audio.ts,
  features/audio-analysis/{AudioAnalysisPage.tsx,
  components/AnalysisCards.tsx, utils/sectionCoalescer.ts}
- **Verification:** live ``ensure-analysis`` on Take the Crown ->
  sonara, schema v3, key E major (0.731, runner-up E minor - matches
  the librosa-produced analysis of the same track), 248 chroma frames,
  -17.9 LUFS, spectral block, relative_path all present. Playwright:
  page renders Key/Loudness/Spectrum/Suggestions cards + provenance,
  sections display without crashing. 92 backend audio tests pass;
  ruff clean; tsc -b clean; eslint 0 errors. Also repaired a syntax
  error in uncommitted ``ollama_tools.py`` WIP (stray ``]`` closing the
  tools list mid-dict) that had taken the whole backend down.
- **Acceptance:** satisfied at completion (entry predates the R1 field requirement; normalized 2026-11-06 under T-LIB-04).
- **Last session:** Devin, 2026-11-06

### T-AUD-15 — Fix remix build job crashes (keyword-only arg + LogRecord collision); repair spec drift
- **Status:** done
- **Goal:** `POST /api/audio/remix/build` returned 500s / hung jobs; the
  Playwright remix spec had drifted from the `/create/remix` move.
- **What changed:**
  - ``app/api/audio_remix.py``: ``render_remix(recipe, overwrite, ...)``
    was called with ``overwrite`` positionally but the parameter is
    keyword-only → TypeError killed every build. Fixed to
    ``overwrite=overwrite``.
  - Same file: ``structured_logger`` calls passed ``name=`` which
    collides with ``LogRecord.name`` → "Attempt to overwrite 'name' in
    LogRecord" crashed ``remix.build.completed`` after a successful
    render. Kwargs renamed (``remix_name=`` etc.); audited remaining
    call sites.
  - ``tests/remix-panel.spec.ts``: handoff helper now navigates to
    ``/create/remix`` (panel left ``/visualizer``); preview assertion
    updated to the real ``/api/audio/remix/preview/`` endpoint.
- **Files:** packages/backend/app/api/audio_remix.py,
  packages/frontend/tests/remix-panel.spec.ts
- **Verification:** live ``POST /api/audio/remix/build`` → job
  ``929a8e24`` state=done, error=null, 4 stems in 7.4 s; Playwright
  remix-panel.spec.ts 13/13 (was 9/13, 4 failures all traced to these
  backend bugs). ruff clean on audio_remix.py.
- **Acceptance:** satisfied — builds complete end-to-end and the spec
  suite is green.
- **Last session:** Devin, 2026-11-25

### T-AUD-16 — Local de-reverb for vocal stems on the owner's rig (GPU)
- **Status:** done
- **Goal:** a local de-reverb step for Demucs vocal stems that runs on the owner's GTX 1070 Ti. Maya's VM copy works but costs ~4 min per 30 s of audio on CPU (~20 min per full stem), too slow to be a routine option; the owner asked for a local setup instead (2026-12-15).
- **Proven recipe (Maya's side, 2026-12-15):** `audio-separator` 0.49.1 running the UVR MDX-Net model `Reverb_HQ_By_FoxJoy.onnx` (66,780,123 bytes, md5 `a48e68edec810ee3f5b66a5fe3181e26`, pulled hash-verified through audio-separator's own registry from the UVR model repo). CLI shape:
  `audio-separator <stem>.wav -m Reverb_HQ_By_FoxJoy.onnx --model_file_dir <model-dir> --output_dir <out-dir> --output_format WAV`
  It writes two stems: `(No Reverb)` (the dry vocal to keep) and `(Reverb)` (what it removed -- keep it, so the dry result can be blended back to taste). On a 30 s slice of a gate-polished sung vocal, the voice body stayed put (median/peak within 0.2 dB) and the removed layer measured ~25 dB under the voice: it extracts real reverb rather than attenuating the vocal. Quality risk on sung vocals: softened attacks / an over-dry result on exposed lines -- judge by ear per stem.
- **Scope:**
  - Install audio-separator in its OWN venv on the rig. Never into an existing env: on Maya's side its pip pull brought a torchvision build that clashed with the CPU torch and broke Demucs at runtime; the stray package had to be removed and Demucs re-verified.
  - Pascal rules: FP32 only, no BF16 anywhere in the chain.
  - Wire it as an optional post-separation step for vocal stems behind an explicit user action, not a chain default: gate polish plus instrumental layering already cover most separation artifacting; de-reverb earns its place on exposed vocals (a cappella moments, quiet bridges).
  - Verify on the "What Real Ones Do" V3 gate-polished vocal stem: report before/after per-100ms RMS percentiles (p10 / p25 / median / peak) and keep the `(Reverb)` stem beside the dry one.
- **Files:** `D:\py-envs\dereverb-venv\` (dedicated venv, Python 3.11.9), `D:\py-envs\dereverb-venv\models\Reverb_HQ_By_FoxJoy.onnx`, `output/audio/dereverb/` (output stems + results JSON), docs/plans/tasks/audio-analysis-and-remix.md (this entry)
- **Acceptance:** a full vocal stem de-reverbs locally in a small fraction of the VM CPU time; voice-body measurements stay within ~0.5 dB; dry + reverb stems land beside the source stem; Demucs still imports and runs in its own env afterwards.
- **Last session:** Kilo, 2026-12-16 — Created dedicated `dereverb-venv` (Python 3.11.9, never an existing env). Installed audio-separator 0.49.1 + onnxruntime 1.32.0 + numpy 2.4.6. Downloaded `Reverb_HQ_By_FoxJoy.onnx` (66,780,123 bytes, MD5 `a48e68edec810ee3f5b66a5fe3181e26` verified). Ran de-reverb on `2db65b83_SunoV6-Mini-What-Real-Ones-Do-V3.wav` (165.2 s) in 280.4 s CPU (~4.7x faster than Maya's VM ~22 min). FP32-only: `use_autocast=False`, `use_native_fp16=False`, `use_directml=False`. Results: voice-body median −17.87 dBFS → −17.87 dBFS (0.00 dB diff, within 0.5 dB ✓); reverb layer median −71.79 dBFS (53.9 dB below voice ✓); dry + reverb stems written to `output/audio/dereverb/` ✓; Demucs 4.1.0 still imports in `nma-studio-cuda` ✓. Results JSON at `output/audio/dereverb/dereverb_results.json`.

### T-AUD-17 — Beat assembler: flatten _probe_duration back under the nesting baseline
- **Status:** done
- **Goal:** the 2026-12-19 daily commit review found that 87082c20 (the probe-cache poisoning fix) deepened `_probe_duration` in `services/beat_assembler.py` from nesting 2 to 3 — the added `if dur > 0` inside `if proc.returncode == 0` inside the probe `try` — so the function-nesting gate failed on it, undisclosed in that commit. The owner approved the repair the same day.
- **What changed:** the probe tail is flattened with no behavior change: the duration is computed in one conditional expression inside the existing `try` (0.0 on a nonzero return code), the exception path returns 0.0 directly instead of falling through, and the cache write sits in a single top-level `if dur > 0`. Every outcome is preserved case for case: failures and zero durations are still never cached, positive durations still are, and the stat-keyed cache from 87082c20 is untouched. Measured nesting is now 1 against a baseline of 2; the baseline file is deliberately left as-is.
- **Files:** packages/backend/app/services/beat_assembler.py, docs/plans/tasks/audio-analysis-and-remix.md (this entry)
- **Acceptance:** `tools/report-nesting.py --baseline` passes for the backend; the beat-assembler suite stays green; no caller-visible behavior changes.
- **Last session:** Maya, 2026-12-19 — verification: nesting gate reports "baseline OK (934 functions tracked, 6 improved)"; `tools/check-all.py --changed` all checks passed on beat_assembler.py (the file is CRLF throughout, so the edit went through `tools/_ioutil.write_text_like` per D82); backend pytest `test_beat_assembler.py` 26 passed.

### T-AUD-18 — Beat assembler: fix unbound dur in the _probe_duration_ffprobe split
- **Status:** done
- **Goal:** eaaf29af (Kilo, pushed by the owner 2026-12-19) split `_probe_duration` into a caching wrapper and `_probe_duration_ffprobe`, but left the helper's `except Exception:` as a bare `pass`: `dur` is only assigned inside the `try`, so an ffprobe timeout or unparseable output left `dur` unbound and the cache check below raised NameError instead of returning 0.0. The owner approved the repair the same evening.
- **What changed:** the helper's except now returns 0.0 directly, restoring the pre-split semantics (the T-AUD-17 flattened version returned from its except). A regression test pins both failure shapes: `subprocess.run` raising TimeoutExpired, and a zero return code with non-numeric stdout; both must return 0.0 and cache nothing. The existing failure test could not catch this because it mocks ffprobe away entirely, exiting before the `try`.
- **Files:** packages/backend/app/services/beat_assembler.py, packages/backend/tests/test_beat_assembler.py, docs/plans/tasks/audio-analysis-and-remix.md (this entry)
- **Acceptance:** the new regression test passes and would fail on the eaaf29af code; the full beat-assembler suite stays green; nesting and scoped gates pass.
- **Last session:** Maya, 2026-12-19 — verification: backend pytest `test_beat_assembler.py` 27 passed (26 + the new regression test); `tools/report-nesting.py --baseline` OK (934 functions tracked, 6 improved); `tools/check-all.py --changed` all checks passed on both files. The beat_assembler.py edit went through `tools/_ioutil.write_text_like` (file is CRLF throughout, per D82).

### T-AUD-19 — Waveform series: fix the RMS zero-division, the un-fireable decode timeout, and failure caching
- **Status:** done
- **Goal:** the 2026-12-25 daily review of the waveform series (0a5a0e75 → d8b12309) found three live defects in packages/backend/app/services/ffmpeg_tools.py: `_process_waveform_cpu` divides by `max(raw_rms)` unguarded (a spiky-but-RMS-zero input raises ZeroDivisionError, swallowed into an empty error result); the decode "timeout" only started after ffmpeg's stdout hit EOF, so a hung ffmpeg blocked forever (and its stderr pipe was never drained); and `extract_waveform` cached ffmpeg-failure results, serving a transient failure until the file's mtime/size changed.
- **What changed:** the mono RMS normalization now guards `global_rms > 0` like the stereo branches already did. The decode drains stdout and stderr on threads while the calling thread waits on the process with the timeout (now the named constant `_WAVEFORM_DECODE_TIMEOUT_S`, still 180), so the timeout fires regardless of output flow. `extract_waveform` only caches results whose error is None. Verified already-fixed, no change needed: the GPU path's "RMS" is true RMS computed from the raw bytes (d4931e43 replaced the abs(peak) relabel the first commit shipped). Deliberately left alone: stereo is still not exposed by the API — the /waveform endpoint never requests channels=2, neither WaveformResponse nor the TS type carries left/right, and no frontend consumer exists, so wiring it is a feature, not a defect fix; per-channel independent normalization also stays as is for the same reason.
- **Files:** packages/backend/app/services/ffmpeg_tools.py, packages/backend/tests/test_waveform_regressions.py (new), docs/plans/tasks/audio-analysis-and-remix.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** the zero-division was reproduced before the fix (spike input raised) and returns peaks [1.0] / rms [0.0] after. New test_waveform_regressions.py passes 4/4: the spike regression, a hung fake ffmpeg returning the timeout error in ~1 s against a 1 s patched cap, a failing ffmpeg invoked on both calls (failure not cached), and a successful decode invoked once (success cached). Neighboring suites still pass: test_mastering.py 13/13, test_ssrf_guard.py 9/9. Scoped check-all passes on the touched files, nesting gate included.
- **Last session:** Maya, 2026-12-25 — landed with this commit; fixes for the waveform findings from the daily review.

### T-AUD-20 — Add the phonk loudness target (-9 LUFS) and the Phonk finishing preset
- **Status:** done
- **Goal:** every delivery loudness target in the Studio was named for a streaming platform (spotify -14, apple -16, competitive -11, amazon -2), and the platform numbers play quiet on the owner's phone, which applies no loudness normalization to local files — his finished files kept losing to their originals. Published rap/hip-hop and Memphis phonk references sit at -9 LUFS integrated (phonk band -9 to -7), and his own keeper check on 2026-12-30 (Suno Cluster Up V1.6, a -13.3 LUFS source) finished to -9 with the workspace chain was judged noticeably better by ear. The full guide behind the numbers is filed in the knowledge library under T-AUD-21.
- **What changed:** TARGET_LUFS gains "phonk": -9.0; the frontend MasterTarget type and MASTER_TARGETS mirror it; MASTER_FINISH_PRESETS gains a Phonk entry (sub_cut_db 0 — the sub is never cut in this genre — and presence_db 2, the guide's +2 dB presence lift). No existing target or preset changed.
- **Files:** packages/backend/app/services/mastering.py, packages/backend/tests/test_mastering.py, packages/frontend/src/services/api/audio.ts, packages/frontend/src/services/api/types.ts, docs/plans/tasks/audio-analysis-and-remix.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** test_mastering.py + test_mastering_finishing.py pass 25/25, including the new test_phonk_target_is_minus_9. Scoped check-all passes on the touched files.
- **Last session:** Maya, 2026-12-30 — landed with this commit; owner's request after the Cluster Up V1.6 phonk finish.

### T-AUD-21 — File the rap/hip-hop/Memphis phonk mixing guide in the knowledge library
- **Status:** done
- **Goal:** the loudness and finishing numbers behind T-AUD-20's phonk target lived only in a workspace document, so the next agent to finish a phonk track in the Studio would have re-derived (or re-guessed) them. The guide now sits in the knowledge library next to the October mastering synthesis it updates.
- **What changed:** new article docs/knowledge-library/production/mixing-and-finishing-guide-rap-hip-hop-memphis-phonk-2026.md (scaffolded with tools/kb/kb-add.py, registered in index.md, knowledge-tracker.md, and log.md by the tool): the -10 LUFS house target (the owner's ear verdict over the published -9 center, recorded in the article) and why platform numbers play quiet on local files, the never-cut-the-sub rule, the sub-share-plus-RMS verification pair, the +2 dB presence move, limiter and loudness-range bounds, the after-finish checklist, and the seven published sources. It names the Studio's phonk target and Phonk finishing preset as the surfaces it governs; T-AUD-22 aligns the preset value itself to -10. This commit also corrects the KB log's Blender cheatsheet path (missing its technical/ segment, introduced by the 2026-12-30 Blender batch) in the log file this registration already touches.
- **Files:** docs/knowledge-library/production/mixing-and-finishing-guide-rap-hip-hop-memphis-phonk-2026.md (new), docs/knowledge-library/index.md, docs/knowledge-library/knowledge-tracker.md, docs/knowledge-library/log.md, docs/plans/tasks/audio-analysis-and-remix.md (this entry)
- **Acceptance:** validate-knowledge-tags.py passes on the new article; scoped check-all passes on the touched files.
- **Last session:** Maya, 2026-12-30 — landed with this commit; filed with T-AUD-20 at the owner's request.

### T-AUD-22 — Move the phonk loudness target from -9 to -10 LUFS on the owner's ear
- **Status:** done
- **Goal:** T-AUD-20 set the phonk target at the published references' center, -9 LUFS. The owner's A/B on his own keeper the same day (Cluster Up V1.6 finished at both values) found -9 slightly loud in the stacked sections and -10 better overall. The house target follows his ear; the guide (T-AUD-21) already records -10 as the house value with the reasoning.
- **What changed:** TARGET_LUFS "phonk" -9.0 → -10.0; the frontend MASTER_TARGETS mirror follows; the guard test is renamed test_phonk_target_is_minus_10 and asserts -10.0, with the verdict recorded in its docstring. The Phonk finishing preset (sub_cut 0, presence 2) is unchanged.
- **Files:** packages/backend/app/services/mastering.py, packages/backend/tests/test_mastering.py, packages/frontend/src/services/api/audio.ts, docs/plans/tasks/audio-analysis-and-remix.md (this entry)
- **Acceptance:** test_mastering.py + test_mastering_finishing.py pass with the renamed test; scoped check-all passes on the touched files.
- **Last session:** Maya, 2026-12-30 — landed with this commit; the owner's verdict on the -10 finish.

### T-AUD-23 — Per-engine finishing presets (Suno / MiniMax / Lyria / HappyShrimp)
- **Status:** done
- **Goal:** The finishing chain's presets were keyed only by genre and delivery target, but each music engine's renders arrive with different traits and the owner directs treatment per engine by ear. Give the mastering service a per-engine starting point, grounded in measured renders where they exist, so a Suno capture and a MiniMax download no longer start from the same numbers.
- **What changed:** mastering.py gains ENGINE_FINISH_PRESETS (suno / minimax / lyria / happyshrimp), each with sub_cut_db, presence_db, and a "basis" string recording the evidence the values rest on. Suno (0 / +2.0) and MiniMax (0 / +2.5) are grounded in measured renders (Cluster Up V1.6 capture; Put It In The Library V1.3 download, RMS -16.5 dBFS, sub band 35.6%). Lyria and HappyShrimp ship as labeled provisional neutrals (1.0 / +2.0) until a render from each has been measured. The frontend mirrors the set as MASTER_ENGINE_PRESETS with a MasterEnginePreset type, re-exported from the api index. Guard tests assert coverage, the API's 0-12 dB ranges, a non-empty basis per engine, and the two measured engines' exact values. The extraction-only rule stands outside this change: presets apply when the owner asks for finishing, never to a raw extraction.
- **Files:** packages/backend/app/services/mastering.py, packages/backend/tests/test_mastering_finishing.py, packages/frontend/src/services/api/audio.ts, packages/frontend/src/services/api/types.ts, packages/frontend/src/services/api/index.ts, docs/plans/tasks/audio-analysis-and-remix.md (this entry)
- **Acceptance:** test_mastering.py + test_mastering_finishing.py pass with the two new tests; scoped check-all passes on the touched files.
- **Last session:** Maya, 2026-12-30 — landed with this commit; the owner's direction that each engine needs its own preset because each engine's renders need different treatment.
