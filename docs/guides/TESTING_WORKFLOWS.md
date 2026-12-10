# Automated Testing Workflows

This document describes the three new testing systems added to Native Media AI Studio that go beyond simple pass/fail validation and actively hunt for hidden issues.

---

## 0. Playwright E2E Testing Patterns

**Purpose:** Frontend end-to-end tests validate real browser behavior, routing, SSE integration, and UI rendering against a live Vite dev server.

**Full guide:** `docs/knowledge-library/technical/playwright-e2e-2026.md` — the suite layout,
the two-tsconfig split, the shared helper vocabulary, the Playwright 1.64
typing traps, and the October 2026 features worth adopting (test locks,
`--only-changed`, `init-agents`). This section stays the short version of
the runner contract.

### Critical Pattern: Redirect Assertions

React Router's client-side `<Navigate>` fires asynchronously after `domcontentloaded`. A common race condition occurs when tests check `page.url()` immediately after `navigateWithWait()`:

```ts
// ❌ BAD — races the client-side redirect
await navigateWithWait(page, '/music-video');
expect(page.url()).toContain('/music-video-wizard'); // sees /music-video

// ✅ GOOD — toHaveURL retries until the redirect settles
await navigateWithWait(page, '/music-video');
await expect(page).toHaveURL(/\/music-video-wizard/);
```

**Helper:** Use `expectRedirectedTo(page, pattern)` from `tests/helpers.ts` for redirect assertions.

### Playwright Runner Safety

`packages/frontend/playwright.config.ts` uses explicit timeouts so a failed locator or navigation does not consume the entire test budget:

- Test timeout: 60 seconds
- Expect timeout: 10 seconds
- Action timeout: 10 seconds
- Navigation timeout: 30 seconds
- Browser capture/debug scripts under `tests/browser/` are excluded from automatic discovery

`navigateWithWait()` waits for both the React root and the app shell. If startup fails, the failure includes the requested path, final URL, and browser console/page errors, which makes Vite module-loading and hydration failures diagnosable from the test output.

The Playwright suite runs against the loopback Vite server (`127.0.0.1:5173`) and uses the configured `baseURL`; keep the dev server and Playwright origin aligned when changing ports.


Route handlers in `tests/helpers.ts` are composable — individual mock functions (`mockApiHealth`, `mockApiQueueEmpty`, `mockApiSystemHealth`, etc.) do **not** call `cleanupRoutes()` internally. This allows stacking multiple mocks in one test without interference. Always call `cleanupRoutes(page)` in `beforeEach` or `afterEach` to reset between tests.

### Three.js Studio audit checks

Two standalone browser scripts regression-test the `/three-js-studio` UX audit
(`docs/ux/three-js-visualizer-review-2026-09-29.md`). They live under
`packages/frontend/tests/browser/` (excluded from Playwright discovery), need a
dev server on `127.0.0.1:5173`, assert zero console errors, and exit non-zero
on failure:

```bash
node packages/frontend/tests/browser/audit/three-studio-audit-checks.mjs   # F2-F6/F9 — 10 checks
node packages/frontend/tests/browser/audit/three-studio-dispose-check.mjs  # F1 — geometry/textures dispose on removal
node packages/frontend/tests/browser/audit/polish-audit-shots.mjs           # screenshot all main routes → tests/browser/out/polish/
node packages/frontend/tests/browser/audit/polish-audit-av-shots.mjs        # visualizer idle/playing + kinetic + studio
node packages/frontend/tests/browser/audit/polish-audit-viz-modes.mjs       # visualizer FX/2D/3D modes
node packages/frontend/tests/browser/audit/polish-audit-viz-2d3d.mjs        # visualizer 2D + 3D with track
node packages/frontend/tests/browser/audit/polish-audit-viz-audio.mjs        # visualizer with audio playing (all modes)
```

### SSE / Polling SPAs

- `navigateWithWait` uses `domcontentloaded` + a stable locator, **not** `networkidle`, which is known to cause flakiness with SSE/polling SPAs.
- SSE events are dispatched via `dispatchSseEvent(page, event)` which feeds messages into the live `sseService` exposed on `window.__sseService`.

---

## 1. AI Test Generation (`scripts/ai-test-generator.py`)

**Purpose:** Uses your local Ollama coding model to inspect backend source files, identify untested branches and edge cases, and generate pytest tests for uncovered paths.

