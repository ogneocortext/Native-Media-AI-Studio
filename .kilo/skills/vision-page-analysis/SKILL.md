---
name: vision-page-analysis
description: Capture a browser page screenshot and analyze it with the local Ollama vision model (gemma4-e2b) for UI/layout feedback. Use when reviewing web pages, checking for visual regressions, or verifying that UI changes render correctly.
---

# Vision Page Analysis

> [!warning] CRITICAL: Do not send generic placeholder prompts to Ollama.
> Prompts like "describe this image" or "what is in this screenshot" produce
> non-actionable output. Always use a mode-specific or task-specific prompt that
> asks for concrete, prioritized fixes the coding agent can implement immediately.

This model cannot see image attachments directly, so every screenshot must be routed through
the local Ollama vision model to get feedback. Use this loop for UI review, layout/regression checks,
and verifying that dashboards/charts render correctly.

## When to use
- After making frontend changes and wanting a visual review
- When the user asks to "look at" or "review" a page
- After capturing a browser screenshot of a UI you want reviewed
- Any time you need an independent visual sanity check of rendered output

## Steps

1. **Navigate to the page** and take a full-page screenshot:
    ```js
    await page.screenshot({ path: "packages/frontend/tests/browser/out/shot.png", fullPage: true });
    ```

2. **Analyze with the project script** (resizes + sends to Ollama gemma4):

    ```bash
    node tools/vision/analyze.mjs shot.png "optional prompt"
    # or for code-grounded analysis:
    node tools/vision/analyze.mjs shot.png src/components/Foo.tsx --mode regression
    ```

    For MCP-driven analysis (agents), the `vision-mcp.mjs` server exposes `vision_describe`, `vision_compare`, `vision_ocr`, and `vision_batch_analyze` tools.

3. **Verify before acting.** Vision models misread off-screen / overlapping elements.
   Cross-check against ground truth using Playwright snapshots.

4. **Act** on the verified findings (fix layout, add missing data, improve empty states, etc.).

5. **Re-capture + re-analyze** to confirm the improvement closed the loop.

**Vision script options:**

- `--low` — resize to 640px max (faster, smaller payload)
- `--high` — resize to 1280px max (higher detail)
- `--mode ui|responsive|regression|compare|consistency|music-video|ocr|table|chart|video` — analysis mode
- `--viewport WxH` — intended viewport size
- `--label "name"` — screen/label name
- `--json` — machine-readable output

**Video analysis (`--video`):** for defects that only exist *over time* —
layers colliding mid-transition, controls drifting during panel open/close,
snap-vs-animate jank — a still cannot see them. Record a short interaction
clip (Playwright `recordVideo`, ~10–15 s of real clicks/mode switches), then:

```bash
node tools/vision/analyze.mjs --video clip.webm --json
# tune with: --video-fps 2 --video-frames 30 --video-keyframes 8
```

The tool ffprobes duration, extracts frames at `--video-fps`, pixel-diffs
consecutive frames, and sends only the strongest change boundaries (plus
first/last) to the model as a chronological keyframe strip with a
temporal-analysis prompt and a `video` JSON schema (`per_frame`,
`transitions`, `overlaps`). Requires ffmpeg/ffprobe on PATH. Provenance
records every keyframe timestamp, so findings map back to video time.

**Pair video with geometry sampling:** the VLM sees semantics; the DOM sees
geometry. While recording, run a rAF sampler that logs
`getBoundingClientRect()` + `elementFromPoint()` for the chrome zones —
transient overlaps (e.g. a centered bar colliding with a telemetry stack
only while the inspector is open) are caught deterministically, not by
asking the model to squint at frames.

**Multi-page walkthroughs (`tools/vision/walkthrough.mjs`):** for "audit the
first N sidebar pages" tasks, do NOT hand-roll a capture script per run —
the orchestrator does capture → per-page analysis → video analysis →
consolidated report in one command:

```bash
node tools/vision/walkthrough.mjs --pages "/,/library,/create/video" --analyze --out ./walkthrough-out
# or a spec file for per-page control:
node tools/vision/walkthrough.mjs --spec pages.json --analyze
# spec: {"base":"http://127.0.0.1:5173","dwellMs":6000,"waitUntil":"networkidle",
#        "pages":[{"path":"/library","label":"media-library","waitFor":".file-grid"}]}
```

