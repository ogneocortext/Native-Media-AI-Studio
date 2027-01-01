---
tags:
  - documentation
  - knowledge-library
aliases:
  - Knowledge Library Log
  - KB Changelog
  - Operations Log
cssclasses:
  - documentation-guide
date: 2026-10-21
type: tracker
---

# 📜 Knowledge Library Operations Log

> [!info] Purpose
> Append-only changelog for the knowledge library. Every structural change,
> migration, or significant addition is recorded here with an ISO 8601 date
> heading. Follows the Open Knowledge Format `log.md` convention.

---

## 2026-12-16 — ComfyUI addon docs for GTX 1070 Ti 8GB Pascal

- Added `docs/knowledge-library/comfyui-ipadapter-plus-8gb-pascal-2026.md` → `#technical`, `#platform-comfyui`, `#performance`, `#ai`, `#music-video` — cubiq/ComfyUI_IPAdapter_plus setup: model/encoder pairing table, VRAM management, weight settings, reference image rules, known issues.
- Added `docs/knowledge-library/comfyui-rife-frame-interpolation-8gb-pascal-2026.md` → `#technical`, `#platform-comfyui`, `#performance`, `#music-video`, `#video` — RIFE frame interpolation setup: built-in vs Fannovel16 nodes, model files, FPS math `(N-1)×m+1`, workflow node chain, Pascal VRAM guidance.
- Added `docs/knowledge-library/comfyui-codeformer-face-restore-8gb-pascal-2026.md` → `#technical`, `#platform-comfyui`, `#performance`, `#music-video`, `#ai` — mav-rik/facerestore_cf CodeFormer setup: manual model placement (`codeformer.pth` 376 MB downloaded), fidelity dial (0–1), face detector selection, pixel-space workflow placement.
- Added `docs/knowledge-library/comfyui-animatediff-evolved-8gb-pascal-2026.md` → `#technical`, `#platform-comfyui`, `#performance`, `#music-video`, `#video` — Kosinkadink/ComfyUI-AnimateDiff-Evolved setup: motion module placement (`mm_sd_v15_v2`), Motion LoRA camera controls, keyframe scheduling, frame-count limits (v1=24/v2=32), Pascal VRAM guidance.
- Index and tracker entries added in the same commit; `tools/validation/validate-knowledge-tags.py` passes with zero problems on the new documents.


- `ollama-structured-output-pattern.md` merged into `ollama-thinking-structured-outputs.md` as the "Client-side validation pattern" section, per the 2026-12-01 docs rearrangement map: the two pages overlapped on `think`/`format` behavior and agents landed on either. The thinking page is now the single canonical page for Ollama structured outputs and carries the retired page's title as an alias.
- Index and tracker entries for the retired file removed in the same commit.

## 2026-11-29 — Model-roster stale-doc sweep (bonsai-2 / granite / vision fallback)

Current-state docs still presented pruned or removed Ollama models as
live; corrected in place after the 2026-11-29 roster refresh (D89):

- `ollama-utilization-2026.md` — §2.1 inventory rewritten to the
  2026-11-29 registry (10 local models); granite rows removed from
  §3.2 routing; vision fallbacks updated to `qwen3-vl:4b-instruct`;
  §3.5 cold-start rule re-pointed at `bonsai-2:9b`/`Bonsai-27B`;
  quick-reference examples no longer use pruned `qwen3.5:9b`.
- `vision-model-reliability-2026.md` — banner, surviving-models list,
  and routing table updated (`minicpm-v:8b` fallback →
  `qwen3-vl:4b-instruct`).
- `integration-ollama.md` — model table + routing policy rewritten;
  pruned/removed models named in a warning block.
- `API_REFERENCE.md`, `SYSTEM_REQUIREMENTS.md`, `provider-notes.md` —
  vision-fallback and catalog claims corrected.
- `visualization-vision-prompts.md`, `nemotron-3-5-bolt-e4b-2026.md`,
  `mcp-contracts-2026.md`, `index.md`,
  `ollama-thinking-structured-outputs.md`, `hardware-verified-models.md`,
  `ollama-benchmarks.md` — stale model references annotated or
  replaced; historical benchmark/audit data kept with dated notes.
- `packages/backend/app/api/vision.py` — stale `minicpm-v:8b`
  docstring corrected.