**How it works:**
- Parses Python AST to find functions with conditional branches (`if/elif/else`, `for`, `while`, `try/except`)
- Builds a structured prompt describing the module, existing tests, and branch points
- Sends the prompt to Ollama (`gemma4:e2b-it-qat` by default — `DEFAULT_MODEL` in the script, configurable via `--model` or `OLLAMA_TEST_MODEL`)
- Extracts Python code from the response and writes it to `tests/test_ai_generated_<module>.py`
- Optionally runs `pytest` on the generated file to verify it passes (`--verify`)

**Usage:**

```bash
# Dry-run: see what would be generated without writing files
python scripts/ai-test-generator.py --dry-run

# Generate tests for a specific file
python scripts/ai-test-generator.py --path app/api/jobs.py --verify

# Generate tests for all high-value backend modules
python scripts/ai-test-generator.py --all --verify

# Use a different Ollama model
python scripts/ai-test-generator.py --all --model qwen2.5:14b
```

**Output:** New test files in `packages/backend/tests/` named `test_ai_generated_<module>.py`.

**Caveats:**
- Requires Ollama running locally with the specified model pulled
- Generated tests may need manual tweaking to match exact API contracts
- Use `--verify` to catch generated tests that don't compile/pass before committing

---

## 2. Visual Regression (`packages/frontend/tests/visual/run_visual_tests.py`)

**Purpose:** Captures screenshots of every frontend page and uses a local Ollama vision model to detect UI breakage, missing components, and rendering regressions that unit tests miss.

**How it works:**
- Launches headless Chromium via Playwright
- Navigates to each route defined in `PAGES` (Dashboard, Queue, Health, ImageGeneration, etc.)
- Waits for React hydration + lazy-loaded chunks
- Captures a viewport screenshot per page
- Runs a pixel-diff against the baseline screenshot (if one exists)
- Sends the screenshot to Ollama vision (`gemma4:e2b-it-qat` by default) with a structured QA prompt
- Parses the vision model's JSON response for `status: pass|fail|warn` and `issues[]`
- Writes a timestamped JSON report to `packages/frontend/tests/visual/reports/`

**Usage:**

```bash
# First run: capture baselines (do this when UI is known-good)
python packages/frontend/tests/visual/run_visual_tests.py --update-baselines

# Subsequent runs: compare against baselines + vision analysis
python packages/frontend/tests/visual/run_visual_tests.py

# Use a different vision model
python packages/frontend/tests/visual/run_visual_tests.py --model gemma4:e2b-it-qat
```

**Output:**
- `packages/frontend/tests/visual/baselines/<PageName>.png` — reference screenshots
- `packages/frontend/tests/visual/reports/visual_report_<timestamp>.json` — per-page results with pixel-diff percentages and vision model findings

**Interpreting results:**
- `pixel_diff < 2%` → pass
- `2% ≤ pixel_diff < 10%` → warn (check diff image)
- `pixel_diff ≥ 10%` → fail (major visual change)
- Vision model `status: fail` with `issues[]` → inspect the listed UI problems

**Caveats:**
- Requires Playwright + Chromium (`playwright install chromium`)
- Requires Ollama vision model running
- First run will fail until baselines are captured with `--update-baselines`
- Pixel diff is sensitive to font rendering differences between runs; use vision analysis as the primary signal

---

## 3. Backend Integration Harness (`packages/backend/tests/integration/run_integration_tests.py`)

**Purpose:** Exercises real end-to-end flows against the FastAPI app that unit tests can't cover — job lifecycle, SSE streaming under load, health endpoint resilience, WebSocket fallback, concurrent job creation, and queue stats accuracy.

**How it works:**
- Uses `httpx.AsyncClient` with `ASGITransport` to hit the app in-process (no network)
- `temp_db` fixture swaps the SQLite DB to a throwaway file per test and resets the global queue manager
- Queue unit tests clear in-memory jobs, subscribers, and event state before each test
- Retry-bound tests stub production backoff so assertions test retry state, not wall-clock delays
- Tests create jobs via the REST API (not direct DB writes) to exercise the real contract
- Mock adapters (`SlowAdapter`, `MockAdapter`) simulate slow/flaky external services
- Concurrent tests use `asyncio.gather` and `threading` to surface race conditions

**Current test classes:**

