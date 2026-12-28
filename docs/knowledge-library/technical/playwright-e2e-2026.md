---
tags:
  - technical
  - testing
  - documentation
aliases:
  - Playwright
  - Playwright E2E
  - E2E Testing
  - Browser Testing
cssclasses:
  - technical-guide
date: 2026-10-21
type: concept
---

> [!info] Purpose
> The one place that explains how this repo's Playwright suite is laid out,
> how to write a spec that survives, and which October 2026 Playwright
> practices to adopt. Companion to `docs/guides/TESTING_WORKFLOWS.md` §0 (which owns
> the runner-safety numbers) and
> `docs/knowledge-library/technical/e2e-test-plan-2026.md` (which owns the pipeline
> strategy). This document owns the *craft*.

---

## 1. Where things live

```
packages/frontend/
  playwright.config.ts        # the runner config — 52 lines, the whole contract
  tsconfig.json               # src/ only            (type gate)
  tsconfig.tests.json         # tests/ + config       (type gate, separate)
  tests/
    helpers.ts                # 27 exported helpers — the shared vocabulary
    <name>.spec.ts            # 20 real specs, auto-discovered
    test-10s.wav              # 10 s sine fixture (882 KB; gitignored — regenerate with the ffmpeg command in §fixtures if absent)
    browser/                  # standalone .mjs debug scripts — NOT discovered
      out/                    # scratch output, gitignored
    visual/                   # visual-regression scratch
```

Three distinctions that will bite you if you miss them:

1. **`tests/browser/**` is excluded from discovery** (`testIgnore`). Those are
   standalone `node` scripts, not specs. They need a dev server on
   `127.0.0.1:5173` and are run by hand.
2. **Two TypeScript configs, two gates.** `tsconfig.json` covers `src/`;
   `tsconfig.tests.json` covers `tests/**/*.ts` *and* `playwright.config.ts`.
   A spec that type-checks under `npx tsc --noEmit` can still fail the
   `type` gate, because the gate runs both configs. See §4.
3. **The spec directory is `tests/`, not `tests/browser/`.** A spec placed
   under `browser/` is silently never run.

## 2. The runner contract

`packages/frontend/playwright.config.ts`:

| Setting | Value | Why it is what it is |
|---------|-------|----------------------|
| `testDir` | `./tests` | specs live directly under `tests/` |
| `testIgnore` | `**/browser/**` | keeps the standalone debug scripts out of discovery |
| `timeout` | 60 s | per test |
| `expect.timeout` | 10 s | per assertion |
| `use.actionTimeout` | 10 s | per action |
| `use.navigationTimeout` | 30 s | per navigation |
| `fullyParallel` | `false` | the suite drives one local backend and one ComfyUI; parallel workers would interleave renders |
| `workers` | `1` | same reason — and it keeps the GPU timeline honest |
| `retries` | 2 on CI, 0 local | |
| `projects` | one: `chromium` | D44 — single-engine target (see `docs/architecture/browser-support.md`) |
| `use.trace` | `on-first-retry` | a trace is written only when a test failed and retried |
| `use.screenshot` | `only-on-failure` | |
| `use.video` | `off` | video is slow and the trace carries the signal |
| `webServer` | `pnpm run dev`, `reuseExistingServer: !CI` | Playwright starts the dev server itself if it is not already up |
| `baseURL` | from `config/ports.json` | single source of truth for the port |

**`fullyParallel: false` + `workers: 1` is a deliberate constraint, not a
leftover.** The suite talks to a live local backend that renders video and
to a local ComfyUI. Two workers rendering at once produces failures that
look like flakes and are not. If you need parallelism, the answer is
Playwright 1.63+'s **test locks** (see §6), not `workers: 4`.

## 3. The helper vocabulary

`packages/frontend/tests/helpers.ts` — 27 exports. Use these rather than
re-implementing; several of them encode a race that has already bitten this
repo.

**Navigation**
- `navigateWithWait(page, path)` — navigates and waits for both the React
  root and the app shell. On failure it reports the requested path, the
  final URL, and the browser console/page errors, which makes a Vite
  module-loading or hydration failure diagnosable from the test output
  alone.
