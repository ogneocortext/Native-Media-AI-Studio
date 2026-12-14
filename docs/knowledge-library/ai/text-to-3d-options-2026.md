---
tags:
  - ai
  - hardware-pascal
  - hardware-8gb
aliases:
  - Text-to-3D Options (redirect)
cssclasses:
  - ai-guide
date: 2026-09-29
type: comparison
redirects-to: 3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026
---

# Text-to-3D Options for 8GB VRAM / Pascal (2026)

> [!warning] **This document has been consolidated.**
>
> This page is a redirect stub. All content has been moved to:
>
> [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026|3D Generation on GTX 1070 Ti / 8 GB VRAM / Pascal (November 2026)]]
>
> Please update any links to point to the consolidated article instead.

The consolidated article covers:

- **Text-to-3D model matrix** — Hunyuan3D-2mini/2.1 (local open weights), Hunyuan3D-3.x (cloud API only, no local weights), TRELLIS-text-large, Point-E, Shap-E, GSGEN, Super-3D-Pro, MyMeshy, ComfyUI-Lux3D, Tripo3.0/Meshy
- **VRAM feasibility table** — which models run on 8 GB vs. which need cloud/12 GB+
- **Decision matrix** — which model to use for which scenario
- **Installation commands** — each model's setup command
- **Recommended setup for this project** — Hunyuan3D-2mini primary (local, 8 GB), Hunyuan3D-3.x via cloud API when local isn't enough, MyMeshy fallback, ComfyUI-3D-Pack for TripoSR

Please read the consolidated article for complete, up-to-date information.

---

## See Also

- [[pascal-gpu-optimization-2026|Pascal GPU Optimization 2026]] — GTX 1070 Ti constraints and PyTorch version requirements
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026|torch 2.14 best practices]] — torch version pinning and dtype rules
- [[blender-mcp|Blender MCP]] — Import meshes to Blender for cleanup
- [[comfyui-workflows|ComfyUI Workflows]] — General ComfyUI workflows
