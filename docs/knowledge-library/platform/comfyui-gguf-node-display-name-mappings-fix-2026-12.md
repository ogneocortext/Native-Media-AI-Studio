---
tags:
  - platform
  - platform-comfyui
aliases:
  - GGUF Display Name Fix
cssclasses:
  - platform-guide
date: 2026-12-12
type: entity
---

# 🎭 ComfyUI GGUF NODE_DISPLAY_NAME_MAPPINGS Fix 2026-12

> [!info] Purpose
> Documents the missing `NODE_DISPLAY_NAME_MAPPINGS` registry in `ComfyUI-GGUF/nodes.py` and the local fix applied so GGUF loader nodes show friendly titles instead of raw class names.

---

## Overview

On 2026-12-12, during the custom node audit, it was found that `ComfyUI-GGUF/nodes.py` defines 7 GGUF loader node classes with friendly `TITLE` attributes but never registers `NODE_DISPLAY_NAME_MAPPINGS`. ComfyUI falls back to showing raw class names (e.g., `UnetLoaderGGUF`) instead of the intended friendly titles (e.g., `Unet Loader (GGUF)`).

## Affected Node Classes

| Class Name | Intended Display Title |
|---|---|
| `UnetLoaderGGUF` | Unet Loader (GGUF) |
| `CLIPLoaderGGUF` | CLIPLoader (GGUF) |
| `DualCLIPLoaderGGUF` | DualCLIPLoader (GGUF) |
| `TripleCLIPLoaderGGUF` | TripleCLIPLoader (GGUF) |
| `QuadrupleCLIPLoaderGGUF` | QuadrupleCLIPLoader (GGUF) |
| `UnetLoaderGGUFAdvanced` | Unet Loader (GGUF/Advanced) |

## Fix Applied

Added `NODE_DISPLAY_NAME_MAPPINGS` dict to `ComfyUI-GGUF/nodes.py` immediately after `NODE_CLASS_MAPPINGS`:

```python
NODE_DISPLAY_NAME_MAPPINGS = {
    "UnetLoaderGGUF": "Unet Loader (GGUF)",
    "CLIPLoaderGGUF": "CLIPLoader (GGUF)",
    "DualCLIPLoaderGGUF": "DualCLIPLoader (GGUF)",
    "TripleCLIPLoaderGGUF": "TripleCLIPLoader (GGUF)",
    "QuadrupleCLIPLoaderGGUF": "QuadrupleCLIPLoader (GGUF)",
    "UnetLoaderGGUFAdvanced": "Unet Loader (GGUF/Advanced)",
}
```

The mappings mirror the `TITLE` attributes already defined on each node class — they were simply never registered in the display name mapping dict.

## File Location

`D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI\custom_nodes\ComfyUI-GGUF\nodes.py`

**Note:** This file lives in ComfyUI's `custom_nodes/` directory, which is **outside the git repository**. The edit is local-only and will not be committed. If you re-download or re-clone ComfyUI-GGUF, you will need to re-apply this fix.

## Prevention

To prevent this fix from being overwritten during ComfyUI-GGUF updates:

1. **Best option:** Fork ComfyUI-GGUF on GitHub, apply the fix to your fork, and point your remote at the fork. `git pull` then brings upstream changes plus your fix automatically.
2. **Quick option:** Use `git update-index --skip-worktree nodes.py` so git ignores local changes during pulls.
3. **Patch option:** Save a diff patch and re-apply after updates.

## Related

- [[hunyuan3d-setup|hunyuan3d-setup]] :see-also — Hunyuan3D setup documentation
- [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026|3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026]] :see-also — 3D generation on GTX 1070 Ti
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026]] :see-also — ComfyUI dtype management
- [[comfyui-update-hardening-2026|comfyui-update-hardening-2026]] :see-also — ComfyUI update hardening guide
- [[comfyui-workflows|comfyui-workflows]] :see-also — ComfyUI workflow documentation
- [[comfyui-custom-node-audit-2026-12|comfyui-custom-node-audit-2026-12]] :see-also — Full custom node audit