- `expectRedirectedTo(page, pattern)` — asserts a client-side redirect.
- `getBaseUrl()` — the configured base URL.

**Console hygiene**
- `setupConsoleErrorCapture(page)` / `expectNoConsoleErrors(...)` —
  asserts the page produced no console errors.
- `consoleErrorFilters`, `BACKEND_OFFLINE_FILTERS` — the known-benign
  noise to exclude (a backend that is deliberately offline, dev-tool
  overlays).
- `removeDevToolOverlays(page)` — strips Vite/React dev overlays that
  would otherwise register as console errors.
- `dispatchSseEvent(page, ...)` — drives a server-sent event into the
  page, for the SSE-backed queue and log views.
- `DEFAULT_GPU_SNAPSHOT` — the canned GPU telemetry payload the GPU specs
  assert against.

**Route mocks** (composable — they do **not** call `cleanupRoutes()`
internally, so several can stack in one test)
`mockApiHealth`, `mockApiQueueEmpty`, `mockApiQueueWithJobs`,
`mockApiComfyUIStatus`, `mockApiServiceStatus`, `mockApiSettings`,
`mockApiSystemHealth`, `mockGoServiceHealth`,
`mockGoServiceHealthDegraded`, `mockGpuTelemetry`, `mockHealthPage`,
`mockLogAnalytics`, `registerRouteHandler`, `cleanupRoutes`.

Always call `cleanupRoutes(page)` in `beforeEach`/`afterEach` to reset
between tests.

**Locators**
- `dashboardDropZone()` — the upload drop target.
- `expectAudioPickerOpens(...)`, `expectKeyOpensPicker(...)` — shared
  expectations for the audio picker and the keyboard shortcut.

## 4. The two-tsconfig split, and the test() timeout trap

`tsconfig.tests.json` compiles `tests/**/*.ts` with `strict: true` and
`types: ["node"]`. The `type` gate runs it. A spec therefore has to satisfy
`strict` mode *and* the Playwright type surface.

**The trap (still present in 1.65):** `test(title, fn, timeoutMs)` is not a
typed overload. The third parameter of `test()` is `TestDetails`, so
TypeScript cannot match a bare number and falls through to the wrong
overload, reporting:

```
TS2559: Type '({ page }: { page: any }) => Promise<void>'
        has no properties in common with type 'TestDetails'.
```

It reads like a fixture problem; it is an overload problem. The fix is to
set the timeout from inside the test:

```ts
// ❌ third argument is not a timeout in the Playwright types
test("renders the clip", async ({ page }) => { … }, 420_000);

// ✅
test("renders the clip", async ({ page }) => {
  test.setTimeout(420_000);
  …
});
```

`test.slow()` is also available and is the right choice when a test is
slow *in general* rather than slow on this machine.

**Two more environment traps, both hit in practice:**

- **ESM has no `__dirname`.** The specs are ES modules. Use
  `path.dirname(import.meta.filename)` (Node 20.11+; this repo is on
  Node 26) or `import.meta.url`.
- **`process.cwd()` is `packages/frontend`, not the repo root.** Fixtures
  live in `packages/frontend/tests/` and rendered output lives at the repo
  root `output/`. Resolving against `process.cwd()` silently points at
  `packages/frontend/output/video` — which does not exist — and any
  "does the output exist?" assertion then quietly passes because it was
  guarded by an `if (fs.existsSync(...))`. Resolve from the spec's own
  location:

  ```ts
  const TEST_DIR = path.dirname(import.meta.filename);
  const REPO_ROOT = path.resolve(TEST_DIR, "..", "..", "..");
  const OUTPUT_DIR = path.join(REPO_ROOT, "output", "video");
  ```

  Make existence assertions unconditional. A guarded assertion is a
  disabled assertion.

## 5. Writing a resilient spec

These are the official Playwright practices, and they are the ones that
matter here.

**Test user-visible behavior, not implementation details.** A spec that
asserts a CSS class or a component's internal state will break on a
refactor that changed nothing for the user.

**Use locators that survive DOM churn.** Priority order:

