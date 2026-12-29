# Tasks — Integrations

Area map + behavior ledger: `docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` §3.8
Rules: `docs/plans/tasks/README.md`
Principle: integrate at arm's length, never in-place; nav by job, not
by vendor.

### T-INT-01 — Design the nav-by-job reorganization (Create / Library / Analyze / Render / System)
- **Status:** done
- **Goal:** A written mapping of every current nav destination into
  Create / Library / Analyze / Render / System, with engines (Remotion,
  HyperFrames, ComfyUI UI) demoted behind their workflow.
- **Files:** docs/ux/nav-by-job-reorganization-2026-10.md
- **Acceptance:** Every destination accounted for in the mapping; owner
  approves before T-INT-02 starts.
- **Last session:** Kilo, 2026-10-27 — wrote
  docs/ux/nav-by-job-reorganization-2026-10.md with full mapping of all
  28 routes + 4 redirects into 5 job groups (Create / Library / Analyze /
  Render / System). Engines demoted behind workflow in URLs (no engine
  names in paths). Backward-compatible redirects for all old routes.
  Ready for owner approval before T-INT-02.

### T-INT-02 — Implement the nav-by-job regrouping in Sidebar and routes
- **Status:** done
- **Goal:** T-INT-01's mapping implemented.
- **Files:** packages/frontend/src/App.tsx, packages/frontend/src/components/layout/Sidebar.tsx
- **Acceptance:** All pages reachable under the new grouping; no route
  lost (route inventory compared before/after).
- **Last session:** Kilo, 2026-10-27 — Reorganized Sidebar.tsx NAV_GROUPS
  from 5 groups (Home/Create/Generate/Manage/System) to 5 job-based
  groups (Create/Library/Analyze/Render/System). Updated App.tsx routes
  to match new paths with backward-compatible redirects for all 24 old
  routes. Sidebar brand link → /system, CTA → /create/music-video,
  diagnostics link → /system/health. Removed unused Generation3DPage
  import, fixed duplicate ROUTE_TITLES keys. tsc clean, eslint clean,
  891/891 vitest pass.

### T-INT-03 — SSRF guard on the CUDA analyze-audio URL fetch: resolve and re-validate
- **Status:** done
- **Goal:** the 2026-12-25 daily review of f370df51 found its `_is_ssrf_safe()` only rejected literal IPs: a DNS name resolving to a private address, non-canonical loopback spellings (127.1, 2130706433, 0x7f.0.0.1), and redirect targets all passed unchecked, so the user-supplied `audio_url` fetch was not actually SSRF-safe.
- **What changed:** in packages/backend/app/api/integrations_misc.py, the guard now resolves the host with getaddrinfo (which also normalizes the non-canonical spellings to the addresses they mean) and requires every resolved address to be globally routable; resolution failure refuses. The fetch no longer uses urlopen's automatic redirects: `_fetch_public_url_bytes` follows redirects manually (max 5) and re-validates each Location through the guard before fetching it. The endpoint runs the now-blocking check off the event loop via asyncio.to_thread. Residual, stated plainly: a DNS answer could still change between validation and connect (rebinding); closing that needs connect-to-validated-IP plumbing and is out of scope here.
- **Files:** packages/backend/app/api/integrations_misc.py, packages/backend/tests/test_ssrf_guard.py (new), docs/plans/tasks/integrations.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** new test_ssrf_guard.py passes 9/9 (literal and non-canonical loopback, DNS-to-private, mixed answers, unresolvable, scheme/local-name rejects, redirect-to-private refused before fetch, redirect-to-public followed). Scoped check-all passes on the touched files, nesting gate included.
- **Last session:** Maya, 2026-12-25 — landed with this commit; fix for the f370df51 finding from the daily review.

### T-INT-04 — Migrate pre-relocation transcripts into output/transcriptions/
- **Status:** done
- **Goal:** 08de279a (2026-12-25 daily review) moved TRANSCRIPT_DIR from the project root to output/transcriptions/ with no migration, so every transcript written before the move became unreadable (the only reader, get_transcript_path, resolves against the new dir) and the new main.py startup guard warns about the leftover legacy directory forever.
- **What changed:** packages/backend/app/services/transcription.py now migrates at import: any file in the legacy PROJECT_ROOT/transcriptions dir that does not already exist under TRANSCRIPT_DIR is moved over (never overwriting a newer transcript), and the legacy dir is removed once empty, which also retires the startup warning for migrated installs. A failed move logs a warning and never breaks import.
- **Files:** packages/backend/app/services/transcription.py, packages/backend/tests/test_transcript_migration.py (new), docs/plans/tasks/integrations.md (this entry), tools/model-reliability/observed.jsonl
- **Acceptance:** new test_transcript_migration.py passes (subprocess import with a prepared legacy dir: probe file lands in output/transcriptions/ with content intact, emptied legacy dir removed); the existing transcription suites still pass (23/23 across the migration, language, pairing, and VAD tests). Scoped check-all passes on the touched files.
- **Last session:** Maya, 2026-12-25 — landed with this commit; fix for the 08de279a finding from the daily review.

### T-INT-05 — Gate the Blender adapter's cloud generation passthroughs under the free-tier boundary

- **Status:** done
- **Goal:** The owner ruled (2026-12-29) that a cloud generation endpoint may be present in the Studio only when the provider API has a recurring free tier (one-time signup credits do not count). The mcp-for-blender migration (a44ba808) and its passthroughs (940fdc37) brought four cloud generation methods into the Blender adapter; audit them against the ruling and gate whatever fails it.
- **Files:** packages/backend/app/adapters/blender_adapter.py, docs/plans/tasks/integrations.md (this entry).
- **Acceptance:** every cloud generation passthrough that fails the ruling refuses with a clear boundary error instead of calling out; the audit and its evidence are recorded in the code; local Blender control and the local ComfyUI generation routes are untouched; scoped gates pass.
- **Last session:** Maya, 2026-12-29 -- audit, checked against vendor pages the same day: Tripo's API price list is pay-as-you-go (the free plan's 200 monthly credits are a Studio/MCP allowance and free output is public and non-commercial); Meshy's own help center states API access is not on the Free plan; Hyper3D Rodin gates its API behind the Business plan; the Gemini API lists image output as not available on the free tier for every current Nano Banana model; the MiniMax video API is prepaid per second with no free tier; Tencent Hunyuan shows no recurring free API tier; and the upstream Premium route is itself a paid credit product. All four passthroughs (generate_3d, rig_model, generate_image, generate_video) now refuse via a shared _reject_cloud_generation gate naming the ruling, with the full audit in a module comment; the mock surface no longer advertises the four commands or fakes success for them. The implementations stay in place below the gate so a route can be re-enabled with fresh evidence of a recurring free tier. Evidence: all four methods exercised directly and raise the boundary RuntimeError; scoped check-all passed; test_gpu_workload_attribution 7 passed.