## 2026-11-06 — Agent chat doc + index gap repair

- Added `docs/knowledge-library/technical/database-operations-2026.md` → `#technical` —
  studio.db/PRAGMA reference, gpu_telemetry growth + retention policy,
  admin maintenance API, and the VACUUM-vs-mmap caveat (second content gap
  from the audit).
- Added `docs/knowledge-library/ai/agent-chat-architecture-2026.md` → `#ai` —
  end-to-end agent chat reference (skill discovery, tool-def conversion,
  SSE tool-execution loop, reliability heuristics), closing the largest
  content gap found in the knowledge-library gap audit.
- Indexed 8 previously-orphaned docs in `index.md`
  (`3d-viz-code-harnesses-2026`, `custom-agent-design`,
  `lyria-3.5-brief-library-README`, `nemotron-3-5-super-vl-prompting-2026`,
  `npx-best-practices-2026`, `programmatic-tool-calling-2026`,
  `remotion-agent-skills-2026`, `suno-v6-style-tags-README`).

## 2026-11-05 — Full documentation audit and corrections (69 files)

Conducted a full audit of 211 documentation files across `docs/` against
current source code, configuration, and November 2026 best practices. Six
parallel audit agents verified facts and identified stale content.

Key corrections:

**Task ledgers (`docs/plans/tasks/`):**
- `audio-analysis-and-remix.md` — removed duplicate pending copies of `T-AUD-05/06/07` and orphaned `T-AUD-03` body (56 lines removed)
- `local-models-and-vision-loop.md` — corrected `T-MOD-04` status from contradictory `todo` to `doing`/blocked semantics

**Plans and focus areas (`docs/plans/`):**
- `focus-areas-and-behavior-ledgers-2026-10.md` — corrected stale remix claims (`/enhance` route exists, file route corrected)
- Multiple plan headers — updated statuses from "Proposed" to reflect implemented work (audio-mastering M1, creative-onboarding O1–O4, q2-auto-fallback, video-generation-e2e V3, docs-cleanup C2)
- `plans/README.md` — updated decision-log range from D1–D44 to D1–D68 and reorganized current plans

**Visual storytelling (`docs/visual-storytelling/`):**
- Replaced deleted `signal-breaking-video/` paths with `packages/video-editor/` across 4 files
- Added qualification that generated media assets may be local-only and absent from checkout

**Knowledge (`docs/knowledge/`):**
- Rewrote `video-generation.md` — now documents current T2V/I2V `/create/video` experience and corrects music-video wizard defaults
- Rewrote `kinetic-typography.md` — corrected component structure (no `KaraokeRenderer.tsx`, actual `KineticTypographyPage.tsx` + `LyricsEditorModal.tsx`) and transcription implementation (`faster-whisper`, not WhisperX)
- Fixed broken cross-reference in `gemini-blender-3d-audio-reactive-2026-10-02/README.md`
- Added superseded/resolved banners to historical notes (`dependency-wiring-analysis.md`, `REORG_PLAN.md`, `LANGUAGE_SERVER_ISSUES.md`, `REFACTOR_NOTES.md`)

**API and architecture (`docs/guides/`, `docs/architecture/`):**
- `API_REFERENCE.md` — updated route prefixes (ComfyUI `/api/services/comfyui`, transcription `/api/transcription/`), corrected endpoint paths, added/updated endpoint documentation
- `decision-log.md` — corrected stale frontend build-target wording; repository now has decisions through D68
- `provider-notes.md` — updated Ollama version to `0.40.14` and endpoint behavior