```ts
page.getByRole("button", { name: "Make my clip" })   // ✅ best
page.getByText("Looks good")
page.getByTestId("onboarding-export")
page.locator("button.buttonIcon.episode-actions-later")  // ❌ fragile
```

`getByTestId` is a deliberate, explicit contract — this repo uses it on
the onboarding flow's stable hooks (`onboarding-flow`, `onboarding-export`,
`onboarding-success`, …). It is a contract, so changing one is a breaking
change to the tests, which is the point.

**Use web-first assertions.** They retry; a boolean comparison does not.

```ts
await expect(page.getByTestId("onboarding-success")).toBeVisible();  // ✅ retries
expect(await locator.isVisible()).toBe(true);                          // ❌ no retry
```

**Let `pnpm exec playwright codegen` pick the locator for you.** The "Pick
Locator" button prioritises role, text and test id — the same priority
order above. It is faster than hand-writing a selector and it picks the
resilient one.

**Do not test third-party dependencies.** Assert our behaviour, not
Ollama's or ComfyUI's. When a service is genuinely needed, mock it
through the route helpers.

**Give each test its own backend data.** The suite drives a live local
backend that writes to `output/`. Tests that share output paths collide.
The onboarding and music-video specs clean up `output/video/*.mp4` in
`beforeEach`/`afterEach` for exactly this reason.

**Prefer a fixture over a helper used in many tests.** A helper that is
used in several spec files should become a fixture (`test.extend`) so its
setup and teardown live in one place.

## 6. What is new in Playwright, and what to adopt

**Installed: 1.65.1** (catalog `^1.65.1`; 1.65.0 released 2026-11-05, 1.65.1 on 2026-11-13). It bundles **Chromium 159.0.8154.6** (revision **1255**), Firefox 159.0, WebKit 27.2.

### November 2026: 1.65 additions

- **Bun test runner** — `bunx --bun playwright test` runs the runner under Bun (no Babel/compile cache). Caveats: no watch mode, `--only-changed` doesn't follow imports, `--tsconfig`/JSX options ignored, console output doesn't reach traces. Not adopted — the suite runs on Node 26 and uses neither feature.
- **`failures` reporter + `onlyFailures`** — `['failures']` prints failures as they occur; `{ onlyFailures: true }` on html/json/junit reporters keeps only unexpected/flaky/interrupted tests. Useful for agent loops: `reporter: [['failures'], ['html', { onlyFailures: true }]]`.
- **`-exclusive-` test lock (1.65)** — `test('...', { lock: '-exclusive-' }, ...)` runs the test only when no other tests are running, while everything else still parallelizes. This is the right primitive for a full GPU/render mutation if `workers` ever goes above 1.
- **`test.skip()`/`fixme()`/`fail()`/`slow()` signature change** — they now accept only a description string (recorded as annotation). Passing a callback/condition there is a type error now.
- **`useDefineForClassFields` honored** — class fields in test code now follow the tsconfig setting (enabled for ES2022+ targets), matching `tsc`. Can change step locations/locations in reports.
- **`PLAYWRIGHT_TRANSFORM_CACHE_DIR`** env var to relocate the transform cache.

### October 2026: 1.64 features (still current)

Playwright **1.64.0** (released 2026-10-07) bundled Chromium 156.0.8078.4, Firefox 157.0 and WebKit 27.2.

### Adopt now

**Test locks (1.63+, extended in 1.64).** Tests that touch a shared
resource can declare a named lock; tests sharing a lock name never run
concurrently — across files, workers and projects — while everything else
keeps running in parallel. This is the escape hatch from
`fullyParallel: false`.

```ts
test("renders the clip", { lock: "gpu" }, async ({ page }) => { … });
test.describe.configure({ lock: "gpu" });   // for a whole file or group
```

Use it for anything that renders video or mutates the queue — the
`output/video/` writers and the ComfyUI submission path are the two
resources in this repo that cannot be shared.

**`testProject.default` (1.64).** Mark non-default projects so a bare
`pnpm exec playwright test` runs only the one you care about, and CI can still
run the rest. This repo has exactly one project (`chromium`) because of
D44, so this is not needed yet — but it is the mechanism to reach for if
a second engine is ever added, instead of commenting projects out.

