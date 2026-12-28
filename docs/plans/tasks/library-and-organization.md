# Tasks — Library & Organization

Area map + behavior ledger: `docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` §3.1
Rules: `docs/plans/tasks/README.md`

### T-LIB-01 — Make media-library search reliable at real scale
- **Status:** done
- **Goal:** Media-library search finds items by name/tag reliably at the
  owner's real library size; no silent zero-result traps.
- **Files:** packages/frontend/src/features/media-library/,
  packages/backend/app/api/ (media-library routes)
- **Acceptance:** Ledger §3.1 — a named item is findable by search and by
  tag filter in the live UI.
- **Last session:** Kilo, 2026-10-27 — extended search to match tag names
  in addition to filename/relative_path; added tagFilter to FilterState;
  added tag dropdown pill filter to FilterBar (color-coded, "All" clear);
  wired tags from useMediaLibrary through useFileFilters + FilterBar +
  MediaLibrary; added tagFilter to page-reset effect deps. tsc + lint +
  891 vitest all pass.

### T-LIB-02 — Fix vision-review findings on media library pages
- **Status:** done
- **Goal:** One screenshot → vision-analyze → fix → re-verify cycle on the
  media library pages in their post-Oct-24 state.
- **Files:** packages/frontend/src/features/media-library/
- **Acceptance:** Findings from the qwen3.5 prompt family addressed or
  explicitly deferred with reasons in Last session.
- **Last session:** Kilo, 2026-10-27 — captured screenshot of /library,
  analyzed via ollama-tools_analyze_image (gemma4:e2b-it-qat). Findings:
  (1) Filenames truncated without tooltips — ALREADY FIXED: FileCard.tsx
  line 184 has `title={file.filename}`. (2) No empty state — ALREADY FIXED:
  FileGrid.tsx lines 34-39 render "No files found matching your criteria".
  (3) Footer/bottom nav redundancy — DEFERRED: pre-existing design concern
  outside scope of this polish pass. (4) Top "Library" icon vs bottom
  "Media Library" text — DEFERRED: pre-existing design concern.

### T-LIB-03 — Strip hash prefixes from audio selector display names
- **Status:** done
- **Goal:** Audio files carrying stacked content-hash prefixes (e.g.
  `5eab45eb_3a288113_music_video.m4a`) render as cleaned names
  (`music video`) in FileCard via the shared `audioDisplayName` helper
  (D16 selector consistency); raw filename preserved on tooltip and in
  rename. Scoped `/library/audio` page hides its file-type chips since it
  is already audio-scoped.
- **Files:** packages/frontend/src/features/media-library/components/FileCard.tsx,
  packages/frontend/src/features/media-library/components/FilterBar.tsx,
  packages/frontend/src/features/media-library/MediaLibraryView.tsx
- **Acceptance:** /library/audio shows cleaned audio names with raw name
  preserved in title/aria-label; file-type chips hidden on the scoped
  audio page; tsc + eslint + vitest all pass; verified live against the
  running backend (82 audio files, pagination + playback working).
- **Last session:** Cline, 2026-10-29 — vision-reviewed /library/audio,
  found raw hash names displayed and type chips shown on scoped page;
  applied all three fixes; verified live.

### T-LIB-04 — Normalize all task blocks to the R1 format
- **Status:** done
- **Goal:** Every task block in `docs/plans/tasks/` matches R1 of
  `docs/knowledge-library/production/organizational-consistency-2026.md`: em-dash
  heading, all five fields present, status in the canonical vocabulary;
  the three `T-PLT-XX` placeholder blocks are numbered or converted to
  plain backlog lines. Formatting only — no task content changes.