**Knowledge library (`docs/knowledge-library/`):**
- `index.md` — fixed malformed Tags Index table; updated vault statistics (115 markdown + 16 JSON = 131 total); added missing `tempo-estimation-octave-errors-2026` entry
- `knowledge-tracker.md` — corrected document counts (113 docs excluding meta files); fixed mojibake tag list (`⌘` → `#`)
- `README.md` — updated category counts to match current inventory; clarified `bash scripts/install-git-hooks.sh` as the one sanctioned exception to pwsh-only rule
- `mcp-registry.json` — updated Remotion MCP version pin to `@remotion/mcp@4.0.539` (deprecation noted) and ComfyUI MCP to `comfyui-mcp@0.52.206`
- `ollama-benchmarks.md` — corrected benchmark API paths to `/api/integrations/ollama/benchmark/...`
- `ollama-structured-output-pattern.md` — updated Ollama version to `0.40.14` and corrected structured-output implementation details
- `text-to-3d-options-2026.md` — corrected Hunyuan3D workflow path/reference
- `npx-best-practices-2026.md` — corrected Remotion MCP version/config references and ComfyUI MCP version
- `ollama-utilization-2026.md` — corrected task→model map for pruned models (gemma4 only local vision model; qwen3.5:9b/minicpm-v:8b removed); updated MCP tool count (19 tools, not 10); corrected backend adapter tool count (22, not 14); marked obsolete expansion items
- `mcp-contracts-2026.md` — corrected vision model defaults (gemma4 only; qwen3-vl/minicpm-v pruned) and `plan_blender_script` default (qwen3.5:4b, not 9b)
- `ollama-prompting-2026.md` — corrected task→model table (gemma4 only surviving local vision model)
- `minicpm-v-best-practices.md` — added superseded banner (minicpm-v:8b pruned 2026-10-22)
- `visualizer-state-analysis-2026.md` — updated Three.js version to r186 and R3F to v9.8
- `playwright-e2e-2026.md` — corrected helpers count (27, not 29) and noted test-10s.wav is gitignored
- `remotion-guide.md` — corrected composition path (compositions live at src/ root, not in subdirectory) and audio-analysis route (job_id, not filename)
- `suno-v6-style-tags-README.md` — corrected library JSON filename reference
- `feature-utilization-audit-2026.md` — added superseded banner for wizard/music-prompt-generator findings (now wired)
- `hyperframes-audio-reactive-2026.md` — corrected script path to backend service and marked completed checklist items
- `javascript-upgrade-research-2026.md` — refreshed baseline versions (pnpm 12.17.0, React ^19.3.0, Vite 8.3.5, TS ^5.9.3); corrected Prettier/Husky status (both now installed in frontend)
- `frontend-build-pipeline.md` — corrected `type-check` script (runs both tsconfigs) and preview port (frontend_port + 1)
- `app-research-gaps-2026.md` — updated inventory counts (115 docs in knowledge-library, decision log D1–D69)
- `hardware-benchmark-harness.md` — corrected schema version reference (now 21, not 15→16)

**Setup (`docs/setup/`):**
- `CONDA_SETUP.md` — added superseded banner (Conda workflow no longer canonical; use standalone venvs)
- `MODEL_SETUP.md` — added superseded banner (referenced scripts do not exist; ComfyUI is external; SD WebUI removed)
- `VIDEO_SETUP.md` — added superseded banner (scripts and paths stale; ComfyUI external)
- `SETUP_SUMMARY.md` — corrected ports from 8001/5174 to canonical 8000/5173; corrected ComfyUI startup command
- `python-environments.md` — removed manual ComfyUI invocation with unverified `--workingDirectory` flag
- `tunnel-access.md` — clarified `/api/events` as canonical SSE and `/ws` as legacy compatibility

**Guides (`docs/guides/`):**
- `FILE_MANAGEMENT.md` — marked duplicates endpoint as removed (UI remains but backend route deleted); corrected selection shortcuts (checkbox-only, no range/rubber-band)
- `GPU_PIPELINE.md` — corrected paths (`gen3d_service.py`, `tools/blender/*`); corrected MCP tool names; removed duplicates benchmark row
- `MUSIC_VIDEO_GUIDE.md` — added banner noting unimplemented wizard features (reference images, cost estimate, export buttons); corrected steps count (5, not 3)
- `visualizer-debug.md` — noted documented console log format may differ from current implementation

**ComfyUI workflows (`docs/comfyui-workflows/`):**
- `comfyui-workflows.md` — marked TripoSR workflow as unavailable (custom nodes not found); corrected node name (`Save3DModel`, not `SaveMesh`); corrected startup reference

**UX (`docs/ux/`):**
- `5-minute-path.md` — noted canonical route is `/system/onboarding` and first-run gate exists
- `ia-audit-2026.md` — added note that proposed IA was subsequently implemented; pre-migration inventory preserved as historical
- `nav-by-job-reorganization-2026-10.md` — added note that proposed reorganization was implemented; pre-migration inventory preserved as historical

Rationale: Ensures documentation reflects current repository state, corrects misleading
stale claims, and prevents future agents from acting on outdated information. All
changes verified against actual source code, configuration, and runtime behavior.