| Class | What it tests |
|-------|---------------|
| `TestJobLifecycleIntegration` | Create, retrieve, cancel, retry, delete, filter, clear jobs via API |
| `TestQueueEventDrivenIntegration` | Event-driven processor wake via `asyncio.Event` |
| `TestSSEStreamingIntegration` | Concurrent SSE subscribers + capacity rejection |
| `TestHealthResilienceIntegration` | Health timeout behavior with slow/flaky adapters |
| `TestWebSocketIntegration` | WS HTTP fallback 426 + root endpoint |
| `TestConcurrentJobCreation` | 20 concurrent enqueues — no duplicate IDs |
| `TestSSEKeepaliveIntegration` | Connect/disconnect lifecycle |
| `TestQueueStatsAccuracy` | Stats reflect DB state after mutations |
| `TestAdapterThreadSafety` | Concurrent `_ensure_init` from 5 threads |

**Usage:**

```bash
# Run all integration tests
pytest packages/backend/tests/integration/run_integration_tests.py -v

# Run a specific class
pytest packages/backend/tests/integration/run_integration_tests.py::TestJobLifecycleIntegration -v

# Run with coverage
pytest packages/backend/tests/integration/run_integration_tests.py --cov=app --cov-report=term-missing
```

**Output:** 20 passing integration tests (as of current run). Failures indicate real behavioral regressions.

---

## 4. AI Test Failure Analyzer (`scripts/ai-test-analyzer.py`)

**Purpose:** When pytest fails, sends the failure output to Ollama and gets a structured diagnosis with root cause, affected code, suggested fix, and prevention strategy.

**Usage:**

```bash
# Run pytest and analyze the last failure
python scripts/ai-test-analyzer.py --last-failure

# Analyze a saved pytest output file
python scripts/ai-test-analyzer.py --pytest-output /path/to/pytest_output.txt

# Use a different model
python scripts/ai-test-analyzer.py --last-failure --model qwen2.5:14b
```

**Output:** Text analysis printed to stdout with:
1. ROOT CAUSE
2. AFFECTED CODE
3. SUGGESTED FIX
4. PREVENTION

---

## Quick Start: Full Automated Testing Pipeline

```bash
# 1. Unit tests (existing)
cd packages/backend
pytest tests/ -v --tb=short

# 2. Integration tests (new)
pytest packages/backend/tests/integration/run_integration_tests.py -v --tb=short

# 3. AI-generated tests (new)
python ../../scripts/ai-test-generator.py --all --verify

# 4. Visual regression (new, requires frontend server on :5173)
python ../../packages/frontend/tests/visual/run_visual_tests.py

# 5. Media library E2E (new)
pnpm exec playwright test packages/frontend/tests/media-library.spec.ts

# 6. If any test fails, analyze with AI
python ../../scripts/ai-test-analyzer.py --last-failure
```

---

## Requirements

- **Python:** 3.11+ (project standard: 3.11.9 nma-studio-cuda, 3.14 studio-tools)
- **Ollama:** Running locally with models pulled:
  - `gemma4:e2b-it-qat` (vision/test generation — project default; the only
    local vision model since the `qwen3-vl:*`/`minicpm-v:*` prune of
    2026-10-22, decision-log D37/D46/D47)
- **Playwright:** `pip install playwright && playwright install chromium`
- **Backend:** Running or testable via ASGI transport (no external services needed for most tests)

---

## Frontend unit-test coverage inventory