- **Files:** docs/plans/tasks/*.md
- **Acceptance:** `python tools/validation/check-consistency.py` reports zero R1
  violations, and an independent recount finds the same tasks with the
  same statuses as before the sweep (nothing lost, nothing invented).
- **Last session:** Orion, 2026-11-06 — census measured the drift (43
  hyphen headings, 13 blocks missing Acceptance, 11 missing Last
  session, 3 placeholder IDs); spec + checker landed in the same commit
  as this item. The sweep itself is this item.
- **Last session:** Devin, 2026-11-06 — sweep landed: 82 hyphen
  headings converted to em dash across audio-analysis-and-remix,
  platform-and-workflow, visualizer; the three `T-PLT-XX` blocks
  numbered T-PLT-37/38/39; 26 missing Acceptance/Last-session fields
  backfilled with honest "predates R1" entries (no content invented).
  `check-consistency.py` now reports 127 blocks, zero R1 violations.
  Acceptance met: checker clean; statuses untouched (formatting only).

### T-LIB-05 — Reconcile the three library ledgers to one source
- **Status:** done
- **Goal:** `index.md` listings, `knowledge-tracker.md` sections, and the
  Tags Index counts agree with each other and with the files on disk,
  per R2–R4 of the consistency doc: `visualization-effects` gets one
  primary category (cross-refs become see-also), meta files are
  classified per R4, `animatediff-evolved-2026` is categorized, and the
  tracker's library total (113, vs 121 files on disk) is corrected.
- **Files:** docs/knowledge-library/index.md,
  docs/knowledge-library/knowledge-tracker.md, frontmatter of affected
  docs
- **Acceptance:** `tools/validation/check-consistency.py` R2/R4 census is clean;
  the docs gate's knowledge-tags check passes (the `#research says 20,
  actual 21` class of failure is gone); every printed count in the three
  ledgers is reproducible from the files.
- **Last session:** Orion, 2026-11-06 — census table in the consistency
  doc records the three-way disagreement this item closes.
- **Last session:** Devin, 2026-11-06 — ledgers reconciled:
  `animatediff-evolved-2026` listed under Research & Reference in
  index.md; the `visualization-effects` triple-listing was a checker
  false positive (see-also `[[links]]` on consolidated-doc bullets were
  counted as category listings) — fixed `check-consistency.py` to count
  each bullet's primary link only, matching R2's see-also allowance;
  tracker total corrected 113 → 117 content docs (R4 meta exclusion
  stated explicitly). `check-consistency.py` and
  `validate-knowledge-tags.py` both clean; every ledger count now
  reproduces from frontmatter via the validators.

### T-LIB-06 — Wire check-consistency.py into the docs gate
- **Status:** done
- **Goal:** `tools/check-all.py` runs the consistency checker so format
  and ledger drift fail the gate instead of accumulating silently.
- **Files:** tools/check-all.py, tools/validation/check-consistency.py
- **Acceptance:** A check-all run shows a consistency section; the gate
  passes with it included. Land only after T-LIB-04 and T-LIB-05 bring
  the census to zero (or wire it report-only first, by owner decision).
- **Last session:** Orion, 2026-11-06 — checker written and run
  standalone in the consistency commit; wiring deliberately deferred
  until the census is clean.
- **Last session:** Devin, 2026-11-06 — wired as hard gate "consistency"
  in `tools/check-all.py` (census reached zero under T-LIB-04/05, so no
  report-only phase needed); `_check_relevant` scopes it to docs/
  changes; docstring check list renumbered. Acceptance met: check-all
  run shows the consistency section and passes with it included.

### T-LIB-07 — Scan all of output/ so generated media is always listed
- **Status:** done
- **Goal:** Every media file a producer writes under `output/` appears in
  the Media Library without per-directory code changes; package-local
  render output (`packages/video-editor/output/`) is reachable too.
- **Files:** packages/backend/app/api/outputs_scanner.py,
  packages/frontend/src/features/media-library/hooks/useMediaFiles.ts,
  packages/frontend/src/state/outputStore.ts
- **Acceptance:** `GET /api/outputs?limit=500` returns media from every
  producer subdir (stems, remixes, packages-output, videos, music,
  previews, video-editor, comfyui, generated_3d, ...); internal dirs
  (logs, caches, beat_data, thumbnails, screenshots, quarantine-*) and
  frame-sequence dumps (frame_0001.png / f000123.png) stay excluded; the
  library UI fetches past the API's 500/page cap so nothing is silently
  truncated.
- **Last session:** Devin, 2026-11-07 — replaced the hardcoded 5-subdir
  scan list with recursive coverage of every non-excluded top-level dir
  under `output/` (`_SCAN_EXCLUDE_DIRS` + quarantine prefix +
  `_FRAME_SEQ_RE` + media-ext filter via `get_file_type`); per-file logic
  extracted to `_scan_file`; `_get_dir_mtime` watches the same tree via
  `_iter_scannable_dirs`. Added `output/video-editor` junction →
  `packages/video-editor/output` (machine-local, output/ is gitignored —
  recreate with `New-Item -ItemType Junction` if output/ is wiped) so
  Remotion CLI renders list and serve under `output_base`. Frontend:
  `useMediaFiles` paginates `/api/outputs` until `total` is reached;
  outputStore default limit 200→500. Verified live: API returns 409
  outputs across 16 top dirs (was ~10 from 5 dirs); tsc errors seen are
  unrelated untracked admin-page WIP; eslint clean on touched files.

### T-LIB-08 — Asset registry: track↔asset join table (schema v25)
- **Status:** done
- **Goal:** Answer "which track has which stems, models, textures,
  prompts, audio sources" from one queryable place instead of
  scavenging per-producer columns (tracks.comfyui_visual_ids,
  jobs.output_path, filesystem stem dirs).
- **Changes:** migration `_migrate_v25` adds `assets` table
  (id, kind, path, name, track_id, audio_id, source, meta JSON,
  created_at + indexes on track/audio/kind/source); SCHEMA_VERSION
  24->25. `services/asset_registry.py`: `register_asset` (never
  raises — bookkeeping must not fail producers), `list_assets`,
  `assets_for_track` grouped summary. `api/assets.py` router:
  GET /api/assets (filters), GET /api/assets/track/{id} (by-kind
  counts + rows), POST /api/assets (manual register). gen3d
  `_postprocess_glb` registers every finished GLB as kind=model_3d
  with role/prompt_id/budget verdict/texture stage in meta.
- **Files:** packages/backend/app/core/{migrations,connection}.py,
  packages/backend/app/services/asset_registry.py (new),
  packages/backend/app/api/assets.py (new), packages/backend/app/main.py,
  packages/backend/app/services/gen3d/gen3d_service.py,
  docs/plans/tasks/library-and-organization.md.
- **Verification:** all 25 migrations run clean on a fresh in-memory
  DB; live backend restarted -> PRAGMA user_version=25, assets table
  live; POST /api/assets registered hero_dj.glb (id returned);
  GET /api/assets?kind=model_3d returns it; ruff clean on touched
  files.
- **Acceptance:** satisfied — registry live, first producer wired,
  endpoint verified. Remaining: wire more producers (comfyui images,
  stems separation, blender exports) and a library-UI surface.
- **Last session:** Devin, 2026-11-08 — implemented + verified + committed.

### T-LIB-09 — Repair /library page broken by API-layer rewrite (db2110ca)
- **Status:** done
- **Goal:** Restore http://localhost:5173/library after the typed-fetch
  API rewrite left the route rendering an empty shell / "Error loading
  files".
- **Changes:** two one-line-class fixes in the rewritten layer.
  (1) `services/api/core.ts` dynamically imported `./portConfig`, which
  lives one level up at `services/portConfig.ts` — Vite returned HTTP
  500 for the module, killing the whole import graph (blank page).
  Fixed to `../portConfig`. (2) `services/api/typed-fetch.ts` derived
  the error label via `new URL(url)` which throws `Invalid URL` on
  every relative URL (`/api/...`) — so every typed-fetch call
  (media-library org endpoints, jobStore fetchJobs/fetchQueueStats,
  etc.) rejected before the request even mattered. Fixed to resolve
  against `window.location.origin` with a split("?") fallback.
- **Files:** packages/frontend/src/services/api/core.ts,
  packages/frontend/src/services/api/typed-fetch.ts,
  docs/plans/tasks/library-and-organization.md.
- **Verification:** Playwright probe before: HTTP 500 on
  /src/services/api/core.ts, empty #root. After: page renders, no
  console/page errors, no "Error loading files", Favorites/Collections/
  Trash counts populated (1/1/2), file rows list real output/ media
  (names, types, sizes, dates, actions). Direct curl checks:
  /api/outputs?limit=500 returns 511 total in ~3.4s; all five
  /api/media-library endpoints 200. Remaining console noise: React 19
  uncached-promise dev warnings (pre-existing) and ERR_ABORTED media
  range/preload requests (normal browser behavior).
- **Acceptance:** satisfied — /library loads data end-to-end.
- **Last session:** Devin, 2026-11-08 — diagnosed via Playwright +
  Vite error overlay, fixed both import/URL bugs, re-verified live.

### T-LIB-10 — Repair db2110ca API-layer type surface (type+lint gates)
- **Status:** done
- **Goal:** The db2110ca typed-fetch rewrite left ~309 TS errors and 2
  ESLint errors across services/api + consumers, keeping origin/main
  red for every agent's pre-push gates.
- **Changes:** restored the public type surface the rewrite dropped —
  re-exported shared/job/port types from types.ts, added missing type
  exports across ~20 api modules (ollama, data, database, generation,
  video-render, mcp-*, media, docs, remix), fixed semantic mismatches
  (method leaking into Omit<RequestInit>, base vs BASE, SSE event
  unions, DocsBootstrap vs real /api/docs/bootstrap shape, remix
  lineage vs /api/audio/remix/by-track, Generate3DRequest guidance_scale,
  jobStore shared Job/QueueStats). Test-side: made analyzedEnergy
  optional in unity.ts inline frame types (matches ?? energy fallback),
  added missing mockApiResponse helper to tests/helpers.ts (vst-host.spec
  imported it since 48c3903a). Lint: replaced types.ts STEM_NAMES const
  with a literal StemName union, fixed no-useless-assignment in
  typed-fetch label derivation.
- **Files:** packages/frontend/src/services/api/* (27 modules),
  packages/frontend/src/state/jobStore.ts,
  packages/frontend/src/features/generate3d/useGeneration3D.ts,
  packages/frontend/src/features/hyperframes/HyperFramesPage.tsx,
  packages/frontend/tests/helpers.ts,
  docs/plans/tasks/library-and-organization.md.
- **Verification:** pnpm type-check = 0 errors (was ~309);
  eslint src = 0 errors (was 2; 2559 pre-existing warnings unchanged).
- **Acceptance:** satisfied — type and lint gates green; commit+push
  unblocked for the whole tree.
- **Last session:** Devin, 2026-11-08 — finished the repair under
  board claim devin-api-repair, gates verified locally before push.

### T-LIB-11 — NSFW gate: flagged items out of every general list, one gated section
- **Status:** done
- **Goal:** Flagged media is permanently absent from the home Recent Videos
  and every general library/list surface, and lives in one dedicated section
  (`/nsfw`) behind a `show_nsfw` setting that defaults to false. Enforcement
  is server-side: while the gate is off, the item and its thumbnail never
  reach the client at all (no placeholder card, no hidden-item count, no
  blurred thumbnail, no gap in the grid).
- **Approach:** the flag is the per-item `nsfw` **tag** that already exists
  (D79) — no schema change, no second store of item metadata. `core/nsfw.py`
  holds the flag and the gate; `visible_outputs()` in `outputs_scanner.py` is
  the single choke point for `/api/outputs`, `/recent` and `/{file_type}`; the
  path-only library lists (favorites, collections, tags, trash, organization)
  drop flagged paths; the `nsfw` tag itself is withheld from
  `/api/media-library/tags` while the gate is off so no filter chip advertises
  the hidden section.
- **Files:** packages/backend/app/core/nsfw.py (new),
  packages/backend/app/api/outputs_endpoints.py,
  packages/backend/app/api/outputs_scanner.py,
  packages/backend/app/api/outputs_models.py,
  packages/backend/app/api/media_library.py,
  packages/backend/app/api/integrations_config.py,
  packages/backend/app/core/config.py,
  packages/backend/tests/test_nsfw_gate.py (new),
  packages/frontend/src/features/media-library/NsfwLibrary.tsx (new),
  packages/frontend/src/features/media-library/MediaLibraryView.tsx,
  packages/frontend/src/features/media-library/hooks/useMediaFiles.ts,
  packages/frontend/src/state/nsfwStore.ts (new),
  packages/frontend/src/features/settings/Settings.tsx,
  packages/frontend/src/components/layout/Layout.tsx,
  packages/frontend/src/components/layout/Sidebar.tsx,
  packages/frontend/src/App.tsx, config/settings.json.
- **Verification:** tsc -b = 0; py_compile = 0; ruff clean on every touched
  file; 8 new pytest cases; 17/17 live API checks against the running backend
  — with the gate off the item and its cover path are absent from
  `/api/outputs`, `/recent?limit=4` and `/recent?limit=200`, the list total
  drops 625 -> 624 (no hidden-item count) and a 4-item recent grid still
  returns 4 items (no gap); with the gate on it appears in
  `/api/outputs/nsfw` and is still absent from the home feed. Rendered DOM
  with an item flagged: library search returns the standard empty state with 0
  cards and no hidden/blurred text, and the thumbnail URL is not in the DOM.
  `/about` footer and `/api/logs/presence` (v1.5, 4 people: Maya, Kilo, ERNIE,
  Devin) changed — Kilo badged by its current model from config.
- **Acceptance:** satisfied — default-off gate, server-side exclusion, one
  commit `6f8a86fb`. Temporary test flag on `audio/test-demo.roll.png` was
  reverted; the empty `nsfw` tag row it created was deleted.
- **Last session:** Kilo, 2026-11-20 — built the gate end to end (explore
  finding: tags array already existed, so the flag is the tag), verified live
  against the dev backend, then left the stack running. Note: Devin's voice
  route/nav hunks were in App.tsx/Sidebar.tsx when they were staged, so those
  few hunks landed inside this commit — acknowledged in
  tools/model-reliability/observed.jsonl.
