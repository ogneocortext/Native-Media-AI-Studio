# Architecture Decision Log

> **Purpose:** the persistent memory for stack and architecture decisions. Coding
> agents (Kilo, Cline, OpenCode, Codex, Antigravity, Devin) compress context and
> rotate — **start every session with the Quick index below**, then open only
> the entries you need, so decisions aren't re-litigated. The full log is
> ~190 KB; the index is the navigation layer and carries almost every
> session on its own. Update it when a decision is made or reversed.
>
> Format: each entry has **Status** (`Decided` / `In evaluation` / `Open`),
> **Context**, **Decision**, and **Consequences**. Open questions carry a
> **Recommendation** where one exists. **Quick index** is the navigation
> layer for readers who should not load the whole log.
>
> Current scope: D1–D91 (Decided), Q1–Q6 (Open/In evaluation/Resolved).
> Start at **Quick index** below: one line per entry, then open only the
> entries you need.
> (D69 was originally numbered D55 — a duplicate; renumbered 2026-11-05.)

## Quick index

One line per entry, so an agent can find what it needs without reading the
whole log (2000+ lines). Open the entry only when the one-liner is not
enough. **Keep this in step:** a decision added or reversed without its
line here is an incomplete decision.

**Decided**

- `D1` **Video render engine chain** (2026, Phase 1 benchmarks) — `auto` resolves **coreflux → movielite → FFmpeg**.
- `D2` **Python environment separation** — Three envs — `nma-studio-cuda` (backend + GPU + audio/ML), `comfyui-cuda` (**ComfyUI only, never backend**), `venv/` (CPU fallback).
- `D3` **Audio analysis backends** — librosa (CPU) + CUDA-accelerated FFT (`app.services.cuda`) with CPU fallback; **madmom-infer + sonara** wired as working analysis backends.
- `D4` **Stem separation + transcription stack** (2026-09-21) — **Demucs 4.1.0** + **faster-whisper 1.2.1** (`large-v3-turbo`, Pascal/sm_61 → float32, Turing+ → float16).
- `D5` **Vision analysis workflow** — All screenshot analysis goes through the project's vision script (`node tools/vision/analyze.mjs`, default `gemma4:e2b-it-qat`) or `vision-mcp.mjs`.
- `D6` **Centralized port management** (2026-09-10) — `config/ports.json` is the single source of truth; everything reads from it.
- `D7` **8GB VRAM budget as a hard constraint** — All model choices must fit 8GB: Hunyuan3D-2mini, Wan 2.2 5B 480p, Q4_K_M quants, Pascal-safe CTranslate2 compute types.
- `D8` **Job queue + observability backbone** — FastAPI `queue_manager` with retries, dead-letter queue (`GET /api/jobs/dead-letter`), metrics endpoint, SSE progress; Go sidecars (dashboard :3847,…
- `D9` **Cost estimation API + wizard integration** (2026-09-29) — Backend `POST /api/video/estimate-cost` returns `estimated_seconds`, `vram_estimate_mb`, `total_frames`, and optional `cloud_cost_usd`.
- `D10` **No GitHub Actions; local pre-commit hook for library validation** — **No GitHub Actions.** This project is local-first on Windows with heavy GPU dependencies, so hosted runners add cost and upkeep without covering…
- `D11` **Git LFS hooks are installed but track nothing** — **Leave them installed, do not add LFS tracking.** They cost nothing today, and removing them would be a change to someone else's setup with no…
- `D12` **docs/knowledge/ is app-served content, not a shadow library** — **Treat them as a separate doc set, not migration debt.** Do not retro-fit library frontmatter onto them.
- `D13` **docs/README.md is the documentation index; keep it honest with a check** — **Keep the directory layout; make the map authoritative and verified.** Restructuring 146 files would break `docs.py` (`DOCS_ROOT.rglob("*.md")`),…
- `D14` **Visualizer module decomposition over monolithic components** — Split by responsibility, not by line count.
- `D15` **Audio API split into four peer modules** — Split by responsibility into four peer modules under the same `/api/audio` prefix: `audio.py` keeps upload, analysis endpoints, the in-memory cache…
- `D16` **One shared audio-library store feeds every audio selector** — `state/audioNaming.ts` owns the naming and dedup rules as pure functions, and `state/audioLibraryStore.ts` (Zustand) owns the list.
- `D17` **GPU telemetry retention is bounded by elapsed time, and pruning actually frees space** — Retention is driven by elapsed monotonic time, expressed as two pure helpers (`next_prune_time`, `prunes_due`) plus named constants in…
- `D18` **2026 visualization audit: feature alignment and perceptual frequency scaling** — - Audit confirmed core 2026 research features are implemented and aligned:
- `D19` **Database connections are pooled per thread** — Connections are pooled per thread.
- `D20` **Nesting depth is measured, and the worst offenders are flattened by duplication** — Flatten where nesting is caused by _duplication_ or by interleaving unrelated concerns — not merely because a number is high.
- `D21` **Agent handoff portability across model providers** (2026-10-02) — The repo is provider-agnostic by design.
- `D22` **Ollama behaviour is characterised against a live server before it is refactored** — Characterise first, against a real server, then refactor.
- `D23` **Motion craft lives in a pure, unit-tested vocabulary; the spec's numbers are treated as claims to verify** — Implement the moves as pure functions in `src/features/visualizer/motion/` (D14: not in `Visualizer.tsx`), and treat every number in the handoff as…
- `D24` **Visual restraint is a declared budget with a runtime cap, not per-mode judgement** — The budget is **data**, keyed by mode, and the cap is enforced at **runtime** rather than by the size of the declaration.
- `D25` **The Canvas2D mode list has exactly one definition** — `CANVAS_2D_MODES` in `visualizerHelpers.ts` is the only definition.
- `D26` **Test tooling must not be reachable in a production build** — a test-only affordance that reaches production is a defect.
- `D32` **Break the two import cycles by inverting, and check it with a gate** (2026-10-02) — invert the dependency rather than move code around.
- `D55` **Atomic Chat adapter split into its own file** (2026-10-29) — Split Atomic Chat into `adapters/atomic_chat.py` with its own `AtomicChatAdapter` (lazy-loaded via `adapter_registry.get("atomic-chat")`).
- `D27` **A 404 from the analysis endpoint is a state, not an error** — split the concept in two — `trackName` (display, for the label and preset selection) and `trackFile` (raw library reference, for API/cache keys).
- `D28` **The studio is the post-production for Suno v6-mini drafts** (2026-10-02) — The studio owns everything between the raw mini draft and a postable social video: the audio post chain (mix polish, consistency/arrangement repair,…
- `D29` **Abandoning a ComfyUI prompt must cancel it, and a queued prompt is not a slow prompt** (2026-10-02) — Two rules, both now enforced in the adapter and the upscale service.
- `D30` **A resource wait must not hold the lock that guards unrelated work** (2026-10-02) — Resource _waits_ happen outside the lock; the lock protects only the short bookkeeping critical sections.
- `D31` **The queue reclaims stranded work, but never retries what cannot succeed** (2026-10-02) — Reclaim stranded work on both axes, and report honestly.
- `D33` **Verified interpreter selection at every Python entry point** (2026-10-06) — Selection is verified, never path-based.
- `D34` **Remix build/enhance are background jobs** (2026-10-06) — Both endpoints now validate synchronously (recipe shape, source-stem existence → 404, name collision with `overwrite` off → 409, remix/stem presence…
- `D35` **Ollama 0.40.0: adopt the capability surface, not the MLX default** (2026-10-06) — Adopt the introspection surface; ignore the engine change.
- `D36` **Ollama 0.40.1: Windows-only serving fixes, no surface change** (2026-10-08) — Adopt by upgrade only; no code or doc-surface change.
- `D37` **Vision routing: gemma4 primary, qwen3-vl family pruned** (2026-10-10) — `gemma4:e2b-it-qat` is the vision primary for **every** analysis mode in `tools/vision/analyze.mjs` (`MODE_MODEL`); qwen3-vl is reachable only via…
- `D38` **3D visualizations share one 2026-grade motion vocabulary** (2026-10-11) — A new pure module `viz-styles/vizMotion.ts` owns the shared primitives — `attackRelease` (frame-rate-independent envelope), `beatSnap` (quantizes…
- `D39` **Stale path references fail a gate** (2026-10-13) — New checker `tools/validation/check-path-references.py` scans tracked text files for repo-relative path references (`packages/…`, `tools/…`, `docs/…`,…
- `D40` **`motion/` is live; the "dead code" removal is struck** (2026-10-13) — The removal is struck and the modules stay.
- `D41` **The audible remix preview mixes server-side, from the build's own core** (2026-10-13) — The preview is a server render through the same mix core as `/build`: `stem_remixer._mix_recipe` now serves both, the preview truncating the recipe…
- `D43` **Ollama 0.40.5: catalog-drift pass, no API change** (2026-10-17) — Treat 0.40.5 as a doc-measurement pass, not a code change.
- `D42` **Local lip-sync via MuseTalk; no lip-sync APIs, ever** (2026-10-16) — MuseTalk v1.5 (MIT) is the lip-sync backend, local-only.
- `D44` **One target engine: modern Chromium** (2026-10-18) — Support exactly one engine - **modern Chromium (current stable)** - and write it down rather than leave it implied.
- `D45` **ibm/granite4.2:3b evaluated as a text model** (2026-10-22) — `ibm/granite4.2:3b` is added as a **lightweight text-only option** for simple chat/generate tasks where thinking-mode overhead is unwanted.
- `D46` **Deleted oversized Ollama models; added do-not-re-download guard** (2026-10-22) — Deleted all four model entries (`glm-4.7-flash:latest`, `qwen3.5:9b`, `minicpm-v:8b`, `minicpm-v:latest`) via `DELETE /api/delete`.
- `D47` **Deleted cloud-only Ollama models without paid keys** (2026-10-22) — Deleted all four via `DELETE /api/delete`.
- `D48` **Gate runner: two concurrent lanes, TTL probe cache** (2026-10-22) — (1) Gates execute on two concurrent lanes: python-only gates (docs, ruff, arch, routes, pytest, tools-pytest) and node-only gates (type, lint, unit,…
- `D49` **Make studio.db relocatable with bounded WAL/cache growth** (2026-10-27) — (1) `DB_PATH` is configurable via `NMA_DB_PATH` env var, defaulting to `<PROJECT_ROOT>/storage/studio.db`.
- `D50` **Zero deferred imports in the app package** (2026-10-27) — Promote all deferred imports to top level across `packages/backend/app/`.
- `D51` **Add ACE-Step isolation layer (provider updates are config-only)** (2026-10-27) — Build an ACE-Step bridge: `config/ace-step/bridge.json` (base URL, timeouts, param/response compatibility maps, tracked version/model, startup…
- `D52` **Remix/Mashup surfaced as standalone frontend feature** (2026-10-27) — (1) `RemixPage.tsx` wraps `RemixPanel` as a standalone page at `/create/remix`, reachable from the Sidebar under **Create → Remix / Mashup**.
- `D53` **Subagent layer architecture fixes** (2026-10-29) — (1) Replaced frontend polling with proper SSE streaming using EventSource API.
- `D54` **Harden npx execution across the repo** (2026-10-29) — (1) Root `opencode.json` and `packages/video-editor/opencode.json`: replaced `npx -y <pkg>@latest` with `npx --no --offline <pkg>@<version>` for all…
- `D69` **Handler/subprocess/service timeouts reduced to match local workstation** (2026-11-01; renumbered from D55 2026-11-05 — duplicate ID) — Reduce all handler/subprocess timeouts to match local execution characteristics: - `HANDLER_TIMEOUT_SECONDS`: 3600 → 300 (5 min) -…
- `D56` **Cloud gateway removed from model routing (local-first)** (2026-11-01) — Remove `cloud_gateway` from `config/model_routing.json` and remove the cloud-fallback suggestion logic from `POST /api/video/route-scene`.
- `D57` **Process tree cleanup + stale reaping for service management** (2026-11-01) — Add process tree management to `shared-utils.ps1`: - `Stop-ProcessTree` — walks the WMI process tree bottom-up, kills descendants first then the…
- `D58` **Remotion CLI render service for programmatic video control** (2026-11-01) — New `packages/backend/app/services/remotion_cli.py` wrapping `npx remotion render <composition_id> <output_path> [--codec h264] [--props <json>]`.
- `D59` **Real-time progress streaming via SSE + queue manager** (2026-11-02) — Wire `queue_manager.update_job(job.id, progress=frac, message=...)` into every long-running handler so SSE broadcasts `job.progress` events in real…
- `D60` **Job queue: cancellation, TTL, priority aging, rate limiting, pause/resume, idempotency** (2026-11-02) — (1) Removed `asyncio.shield()` from handler execution so cancellation propagates; added `JobCancelledError` and `queue_manager.is_cancelled()`…
- `D61` **Database connection pool: WAL checkpoint validation, id(conn) reuse prevention** (2026-11-02) — (1) `checkpoint_wal(mode)` validates mode against `{PASSIVE, FULL, RESTART, TRUNCATE}` and raises `ValueError` for invalid modes.
- `D62` **Database migrations: integrity check, backup, migration lock** (2026-11-02) — (1) Added `migration_lock` table — only one process migrates at a time; lock auto-expires after 5 minutes (stale-lock stealing).
- `D63` **SSE handler: fire-and-forget task tracking, HTTPException at capacity, shutdown cleanup** (2026-11-02) — (1) `SSEManager.connect()` raises `HTTPException(503, "Server at capacity, try again later")` instead of returning an orphan queue.
- `D64` **VRAM manager: NVML shutdown, exception handling, debug→warning logging** (2026-11-02) — (1) `sync_resident_state()` wrapped in try/except with `logger.warning` — flags unchanged on failure (safer than wrong state).
- `D65` **MuseTalk adapter: fp16, per-frame progress, cancellation, avatar caching, fps validation** (2026-11-02) — (1) Added `use_float16` config (default `true`) — passes `--use_float16` to MuseTalk, roughly halving VRAM from ~4 GB to ~2 GB.
- `D66` **Audio analysis progress streaming** (2026-11-02) — Added `progress_cb: Callable[[float, str], None]` parameter to `analyze_and_save()` — invoked at 4 stages: load (0.1), features (0.5), saving (0.9),…
- `D67` **Test insights generator** (2026-11-02) — New `tools/generate-test-insights.py` — discovers, runs, and categorizes the full test suite (backend pytest + frontend vitest), producing…
- `D68` **pytest basetemp override + sessionfinish PermissionError handling** (2026-11-02) — `packages/backend/tests/conftest.py`: `pytest_configure()` always uses a repo-local basetemp (`packages/.pytest_tmp`) instead of…
- `D70` **Go sidecars consolidated into one go-studio binary** (2026-11-06) — New `tools/go-studio/` — one binary hosting all five legacy listeners on their original ports and routes, so every caller (go_*_client.py,…
- `D71` **Shared GPU work lane serializes all VRAM-heavy entry points** (2026-11-06) — One process-wide `asyncio.Lock` on `VRAMManager` (`work_lane(label)` async context manager) is the single exclusion domain for VRAM-heavy work.
- `D72` **Recover jobs stranded in RETRYING across restarts** (2026-11-06) — `QueueManager.recover_stranded_retrying_jobs()` runs in `reload_from_db` after the unrunnable quarantine.
- `D73` **Eliminate retrieval import cycle by moving doc scanner into service layer** (2026-11-06) — Moved `_scan_docs_for_indexing` plus `DOCS_ROOT`/`VAULT_ROOT` into `services/retrieval_service.py` (made sync; it performs no awaits).
- `D74` **Split health into liveness (/healthz) and readiness (/readyz); convert ComfyUI workflows to API format** (2026-11-06) — Added `GET /api/health/healthz` (liveness: timestamp only, no external calls) and `GET /api/health/readyz` (readiness: checks database, ComfyUI…
- `D75` **Backend timeout guards + TanStack Query server state** (2026-11-06) — Added `asyncio.timeout(timeout)` wrappers around every ComfyUI and Ollama client call in `app/core/comfyui_client.py` and…
- `D76` **Nuked-OPN2 cycle-accurate YM2612 FM synthesis with EG state machine fixes** (2026-11-07) — (1) Patched upstream in `tools/nuked-opn2/ym3438.c`: compute attack increment on ANY transition to attack state, not just attack→attack; map AR=15…
- `D77` **Chip emulator adapter pattern for maintainable upstream integration** (2026-11-07) — Adapter pattern in `packages/backend/app/adapters/chips/`: - Base `ChipAdapter` class with unified interface: `write_register()`, `generate()`,…
- `D78` **Promote all type-aware ESLint rules from warn to error after T-LINT-01 zero-warning sweep** (2026-11-08) — Six parallel subagents eliminated every warning by root cause (typed fetch/JSON/SSE boundaries, honest optionals, dead-check removal, promise…
- `D79` **NSFW is a per-item tag plus a server-enforced visibility gate** (2026-11-20) — The flag is the existing `nsfw` **tag** — no schema change and no second store of item metadata.
- `D80` **One canonical skill set for every agent host, repo and home** (2026-11-21) — `.claude/skills/` (52 skills) is the only canonical set; `tools/util/sync-skill-mirrors.py` writes the repo mirrors and `tools/util/sync-user-skills.py` writes every home-level host, with both as hard docs gates.
- `D81` **Ollama 0.40.17: tools are validated against capabilities, tool schema keywords survive** (2026-11-21) — Adopt by upgrade plus one probe fix; `/api/chat` now 400s on `tools` for a model without the capability.
- `D82` **Never flip a text file's line endings; write through `tools/_ioutil.write_text_like()`** (2026-11-21) — `Path.write_text` on Windows turns LF into CRLF and turns a one-line edit into a whole-file diff; new gate `tools/validation/check-line-endings.py`.
- `D83` **Stated facts in AGENTS.md are checked, not trusted** (2026-11-21) — new gate `tools/validation/check-doc-facts.py` fails when a number or model in AGENTS.md no longer matches the repo.
- `D84` **AGENTS.md stays a router, not a library** (2026-11-21) — reference material moved to `docs/agents/`; ~3.0k tokens/request saved, zero lines lost.
- `D85` **Ollama 0.40.18: engine-level bumps only, no surface change** (2026-11-24) — Adopt by upgrade; llama.cpp b12651 + MLX/Inkling work are off this Windows build's path, verified live with probe + 10/10 live tests.
- `D86` **TypeScript 7 side-by-side: typescript6 API alias + @typescript/native tsc** (2026-11-26) — `typescript` catalog aliases `@typescript/typescript6` (TS6 JS API for typescript-eslint <6.1.0); `@typescript/native` is typescript@7 and owns the `tsc` binary. Same-commit dep refresh: remotion 4.0.547, vite 8.4.0, playwright 1.65.1, eslint 10.15.0.
- `D87` **go-watcher output/ listener + ffmpeg_tools offload through go-media** (2026-11-28) — Sixth go-studio listener (:3852) watches `output/` via fsnotify and pushes settled file events to `POST /api/outputs/watch-event`, which rebroadcasts `outputs_changed` over SSE; `ffmpeg_tools.py` routes probe/loudness/waveform/thumbnail through go-media `POST /run` with in-process fallback.
- `D88` **go-mcp: native MCP tool server as seventh go-studio listener** (2026-11-28) — `mcp.go` on :3853 serves the official `modelcontextprotocol/go-sdk` streamable HTTP endpoint (`POST /mcp`, stateless + JSONResponse) exposing `studio_status`, `list_media`, `media_probe`, `media_waveform`, `media_loudness`, `port_check` so MCP-capable agents call Go capabilities directly.
- `D89` **Local model roster refresh: bonsai-2 adopted, granite removed, vision fallback restored** (2026-11-29) — `bonsai-2:9b`/`:4b` (Prism ML ternary) pulled and verified; `ibm/granite4.2:3b` removed as do-not-re-pull; `qwen3-vl:4b-instruct` wired as `vision.py` fallback; all 8 chat-capable locals verified into the AI Tools picker.
- `D90` **Tailnet addresses are agent-local only** (2026-12-09) — The rig's tailnet IPv4/hostname and the cloud agent's tailnet IP live ONLY in gitignored `config/local.json`; tracked files carry `${TAILSCALE_IPV4}`/`${MAYA_CLIENT_IPV4}`/`<tailnet-hostname>` placeholders, resolved at startup by backend (`core/config.py`), Vite, and `manage-servers.ps1`. `tailscale serve` mappings stay in tailscaled state (load-bearing, ACL-gated). Enforced by `tools/validation/check-no-tailnet.py`; history rewrite via `tools/rewrite-tailnet-history.py` (dry-run proven, force-push still needs the owner's explicit go + fleet window).
- `D91` **A generation is an immutable root; everything after it is a child** (2026-12-10) — A keeper generation never re-rolls the same way, so the captured generation is never overwritten or risked; master passes, remixes, edits, and video cuts branch off it as children, and quality is maximized through the children.
- `D92` **Startup waits on readiness, not artificial timers** (2026-12-11) — `Wait-ForPort` ends on port-listen or spawned-process exit; no deadline cap (slow cold starts are not failures, crashes fail fast). Timing lines land in `output/logs/<service>.startup.log`; previous logs rotate to `.bak` (keep 5) before spawn.
- `D93` **Route-snapshot gate guards the API surface** (2026-12-11) — `tools/validation/check-route-snapshot.py` diffs the live OpenAPI surface against committed `tools/route-snapshot.txt` in the gate suite; dropped decorators (invisible to imports/types/arch) fail the gate, intentional changes regenerate the snapshot in the same commit.
- `D94` **VRAM residency flags are truthful per backend** (2026-12-11) — Offload sites clear `_ollama_loaded`/`_atomic_chat_loaded` only when that backend's unload actually returned models; Atomic Chat on native llama-server (no unload API) keeps its flag set while resident.
- `D95` **Ollama 0.40.22: patch-level, verified live, no surface change** (2026-12-11) — Adopt by upgrade; smoke-verified on this rig (embed dims 768×2, licenses/capabilities intact, Pascal sm_61 chat works). EmbeddingGemma 2 image-embedding budget change does not touch this repo's text-only path.
- `D96` **Thinking budgets inflate ×4/floor 1024, retry once on empty-at-length** (2026-12-12) — Reasoning spends from the caller's output budget, so tight budgets return empty content with `done_reason="length"` and no error. Both local adapters inflate explicit budgets to `max(requested×4, 1024)` when thinking is on (`BaseAdapter._thinking_budget`) and retry once at double budget (floor 2048) when content is empty but thinking consumed the budget; supersedes the flat +200 headroom (T-MOD-04).

**Open / in evaluation / resolved questions**

- `Q1` **3D path convergence: Unity vs Blender vs Three.js** — Resolved 2026-10-17 — converged on Three.js Studio as primary, Unity MCP as fallback for hero renders, Blender MCP as asset processing (not a…
- `Q2` **Automatic AI → shader fallback in the music video wizard** — Resolved 2026-10-17 — ComfyUI live verification complete: POST /api/integrations/music-video/generate with on_source_failure:"auto" returns HTTP 200…
- `Q3` **ComfyUI Wan smoke test** (red-pattern output) — Resolved 2026-10-06 — does not reproduce on the patched path
- `Q4` **Visualizer mode consolidation** (3D / FX / 2D) — Resolved — modes are now a priority list (`VIZ_MODE_PRIORITY` = `["3d", "shader", "2d"]`), auto-selected on track load via `selectVizMode()` in…
- `Q5` **Chroma→hue palette mapping for the shader visualizer** (2026-10-01) — Resolved — Tier 1 implemented 2026-10-01; Tier 2 deferred
- `Q6` **Worker lease/heartbeat, so the reaper cannot reclaim valid long work** (2026-10-02) — Resolved 2026-10-06 — options (a) then (c) implemented

## Decided

### D1 — Video render engine chain (2026, Phase 1 benchmarks)

- **Status:** Decided
- **Context:** Multiple compositing backends were benchmarked for the studio env.
- **Decision:** `auto` resolves **coreflux → movielite → FFmpeg**. MoviePy is
  legacy and NOT installed in the studio env. FFmpeg 8.1 is the
  always-available safety fallback (frame-accurate filter graphs).
- **Consequences:** Code: `packages/backend/app/services/video/__init__.py`
  (`get_renderer`). Never assume MoviePy exists.

### D2 — Python environment separation

- **Status:** Decided
- **Context:** Backend, ComfyUI, and music-gen have conflicting dependency needs.
- **Decision:** Three envs — `nma-studio-cuda` (backend + GPU + audio/ML),
  `comfyui-cuda` (**ComfyUI only, never backend**), `venv/` (CPU fallback).
  `tools/music-gen` gets its own isolated venv (`tools/music-gen/.venv`).
- **Consequences:** See `.python-env` for exact interpreters. Backend must run
  via `sys.executable -m demucs`, never the PATH binary.

### D3 — Audio analysis backends

- **Status:** Decided
- **Context:** Beat/tempo/energy analysis must work with and without CUDA.
- **Decision:** librosa (CPU) + CUDA-accelerated FFT (`app.services.cuda`) with
  CPU fallback; **madmom-infer + sonara** wired as working analysis backends.
- **Consequences:** Analysis payload contract is 16x smaller after the 2026
  beat/downbeat fix — don't regress `audio_analyzer.py`.

### D4 — Stem separation + transcription stack (2026-09-21)

- **Status:** Decided
- **Context:** Needed vocal/instrumental stems and lyric transcription locally.
- **Decision:** **Demucs 4.1.0** + **faster-whisper 1.2.1** (`large-v3-turbo`,
  Pascal/sm_61 → float32, Turing+ → float16). Stems auto-encode MP3 copies
  (~13% of WAV); StemMixer prefers MP3 URLs.
- **Consequences:** `POST /api/audio/separate`, `POST /api/audio/transcribe`.
- **Evaluation (2026-09-30):** Frontend `StemMixer.tsx` now handles partial
  stem-load failures per-stem instead of failing the whole mixer. CORS
  `crossOrigin` is set before `src` assignment. Unused live-metering rAF loop
  is gated behind `onLevels` prop so `StemMixerPanel` skips it. Web research
  (MDN + WebAudio spec) confirms two `AudioContext` instances (main analyser
  - stem mixer) is functional but a future optimization is to share one.

### D5 — Vision analysis workflow

- **Status:** Decided
- **Context:** Primary coding model (Step 3.7 Flash) has no vision; local Ollama
  models are VRAM-limited (one task at a time, small context).
- **Decision:** All screenshot analysis goes through the project's vision script
  (`node tools/vision/analyze.mjs`, default `gemma4:e2b-it-qat`) or
  `vision-mcp.mjs`. **Never send generic prompts** ("describe this image") —
  always mode-specific (`ui|responsive|regression|compare`) or task-specific
  prompts asking for concrete, prioritized fixes.
- **Consequences:** Agent screenshots belong in
  `packages/frontend/tests/browser/out/` (gitignored).

### D6 — Centralized port management (2026-09-10)

- **Status:** Decided
- **Context:** Backend, frontend, Go sidecars, and scripts each hardcoded ports.
- **Decision:** `config/ports.json` is the single source of truth; everything
  reads from it. Backend binds 127.0.0.1, sticky-port with dynamic increment.
- **Consequences:** `scripts/check-ports.ps1` for triage; `manage-servers.ps1`
  for stale-port recovery.

### D7 — 8GB VRAM budget as a hard constraint

- **Status:** Decided
- **Context:** Dev GPU is a GTX 1070 Ti (8GB). Cloud-GPU assumptions break the
  studio.
- **Decision:** All model choices must fit 8GB: Hunyuan3D-2mini, Wan 2.2 5B
  480p, Q4_K_M quants, Pascal-safe CTranslate2 compute types. VRAM manager
  offloads/reloads models; Ollama `keep_alive 5m` with manual enhance.
- **Consequences:** New model integrations must declare VRAM cost and an
  offload path. Serial/queue-based execution — no excessive parallelism.

### D8 — Job queue + observability backbone

- **Status:** Decided
- **Context:** Long renders + flaky adapters need durability and debuggability.
- **Decision:** FastAPI `queue_manager` with retries, dead-letter queue
  (`GET /api/jobs/dead-letter`), metrics endpoint, SSE progress; Go sidecars
  (dashboard :3847, media :3848, worker :3849, gateway :3850, ports :3851).
- **Consequences:** New long-running work goes through the queue, not ad-hoc
  threads.

### D9 — Cost estimation API + wizard integration (2026-09-29)

- **Status:** Decided
- **Context:** Users need to know local render time and VRAM before committing
  a long generation job; competitive platforms (VidMuse, MiniMax H3) surface
  cost/time upfront.
- **Decision:** Backend `POST /api/video/estimate-cost` returns
  `estimated_seconds`, `vram_estimate_mb`, `total_frames`, and optional
  `cloud_cost_usd`. Frontend wizard `Generate` step exposes an **Estimate
  Render Cost** button that calls the endpoint and shows a 4-metric card (time,
  VRAM, frames, cloud cost) without mutating job state.
- **Consequences:** `generation_estimator.py` is the single source of truth
  for time/VRAM math; wizard stays read-only until the user clicks **Generate
  Video**. Cloud pricing is opt-in per request (no default billing assumption).

### D10 — No GitHub Actions; local pre-commit hook for library validation

- **Status:** Decided
- **Context:** `tools/validation/validate-knowledge-tags.py` guards the knowledge-library
  tag taxonomy (primary tag first, no mojibake, tracker/index agreement, LF line
  endings, vocabulary drift). It runs locally and passes, but nothing invoked it
  automatically. The repo has no `.github/` directory.
- **Decision:** **No GitHub Actions.** This project is local-first on Windows
  with heavy GPU dependencies, so hosted runners add cost and upkeep without
  covering the paths most likely to break (GPU, ComfyUI, Unity/Blender).
  Instead, enforce locally: a **pre-commit hook** (`scripts/git-hooks/pre-commit`,
  installed by `scripts/install-git-hooks.sh`) runs the validator when the staged
  changes touch `docs/knowledge-library/`. It is silent and instant (~250ms) on
  every other commit.
- **Consequences:** Run `bash scripts/install-git-hooks.sh` **once after
  cloning** — `.git/hooks` is not tracked, so a fresh clone has no hook. Re-run
  it after pulling changes to `scripts/git-hooks/`. Do not re-propose CI
  workflows without the owner asking. The hook is scoped to the knowledge library
  on purpose: it does not run pytest/pnpm/ruff, which stay explicit local runs.
  Bypass for a deliberate one-off with `git commit --no-verify`.

### D11 — Git LFS hooks are installed but track nothing

- **Status:** Decided
- **Context:** `.git/hooks` contains LFS hooks (`pre-push`, `post-commit`,
  `post-merge`, `post-checkout`) installed by `git lfs install`. The repo has
  **no** LFS configuration: no `filter=lfs` entry in `.gitattributes`, no
  `lfs.url`, no pointer files in any commit, and `git lfs ls-files` is empty.
  Each hook `exit 2`s if `git-lfs` is missing from PATH, which **blocks** the
  push or commit.
- **Decision:** **Leave them installed, do not add LFS tracking.** They cost
  nothing today, and removing them would be a change to someone else's setup
  with no benefit.
- **Consequences:** If `git-lfs` ever disappears from PATH, a commit or push
  will fail with a confusing "repository is configured for Git LFS" message
  even though nothing is tracked. Fix by reinstalling Git LFS, or by removing
  those four hook files - the repo does not need them until it actually tracks
  an LFS object. `scripts/install-git-hooks.sh` lists unmanaged hooks on every
  run, so they stay visible. If large media starts being committed, revisit
  this and either adopt LFS deliberately or drop the hooks.

### D12 — docs/knowledge/ is app-served content, not a shadow library

- **Status:** Decided
- **Context:** `docs/knowledge/` holds 8 git-tracked documents outside the
  knowledge library, 7 of them with no frontmatter at all, so every tag check
  in `tools/validation/validate-knowledge-tags.py` has ignored them. They initially looked
  like an unfinished part of the tag migration. They are not: they are live
  application content.
- **Decision:** **Treat them as a separate doc set, not migration debt.** Do not
  retro-fit library frontmatter onto them. `docs.py` serves
  `DOCS_ROOT.rglob("*.md")` across all of `docs/`, and the frontend `DocsPage`
  parses and displays each document's `tags`; untagged documents therefore
  render with an empty tag list and cannot be found by tag search in the app.
  That is a real user-visible cost and the reason to act, but the fix is to
  decide per group, not to bulk-tag.
- **Consequences:** `python tools/docs-triage.py` groups the 65 untagged
  markdown files outside the library by disposition, so triage is six decisions
  rather than 65 files. The order reflects urgency: **app-served** (7 files in
  `docs/knowledge/`, user-visible), **production docs** (11 storyboards),
  **project docs** (21 guides/setup/api — read by path, so untagged is
  defensible), **notes and scratch** (8, archive candidates), **generated
  copies** under `packages/`, and **root/tool READMEs** (13, not library
  material). If a document in an app-served path needs to be findable by tag, it
  needs a tag - but that is a per-document call, and the two files that already
  have frontmatter there use a `unity` vocabulary the library guide does not
  define, which is further evidence this set follows its own conventions.

### D13 — docs/README.md is the documentation index; keep it honest with a check

- **Status:** Decided
- **Context:** `docs/` holds 146 tracked files across 14 directories, and a
  search for a common term returns the wrong document: `unity` hits 4
  directories, `audio` 3, `gpu` 3. The tree was not restructured. Instead it was
  measured: 88 of the 146 files are the knowledge library, and the remaining
  directories are distinct genres (guides, setup, architecture, plans,
  storyboards, notes) rather than arbitrary scattering. A `docs/README.md` map
  already existed, but it had drifted — it listed `api-database/` and `archive/`
  which do not exist, omitted `plans/`, never mentioned the 9 JSON data files in
  the library, and `AGENTS.md` did not point at it, so no agent read it first.
- **Decision:** **Keep the directory layout; make the map authoritative and
  verified.** Restructuring 146 files would break `docs.py`
  (`DOCS_ROOT.rglob("*.md")`), the frontend Docs page, and every `[[wiki-link]]`,
  for a problem that an index solves. `docs/README.md` is now that index, and
  `tools/validation/check-docs-map.py` fails the pre-commit hook when it drifts.
- **Consequences:** Run `python tools/validation/check-docs-map.py` after adding or removing
  a documentation directory; the pre-commit hook runs it automatically whenever
  anything under `docs/` is staged. Gitignored directories that may be absent on
  a fresh clone (`screenshots/`, `archive/`, `output/`) are allowed to be listed
  without existing. `AGENTS.md` now leads with `docs/README.md` in its bootstrap
  block and names the non-authoritative directories explicitly, so an agent
  landing on the wrong file has a stated reason to back up. If the tree ever
  needs restructuring, that is a deliberate change with a migration, not an
  accident of where files were created.

### D14 — Visualizer module decomposition over monolithic components

- **Status:** Decided
- **Context:** `Visualizer.tsx` (2,318 lines) had accumulated pure helpers,
  the canvas-capture subsystem, the Web Audio graph, track selection, preset
  application, and the whole JSX surface in one component. `Canvas2DVisualizer.tsx`
  (1,560 lines) was similar. Both mixed trivially-extractable code with genuinely
  stateful orchestration, so neither could be tested or changed safely.
- **Decision:** Split by responsibility, not by line count. Pure helpers →
  sibling modules; capture and audio-graph lifecycles → hooks that own their own
  teardown. Keep `handleSelectLibraryTrack` inline (135 lines, 23 state
  setters) — it is the track-loading coordinator, and splitting it trades real
  behavioural risk for line count alone.
- **Consequences:** Extraction is verified by diffing normalized code lines
  against `git show HEAD:`, not by "tests still pass". New visualizer work should
  go in the matching module rather than growing `Visualizer.tsx`. Only one
  `AudioContext` may exist per visualizer page (see D4);
  `useAudioGraph.ensureAudioContext` is the single creation site _within the
  visualizer_. Note: `BeatTimeline.tsx` and the `StemMixer` fallback still
  construct their own outside the visualizer — app-wide consolidation is open.

---

### D15 — Audio API split into four peer modules

- **Status:** Decided
- **Context:** `app/api/audio.py` had reached 2,746 lines with 32 routes
  spanning upload, analysis, CUDA analysis, stem separation, FFmpeg editing,
  agent profiles and file serving. Analysis helpers (the result builder, curve
  maths, visualization suggestions, section labelling) sat in the same module as
  the endpoints that call them, and `services/stem_analysis.py` imported a
  private helper back out of the API layer.
- **Decision:** Split by responsibility into four peer modules under the same
  `/api/audio` prefix: `audio.py` keeps upload, analysis endpoints, the
  in-memory cache and the JSON index; `audio_stems.py` takes separation;
  `audio_edit.py` takes extract/rename/trim/file-serving; `audio_analysis.py`
  takes the pure helpers and holds no routes. All routers are registered in
  `main.py`, so no public path, method or operation id changed (verified: 32
  routes before and after). Shared constants (`AUDIO_DIR`, `PROJECT_ROOT`,
  `ALLOWED_EXTENSIONS`, `ANALYSIS_SCHEMA_VERSION`) are mirrored per module rather
  than centralised, because importing between API modules risks a cycle and the
  duplication is three path constants.
- **Consequences:** New audio routes belong in the module matching their
  responsibility, not appended to `audio.py`; `main.py` must register all three
  routers or routes silently vanish. `find_stem_dir` now lives in
  `services/source_separation.py` — `services/` must not import from `app/api`
  (D-adjacent layering rule, verified repo-wide as zero such imports).
  `tools/snapshot-audio-routes.py --check` guards the route surface, but it
  **cannot** detect a missing import: OpenAPI is built from decorators and never
  runs a handler body, and neither `py_compile` nor a plain import resolves free
  variables. After any move under `app/api/`, call the endpoints. Extract
  dependencies with an AST free-variable pass, not grep — grep reports docstring
  mentions as usage and missed that `audio_stems.py` called none of the shared
  helpers it appeared to.

---

### D16 — One shared audio-library store feeds every audio selector

- **Status:** Decided
- **Context:** Six pages each called `listAudioFiles()` from their own
  `useEffect` and kept their own copy: ArtDirection, AudioAnalysisPage,
  KineticTypographyPage, StoryboardPage, the 3D studio's `useTrackManager`, and
  the Visualizer. That is six requests per navigation and six independent
  loading/error states. Worse, the lists did not agree: each site stripped the
  `<sha256[:8]>_` prefix with its own regex, and two forms were in use —
  `/^([0-9a-f]{8}_)+/` and `/^[0-9a-f]{8}_[0-9a-f]{8}_/`. The second requires
  _two_ prefixes, so it stripped nothing from single-prefix names; **12 of the 58
  library rows rendered a raw hash in one selector and a clean name in another**.
- **Decision:** `state/audioNaming.ts` owns the naming and dedup rules as pure
  functions, and `state/audioLibraryStore.ts` (Zustand) owns the list. The store
  keeps one in-flight promise at module scope so concurrent mounters share a
  single request, and exposes entries already decorated with `displayName`,
  `optionLabel` and a folder-aware `ref`. `useAudioLibrary()` wraps it with a
  mount-time load. Selectors render `optionLabel` and never re-derive a name.
- **Consequences:** New audio selectors must consume `useAudioLibrary()` rather
  than call `listAudioFiles()`; that function now has exactly one caller (the
  store), which is the cheapest way to detect a regression — reintroduce a
  second call site and grep finds it. Rendering a track name outside a selector
  (storyboard titles, CSV lookups, shader labels) goes through `cleanTrackName`
  in `visualizerHelpers.ts`, which delegates to the same rules. Note the
  distinction that matters: `dedupeAudioFiles` collapses by _display name_ and
  is a second gate behind the server, but it **cannot** collapse byte-identical
  files that have different names — only content hashing can, and that is a
  `tools/` data concern, not a rendering one.

---

### D17 — GPU telemetry retention is bounded by elapsed time, and pruning actually frees space

- **Status:** Decided
- **Context:** `storage/studio.db` reached 549 MB for a studio whose real content
  is ~50 audio files. The cause was `gpu_telemetry`: 125,889 rows holding a full
  JSON process list per snapshot (~3.5 KB each, 392.8 MB of JSON) sampled every
  30 s. Two independent defects let it run unbounded, and both were silent.
- **Decision:** Retention is driven by elapsed monotonic time, expressed as two
  pure helpers (`next_prune_time`, `prunes_due`) plus named constants in
  `diagnostics/resources.py`, so the policy is testable without an event loop.
  Pruning commits first and `VACUUM` runs afterwards on its own connection. The
  window is 7 days, matching every range the history endpoints accept.
- **Consequences:** The old guard was `int(event_loop.time()) % 1000 < 10` — a
  test unrelated to age, which fired on ~1.7% of cycles. Worse, `VACUUM` was
  called _inside_ the `get_db()` transaction, where SQLite raises "cannot VACUUM
  from within a transaction"; the exception aborted the cleanup, so freed pages
  sat on the freelist and the file never shrank. This is the second time in this
  project a "works" path was never executed (`VACUUM INTO` and a prune-triggered
  compaction are the same shape). **Any code that must reclaim space must be
  proven by asserting the file shrank**, not by asserting a delete count. A
  follow-up audit of the whole sqlite layer found the _identical_ defect in
  `cleanup_old_log_events` — its `finally` only closed the connection, so the
  exception still propagated and that path raised on every call deleting ≥1000
  rows. Reclaiming space is therefore only possible through `safe_vacuum()`,
  which commits first and logs rather than raises. Separately,
  `journal_mode=WAL` is set once in `init_db` rather than on each of ~113
  `get_db()` call sites, since it is a persistent database-wide property that can
  itself fail with "database is locked" while readers are active;
  `synchronous=NORMAL` and `wal_autocheckpoint` are applied per connection.
  `tools/reports/report-db-size.py` attributes the size (it works without the `dbstat`
  vtab, which the bundled sqlite3 lacks) and `tools/compact-studio-db.py`
  applies the policy. The latter uses `VACUUM INTO` + verify + swap rather than
  an in-place `VACUUM`, so an interrupted run cannot leave a truncated database.
  Result: 549.3 MB → 50.8 MB.

---

### D18 — 2026 visualization audit: feature alignment and perceptual frequency scaling

- **Status:** Decided
- **Context:** An audit of visualizer implementations against 2026 research
  (`docs/knowledge-library/creative/3d-visualization-best-practices-2026.md`,
  `docs/knowledge-library/creative/visualization-effects.md`) checked Canvas2D,
  WebGL/WebGPU, 3D (R3F), and Audio-reactive subsystems.
- **Decision:**
  - Audit confirmed core 2026 research features are implemented and aligned:
    - **Canvas2D**: Rounded bars, reflections, peak indicators, integer coordinates
      (`Math.round`), DPR capping, spring-physics smoothing (`barVelocities`),
      per-drum shockwave differentiation (kick=slow/thick, snare=fast/shear, hat=flash).
    - **WebGL/WebGPU**: Detection with WebGL2 fallback, TSL post-processing, per-stem
      energy sampling, feedback framebuffers.
    - **3D (R3F)**: drei `PerformanceMonitor` with adaptive DPR, geometry/material
      disposal helpers, delta-based motion, zero per-frame `console.log` in `useFrame`.
    - **Audio-reactive**: Per-stem energy curves, drum type classification,
      frequency band mapping, beat detection.
  - Perceptual frequency scales implemented in `canvas2dHelpers.ts` (`hzToBark`,
    `hzToERB`, `hzToMel`, `barkFreqMap`, `melFreqMap`) and wired into
    `Canvas2DVisualizer.tsx` via `perceptualScale` prop (`"linear" | "log" | "bark" | "mel"`),
    providing critical-band and pitch-perception mapping matching human hearing.
  - Advanced/high-risk features explicitly remain deferred as documented (compute
    shaders with `StorageBufferAttribute`, predictive beat oscillator hooks, and
    complex genre-aware preset consolidation).
- **Consequences:** Visualizer implementations fully match 2026 research documentation.
  No code changes or monolithic refactoring needed.

---

### D19 — Database connections are pooled per thread

- **Status:** Decided
- **Context:** `get_db()` opened and closed a connection on every call, at ~113
  call sites. Measured: 0.970 ms per call against 0.006 ms for reuse — about 98%
  of the cost was opening the file and re-issuing the PRAGMAs.
- **Decision:** Connections are pooled per thread. `get_db()` borrows from the
  thread's pool and returns the connection instead of closing it;
  `_open_connection()` is the single place a connection is created, so the
  PRAGMAs are applied once rather than repeated per call site. The pool is bounded
  at 16 per thread and closed on shutdown via `close_pooled_connections()`.
- **Consequences:** Per-thread rather than a single shared connection, because
  `asyncio.to_thread` appears at 61 sites and concurrent DB work really does run
  on several threads; `check_same_thread=False` permits cross-thread use but does
  not make _concurrent_ use safe. Two rules follow from reuse, and both are
  enforced by tests rather than convention. First, **a pooled connection is only
  reused while `DB_PATH` is unchanged** — the first unconditional version passed
  review and then failed 10 existing tests with "no such table", because a
  connection opened against the old file kept serving it. That is a latent
  multi-database hazard, not merely a test artefact. Second,
  `release_connection` rolls back rather than returning a mid-transaction
  connection, so a caller using `get_connection()` directly and forgetting to
  commit cannot leak a write into the next caller. Functions that close their own
  connection must use `get_connection_unpooled()`: closing a pooled one would
  leave the pool holding a dead reference. Note also that **file size is not a
  valid assertion target in WAL mode** — written pages sit in `-wal` until a
  checkpoint, so a test comparing sizes across a commit can see the file "grow"
  after a successful VACUUM. Two such tests were corrected to checkpoint first.

---

### D20 — Nesting depth is measured, and the worst offenders are flattened by duplication

- **Status:** Decided
- **Context:** `tools/reports/report-nesting.py` measures real control-flow nesting depth
  per function by AST: **118 functions** in `packages/backend/app` sit at depth ≥ 4,
  the worst at 9. Deep nesting is a proxy for "hard to navigate", and it is
  measurable, so the candidates can be chosen by number rather than taste.
- **Decision:** Flatten where nesting is caused by _duplication_ or by
  interleaving unrelated concerns — not merely because a number is high.
  `get_result` (depth 8, 10 deeply-nested returns) held two near-identical
  30-line blocks differing only in subdirectory, `kind` and timeout; it is now
  depth 3 over `_save_comfyui_asset` + `_collect_comfyui_outputs`. `get_video_models`
  (depth 8) interleaved a Wan-variant `if/elif` chain with filesystem scanning; it
  is now depth 3 over `_wan_variant_fields` + `_scan_model_dir`, with the variant
  labels as named constants.
- **Consequences:** Flattening is a behaviour-preserving refactor, so the evidence
  that matters is the route surface and the endpoints, not the diff. Refactoring
  `get_result` initially **broke the module**: an edit consumed the `def` line and
  orphaned the `@router.get("/comfyui/video-models")` decorator onto a constant,
  which is a `SyntaxError` at import. A second edit invented a `@router.get`
  that had never existed. Neither showed up in the unit tests. The route surface
  was therefore verified by building HEAD, stashing the change, and comparing
  OpenAPI: **245 paths before and after**. Any future flattening of a router file
  needs the same check — a decorator is not a line you can move freely.
  A test that assumes behaviour is a test that can be wrong: the first version
  asserted a blank filename falls through to the next candidate, but
  `sanitize_filename("")` raises, so it is an error.

  `report-nesting.py --baseline` is wired into `check-all.py`, so a function that
  gets _deeper_ fails the `docs` gate and the pre-commit hook. Flattening is never
  required; only regression is. Three silent-failure modes had to be closed
  first, each found by testing the gate rather than trusting it: it passed
  vacuously when the baseline matched no functions; it passed when a file failed
  to parse, because skipping an unparseable file _lowered_ the score; and its
  keys were path-dependent, so a relative and an absolute root disagreed about
  the same tree. `tools/util/verify-nesting-gate.py` exists so the gate is proven able
  to fail. This is the same lesson as the VACUUM and missing-import bugs:
  **a check must be shown to fail before its passing means anything.**

---

### D21 — Agent handoff portability across model providers (2026-10-02)

- **Status:** Decided
- **Context:** The coding models used on this repo rotate. The owner works
  through free promotional windows on third-party providers — current: Space
  Bunny Alpha via Cline Desktop (OpenRouter `stealth/space-bunny-alpha`,
  anonymous preview, owner unclaimed, widely fingerprinted as MiniMax M3.1);
  previous sessions used other models. Each model has different strengths,
  weaknesses, and failure modes, and a switch can happen mid-stream. Work must
  survive the switch without rediscovery, and a new model must be productive
  in its first session.
- **Decision:** The repo is provider-agnostic by design. Five rules:
  1. Instructions are behavioral, not model-specific — describe outcomes and
     constraints, never prompt hacks tuned to one model.
  2. File-based state for handoffs: this decision log, ADRs, and structured
     state files. Any agent landing fresh starts at `docs/README.md` → this
     log (already required by the AGENTS.md bootstrap).
  3. Commits carry the reasoning (the "why"), so `git log` is a guidance
     channel for the next agent, whatever model it runs.
  4. Checker/guard scripts are the model-agnostic enforcement layer — they
     verify work regardless of which model produced it. Precedents: the
     encoding guard, the route-surface snapshot, `tools/validation/check-docs-map.py`,
     the nesting gate (`report-nesting.py --baseline` in `check-all.py`). A
     new model is onboarded by running the checkers, not by re-learning the
     repo.
  5. Per-provider behavior notes live in
     `docs/architecture/provider-notes.md`: observed strengths, weaknesses,
     and quirks per model+provider (e.g. "strong at X, weak at Y, needs
     explicit Z"). On a provider switch, append a section — do not rewrite
     the instructions.
- **Consequences:** New agent-facing docs must not assume a specific model.
  Provider notes are append-only observations, not instructions; anything that
  graduates into a rule moves to AGENTS.md or this log. The checkers are the
  stable contract across providers — if a new model cannot satisfy them, that
  is signal about the model, not a reason to weaken the check.

---

### D22 — Ollama behaviour is characterised against a live server before it is refactored

- **Status:** Decided
- **Context:** `adapters/ollama.py` is 1,470 lines and `ollama_chat` is the
  deepest function in the backend (nesting depth 9). It was left unflattened in
  D20 because it had **no tests at all**, and D20's own lesson was that
  behaviour-preserving claims need evidence rather than a clean diff.
- **Decision:** Characterise first, against a real server, then refactor.
  `tools/util/probe-ollama.py` observes behaviour; `tests/test_ollama_live.py` pins it
  and skips when no server is reachable.
- **Consequences:** The contract the adapter actually relies on is now written
  down rather than assumed. `think=False` **omits** the `thinking` key rather
  than returning an empty string. `tool_calls[].function.arguments` is a **dict**,
  which is what `execute_tool_call`'s `**arguments` needs — a JSON string would
  make every tool call raise `TypeError`. An unknown model raises
  `RuntimeError`; an unknown tool does **not** raise, it returns
  `"Unknown tool: <name>"`, which a caller that never inspects the result feeds
  back to the model as a successful tool result. An empty `messages` list is
  HTTP 200, so `done` alone is not evidence of a usable answer.
  Two operational facts are worth keeping. **Remote models are excluded**, and
  the exclusion is authoritative rather than a name guess: Ollama marks them with
  `remote_host`/`remote_model`, and a remote entry reports `size: 326`, which
  would otherwise win a "smallest model" sort and then fail with HTTP 402 —
  measuring the network instead of the server under test. `:cloud` is kept only as
  a fallback. Two tests pin this, one of which fails if selection ever returns a
  remote entry. And the first inference pays a **52 s model load** against 0.7 s
  warm, which is why the test fixture is module-scoped and reuses one model
  (10 passed in 2.1 s warm).
  Live tests are skipped rather than failed when Ollama is absent, because a
  missing optional service is not a defect — but `NMA_OLLAMA_TESTS=1` makes them
  required, so a verification run can insist on them.

### D23 — Motion craft lives in a pure, unit-tested vocabulary; the spec's numbers are treated as claims to verify

- **Status:** Decided
- **Context:** `app-research-gaps-2026.md` §16 recorded that 17 creative/visual
  docs covered _how to render_ and none covered motion _craft_, so every
  reactive parameter shared one trigger source, one direction and one easing
  curve — an oscilloscope, not an organism. The 2026-10-02 Gemini handoff
  supplied 10 named moves with defaults. That handoff states it was written
  **without access to this repo**, so its field names are proposals, and two of
  its numeric claims are wrong (below).
- **Decision:** Implement the moves as pure functions in
  `src/features/visualizer/motion/` (D14: not in `Visualizer.tsx`), and treat
  every number in the handoff as a **claim to verify** rather than a
  specification to transcribe. Unit tests assert the spec's invariants — volume
  conservation, monotonic recovery, exact rest — not just its constants, so a
  derivation error in the source document fails here instead of shipping.
- **Corrections found by doing that:** `flareXZ` is documented as
  `1.154 (= 1/0.75, volume-preserving)`; the number is right (`1/√0.75`) but the
  derivation is not, and `1/0.75` inflates volume 33% on every kick.
  `stepAngle: 0.196` is a rounded `2π/32` and leaves a 0.011 rad seam every 32
  hats. Both are noted in the module and in the handoff's follow-ups.
- **Consequences:** The vocabulary is testable without a browser (151 assertions,
  ~0.4 s), which is what made three further bugs findable at all: an unreachable
  snap-out branch, a seconds-vs-milliseconds unit mismatch that shortened the
  release window to 1 ms, and a driver that deformed the mesh _most_ in silence
  because it fed a time-since-impact curve a zero amplitude. Nothing is wired
  into a viz style yet — that mapping is per-style tuning and is deliberately
  left open rather than guessed.

### D24 — Visual restraint is a declared budget with a runtime cap, not per-mode judgement

- **Status:** Decided
- **Context:** The 2026-10-02 Canvas2D diagnosis found all four global effects
  (trail, phrase flash, beat vignette, shockwaves) drawn unconditionally in all
  13 modes, ahead of the mode's own rendering — 5-7 simultaneous large-area
  effects and no focal point. It asked where the budget should live and
  recommended "data ... reviewable in one place". The same day, a second handoff
  proposed a Parameter Modulation Hub with sidechain ducking to enforce
  "one thing at a time".
- **Decision:** The budget is **data**, keyed by mode, and the cap is enforced at
  **runtime** rather than by the size of the declaration. A mode may declare more
  effects than the cap because which ones fire is frame-dependent (`bars`
  declares three); what is forbidden is three firing at once, and
  `resolveActiveEffects` + `EFFECT_PRIORITY` guarantee that.
- **Consequences:** Adding a mode is now a deliberate act — an undeclared mode
  renders inert rather than inheriting the previous stack, which is the
  mechanical form of "do not add a 14th mode until the effect budget exists".
  The budget also forced two corrections the diagnosis only implied: `bars` was
  carrying a trail alpha the doc's allocation says it should not have, and
  shockwave _spawning_ had to be gated as well as drawing (otherwise rings leak
  across a mode switch and fill the 8-ring pool).
  The Parameter Modulation Hub and sidechain ducking are **not** built. The
  budget already delivers the mechanical guarantee it was meant to provide, and
  ducking needs the per-style mapping that D23 deliberately left open.
- **Validated live (2026-10-02, browser automation).** Driven through
  `/visualizer` with real tracks. Frame-complexity SD while playing vs paused at
  the _same_ audio position: **6.064 → 0.018** (331x), restoring to 6.053 on
  resume — the motion is genuinely audio-driven and reversible, not idle
  animation. Volume 0 also flattens it (SD 1.977). The _live_ module served by
  Vite was imported and exercised in-page: `MAX_EFFECTS=2`,
  `VIGNETTE_ALPHA_CEILING=0.225`, **0 violations across all 13 modes**, `bars`
  capped at 2 (vignette dropped), `aurora` at 0, an unknown mode inert.
  Per the diagnosis doc's own validation rule, three track types were checked
  (dense EDM / sparse G-funk / acoustic): **16/16 distinct frames each**, SD
  4.98 / 11.53 / 13.49.
- **Open:** asymmetric band smoothing is still only _tested_, not wired into a
  mode; the AE doc's Parameter Modulation Hub / sidechain ducking and the Trap
  Nation `radial` preset are not built. A corner-pixel probe was tried as a
  trail-preservation test and **discarded as confounded** — different modes draw
  different geometry into the same corner, so it cannot separate "no trail" from
  "geometry moved". Trail behaviour remains verified by the budget table and the
  runtime resolver, not by pixels.

### D25 — The Canvas2D mode list has exactly one definition

- **Status:** Decided
- **Context:** Found by browser automation, not by reading. The live picker had
  **12 options and no `aurora`**, while `Canvas2DVisualizer` rendered aurora and
  `MODE_BUDGETS` budgeted it — an implemented, tuned, fully-tested mode no user
  could select. It was reachable only through `__VIZ_TEST__.set2DMode('aurora')`,
  which is precisely how dead UI survives a test suite. The cause was **four
  divergent copies** of the mode list: `CANVAS_2D_MODES`, an inline `useState`
  union, the `Props.mode` union, and the budget's key set.
- **Also found:** the hidden test-panel picker offered
  `value="stereo-split-bands"` — not a real mode (it is `stereo-split-bars`).
  Selecting it set state to a value no branch handles, so the canvas fell through
  every `else if` and drew nothing.
- **Decision:** `CANVAS_2D_MODES` in `visualizerHelpers.ts` is the only
  definition. The budget imports `Canvas2DMode` from it rather than redeclaring;
  `useState` uses it instead of an inline union; and **both** `<select>`s render
  `CANVAS_2D_MODES.map(...)` instead of hardcoded `<option>`s. The compact menu
  keeps short labels via `CANVAS_2D_MODE_SHORT_LABELS` (typed
  `Record<Canvas2DMode, string>`, so a missing entry is a compile error rather
  than a blank option). The `as any` casts on the mode selects and the test
  harness are gone.
- **Consequences:** Adding a 14th mode is now a one-line change in one array, and
  the 12-vs-13 drift cannot recur silently. `canvas2dModeBudget.test.ts` asserts
  the budget equals the canonical list both ways, that both label maps cover it,
  and that no label map invents a value outside it. Verified in the browser: the
  picker now offers 13 options including Aurora, the invalid value is gone, and
  selecting `aurora` / `stereo-split-bars` through the UI sets state and renders.
- **Checked and left alone:** `CANVAS_2D_MODES.slice(0, 9)` in the keyboard
  -shortcut panel is _correct_, not a magic number: the keydown handler accepts
  `k >= "1" && k <= "9"` and indexes `CANVAS_2D_MODES[Number(k) - 1]`, so keys
  1-9 cover indices 0-8 exactly. The last three modes (constellation,
  particles, aurora) are picker-only because there is no 10th digit key. The
  display and the handler agree, so there is nothing to fix.

### D26 — Test tooling must not be reachable in a production build

- **Status:** Decided
- **Context:** A full Playwright run (77 passed / 3 failed) surfaced three issues
  that were never app defects, and one that was.
- **The harness shipped to production.** `window.__VIZ_TEST__` was registered
  with no `import.meta.env.DEV` guard and was **verified present in
  `dist/assets/Visualizer-*.js`**. Anyone with a devtools console could load an
  arbitrary library track, switch render modes, and toggle layers. The Ctrl+Shift+T
  test panel — which dumps live state to the screen — was reachable in production
  for the same reason. Both are now behind `import.meta.env.DEV`, which Vite
  substitutes statically, so the block is _removed_ from the production bundle
  rather than skipped at runtime. Verified: `__VIZ_TEST__` and `selectTrack` are
  both absent from the rebuilt bundle.
- **All three E2E failures had one root cause, in the test environment.** The Vite
  dev server injects `/__devtools/embedded.js`, which (a) sits above the app and
  swallowed the sidebar footer click — `sidebar.spec.ts` timed out on a button
  that Playwright itself reported as "visible, enabled and stable", because
  `elementFromPoint` at its centre returned the overlay; and (b) fetches icons
  from `https://api.iconify.design` at runtime, whose CORS errors then failed the
  two `unity.spec.ts` console assertions. Confirmed by blocking the route: all
  three pass. Fixed once in `removeDevToolOverlays()`, called from both
  `cleanupRoutes` **and** `navigateWithWait` (cleaning only in `beforeEach` is
  useless — the overlay is re-injected on every navigation).
- **Decision:** a test-only affordance that reaches production is a defect.
  Guard the harness, block dev-overlay requests in the shared helper, and treat
  "the suite fails for environmental reasons" as a test bug to fix rather than a
  flake to re-run.
- **Also fixed:** `settings.spec.ts` asserted `toBeGreaterThanOrEqual(0)` on an
  element count — true for every array, so it could never fail. It now asserts
  the control is visible and keyboard-focusable, plus a new test that every
  settings form control has an accessible name.
- **That new test immediately found a real defect**: the Ollama URL input had
  only a `placeholder`, no accessible name, while its siblings on the same page
  had `aria-label`. Fixed. A wider sweep found the same class elsewhere (search
  boxes and filter selects on `/library`, `/logs`, `/audio-analysis`,
  `/storyboards`; five inputs on `/unity`; three nameless ghost buttons), which is
  **recorded as open rather than silently fixed** — it is a broad, low-risk but
  multi-file a11y sweep and belongs in its own change.
- **Gotcha worth keeping:** `page.evaluate` bodies are transpiled as plain JS, so
  TypeScript generics inside them (`querySelectorAll<HTMLElement>(...)`) are a
  runtime syntax error that `tsc` on the spec file does not catch.

### D32 — Break the two import cycles by inverting, and check it with a gate (2026-10-02)

- **Status:** Decided
- **Context:** A request to "fix the convoluted backend" was measured before being
  acted on. It is largely **not** convoluted: 122 modules / 36,351 lines, max fan-out
  20 (`main.py`, expected for a router aggregator), only one file over 3,000 lines.
  A broad rewrite would have been high-risk and low-reward, and this repo has a
  documented history of large splits going wrong (`audio_stems.py`: "the first
  attempt at this split got it wrong twice... the route snapshot still passed,
  because OpenAPI is generated from decorators and never executes a handler body").
  The measurement did find **two real structural defects**, both invisible to
  casual reading because deferred imports hide them from the module graph:
  1. `queue.manager -> diagnostics.resources -> services.vram_manager -> queue.manager`
     — held open by an `import ... from ..diagnostics.resources` inside `enqueue`.
  2. `services.vram_manager -> adapters.ollama -> queue.manager -> ... -> vram_manager`
     — held open by **four** deferred imports, each also re-reading the adapter's
     _private_ `_last_model` across a module boundary and re-implementing the same
     `"llama"` sanitisation.
     Plus one layering inversion: `services.ffmpeg_tools -> api.outputs`, a service
     reaching back into the API layer for `extract_audio_cover`.
- **Decision:** invert the dependency rather than move code around.
  - `VRAMManager.set_queue_provider()` and module-level `set_last_model_provider()`
    take that state as an argument; `main.py` (the composition root) wires both.
    `vram_manager` now imports nothing from `queue` or `adapters`.
  - `extract_audio_cover` moved to `services/media_covers.py`, with its only
    dependency, `_run_subprocess_thread`, lifted to a leaf
    `services/subprocess_runner.py`. `api/outputs.py` imports from the service.
  - **The repeated `_last_model` reads collapsed** into one `_resolve_last_model()`
    that never raises, so a broken provider degrades to the default model instead of
    failing a VRAM reload.
- **Now enforced:** `tools/validation/check-import-cycles.py`, registered as the `arch` gate
  between `ruff` and `type`. It reports **0 cycles / 0 inversions** over 122
  modules and 267 edges. Verified by mutation, not by inspection: re-adding the
  `vram_manager -> queue.manager` edge makes it exit 1 with the exact cycle, and
  re-adding `ffmpeg_tools -> api.outputs` makes it exit 1 with the inversion.
  (A first mutation into `ffmpeg_tools -> queue.manager` correctly did **not** fail,
  because `queue.manager` does not import `ffmpeg_tools` — that edge is genuinely
  acyclic, so exit 0 was the right answer rather than a missed detection.)
- **Recorded honestly:** while moving code I inserted a `return` above the rest of
  `VRAMManager.__init__`, silently dropping **every** VRAM threshold
  (`MIN_VRAM_FOR_3D`, `MIN_VRAM_FOR_MUSIC`, `MIN_VRAM_FOR_AUDIO`, ...). Four
  existing tests caught it immediately (`AttributeError`). Ruff and an
  `app.main` import both passed, because neither constructs a `VRAMManager` —
  which is the concrete case for why pytest is excluded from the pre-push hook's
  scope but required before pushing. Thresholds now live in `_init_thresholds()`,
  called from `__init__`.
- **Deliberately not done:** `core/database.py` (3,087 lines) is the one file big
  enough to be worth splitting, but it was left alone. It is one cohesive concern,
  splitting it would touch every route, and the measurement gave no evidence of a
  defect there — the same standard that rejected the broad rewrite.

---

---

### D55 — Atomic Chat adapter split into its own file (2026-10-29)

- **Status:** Decided
- **Context:** `adapters/ollama.py` contained both Ollama and Atomic Chat integration logic (~1,470 lines, with Atomic Chat routing, health checks, model discovery, and OpenAI-compatible chat/stream requests interleaved). Atomic Chat is a separate desktop app (Electron-based, port 1337) that serves its own model (Qwen3.5 GGUF) into the same 8 GB VRAM as Ollama. Routing through OllamaAdapter meant caller-supplied model names (e.g. `gemma4:e2b-it-qat`) were passed to Atomic Chat, which rejected them as `model_not_found`, and the fallback-to-Ollama path silently swallowed the error.
- **Decision:** Split Atomic Chat into `adapters/atomic_chat.py` with its own `AtomicChatAdapter` (lazy-loaded via `adapter_registry.get("atomic-chat")`). `OllamaAdapter` is Ollama-only. `registry.py` lazily initialises both adapters on first request. `integrations_generation.py` routes to Atomic Chat when `atomic_chat_enabled` is true, falling back to Ollama. Atomic Chat discovers its resident model via `/v1/models` rather than accepting caller-supplied names. Tool execution still uses `OllamaAdapter` regardless of which LLM serves chat. VRAM manager tracks both Ollama and Atomic Chat last-loaded models via separate providers.
- **Files:** packages/backend/app/adapters/atomic_chat.py (new), packages/backend/app/adapters/ollama.py (Atomic Chat code removed), packages/backend/app/adapters/registry.py (lazy-load AtomicChatAdapter), packages/backend/app/api/integrations_generation.py (route by flag), packages/backend/app/agents/api_client.py (docstring), scripts/manage-servers.ps1 (atomic-chat service entry), scripts/start-services.ps1 (atomic-chat in default list), scripts/shared-utils.ps1 (atomic_chat_port).
- **Consequences:** Ollama and Atomic Chat are fully separable. Each adapter owns its model discovery and health check. No more silent model_not_found fallbacks. Import cycle gate (check-import-cycles.py) still reports 0 cycles / 0 inversions.


## Open questions

### Q1 — 3D path convergence: Unity vs Blender vs Three.js

- **Status:** Resolved 2026-10-17 — converged on Three.js Studio as primary, Unity MCP as fallback for hero renders, Blender MCP as asset processing (not a competing viz path).
- **Context:** Three parallel 3D tracks exist: Unity MCP (`unity-project-mcp/`
  - standalone `unity-visualizer/`), Blender MCP, and the Three.js Studio
    (6 templates: Concert Stage, Cosmic Void, Equalizer Wall, Geometric City,
    Vinyl Spin, Pulse Orb). Each is a maintenance surface and a version-bump risk.
- **Options:** (a) Keep all three; (b) converge on one primary + one fallback.
- **Recommendation:** Converge. Three.js Studio is the cheapest to maintain
  (no external editor version to chase) and already beat-synced; keep Unity
  for hero renders only if it's earning its complexity. **Do not delete
  `unity-visualizer/` in any cleanup** — protected directory per AGENTS.md.
- **Measurement:**
  - **Three.js Studio + viz-styles:** routed at `/three-js-studio` (6 scene templates), 15 audio-reactive Three.js/R3F styles in `viz-styles/` consumed by `VisualizerScene.tsx`, shared motion primitives in `vizMotion.ts` (unit tested), 5 three-js-studio service tests, beat-synced via `beatPhrasing`/`sectionDriver`/`audioDriven` templates, zero external editor dependency, covered by frontend gates (tsc/eslint/vitest). → **PRIMARY**
  - **Unity MCP:** backend router `app/api/unity_control.py` (`/api/unity/status,/commands,/command,/capture`), frontend `UnityControlPage.tsx`, 17-tool MCP bridge `tools/mcp/unity-mcp-bridge.mjs`, but **zero tests**, disabled by default in Kilo/Cline configs, requires Unity Editor running, port file outlives crashes. → **Fallback (hero renders/capture only, when Unity is reachable)**
  - **Unity Visualizer (`unity-visualizer/`):** standalone Unity 6000.6.0f1 project, protected per AGENTS.md — unchanged.
  - **Blender MCP (`tools/blender/`):** `builder.py` + `lyrics_sync.py` (no `.blend` files), invoked via `blender --background --python` from `gen3d_service.py`/`outputs.py`/`native_open.py` for GLB decimation, chrome materials, thumbnails — **asset processing, not a competing viz path**; zero tests.
- **Code change:** `ResultPanel.tsx` reorders the three post-generation action buttons to "Send to Studio" (primary) → "Open in Blender" → "Open in Unity" (fallback), with a comment documenting the hierarchy.

### Q2 — Automatic AI → shader fallback in the music video wizard

- **Status:** Resolved 2026-10-17 — ComfyUI live verification complete: POST /api/integrations/music-video/generate with on_source_failure:"auto" returns HTTP 200 (not 503) with degraded:true when ComfyUI is down, and degraded:false when ComfyUI is healthy. Also fixed job.status.value → str(job.status) 500 in the generate/preview responses, and added adapter.get_status() == CONNECTED check so a registered-but-disconnected adapter degrades like a missing one.
- **Context:** The wizard's per-section generation targets ComfyUI; if ComfyUI
  is down it returns 503 and the job dies. Shader presets (genre-mapped, e.g.
  `fireCrown` → Drift Phonk) and the Canvas2D visualizer exist as _manual_
  modes only. The engine-level fallback (coreflux → movielite → FFmpeg) covers
  compositing, not visual _source_.
- **Options:** (a) Per-section `preferred` + `fallback` visual source, fallback
  auto-picked from the section's energy/genre mapping; (b) leave manual.
- **Recommendation:** (a). A failed AI section should degrade to a beat-synced
  shader render, not fail the job. This is the core "deterministic fallback for
  flaky AI assets" design goal.
- **Implementation (2026-10-06, commit `7b29d72`):** option (a) built as a
  job-level rather than per-section fallback — `services/visual_fallback.py`
  (genre/track-name/energy/BPM → preset, mirroring the frontend
  `selectVisualPreset`), `MusicVideoRequest` gains `genre`, `track_name`,
  `on_source_failure` (`auto`|`fail`), missing-adapter and VRAM-shortfall
  queue a degraded visualization job instead of 503, and the handler degrades
  a failed AI render mid-flight with `degraded` / `visual_source_used` /
  `fallback_reason` on the result. `fail` preserves the old hard-fail. Live-verified 2026-10-17 against real ComfyUI (degraded + healthy paths both return HTTP 200).

### Q3 — ComfyUI Wan smoke test (red-pattern output)

- **Status:** Resolved 2026-10-06 — does not reproduce on the patched path
- **Context:** Wan 2.1/2.2 two-second smoke test through ComfyUI produced only a
  red abstract pattern. `comfyui.py` was patched (model-dir resolution, T5/VAE
  existence checks, logging) but was **unverified until a real rerun produces
  valid output**. Wan requires a UMT5-family encoder — ordinary T5 is not
  interchangeable; loader menus mix Hunyuan3D and Wan entries.
- **Rerun (2026-10-06, ComfyUI started fresh on :8188, queue empty):** drove
  `ComfyUIAdapter._generate_video` directly (production code path, no queue):
  `ckpt=Wan2.2-TI2V-5B-Q4_K_M.gguf`, `t5=umt5_xxl_fp16.safetensors`
  (fp16 preferred path — no fp8-scaled rejection), `vae=wan2.2_vae.safetensors`,
  12 steps / cfg 6.0 / unipc / shift 5.0 / seed 7, 25 frames 832×480 @12fps.
  Zero missing-file warnings; wall 853.7 s → `output/video/NativeMediaAI_WanGGUF_00004.gif`.
- **Measured against the 2026-09-20 red-pattern artifact (`..._00001.gif`, 81f):**
  channel means went from crushed blue (R~102–128/G~89–110/**B~11–35**) to
  balanced warm (R~190–202/G~167–193/B~157–182); mean interframe diff **26.06
  → 3.90** (old minimum 9.48 = every frame flickered; new maximum 9.84);
  edge density 0.097 → 0.169. The old output was temporally incoherent
  structured noise; the new output is a coherent, smoothly evolving render.
- **Root cause (best available):** the 9/20 artifact predates the T5/VAE
  resolution patches and its exact trigger is unrecoverable from surviving
  artifacts — but the two prime suspects (fp8-scaled T5 rejection, VAE
  mismatch) are both closed by construction now: pre-submit existence checks
  warn loudly, and `_resolve_wan_assets` prefers the fp16 encoder. If a red
  pattern ever returns, the triage order is conditioning (T5) → decode (VAE)
  → convergence (steps), and `comfyui_workflow_handler.py` now writes a
  debug artifact per Wan attempt so the evidence is captured at the time.

### Q4 — Visualizer mode consolidation (3D / FX / 2D)

- **Status:** Resolved — modes are now a priority list (`VIZ_MODE_PRIORITY` =
  `["3d", "shader", "2d"]`), auto-selected on track load via `selectVizMode()`
  in `visualizerHelpers.ts` based on track energy, BPM and genre, falling back
  down `VIZ_MODE_PRIORITY` if the top choice isn't suitable. Manual toggle /
  keyboard shortcuts / toolbar button / test-panel dropdown remain as overrides,
  guarded by `userPickedVizModeRef` (mirrors `userPickedGenrePresetRef`) and
  reset on each new track so auto-selection runs again. 10 unit tests in
  `selectVizMode.test.ts` pin the selection rules and boundary behavior.

### Q5 — Chroma→hue palette mapping for the shader visualizer (2026-10-01)

- **Status:** Resolved — Tier 1 implemented 2026-10-01; Tier 2 deferred
- **Resolution:** Option (a) shipped. `keyPalette.ts` (pure mapping),
  `useKeyPalette.ts`, the three uniforms wired through `ShaderCanvas.tsx` and
  `ShaderVisualizer.tsx`, and `spectralReactor` consumes them weighted by
  confidence. Verified against the spec table, the worked example, both
  thresholds, and malformed input. Option (b) is not started — it needs
  `chroma_frames` in the analyzer output.
- **What the spec got wrong:** it assumed `analysis.json` already carried
  `key_confidence_r` and `key_runner_up`. There are **two** analyzers, and only
  `tools/audio-analysis/analyze.py` emitted those fields; `tools/audio/audio_agent_profile.py`
  — which produced the committed sample files — emitted a clamped
  `key_confidence` and no runner-up at all. That analyzer and the
  `GET /api/audio/analysis/by-filename/{filename}` response were aligned to emit
  the same key fields before Tier 1 was wired against them. Committed analysis
  files still need re-analysis; they resolve to the neutral fallback until then.
- **Context:** The shader visualizer's uniforms (`u_time`, `u_bass`, `u_mid`,
  `u_treble`, `u_beat`, `u_energy`, `u_peak`) carry energy but no harmonic
  information, so palette is arbitrary per preset. The audio-analysis pipeline
  already emits `estimated_key` ("A minor" format, Krumhansl/Pearson r) plus
  runner-up and confidence in `analysis.json` — classical DSP, no model, fits
  the deterministic-fallback design goal (Q2).
- **Options:** (a) Tier 1: three static per-track uniforms (`u_key_hue`,
  `u_key_sat`, `u_key_conf`) — pitch class → hue via circle of fifths
  (harmonically adjacent keys grade-shift smoothly), mode → saturation,
  confidence → runner-up blend / neutral fallback below r=0.4;
  (b) Tier 2: per-frame chroma (requires adding `chroma_frames` to
  `analyze.py` output) for chord-change palette shifts.
- **Recommendation:** (a) now — 3 floats, unmeasurable on the GTX 1070 Ti,
  wiring follows the existing `ShaderCanvas.tsx` uniform pattern; (b) later.
  Full spec and status: `docs/architecture/chroma-hue-mapping.md`.
- **Next step:** re-analyze the committed tracks so their keys resolve, and run
  the in-browser smoke test (GTX 1070 Ti frame-time check) still outstanding.

---

## Changelog

- 2026-10-06: D33 recorded — verified interpreter selection at every Python entry point. Selection was by path existence only; measured on this machine, `C:\Python314` passes `ruff check` and `pytest --version` yet fails a real pytest run (PermissionError expiring pytest's numbered temp dirs under Python 3.14), and the foreign `space-analyzer-cuda` env passes ruff but has neither fastapi nor pytest_asyncio — both were reported as usable fallbacks. `run-gates.py` now requires a real pytest run of the smallest tmp_path-using test in addition to ruff (probes are timeout-bounded); `shared-utils.ps1` gains `Test-PythonEnv` (import fastapi/uvicorn/watchfiles) and `Resolve-BackendPython` (verified walk of the studio > ComfyUI > venv chain), consumed by `manage-servers.ps1` and `start-studio.ps1`; `check-env-health.ps1` gains a functional import probe; the music-gen launcher probes `import acestep` and its discovery order now matches its README.
- 2026-10-06: Q6 resolved — progress-lease + per-type windows in the queue manager (in-memory `_last_progress_at`, reaper and health require age AND silence, video-family 1800 s vs default 900 s); 12 new lease tests, D31 suite updated to the two-stage contract. Remaining: Q1 and Q4 still open, Q2 in evaluation pending its ComfyUI verification.
- 2026-10-06: LTX-2B-distilled 8GB verdict — viable. `ltxv-2b-0.9.8-distilled-fp8` (already staged on disk with the 2.3 text-projection/AV VAEs) + stock `t5-xxl-fp8` + `LTX23_video_vae` rendered 25f 768×512 in 210 s on the GTX 1070 Ti, no OOM, coherent by the Q3 frame stats (interframe 7.44, edge 0.182) — ~4× faster than Wan 2.2 Q4. Submitted raw via the ComfyUI API (UNETLoader→CLIPLoader(ltxv)→LTXVConditioning→KSampler→VAEDecode); no backend render path exists, so wiring one (`model_tiers.py` + builder) is the follow-up, not done here. **Update 2026-11-06:** the follow-up has since landed — `model_tiers.py` classifies `ltx_2_3`, and `adapters/comfyui.py` dispatches `is_ltx` to `_build_ltx_workflow`/`_build_ltx_i2v_workflow` with `_get_available_ltx_checkpoint` discovery; all weights (distilled fp8 DiT, text projection, video+audio VAEs) are staged on disk. Same-day live verification exposed and fixed a broken graph (LTXVConditioning fed raw strings instead of CONDITIONING, `type:"ltx"`→`"ltxv"`, invalid `"video/mp4"` VHS format, unwired I2V image latent); `adapter.generate()` then produced `output/video/NativeMediaAI_LTX_00005.mp4` end-to-end in ~130 s. Mochi/H3/CogVideoX/DreamX/MAGI-2: no weights on disk, untested. ComfyUI 0.37.0 carries 33 native LTX nodes and meets the H3 0.30+ floor, so H3 is blocked only on a quantized checkpoint. (2026-10-08 note: current ComfyUI is 0.39.1; the 0.37.0 anchor is the version measured that day, not a pin — the H3 floor claim still holds, and 0.39.0 adds lower-peak-VRAM H3 embedding handling plus a light H3 VAE, which only helps the blocked-on-checkpoint case.)
- 2026-10-06: Q3 resolved — Wan red-pattern rerun through the production adapter path (Q4 GGUF + fp16 UMT5 + wan2.2 VAE, 12 steps/seed 7) produced a coherent 25-frame render; measured against the 9/20 artifact (interframe diff 26.06 → 3.90, blue channel uncrushed). Exact old trigger unrecoverable, both prime suspects closed by construction.
- 2026-10-06: Q2 moved Open → In evaluation — option (a) implemented and committed (`7b29d72`: `visual_fallback.py`, degraded queueing, mid-flight AI→FFmpeg degradation, `on_source_failure`); the plan's ComfyUI verification is unrun so it is not Resolved. Same pass closed two stale research markers in `app-research-gaps-2026.md`: §13 agent tool contracts (input side now enforced by `mcp_validator.py` + `POST /api/mcp/validate-tool`, all four bridges dispatch effective args; output-side schemas remain open) and §15 (Q2 plan implemented). Still genuinely open and highest-value: Q3 red-pattern root cause, the 8GB video-model sweep (LTX/Mochi/H3-quantized/DreamX/MAGI-2), Q6 lease design, and the §17/§20–22 creative-direction cluster (onboarding, VJ craft, shot language, color scripting) that would give the D23 motion vocabulary something to be driven by.
- 2026-10-02: D28 recorded — the studio is the post-production for Suno v6-mini drafts. Pipeline is mini drafts in, social-ready video out; the studio owns the audio post chain (mix polish, consistency/arrangement repair, mastering) and the visual edit, with no DAW or video editor in between. Renumbered to D28 on merge: local work had already claimed D23–D27.
  AGENTS.md bootstrap updated to D1–D28.
- 2026-10-02: model reliability tracker scaffolded under `tools/model-reliability/` — advertised-free snapshots from the OpenRouter public API and the Kilo gateway public endpoint (21 and 18 models respectively on first pull; no keys, no probing), a manual `observed.jsonl` session log seeded from owner experience, and `score.py` ranking models by recency-weighted observed reliability over advertised listings. Rationale: provider sites advertise listings, not working models — the score keeps the discovery layer (websites) separate from ground truth (real sessions). Never add synthetic probes; providers answer with account-level lockouts.
- 2026-10-02: D21 recorded — agent handoff portability across model providers. The repo is provider-agnostic by design (behavioral instructions, file-based handoff state, commits-as-guidance, checker scripts as the enforcement contract), and `docs/architecture/provider-notes.md` now collects per-provider behavior notes so a model switch doesn't require rediscovery. AGENTS.md bootstrap updated to D1–D21 / Q1–Q5.
- 2026-10-02: fixed a duplicate D18 numbering — the database-pooling entry had been labeled D18 after the visualization audit already took it. Database pooling is now D19, nesting depth D20, handoff portability D21. No content changed, only numbers.
- 2026-10-01: Q5 resolved — the shader visualizer derives its palette from the detected musical key (Tier 1 of `docs/architecture/chroma-hue-mapping.md`). Pitch class maps to hue along the circle of fifths so harmonically adjacent keys grade-shift smoothly, mode maps to saturation, and key confidence decides between a direct hue, a blend toward the runner-up, or a neutral fallback below r=0.4 that never produces a black frame. Classical DSP only, so it doubles as the deterministic fallback layer (Q2). Implementing it exposed that the repo has **two** Krumhansl key analyzers with divergent output schemas — `audio_agent_profile.py` emitted a clamped `key_confidence` and no runner-up — so the spec's assumed fields were absent from every committed analysis file; both analyzers and the analysis endpoint now emit the same key fields. Two wiring details the spec's sketch missed: the rAF loop replaces `uniformsRef.current` wholesale each frame (so static key values need a separate ref), and only the `spectralReactor` preset consumes the uniforms, with confidence as the blend weight. Tier 2 (per-frame chroma) is deferred; it needs `chroma_frames` in the analyzer output.
- 2026-10-01: D14 recorded — the visualizer frontend is decomposed into focused modules rather than held in two monolithic components. `Visualizer.tsx` (2,318 lines) and `Canvas2DVisualizer.tsx` (1,560) are now orchestration over `visualizerHelpers.ts`, `canvas2dHelpers.ts`, `components/RenderStats.tsx`, `useVisualizerRecording.ts`, and `useAudioGraph.ts`. The split was mechanical (verbatim line ranges, verified by a normalized code-line diff against `HEAD`); the one behavioural change was consolidating the Web Audio graph, which had been copy-pasted three times and had already drifted. Recording and AudioContext teardown are now owned by their hooks rather than a shared unmount effect. Within the visualizer, `useAudioGraph.ensureAudioContext()` is the only `AudioContext` creation site (D4); app-wide, `BeatTimeline.tsx` and the `StemMixer` fallback still construct their own, and consolidating those is open.

---

- 2026-10-01: D15 recorded — `app/api/audio.py` split from 2,746 lines into four peer modules under the same `/api/audio` prefix: `audio.py` (1,106; upload, analysis endpoints, in-memory cache, JSON index), `audio_stems.py` (540; separation), `audio_edit.py` (504; extract/rename/trim/file serving), `audio_analysis.py` (707; result builder, curve maths, visualization suggestions, section labelling — no routes). All three routers are registered in `main.py`; the route surface is unchanged at 32 paths (verified before and after by `tools/snapshot-audio-routes.py`). Shared constants are mirrored per module rather than centralised, because cross-imports between API modules risk a cycle and the overlap is three path constants. `find_stem_dir` moved from the API layer into `services/source_separation.py`, which owns `SEPARATION_DIR`, ending a `services/` → `app/api` import (verified repo-wide as zero remaining). Two lessons are recorded in D15 because both cost a live 500 during the work: the route snapshot cannot detect a missing import (OpenAPI is decorator-generated and never runs a handler body; `py_compile` and plain imports resolve no free variables), and grep is unreliable for extracting dependencies — it reported docstring mentions as call sites and hid that `audio_stems.py` used none of the shared helpers it appeared to. Dependencies were enumerated with an AST free-variable pass instead.
- 2026-10-02: D16 recorded — every audio selector now reads one shared store. `state/audioNaming.ts` holds the naming and dedup rules as pure functions and `state/audioLibraryStore.ts` (Zustand) holds the list, with a module-scope in-flight promise so concurrent mounters share one request; `useAudioLibrary()` wraps it with a mount-time load. Motivated by measurement, not taste: six pages each fetched `/api/audio/files` independently, and two different hash-stripping regexes were in circulation — `/^([0-9a-f]{8}_)+/` versus `/^[0-9a-f]{8}_[0-9a-f]{8}_/`. The latter requires _two_ prefixes and therefore stripped nothing from single-prefix names, so 12 of 58 library rows showed a raw hash in one selector and a clean name in another. Verified live in a browser after the change: 1 network request per page instead of six, and zero dropdowns showing a raw hash or a duplicate name. A second bug surfaced during that check — four library files are byte-identical and named with a bare uuid (`ec2c1675….wav`), so they now render as `Unnamed track ec2c16`; collapsing them requires content hashing, which is a data decision, not a rendering one.
- 2026-10-02: D17 recorded — `storage/studio.db` was 549 MB for a studio whose content is ~50 audio files. `gpu_telemetry` held 125,889 rows, each storing a full JSON process list (~3.5 KB; 392.8 MB of JSON total), sampled every 30 s. Two silent defects let it grow unbounded. First, the prune guard was `int(event_loop.time()) % 1000 < 10` — unrelated to age, firing on ~1.7% of cycles (measured). Second, and worse, `cleanup_old_gpu_telemetry` called `VACUUM` inside the `get_db()` transaction, where SQLite raises "cannot VACUUM from within a transaction"; the exception aborted the cleanup, so freed pages stayed on the freelist and the file never shrank — which is why `PRAGMA freelist_count` showed only 1.2 MB reclaimable against 548 MB of "live" rows that were mostly deletable. Retention is now two pure helpers (`next_prune_time`, `prunes_due`) over monotonic time, so it is testable without an event loop; the delete commits first and `VACUUM` runs on its own connection. Result: 549.3 MB → 50.8 MB, with `integrity_check ok` and the GPU history endpoint still serving its 24 h window. The transferable lesson is recorded in D17: code that must reclaim space has to be proven by asserting the file shrank, not by asserting a delete count — the same shape as the audio.py missing-import bug in D15.
- 2026-10-02: D18 recorded — visualization audit completed against 2026 research documentation. Implementations across Canvas2D, WebGL/WebGPU, 3D (R3F), and Audio-reactive subsystems already match the 2026 best practices (rounded bars, reflections, peak indicators, integer coordinates, DPR capping, spring smoothing, drum-type shockwaves, adaptive DPR via PerformanceMonitor, disposal cleanup, delta-based motion, stem energy curves, beat detection). Added perceptual frequency scales (Bark, Mel, ERB) to `canvas2dHelpers.ts` with `perceptualScale` prop support in `Canvas2DVisualizer.tsx`. Advanced/high-risk features (compute shaders with `StorageBufferAttribute`, predictive beat hooks, complex genre-aware presets) remain explicitly deferred. No further code changes required.
- 2026-09-22: Log created from repo archaeology (README, AGENTS.md,
  `services/video/__init__.py`, recent CHANGELOG entries). Q1–Q4 opened.

- 2026-09-24: Go sidecars upgraded from the benefits deep-dive: Go Media now uses `exec.CommandContext`, per-job cancellation via `DELETE /jobs/:id`, graceful server shutdown, bounded FFmpeg concurrency, and native contract tests. Release builds use `-ldflags="-s -w"`.
- 2026-09-24: Go Worker now persists the in-memory job registry to an atomic `.go-worker-jobs.json` snapshot under `output/`, reloads it at startup, and has native persistence/path-safety tests.
- 2026-09-24: Frontend upgrade research implemented: replaced deprecated `mp4-muxer` with Mediabunny, updated WaveSurfer to 7.12.12, removed Tailwind-era Autoprefixer, added frontend Prettier, and verified Playwright 1.63.0 as the latest registry release. TypeScript 7 remains deferred because `@typescript/native` is unavailable in the configured registry.\n
- 2026-09-24: Storyboard-to-HyperFrames compiler implemented: validated `scenes`/`beats` contracts emit portable HTML compositions and manifests via `POST /api/hyperframes/compile-storyboard`; bespoke art-directed compositions remain supported as project-specific overrides.
- 2026-09-24: Frontend API contract hardening: repository-wide audit verified job, log, output, track, settings, media, audio, video, native, GPU, diagnostics, and HyperFrames methods; ComfyUI start/stop/restart now use POST; state-changing UI paths check `Response.ok`; output, track, and preset requests use the shared timeout helper.
- 2026-09-26: Vite upgraded to 8.3.1; verified build, type-check, and browser proxy. Visualizer audio worker now activates only during real playback and falls back cleanly on worker failure. Root `pnpm type-check` is the canonical TypeScript command; bare root `npx tsc` is intentionally unsupported because the root has no tsconfig.

- 2026-09-24: Ollama model routing optimized for the installed GTX 1070 Ti catalog: Gemma4 E2B is the default chat/vision model, Qwen3-VL 2B is the fast fallback, MiniCPM-V 8B remains OCR-focused, context is capped at 8192, and model VRAM metadata uses Ollama's actual byte sizes.
- 2026-09-24: Music prompt generator wired into the music-video wizard as a modal overlay in the Configure step, pre-filled from audio analysis (tempo, filename). Reused the existing standalone `MusicPromptGenerator` page component with new optional `initialTheme`/`initialTempo`/`onClose` props instead of duplicating the form.
- 2026-09-28: Mock/placeholder remediation: `ImageGenerationHandler` and `StoryboardGeneratorHandler` defaulted to real adapters instead of `mock_mode=True`. Dead `_create_placeholder_output` removed from `music_video_handler.py`. Tests explicitly opt into mock mode; `MOCK_GENERATION` env var and service-unavailability auto-mock remain intact.
- 2026-09-28: Queue hardening: `priority` column added to jobs (schema v17) with index on `(status, priority DESC, created_at ASC)`. Processor now enforces a per-handler timeout, polls for mid-flight cancellation, and reduces wakeup latency from 5s to 1s. Auto-cleanup expanded to dead-letter jobs and batch-deletes outside the in-memory lock to reduce contention.
- 2026-09-29: Competitive landscape research updated (VidMuse, MiniMax H3, LTX 2.5, DreamX-Creator, MAGI-2, MelodicPal.ai) in `docs/knowledge-library/research/ai-music-video-platforms-2026.md`. Cost estimation feature implemented: backend `POST /api/video/estimate-cost`, frontend `estimateRenderCost()` service, and wizard `Generate` step UI showing time, VRAM, frames, and cloud cost before generation.
- 2026-09-29: D10 recorded — no GitHub Actions. Knowledge-library validation runs via a local pre-commit hook (`scripts/git-hooks/pre-commit`, installed by `scripts/install-git-hooks.sh`) instead. Do not add CI workflows to this repo.
- 2026-09-29: D11 recorded — the four Git LFS hooks in `.git/hooks` are installed but track nothing (no `filter=lfs`, no pointer files). Left in place; note they block commits/pushes if `git-lfs` is ever missing from PATH. The hook installer now preserves and calls any pre-existing `pre-commit` rather than overwriting it, and is idempotent across re-runs.
- 2026-09-29: D12 recorded — `docs/knowledge/` is application-served content (`docs.py` rglobs all of `docs/`, and the frontend Docs page displays and searches each document's `tags`), not unfinished migration debt. `tools/docs-triage.py` groups the 65 untagged markdown files outside the library by disposition, so the decision is six group rules rather than 65 per-file calls.
- 2026-09-29: D13 recorded — the 146-file `docs/` tree keeps its layout (88 of those files are the knowledge library); `docs/README.md` is the documentation index and `tools/validation/check-docs-map.py` fails the pre-commit hook when it drifts. The map previously listed two directories that do not exist, omitted `plans/`, ignored the library's 9 JSON data files, and was not pointed to from `AGENTS.md`.

### D27 — A 404 from the analysis endpoint is a state, not an error

- **Status:** Decided
- **Context:** Phase 0.2 of `docs/plans/studio-quality-2026-10.md`. The shader
  visualizer was passing `cleanTrackName(currentFilename)` as the API/cache key
  for `useKeyPalette` and `useSpectralTimeline`. A display string is not a lookup
  key: every uploaded file is content-addressed (`a6792f53_<name>.wav`, per the
  CHANGELOG's dedupe work), so the cleaned name 404'd for all of them and the
  spectral timeline and key palette silently never loaded. Verified live before
  the fix: `spectral-timeline` 404 for every hash-prefixed track; after: 200.
- **Decision:** split the concept in two — `trackName` (display, for the label and
  preset selection) and `trackFile` (raw library reference, for API/cache keys).
  The display rules stay in `cleanTrackName` per D16; the bug was using its output
  as an identifier, not the cleaning itself.
- **Consequences:** A display name and a cache key are no longer interchangeable at
  this boundary. Verified by loading four hash-prefixed library tracks in the
  browser: all four now fetch `spectral-timeline` successfully.
- **Also (Phase 0.3):** `classifyAnalysisResponse()` makes a 404 from the analysis
  endpoint a distinct `not-analyzed` outcome rather than an error, so the UI can
  offer "Analyze" instead of reporting a failure. A 403 or 500 remains an error —
  collapsing those into "not analyzed" would let a misconfigured proxy look like an
  ordinary unanalyzed track. One limit is recorded honestly: the browser's own
  `Failed to load resource` console line for a 4xx is emitted by the network stack
  and cannot be suppressed from application code, so the plan's "zero red console
  entries" acceptance for unanalyzed tracks is not achievable as written.

---

### D28 — The studio is the post-production for Suno v6-mini drafts (2026-10-02)

- **Status:** Decided
- **Context:** The owner's music pipeline is Suno v6-mini (free tier) →
  Native Media AI Studio → social post. v6-mini is fast and free but
  draft-grade: arrangement drift on complex prompts, no consistency pass (no
  Max Mode), no persona voices, draft-grade mix, cheesy intros on
  under-directed prompts (observed ~1/4 keeper rate on 2026-10-02). The owner
  uses only v6-mini and will not pay for Pro/Premier — the paid tier is not
  the answer to mini's limits.
- **Decision:** The studio owns everything between the raw mini draft and a
  postable social video: the audio post chain (mix polish,
  consistency/arrangement repair, mastering) **and** the visual edit
  (audio-reactive render, final composite). The owner does no video editing
  and opens no DAW. Mini is the raw-material instrument; the studio is the
  band, the mixer, and the editor.
- **Consequences:** Audio features are built as a post-production chain, not a
  nice-to-have mixer page — mini's weaknesses are the studio's requirements
  list. Prompting guidance for mini stays lean (mini drifts on overstuffed
  prompts; prioritize the most important musical decisions). The Suno v6-mini
  Templates artifact (owner-side) handles getting the best draft out of mini;
  the studio handles everything after.

---

### D29 — Abandoning a ComfyUI prompt must cancel it, and a queued prompt is not a slow prompt (2026-10-02)

- **Status:** Decided
- **Context:** ComfyUI has been unreliable for as long as this project has
  existed. It turned out not to be ComfyUI. Measured from its own `/history` on
  2026-10-02: 93 prompts, min 8.7 s, median 10.8 s, p90 20.2 s, max 163.0 s —
  and **zero** exceeded the client's 300 s timeout, while the backend logged
  `timed out after 300s` repeatedly. At the same moment `/queue` held 1 running
  (a Wan video job) and 23 pending, numbered 94–116 directly after the 93
  completed in history, with the backend holding 0 active jobs and none of those
  prompt ids appearing in any backend log.
- **Decision:** Two rules, both now enforced in the adapter and the upscale
  service.
  1. **Any exit that is not success cancels the prompt.** A waiter that raises on
     timeout and walks away leaves the prompt executing inside ComfyUI, so each
     timeout permanently lengthens the FIFO queue for later jobs — including the
     retry of the job that had just timed out. One failure makes the next slower,
     which makes the next one fail. That is the compounding behaviour that made
     ComfyUI look unreliable for a year.
  2. **A prompt that is still _queued_ is not a _slow_ prompt.** The image waiter
     extends its deadline once (to 1800 s) if the prompt has not started, because
     the elapsed time is then spent behind someone else's multi-minute video job.
     Timing out there would cancel a job that never got a chance to run.
     Cancellation is best-effort: a failure to cancel is logged and never replaces
     the error that explains why the job failed.
- **Wire contract (do not regress):** cancel via `GET /queue` to locate, then
  `POST /queue {"delete": [id]}`. **`DELETE /queue` returns 405 Method Not Allowed**
  on this build; an implementation that used it appeared to work, passed every
  unit test against a mocked session, and was a silent no-op against the real
  service. Only a live call caught it.
- **Consequences:** ComfyUI's queue can no longer be poisoned by our own failures.
  `comfyui_client.cancel_prompt` / `queue_depth` / `interrupt_current` are the
  supported primitives; `interrupt_current` stops whatever is _running_ and is a
  last resort for a wedged worker, never a response to one slow job.
- **Open follow-up:** the 23 queued prompts found during diagnosis were not ours
  and were left running. ~~Anything already orphaned before this change stays
  orphaned; clearing it is a separate, deliberate act.~~ **Resolved
  2026-11-06:** `GET /queue` verified `queue_running`/`queue_pending` both
  empty — the orphans had already drained; nothing to clear.

### D30 — A resource wait must not hold the lock that guards unrelated work (2026-10-02)

- **Status:** Decided
- **Context:** `VRAMManager.begin_3d_generation` awaited `_wait_for_vram()` while
  holding `self._lock`. That wait runs up to `VRAM_WAIT_TIMEOUT` (120 s), and the
  same lock guards the begin/end of every other workload — audio analysis, music
  generation, and each of their completion handlers. So a 3D request running low on
  VRAM blocked all of them for up to two minutes, over a GPU-memory condition
  none of them had any part in. Demonstrated before fixing: with the timeout
  scaled to 2 s, `begin_audio_analysis` — pure bookkeeping — sat blocked for
  1.9 s.
- **Decision:** Resource _waits_ happen outside the lock; the lock protects only
  the short bookkeeping critical sections. A poll loop that merely reads VRAM does
  not need it. Generalised to two further rules:
  - **Check before sleeping, never after.** Both the VRAM wait and the upscale
    poll charged a full poll interval to every outcome, including "already
    finished", and let the timeout overshoot its own budget by up to one interval.
    They now test first and sleep `min(interval, remaining)`, so a poll can never
    sleep past its deadline.
  - **A test must exercise the real method.** The first version of the lock test
    used a local stand-in class with the same shape; it passed against a fix that
    had been reverted, because it never called the code under test. Tests here
    drive the actual `VRAMManager.begin_3d_generation`, and a companion test
    asserts the old shape genuinely blocks, so it cannot pass for the wrong
    reason. A test that cannot fail is worse than no test.
- **Consequences:** A slow or failing VRAM wait degrades only the workload that
  asked for it.

### D31 — The queue reclaims stranded work, but never retries what cannot succeed (2026-10-02)

- **Status:** Decided
- **Context:** `/api/jobs/stats` reported `running: 25` while
  `/api/health/queue` reported `current_job_id: null` and
  `processing_rate_per_min: 0.0` — 25 jobs in `running` with nothing running, all
  `image_generation` at progress 0.0, oldest hours old, and `is_healthy: true`.
  There was no reclamation anywhere in the queue. A job only enters `RUNNING` once
  a processor claims it, so any restart, crash or dev-server reload orphaned
  whatever was in flight, permanently; `HANDLER_TIMEOUT_SECONDS` cannot help
  because it only fires while the process is alive and awaiting that job.
- **Decision:** Reclaim stranded work on both axes, and report honestly.
  - `recover_stale_running_jobs()` requeues ownerless `RUNNING` jobs with retry
    budget left and dead-letters those that exhausted it, reusing the existing
    retry semantics rather than inventing a policy. Called from `reload_from_db`
    and from a 60 s reaper tick, so the queue self-heals after a mid-life crash
    and not only on a clean deploy.
  - **A job with empty `params` is dead-lettered, not requeued.** Every registered
    handler reads its input from `job.params`, so `{}` is not a degraded run, it is
    a run with no prompt, no model and no input file. Retrying cannot succeed, and
    because the reaper runs every 60 s a requeued empty job is revived
    indefinitely. `retry_count` is deliberately _not_ advanced for these: there is
    no attempt to record when the job was never attempted.
  - `quarantine_unrunnable_jobs()` sweeps `QUEUED` as well, because the reaper only
    inspects `RUNNING`.
  - `/api/health/queue` exposes `stranded_running_jobs` and folds it into
    `is_healthy`, so a wedged queue can no longer report itself healthy.
- **Consequences:** Verified live — 25 stranded jobs went to 0, with 23 requeued
  and 2 dead-lettered once retries ran out; the targeted sweep then cleared the
  rest, leaving 0 active. Both dead-letter paths avoid holding `_lock` (asyncio
  locks are not reentrant; `_move_to_dead_letter` acquires it itself) and each has
  a `wait_for` test that fails on a deadlock rather than hanging.
- **Recorded honestly:** the queue still cannot distinguish a _legitimate_ long
  job from a _wedged_ one — see Q6.

### Q6 — Worker lease/heartbeat, so the reaper cannot reclaim valid long work (2026-10-02)

- **Status:** Resolved 2026-10-06 — options (a) then (c) implemented
- **Context:** D31's reaper is age-based: a `RUNNING` job older than 15 minutes
  with no owner is reclaimed. There was no lease, heartbeat, or progress-ownership
  check, so a legitimately long job (a Wan video render) could be reclaimed while
  it was still working. This was visible during the D29 work — two `RUNNING` jobs at
  16–17 minutes triggered `stranded_running_jobs: 2` and turned health red while
  they may have been in flight.
- **Options:** (a) progress-timestamp lease — the handler refreshes a timestamp so
  only a _silent_ job is reclaimed; (b) explicit lease/renew token with expiry;
  (c) raise the threshold per job type (video already gets 900 s+).
- **Recommendation:** (a) then (c). (a) closes the common case cheaply and
  distinguishes "no progress" from "slow progress", which a longer timeout cannot.
- **Implementation (2026-10-06):** (a) as `QueueManager._last_progress_at`, an
  in-memory job_id → last-sign-of-life table refreshed by every successful touch
  of a RUNNING job (claim, progress tick, even a message-only heartbeat) and
  pruned on every exit from RUNNING (complete, cancel, dead-letter, requeue,
  retry, delete, clears). In-memory deliberately: a persisted lease would survive
  the crash it is meant to detect and shelter the dead job past restart recovery,
  so `reload_from_db` clears it and restarts stay purely age-based. The reaper
  and `count_stale_running_jobs` (health) now require BOTH age past
  `max_age_seconds` AND silence past the type's window; jobs that never reported
  fall back to `started_at`, i.e. exactly the old age rule. (c) as
  `_LEASE_WINDOW_BY_TYPE`: video-family types (music_video, preview, narrative,
  scene_render, comfyui_workflow) get 1800 s, default 900 s, all well under the
  3600 s handler abort. Notably the processor comment already said "past this age
  _with no progress_ the claim is presumed gone" — the code just never checked
  progress until now. Verified by `tests/test_queue_lease.py` (12 tests: live
  16-minute render sheltered, silent one reaped, per-type split, health-count
  agreement, lease hygiene) plus the updated D31 suite, whose configurable-age
  test now asserts the two-stage behaviour (fresh → evaluated-but-sheltered)
  rather than age-alone reaping.
- **Related, still open:** 233 of the `image_generation` rows in the jobs table have
  empty `params`, spanning 2026-09-03 onward. `api/integrations_generation.py:574`
  builds `params={"service": ..., **request.to_adapter_params()}` and looks
  correct, so something else is enqueueing without params. Untraced; until it is,
  empty-param jobs will keep appearing and be quarantined by D31.
  **Update 2026-11-06:** all dead rows cleared — a prior quarantine sweep had
  already reduced the count to 32, and `POST /api/jobs/clear-dead` removed the
  rest (verified `dead rows now: 0`; pre-purge backup at
  `storage/studio.db.pre-dlq-purge-*.bak`). The empty-param enqueuer itself is
  still untraced, so new dead rows may accumulate; the queue reaper and
  clear-dead endpoint remain the mitigation.

### D33 — Verified interpreter selection at every Python entry point (2026-10-06)

- **Status:** Decided
- **Context:** Every Python selection site chose an interpreter
  by path existence (`Test-Path` / glob). An env can exist and
  still be broken, and this machine proves it twice: `C:\Python314`
  passes `ruff check` and `pytest --version` yet fails a real
  pytest run — Python 3.14 raises `PermissionError` while expiring
  pytest's numbered temp dirs *after* every test has passed, so a
  green-looking run exits 1 — and the foreign `space-analyzer-cuda`
  env passes ruff but has neither fastapi nor pytest_asyncio.
  `run-gates.py --which-python` therefore reported both as usable
  fallbacks, and the PowerShell launchers would have started the
  backend on a broken env and failed far from the cause.
- **Decision:** Selection is verified, never path-based. A
  candidate must pass probes that exercise the tooling it will
  actually run:
  - `tools/run-gates.py`: a real ruff run **and** a real pytest
    run of the smallest `tmp_path`-using test file (hermetic,
    ~0.3 s of test time; the tmp_path machinery is exactly what
    the 3.14 trap breaks). Subprocess probes are timeout-bounded
    (30 s) so a wedged candidate cannot hang resolution.
  - `scripts\shared-utils.ps1`: `Test-PythonEnv` probes
    `import fastapi, uvicorn, watchfiles` (the backend's runtime
    needs — the server plus the `watchfiles` reload wrapper the
    launchers use), and `Resolve-BackendPython` walks the
    studio > ComfyUI > venv chain returning the first interpreter
    that passes, warning per broken env. If none pass, the first
    *existing* candidate is returned so the service reports its
    own failure rather than a misleading "no Python found".
  - `tools\music-gen\start-service.ps1`: each candidate is
    probed with `import acestep` (what `server.py` imports at
    startup); discovery order now matches the README (ACE-Step
    venv → service venv → `MUSIC_GEN_PYTHON` → conda → system).
- **Consequences:** `manage-servers.ps1` and `start-studio.ps1`
  use `Resolve-BackendPython` (the former only for
  start/restart, so read-only actions skip the ~1 s probe);
  `check-env-health.ps1` gained functional import probes for the
  studio env and the project venv. `start-studio.ps1`'s dead
  `-StudioPython`/`-ComfyPython` params (immediately overwritten
  by `Get-PythonEnvs`) were removed. Cost: interpreter resolution
  in `run-gates.py` is ~5 s in the common case (one cached
  candidate, two probes) — negligible against the ~40 s pytest
  gate it selects for. A broken env is now skipped with a warning
  at every entry point instead of being launched.


### D34 — Remix build/enhance are background jobs (2026-10-06)

- **Status:** Decided
- **Context:** `POST /api/audio/remix/build` and
  `/{name}/enhance` ran the work inline and held the
  request open for its full duration — measured 7–23 s for
  a render and ~60 s for a master. That put a 300–600 s
  fetch timeout on every caller, gave the client nothing
  to poll, and made a wedged render indistinguishable from
  a slow one. Only `/tempo/refresh` had the job pattern.
- **Decision:** Both endpoints now validate synchronously
  (recipe shape, source-stem existence → 404, name
  collision with `overwrite` off → 409, remix/stem
  presence for enhance → 404/409) and then return
  `{job_id, kind, label, state}` immediately, running the
  work in a daemon thread tracked by the new
  `services/remix_jobs.py` registry (mirrors
  `essentia_tempo_store`'s `_Job`: in-memory, lock-guarded,
  `JOB_TIMEOUT_SEC = 900` cap past which a job is *reported*
  failed with `timed_out` set, last 16 jobs retained).
  `GET /api/audio/remix/jobs/{job_id}` returns
  queued/running/done/failed plus the full payload as
  `result` on `done`; `GET /jobs` lists recent jobs. The
  enhance chain is a coroutine, so the job thread runs it
  under `asyncio.run` — it offloads its own DSP with
  `asyncio.to_thread` internally. The job payloads are
  constructed through the existing `RemixBuildResponse` /
  `RemixEnhanceResponse` models (now documenting the job
  `result` shape), so the payload a client reads from a job
  is validated, not assumed. The frontend client keeps
  `buildRemix`/`enhanceRemix` signatures as start+poll
  wrappers (1 s poll, 10–15 s per-request timeouts), so
  `RemixPanel.tsx` is unchanged; raw `startBuildRemix` /
  `startEnhanceRemix` / `getRemixJob` / `listRemixJobs`
  are exported for progress UIs.
- **Consequences:** A build is acknowledged in ~10 ms
  (measured 0.010 s vs 8.2 s inline) and an enhance in
  ~15 ms; both verified live end-to-end including the
  failure paths (unknown job → 404, invalid recipe → 422
  and missing stem → 404 both still synchronous). Jobs are
  ephemeral — a server restart forgets them, which costs a
  re-poll, not data, because results live on disk under
  `output/remixes/`. The route baseline grew 42 → 44
  (`/jobs`, `/jobs/{job_id}`); `tools/snapshot-audio-routes.py`
  baseline regenerated. Same plan item also landed:
  `list_stem_sources` joins cached probe fields
  (bpm/duration_sec/first_audible_sec — a file read, no
  analysis) and `preview_recipe` reports warnings twice,
  the original `list[str]` plus `warnings_detail` as
  `{code, layer_ref, field, measured_rms_db, suggestion}`
  where the suggestion derives from the probe's
  `first_audible_sec` (e.g. "first_audible_sec is 7.06;
  try source_start_bar >= 4"). Covered by
  `tests/test_remix_jobs.py` (7) and four new
  `test_stem_remixer.py` cases; full backend suite
  621 passed, frontend 573 passed.

### D35 — Ollama 0.40.0: adopt the capability surface, not the MLX default (2026-10-06)

- **Status:** Decided
- **Context:** The local server was upgraded to Ollama
  0.40.0 (verified live: `GET /api/version` →
  `{"version": "0.40.0"}`). The headline change — MLX as
  the default engine on Apple Silicon — does **not** apply
  to this repo's platform (Windows 11, GTX 1070 Ti; every
  local model reports `details.runner: "ggml"`). What does
  apply is the new introspection surface: `/api/show`
  advertises per-model `thinking` controls and
  `capabilities` (0.34.3+), `/api/tags` entries carry
  `capabilities` and `details.runner` (0.34.1+/0.40.0),
  structured outputs on thinking models apply in a single
  pass (0.34.4), and `typical_p` is deprecated (0.34.1,
  warning-only since 0.35.0). Decision models arrived via
  `/v1/systemone` in 0.35.0.
- **Decision:** Adopt the introspection surface; ignore the
  engine change.
  - `tools/util/probe-ollama.py` (the repo's characterization
    instrument) now records `capabilities` and
    `details.runner` per model from `/api/tags` and probes
    `/api/show` for the probed model's `thinking` controls
    and capabilities — the authoritative answer to "does
    this model support `think`", replacing response-shape
    inference. Verified live against 0.40.0: e.g.
    `gemma4:e2b-it-qat` → `thinking: {"values": [false,
    true], "default": true}`, `llama3.2:3b` →
    `{"values": [false], "default": false}` (no thinking
    capability at all). Also removed a duplicated
    `is_remote` definition that shadowed the first (identical
    bodies, so no behavior change — dead code only).
  - `config/settings.json` `_ollama_notes.api_version`
    0.33+ → 0.40.0 with the new features;
    `config/hardware-profile.json` `_ollama_0.33_notes` →
    `_ollama_0.40_notes`. Both keys are documentation-only
    (no code reads them — verified by grep).
  - Docs updated: the thinking/structured-outputs
    knowledge-library article (version header 0.35.0 →
    0.40.0 plus a measured 2026-10-06 section), a new
    Ollama section in `docs/architecture/provider-notes.md`,
    and this entry.
  - **No adapter change.** The backend already sends
    `think: False` on every structured-output path
    (`api/audio_analysis.py`, `api/integrations_generation.py`,
    `services/music_prompt_generator.py`,
    `services/hardware_benchmark.py`) and `think` is
    optional elsewhere; sending `think` to a model without
    the capability is tolerated, and the measured ~65x win
    (gemma4, 39.5 s → 0.6 s) is on a model that has it.
    `typical_p` is never sent (grep-verified). Surfacing
    `capabilities` in `GET /api/integrations/ollama/models`
    is a possible follow-up, deliberately not done here.
- **Consequences:** The probe output is the record of what
  0.40.0 actually serves; re-run it after any future Ollama
  upgrade. The MLX default is irrelevant on this build, so
  no model re-pulls are needed — existing GGUF quants keep
  running on llama.cpp. A future agent tempted to "use MLX"
  should check `details.runner` first: on this machine it is

### D36 — Ollama 0.40.1: Windows-only serving fixes, no surface change (2026-10-08)

- **Status:** Decided
- **Context:** Ollama 0.40.1 shipped 2026-10-07, the day after D35
  recorded 0.40.0. The local server and CLI are already on it
  (verified live: `ollama --version` and `GET /api/version` both
  report `0.40.1`). The changelog is serving fixes, not API:
  `llama: fix clef head reads past 2GiB on windows`, `manifest:
  avoid symlinks on Windows`, `server: proxy cloud usage and
  balance APIs`, `cmd: remove account step from CLI onboarding`.
  The two Windows fixes are the ones that matter to this repo
  (Windows 11 studio): the clef fix touches >2 GiB weight reads
  and the manifest fix removes symlink reliance on NTFS — both
  are failure modes this platform can actually hit.
- **Decision:** Adopt by upgrade only; no code or doc-surface change.
  The 0.40.1 delta adds no new introspection fields, deprecates
  nothing, and changes no endpoint this repo calls, so the D35
  characterization (capabilities/runner surface, `think: False`
  guidance, `typical_p` never sent) stands unmodified. Docs that
  anchored on "0.40.0" are updated to "0.40.1" as a version fact,
  not a behaviour change.
- **Consequences:** Re-run `tools/util/probe-ollama.py` output remains
  the record of what the server serves; the D35 instruction to
  re-probe after any upgrade is satisfied by the 0.40.1 live
  verification above. No model re-pulls needed (same GGUF quants
  on llama.cpp, `details.runner` still `ggml`).

### D37 — Vision routing: gemma4 primary, qwen3-vl family pruned (2026-10-10)

- **Status:** Decided
- **Context:** Every vision analysis mode hung 120 s+ because
  `qwen3-vl:2b` degenerates: at `num_predict: 4096` it burns
  69.7 s, returns `done_reason: length` with **0 chars of
  `content`** and a 11775-char `thinking` trace (Ollama
  [#17978](https://github.com/ollama/ollama/issues/17978)).
  `gemma4:e2b-it-qat` on the same request: 21.6 s,
  `done_reason: stop`, 1062 chars of real content — faster
  *and* reliable. `think: false`/`"none"`/`"minimal"` do not
  disable qwen3-vl thinking, and the issue's official
  stream-abort-and-resume workaround was tested and does not
  converge on structured prompts. Separately, seven models
  (the qwen3-vl family, `gemma4-vision-optimized`,
  `ornith-1.5:9b`, `deepseek-r1:7b`,
  `openbmb/minicpm-v4.6:q4_K_M`) held 25.81 GB and were
  unused or duplicate-capability.
- **Decision:** `gemma4:e2b-it-qat` is the vision primary for
  **every** analysis mode in `tools/vision/analyze.mjs`
  (`MODE_MODEL`); qwen3-vl is reachable only via explicit
  `--model`. A degenerate attempt (empty `content`, answer
  recovered from `thinking` — `lastFromThinking`) skips the
  same-model 4096 retry and falls straight to the fallback
  model (`emptyDegenerate` guard). The seven models were
  deleted via `ollama rm`, and every default that pointed at
  a deleted model was swept (13 edits, 11 files:
  `vision-common.mjs`, `vision-mcp.mjs`, `ollama-tools-mcp.mjs`,
  `config.py`, `vision.py`, `integrations_config.py`,
  `vision_analyze.py`, `analyze-visualizer-frames.mjs`,
  `AIVisualizerPrompt.tsx`, `Settings.tsx`,
  `MusicPromptGenerator.tsx`).
- **Consequences:** `minicpm-v:8b` is the only other surviving
  vision model and remains the OCR fallback
  (`vision.py` `FALLBACK_MODEL`). Evidence, measurements, and
  the pruning record live in
  `docs/knowledge-library/ai/vision-model-reliability-2026.md`;
  `ollama-utilization-2026.md` inventory and routing tables
  were corrected in place. A future agent tempted to re-pull
  qwen3-vl should read that article first: the family's
  thinking loop is a client-visible defect, not a prompt
  problem. Resident vision model detection (`residentVisionModels()`
  in `tools/vision/vision-common.mjs`) now correctly reads Ollama's
  top-level `capabilities` field from `GET /api/tags` (the documented API
  shape, stable 0.34.x → 0.40.x+) instead of `details.families`, which only
  carries family names like `["gemma4"]`; `/api/ps` returns an empty `models`
  array on v0.40.5+ so it is not used here.

### D38 — 3D visualizations share one 2026-grade motion vocabulary (2026-10-11)

- **Status:** Decided
- **Context:** The 8 FX shader presets got beat-quantized
  snaps, attack/release smoothing, energy-driven palettes
  and highlight rolloff, but the 15 Three.js styles
  (`viz-styles/`) still moved by continuous oscillation with
  release-only pulses (instant attack, fixed decay), fixed
  hue ranges, and linear emissive gains that clip to white
  under bloom. A vision audit of all 15 styles (captured
  mid-track, analyzed with gemma4) flagged static-looking
  frames (storm, vinyl, aurora, three-particles), clutter
  (geometric, neural, cosmic, inferno), and flat palettes.
  Web research on 2026 Three.js audio-viz practice
  (three.js forum showcases, `7g3n/phase-viz`,
  `KaranChandekar/music-visualizer`, `carthworks/audio-visualizer`)
  converged on the same four primitives the shader work
  adopted, plus frequency-range color mapping and an idle
  path so a silent scene never looks dead.
- **Decision:** A new pure module
  `viz-styles/vizMotion.ts` owns the shared primitives —
  `attackRelease` (frame-rate-independent envelope),
  `beatSnap` (quantizes the continuous `beatPhase` into a
  grid-locked spike), `energyHue` (cool blue 0.58 at rest →
  warm orange-red 0.03 at full energy, quadratic so quiet
  passages stay cool), and `rolloff` (`1 - exp(-x·k)` so
  loud frames keep detail instead of clipping white). Every
  style imports from it; none re-derives its own. Applied
  across all 15 styles: beat-quantized snaps on cores,
  rings, bars, bolts, embers and the blob field;
  attack/release envelopes replacing the fixed decay
  multipliers; energy-driven hues on the geometric core,
  neural nodes, cosmic funnel, fractal rings, pulse rings,
  storm bolts, vinyl disc, aurora/ocean curtains and the
  three-particles core; highlight rolloff on every emissive
  intensity; declutter where the audit flagged it (geometric
  1500→1000 outer + 600→420 orbital, neural 48→36 nodes +
  link range 2.8→2.3, cosmic 3000→2000 / 3500→2400,
  inferno 2000→1400, storm 6→10 bolts for density); a
  secondary lagging ribbon behind the aurora for depth; a
  beat-pulsing central sphere in three-particles; and
  frequency-range color mapping on the synthwave spectrum
  bars (bass→warm red, mid→green, treble→blue).
- **Consequences:** The 3D styles and the FX presets now
  read as one studio — a beat lands the same way in both.
  The energy palette is deliberately quiet-section-cool: a
  frame captured mid-verse reads blue by design, and warms
  only into the loud sections, so a single cool screenshot
  is not a defect. `vizMotion.ts` is pure and unit-testable;
  the per-style wiring is verified by re-capturing all 15
  styles and vision-checking the six weakest (geometric,
  neural, storm, vinyl, aurora, three-particles) — structure
  and depth improved, storm/aurora now read dynamic, neural
  and vinyl decluttered. Gates: type, lint, unit all pass.

### D39 — Stale path references fail a gate (2026-10-13)

- **Status:** Decided
- **Context:** A directory reorganisation left 12 documentation
  references pointing at files that had moved: `api.ts` (now
  `packages/video-editor/src/services/api.ts`), `StemMixer.tsx`
  (now under `features/visualizer/components/`), two storyboard
  docs and the visual-storytelling playbook (now under
  `docs/visual-storytelling/`), and `compose_mv.py` (now under
  `tools/demos/`). Every one sent an agent to a missing file.
  Web research (deadcode-py's confidence tiers, hyperhawk's
  broken-link checking, codebase-cartographer's MAP.md)
  converged on: verify references against the tree, and report
  only what the tree can decide.
- **Decision:** New checker `tools/validation/check-path-references.py`
  scans tracked text files for repo-relative path references
  (`packages/…`, `tools/…`, `docs/…`, `scripts/…`, `shared/…`,
  `config/…`, `unity-project-mcp/…`, `unity-visualizer/…`,
  `suno-templates/…`) and fails when a reference's target is
  gone while a tracked file with the same basename (or last two
  segments) exists — the moved-file signature. Findings carry a
  "did you mean" line naming the tracked file. A name that
  exists nowhere is undecidable (generated, external, planned)
  and is not reported. Excluded by design: MCP method names
  (`tools/call`/`tools/list`), extension-less imports (resolved
  by suffix), template placeholders, `output/` write targets,
  quoted multi-segment `PROJECT_ROOT / "…" / "…"` and
  `os.path.join(…)` joins, prose absorbed by the space-tolerant
  match, `CHANGELOG.md` (historical record) and the D12
  `docs/notes/` + `docs/scratch/` sets. Wired into
  `tools/check-all.py` (8 checks) and covered by mutation tests
  in `tools/tests/test_doc_checkers.py` (two positive cases —
  moved file, stale `api.ts` — plus negatives: existing paths
  with trailing prose, a resolvable `shared/types` import, MCP
  method names).
- **Consequences:** The 12 stale references are fixed in place
  (10 docs + 1 demo docstring; `video-generation.md`'s Related
  Files now names the style picker and progress banner as
  inlined in `VideoGenerationPage.tsx` instead of the component
  files that no longer exist). Doc drift that sends agents to
  missing files is now a pre-commit failure, not a discovery.
  The checker scans ~1230 tracked files and ~1470 references in
  about a second.


### D40 — `motion/` is live; the "dead code" removal is struck (2026-10-13)

- **Status:** Decided (corrects a stale claim; forwards the
  convergence question to the owner)
- **Context:** D23 (2026-10-02, extended 2026-10-06) recorded the
  `motion/` modules as "not yet wired into a viz style", and a
  2026-10-12 plan note escalated that to "zero consumers -> remove".
  Both were stale by the time they were acted on: `1bf5ca7` and
  `5d6ac8b` wired them in, and plan 2.8 (commit `44b91e3`)
  extended the same driver. Measured against the tree, not
  remembered: `ShaderVisualizer.tsx` imports
  `./motion/useMotionDriver` and consumes `buildShaderMotionInput`,
  `createMotionHistory`, `resolveMotion` and `MotionHistory`;
  `shaderMotionWiring.test.ts` pins that wiring, and the 2.8
  beat-anticipation work drives the driver's lookahead. The modules
  are one of two live motion systems -- the other being
  `viz-styles/vizMotion.ts` (D38), which the Three.js styles
  import.
- **Decision:** The removal is struck and the modules stay. Two
  motion systems coexist: `motion/` for the FX shader presets
  (richer -- springs, ten named moves, impulse trigger, frame
  driver, beat grid) and `vizMotion.ts` for the Three.js styles
  (four primitives). Whether they converge is an owner call,
  recorded as an open question in
  `docs/plans/next-actions-2026-10.md` section 3 item 4 -- it is a
  design decision with a real cost either way, not a cleanup.
- **Consequences:** Any agent reading D23's 2026-10-02/06 note
  without re-measuring would delete live code; the same trap the
  plan's Step 0 "trust but verify" clause exists for. The
  coexistence is intentional for now: the vocabularies serve
  different render paths at different fidelity, and forcing
  convergence mid-plan would stall both lanes.
  `ShaderVisualizer.tsx` is the load-bearing consumer -- treat it
  as the test of any future removal, and re-measure consumers
  (grep + tests) before re-opening the question.

- **Amendment (2026-10-21) -- convergence answered: layer, don't
  merge.** The owner call forwarded above is decided. Measured for
  the decision (tree at `f25fa60`): `motion/`'s only consumer is
  `ShaderVisualizer.tsx`, which reads one of the driver's eleven
  channels (`cameraOffset.x` -> `u_camera_offset`); `vizMotion.ts`
  serves 12 of 13 Three.js styles and shares no code and no consumer
  with `motion/`; F1-F5's `cameraTransitions.ts` is a third path
  touching neither. Full convergence was rejected both ways on cost
  (onto `motion/`: 12 per-style re-tunes and real regression risk;
  onto `vizMotion`: the ten named moves do not reduce to its
  primitives without re-derivation) for zero current payoff.
  **Decision: both APIs stay; where the concepts coincide,
  `motion/` delegates to vizMotion's primitives** -- `attackRelease`
  (envelope smoothing), `beatSnap` (beat-grid quantization),
  `gammaDrive` (the gamma=2.2 convention). The scoped build task is
  the D40 item in Step 3 of `docs/plans/next-actions-2026-10.md`.
  Revisit convergence only if a second consumer of the motion
  driver appears; the ten unconsumed channels are roadmap-or-
  nothing until then, and this amendment is not a removal case
  for them.


### D41 — The audible remix preview mixes server-side, from the build's own core (2026-10-13)

- **Status:** Decided (A3 of the remix/mashup plan)
- **Context:** The plan offered two ways to let a user hear an arrangement
  before paying for a build: a `POST /api/audio/remix/preview-audio` that
  renders an excerpt, or a client-side WebAudio mix of the already-addressable
  stem files. A browser-side mix looks free (no backend render, instant
  scrub) but needs its own copy of the tempo alignment, key shift, tone
  shaping (`lowpass_hz`/`brightness_db`, B4), crossfades and per-layer gains --
  the exact maths the preview exists to represent.
- **Decision:** The preview is a server render through the same mix core as
  `/build`: `stem_remixer._mix_recipe` now serves both, the preview truncating
  the recipe *before* mixing. Truncation keeps whole slots up to ~30 s and
  trims only the slot that crosses the cap, clamping its crossfade with it so
  `plan_timeline` cannot reject the result. The output is one stereo,
  peak-normalised mixdown cached by recipe hash under
  `output/remixes/.previews/` (12 newest, plus a `.json` sidecar carrying the
  mix warnings -- the written file is normalised, so a cache hit could not
  otherwise report the same facts).
- **Consequences:** One implementation of the mix maths to keep in sync, and
  the preview cannot misrepresent what the build will sound like. The cost is
  a render (measured 10.57 s for a 4-bar single-stem recipe; a cached replay
  is 0.017 s), and the preview cache is a second thing to prune. It also means
  `/build` and the preview share a fate: when the shared core was introduced
  it returned `{k: int(v) for k, v in plan.items()}`, and `plan_timeline`'s
  `seg_ns`/`xf_ns` are lists, so both endpoints 500'd until the cast was made
  per-element. The regression test is
  `tests/test_stem_remixer.py::test_mix_recipe_plan_values_are_plain_ints`,
  mutation-checked against the old line. Two new routes
  (`preview-audio`, `preview-file/{key}`) are in the route baseline alongside
  B2's `/from-prompt`, which was never added to it.
### D43 — Ollama 0.40.5: catalog-drift pass, no API change (2026-10-17)

- **Status:** Decided
- **Context:** The local server is on Ollama
  0.40.5 (verified live: `GET /api/version` →
  `{"version": "0.40.5"}`, 11 models in `/api/tags`).
  The 0.40.5 changelog is Windows serving fixes only — NVIDIA Nemotron
  3.5 support, cloud decision models, clearer cloud error messages, an
  OpenAI-compatible Responses tool-call fix, updated llama.cpp/MLX. **None
  of it changes an endpoint this repo calls or a field it reads**, so D35's
  capability surface and D36's "no surface change" both stand. What was
  actually stale was not the Ollama integration but the *record of what is
  installed*: every inventory in the repo still described the pre-2026-10-10
  10-model catalog.
- **Decision:** Treat 0.40.5 as a doc-measurement pass, not a code change.
  Re-probe live and correct the record; touch no adapter, route, or option.
- **Findings (all measured, not read):**
  - `GET /api/tags` returns 7 local + 3 cloud models. New since the last
    inventory: `glm-4.7-flash:latest` (18.14 GB, `completion,tools,thinking`,
    runner `ggml`). Cloud entries are `glm-5.3:cloud`,
    `deepseek-v4-flash:cloud`, `deepseek-v4.1-flash:cloud` — all return
    HTTP 402 without a paid key.
  - Cold-chat latencies ("Reply exactly: OK", `think=false`,
    `num_predict=16`): `llama3.2:3b` 0.2 s (resident) → `gemma4:e2b-it-qat`
    16.2 s → `qwen3.5:4b` 22.6 s → `minicpm-v:8b` 91.3 s → `qwen3.5:9b`
    97.2 s → `glm-4.7-flash:latest` 173.6 s.
  - `qwen3.5:9b` and `minicpm-v:8b` both answer cleanly. The
    `api/integrations_config.py` verification table still marked them
    broken on the strength of a 180 s / 254 s timeout — that timeout was
    raised to 300 s on 2026-10-11, and neither model hits it. The claim
    was wrong; corrected.
  - `output/ollama-benchmarks.json` still scores five deleted models
    (`qwen3-vl:2b`, `qwen3-vl:4b`, `qwen3-vl-optimized:latest`,
    `ornith-1.5:9b`, `deepseek-r1:7b`). The cache keys by model name, so
    it keeps "benchmarking" models nothing has; flagged as drift rather
    than silently fixed, since re-running is a real cost.
- **Consequences:** Corrected in place: `config/settings.json`
  (`_ollama_notes.recommended_models` + new `live_catalog_2026_10_17`),
  `config/hardware-profile.json` (`_ollama_0.40_notes.live_catalog_2026_10_17`),
  `docs/knowledge-library/ai/ollama-utilization-2026.md` §2.1 registry + §3.2
  routing + measured latencies, `docs/knowledge-library/platform/integration-ollama.md`
  model profile + routing policy, `docs/knowledge-library/research/ollama-benchmarks.md`
  drift note, `docs/knowledge-library/ai/ollama-thinking-structured-outputs.md`
  per-model cost table, `docs/architecture/provider-notes.md` Ollama section,
  `packages/backend/app/api/integrations_config.py` `VERIFIED_WORKING_MODELS` +
  `BROKEN_MODELS`, and this entry. The `is_model_verified` partial-match
  branch still carries the historical `llamacpp:94c2d4e5` row — kept because
  removing it would be a behavior change for a key no current model hits,
  and it is now documented as historical.
  No adapter, route, or option changed. `tools/util/probe-ollama.py` output is the
  authoritative record; re-run it after any future Ollama upgrade.

### D42 — Local lip-sync via MuseTalk; no lip-sync APIs, ever (2026-10-16)

- **Status:** Decided
- **Context:** A lip-sync research pass (Oct 2026) compared one-off services
  (Hedra Character-3, Sync Labs, Runway) against local models (MuseTalk,
  LatentSync, Wav2Lip, Hallo3/Sonic/Loopy) for a 4-minute music video. The
  owner's hard boundary rules out every API option: no third-party
  runtime/generation calls in the app, full stop. Wav2Lip's research-only
  license rules it out for a commercial codebase; LatentSync 1.5 is borderline
  on the 8 GB card (WDDM overhead) and ~20x slower than realtime; Hallo3/Sonic/
  Loopy do not fit 8 GB at all. The knowledge library already scopes the
  feature: "lip-sync only where it matters — close-ups/chorus, not
  wides/action/profile".
- **Decision:** MuseTalk v1.5 (MIT) is the lip-sync backend, local-only.
  `services/lipsync/musetalk_adapter.py` wraps it with: lazy invocation
  through a command template in `config/lipsync.json` (the exact flags must be
  confirmed against the installed MuseTalk version — CLI drift between
  releases is the known risk, so the template is data, not code); audio
  normalized to 16 kHz mono WAV via ffmpeg; weights in gitignored
  `models/musetalk/` (never committed); fail-open `check_installation()` so a
  missing install names the missing step instead of crashing. VRAM: new
  `GPUWorkload.LIPSYNC`, `MIN_VRAM_FOR_LIPSYNC = 4096`, and
  `begin/end_lipsync_generation` mirroring the music-gen handshake (D7).
  Queue: new `JobType.LIPSYNC` with `LipSyncHandler` (D8), `POST
  /api/video/lipsync` preflights the install and enqueues, status via the
  existing `GET /api/jobs/{job_id}`. The music-video wizard gains an opt-in
  "Lip-sync chorus close-ups" checkbox (Configure step); when set, rendered
  chorus sections get a best-effort lip-sync pass and the original clip is
  kept if it fails.
- **Consequences:** For songs, feed the isolated vocals stem
  (`POST /api/audio/separate`) — the full mix syncs markedly worse, and the
  endpoint docs say so. Singing remains harder than speech (sustained vowels,
  vibrato); expect close-up/medium shots, not extreme close-ups (256px face
  crop). The Windows-GPU verification (weights install, template flags, timed
  run on the GTX 1070 Ti) is an open gate for the local agent — the adapter,
  handler, routes and VRAM handshake are unit-tested here, the model call is
  not. If MuseTalk's flags change under a future version, only
  `config/lipsync.json` changes.
- **Batch extension (2026-10-16):** `POST /api/video/lipsync-batch` splits
  long audio into `chunk_seconds` pieces (default 20s, mirroring the
  FreeLipSync-style workflow), queues one LIPSYNC job per chunk (flat VRAM
  per chunk), and `POST /api/video/lipsync-batch/{id}/stitch`
  concatenates the results with the ffmpeg concat demuxer once every chunk
  is complete (409 while any chunk is pending/failed; idempotent).
  Batch state is a JSON manifest under `output/video/.lipsync_batches/`
  (D21: file-based state), not queue-local memory. Chunk planning and
  ffmpeg command construction are pure functions in
  `services/lipsync/batch.py` (D23 precedent), unit-tested without a GPU.
- **Mock mode (2026-10-16):** `config/lipsync.json` gains a dev-only
  `mock.enabled` flag. When true, the adapter reports ready without
  weights, skips the VRAM handshake (no GPU to manage), and copies the
  input video to the output instead of running the model — so the full
  batch workflow (chunk -> queue -> stitch) can be exercised end-to-end
  with no GPU. The 16kHz audio prep and output validation still run for
  real. NEVER true for real output; the result dict reports
  `backend: musetalk-mock`.

### D44 - One target engine: modern Chromium (2026-10-18)

- **Context:** Every browser that opens this studio on this machine is
  Chromium: Comet, Google Chrome, and the agent's own BrowserOS Neo, plus
  Playwright's `chromium` project. Nothing else is exercised, and the app is a
  local workstation tool rather than a deployed product, so "which browsers do
  we support?" had no written answer while the code already behaved as if it
  had one. The measured state (2026-10-18): `tsconfig.json` targets `ES2022`
  with `DOM`/`DOM.Iterable` libs, `vite.config.ts` builds `target: "es2022"`
  ("Target modern browsers for smaller bundles"), `index.html` loads a single
  `<script type="module">`, `playwright.config.ts:45` declares one project
  (`chromium`, `devices["Desktop Chrome"]`), and there is no `.browserslistrc`,
  no `browserslist` key and no `@vitejs/plugin-legacy`/`core-js`.
- **Decision:** Support exactly one engine - **modern Chromium (current
  stable)** - and write it down rather than leave it implied.
  `docs/architecture/browser-support.md` is the record; the ES2022 build target
  is what enforces the floor (modern syntax reaches the browser verbatim, with
  no downleveling and no polyfills, and the ESM-only entry means an engine that
  cannot run module scripts never boots). Firefox and Safari are **unsupported,
  not blocked**: untested, unpromised, and a failure there is not a defect this
  repo accepts. Because the target is stated, new feature code should use
  current platform APIs directly (preferring the platform over a dependency or
  shim) while still handling runtime failure - a permission denial or a missing
  codec - since "modern Chromium" says nothing about this workstation's GPU or
  the user's permission state.
- **Consequences:** The media stack that motivates the decision (`WebCodecs`,
  `MediaRecorder`, Web Audio, `EventSource`) is also the part most sensitive to
  engine differences, so it is what a second engine would break first - a
  futurescape that is now explicit. Re-opening D44 is a checklist, not a config
  line: add `@vitejs/plugin-legacy` (or `browserslist` + polyfills) and accept
  the bundle cost, add Firefox/WebKit projects to `playwright.config.ts`,
  re-verify the media paths per engine, then update the doc and log.
  `type` is the gate that catches a new API used past the configured lib - it
  fails there rather than in the browser at runtime.

### D45 — ibm/granite4.2:3b evaluated as a text model (2026-10-22)

- **Status:** Decided
- **Context:** `ibm/granite4.2:3b` (2.1 GB Q4, ~2.8 GB VRAM est.) downloaded into
  the Ollama instance on D:\AI\Models\Ollama\. Need to evaluate whether it adds
  value over the existing text-model catalog on the GTX 1070 Ti (8 GB VRAM).
- **Measurement (quick, `--quick` flag, `think=false`, `num_predict=16`):**
  - `ibm/granite4.2:3b` chat-basic: 11.08 s, 41.1 tok/s, exact "OK" response
  - `ibm/granite4.2:3b` generate: 1.43 s, 23.7 tok/s (hit `length` limit at 32
    tokens — model is verbose by default)
  - `ibm/granite4.2:3b` structured-output: 6.46 s, 21.5 tok/s, valid JSON
    `{"status": "ok", "value": 42}`, parsed cleanly
  - `gemma4:e2b-it-qat` chat-basic: 15.87 s, 101.9 tok/s (faster tokens/sec
    but higher cold-load latency)
  - `gemma4:e2b-it-qat` generate: 0.60 s, 59.7 tok/s (resident, uses thinking)
- **Analysis:** Granite4.2:3b is **slower** than gemma4 on both latency
  (11.08 s vs 15.87 s cold chat — actually slightly faster cold-start) and
  throughput (41.1 vs 101.9 tok/s). However, Granite does **not** use thinking
  mode, so its output is direct without the `think:` overhead that gemma4
  incurs. For quick non-reasoning text tasks (system health checks, simple
  classification, short completions), Granite is a viable lightweight option
  at ~2.8 GB VRAM, fitting comfortably under the 6.5 GB VRAM budget.
- **Decision:** `ibm/granite4.2:3b` is added as a **lightweight text-only
  option** for simple chat/generate tasks where thinking-mode overhead is
  unwanted. It is **not** a replacement for `gemma4:e2b-it-qat` (vision
  primary) or `qwen3.5:4b` (best speed/quality balance for reasoning/tasks).
- **Consequences:** Added to `config/settings.json`
  `_ollama_notes.recommended_models` and
  `docs/knowledge-library/ai/ollama-utilization-2026.md` §2.1 inventory + §3.2
  routing table. No backend adapter or route changes needed — Granite works
  through the existing OllamaAdapter chat/generate paths. Recommended for:
  system health checks, quick status responses, and any task where
  `think=false` direct output is preferred over gemma4's thinking trace.

### D46 — Deleted oversized Ollama models; added do-not-re-download guard (2026-10-22)

- **Status:** Decided
- **Context:** `glm-4.7-flash:latest` (18 GB), `qwen3.5:9b` (9B, ~9-10 GB VRAM est.),
  and `minicpm-v:8b`/`minicpm-v:latest` (8B, ~7.7 GB VRAM est.) all exceed the
  GTX 1070 Ti's 6.5 GB safe VRAM budget. They were deleted from the local
  Ollama instance on 2026-10-22.
- **Measurement:** VRAM budget rule from `docs/knowledge-library/ai/ollama-utilization-2026.md` §2.2:
  "Keep total VRAM allocation under 6.5 GB to leave headroom for KV cache
  growth, ComfyUI/FFmpeg, and CUDA overhead." All three deleted models exceed
  this: glm-4.7-flash at 18 GB, qwen3.5:9b at ~9-10 GB, minicpm-v:8b at ~7.7 GB.
- **Decision:** Deleted all four model entries (`glm-4.7-flash:latest`,
  `qwen3.5:9b`, `minicpm-v:8b`, `minicpm-v:latest`) via
  `DELETE /api/delete`. Added all four to `BROKEN_MODELS` in
  `packages/backend/app/api/integrations_config.py` with reason "too big for
  8 GB VRAM; do not re-download until GPU upgrade." Removed from
  `config/settings.json` `recommended_models`, `AIVisualizerPrompt.tsx`
  `TOOL_CAPABLE_MODELS`, and `vision.py` `FALLBACK_MODEL` (set to `None` — no
  vision fallback remains; gemma4:e2b-it-qat is the only vision model).
- **Consequences:** No model auto-download path exists in the repo (Ollama
  pulls are operator-initiated), so the BROKEN_MODELS listing plus the
  decision-log entry serve as the guard. Agents should not attempt to
  re-download these models. If the GPU is upgraded, revisit BROKEN_MODELS and
  the decision-log entry before re-adding any of them.

### D47 — Deleted cloud-only Ollama models without paid keys (2026-10-22)

- **Status:** Decided
- **Context:** Four cloud-only model entries appeared in `GET /api/tags`
  with 0 MB size and return HTTP 402 without a paid key:
  `glm-5.3:cloud`, `minimax-m3.1-flash:cloud`, `deepseek-v4.1-flash:cloud`,
  `deepseek-v4-flash:cloud`. They cannot run locally and there is no paid
  key, so they provide no value and only clutter the model list.
- **Measurement:** `GET /api/tags` listed all four with size 0 MB and
  `remote_host`/`remote_model` markers indicating cloud-only entries. No
  local weights exist for any of them.
- **Decision:** Deleted all four via `DELETE /api/delete`. Added all four to
  `BROKEN_MODELS` in `packages/backend/app/api/integrations_config.py` with
  reason "cloud model, no paid key — /api/show returns 402". No config or
  selector referenced them (they were never in `recommended_models`), so no
  frontend or backend changes beyond BROKEN_MODELS were needed.
- **Consequences:** Same guard as D46 — BROKEN_MODELS plus this decision-log
  entry. Agents should not attempt to re-pull cloud models without a paid key.


### D48 — Gate runner: two concurrent lanes, TTL probe cache (2026-10-22)

- **Status:** Decided
- **Context:** Every gate in `tools/run-gates.py` ran serially and the interpreter probe (real ruff + real pytest startup importing the backend conftest) ran ahead of gate 1 on every invocation and sat outside every reported timing number. On this machine a full run paid ~60 s of setup before work began, and a `--only unit` run still probed Python it would never use.
- **Measurement:** Serial run measured 4m 18 s total; with two concurrent lanes (python | node, gates with no shared resources) the same set completes in ~2m 40 s. The schema-2 TTL probe cache cut warm interpreter resolution from ~30 s of live probing to an existence check plus a timestamp validation (~0.3 s). A pure-node `--only type lint` run reports "[setup] no python gate selected" and type + lint pass in 27 s total. The docs gate drops from ~14.5 s to ~7 s once the report-only checkers skip behind -v.
- **Decision:** (1) Gates execute on two concurrent lanes: python-only gates (docs, ruff, arch, routes, pytest, tools-pytest) and node-only gates (type, lint, unit, build, e2e), serial within a lane and concurrent across, because vitest/pytest/playwright each assume they own their working tree. `--serial` restores the old behavior. (2) The interpreter cache in `%TEMP%/nma-studio-python-choice.json` is schema 2 with a timestamp and a TTL (`NMA_PROBE_TTL`, default 900 s): inside the TTL the cached winner is returned after an existence check; outside it the candidate is re-probed like any other; overrides (`NMA_PYTHON`) and `--which-python` always re-probe. (3) The declared project env is probed first and alone, then the rest in batches of two; a probe timeout means "unproven, re-probe serially uncontended" and never "rejected" — six sibling envs probed in parallel genuinely did time the correct project env out. (4) `unit` runs before `build` in the node lane so a vitest failure is not discovered after a 600 s build. (5) check-all.py's report-only checkers (docs triage, docs tracker, path orphans) skip unless `-v`; run-gates forwards it.
- **Merge note:** Kept the `--fix` flag from the concurrent agent's commit c0e7fc9/88aee32, extended to eslint — `--fix` runs `ruff check . --fix` and `eslint --fix src`. Anchored to D33 (interpreter policy) and D17 (probe fail-soft).
- **Consequences:** Do not reintroduce per-run full interpreter probing, serial lanes as default, or report-only checkers inside every docs gate run without -v. The cache is bounded: an entry older than the TTL is re-probed, so repairing a broken env needs no cache clearing.


### D49 — Make studio.db relocatable with bounded WAL/cache growth (2026-10-27)

- **Status:** Decided
- **Context:** `storage/studio.db` ran on a long-lived home server with no way to relocate it, no bounding PRAGMAs for WAL/cache/mmap, and no WAL checkpoint on shutdown — so the `-wal` file grew unboundedly between restarts and the DB path was baked into code.
- **Decision:** (1) `DB_PATH` is configurable via `NMA_DB_PATH` env var, defaulting to `<PROJECT_ROOT>/storage/studio.db`. (2) Every connection gets `temp_store=MEMORY`, `cache_size=-20000` (~20 MB), `mmap_size=268435456` (256 MB), `journal_size_limit=67108864` (64 MB cap) in addition to existing `foreign_keys`, `busy_timeout`, `synchronous=NORMAL`, `wal_autocheckpoint`. `journal_mode=WAL` remains set once in `init_db` (D17 pattern — persistent, database-wide, not re-issued per connection). (3) `checkpoint_wal(mode="TRUNCATE")` added; called on shutdown so `-wal` does not grow between restarts. (4) `close_pooled_connections()` called on shutdown to release Windows file handles. (5) `search_audio_by_analysis()` and `get_audio_analysis_field()` use SQLite JSON1 (`json_extract`, `json_array_length`) to filter/query inside `analysis_result` TEXT without loading every row into Python. (6) Circular import between `connection.py` and `database.py` eliminated — `DB_PATH` now lives in `connection.py` only; `database.py` re-exports it.
- **Files:** `packages/backend/app/core/connection.py` (rewritten), `packages/backend/app/core/database.py` (re-export shim updated), `packages/backend/app/main.py` (shutdown checkpoint + close), `packages/backend/tests/test_database_connections.py` (2 new tests + PRAGMA assertions).
- **Consequences:** Home-server operators can move `studio.db` to a different drive via `NMA_DB_PATH` without code changes. WAL is bounded at runtime (64 MB) and truncated on shutdown. JSON1 queries avoid deserializing thousands of analysis blobs in Python. Zero new cycles — `tools/validation/check-import-cycles.py` reports 0 cycles / 0 inversions.


### D50 — Zero deferred imports in the app package (2026-10-27)

- **Status:** Decided
- **Context:** Function-local imports (deferred imports) were being used to paper over circular import patterns. D32 removed two real cycles but left deferred imports in place; these hide cycles from static analysis and cause subtle runtime failures when the deferred module's state isn't ready.
- **Decision:** Promote all deferred imports to top level across `packages/backend/app/`. Zero `from . import` / `from .. import` statements remain inside function bodies. (1) `migrations.py`: `from . import database as _database_module` removed; `DB_PATH` imported from `connection.py` directly; `init_db(db_path=None)` added so tests can pass a path explicitly. (2) `remix_prompt.py`: `list_stem_sources` added to the top-level `from .stem_remixer import ...`; two deferred `from . import stem_remixer` removed. (3) `musetalk_adapter.py`: `from ..vram_manager import vram_manager` promoted to top level; deferred import inside `lipsync()` removed.
- **Files:** `packages/backend/app/core/migrations.py`, `packages/backend/app/services/remix_prompt.py`, `packages/backend/app/services/lipsync/musetalk_adapter.py`.
- **Consequences:** `tools/validation/check-import-cycles.py` still reports 0 cycles / 0 inversions, but now with zero deferred imports hiding anything. `init_db` accepts an optional `db_path` for testability. No runtime behavior change — all import graphs were already acyclic; deferred imports were removed as a hygiene measure per the D32 principle ("Do not 'fix' a cycle by adding another deferred import").


### D51 — Add ACE-Step isolation layer (provider updates are config-only) (2026-10-27)

- **Status:** Decided
- **Context:** ACE-Step is downloaded from GitHub and may be updated by the provider at any time, changing request/response parameter names, response shapes, or model IDs. The app needs an isolation layer so that a provider update requires only config changes, not code changes — the same pattern used by the ComfyUI bridge.
- **Decision:** Build an ACE-Step bridge: `config/ace-step/bridge.json` (base URL, timeouts, param/response compatibility maps, tracked version/model, startup behavior), `packages/backend/app/core/ace_client.py` (`ACEClient` — typed HTTP client that maps canonical app-facing param names to ACE-Step wire names via the config map), `packages/backend/app/services/ace_bridge.py` (`ACEBridge` — loads config, verifies integrity, tracks version/provider-update detection, reports bridge status). Bridge integrity is verified on `lifespan()` startup; a mismatch is logged but never blocks startup. The bridge directory is version-tracked: `tracked_ace_step_version`, `tracked_model_id`, `api_compatibility`, `provider_update_detected`.
- **Files:** `config/ace-step/bridge.json` (new), `packages/backend/app/core/ace_client.py` (new), `packages/backend/app/services/ace_bridge.py` (new), `packages/backend/app/main.py` (startup verification).
- **Consequences:** If ACE-Step renames `cfg_scale` → `guidance`, add one entry to `bridge.json`'s `parameter_map` — no code change. Bridge status is reportable via `ace_bridge.get_bridge_status()` for health/diagnostics. Provider updates are detected and flagged; the app keeps running with whatever ACE-Step is installed.


### D52 — Remix/Mashup surfaced as standalone frontend feature (2026-10-27)

- **Status:** Decided
- **Context:** `RemixPanel` (stem-based mashup builder) lived only inside the Visualizer's "Stem Mixer" with no sidebar entry, no route, and no way for users to discover it. Track names containing colons (e.g. `norm_StillIRise_V4b_preview_1.4dB:0`) broke `GET /api/audio/remix/probe/{track}` because colons in path segments break URL encoding.
- **Decision:** (1) `RemixPage.tsx` wraps `RemixPanel` as a standalone page at `/create/remix`, reachable from the Sidebar under **Create → Remix / Mashup**. (2) `GET /api/audio/remix/probe` changed from path parameter `{track}` to query parameter `?track=` so colon-containing track names work. (3) `VRAMManagerCard` React hooks-order bug fixed — `useCallback` hooks moved before the early return so hook count is stable across renders. (4) `RemixPanel.tsx` migration completed — the truncated copy in `features/remix/` was replaced with the full version and import paths corrected.
- **Files:** `packages/frontend/src/features/remix/RemixPage.tsx` (new), `packages/frontend/src/features/remix/RemixPanel.tsx` (completed migration), `packages/frontend/src/features/remix/remixRecipe.ts` (added missing `crossfadeBars` field), `packages/frontend/src/App.tsx` (route + title), `packages/frontend/src/components/layout/Sidebar.tsx` (nav entry), `packages/backend/app/api/audio_remix.py` (probe route), `packages/frontend/src/services/api/remix.ts` (query-param caller), `packages/frontend/src/features/health/GPUCard.tsx` (hooks fix; VRAMManagerCard merged into GPUCard 2026-11-06).
- **Consequences:** Remix is now a first-class discoverable feature. Probe API accepts any track name characters. Health page renders without React hooks errors. 891 vitest tests pass; tsc and eslint clean.
### D53 - Subagent layer architecture fixes (2026-10-29)

- **Status:** Decided
- **Context:** The local Qwen sub-agent had several architectural issues: frontend used HTTP polling while backend implemented SSE streaming, event type mapping was incorrect, no task cancellation endpoint existed, and subagent sessions weren't logged to the model reliability tracker per AGENTS.md D21.
- **Decision:** (1) Replaced frontend polling with proper SSE streaming using EventSource API. (2) Added POST /api/sub-agent/cancel/{task_id} endpoint for task cancellation. (3) Standardized SSE event types (agent_output, agent_done, agent_error, agent_cancelled) between backend and frontend. (4) Added model reliability logging - every subagent session outcome is appended to tools/model-reliability/observed.jsonl per project rules. (5) Improved error handling with detailed stack traces in error_detail field. (6) Documented all architecture decisions in docs/architecture/subagent-layer.md.
- **Files:** packages/backend/app/api/sub_agent.py (SSE, cancellation, logging, error handling), packages/frontend/src/services/api/sub-agent.ts (SSE client, event types, cancel API), packages/frontend/src/features/sub-agent/SubAgentChat.tsx (SSE integration, cancellation UI), docs/architecture/subagent-layer.md (new documentation), docs/architecture/decision-log.md (this entry).
- **Consequences:** Subagent now uses true server-to-client push for real-time streaming, users can cancel long-running tasks, all sessions are tracked for model reliability ranking, and errors include detailed context. Known limitation: SSE manager still broadcasts all events to all clients (D7 in subagent-layer.md) - per-task filtering is a future improvement.

### D54 — Harden npx execution across the repo (2026-10-29)

- **Status:** Decided
- **Context:** `npx` downloads and executes arbitrary code from the npm registry with no lockfile and no hash verification. The repo used unpinned `npx` in multiple places: MCP server configs (`npx -y @remotion/mcp@latest`, `npx -y comfyui-mcp`), the tunnel script (`npx localtunnel`), and the HyperFrames backend API (`npx hyperframes`). Per OWASP NPM Security Cheat Sheet and lirantal/npm-security-best-practices rule 8, this is a critical supply-chain risk — every invocation can silently pull a newly published malicious version. MCP servers are especially dangerous because they have broad system access.
- **Decision:** (1) Root `opencode.json` and `packages/video-editor/opencode.json`: replaced `npx -y <pkg>@latest` with `npx --no --offline <pkg>@<version>` for all MCP servers; pre-install + offline mode is now the required pattern. (2) `scripts/start-tunnel.ps1`: pinned `localtunnel@2.0.2` and added `-y` (safe because version is pinned; script runs unattended). (3) `packages/backend/app/api/hyperframes.py`: replaced `npx hyperframes` with `pnpm exec hyperframes` (project-local, lockfile-pinned, zero network) with `npx --no --offline` fallback; version pinned to `0.8.73`. (4) New documentation at [[npx-best-practices-2026]]. (5) `docs/knowledge-library/mcp-registry.json`: updated command strings to pinned `--no --offline` form with security notes.
- **Files:** opencode.json, packages/video-editor/opencode.json, scripts/start-tunnel.ps1, packages/backend/app/api/hyperframes.py, docs/knowledge-library/technical/npx-best-practices-2026.md (new), docs/knowledge-library/mcp-registry.json, docs/architecture/decision-log.md (this entry).
- **Consequences:** No runtime network fetching from the npm registry via npx. All package executions are version-pinned and lockfile-verified. MCP servers can no longer silently auto-update to malicious versions. Users must pre-install packages (`pnpm add -D <pkg>@<version>`) before running `npx --no --offline`. Known limitation: documentation examples across the repo still show unpinned `npx` patterns (e.g. `npx playwright test`, `npx remotion render`) — these should be migrated to `pnpm exec` or pinned `--no --offline` form as they are touched.

### D69 — Handler/subprocess/service timeouts reduced to match local workstation (2026-11-01; renumbered from D55 2026-11-05 — duplicate ID)

- **Status:** Decided
- **Context:** Multiple handler and subprocess timeouts were set to 300–600 seconds, copied from cloud/distributed execution patterns where jobs queue behind other work. On this single-machine workstation (Ryzen 5 5500 6C/12T, GTX 1070 Ti 8GB VRAM, SATA SSD), a 600 s timeout means a hung job blocks the serial queue for 10 minutes before aborting. Measured: `queue/processor.py` `HANDLER_TIMEOUT_SECONDS = 3600` (1 hour), `ollama_models.py` model pull = 600 s, `musetalk_adapter.py` lip-sync inference = 3600 s (1 hour), `audio_edit.py` ffmpeg extract/trim = 600 s, `beat_assembler.py` ffmpeg assemble = 600/620 s, `main.py` WebSocket receive = 30 s / SSE queue.get = 15 s, `comfyui.py` image fetch = 120 s, `source_separation.py` subprocess = 600 s.
- **Decision:** Reduce all handler/subprocess timeouts to match local execution characteristics:
  - `HANDLER_TIMEOUT_SECONDS`: 3600 → 300 (5 min)
  - `ollama_models.py` pull_model: 600 → 120 (2 min)
  - `musetalk_adapter.py` inference_timeout_s: 3600 → 300 (5 min)
  - `audio_edit.py` extract/trim ffmpeg: 600 → 120 (2 min)
  - `beat_assembler.py` assemble ffmpeg: 600/620 → 120 (2 min)
  - `main.py` WebSocket receive: 30 → 10 (10 s)
  - `main.py` SSE queue.get: 15 → 5 (5 s)
  - `comfyui.py` image fetch: 120 → 60 (1 min)
  - `source_separation.py` subprocess: 600 → 300 (5 min)
- **Files:** `packages/backend/app/queue/processor.py`, `packages/backend/app/adapters/ollama_models.py`, `packages/backend/app/services/lipsync/musetalk_adapter.py`, `packages/backend/app/api/audio_edit.py`, `packages/backend/app/services/beat_assembler.py`, `packages/backend/app/main.py`, `packages/backend/app/adapters/comfyui.py`, `packages/backend/app/services/source_separation.py`.
- **Consequences:** A hung job now aborts in ≤5 min instead of ≤1 hour; local ffmpeg/extract/trim operations fail fast with HTTP 504 instead of holding the request for 10 min; WebSocket and SSE connections detect disconnects sooner. No change to the D7 "serial/queue-based execution — no excessive parallelism" constraint — these are timeout reductions, not parallelism increases.

### D56 — Cloud gateway removed from model routing (local-first) (2026-11-01)

- **Status:** Decided
- **Context:** `config/model_routing.json` contained a `cloud_gateway` section (provider: fal.ai, fallback: replicate) for "cloud-burst for hero shots when local VRAM is saturated." The video route handler (`POST /api/video/route-scene`) used it to suggest cloud providers when `vram_available_mb < vram_required`. This is over-engineered for a single-machine workstation with no cloud accounts configured; it returns provider names the user cannot act on.
- **Decision:** Remove `cloud_gateway` from `config/model_routing.json` and remove the cloud-fallback suggestion logic from `POST /api/video/route-scene`. The endpoint now returns only `model`, `tier`, `reason`, `vram_required_mb`, `cloud_fallback=null`, `routing_note=null`. Local-first execution is unchanged — the `config/cloud_pricing.json` file remains but is opt-in per `generation_estimator.py` (D9).
- **Files:** `config/model_routing.json`, `packages/backend/app/api/video.py`.
- **Consequences:** `route-scene` no longer mentions fal.ai or replicate. VRAM-tight sections still return the correct local model and tier; the caller must decide locally whether to downscale, use a smaller model, or skip. No cloud credentials, endpoints, or billing are referenced anywhere in the code path.

### D57 — Process tree cleanup + stale reaping for service management (2026-11-01)

- **Status:** Decided
- **Context:** `Stop-Process` kills only the direct parent process, leaving orphaned children: `watchfiles`→uvicorn grandchildren, `cmd.exe /c "pnpm run dev"`→npm→vite great-grandchildren. `manage-servers.ps1` had no process registry at all; `start-studio.ps1` tracked processes in `$script:started` but never cleaned up children. No TTL existed — a crashed or forgotten session left python.exe/node.exe/chrome.exe processes holding ports indefinitely.
- **Decision:** Add process tree management to `shared-utils.ps1`:
  - `Stop-ProcessTree` — walks the WMI process tree bottom-up, kills descendants first then the parent, waits up to `TimeoutSec` for exit.
  - `Register-StartedProcess` — session-level registry (`$script:ProcessRegistry`) with PID, start time, service name, command line.
  - `Get-TrackedProcesses` / `Stop-TrackedProcess` / `Stop-AllTrackedProcesses` — registry CRUD.
  - `Test-StaleProcess` / `Reap-StaleProcesses` — flags python.exe/node.exe/cmd.exe referencing project paths older than `StaleProcessMaxAgeMinutes` (default 30 min) and kills them; called at service startup.
  - `Start-StudioService` / `Stop-StudioService` in `manage-servers.ps1`: start/stop run in `ForEach-Object -Parallel -ThrottleLimit 4`; stop uses `Stop-ProcessTree` + `Stop-AllTrackedProcesses`; status shows tracked processes with age.
  - `start-studio.ps1`: all start functions register processes; `Stop-StartedServices` uses `Stop-ProcessTree`; main loop reaps tracked processes past the 30-min TTL each iteration.
- **Files:** `scripts/shared-utils.ps1`, `scripts/manage-servers.ps1`, `scripts/start-studio.ps1`.
- **Consequences:** Stopping a service now kills its entire process tree, not just the launcher. Stale processes from previous sessions are reaped on startup. Tracked processes running >30 min are automatically reaped. `status -NoOrphanScan` skips the slow `Get-CimInstance` tree walk. Parallel service start/stop is throttled to 4 concurrent to avoid port contention.

### D58 — Remotion CLI render service for programmatic video control (2026-11-01)

- **Status:** Decided
- **Context:** Remotion Studio (port 8080) is a browser destination app opened via an `external: true` sidebar link — it cannot be controlled programmatically from the backend over HTTP (WebMCP requires a browser context; the official MCP server was deprecated Oct 26, 2026). Forcing it into the `BaseAdapter` `generate(params)`/`health_check()` pattern would fight the framework design. The correct integration direction is the Remotion CLI: the backend shells out to `npx remotion render` inside `packages/video-editor/` and compiles a composition to MP4/WebM.
- **Decision:** New `packages/backend/app/services/remotion_cli.py` wrapping `npx remotion render <composition_id> <output_path> [--codec h264] [--props <json>]`. Runs off the event loop via `asyncio.to_thread`; Windows-safe (`shell=True` for `npx.CMD` batch dispatch); omits `--concurrency auto` (invalid CLI value); measures output duration via ffprobe/soundfile. New `JobType.REMOTION_RENDER` added to `app/models/job.py`; registered handler `_remotion_render_handler` in `app/api/audio_remix.py`. New endpoints: `GET /api/audio/remix/remotion/status`, `POST /api/audio/remix/remotion/render`, `GET /api/audio/remix/remotion/availability`. Job lifecycle polled via existing `GET /api/audio/remix/jobs/{id}`.
- **Files:** `packages/backend/app/services/remotion_cli.py` (new), `packages/backend/app/models/job.py` (`REMOTION_RENDER`), `packages/backend/app/api/audio_remix.py` (handler + endpoints + registration).
- **Consequences:** AI agents can programmatically trigger Remotion renders through the existing job queue (enqueue → poll → result). The default composition `SignalBreakingThroughNoise` from `packages/video-editor/src/Composition.tsx` accepts an optional `analysis` prop (backend timing metadata) for beat-synced animation. No adapter pattern forced onto Remotion Studio; the external sidebar link remains the primary user-facing entry point. Requires `@remotion/cli` installed in `packages/video-editor/` (verified at 4.0.539).

### D59 — Real-time progress streaming via SSE + queue manager (2026-11-02)

- **Status:** Decided
- **Context:** Long-running operations (lip-sync, remix build/enhance, Remotion render, audio analysis) ran silent — the frontend saw only `started` → `completed` with nothing in between. Only `music_video_handler` used the SSE + `queue_manager.update_job(progress=..., message=...)` infrastructure consistently. Users had no visibility into per-frame or per-slot progress, and a stuck job looked identical to a slow one.
- **Decision:** Wire `queue_manager.update_job(job.id, progress=frac, message=...)` into every long-running handler so SSE broadcasts `job.progress` events in real time. Lip-sync: per-frame from MuseTalk adapter callback. Remix build: per-slot (slot N of M) during `_mix_recipe`. Remix enhance: per-stage (step N of 19) during `enhance_stems`. Remotion render: per-frame/percent parsed from CLI stderr (`frame X/Y` and `% complete` regexes). Audio analysis: 4-stage (load/features/save/complete). Cancellation handled via `queue_manager.is_cancelled()` checked at progress checkpoints; handlers raise `JobCancelledError` and the processor marks CANCELLED without retrying.
- **Files:** `packages/backend/app/services/lipsync_handler.py`, `packages/backend/app/services/lipsync/musetalk_adapter.py`, `packages/backend/app/services/remix_render.py`, `packages/backend/app/services/suno_enhancer.py`, `packages/backend/app/services/remotion_cli.py`, `packages/backend/app/services/audio_analyzer.py`, `packages/backend/app/services/audio_analysis_handler.py`, `packages/backend/app/api/audio_remix.py`, `packages/backend/app/queue/processor.py`, `packages/backend/app/queue/manager.py`.
- **Consequences:** Frontend `jobStore.ts` (existing SSE consumer) shows real-time progress for all long-running jobs. Cancellation actually stops running work (no more `asyncio.shield` protection). Per-frame progress lets users see lip-sync advancing; per-slot progress shows remix mix assembly; per-stage progress shows enhance chain position.

### D60 — Job queue: cancellation, TTL, priority aging, rate limiting, pause/resume, idempotency (2026-11-02)

- **Status:** Decided
- **Context:** The job queue had several gaps: (a) cancellation only marked DB status but `asyncio.shield` protected handlers from cancellation so work kept running; (b) terminal jobs accumulated forever in memory with no TTL; (c) low-priority jobs starved behind high-priority floods with no aging; (d) no rate limiting per job type — one type could monopolize the queue; (e) no pause/resume for maintenance; (f) no idempotency — duplicate enqueues created duplicate jobs.
- **Decision:** (1) Removed `asyncio.shield()` from handler execution so cancellation propagates; added `JobCancelledError` and `queue_manager.is_cancelled()` checked at progress checkpoints; processor catches `JobCancelledError` and marks CANCELLED without retrying. (2) Added `expire_old_terminal_jobs(ttl_seconds)` — terminal jobs older than 7 days are expired from memory and DB. (3) Added `effective_priority()` — QUEUED jobs get +1 effective priority per 5-minute wait interval (capped at +10) to prevent starvation. (4) Added `RATE_LIMIT_BY_TYPE` dict + `check_rate_limit()` — max QUEUED+RUNNING jobs per type. (5) Added `pause_queue()`/`resume_queue()`/`is_paused()` as instance attributes on `QueueManager` (was module-global `_queue_paused`). (6) Added `idempotency_key` field to `Job` and `JobCreateRequest` — duplicate enqueues with the same key return the existing job. (7) Schema migration v21 → added `idempotency_key` column via `_migrate_v22`. (8) `clear_failed()` now clears both `FAILED` and `DEAD` (dead-lettered) statuses. (9) `get_job()` returns a model copy to prevent caller mutation of cached jobs. (10) `enqueue()` DB persistence and subscriber notification moved outside the lock to avoid blocking on slow subscribers. (11) Progress broadcast no longer restricted to `RUNNING` status — progress events fire at any status. (12) Backoff jitter changed from signed `±5%` to unsigned `0-10%` so total sleep never falls below base delay.
- **Files:** `packages/backend/app/queue/processor.py`, `packages/backend/app/queue/manager.py`, `packages/backend/app/queue/db_manager.py`, `packages/backend/app/models/job.py`, `packages/backend/app/api/jobs.py`, `packages/backend/app/core/migrations.py` (v22), `packages/backend/app/core/connection.py` (`SCHEMA_VERSION` 21→22).
- **Consequences:** Cancelled jobs now stop running work instead of continuing in the background. Memory growth from completed jobs is bounded. Low-priority jobs eventually run even behind high-priority floods. Rate limits prevent one job type from monopolizing the queue. Duplicate enqueues are detected and collapsed. The frontend can pause/resume the queue for maintenance. `clear_failed()` actually clears dead-lettered jobs.

### D61 — Database connection pool: WAL checkpoint validation, id(conn) reuse prevention (2026-11-02)

- **Status:** Decided
- **Context:** `checkpoint_wal(mode)` accepted any string mode and passed it directly into `PRAGMA wal_checkpoint({mode})`, allowing invalid modes to fail with obscure SQLite errors. `release_connection()` recorded connection creation time but `get_connection()` popped it on age check — a connection recycled too young would see `time.monotonic() - 0 > 300` and be closed immediately, defeating pooling.
- **Decision:** (1) `checkpoint_wal(mode)` validates mode against `{PASSIVE, FULL, RESTART, TRUNCATE}` and raises `ValueError` for invalid modes. (2) `release_connection()` re-records `_connection_created_at[id(conn)]` so the age check in `get_connection()` sees the real age, not a stale 0.
- **Files:** `packages/backend/app/core/connection.py`.
- **Consequences:** Invalid checkpoint modes fail fast with a clear error. Pooled connections are recycled by actual age, not by an incorrect 0 baseline — pooling works as intended.

### D62 — Database migrations: integrity check, backup, migration lock (2026-11-02)

- **Status:** Decided
- **Context:** Migrations ran without safety guards: no lock to prevent concurrent migrator processes, no backup before schema changes, no integrity check after migration. A corrupt database after migration would go undetected; concurrent migrations could conflict; destructive migrations had no rollback point.
- **Decision:** (1) Added `migration_lock` table — only one process migrates at a time; lock auto-expires after 5 minutes (stale-lock stealing). (2) `init_db()` takes a hot SQLite online backup before any schema changes (`_take_backup`). (3) `PRAGMA integrity_check` runs after all migrations complete; `init_db` raises `sqlite3.DatabaseError` if integrity fails. (4) `_migrate_v20` made idempotent — `ALTER TABLE ... ADD COLUMN` wrapped in try/except `OperationalError`. (5) `set_schema_version()` validates `version` is an `int`. (6) Migration retry on `database is locked` with exponential backoff (5 retries, 0.5s→8s).
- **Files:** `packages/backend/app/core/migrations.py`.
- **Consequences:** Schema changes are safe: only one migrator at a time, a backup exists before changes, integrity is verified after, and migrations are idempotent/retriable. `init_db` no longer crashes on transient lock contention.

### D63 — SSE handler: fire-and-forget task tracking, HTTPException at capacity, shutdown cleanup (2026-11-02)

- **Status:** Decided
- **Context:** SSE `connect()` at capacity returned an orphan queue the caller might block on forever instead of refusing the connection. `_broadcast_to_go_dashboard()` used fire-and-forget `asyncio.create_task()` with no tracking — tasks could be silently cancelled on loop close and exceptions were swallowed. No shutdown cleanup for the go-dashboard HTTP client, leaking the connection on app exit.
- **Decision:** (1) `SSEManager.connect()` raises `HTTPException(503, "Server at capacity, try again later")` instead of returning an orphan queue. (2) `_broadcast_to_go_dashboard()` tracks fire-and-forget tasks in `_go_dashboard_tasks: set[asyncio.Task]` with `add_done_callback(discard)` so exceptions are surfaced and tasks can't be silently cancelled. (3) New `shutdown()` coroutine closes the go-dashboard `httpx.AsyncClient` on app shutdown. (4) Removed `json` import from SSE handler (no longer needed after capacity change).
- **Files:** `packages/backend/app/sse/handler.py`.
- **Consequences:** Clients at capacity get an immediate 503 instead of a hanging connection. Go-dashboard broadcast failures are logged instead of silently dropped. The HTTP client is properly closed on shutdown.

### D64 — VRAM manager: NVML shutdown, exception handling, debug→warning logging (2026-11-02)

- **Status:** Decided
- **Context:** `sync_resident_state()` called `_fetch_resident_models()` without exception handling — an API failure crashed the method and left `_ollama_loaded`/`_atomic_chat_loaded` in an inconsistent state. `preflight_lookahead()` logged queue unavailability at `debug` level, hiding a broken provider. NVML was initialized in `_init_gpu_monitoring()` but never shut down, leaking the handle across process restarts. `_gpustat_available` was set inside try/except but `getattr` fallback wasn't used when `__init__` wasn't called (e.g. `VRAMManager.__new__()`).
- **Decision:** (1) `sync_resident_state()` wrapped in try/except with `logger.warning` — flags unchanged on failure (safer than wrong state). (2) `preflight_lookahead()` queue-unavailable log changed from `debug` to `warning`. (3) New `shutdown()` coroutine calls `pynvml.nvmlShutdown()` on app shutdown. (4) `_init_gpu_monitoring()` sets `_gpustat_available = False` on ImportError and uses `getattr(self, '_gpustat_available', False)` for safe attribute access. (5) `set_last_model_provider` exported in `__all__`.
- **Files:** `packages/backend/app/services/vram_manager.py`.
- **Consequences:** VRAM manager failures are visible instead of silent or crashing. NVML handle is released on shutdown. `_gpustat_available` is always defined.

### D65 — MuseTalk adapter: fp16, per-frame progress, cancellation, avatar caching, fps validation (2026-11-02)

- **Status:** Decided
- **Context:** MuseTalk adapter had gaps: no fp16 support (~4 GB VRAM instead of ~2 GB on the GTX 1070 Ti); no per-frame progress during inference (subprocess output captured at end only); no cancellation mid-inference (`subprocess.run` blocks a thread); no avatar latent caching (every clip re-prepared face latents); no frame-rate validation (MuseTalk trained at 25 fps; mismatched source fps causes silent lip-track drift); fixed 600s audio normalization timeout; `subprocess.run` blocked a thread entirely with no cooperative cancellation.
- **Decision:** (1) Added `use_float16` config (default `true`) — passes `--use_float16` to MuseTalk, roughly halving VRAM from ~4 GB to ~2 GB. (2) `render()` uses `asyncio.create_subprocess_exec` streaming stderr line-by-line; parses `frame X/Y` and `% complete` regexes; invokes `progress_cb(frac, message)` at 2% change threshold. (3) `cancel()` terminates the subprocess and sets a flag checked at progress checkpoints; raises `LipSyncCancelledError`. (4) `prepare_avatar()` + `use_prepared` flag — face latents cached per avatar key; repeat clips on the same avatar skip preparation (seconds instead of minutes). (5) `_probe_fps()` via ffprobe — warns if source fps differs from 25 by >0.5. (6) `audio_normalization_timeout_s` configurable (default 600s). (7) Config `config/lipsync.json` updated with all new options.
- **Files:** `packages/backend/app/services/lipsync/musetalk_adapter.py` (rewritten), `packages/backend/app/services/lipsync_handler.py`, `config/lipsync.json`.
- **Consequences:** Lip-sync runs in ~2 GB VRAM instead of ~4 GB — critical for the 8 GB GTX 1070 Ti. Per-frame progress shown in real time via SSE. Cancel actually stops inference. Repeat clips on the same avatar respond in seconds. FPS mismatch is warned before drift happens. Config-driven timeouts and flags.

### D66 — Audio analysis progress streaming (2026-11-02)

- **Status:** Decided
- **Context:** `AudioAnalyzer.analyze_and_save()` ran silent — no progress during the potentially multi-second librosa/sonara analysis. Frontend saw only `started` → `completed`.
- **Decision:** Added `progress_cb: Callable[[float, str], None]` parameter to `analyze_and_save()` — invoked at 4 stages: load (0.1), features (0.5), saving (0.9), complete (1.0). `audio_analysis_handler.py` wires `_progress()` via `loop.create_task()` to `queue_manager.update_job()` for SSE broadcast. `Callable` imported from `collections.abc` for ruff compliance.
- **Files:** `packages/backend/app/services/audio_analyzer.py`, `packages/backend/app/services/audio_analysis_handler.py`.
- **Consequences:** Audio analysis jobs show real-time 4-stage progress via SSE. Consistent with other long-running handlers.

### D67 — Test insights generator (2026-11-02)

- **Status:** Decided
- **Context:** Test insights existed only as a stale manual report (`tools/test-insights-out/report.json` from 2026-11-01, 150 tests across 4 categories). No generator script existed; reports were produced manually and went stale. The full suite (700+ tests across 35 categories) had no categorized insight reporting.
- **Decision:** New `tools/generate-test-insights.py` — discovers, runs, and categorizes the full test suite (backend pytest + frontend vitest), producing `report.json`, `report.html`, `junit.xml`, `.duration_cache.json`, and `.history/<timestamp>/` archives. Categorization from test file names (`test_<category>_<rest>.py`) with override map for edge cases. Features: per-category pass/fail/skip/duration, slowest test identification, trend comparison against previous reports, failure categorization, actionable recommendations. External-service tests (ComfyUI, Ollama, etc.) excluded to prevent hanging.
- **Files:** `tools/generate-test-insights.py` (new), `tools/test-insights-out/` (generated outputs).
- **Consequences:** Test insights are regenerated automatically on every run. Trends are visible across runs. Slow tests are identified. Categories cover the full suite (35 categories vs 4 before). HTML dashboard for human review; JSON/JUnit for CI.

### D68 — pytest basetemp override + sessionfinish PermissionError handling (2026-11-02)

- **Status:** Decided
- **Context:** This machine's `%TEMP%` lives in a profile folder that was renamed (Aomega Imaging → NeoCortext). pytest computes `pytest-of-<user>` from the old name; stale entries inside belong to the old profile. `tmp_path_factory._exit_stack.close()` and `cleanup_dead_symlinks()` raise `PermissionError: [WinError 5] Access is denied` after every test run — even when all tests pass — making green runs exit non-zero.
- **Decision:** `packages/backend/tests/conftest.py`: `pytest_configure()` always uses a repo-local basetemp (`packages/.pytest_tmp`) instead of `%TEMP%\pytest-of-<user>` — avoids the problematic directory entirely. Added `pytest_sessionfinish()` hook wrapping `tmp_path_factory._exit_stack.close()` and `cleanup_dead_symlinks()` in `try/except PermissionError` as a safety net. Hardened `_temp_root_usable()` to wrap each `entry.resolve().exists()` in its own `try/except PermissionError`. Removed unused `getpass`/`tempfile` imports.
- **Files:** `packages/backend/tests/conftest.py`, `packages/backend/tests/test_sse_backpressure.py` (updated test to match new `HTTPException(503)` at capacity behavior).
- **Consequences:** Test runs exit cleanly with no `PermissionError` at session finish. SSE capacity test now expects `HTTPException(503)` instead of an orphan queue. Repo-local basetemp keeps temp files out of `%TEMP%`.





### D70 - Go sidecars consolidated into one go-studio binary (2026-11-06)

- **Status:** Decided
- **Context:** Five tiny Go services (go-dashboard :3847, go-media :3848,
  go-worker :3849, go-gateway :3850, go-ports :3851) each duplicated the
  same CORS/health/version/graceful-shutdown boilerplate as separate
  processes. An importer audit showed uneven usefulness: go-worker
  sidecar writes and the go-gateway unity proxy are live, go-ports is an
  optional accelerator, go-dashboard is a write-only SSE mirror nothing
  reads, and go-media server mode has zero callers (go_media_client.py
  was dead code; FFmpeg runs in-process).
- **Decision:** New `tools/go-studio/` — one binary hosting all five
  legacy listeners on their original ports and routes, so every caller
  (go_*_client.py, ports.json URLs, port_manager, sse/handler.py
  broadcasts, GoServicesCard) works unchanged. net/http ServeMux
  replaces gin; per-listener port env vars preserved
  (GO_DASHBOARD_PORT etc.). All listeners now bind 127.0.0.1
  (gateway/media previously bound all interfaces — tightened to match
  the loopback sidecar contract). manage-servers.ps1/start-services.ps1
  launch `go-studio`; the five legacy service entries remain for
  status/stop of pre-consolidation binaries. The old tools/go-*/ sources
  stay in-tree as reference until go-studio proves out.
- **Files:** `tools/go-studio/{main,shared,dashboard,media,worker,
  gateway,ports}.go` (new), `tools/go-studio/main_test.go`,
  `scripts/{manage-servers,start-services,check-ports}.ps1`,
  `bin/go-studio.exe`.
- **Consequences:** 5 processes -> 1, ~500 lines of duplicated
  boilerplate -> shared helpers, one binary to build/ship. Port-level
  contracts unchanged, so no Python/frontend migration was needed.
  Follow-ups (not done): rebuild media jobs as a persistent queue
  (claim/heartbeat/retry per industry pattern), decide whether
  go-dashboard's write-only mirror and go-media's unused server mode
  should be deleted outright.

### D71 - Shared GPU work lane serializes all VRAM-heavy entry points (2026-11-06)

- **Status:** Decided
- **Context:** The job queue already runs serially, but several
  user-facing endpoints bypass it and call GPU services directly:
  stem separation (Demucs), 3D generation (Hunyuan3D), music generation
  (ACE-Step adapters), transcription (faster-whisper CUDA), and vision
  analysis (Ollama vision models). Any of these could overlap a running
  queue job and OOM the 8 GB GTX 1070 Ti. Source separation had its own
  private serial queue, but that only serialized separation against
  itself.
- **Decision:** One process-wide `asyncio.Lock` on `VRAMManager`
  (`work_lane(label)` async context manager) is the single exclusion
  domain for VRAM-heavy work. Acquired at entry boundaries only -
  never inside services - so there are no nested-lock deadlocks:
  - `JobProcessor._process_job` holds it for the whole handler run,
    acquired BEFORE the job is marked RUNNING so a job waiting on the
    lane stays QUEUED (reaper-safe, honest UI status).
  - `source_separation._queue_worker` holds it around `_run_separation`,
    covering every separation regardless of entry point.
  - Endpoints hold it around their service call: `/api/3d/generate*`,
    `/api/music-gen/generate`, `/api/audio/transcribe` (also moved to
    `asyncio.to_thread` - the sync faster-whisper call was blocking the
    event loop), `/api/vision` (via `_vision_chat_with_fallback`,
    covering /ocr, /chart, /analyze-visualizer).
  - Lane state (`held`/`holder`/`waiters`) is exposed in
    `vram_manager.get_status()` for diagnostics.
- **Excluded deliberately:** interactive LLM chat/generate endpoints
  (agent chat, analyze-track*) stay outside the lane - blocking chat
  behind a 20-minute render is worse than the small OOM window, and
  `vram_manager`'s offload logic already manages Ollama residency.
  CPU-only media work (ffmpeg extract/trim, enhance-stems DSP,
  mastering) is not VRAM-bound and stays unlaned.
- **Files:** `services/vram_manager.py` (lane + status),
  `queue/processor.py`, `services/source_separation.py`,
  `api/{gen3d,music_gen,transcription,vision}.py`,
  `tests/test_gpu_work_lane.py`.
- **Consequences:** At most one VRAM-heavy operation runs at a time,
  whether it arrived via the job queue or a direct endpoint call.
  Trade-off: a queued job can wait behind a long inline operation
  (e.g. transcription), and vice versa - acceptable on a single-user
  local studio. Follow-up if wanted: surface lane waiters in the
  frontend jobs panel.

### D72 - Recover jobs stranded in RETRYING across restarts (2026-11-06)

- **Status:** Decided
- **Context:** RETRYING is a transient in-process state - the processor
  sets it, sleeps out the exponential backoff in memory, then flips the
  job to QUEUED. A restart orphans every job that was mid-backoff: the
  process loop only reads QUEUED, so nothing ever transitions it again.
  Live symptom: 21 `image_generation` jobs (all `params={}`, hence
  unrecoverable anyway) sat in RETRYING for days, inflating
  `active_jobs` to 21 while `is_healthy` reported true. The existing
  recovery only handled RUNNING (stale reaper) and QUEUED/RUNNING
  (unrunnable quarantine) - RETRYING fell through both.
- **Decision:** `QueueManager.recover_stranded_retrying_jobs()` runs in
  `reload_from_db` after the unrunnable quarantine. Runnable jobs with
  retry budget left return to QUEUED (downtime already exceeded any
  backoff); exhausted ones are dead-lettered; unrunnable ones are left
  for the quarantine sweep, which now also covers RETRYING.
- **Files:** `queue/manager.py`, `tests/test_queue_stale_recovery.py`.
- **Consequences:** No job can be stranded in RETRYING across a restart.
  The 21 live zombies were dead-lettered automatically on the reload
  that shipped this fix (retrying 21 -> 0, dead 6 -> 27).

### D73 - Eliminate retrieval import cycle by moving doc scanner into service layer (2026-11-06)

- **Status:** Decided
- **Context:** `services.retrieval_service.compute_content_hash()` deferred-imported
  `_scan_docs_for_indexing` from `api.retrieval`, while `api.retrieval` imports
  from `services.retrieval_service` — an import cycle plus a layer inversion
  (services -> api), violating the api -> services -> adapters rule (D32). The
  deferred import also left `compute_content_hash()` calling an `async` function
  without `await`, a latent coroutine bug.
- **Decision:** Moved `_scan_docs_for_indexing` plus `DOCS_ROOT`/`VAULT_ROOT` into
  `services/retrieval_service.py` (made sync; it performs no awaits).
  `api/retrieval.py` now imports it from the service layer (allowed direction)
  and removed the deferred import so `compute_content_hash()` calls it directly.
- **Files:** `app/api/retrieval.py`, `app/services/retrieval_service.py`
- **Consequences:** `check-import-cycles.py` reports no cycles or layer
  inversions; 44 retrieval tests pass; `ruff check` clean.

### D74 - Split health into liveness (/healthz) and readiness (/readyz); convert ComfyUI workflows to API format (2026-11-06)

- **Status:** Decided
- **Context:** The single `/api/health` endpoint conflated liveness (process
  alive) with readiness (dependencies reachable). Orchestrators and load
  balancers need distinct endpoints: `/healthz` for fast liveness probes that
  never call external services, `/readyz` for gating traffic during deploys
  after verifying DB, ComfyUI, and Ollama are reachable. Separately, the
  ComfyUI workflow JSONs under `config/comfyui/workflows/` were in ComfyUI's
  editor format (`nodes` array + `position` + `connections`), which ComfyUI's
  `/prompt` endpoint rejects — they must be API format (flat node map keyed by
  ID, `class_type`, connections embedded in `inputs`) to be submit-able.
- **Decision:** Added `GET /api/health/healthz` (liveness: timestamp only, no
  external calls) and `GET /api/health/readyz` (readiness: checks database,
  ComfyUI adapter, Ollama adapter; returns 200/503). Converted
  `stem_mixer_preview.json`, `music_video_scene.json`, and
  `audio_reactive_visualizer.json` from editor format to ComfyUI API format,
  tagged with `"format": "comfyui_api"`.
- **Files:** `app/api/health.py`, `config/comfyui/workflows/{stem_mixer_preview,music_video_scene,audio_reactive_visualizer}.json`
- **Consequences:** Zero-downtime deploys can gate on `/readyz`; load balancers
  can use `/healthz` for fast liveness. ComfyUI workflow JSONs are now directly
  submit-able to `POST /prompt`. `check-import-cycles.py` clean; ruff clean;
  ESLint 0 errors; all 3 workflow JSONs valid.

### D75 - Backend timeout guards + TanStack Query server state (2026-11-06)

- **Status:** Decided
- **Context:** ComfyUI and Ollama calls used per-request `aiohttp.ClientTimeout`
  but lacked an outer deadline, so a wedged worker could hang the caller
  indefinitely. The frontend hand-rolled polling intervals in Zustand stores
  (healthStore polls VRAM every 15s, ComfyUI every 30s) with no caching,
  deduping, or background refetching for server data.
- **Decision:** Added `asyncio.timeout(timeout)` wrappers around every ComfyUI
  and Ollama client call in `app/core/comfyui_client.py` and
  `app/core/ollama_client.py`, in addition to the existing per-request
  `aiohttp.ClientTimeout`. Added TanStack Query v5 to the frontend
  (`services/queryClient.ts`, `QueryProvider` in `main.tsx`, `useHealthQuery`
  in `services/api/health.ts`) as the server-state layer, complementing Zustand
  (which retains client/UI state and SSE/granular polling).
- **Files:** `app/core/comfyui_client.py`, `app/core/ollama_client.py`,
  `packages/frontend/src/services/queryClient.ts`,
  `packages/frontend/src/main.tsx`,
  `packages/frontend/src/services/api/health.ts`,
  `packages/frontend/package.json`
- **Consequences:** No caller can hang indefinitely on ComfyUI/Ollama.
  TanStack Query provides caching, deduping, retry, and background refetching
  for server data. `tsc -b` clean; `ruff check` clean; ESLint 0 errors.

### D76 — Nuked-OPN2 cycle-accurate YM2612 FM synthesis with EG state machine fixes (2026-11-07)

- **Status:** Decided
- **Context:** The behavioral FM synthesizer in `packages/backend/app/api/chiptune.py` was a
  simplified algorithmic approximation. For hardware-accurate Genesis/Mega Drive
  sound, we integrated the die-shot-based Nuked-OPN2 emulator (v1.0.12,
  `tools/nuked-opn2/`). Two critical bugs in the upstream EG state machine
  prevented the first key-on after reset from producing proper attack:
  1. Missing attack increment on state transition (ym3438.c:636-648) — when
     `kon_event` transitioned from release→attack, the code only computed
     attack increment if already in attack state. First key-on after reset
     (state=release) got `inc=0` → level stayed at 0x3ff (silence).
  2. AR=15 not mapped to instant attack (ym3438.c:776-780) — Real YM2612:
     AR=15 = instant attack (0 samples). Emulator: AR=15 → rate=30 → slow
     attack (~hundreds of ms). `eg_ratemax` only triggered for rate≥62.
- **Decision:** (1) Patched upstream in `tools/nuked-opn2/ym3438.c`: compute
  attack increment on ANY transition to attack state, not just attack→attack;
  map AR=15 (0x0F) → rate=0x3F (max) for instant attack. (2) Built Python C
  extension (`tools/chip-bindings/nuked-opn2/nuked_opn2_module.c`) exposing
  `write_register()`, `generate()`, `clock()`, `propagate()`, `read_test_pin()`.
  (3) Added `core` field to `SystemSpec` in `chiptune_hardware.py` with
  `"nuked-opn2"` as default for Genesis. (4) Created adapter pattern in
  `packages/backend/app/adapters/chips/` for maintainability. (5) Removed
  workaround dummy prime cycle from `_render_fm_nuked_opn2()` — first key-on
  now works correctly.
- **Files:** `tools/nuked-opn2/` (source + C extension), `packages/backend/app/api/chiptune.py`
  (adapter-based renderer), `packages/backend/app/core/chiptune_hardware.py`
  (core field), `packages/backend/app/adapters/chips/nuked_opn2.py`,
  `packages/backend/app/adapters/chips/__init__.py`
- **Consequences:** First key-on after reset now produces full FM synthesis
  with instant attack (peak=29162/32767 vs previous 384 DC bias). Genesis
  render via `core="nuked-opn2"` matches real YM2612 hardware. Adapter pattern
  isolates project from upstream API changes; `vendor.py` fetches exact
  upstream versions.

### D77 — Chip emulator adapter pattern for maintainable upstream integration (2026-11-07)

- **Status:** Decided
- **Context:** Six cycle-accurate chip emulators were integrated as Python C
  extensions (Nuked-OPN2, Nuked-OPM, Nuked-OPL3, reSIDfp, snes-spc, SameBoy
  placeholder). Each has different APIs, build systems, and version
  lifecycles. Direct coupling would make upstream updates painful and risk
  breaking the project when upstream APIs change.
- **Decision:** Adapter pattern in `packages/backend/app/adapters/chips/`:
  - Base `ChipAdapter` class with unified interface: `write_register()`,
    `generate()`, `clock()`, `propagate()`, `reset()`, `initialize()`.
  - `AdapterRegistry` maps system names → adapter classes, handles lazy
    instantiation and sample-rate caching.
  - Per-core adapters: `nuked_opn2.py`, `nuked_opm.py`, `nuked_opl3.py`,
    `residfp.py`, `snes_spc.py`, `sameboy.py` (placeholder).
  - `versions.py` pins exact upstream repos/commits.
  - `vendor.py` script fetches/vendors exact upstream versions into `tools/`.
  - Render pipeline uses `get_adapter(system_name)` — missing adapters return
    `None` → graceful fallback to behavioral synthesis.
- **Files:** `packages/backend/app/adapters/chips/` (new package)
- **Consequences:** Maintainer workflow: `python vendor.py --all --force`
  updates all cores to pinned upstream versions; project code unchanged.
  Graceful degradation when optional cores fail to load. Clear separation
  between project logic and upstream emulator APIs.

### D78 — Promote all type-aware ESLint rules from warn to error after T-LINT-01 zero-warning sweep (2026-11-08)

- **Status:** Decided
- **Context:** The db2110ca API-layer rewrite era left ~2,559 ESLint
  warnings across packages/frontend/src. The rules that caught them
  (no-unsafe-*, no-unnecessary-condition, no-misused-promises, …) were
  configured as `warn` "while the codebase is gradually brought into
  compliance" — so regressions could reaccumulate silently forever.
- **Decision:** Six parallel subagents eliminated every warning by root
  cause (typed fetch/JSON/SSE boundaries, honest optionals, dead-check
  removal, promise hygiene; zero new eslint-disable). With src at
  0 errors / 0 warnings, all 41 type-aware/stylistic rules in
  eslint.config.js were promoted `warn` → `error`, so any regression
  now fails the lint gate instead of re-growing the debt. The scoped
  `no-explicit-any: off` carve-out for three-js-studio/visualizer
  remains (legitimate untyped shader/WebGL data).
- **Files:** packages/frontend/eslint.config.js,
  packages/frontend/src/** (sweep), docs/plans/tasks/
  platform-and-workflow.md (T-LINT-01)
- **Consequences:** Lint gate now enforces the clean baseline — new
  unsafe-any/misused-promise/unnecessary-condition code cannot land.
  Cost: stylistic rules (array-type, consistent-type-definitions,
  prefer-includes, unified-signatures, …) are also errors; agents
  touching frontend must run `eslint --fix` habits or fix by hand.
  Verified: eslint src = 0 problems, type-check = 0 errors,
  vitest = 979/979.

### D79 — NSFW is a per-item tag plus a server-enforced visibility gate (2026-11-20)

- **Status:** Decided
- **Context:** The home page's Recent Videos and the library lists could
  surface explicit thumbnails on first paint, and the owner shows this
  frontend to other people. Two flag shapes were possible: a boolean `nsfw`
  column, or the per-item **tags array that already exists**
  (`media_tags` / `media_item_tags`, keyed by `relative_path`, with CRUD under
  `/api/media-library` and a tag editor already in the detail modal).
- **Decision:** The flag is the existing `nsfw` **tag** — no schema change and
  no second store of item metadata. Flagged items are excluded from every
  general list **server-side** and permanently, whether or not the owner has
  turned NSFW display on; `show_nsfw` (`config/settings.json`, default
  **false**) governs only whether the dedicated `/nsfw` section is served and
  whether its nav entry exists. Client-only hiding was rejected: it leaves the
  items and their thumbnails on the wire, which is the whole problem. Flagging
  is manual by design — no classification, no content scanning, no bulk edit.
- **Files:** packages/backend/app/core/nsfw.py,
  packages/backend/app/api/outputs_scanner.py (`visible_outputs()`),
  packages/backend/app/api/outputs_endpoints.py,
  packages/backend/app/api/media_library.py, config/settings.json,
  packages/frontend/src/features/media-library/NsfwLibrary.tsx,
  packages/frontend/src/state/nsfwStore.ts,
  packages/frontend/src/features/settings/Settings.tsx.
- **Consequences:** Any new *general* list endpoint must go through
  `visible_outputs()`, or flagged items leak through it — that choke point is
  the enforcement mechanism, not the route. `GET /api/outputs/nsfw` is the
  only route that returns flagged items, and it answers `[]` while the gate is
  off. The gate is only as complete as the owner's flagging (manual by
  decision), and the `nsfw` tag is withheld from the tag list while off so a
  filter chip cannot advertise the section. Nothing on disk changes: no file
  is moved, renamed, re-encoded or deleted. Verified by 8 pytest cases
  (`tests/test_nsfw_gate.py`) and 17 live API checks; see T-LIB-11.

### D80 — One canonical skill set for every agent host, repo and home (2026-11-21)

- **Status:** Decided
- **Context:** Skills were split across two unrelated trees with almost no
  overlap. About 40 lived in the repo (`.claude/skills/`, mirrored to
  `.kilo/`, `.devin/`, `.agents/`) and were visible only to agents launched
  inside the repo. About 20 lived only at user level (`~/.claude`, `~/.codex`,
  `~/.gemini`, `~/.copilot`, `~/.continue`, `~/.factory`, `~/.openclaw`,
  `~/.kilocode`, `~/.codeium/windsurf`) and were visible only to agents
  launched from the home directory. Six skills appeared in both. Which skills
  an agent could load therefore depended on where it happened to be started,
  and the same skill existed in several versions (`.codex` held a stale,
  smaller `hyperframes` and `media-use`).
- **Decision:** One canonical set in `.claude/skills/` (now 52 skills), owned
  by the repo and version-controlled. Two sync commands propagate it and two
  gates enforce it: `tools/util/sync-skill-mirrors.py` writes the repo mirrors
  (`.kilo/`, `.devin/`, `.agents/`, plus the deliberate `packages/frontend/`
  Remotion subset) and `tools/util/sync-user-skills.py` writes every home-level
  host. `tools/validation/check-skill-mirrors.py` and `tools/util/sync-user-skills.py --check`
  both run as hard checks in `tools/check-all.py`. Copy rule is newest-wins:
  a host copy newer than canonical is adopted into canonical rather than
  silently overwritten. Host-local skills that are not canonical
  (`.codex`'s `.system` / `codex-primary-runtime`, `.copilot`'s
  `browseros-neo`) are left untouched — they are host features, not shared
  skills.
- **Files:** .claude/skills/ (12 promoted: hyperframes x9, media-use,
  game-development, frontend-design), tools/util/sync-user-skills.py (new),
  tools/util/sync-skill-mirrors.py, tools/validation/check-skill-mirrors.py,
  tools/check-all.py, AGENTS.md.
- **Consequences:** Adding or changing a skill is now two commands and no hand
  copying; `check-all.py` fails if any mirror drifts, and it was verified to
  fail on an injected mismatch (exit 1) and to repair to zero. The frontend
  keeps its deliberate Remotion-only subset, so an agent launched inside
  `packages/frontend` still sees only what is relevant there. The home-level
  sync is machine-local and never committed — a fresh machine runs
  `python tools/util/sync-user-skills.py` once. See T-AGT-14.

### D81 — Ollama 0.40.17: tools are validated against capabilities, tool schema keywords survive (2026-11-21)

- **Status:** Decided
- **Context:** The local server and CLI were upgraded to **0.40.17**
  (verified live 2026-11-21: `GET /api/version` returns
  `{"version":"0.40.17"}`; 15 models, 5 of them `:cloud` proxies).
  Two changes in this release touch this repo's Ollama surface, and both
  were characterised against the running server rather than read from
  the changelog (D22):
  (a) `/api/chat` now **validates `tools` against the model's advertised
  capabilities**. Sending tools to a model whose `/api/show`
  `capabilities` lack `tools` returns HTTP 400
  `<model> does not support tools` instead of silently ignoring the
  definitions. Measured: `moondream:latest` (caps: completion, vision)
  → 400 `registry.ollama.ai/library/moondream:latest does not support
  tools`; `qwen3.5:4b` (caps include tools) → 200 with a parsed
  `tool_calls`.
  (b) Tool-parameter JSON-Schema keywords Ollama does not model are now
  **preserved and reach the model** instead of being dropped at unmarshal
  time (upstream #17142). Measured: a parameter carrying
  `minimum: 0 / maximum: 11 / default: 5` was described back correctly by
  the model, which then rejected `99` as out of range. Before this, those
  bounds never reached the model and had to be duplicated into the
  parameter description.
- **Decision:** Adopt by upgrade, plus two tool fixes. The backend is
  already correct on (a): `ollama_adapter._supports_tools` gates tools on
  `is_tool_capable_model()` and logs when it strips them, so the new 400
  path is unreachable from the app. Two **callers** were not correct,
  because both selected the smallest local text model — `moondream`,
  which is vision-only — and then sent `tools` to it:
  `tools/util/probe-ollama.py` (a working characterization script became a
  traceback) and `packages/backend/tests/test_ollama_live.py`
  (`test_tool_call_arguments_arrive_as_a_dict` failed with HTTP 400; the
  other nine live tests were unaffected). Both now select the smallest
  local model whose `capabilities` include `tools` (`llama3.2:3b` here);
  the probe additionally records a 400 as a finding rather than raising.
  No adapter, route, or schema change is required; (b) is a strict
  improvement that needs no caller change.
- **Files:** tools/util/probe-ollama.py (capability-aware tool probe, `post_or_report`),
  packages/backend/tests/test_ollama_live.py (`tool_model` fixture),
  config/hardware-profile.json (`_ollama_0.40_notes.notes_0.40_17`),
  packages/backend/app/core/ollama_client.py (0.40.17 compatibility note),
  docs/architecture/provider-notes.md (Ollama section),
  .claude/skills/ollama-model-ops/SKILL.md (+ mirrors).
- **Consequences:** Any caller that attaches `tools` must check
  `capabilities` first — the server enforces it now, so this is a 400
  rather than a silent no-op. A test or script that picks "the smallest
  local model" is not good enough on this host: the smallest is vision-only
  (`moondream`), so anything exercising tools must filter on the `tools`
  capability explicitly. Tool schemas may now carry numeric and
  string bounds directly; the old workaround of restating every constraint
  in the parameter description is redundant and can drift. The 0.40.14
  sampler note stands (this repo calls native `/api/chat` and
  `/api/generate`, never the OpenAI-compatible routes). Re-run
  `tools/util/probe-ollama.py` after the next upgrade; it is the record of what
  the server actually serves. No model re-pulls: same GGUF quants,
  `details.runner` still `ggml`/`llamacpp`.

### D82 — Never flip a text file's line endings; write through `tools/_ioutil.write_text_like()` (2026-11-21)

- **Status:** Decided
- **Context:** `Path.write_text()` on Windows is not a byte-preserving write.
  Text-mode I/O applies universal-newline translation, so every `"\n"` in the
  string becomes `"\r\n"` on disk. Measured here (Python 3.11, win32)::

      Path("t.txt").write_text("a\nb\n", encoding="utf-8")
      # -> b'a\r\nb\r\n'

  This repo is ~89% LF (3,634 of 4,078 tracked text files) but 418 files are
  CRLF and 21 are mixed, because different agents' editors disagree and
  `.gitattributes` pinned LF for only three directories. When a tool rewrote a
  CRLF-stored or mixed file, git reported **every line as changed**: a 41-line
  append to `docs/plans/tasks/local-models-and-vision-loop.md` rendered as 795
  changed lines, and six files had to be repaired by hand before the
  2026-11-21 commits could land. `.gitattributes` already recorded the same
  failure in commit `22ff3d5` (234 added / 234 deleted for a 20-line edit).
  No gate caught any of it: `check-text-encoding.py` validates UTF-8 and never
  looks at `\r`, `validate-knowledge-tags.py` checks CRLF only under
  `docs/knowledge-library/`, and `check-banned-chars.py` does not inspect CR.

  The same audit found 24 tools calling `write_text`, 9 of which already passed
  `newline="\n"` as a local workaround. That fixes LF files but is wrong for
  the 418 CRLF ones, and it has to be remembered at every new call site.
- **Decision:** Make the correct behaviour the default rather than a per-call
  convention. `tools/_ioutil.write_text_like(path, text)` detects the file's
  **dominant** style (majority wins for mixed files, since a lone stray line is
  drift rather than the style) and writes bytes directly. `tools/check-line-
  endings.py` is a new hard gate in `check-all.py`: for each text file that
  differs from HEAD it compares dominant styles and fails on a flip, with
  `--fix` restoring HEAD's bytes. Only *changed* files are checked, so the 418
  existing CRLF files are left alone — re-normalising the tree would touch 4,534
  files and belongs in its own commit, not as a side effect of an unrelated one.
  `.gitattributes` now also pins `docs/plans/tasks/*.md` to LF: the task ledgers
  are the one file class every agent writes to, and the census found 3 of the
  21 mixed-EOL files there.
- **Files:** tools/_ioutil.py (new), tools/validation/check-line-endings.py (new),
  tools/check-all.py (gate registration), tools/combine_hook.py (now uses the
  helper **and** gained a `main()` guard — importing it previously executed the
  codegen and rewrote a tracked file), tools/validation/check-docs-map.py,
  tools/util/verify-nesting-gate.py, .gitattributes, AGENTS.md.
- **Consequences:** A flip is a defect and fails the docs gate; a CRLF file is
  merely a CRLF file and is not. Tools that rewrite tracked text import
  `write_text_like` instead of calling `write_text`. The three mixed task
  ledgers were normalised to LF as a one-time fix (pure EOL, zero content
  change, verified with `git diff --ignore-cr-at-eol`). The gate was verified
  to catch a flip in both directions and to repair to a byte-perfect restore
  when only the endings changed, and to produce a minimal (2-line) diff when
  the edit also changed content.

### D83 — Stated facts in AGENTS.md are checked, not trusted (2026-11-21)

- **Status:** Decided
- **Context:** AGENTS.md is loaded into **every request from every agent**, so a
  wrong fact in it is not cosmetic: it is paid on each turn and it misdirects
  whoever trusts it. A stale number does not merely misinform, it costs a tool
  call to discover the truth and several more to recover from acting on it.

  An audit on 2026-11-21 found three such facts. The docs-tree sentence claimed
  "197 markdown files across 13 directories" when the real values were **293
  across 27** — an agent trusting the number would believe its search was
  exhaustive after finding 197. The model inventory table was missing
  `hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0` entirely: a 4.7 GB local model
  on disk, absent from the one file an agent reads before choosing a model, so a
  reasonable agent would conclude it did not exist and try to pull it. The same
  table carried two duplicate pairs (`gemma4:e2b-it-qat` and `llama3.2:3b` each
  listed twice), the signature of a hand-edited table that had drifted.

  AGENTS.md already carried the principle for a different count — "count lives
  in `knowledge-tracker.md`, not here (R3)" — but nothing enforced it, so the
  same class of defect kept reappearing.

- **Decision:** Fix the three facts, then make the class checkable.
  `tools/validation/check-doc-facts.py` is a new hard gate in `check-all.py`. It verifies
  only claims that can be checked mechanically, so it cannot cry wolf: the
  doc-tree numbers against a live count (approximate claims like "~290" are
  allowed a 10% tolerance, because the point is to catch an order-of-magnitude
  drift, not to demand an exact number that goes stale again next commit), and
  the model table against `ollama list` in both directions — every documented
  model must exist, and every **local** model on disk must be documented (cloud
  proxies are exempt, since they are documented in a separate list). It also
  fails on duplicate table rows. `ollama list` is skipped when the binary is
  absent, so the doc-count checks still run on a machine without Ollama.

  The docs-tree number in AGENTS.md is now deliberately approximate with the
  reason stated inline and a command to recount it, so the next drift is a
  one-line fix rather than an investigation.

- **Files:** tools/validation/check-doc-facts.py (new), tools/check-all.py (gate
  registration), AGENTS.md (stale count, model table rebuilt, missing models
  added), docs/knowledge-library/ai/custom-agent-design.md (broken relative link).
- **Consequences:** A wrong fact in AGENTS.md now fails the docs gate instead of
  costing a downstream agent a discovery cycle. The gate runs in ~0.3 s. Adding a
  model means adding a row, or the gate says so. Verified by reintroducing each
  of the three original defects: the stale count and the missing Bonsai row both
  fail with exit 1 and name the fix; a duplicate row inside the table is caught.
  An out-of-table append is not caught, because the parser scopes to the table
  block — a duplicate outside it is not a duplicate row.

### D84 — AGENTS.md stays a router, not a library (2026-11-21)

- **Status:** Decided
- **Context:** AGENTS.md is loaded into every request from every agent, so its
  size is a per-turn cost paid by all of them. It had grown to 981 lines / 58,713
  bytes (~14.2k tokens) against the 200-line guidance from the Nov-2026
  efficiency research (LeanOps; the VS Code team's AGENTS.md work). Most of that
  bulk was reference material that is needed only when working in a specific
  area: the retrieval/embedding cookbook (109 lines, unique to AGENTS.md) and the
  local model inventory with its VRAM budget tables (149 lines, changing whenever
  a model is pulled or pruned).

  D83 established that wrong facts in this file are checked; D84 addresses the
  other half of the cost - the file being large in the first place. The two
  concerns compound: a 14k-token file is both expensive and more likely to carry
  something stale, because nobody reads all of it when making an edit.

- **Decision:** Keep in AGENTS.md only what an agent needs to *decide*, and move
  what it needs to *look up*. The retrieval cookbook and the model inventory moved
  to `docs/agents/`. Each section in AGENTS.md keeps its load-bearing rules plus a
  pointer: the "nothing leaves the machine" and "Ollama must be running" rules for
  retrieval, and the three rules that are expensive to violate (never download
  without verifying, one heavy model at a time, embeddings are cheap) for models.
  A compact `### Services` block keeps the six `scripts/*.ps1` references that
  `tools/validation/check-repo-layout.py` extracts from this file as its source of truth.

  `tools/validation/check-doc-facts.py` now follows the pointer: it reads the model table
  from `docs/agents/local-model-inventory.md` when AGENTS.md defers to it, and
  reports a missing table or a broken pointer as a failure rather than silently
  skipping the check.

  Result: 58,713 -> 46,312 bytes (981 -> 771 lines), ~14.2k -> ~11.2k tokens,
  a **21% reduction / ~3.0k tokens per request**. Verified line-by-line that all
  749 original content lines still exist, either in AGENTS.md or in a new doc -
  the reflow moved text, it did not delete any.

- **Files:** AGENTS.md, docs/agents/retrieval-cookbook.md (new),
  docs/agents/local-model-inventory.md (new), tools/validation/check-doc-facts.py,
  docs/README.md.
- **Consequences:** An agent that needs the retrieval API or the VRAM budget reads
  one extra file, but only when it needs it - the common case (decide what to do,
  not how to embed) got 3k tokens cheaper. The model inventory is now verified in
  its new home rather than in AGENTS.md, so a model added to `ollama list` still
  fails the gate until it is documented. Adding a section to AGENTS.md is now
  something to justify: if it is reference material, it belongs in `docs/agents/`.

### D85 — Ollama 0.40.18: engine-level bumps only, no API surface change (2026-11-24)

- **Status:** Decided
- **Context:** The local server and CLI were upgraded to **0.40.18**
  (released 2026-11-24; verified live: `GET /api/version` returns
  `{"version":"0.40.18"}`). The upstream delta is entirely engine-level:
  llama.cpp bumped to b12651 with jetpack5 support removed (embedded
  Linux path, irrelevant on Windows), MLX runner tensor-helper sharing
  and Inkling 2 decode/prefill work (Apple-Silicon path — this build
  reports `details.runner` `ggml`/`llamacpp`). No endpoint, field, or
  capability change. Characterised against the live server rather than
  the changelog (D22): `tools/util/probe-ollama.py` exits 0 (capability
  list, `think=false` chat, tool-call round-trip via `llama3.2:3b`,
  404/empty-message handling all unchanged) and
  `packages/backend/tests/test_ollama_live.py` passes 10/10.
- **Decision:** Adopt by upgrade; documentation and compatibility notes
  only, no code change. The 0.40.17 rules stand verbatim: `tools` on a
  model without the capability is still HTTP 400 (the probe still
  reroutes to `llama3.2:3b`), schema keywords still reach the model,
  and the 0.40.14 sampler note still does not apply (this repo calls
  native `/api/chat` and `/api/generate`, never the OpenAI-compatible
  routes).
- **Files:** CHANGELOG.md, config/hardware-profile.json
  (`_ollama_0.40_notes.notes_0.40_18`),
  packages/backend/app/core/ollama_client.py +
  packages/backend/app/adapters/ollama_adapter.py (0.40.18 notes),
  docs/architecture/provider-notes.md, docs/setup/SYSTEM_REQUIREMENTS.md,
  .claude/skills/ollama-model-ops/SKILL.md (+ mirrors),
  docs/plans/tasks/local-models-and-vision-loop.md (T-MOD-14).
- **Consequences:** None for callers — the integration surface is
  identical to 0.40.17. Re-run `tools/util/probe-ollama.py` after the next
  upgrade; it remains the record of what the server actually serves.

### D86 — TypeScript 7 side-by-side: typescript6 API alias + @typescript/native tsc (2026-11-26)

- **Status:** Decided
- **Context:** TypeScript 7.0 (the Go native port) ships **no
  programmatic API**, and typescript-eslint 8.x peer-caps `typescript`
  at `>=4.8.4 <6.1.0` and crashes at import time on TS7
  (`ts.Extension` is undefined). Microsoft's documented bridge is a
  side-by-side install: keep the `typescript` name on the TS6 API and
  take the TS7 `tsc` binary from an alias.
- **Decision:** In `pnpm-workspace.yaml` catalog, `typescript` is
  `npm:@typescript/typescript6@^6.0.2` (re-exports the TS6 API that
  typescript-eslint, ts-api-utils and @svgr peer-depend on; provides
  the `tsc6` bin) and `@typescript/native` is `npm:typescript@^7.0.2`
  (provides the `tsc` bin). Packages that run `tsc` (`packages/frontend`,
  `packages/video-editor`) declare `@typescript/native: catalog:` so
  `tsc -b` / `tsc -p` / bare `tsc` resolve to TS7 (~10x faster). TS 7.1+
  may unify this again when a stable API lands.
- **Same-change dep refresh:** remotion family 4.0.541 -> 4.0.547,
  frontend literal remotion pins moved to `catalog:`, vite 8.4.0,
  playwright/@playwright/test 1.65.1, @playwright/mcp 0.0.86,
  eslint 10.15.0, @tanstack/react-query ^5.108.4, node 26.13.1,
  pnpm 12.22.0. Versions inside the 7-day `minimumReleaseAge` gate were
  adopted deliberately with version-scoped excludes.
- **Breaking-change fix:** TS6 `lib.dom.d.ts` now types
  `Navigator.gpu` as required `GPU`; the WebGPU capability probe's
  `!nav.gpu` check tripped `no-unnecessary-condition`. Fixed with
  `Omit<Navigator, "gpu">` so the honest optional typing survives.
- **Files:** pnpm-workspace.yaml, package.json,
  packages/frontend/package.json, packages/video-editor/package.json,
  packages/frontend/src/features/visualizer/webgpu/WebGPURendererDetector.ts,
  tools/validation/check-deps.py (npm:-alias-aware catalog checks + --fix guard).
- **Consequences:** `tsc`/`tsc -b` are now the native compiler; editors
  and API consumers still see TS6. `tools/validation/check-deps.py` resolves
  `npm:` alias specs before comparing versions. Revisit when
  typescript-eslint ships TS7 support (experimental tsgo backend needs
  TS >=7.1 nightly today).

### D87 — go-watcher output/ listener + ffmpeg_tools offload through go-media (2026-11-28)

- **Context:** The T-PLT-16 audit showed two of the five go-studio
  listeners were dormant capacity: go-media (:3848) had a complete async
  job API but zero callers (all FFmpeg work ran as Python subprocesses),
  and nothing in the backend noticed files landing in `output/` except
  the 30 s listing-cache TTL — renders finishing on disk or external drops
  stayed invisible until a remount or poll.
- **Decision:** Activate both inside the existing single-binary model.
  (1) `media.go` gained a synchronous `POST /run` API (probe, loudness,
  waveform, thumbnail) that mirrors `ffmpeg_tools.py`'s subprocess calls
  — same timeouts, same ebur128 stderr-tail parse contract, waveform
  peaks bucketed in Go so PCM never crosses HTTP — behind the same
  4-slot semaphore as async jobs. `ffmpeg_tools.py` prefers it via a
  30 s-cached `media_available()` probe and falls back to the in-process
  path on any failure, so the sidecar is an accelerator, never a
  dependency. (2) New `watcher.go` listener on :3852 runs fsnotify
  recursively over `<PROJECT_ROOT>/output`, debounces per path, and only
  reports once file size is stable (~30 s ceiling for large renders).
  Its filter mirrors the library scanner (`_SCAN_EXCLUDE_DIRS`,
  `_FRAME_SEQ_RE`, `get_file_type` extensions, temp suffixes) so log
  churn and pipeline intermediates never trigger refetches. Settled
  events POST absolute paths to `POST /api/outputs/watch-event`, which
  validates the path is under `output_dir`, invalidates the listing
  cache, and broadcasts `outputs_changed` over SSE; `useMediaFiles`
  refetches on that event (2 s debounce).
- **Files:** tools/go-studio/{watcher.go (new), media.go, main.go,
  shared.go, go.mod, go.sum, README.md},
  packages/backend/app/services/{go_media_client.py, ffmpeg_tools.py},
  packages/backend/app/api/{outputs_endpoints.py, outputs_models.py,
  health.py}, packages/backend/app/core/config.py, config/ports.json,
  packages/frontend/src/features/media-library/hooks/useMediaFiles.ts,
  packages/frontend/src/features/health/{GoServicesCard.tsx,
  HealthPage.tsx}, packages/frontend/src/features/settings/Settings.tsx,
  scripts/manage-servers.ps1 (commit 83a2c1bf, T-PLT-68).
- **Consequences:** Six listeners on one process; only worker and
  gateway remain hard requirements — media and watcher degrade to the
  Python paths. The async `/process` job API stays reserved. Live
  verified: file drop -> watcher event -> backend 200 -> SSE nudge;
  non-library files filtered; `/run` probe returns ffprobe JSON;
  `probe_media` takes the Go path.

### D88 — go-mcp: native MCP tool server as seventh go-studio listener (2026-11-28)

- **Context:** go-studio's capabilities (ffprobe/ffmpeg ops, port checks,
  fleet health, library listing) were only reachable through the Python
  backend or raw HTTP. MCP-capable agent hosts (OpenCode, Kilo, Claude
  Code, Devin) had no direct way to call them — every agent tool call
  would have needed a bespoke bridge like the Node/Python MCP servers in
  `tools/mcp/`. The official Go SDK (`modelcontextprotocol/go-sdk`
  v1.8.x) now supports the 2026-07-28 spec's stateless streamable HTTP
  transport, making a native server practical.
- **Decision:** Seventh listener, `mcp.go` on :3853 (`GO_MCP_PORT`
  override). `mcp.NewStreamableHTTPHandler` with `Stateless: true` and
  `JSONResponse: true` — no session tracking, plain `application/json`
  responses, GET/DELETE return 405. Six tools, all ASCII-clean:
  `studio_status` (fans out to every listener's `/api/health` plus the
  backend `/api/health/ping`), `list_media` (walks `output/` applying
  the same filter tables as `watcher.go`/`outputs_scanner.py`),
  `media_probe` / `media_waveform` / `media_loudness` (reuse `runOp` —
  the same ffmpeg path `ffmpeg_tools.py` offloads to), `port_check`
  (TCP dial via `isPortInUse`). Paths accept absolute or
  output-relative. No auth — loopback bind only, consistent with the
  other six listeners. Client configs added for the hosts in use:
  Devin (`%APPDATA%\devin\mcp_config.json`, `"url"` entry), Kilo
  (`.kilo/kilo.jsonc`, `"type": "remote"`), Cline (`~/.cline/mcp.json`,
  `"type": "streamableHttp"`) — all pointing at
  `http://127.0.0.1:3853/mcp`. Other hosts need the equivalent remote
  entry.
- **Files:** tools/go-studio/{mcp.go (new), main.go, go.mod, go.sum,
  README.md}, packages/backend/app/core/config.py (`go_mcp_url`),
  config/ports.json, packages/backend/app/api/health.py,
  packages/frontend/src/features/health/GoServicesCard.tsx,
  packages/frontend/src/services/{portConfig.ts, api/types.ts},
  shared/types.ts.
  Client configs (outside the repo): %APPDATA%\devin\mcp_config.json,
  .kilo/kilo.jsonc (gitignored), ~/.cline/mcp.json.
- **Consequences:** Seven listeners on one process; go-mcp is
  "reserved" tier — functional but with no mandatory callers, and it
  degrades nothing when down. MCP clients MUST send
  `Accept: application/json, text/event-stream` (400 otherwise).
  Verified live: initialize -> tools/list (6 tools) -> tools/call for
  port_check, studio_status, list_media, media_probe, media_loudness.

### D89 — Local model roster refresh: bonsai-2 adopted, granite removed, vision fallback restored (2026-11-29)

- **Context:** The local Ollama roster had drifted from what the
  hardware can actually serve well. `ibm/granite4.2:3b` (added under
  D45 as a lightweight text option) had no pipeline, config, or skill
  referencing it. Prism ML's `bonsai-2` ternary family offered a
  ~9B-class model at 3.2 GB — a size/quality point the fp16 catalog
  never reached on this card. `vision.py` `FALLBACK_MODEL` had been
  `None` since the 2026-10-22 minicpm-v pruning even though
  `qwen3-vl:4b-instruct` had been re-pulled 2026-11-23 for character
  QA.
- **Decision:**
  1. **Pull and verify `bonsai-2:9b` (3.2 GB) and `bonsai-2:4b`
     (1.6 GB).** Both passed Ollama smoke tests (ternary format works
     on Ollama 0.40.18 — the stock-build GGUF warning applied to raw
     files, not the packaged runner). Skill-routing eval
     (`tools/evals/run-skill-routing-evals.py`, 40 cases):
     `bonsai-2:9b` **97.5%** — new best local, ahead of
     llama3.1:8b and Bonsai-27B (both 87.5%); `bonsai-2:4b` 87.5% at
     a third of llama3.1:8b's size. Vision probe PASS; bounded
     scout job PASS (logged to `observed.jsonl`).
  2. **Remove `ibm/granite4.2:3b`** — routing eval 80.0% (perfect
     negatives, weak positives), no references anywhere. Recorded
     as do-not-re-pull in `docs/agents/local-model-inventory.md` and
     `ollama-model-ops` SKILL.md so cloud agents don't re-pull it.
  3. **Wire `bonsai-2:4b` into the audio section-labeling chain**
     (`audio_analysis.py::_section_models`, ahead of `qwen3.5:4b`,
     inside the existing 12 s per-model budget) and **restore
     `FALLBACK_MODEL = "qwen3-vl:4b-instruct"`** in `vision.py` —
     the first vision fallback since minicpm-v's pruning.
  4. **Verify all 8 chat-capable locals** through
     `/api/integrations/ollama/chat` PONG smoke and add them to
     `VERIFIED_WORKING_MODELS` so the `/analyze/ai` picker reflects
     reality. Deliberately excluded: `moondream` (vision-only),
     embeddings, `bonsai-2:2b` (not pulled).
- **Consequences:** bonsai-2:9b is chat/vision-opt-in only — JSON-
  critical paths (storyboard, music prompts, sub-agent) stay on
  `qwen3.5:4b`/`gemma4` until bonsai-2 proves itself on structured
  output (ternary degradation concentrates in long multi-step
  reasoning per independent reviews). D45's granite decision is
  effectively reversed by measurement, not preference.

### D90 — Tailnet addresses are agent-local only (2026-12-09)

- **Context:** The owner's tailnet IPv4/hostname and the cloud agent's
  tailnet IP were hardcoded across tracked code, config and docs
  (Vite allowed-hosts, backend TrustedHost, Pocket TTS bind,
  `config/logging.json` presence matching, API guides). Anyone cloning
  the repo could read them. The `tailscale serve` mappings themselves
  are load-bearing (remote agents reach frontend/backend only over the
  tailnet, ACL-gated, no Funnel) and stay in tailscaled state.
- **Decision:**
  1. **Concrete addresses live only in gitignored `config/local.json`**
     (shape in tracked `config/local.example.json`). Owner's agents on
     this machine read them; a stranger cloning the repo gets
     placeholders only.
  2. **One backend loader** — `app/core/config.py::tailnet_config()` /
     `tailnet_ipv4()` — feeds TrustedHost (`main.py`, loaded before the
     middleware), Pocket (`services/pocket_manager.py`), TTS settings
     (`${TAILSCALE_IPV4}` substitution in `config/tts.json`) and
     presence (`logging.json`'s `${MAYA_CLIENT_IPV4}` placeholder,
     resolved in `logging_settings.py`). Vite and
     `scripts/manage-servers.ps1` read the same file. Fresh clones
     fall back to loopback/no tailnet hosts and still run.
  3. **Enforced by a gate** — `tools/validation/check-no-tailnet.py` (docs gate)
     reads the banned literals from `local.json` at runtime (so the
     checker itself contains none) plus a generic `.ts.net` / CGNAT
     backstop.
  4. **History is a separate, explicit step.** Old commits still carry
     the strings. `tools/rewrite-tailnet-history.py` scrubs them via
     filter-repo `--replace-text`; its dry run (scratch clone) took
     25 commit-touches to 0. Executing it rewrites every descendant
     hash on every branch and force-pushes, so it needs the owner's
     explicit go and a coordinated fleet window (all other clones
     re-clone), with a bundle backup taken first.
     **Executed 2026-12-09** with the owner's go: mirror clone of
     origin scrubbed (25 touches → 0 across all refs), force-pushed
     `main`, `maya-presence-assets`, `orion/verification-lab`; remote
     tips verified identical to the rewritten mirror; this checkout
     moved to the rewritten main and old objects pruned. Pre-rewrite
     bundle kept outside the repo (parent dir,
     `<repo>-pre-tailnet-rewrite.bundle`) — it still contains the old
     strings, so it is owner-local recovery material, never publish
     it. Every other clone must re-clone; stale pre-rewrite branches
     in old clones still carry the strings until they do.
- **Consequences:** Renaming the rig's tailnet device or IP is now a
  one-line `local.json` edit, not a repo-wide search. The ACL template
  shipped as `config/tailscale-acl-muse.example.json` with `<...>`
  placeholders (the filled-in original was removed from tracking).

---

### D91 — A generation is an immutable root; everything after it is a child (2026-12-10)

- **Status:** Decided
- **Context:** A good generation is a non-repeatable asset. Suno v6-mini
  rolls dice on every take and never lands the same way twice — the
  voice, the synth changes, the back half that pays off. Once the owner
  has a keeper he is "pretty much stuck with it": no re-roll reproduces
  that performance. The keeper take (One More Stop V1.2, 2026-12-10) is
  the one copy of that performance that will ever exist, so the
  generation as captured is the asset, not a draft to be overwritten.
- **Decision:** The generation as captured becomes an immutable ROOT, and
  everything done to it — capture, master passes, remixes, edits, video
  cuts — branches off as CHILDREN derived from that root. Quality is
  maximized through the children; the root is never overwritten,
  re-rendered over, or risked. A child that fails costs nothing; the root
  is always there to branch from again.
- **Consequences:** Any feature that touches a generation (mastering,
  remixing, editing, video) must operate on a derived copy and record its
  parent root, so a keeper can always be traced back to the exact take it
  came from. No workflow may mutate the captured root in place. This is
  the lineage shape behind D28 (the studio as post-production for mini
  drafts): the   drafts are the roots, the studio's work is the children.

---

### D92 — Startup waits on readiness, not artificial timers (2026-12-11)

- **Status:** Decided
- **Context:** `Wait-ForPort` capped every service startup at a fixed
  deadline (180s backend/frontend, 300s ComfyUI, 30s zonos3, 15s default).
  The caps served no readiness purpose: a crashed process burned the full
  window before being reported dead, and a healthy slow cold start
  (ComfyUI ~4 min measured) risked false failure at the cap. Owner
  direction 2026-12-11: startup should not have an artificial timer that
  isn't serving any practical purpose.
- **Decision:** No deadline. The wait ends on the two real signals — the
  port entering LISTEN (success, returned immediately) or the spawned
  process exiting (fail fast). Poll interval and 15s progress logs remain
  as reporting only. The same principle replaced the fixed 2-try HTTP
  probe after bind and Pocket TTS's fixed 45s launch window with
  poll-until-ready-or-exit. Startup outcome/timing lines are mirrored to
  `output/logs/<service>.startup.log`, and previous service logs rotate
  to `<name>.<timestamp>.bak` (keep 5) before spawn so a restart never
  destroys the crashed run's diagnostics.
- **Consequences:** Startup latency is whatever the service actually
  takes; failures surface at crash time with the log path named. A
  process that stays alive but never binds waits indefinitely (progress
  logs every 15s) — accepted, since a wedged-but-alive process is
  diagnosable from its log, whereas a timer cap only manufactured
  false failures. (T-PLT-129/T-PLT-132.)

---

### D93 — Route-snapshot gate guards the API surface (2026-12-11)

- **Status:** Decided
- **Context:** During the T-PLT-120 decomposition, two route decorators
  were silently lost by line-range file edits. Nothing caught them:
  imports, types, arch and ruff all stay green when a decorator line
  disappears — the route simply stops existing. Only a hand-rolled
  before/after OpenAPI diff (525 → 523 operations) exposed it, twice.
- **Decision:** `tools/validation/check-route-snapshot.py` runs in the gate suite
  (`route-snapshot` gate, after `routes`): it dumps the sorted
  `METHOD path` rows from `app.openapi()` and diffs them against the
  committed `tools/route-snapshot.txt`. Intentional API changes
  regenerate the snapshot (`--write`) in the same commit, so the
  snapshot diff in review is the API-surface diff.
- **Consequences:** Lost-decorator regressions fail pre-push instead of
  surfacing as 404s in use. The snapshot is a committed artifact that
  must be regenerated deliberately — a stale snapshot fails loudly with
  the exact +/- lines. (T-PLT-130.)

---

### D94 — VRAM residency flags are truthful per backend (2026-12-11)

- **Status:** Decided
- **Context:** Atomic Chat 2.6.10 runs Nemotron Bolt on its own
  llama-server (llama.cpp turboquant), which exposes no unload API:
  `_unload_atomic_chat_models` correctly returns `[]` and leaves the
  model resident. But every offload site then cleared
  `_atomic_chat_loaded` unconditionally, so the manager recorded Bolt
  as unloaded while it still occupied VRAM — and could reload Ollama
  on top of it on the 8 GB card.
- **Decision:** A residency flag is cleared only when that backend's
  unload actually returned models (`_mark_backends_unloaded` /
  `_offload_resident_backends`). Backends without an unload API keep
  their flag set; the manager then knows VRAM is still spoken for and
  reports insufficiency honestly instead of double-committing.
  Preflight rechecks poll briefly after offloading, because Ollama
  eviction is async (immediate recheck read 765MB free against 6474MB
  seconds later, measured live).
- **Consequences:** Ollama remains the unloadable lever next to a
  foreground Atomic Chat; Atomic Chat residency ends only in its own
  UI, and the manager says so in logs instead of pretending. Applies
  to all eight offload sites. (T-PLT-136/T-PLT-137/T-PLT-138.)

---

### D95 — Ollama 0.40.22: patch-level, verified live, no surface change (2026-12-11)

- **Status:** Decided
- **Context:** The rig updated Ollama 0.40.21 → 0.40.22. The repo's last
  verification was against 0.40.21 (2026-12-04), so the delta was one
  patch release. Its items are mostly MLX/Apple (conversation paging,
  DeepSeek V4.1 Flash, Inkling 2 Mini) plus a B300 sm103 Windows CUDA
  preset, llama.cpp bumps, and EmbeddingGemma 2 image embeddings moving
  to the reference 280-token budget.
- **Decision:** Adopt by upgrade; no code change. Smoke-verified live on
  this rig (Windows, GTX 1070 Ti sm_61): `/api/tags`, `/api/embed`
  (nomic-embed-text:v1.5 and embeddinggemma-2:270m both 768-dim),
  `/api/show` (licenses present, capabilities intact, runner
  `llamacpp`), `/api/chat` on llama3.1:8b — Pascal sm_61 remains in the
  Windows CUDA build. The EmbeddingGemma change targets image
  embeddings; this repo's embedding use is text-only, dims verified
  unchanged.
- **Consequences:** No index rebuild or client change needed for
  0.40.22. Recorded in `ollama_client.py`'s version-note block following
  the D35/D81/D85 pattern. (T-PLT-133.)

---

### D96 — Thinking budgets inflate ×4/floor 1024, retry once on empty-at-length (2026-12-12)

- **Status:** Decided
- **Context:** Reasoning/thinking tokens spend from the same output
  budget as the answer on both local stacks (Ollama `num_predict`,
  Atomic Chat `max_tokens`). A caller-sized budget is routinely
  consumed entirely by the trace, returning HTTP 200 with empty
  content and `done_reason="length"` — the well-documented
  local-LLM failure (ollama/ollama#16184, #17978; fleet measurements:
  1000-token budgets empty on reasoning-heavy models, 4000 works).
  T-MOD-04's flat +200-token headroom was far too small against
  measured 400–800+ token traces.
- **Decision:** When thinking is on and the caller set an explicit
  budget, the adapters inflate it to `max(requested×4, 1024)`
  (`BaseAdapter._thinking_budget`) — generation stops at the answer
  token, so a larger ceiling costs nothing when thinking is short.
  If a response still returns empty content with thinking present
  and `done_reason`/`finish_reason="length"`, the adapter retries
  ONCE at double budget (floor 2048) with a warning log, then
  returns whatever it gets. Mechanical/format work passes
  `think=False` explicitly instead of relying on inflation.
- **Consequences:** Empty-answer failures from budget exhaustion
  should no longer reach callers on either local route; the retry is
  bounded (one extra call, only on the exhausted signature).
  Supersedes the +200 headroom rule in T-MOD-04 and the Bolt
  article's original guidance. (T-PLT-142.)