**`--only-changed` (1.64).** Run only the test files with uncommitted
changes, or relative to a branch:

```bash
pnpm exec playwright test --only-changed
pnpm exec playwright test --only-changed=main
```

This is the agent-loop version of the suite: after editing a feature, run
the specs that could plausibly be affected and nothing else.

**`pnpm exec playwright init-agents` (1.63+).** Generates agent files for an
agentic loop. Verified present in 1.64.0, with
`--loop` accepting `claude`, `codex`, `copilot`, `opencode`, `vscode` and
`vscode-legacy`. It can also seed a test from an existing project
(`--config`, `--project`) and include prompts (`--prompts`).

**`--shuffle` (1.63+).** Runs tests in a random order to surface hidden
inter-test dependencies. The runner prints the seed; pass the same seed
back to reproduce a failure:

```bash
pnpm exec playwright test --shuffle
pnpm exec playwright test --shuffle 271828182
```

**`page.webmcp` (1.64).** Apps increasingly expose tools to AI agents via
the experimental WebMCP browser API. Playwright can now list and call
those tools directly — `await page.webmcp.tools()`. Not needed for the
current suite; it becomes relevant the moment the studio exposes an
agent-facing tool surface.

### Breaking changes to know

- **`page.accessibility` was removed** (1.61, after three years
  deprecated). Use a dedicated library such as axe-core.
- **The private recorder API was renamed** in 1.64
  (`_enableRecorder`/`_disableRecorder` → `_startRecording`/`_stopRecording`).
  It was private, but the `mcp-accessibility-scanner` project showed this
  breaks *recording* at runtime with no compile error, because the call
  goes through `any`. If you add a recorder dependency, re-validate it
  against 1.64 rather than bumping the version.
- **Device descriptors now forward `screen`.** Emulated mobile contexts
  report the device screen size to `window.screen` and to media queries,
  which can change responsive-layout and reflow results.
- **The junit reporter now distinguishes `<error>` from `<failure>`.**
  Any CI parsing that counted failures will see a different number.

### Deliberately not adopted

- **Multiple browser engines.** D44 fixes the target at modern Chromium.
  Adding Firefox/WebKit would multiply the runtime for a local-only
  studio and contradict that decision.
- **`page.accessibility` / axe.** Out of scope until there is an
  accessibility gate to satisfy.
- **Visual regression baselines.** Possible, but the GPU renderer is not
  pixel-stable across drivers, so a baseline suite would be noise. The
  suite asserts behaviour and file validity instead.

## 7. The current spec inventory

| Spec | Covers |
|------|--------|
| `onboarding-flow.spec.ts` | the 5-minute path end to end — upload → analyse → look → watch → render → success, plus the failure branch, the first-run redirect, and the returning-user case |
| `music-video-generation.spec.ts` | the wizard's upload → analyse → generate → export pipeline, with graceful degradation when ComfyUI is unavailable |
| `api-network.spec.ts` | API calls and network behaviour |
| `app-shell.spec.ts` | the app shell, routing, redirect assertions |
| `canvas2d.spec.ts` | the 2D canvas visualiser |
| `dashboard.spec.ts` | the dashboard, including the drop zone |
| `file-upload.spec.ts` | upload handling |
| `go-services.spec.ts` | the Go sidecar health surface |
| `gpu.spec.ts` | GPU telemetry |
| `health.spec.ts` | health endpoints |
| `logs.spec.ts` | log viewing |
| `lrc-visualizer.spec.ts` | the LRC visualiser |
| `media-library.spec.ts` | the media library |
| `pipeline-smoke.spec.ts` | the pipeline smoke matrix |
| `queue.spec.ts` | the job queue |
| `remix-panel.spec.ts` | the remix panel (the largest spec) |
| `settings.spec.ts` | settings |
| `sidebar.spec.ts` | sidebar navigation |
| `toast.spec.ts` | toast notifications |
| `unity.spec.ts` | the Unity bridge |

Fixtures: `tests/test-10s.wav` — a 10 s, 44100 Hz mono sine wave,
882 KB. Generated with:

```bash
ffmpeg -f lavfi -i "sine=frequency=440:duration=10:sample_rate=44100" \
  -c:a pcm_s16le -y packages/frontend/tests/test-10s.wav
```