It records video, screenshots each page, attributes console errors and
>=400 responses to the producing page, feeds those errors back into each
page's analysis as `--context`, feeds page-navigation marks into the video
analysis so transitions can be correlated with routes, runs `--mode ui`
per shot plus a `--video` pass (32 frames / 8 keyframes), and writes `report.md` + `report.json`.
`--json` output now includes
`analysis_parsed` (schema modes return JSON text; consumers no longer
double-parse). Spec pages may set `"prompt"` to override the per-page
analysis prompt for pages whose target the generic ui prompt mislabels.

**Capture hygiene learned the hard way:**
- `waitUntil:"networkidle"` can **time out** on apps holding persistent
  connections (SSE, polling) — the goto itself fails at 30 s. Prefer
  `"waitUntil":"load"` + `dwellMs` ≥ 5000, or per-page `waitFor` selectors.
- Data-heavy pages (media library, admin dashboards) still show "Loading…"
  at 3 s — analyses of mid-load screenshots produce confident findings
  about a loading spinner. Verify the page actually rendered (waitFor or
  longer dwell) before trusting findings.
- Playwright `.webm` recordings may lack container duration; the tool
  falls back to counting packets. Always check `provenance.video.duration_s`
  — a truncated/stale recording silently analyzes only its first seconds.
- **Model ceiling on dense video:** gemma4:e2b-it-qat can collapse to
  describing one frame repeatedly when handed ~10 keyframes of a
  multi-page walkthrough (observed: claimed "Loading..." on every frame of
  a 49 s recording that visibly navigated 5 pages). Treat video analysis
  as supplementary — the per-page screenshot analyses are the reliable
  signal, and geometry sampling stays authoritative for overlaps.

**Dark 3D scenes and small subjects (field notes 2026-11-29, Room T-PLT-74
verification):** the failure mode is almost never "the model can't see" — it
is "the crop doesn't contain the subject" or "the subject is underexposed."
Debug in this order before concluding a visual defect:

- **Crop coordinates must come from the element, not the viewport.** App
  sidebars inset the WebGL canvas (measured on /room: canvas x=260, w=1180
  inside a 1440x900 viewport). Crops projected in viewport space landed on
  UI chrome and the model faithfully reported "NOT VISIBLE" for everything.
  Get `canvas.getBoundingClientRect()` first, project into canvas space,
  then offset. The same bug made a drag-test script miss its target ~14
  times.
- **Check the crop's mean luminance before trusting a verdict.** PIL:
  `sum(Image.open(p).convert("L").getdata()) / (w*h)`. Under ~50 means the
  subject is effectively black; no VL model will resolve it.
- **Gamma-correct, don't brightness-boost.** `ImageEnhance.Brightness(4.0)`
  clips highlights and shifts hues (plum upholstery read as red, warm lamps
  as yellow blobs). A point-LUT gamma ~0.4 lifts shadows while preserving
  color: `lut=[min(255,int((i/255)**0.42*255)) for i in range(256)]` then
  `im.point(lut*3)`.
- **"NOT VISIBLE" findings are a crop/ exposure symptom, not a model
  limitation.** qwen3-vl:4b-instruct returned FINDINGS rows saying
  "NOT VISIBLE" for every queried element when the crop missed the object;
  gemma4:e2b-it-qat returned a literally empty body on oversized brightened
  images. Downscale to <=~1024 px on the long side and retry before
  switching models.
- **Get a real close-up instead of cropping a wide shot.** For OrbitControls
  scenes, `page.mouse.wheel(0, -240)` dollies in — but zoom moves toward the
  orbit *target*, not the cursor, so off-axis subjects leave frame. Re-aim
  the bookmark/orbit first, then zoom.
- **When neither local model resolves a small dark object, verify geometry
  in source and say so.** Read the mesh construction (`objects.tsx` etc.),
  save the screenshots for human review, and report "source-verified,
  vision-limited" plainly — do not let a failed VLM call become a false
  pass or a false defect.

**Default model:** `gemma4:e2b-it-qat` (override with `VISION_MODEL=...` or `--model`)

