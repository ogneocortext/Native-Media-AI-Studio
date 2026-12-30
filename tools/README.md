# tools/ — Repo Tooling

This directory holds all standalone Python tooling for the Native Media AI Studio:
gates, probes, audits, reports, imports, conversions, and one-off helpers.

## Directory convention: `tools/` vs `scripts/`

| Directory | Purpose | How it's used | Importable? |
|-----------|---------|---------------|-------------|
| `tools/` | Importable Python modules | `from tools.lib.audio import load_audio` | Yes — modules and packages with `__init__.py` |
| `scripts/` | Standalone executables | `pwsh scripts/start-services.ps1` or `python scripts/ai-test-analyzer.py` | No — run directly, never imported |

**Rule:** If a file is ever `import`ed by another Python module, it lives in `tools/`. If it's only ever executed directly (CLI, PowerShell, etc.), it lives in `scripts/`. Never cross the boundary without updating all import sites.

## `tools/` subdirectory layout

| Subdir | Contents | Example |
|--------|----------|---------|
| `tools/lib/` | Shared library code used by many tools (`audio`, `cli_base`, `paths`) | `tools.lib.audio.analyze_beats` |
| `tools/local_rag/` | Local-first hybrid RAG for the docs corpus | `tools.local_rag.search` |
| `tools/qwen_subagent/` | Qwen-based subagent harness | `tools.qwen_subagent.subagent` |
| `tools/gates/` | Gate runners for `check-all.py` (`interpreter`, `gates`, `executor`, `selection`, `timing`, `output`, `cli`) | `tools.gates.gates` |
| `tools/hooks/` | Pre-commit / pre-push hook scripts | `tools.hooks.check_exec_command` |
| `tools/mcp/` | MCP bridge servers (JavaScript `.mjs` files) | N/A |
| `tools/audio-analysis/` | Audio analysis probes and comparisons (reference-track BPM/key/LUFS for music prompts) | `tools.audio-analysis.analyze` |
| `tools/audio/` | Beat-grid analysis tools for animation sync (uses `tools.lib.audio`) | `tools.audio.analyze_and_sync` |
| `tools/blender/` | Blender scene-building tooling | `tools.blender.builder` |
| `tools/characters/` | Style-agnostic character rigging/animation infra (`house_rig`, `skin_weights`, `idle_clip`, `inspect_glb`, `render_qa`) | `tools.characters.house_rig` |
| `tools/characters/styles/` | Per-art-style character builders. `anime_cel/` holds `palette.py` (the material contract registry — bpy-free, runtime toon-swap keys on its hexes) + `maya_dj.py` (cel-shaded hero builder). `pbr` lives in `tools/blender-rig/` (gen3d backend references it by path) | `tools.characters.styles.anime_cel.palette` |
| `tools/demos/` | Demo composition scripts | `tools.demos.demo_all_features` |
| `tools/model-reliability/` | Model reliability scoring and benchmarking | `tools.model_reliability.score` |
| `tools/pascal-sage/` | Pascal CUDA / DP4A SageAttention shim | `tools.pascal_sage.pascal_sage` |
| `tools/chip-bindings/` | Chip audio bindings (nuked-opl3, etc.) — vendored setup.py files | N/A |
| `tools/evals/` | Skill routing evals | `tools.evals.run_skill_routing_evals` |
| `tools/pocket/` | Pocket assistant startup script | N/A |
| `tools/skill-evals/` | Skill evaluation harness | `tools.skill_evals.skill_evals` |
| `tools/tests/` | Tool-specific test suite | `tools.tests.unit.test_check_claims` |
| `tools/rig-executor/` | Rig execution harness | `tools.rig_executor.rig_executor` |

## Root-level `tools/*.py` vs domain subdirectories

`tools/` root holds importable modules — private helpers plus a small set of
cross-cutting scripts. Everything else lives in a domain subdirectory and is
importable as `tools.<subdir>.<module>`.

