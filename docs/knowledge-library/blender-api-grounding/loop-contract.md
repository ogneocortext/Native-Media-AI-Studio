---
title: 3D Code Generation Loop Contract
category: blender-api
subcategory: loop-contract
date: 2026-12-08
type: design-doc
---

# 3D Code Generation Loop Contract

> Owner question, 2026-12-08: How should an agent generate Blender Python code
> that reliably executes, with a feedback loop that catches and fixes errors
> automatically? Part of T-AGT-03.

## Overview

This document defines the contract for generating Blender Python (bpy) code that
runs headlessly. The pattern is derived from 3DCodeBench research (May 2026)
and the LL3M architecture pattern, adapted to this project's constraints
(8 GB GTX 1070 Ti, local Ollama models, ComfyUI/Blender MCP bridge).

## Core Principle

**The model writes data, not code.** Where possible, the agent should emit a
data structure (scene graph, AnimationClip, remix recipe, AnimationClip JSON)
and let a deterministic builder execute it. When raw bpy code is necessary,
it must go through the traceback-first loop below.

## The Loop Contract

### Step 1: Generate
The agent writes a Blender Python script that:
- Imports only `bpy`, `mathutils`, `bpy_extras.object_utils` (whitelisted modules)
- Uses only the documented API surface (see `blender-api-grounding/`)
- Does not use `eval()`, `exec()`, or dynamic code execution
- Binds to loopback (`127.0.0.1`) only when accessing network resources

### Step 2: Execute (headless)
The script is executed via Blender headless:
```bash
blender --background --python script.py
```
or via the Blender MCP bridge (`execute_blender_code`).

### Step 3: Capture errors
If execution fails:
1. Capture the full traceback
2. Capture any stdout/stderr output
3. Record the frame at which execution stopped

### Step 4: Retry (max 1 attempt)
Feed the traceback back to the model with the original code and ask it to fix.
The model gets **one retry attempt**. If the retry also fails:

### Step 5: Escalate
Stop automatic retry. Escalate to a human with:
- The original script
- The full traceback
- Any partial output/render artifacts
- A description of what was attempted

### Step 6: Success verification
On success:
1. Verify the output file exists (GLB, PNG sequence, etc.)
2. Verify file size > 0 (not an empty render)
3. Optionally run a frame count check for animations

## Retry Budget

| Phase | Max Attempts | Rationale |
|-------|-------------|-----------|
| Initial generation | 1 | First attempt should be correct |
| Retry after traceback | 1 | One correction attempt |
| Visual refinement | 1 | One vision-critic pass if rendering succeeded |
| **Total per script** | **3** | Prevents infinite retry loops |

## Role Assignments

| Role | Responsibility | Model Tier |
|------|---------------|------------|
| Planner | Scene design, object placement, timing | Tier A (8B+) |
| Coder | Writing bpy code, fixing tracebacks | Tier A (8B+) |
| Retriever | Retrieving API docs, finding correct socket names | 4B/9B |
| Verifier | Checking renders, validating output | 4B/9B |

## Security Rules

1. **No arbitrary `exec()`**: The model must not generate code that calls `exec()` or `eval()` on arbitrary strings.
2. **Loopback only**: Network access must be to `127.0.0.1` only (Blender MCP bridge).
3. **No file system writes outside output/**: Scripts must write to `output/` directories only.
4. **No external package imports**: Only `bpy`, `mathutils`, `bpy_extras`, and standard library.

## Example: Complete Loop

```python
# 1. Generate
script = generate_blender_script(prompt="a rotating cube")

# 2. Execute
result = run_blender_headless(script)

# 3. On failure, retry once
if result.returncode != 0:
    fixed_script = fix_with_traceback(script, result.stderr)
    result = run_blender_headless(fixed_script)

# 4. Verify
assert result.returncode == 0
assert Path(output_path).exists()
assert Path(output_path).stat().st_size > 0
```

## See Also

- [[/docs/knowledge-library/blender-api-grounding/bpy/context]] — bpy.context API
- [[/docs/knowledge-library/blender-api-grounding/bpy/data]] — bpy.data API
- [[/docs/knowledge-library/blender-api-grounding/bpy/ops]] — bpy.ops API
- [[/docs/knowledge-library/blender-api-grounding/bpy/types_object]] — bpy.types.Object
- [[/docs/knowledge-library/blender-api-grounding/mathutils/vector]] — mathutils.Vector
- [[/docs/knowledge-library/blender-api-grounding/bpy_extras/object_utils]] — bpy_extras.object_utils
- [[/docs/knowledge-library/blender-mcp]] — Blender MCP integration
- [[/docs/knowledge-library/3d-viz-code-harnesses-2026]] — 3D code harness overview