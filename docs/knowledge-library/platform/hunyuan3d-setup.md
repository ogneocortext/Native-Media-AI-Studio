---
tags:
  - platform
  - platform-comfyui
  - 3d
aliases:
  - Hunyuan3D-2mini Setup (redirect)
cssclasses:
  - platform-guide
date: 2026-09-29
type: entity
redirects-to: 3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026
---

# 🧊 Hunyuan3D-2mini ComfyUI Setup

> [!warning] **This document has been consolidated.**
>
> This page is a redirect stub. All content has been moved to:
>
> [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026|3D Generation on GTX 1070 Ti / 8 GB VRAM / Pascal (November 2026)]]
>
> Please update any links to point to the consolidated article instead.

The consolidated article covers:

- **Model files** — all Hunyuan3D-2mini variants (dit-v2-mini, fast, turbo, VAE)
- **Node chains** — single-image, multi-view, complete textured pipeline
- **Key node settings** — Hy3DModelLoader, Hy3DGenerateMesh, Hy3DVAEDecode, Hy3DExportMesh
- **Recommended settings** — Fast Preview, Standard Quality, High Quality JSON configs
- **Troubleshooting** — 7 common errors with fixes applied, backend server uvicorn issue, model path issues, node selection
- **Backend integration** — VRAM manager import error fix, gen3d_service.py registration
- **2026 best practices** — path selection table, input image rules, node schema updates
- **Current machine status** — PyTorch environment, ComfyUI install path, known issues
- **Hunyuan3D 2.x** — local open weights, native ComfyUI nodes, 8 GB geometry rule
- **Hunyuan3D 3.x** — Sep 2026+ update, cloud API only (no local weights), reached via ComfyUI-Tripo partner nodes

Please read the consolidated article for complete, up-to-date information.

---

## See Also

- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] — GTX 1070 Ti constraints and PyTorch version requirements
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026|torch 2.14 best practices]] — torch version pinning and dtype rules
- [[blender-mcp|Blender MCP]] — Import meshes to Blender for cleanup
- [[comfyui-workflows|ComfyUI Workflows]] — General ComfyUI workflows

## Related

- [[comfyui-gguf-node-display-name-mappings-fix-2026-12]] :see-also — ComfyUI GGUF NODE_DISPLAY_NAME_MAPPINGS Fix 2026-12
