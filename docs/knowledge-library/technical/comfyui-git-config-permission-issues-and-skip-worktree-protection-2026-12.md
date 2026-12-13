---
tags:
  - technical
  - tooling
aliases:
  - Git Config Permission Protection
cssclasses:
  - technical-guide
date: 2026-12-12
type: concept
---

# 🔒 ComfyUI Git Config Permission Issues and skip-worktree Protection 2026-12

> [!info] Purpose
> Documents Windows `.git/config` permission restrictions that prevent `git remote set-url` from persisting on ComfyUI custom node directories, and the `git update-index --skip-worktree` protection applied to safeguard local customizations.

---

## Overview

On 2026-12-12, during the ComfyUI custom node audit, it was discovered that 10 of 13 git-tracked custom node directories had incorrect remote URLs (pointing to `comfyanonymous/ComfyUI` instead of their actual project repos). Attempts to correct these remotes with `git remote set-url` failed to persist due to Windows permission restrictions on `.git/config` files.

## The Permission Problem

Windows file permissions on `.git/config` within ComfyUI custom node directories prevent `git remote set-url` changes from being written to disk. The command appears to succeed (exit code 0) but reading the config back shows the old URL unchanged.

**Symptoms:**
- `git remote set-url origin <new-url>` returns exit code 0
- `git remote get-url origin` still shows the old URL
- `git pull` continues to fetch from the wrong remote

**Root cause:** The `.git/config` file in each ComfyUI custom node directory has restrictive Windows ACLs that prevent modification, even when the user owns the directory tree.

## skip-worktree Protection Applied

### kandinsky.disabled

The `kandinsky.disabled` directory had 4 tracked files with local modifications (30 insertions, 9 deletions) that would be overwritten on `git pull`:

| File | Local Changes |
|---|---|
| `comfyui/kandinsky5_lite_I2V.json` | Modified |
| `comfyui/nodes_kandinsky.py` | Modified |
| `kandinsky/models/attention.py` | Modified |
| `kandinsky/models/text_embedders.py` | Modified |

**Protection applied:** `git update-index --skip-worktree` on all 4 files:

```powershell
git -C "D:\Backup of Important Data for Windows 11 Upgrade\ComfyUI\custom_nodes\kandinsky.disabled" \
  update-index --skip-worktree \
    comfyui/kandinsky5_lite_I2V.json \
    comfyui/nodes_kandinsky.py \
    kandinsky/models/attention.py \
    kandinsky/models/text_embedders.py
```

**Verification:** After applying `--skip-worktree`, `git status` no longer shows these files as dirty, and `git ls-files -v` shows them with the `S` (skip-worktree) flag.

### ComfyUI-GGUF/nodes.py

Already protected by `.gitignore` — the `nodes.py` file is gitignored in ComfyUI-GGUF, so `git pull` will never touch it. Local additions (e.g., `NODE_DISPLAY_NAME_MAPPINGS`) survive updates automatically.

## Prevention Strategies

To prevent local customizations from being overwritten during third-party vendor updates:

| Approach | Best For | Trade-offs |
|---|---|---|
| **Fork the repo** | Heavily customized nodes | Best long-term; `git pull` brings upstream + your fixes |
| **`--skip-worktree`** | Light local changes | Simple; requires manual merge when upstream changes conflict |
| **Patch file** | One-off fixes | Re-apply after updates; doesn't integrate with pull |
| **`.gitignore`** | Files you fully control | Only works if file is already untracked/ignored |

## Recovery

If `git pull` fails due to permission issues on `.git/config`:

1. Take ownership of the `.git/config` file (Windows Security > Advanced > Owner)
2. Grant your user account Full Control
3. Re-run `git remote set-url origin <correct-url>`
4. Run `git pull` to fetch updates

## Related

- [[a1-a6-media-pipeline-tooling-2026|a1-a6-media-pipeline-tooling-2026]] :implements — Media pipeline tooling that uses ComfyUI
- [[comfyui-custom-node-audit-2026-12|comfyui-custom-node-audit-2026-12]] :implements — Full custom node audit
- [[programmatic-tool-calling-2026|programmatic-tool-calling-2026]] :see-also — Programmatic tool calling
- [[stack-extensions-2026|stack-extensions-2026]] :see-also — Stack extensions
