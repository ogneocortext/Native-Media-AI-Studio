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
| `tools/audio-analysis/` | Audio analysis probes and comparisons | `tools.audio-analysis.analyze` |
| `tools/blender/` | Blender scene-building tooling | `tools.blender.builder` |
| `tools/characters/` | Character rigging and animation tools | `tools.characters.house_rig` |
| `tools/demos/` | Demo composition scripts | `tools.demos.demo_all_features` |
| `tools/model-reliability/` | Model reliability scoring and benchmarking | `tools.model_reliability.score` |
| `tools/pascal-sage/` | Pascal CUDA / DP4A SageAttention shim | `tools.pascal_sage.pascal_sage` |
| `tools/chip-bindings/` | Chip audio bindings (nuked-opl3, etc.) — vendored setup.py files | N/A |
| `tools/evals/` | Skill routing evals | `tools.evals.run_skill_routing_evals` |
| `tools/hooks/` | Git hook implementations | `tools.hooks.check_exec_command` |
| `tools/pocket/` | Pocket assistant startup script | N/A |
| `tools/skill-evals/` | Skill evaluation harness | `tools.skill_evals.skill_evals` |
| `tools/tests/` | Tool-specific test suite | `tools.tests.unit.test_check_claims` |
| `tools/rig-executor/` | Rig execution harness | `tools.rig_executor.rig_executor` |

## Root-level `tools/*.py`

Root-level files are importable modules. They fall into loose domains:

- **Audio:** `analyze_and_sync.py`, `audio_export.py`, `audio_fingerprinting.py`, `audio_agent_profile.py`, `audio_analysis_agent.py`, `audio_analysis_demo.py`, `beat_grid_ab.py`, `deduplicate-audio-uploads.py`, `musetalk_run.py`, `normalize_audio_filenames.py`, `rename-analysis-cache.py`, `repair-audio-db.py`
- **ComfyUI / media:** `comfyui-queue-report.py`, `comfyui-mcp-addon.py`, `blender_mcp_addon.py`, `blender_mv_client.py`, `update-comfyui-doc.py`, `export_spectral_timeline.py`, `gen3d-texture.py`, `ingest-texture.py`
- **Validation / gates:** `check-*.py`, `validate-knowledge-tags.py`
- **Reports:** `report-*.py`, `agent-contribution-report.py`
- **Imports / conversions:** `convert_blend_to_glb.py`, `batch_process.py`, `frame-sequence.py`
- **Utility:** `clean-caches.py`, `fix-subprocess-encoding.py`, `fix-hunyuan3d-dinov2-keys.py`, `list_tools.py`, `maintenance_daily.py`, `probe-ollama.py`, `prune-*.py`, `preview-tri-budget.py`, `presence-seat.py`, `repair-audio-db.py`, `sync-*.py`, `task-ledger-summary.py`, `test-insights.py`, `test_watch.py`, `test-all-ollama-models.py`, `verify-nesting-gate.py`
- **Private helpers (`_*.py`):** `_gitutil.py`, `_ioutil.py`, `_kb_links.py`, `_kb_markdown.py`, `_kb_tokens.py`, `_push_common.py`, `_toolutil.py` — not imported outside `tools/`; implementation details of other tools.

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