**Model choice (measured 2026-11):** `qwen3.5:4b` is more accurate than
gemma4 at page identification and content description — it correctly
named pages and read filenames/placeholders that gemma4 hallucinated
through (gemma claimed "Loading..." on every frame of a recording that
visibly navigated 5 pages; qwen named Media Library and Storyboards
correctly on the same frames). Trade-off: qwen runs thinking mode and
returns structured TEXT (`=== FINDINGS ===`), not JSON schema —
walkthrough.mjs parses both formats, but `analysis_parsed` is only
present for gemma4/schema modes. Use `--model qwen3.5:4b` for audits
where correctness matters more than machine-readability. Cloud vision
models (`muse-spark-open:cloud`, `minimax-m3.1-flash:cloud`) return 402
Payment Required — only `beam:cloud` is usable and it has no vision
capability.

## The improvement loop (when the goal is "make it look better")

Single-page analysis answers "what's wrong"; closing the loop means
proving the fix worked. The full cycle:

1. **CAPTURE** the real rendered state — drive the app to the state under
   review first (for the visualizer use the `__VIZ_TEST__` dev hook to
   select track + mode so the canvas is actually animating; a paused
   canvas hides motion defects).
2. **ANALYZE** with a task-specific prompt (scored dimensions + ranked
   "top 3 improvements", not prose). For visual-style reviews:

   ```
   Analyze this rendered visualization for:
   1. MOTION: Does it look dynamic or frozen/static?
   2. COMPOSITION: Cluttered or organized? Overlapping elements?
   3. COLOR: Cohesive palette or flat/monochrome?
   4. DEPTH: Foreground/background layers or flat?
   5. BEAT: Anything reading as rhythmically locked?
   6. TOP 3 IMPROVEMENTS: ranked, concrete, implementable.
   ```

3. **RESEARCH** current best practices for the domain before inventing
   fixes (web-search; for audio-reactive visuals the 2026 consensus:
   beat-*quantized* snaps beat smooth band-following, attack/release
   envelopes, energy-driven palettes, highlight rolloff
   `1 − exp(−color·k)`, shaders never fully static, declutter first).
4. **IMPROVE** — concrete, shared, measured: extract shared primitives
   into one module rather than copy-pasting math per style; prefer
   `dt`-scaled frame-rate-independent math; cut element counts before
   adding effects; state evidence as a command, measured value, or
   `file:line`.
5. **VERIFY** — re-capture the weakest cases and confirm each named
   defect is actually closed in the after-image. If a fix didn't change
   the render, the fix is wrong — not the screenshot. No success claim
   without the after-image.
6. **COMMIT** via [[gates-commit-push]] (scoped gates + trailer + push).

> [!warning] Measure before you name a defect. Read the code to form a
> hypothesis, then run something that could disprove it. A claim from
> reading alone is not a finding; a clean measurement is worth as much as
> a confirming one. For canvas/SVG content too small for the vision
> model, export the element's own pixels (`canvas.toDataURL`) and upscale
> before analysis — and when the model's verdict and your eyes disagree,
> sample `getImageData` pixel values: the model has a resolution floor.

**Worked example:** the 15 Three.js 3D visualizer styles were improved
with exactly this loop — captured all 15 mid-track, vision-analyzed all
15, researched 2026 Three.js audio-viz patterns, built a shared
`vizMotion.ts` (attackRelease / beatSnap / energyHue / rolloff), applied
it across all 15, then re-captured and vision-verified the six weakest.
Committed as `5d6ac8b`.

**VRAM management:** The vision script automatically unloads any other currently running Ollama models before loading the vision model, preventing OAM errors on GPUs with limited VRAM. The backend VRAM manager has been refactored to use proper async patterns with `asyncio.to_thread()` for GPU operations.

**Model tiers:** pick per task — `moondream` (~1.5s, smoke checks only; hallucinate detail), `gemma4:e2b-it-qat` (~7s warm, workhorse default), `qwen3.5:4b` (~27s, deep audits; returns text not schema JSON). Routing table and pre-warm: [[ollama-model-ops]]. For rendered music-video/3D frames prefer [[music-video-vision]] prompts; for multi-mode visualizer scoring use [[visualizer-mode-qa]].

## See Also

- [[ollama-model-ops]] — model tiers, pre-warm, VRAM budgets
- [[music-video-vision]] — production-specific frame prompts
- [[visualizer-mode-qa]] — scored multi-mode visualizer audits
- [[gates-commit-push]] — the commit/push protocol that closes the loop