---

## 2026-11-01 — Bolt E4B reference: coding-language battery

- Extended `docs/knowledge-library/ai/nemotron-3-5-bolt-e4b-2026.md` with a "Coding languages (measured 2026-11-01)" section: a 12-probe battery (spec-to-code + planted-bug fix across Python, TypeScript, C#, Rust, Go, GLSL) scored 59/60, with prompt-tailoring rules (prompt shape over language choice; GLSL dialect strictness must be stated and compile-checked; latency is reasoning-driven). Two matching entries appended to `tools/model-reliability/observed.jsonl`.

## 2026-11-01 — Bolt E4B reference: corrections from the server Activity log

- Owner's screenshot of Atomic's Server → Activity page confirmed the probe traffic from the rig side and corrected two figures in `docs/knowledge-library/ai/nemotron-3-5-bolt-e4b-2026.md`: Bolt's sustained generation is ~35 tok/s (34.3–36.3 across the battery), not the ~23 tok/s of the first 4-token test; and a new API-behavior bullet records that only the loaded model is callable (any other installed id 404s — no on-demand loading). One matching entry appended to `tools/model-reliability/observed.jsonl`.

## 2026-11-01 — Bolt E4B reference: API behavior from the live probe battery

- Extended `docs/knowledge-library/ai/nemotron-3-5-bolt-e4b-2026.md` with a "Calling it from an agent (API behavior)" section — reasoning in a separate `reasoning_content` field, empty-reply risk under tight token budgets, the API-level `enable_thinking` toggle with its measured speed/correctness trade, prompt caching, and probed instruction behaviors (injection resistance, clarify-vs-call, schema discipline, the exact-count limit) — plus two failure-mode bullets and the Ollama tailnet-bind note. Six matching entries appended to `tools/model-reliability/observed.jsonl` (route `tailscale_atomic_chat`).

## 2026-11-01 — Bolt E4B reference: cloud-agent access section

- Extended `docs/knowledge-library/ai/nemotron-3-5-bolt-e4b-2026.md` with a "Reaching it from the cloud agent (Orion)" section: the Tailscale route (rig `<this-rig>`, cloud VM `muse`), Local-network bind instead of the public Remote-access tunnel, enforced API-key auth (401 verified), transient key handling, and the owner-controlled availability conditions — verified live end to end on 2026-11-01.

## 2026-11-01 — Nemotron 3.5 Bolt E4B 4GB model reference

- Added `docs/knowledge-library/ai/nemotron-3-5-bolt-e4b-2026.md` → `#ai`, `#ai-agents`, `#platform-atomic-chat` — local agent model reference covering strengths (multi-turn tool use, instruction following, structured output, brevity, conversational mode), measured latency vs Ollama models, and routing guidance for cloud models delegating to local execution
- Back-linked from `ollama-utilization-2026.md` (§7.3 backend selection) and `ollama-benchmarks.md` (§Integration)
- Registered in `index.md` (AI & ML, 17→18 docs) and `knowledge-tracker.md` (AI & ML, 17→18 docs); updated Tags Index AI count (17→18)

Rationale: documents the locally-loaded Nemotron model on Atomic Chat so cloud models can be routed to it for local agent execution, structured-output validation, and conversational refinement.

## 2026-10-21 — Schema + health-check foundation

- Added `docs/knowledge-library/_schema.md` — frontmatter schema, page types
  (`concept`/`entity`/`source`/`comparison`/`synthesis`/`tracker`/`index`),
  typed wiki-link relations (`:cites`/`:extends`/`:implements`/`:compares-to`/`:part-of`/`:see-also`),
  file-naming rules, special-file roles, and health rules.
- Added `docs/knowledge-library/log.md` — this append-only operations log.
- Enhanced `tools/validation/validate-knowledge-tags.py` with:
  - `type:` field presence check (warning, not yet required).
  - Orphan-page detection (documents with no inbound wiki-links).
  - Dangling-link detection (`[[slug]]` pointing to a non-existent file).
- Updated `docs/knowledge-library/tagging-guide.md` to document the `type`
  field and typed wiki-link convention.
- Updated `docs/knowledge-library/index.md` to reference `_schema.md` and
  `log.md`.

Rationale: aligns the vault with the LLM Wiki pattern and Google Cloud's Open
Knowledge Format (OKF v0.1, 2026-06), making the library more machine-readable
for AI agents.

## 2026-10-21 — Knowledge library additions
- Added `docs/knowledge-library/technical/playwright-e2e-2026.md` → `#technical`

## 2026-11-07 — Knowledge library additions
- Added `docs/knowledge-library/technical/texture-pipeline-ktx2-authoring-and-ingest-2026.md` → `#technical`

---
- Added `docs/knowledge-library/technical/scene-layering-and-render-pass-decomposition-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/frontend-typed-api-layer-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/stylized-3d-character-design-for-audio-reactive-visualization-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/facial-expression-systems-for-stylized-real-time-characters-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/stylized-3d-environment-design-for-browser-music-visualizers-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/texture-generation-stage-for-ai-generated-3d-assets-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/blender-headless-vs-mcp-character-pipeline-operations-guide-2026.md` → `#technical`


## How to use this log

1. Create a new `## YYYY-MM-DD — Summary` heading at the top (most recent first).
2. Under the heading, list each change as a bullet with file paths.
3. Add a one-line rationale when the change is structural (not just wording).
4. Never edit or delete previous entries — this log is append-only.
## 2026-11-09 — Knowledge library additions
- Added `docs/knowledge-library/platform/torch-cuda-support-windows-2026.md` → `#platform`
## 2026-11-10 — Knowledge library additions
- Added `docs/knowledge-library/ai/musetalk-quality-and-stylized-lip-sync-options-2026.md` → `#ai`

- Added `docs/knowledge-library/technical/mp4-encoding-for-maximum-player-compatibility-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/anime-checkpoint-selection-for-8gb-vram-inpainting-2026.md` → `#technical`

- Added `docs/knowledge-library/platform/acp-agent-registry-2026.md` → `#platform`

- Added `docs/knowledge-library/production/cheap-character-animation-lanes-while-musetalk-is-down-2026.md` → `#production`

- Added `docs/knowledge-library/ai/owner-judgment-pack-for-small-models-2026.md` → `#ai`
## 2026-11-12 — Knowledge library additions
- Added `docs/knowledge-library/technical/comfyui-sd3-5-turbo-gguf-on-8gb-vae-triple-text-encoders-and-what-actually-broke-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/stable-diffusion-local-models-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/tools-checkpoints-models-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/runtime-models-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/voice-synthesis-api-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026.md` → `#technical`
## 2026-11-14 — Knowledge library additions
- Added `docs/knowledge-library/ai/defect-analysis-for-ai-generated-images-multi-pass-vision-qa-2026.md` → `#ai`

- Added `docs/knowledge-library/ai/animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026.md` → `#ai`

- Added `docs/knowledge-library/ai/danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026.md` → `#ai`
## 2026-11-20 — Knowledge library additions
- Added `docs/knowledge-library/ai/agent-skill-authoring-and-maintenance-lessons-2026.md` → `#ai`

- Added `docs/knowledge-library/ai/real-time-duplex-voice-open-source-landscape-and-local-cascade-plan-2026.md` → `#ai`
## 2026-11-22 — Knowledge library additions
- Added `docs/knowledge-library/technical/stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026.md` → `#technical`
## 2026-11-24 — Knowledge library additions
- Added `docs/knowledge-library/technical/comfyui-update-hardening-2026.md` → `#technical`
## 2026-11-25 — Knowledge library additions
- Added `docs/knowledge-library/technical/kilo-code-plugin-hooks-2026.md` → `#technical`
## 2026-11-28 — Knowledge library additions
- Added `docs/knowledge-library/technical/three-js-interior-room-quality-2026.md` → `#technical`

- Added `docs/knowledge-library/performance/comfyui-pascal-gpu-performance-guide-november-2026.md` → `#performance`

- Added `docs/knowledge-library/performance/performance-optimization-guide-november-2026.md` → `#performance`
## 2026-11-29 — Knowledge library additions
- Added `docs/knowledge-library/ai/prompt-dialects-follow-training-data-2026.md` → `#ai`

- Added `docs/knowledge-library/performance/running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026.md` → `#performance`

- Added `docs/knowledge-library/technical/flux-vae-fp16-nan-black-images-pascal-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026.md` → `#technical`
- Added `docs/knowledge-library/technical/kilo-desktop-mcp-configuration-november-2026.md` → `#technical`, `#platform-comfyui`

- Added `docs/knowledge-library/technical/npm-security-audit-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026.md` → `#technical`

- Added `docs/knowledge-library/technical/bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026.md` → `#technical`


- Added `docs/knowledge-library/technical/latentsync-lip-sync-on-gtx-1070-ti-pascal-8gb-november-2026.md` ? `#technical`

- Consolidated `docs/knowledge-library/ai/3d-generation-options-2026.md`, `docs/knowledge-library/ai/text-to-3d-options-2026.md`, `docs/knowledge-library/ai/3d-generation-2026-updates.md`, and `docs/knowledge-library/platform/hunyuan3d-setup.md` into `docs/knowledge-library/ai/3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026.md` → `#ai`, `#hardware-pascal`, `#hardware-8gb`, `#platform-comfyui`. The four predecessor docs now redirect to the consolidated article.
- Added `docs/knowledge-library/technical/model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026.md` → `#technical`


- Added `docs/knowledge-library/technical/go-sidecar-expansion-opportunities-november-2026.md` ? `#technical`
## 2026-11-30 — Knowledge library additions
- Added `docs/knowledge-library/technical/character-adaptation-lora-best-practices-november-2026.md` → `#technical`

## 2026-12-01 — Knowledge library additions

- Added `docs/knowledge-library/technical/agent-code-authoring-quick-reference-2026.md` → `#technical`, `#documentation`
- Added `docs/knowledge-library/technical/agent-troubleshooting-2026.md` → `#technical`, `#documentation`
- Updated `docs/knowledge-library/index.md` — added both new articles to Technical Implementation section, extended "For AI Agents" quick-start, fixed stale stats (document count 115→193, Last Updated 2026-11-05→2026-12-01)
- Updated `docs/knowledge-library/knowledge-tracker.md` — Technical Implementation count 63→65, added both articles

- Updated `docs/knowledge-library/platform/ai-agent-navigation.md` — Added code-authoring tasks to Quick Lookup table (add backend API endpoint, add backend service, add frontend component, find feature code, troubleshoot build)
- Updated `docs/knowledge-library/technical/comfyui-workflows.md` — Added code integration note pointing to agent-code-authoring-quick-reference and ComfyUI adapter/API route locations
- Updated `docs/knowledge-library/technical/agent-code-authoring-quick-reference-2026.md` — Added minimal FastAPI endpoint code example, Feature-to-Code Location Map (14 features × API/services/adapters/frontend)

## 2026-12-01 — Sub-agent walkthrough fixes

- Updated `docs/knowledge-library/technical/agent-code-authoring-quick-reference-2026.md` — Fixed feature-to-code map: `src/features/audio/` → `src/features/audio-analysis/` (sub-agent #2 confirmed `audio/` doesn't exist). Fixed `pnpm type` → `pnpm type-check` (sub-agent #2 confirmed `type` is not a valid script; `type-check` is).
- Updated `docs/knowledge-library/technical/agent-troubleshooting-2026.md` — Added section 2.5 "ComfyUI Port Conflict (8188)" (sub-agent #3 found no dedicated ComfyUI port conflict section; troubleshooting was backend-port oriented).
- Removed orphan `packages/frontend/src/features/audio/AudioAnalysisDisplay.tsx` (created by sub-agent #2 based on incorrect doc guidance).

## 2026-12-01 — Technical reference navigation

- Updated `docs/knowledge-library/technical/technical-reference.md` — Added quick-navigation table covering all 23 sections (architecture, API, SSE, notifications, 3D, service management, data models, GPU, Blender, audio analysis, frontend, common ops, errors, dev notes, memory monitoring, health page, vision, YouTube, 3D audio visualizer) so agents can jump directly to what they need instead of scanning 908 lines
- Updated `docs/knowledge-library/index.md` — Technical Reference entry now mentions the quick-navigation table; "For AI Agents" step 1 points to it
## 2026-12-05 — Knowledge library additions
- Added `docs/knowledge-library/platform/go-tools-operator-summary-2026.md` → `#platform`

- Added `docs/knowledge-library/technical/local-voice-stack-2026.md` → `#technical`

- Added `docs/knowledge-library/platform/atomic-chat-integration-2026.md` → `#platform`

- Added `docs/knowledge-library/technical/retrieval-service-2026.md` → `#technical`

- Added `docs/knowledge-library/production/beat-synced-transitions-studio-process-2026.md` → `#production`

- Added `docs/knowledge-library/creative/transition-taxonomy-for-music-videos-2026.md` → `#creative`
## 2026-12-06 — Knowledge library additions
- Added `docs/knowledge-library/production/ai-music-video-production-stills-first-identity-animation-drift-and-the-short-take-recipe-2026.md` → `#production`
## 2026-12-08 — Knowledge library additions
- Added `docs/knowledge-library/creative/songwriting-craft-structure-hook-lyric-melody-energy-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/songwriting-for-ai-engines-translating-craft-into-engine-vocabularies-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/genre-writing-craft-phonk-synthwave-dubstep-trance-blues-and-rnb-soul-2026.md` → `#creative`
## 2026-12-10 — Knowledge library additions
- Added `docs/knowledge-library/research/suno-dubstep-test-fire-packages-2026.md` → `#research`

- Added `docs/knowledge-library/research/suno-dubstep-prompting-research-2026.md` → `#research`
## 2026-12-11 — Knowledge library additions
- Added `docs/knowledge-library/creative/consistent-character-sheets-design-and-use-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/brand-palette-kit-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/plate-criteria-pre-flight-and-grading-standard-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/artist-machinery-study-method-and-the-gunship-worked-example-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/chorus-payoff-design-withholding-release-escalation-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/full-song-pacing-architecture-shot-length-curves-and-development-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/narrative-construction-for-music-videos-the-song-is-the-beat-sheet-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/lyric-interpretation-illustration-amplification-counterpoint-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/color-scripting-for-music-videos-palette-as-an-arc-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/performance-direction-for-music-videos-coverage-address-energy-sync-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/genre-grammars-for-music-videos-conventions-and-sanctioned-breaks-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/the-director-s-treatment-document-commissioning-reference-breakdowns-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/music-video-directing-mistakes-the-checklist-2026.md` → `#creative`

- Added `docs/knowledge-library/technical/visualizer-eq-baseline-bands-smoothing-and-auto-preamp-headroom-2026.md` → `#technical`

- Added `docs/knowledge-library/creative/artist-machinery-study-nine-inch-nails-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/artist-machinery-study-celldweller-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/artist-machinery-study-klaypex-and-complextro-2026.md` → `#creative`

- Added `docs/knowledge-library/creative/artist-machinery-study-bassnectar-2026.md` → `#creative`
## 2026-12-12 — Knowledge library additions
- Added `docs/knowledge-library/platform/comfyui-custom-node-audit-2026-12.md` → `#platform`

- Added `docs/knowledge-library/platform/comfyui-gguf-node-display-name-mappings-fix-2026-12.md` → `#platform`

- Added `docs/knowledge-library/technical/comfyui-git-config-permission-issues-and-skip-worktree-protection-2026-12.md` → `#technical`

## 2026-12-13 — Knowledge library additions
- Added `docs/knowledge-library/ai/flux-1-dev-and-flux-2-klein-4b-local-gguf-2026.md` → `#ai`, `#platform-comfyui`, `#technical`
## 2026-12-14 — Knowledge library additions
- Added `docs/knowledge-library/ai/uncensored-anime-image-models-on-this-rig-2026.md` → `#ai`
## 2026-12-29 — Knowledge library additions
- Added `docs/knowledge-library/research/minimax-music-3-platform-2026.md` → `#research`
## 2026-12-30 — Knowledge library additions
- Added `docs/knowledge-library/technical/blender-5-3-bpy-api-compatibility-cheatsheet-2026.md` → `#technical`

- Added `docs/knowledge-library/production/mixing-and-finishing-guide-rap-hip-hop-memphis-phonk-2026.md` → `#production`

- Added `docs/knowledge-library/creative/artist-study-bbno-flow-and-production-craft-for-prompting-2026.md` → `#creative`
## 2026-12-31 — Knowledge library additions
- Added `docs/knowledge-library/research/lyria-on-flow-gemini-tuning-and-workbench-design-rules-2026.md` → `#research`

- Added `docs/knowledge-library/technical/mcp-for-blender-official-docs-digest-tool-semantics-env-config-and-upgrade-notes-2026.md` → `#technical`