**At `tools/` root** (importable modules):
- **Private helpers (`_*.py`):** `_gitutil.py`, `_ioutil.py`, `_kb_links.py`, `_kb_markdown.py`, `_kb_tokens.py`, `_push_common.py`, `_toolutil.py` — not imported outside `tools/`; implementation details of other tools.
- **Standalone importable modules:** `analyze_mcp.py`, `board.py`, `build_chip_cores.py`, `check-all.py`, `check_db_tables.py`, `check_gpu_schema.py`, `combine_hook.py`, `compact-studio-db.py`, `dependency-tracker.py`, `docs-tracker.py`, `docs-triage.py`, `f5tts_run.py`, `find_context.py`, `find-duplicate-logic.py`, `finish.py`, `frame-sequence.py`, `gen3d-texture.py`, `generate-test-insights.py`, `ingest-texture.py`, `prune-checkpoint-refs.py`, `prune-orphan-audio.py`, `resource-watchdog.py`, `rewrite-tailnet-history.py`, `run-gates.py`, `run-in-job.py`, `snapshot-audio-routes.py`, `test_insights.py`

**Domain subdirectories** (each importable as `tools.<name>`):
- **`tools/audio/`** — beat-grid analysis for animation sync: `analyze_and_sync.py`, `audio_export.py`, `audio_fingerprinting.py`, `audio_agent_profile.py`, `audio_analysis_agent.py`, `audio_analysis_demo.py`, `beat_grid_ab.py`, `musetalk_run.py`, `normalize_audio_filenames.py`, `rename-analysis-cache.py`, `repair-audio-db.py`, `structure_analysis.py`, `export_spectral_timeline.py`
- **`tools/audio-analysis/`** — reference-track analysis (BPM/key/LUFS/spectral for music prompts): `analyze.py`, `compare_stems.py`, `rerender.py`, `vocal_profile.py`
- **`tools/comfyui/`** — ComfyUI / Blender media tooling: `comfyui-queue-report.py`, `update-comfyui-doc.py`
- **`tools/util/`** — standalone Python utility scripts: `clean-caches.py`, `fix-hunyuan3d-dinov2-keys.py`, `fix-subprocess-encoding.py`, `list_tools.py`, `maintenance_daily.py`, `presence-seat.py`, `preview-tri-budget.py`, `probe-ollama.py`, `sync-skill-mirrors.py`, `sync-user-skills.py`, `task-ledger-summary.py`, `test-all-ollama-models.py`, `test_watch.py`, `verify-nesting-gate.py`
- **`tools/reports/`** — report scripts: `agent-contribution-report.py`, `report-db-size.py`, `report-large-git-objects.py`, `report-missing-audio.py`, `report-nesting.py`, `report-path-orphans.py`, `report-self-metrics.py`
- **`tools/validation/`** — gate check scripts: `check-*.py`, `validate-knowledge-tags.py`
- Plus `tools/blender/`, `tools/blender-rig/`, `tools/blender-tools/`, `tools/gates/`, `tools/hooks/`, `tools/lib/`, `tools/mcp/`, `tools/model-reliability/`, `tools/orchestration/`, `tools/probes/`, `tools/tests/`, `tools/vendor/`, `tools/vision/` and others.

## Running tools

All tools are run from the repo root:

```powershell
# Run a gate
python tools/check-all.py --only <name>

# Run a standalone tool
python tools/audio/analyze_and_sync.py <args>

# Import a tool module (from anywhere in the repo)
from tools.lib.audio import analyze_beats
```

## Adding a new tool

1. If it's importable library code → `tools/lib/` or a domain subdir with `__init__.py`
2. If it's a standalone script → `tools/` root (or a domain subdir if it fits one)
3. If it's a shell/PowerShell script → `scripts/`
4. Never import from `scripts/`; never place an importable module in `scripts/`
