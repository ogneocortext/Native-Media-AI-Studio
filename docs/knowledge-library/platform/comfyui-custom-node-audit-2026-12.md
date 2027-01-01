---
tags:
  - platform
  - testing
  - tooling
aliases:
  - ComfyUI Custom Node Audit
cssclasses:
  - platform-guide
date: 2026-12-12
type: entity
---

# 🎛️ ComfyUI Custom Node Audit 2026-12

> [!info] Purpose
> Audit of all ComfyUI custom node directories (6 repo-tracked + 10 downloaded third-party), bugs found and fixed, remote URL corrections needed, and local customization protection applied.

---

## Overview

On 2026-12-12, a full audit was performed of all ComfyUI custom node directories under `D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI\custom_nodes\`. Six directories are repo-tracked in `config/comfyui/custom_nodes/`; ten are downloaded third-party nodes.

## Repo-Tracked Custom Nodes (config/comfyui/custom_nodes/)

| Node File | Node Class | Status |
|---|---|---|
| `stem_router_node.py` | NMAStemRouterNode | ⚠️ Fixed — missing default for `stems` param |
| `remix_controller_node.py` | NMARemixControllerNode | ⚠️ Fixed — missing default for `layers` param |
| `audio_sync_node.py` | NMAAudioSyncNode | ⚠️ Fixed — missing default for `audio_analysis` param; uncaught `float()` conversion |
| `remix_layer_producer.py` | NMARemixLayerProducer | ⚠️ Fixed — `import json` inside function body |
| `stem_separator_producer.py` | NMAStemSeparatorProducer | ✅ No issues |
| `audio_analysis_producer.py` | NMAAudioAnalysisProducer | ✅ No issues |

### Bugs Fixed (commit 742f4489)

1. **Missing defaults for optional inputs** — `stems`, `layers`, and `audio_analysis` were declared as required positional parameters with no default. ComfyUI passes `None` for unconnected optional inputs, causing `dict(None)`/`list(None)` `TypeError` crashes. All three now default to `None`.

2. **Uncaught float conversion** — `audio_sync_node.py` line 88: `float(energy_curve.get("value", energy))` could raise `ValueError`/`TypeError` with no handler. Now wrapped in try/except, falling back to section energy.

3. **Import inside function** — `remix_layer_producer.py` had `import json` inside `if recipe_json:` block. Moved to module top.

## Downloaded Third-Party Custom Nodes

14 directories under `ComfyUI\custom_nodes\`:

| Directory | Remote URL | Status |
|---|---|---|
| ComfyUI-AnimateDiff-Evolved.disabled | Kosinkadink/ComfyUI-AnimateDiff-Evolved | ✅ Up to date |
| comfyui-feynobg | (not a git repo) | N/A |
| ComfyUI-Flowty-TripoSR | flowtyone/ComfyUI-Flowty-TripoSR | ⚠️ Remote fixed, branch mismatch (master→main) |
| ComfyUI-GGUF | city96/ComfyUI-GGUF | ❌ `.git/config` permission blocked |
| ComfyUI-Hunyuan3DWrapper | kijai/ComfyUI-Hunyuan3DWrapper | ❌ `.git/config` permission blocked |
| ComfyUI-LatentSync | ShmuelRonen/ComfyUI-LatentSyncWrapper | ❌ `.git/config` permission blocked |
| ComfyUI-LTX-Video.disabled | lightricks/comfyui-ltxvideo.git | ✅ Up to date |
| ComfyUI-Manager | Comfy-Org/ComfyUI-Manager | ❌ `.git/config` permission blocked |
| ComfyUI-VideoHelperSuite | kosinkadink/ComfyUI-VideoHelperSuite | ❌ `.git/config` permission blocked |
| ComfyUI-WanVideoWrapper | kijai/ComfyUI-WanVideoWrapper | ❌ `.git/config` permission blocked |
| ComfyUI_zura_nodes | ZURAVFX/ComfyUI_zura_nodes | ❌ `.git/config` permission blocked |
| kandinsky.disabled | kandinskylab/kandinsky-5.git | ✅ Protected with skip-worktree |
| nd-super-nodes | HenkDz/nd-super-nodes | ❌ `.git/config` permission blocked |
| nma-3d-gen | (vendored 2026-12-31) | ✅ Now repo-tracked in `config/comfyui/custom_nodes/` + bridge-managed; model caching + working `smoothing` added |
| nma-mesh-export | (vendored 2026-12-31) | ✅ Now repo-tracked in `config/comfyui/custom_nodes/` + bridge-managed; transformers>=5 ViT shim intact |
| stable-fast-3d | Stability-AI/stable-fast-3d | ❌ `.git/config` permission blocked |

### Issues Found

**1. ComfyUI-GGUF/nodes.py — Missing NODE_DISPLAY_NAME_MAPPINGS**

Defines 7 GGUF loader node classes with friendly `TITLE` attributes but never registers `NODE_DISPLAY_NAME_MAPPINGS`. ComfyUI falls back to raw class names (`UnetLoaderGGUF`) instead of friendly titles (`Unet Loader (GGUF)`).

**Fix:** Added `NODE_DISPLAY_NAME_MAPPINGS` dict mapping all 7 class names to their titles. File is gitignored so the edit survives `git pull`.

**2. kandinsky.disabled — 4 modified tracked files**

`comfyui/kandinsky5_lite_I2V.json`, `comfyui/nodes_kandinsky.py`, `kandinsky/models/attention.py`, `kandinsky/models/text_embedders.py` have local modifications (30 insertions, 9 deletions) that would be overwritten on `git pull`.

**Fix:** Applied `git update-index --skip-worktree` to all 4 files so `git pull` preserves local changes.

**3. `.git/config` permission restrictions**

10 repos have `.git/config` files with Windows access restrictions (WinError 5 on `os.chmod`). `git remote set-url` appears to succeed but doesn't persist. Remote URLs cannot be corrected until file permissions are resolved manually (take ownership or run as Administrator).

## Update 2026-12-31

- `nma-3d-gen` and `nma-mesh-export` were vendored into `config/comfyui/custom_nodes/` and registered in `config/comfyui/bridge.json`, so the bridge now links them on ComfyUI startup like the other NMA packs. The live copies in `ComfyUI\custom_nodes\` carry `.nma-bridge-copy` markers.
- `nma-3d-gen` fixes: per-session model caching for Point-E (~2 min) and Shap-E (~8 min) cold loads, and the `smoothing` input now actually runs Laplacian smoothing on Point-E meshes.
- Checkpoint audit: all five real checkpoints healthy. `point-e\base-40M\model.safetensors` and `shap-e\model.safetensors` were PyTorch zips mislabeled as safetensors — deleted as byte-identical duplicates of `text_cond.pt`/`base_40m_textvec.pt` in the same dirs (~1.4 GB reclaimed).
- `comfyui-cuda` env: 61 safe dependency upgrades applied (torch stack untouched); `pip check` clean. Point-E, Shap-E, Stable Fast 3D, and TripoSR all verified generating meshes end-to-end post-upgrade.
- `face-alignment==1.4.1` installed (was present as 1.5.0 under the underscore name; pinned version required by `ComfyUI_zura_nodes`).
- pytorch3d intentionally not installed — shap_e falls back to its native torch renderer; inference quality unaffected.

## Related
- [[comfyui-git-config-permission-issues-and-skip-worktree-protection-2026-12]] :see-also — ComfyUI Git Config Permission Issues and skip-worktree Protection 2026-12

- [[comfyui-workflows|comfyui-workflows]] :see-also — ComfyUI workflow documentation
- [[torch-cuda-support-windows-2026|torch-cuda-support-windows-2026]] :see-also — Windows CUDA support for ComfyUI
- [[integration-ollama|integration-ollama]] :see-also — Ollama integration docs