**Not in this table:** the LTX workflow builder has a *backend* unit test,
not a browser one — `packages/backend/tests/test_comfyui_workflow.py`
(pytest, 9 cases: the checkpoint loader, T5 and VAE nodes, the default
variant, steps/CFG propagation, required-node presence, resolution
clamping, 4n+1 frame snapping, model classification, and the 8 GB VRAM
fit). Node-graph assertions belong in pytest, where they can inspect the
graph directly; the browser suite is for behaviour the user can see.

## 8. Running the suite

```bash
# From packages/frontend/
pnpm exec playwright test                          # everything
pnpm exec playwright test onboarding-flow.spec.ts  # one spec
pnpm exec playwright test --only-changed           # only what you touched
pnpm exec playwright test --project=chromium       # explicit project
pnpm exec playwright test --shuffle                # surface order dependencies
pnpm exec playwright test --reporter=line          # CI-friendly output

# The whole gate suite (docs → ruff → type → lint → unit → build)
python tools/run-gates.py
```

The Playwright suite is **not** part of `tools/run-gates.py` by default —
it is opt-in via `--e2e`, because it needs a running dev server and a
warm GPU. Run it before pushing when you touched frontend behaviour.

## 8.5 Browser version alignment — why browsers re-download

Playwright downloads one Chromium revision per Playwright version
(1.65.x → revision 1255). If `@playwright/test` and `playwright` are on
different versions, each one expects a different Chromium revision and
Playwright downloads both. Old revisions accumulate under
`C:\Users\<you>\AppData\Local\ms-playwright\` and every agent/session
that resolves a different version re-downloads its own revision — this
is the most common cause of repeated ~120 MB browser downloads.

**Rule:** `@playwright/test` and `playwright` must be the **same
version**. In `packages/frontend/package.json` both devDependencies use
`"catalog:"`, which resolves them both to `^1.65.1` (the workspace
catalog). Never pin them to different exact versions.

**Check:**
```powershell
# Both should report the same version
pnpm exec playwright --version
# package.json devDependencies should both say "catalog:"
```

**Fix if mismatched:** change both entries in
`packages/frontend/package.json` to `"catalog:"`, then run
`pnpm install --lockfile-only` to regenerate the lockfile.

**Stale revisions:** keep only `chromium-1259` and
`chromium_headless_shell-1259`; delete older ones
(`chromium-1234`, `chromium-1248`, `chromium-1254` and their headless
shells are stale as of 2026-11-29; `chromium-1255` joins them once
1259 is verified, per the 2026-12-19 realignment below). Firefox/WebKit are not needed —
D44 is Chromium-only. **Never** run `pnpm exec playwright uninstall --all`.

**Do not reinstall Playwright browsers unnecessarily.** Before running
`pnpm exec playwright install`, check what is already under
`C:\Users\<you>\AppData\Local\ms-playwright\`. If a `chromium-*`
directory already exists, the browser is present — do not re-download
it (~120 MB). The installed Playwright version is reported by
`pnpm exec playwright --version`, and browser binaries live under
`C:\Users\<you>\AppData\Local\ms-playwright/chromium-<revision>/`.

To see which revisions are installed:

```powershell
Get-ChildItem "$env:LOCALAPPDATA\ms-playwright" -Directory | Select-Object Name
```

To uninstall old revisions you no longer need (keeping only the revision
your Playwright version requires):

```powershell
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\ms-playwright\chromium-<old-revision>"
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\ms-playwright\chromium_headless_shell-<old-revision>"
```

Current pins (Playwright 1.66.0, see the realignment below) use Chromium
revision **1259** — keep `chromium-1259` and
`chromium_headless_shell-1259`; delete everything older. (History: 1.65.x
used revision 1255, and 1234/1248/1254 were already stale as of 2026-11-29.)
Firefox/WebKit revisions are not needed — D44 is Chromium-only.

**Never** run `pnpm exec playwright uninstall --all` — that removes
every browser and forces a full re-download.

### Realignment of 2026-12-19 — one build again, at revision 1259

The morning of 2026-12-19 the cache was aligned on **1255**
(Playwright 1.65.2 + `@playwright/mcp` 0.0.86, whose bundled
playwright-core alpha also resolves to 1255; `tools/playwright/playwright_helper.py`
launches that build's `chrome.exe` directly). The same evening a
dependency sweep bumped `@playwright/test`/`playwright` to `^1.66.0`,
which resolves to Playwright 1.66.0 — Chromium revision **1259** — and
quietly re-split the cache within a day: tests wanted 1259, the MCP
and the helper still wanted 1255.

The owner's ruling was to realign forward on 1259 in one pass
(T-PLT-223), and the catalog entries are now **exact pins**, because
the caret is what let the sweep drift (1.66.1 already rolls Chromium
to revision 1260):

- Catalog (`pnpm-workspace.yaml`): `@playwright/test` **1.66.0**,
  `playwright` **1.66.0**, `@playwright/mcp` **0.0.88** — 0.0.88
  bundles playwright/playwright-core `1.67.0-alpha-2026-12-17`, which
  also lands on revision 1259.
- `tools/playwright/playwright_helper.py` points at `chromium-1259`.
- The global Kilo config pin moves to `@playwright/mcp@0.0.88`.
- `@playwright/mcp@0.0.88` and its bundled alphas sit inside the
  workspace's 7-day minimum-release-age gate, so they are listed in
  `minimumReleaseAgeExclude` as a deliberate owner-directed adoption;
  prune those entries as they age past the window.
- Rig close-out, 2026-12-20: 1259 installed and verified through the
  helper launch, and `chromium-1255` / `chromium_headless_shell-1255`
  deleted — the cache holds only the 1259 set. Playwright cache builds
  need no deletion-impact report before removal (owner's ruling,
  2026-12-19: versioned, self-contained, re-downloadable).
- **Kilo does not expose the MCP's tools (verified 2026-12-20):** with
  the global Kilo pin confirmed at `@playwright/mcp@0.0.88` and the
  package running standalone, no Kilo agent session listed any
  Playwright MCP `browser_*` tool — main, post-restart, fresh delegated,
  and fresh after the owner's full app restart. The alignment is proven;
  a live MCP tool call inside Kilo is not, and stays unproven until Kilo
  surfaces the tools. In Kilo, use `tools/playwright/playwright_helper.py` or the
  browser-automation skill CLI; do not spend a session re-checking the
  MCP config.

**Lesson:** the MCP never rides the stable Playwright release — it
bundles an alpha — so alignment is a three-way match (test runner,
MCP's bundled core, helper path) that must be re-verified at every
version move, and the Playwright catalog entries stay exact-pinned
while aligned.


## 9. Anti-patterns seen in this repo

- **Guarded assertions.** `if (fs.existsSync(local)) { expect(...) }`
  passes when the file is missing. Assert existence, then assert content.
- **`test(title, fn, timeoutMs)`.** Not typed in 1.64 — see §4.
- **CSS-class selectors.** Fragile; use role/text/test-id.
- **`expect(await isVisible()).toBe(true)`.** No retry; use the
  web-first form.
- **Paths resolved from `process.cwd()`.** Points at
  `packages/frontend/`, not the repo root — see §4.
- **Guarding a whole assertion block behind a capability check** so it
  silently degrades to a no-op. The degradation should be an explicit
  branch with its own assertion, as `music-video-generation.spec.ts` does.

## 10. Related

- [[e2e-test-plan-2026]] — the canonical full-pipeline test strategy
- [[three-js-render-motion-2026]] — the headless 4K render pipeline
- [[frontend-build-pipeline]] — the dev server and build this suite runs against
- [[backend-debugging-guide]] — the backend the suite drives
- [[comfyui-workflows]] — the ComfyUI surface the video specs exercise
- [[knowledge-tracker]] — library migration tracker
- [[tagging-guide]] — how this article is tagged

## Related
- [[comfyui-custom-node-audit-2026-12]] :see-also — ComfyUI Custom Node Audit 2026-12

- [[agent-skill-authoring-and-maintenance-lessons-2026]] :see-also — Agent Skill Authoring and Maintenance Lessons 2026