Moved out of `AGENTS.md` on 2026-10-02: an agent loading that file at start-up
was paying ~340 tokens for a changelog it could obtain by running the tests, and
the inventory goes stale every time a suite is added. The *conventions* stay in
`AGENTS.md` (colocated `src/**/*.test.ts`, why vitest rather than Playwright for
pure logic); only the inventory lives here.

  Covered so far: `keyPalette.ts` (chroma→hue, Q5), `audioTiming.ts`
  (latency/beat clock), `lyricsSync.ts` (LRC parsing and lookup),
  `canvas2dHelpers.ts` (colour/easing/noise), `canvas2dModeBudget.ts` (per-mode
effect budget and its runtime cap), and `motion/` (the motion
  vocabulary — 151 assertions over easing, springs, all ten moves, the impulse
  trigger and the frame driver). All six suites were mutation-checked;
  `motion/` against 6 seeded faults (isotropic flare, `γ = c/(2√k)` instead of
  `c/2`, the pre-drop freeze boundary flipped, ratchet off-by-one, impulse
  priming removed, driver ignoring the vacuum), each caught by 1–8 assertions;
  `canvas2dModeBudget.ts`/`canvas2dHelpers.ts` against 5 (cap removed, firing
  condition ignored, unknown mode falling back to a real budget, vignette not
  halved, smoothing made symmetric), each caught by 1–5.
  `visualizerHelpers.ts` is now covered too — the mode-list consistency
  assertions live in `canvas2dModeBudget.test.ts` because they compare the
  budget against `CANVAS_2D_MODES`. That drift was real: `aurora` was
  implemented, budgeted and unit-tested but absent from the picker, so no user
  could reach it. As of 2026-10-13 the last three pure modules are covered
  too: `perceptualScales.ts` (`perceptualScales.test.ts` — mel/erb exact
  inverses vs the approximate bark one, the single-band NaN guard in
  `generatePerceptualBands`, and the two-pointer band sweep),
  `sectionStateMachine.test.ts` (every section → preset, the case-insensitive
  lookup, and the unknown-section→verse fallback that fails silently), and
  `lyricsParser.test.ts` (LRC timestamp/offset/section parsing, the two CSV
  variants, and `generateTimedLyrics` duration distribution). Note these are
  shared *read-only* config objects: `getAllSectionPresets` returns a fresh
  top-level map but shares the per-section values (as does `getSectionPreset`),
  so tests override a top-level key rather than mutate a value in place.

  Also covered since (motion + reactivity lane, 2026-10-13):
  `viz-styles/vizMotion.test.ts` (`gammaDrive`'s 2.2 curve — endpoints, the
  quiet-lift > loud-lift asymmetry, monotonicity, NaN/out-of-range guards),
  `audioReactivityProcessor.test.ts` (triad composition, asymmetric
  attack/release smoothing, sensitivity scaling, plan 2.8's beat
  anticipation), `reactivityGenrePresets.test.ts`, and in the three-js-studio:
  `sectionDriver.test.ts` (section lookup, gap/boundary semantics, the
  cut-vs-wipe decision by beat alignment), `videoExport.test.ts` (the exact
  frame grid — `round(duration·fps)`, frame `i` at `i/fps` — and the seeded
  PRNG's repeatability/uniformity), plus two new `cameraTransitions.test.ts`
  cases pinning the default `travel-balanced` anchor and an explicit
  `settle-soft` wipe.

  Also covered since (2026-10-21):
  `shared/timing.ts` (`timing.test.ts`) — `getBeatNearTimeFromArray` now checks both
  adjacent beats after the binary-search loop (previously missed `beats[lo]` when
  `mid==hi` at exit, e.g. beats=[1,4,5], elapsed=3), pins the equidistant tie-break
  (later index wins), the in-window/out-of-window boundary, and `getBeatPhase`
  next-beat-in rounding at exact beats; `trackFeatures.ts` null-safety fix exercised
  through visualizer integration (removed `cachedData!`/etc. non-null assertions that
  crashed when no track was loaded).
  `features/visualizer/visualPreset.ts` (`visualPreset.test.ts`) —
  `importPresetFromString` rejects non-objects, missing scalar/top-level fields, and
  malformed keyframes (non-numeric `at`, non-triple `position`/`target`); export/import
  round-trip, `getConfigAtTime`, preset CRUD.
  `utils/promptLint.ts` (`promptLint.test.ts`) — `countWords` and `lintVideoPrompt`
  shot/angle/light/length/specific/filler checks, case-insensitivity, hint output.
  `utils/url.ts` (`url.test.ts`) — `getOutputUrl` empty path, absolute http/https
  passthrough, ComfyUI/output URL building from cached backend config and relative fallback.
  `utils/audioProbe.ts` (`audioProbe.test.ts`) — `getFileExtension` (dotfiles,
  no-extension, multi-dot), `isAudioFile` accept-list ordering, `formatDuration`
  (sub-minute, hour boundary, negative).
  `features/visualizer/professionalMixer/stemBus.ts` (`stemBus.test.ts`) — routing
  preset lookup, solo/mute helpers, bus gain clamping.
  `features/visualizer/sectionHelpers.ts` (`sectionHelpers.test.ts`) — section
  color/intensity/preset lookups, unknown-section fallback.
  `state/audioLibraryStore.ts` (`audioLibraryStore.test.ts`) — Zustand store add/remove/
  set-active/refresh and API failure handling (mocks `services/api`).

  Total: 870 tests across 41 files, all passing (vitest, explicit imports, no globals).
