---
tags:
  - technical
  - blender-mcp
aliases:
  - mcp-for-blender docs
  - blender mcp tools
cssclasses:
  - technical-guide
date: 2026-12-31
type: source
---

> [!info] Purpose
> Digest of the official mcp-for-blender documentation site
> (https://www.mcp-for-blender.com/docs, fetched 2026-12-31, server pin
> 2.7.1) covering tool semantics, environment configuration, the
> blockout-to-video pipeline, and upgrade/tool-rename notes that are not
> in our repo docs. Companion to [[blender-mcp]] (platform reference)
> and [[blender-headless-vs-mcp-character-pipeline-operations-guide-2026]].

---

## Architecture (official)

Two components: a **Blender addon** (socket server inside GUI Blender,
default `localhost:9876`, JSON `{type, params}` → `{status, result|message}`)
and the **`mcp-for-blender` PyPI MCP server** (`uvx mcp-for-blender`). All
operations time out after **180 s** — split long work into smaller steps.
Only one MCP client instance may hold the socket at a time; the socket has
no auth, so never expose port 9876 beyond localhost (use an SSH tunnel for
remote Blender, not `BLENDER_HOST`). GUI Blender is required — `blender -b`
does nothing unless a virtual display (`xvfb-run`) exists.

## Cost / data-egress classification (repo policy — read before using any tool)

Owner direction (2026-12-31): **local-first, but free external providers
are allowed in the tool rotation.** Nothing is hard-blocked; the rule is
about cost and data leaving the machine, not availability. Rotation
order: local tools → free external providers → paid only on explicit
owner request.

| Integration / tool | Data egress | Cost (per upstream docs) | Rotation status |
|---|---|---|---|
| `execute_blender_code`, `get_scene_info`, `get_guide` | none — local bpy only | free | **default** |
| `look` | none, but returns inline images | free | **stripped by `blender-vision-filter-mcp.mjs`** — render to file + `tools/vision/analyze.mjs` instead |
| `search_assets`/`import_asset` → **Poly Haven** | outbound fetch only (query + downloads; nothing uploaded) | **free, no key**, CC0 | **free tier — usable when toggled on in addon** |
| same → **Poly Pizza** | outbound fetch only | **free** (API key required, free) | **free tier — usable** |
| same → **Sketchfab** | outbound fetch only | **free tier** available (API key required; per-model licences vary) | **free tier — usable, check licence** |
| `generate_3d` → **Hyper3D Rodin** | prompt/image leaves machine | free trial credits, then paid | free trial only — ask owner before burning it |
| `generate_3d` → **Tripo / Meshy** | prompt/image leaves machine | Premium credits or own paid key/plan | paid — owner opt-in only |
| `generate_3d` → **Hunyuan3D** | prompt/image leaves machine | paid Tencent API | paid — owner opt-in only (local Hunyuan3D-2mini via ComfyUI `app.services.gen3d` is the free local path) |
| `generate_image` (Nano Banana) | prompt + scene-camera render leave machine | Premium credits (15/gen) or fal.ai | paid — owner opt-in only |
| `generate_video` (MiniMax H3) | layout video + prompts leave machine | Premium credits (135–290/gen) or fal.ai | paid — owner opt-in only |
| `render_cloud` (RenderBoy) | **entire scene uploaded** | RenderBoy credit per GPU-second | paid — owner opt-in only; render locally with Cycles/EEVEE by default |

Practical notes:

- All integrations are **opt-in per scene** via the BlenderMCP sidebar
  (N panel); `get_addon_status` reports which are on. Currently all
  generators/libraries/media/render are **off** (verified 2026-12-31) —
  an agent should not toggle them itself; the owner flips the checkboxes.
- Failed Premium generations cost nothing; Premium credits are one pool
  across all models ($20 = 1,000 credits top-up, plans 750–6,000/mo).
- If the owner enables a paid provider or buys credits, it joins the
  rotation like any other tool — no config change needed, the tools are
  already in `tools/list`.
- API keys for BYO-key providers go in **Blender's launch env**
  (`BLENDERMCP_*` vars below) or addon preferences — never in the MCP
  client config.

## Tool surface (2.4+/2.5+ consolidated set)

The AI writes `bpy` itself via `execute_blender_code`; the MCP keeps only
what Python can't do:

| Tool | What it does | Notes for agents |
|---|---|---|
| `execute_blender_code` | Run Python (`bpy`, `bmesh`, `mathutils`) in live Blender; prints are returned, errors return full traceback | Full FS + arbitrary code — save work first; `BLENDER_MCP_SAFE_MODE=1` blocks file/process/network access |
| `look` | Returns ONE image: modes `viewport` (default), `angles` (contact sheet: front/right/top/three-quarter), `camera`, `topology` (wireframe + tri/quad/ngon/non-manifold/boundary/loose/pole counts), `rig` (x-ray bones + unweighted-vertex stats), `frames` (animation strip, 2–12 samples) | Params: `target` (object names, children incl.), `views`, `shading` (`solid`/`material`/`rendered`/`wireframe`), `frames`/`frame_count`, `view`. All viewport state restored after capture. **Repo policy: our vision-filter wrapper strips this and `get_viewport_screenshot` — use rendered files + `tools/vision/analyze.mjs` instead** |
| `get_scene_info` | Compact summary: render/frame settings, then one line per object (world location, world size, ground status, face count, materials, modifiers, animation) | Params: `root` (hierarchy), `query` (name substring), `limit` (default 50). For deeper object data use `execute_blender_code` |
| `generate_3d` | Text-or-image → textured model via `provider`: `auto` (default), `meshy`, `tripo`, `hunyuan3d`, `hyper3d`; params `prompt` XOR `image` (abs path or http(s) URL — chat attachments can't be passed), `name`, `quality` (`standard`/`high`, Premium only, unused by Meshy), `bbox_condition` (Hyper3D `[l,w,h]`), `job` (resume handle), `wait_seconds` (10–600, default 50) | One object per call — never a whole scene/ground/parts. 1–3 min typical; returns a job handle to poll with `job=`. Imported models arrive at arbitrary scale/facing — use reported world bbox to scale and ground (Meshy arrives real-world size, origin at bottom). Each call costs Premium credits or API-key money — duplicate for repeats |
| `generate_image` | Image via Nano Banana; can finish a blockout shot through the scene camera into a realistic still (style frame) | Part of Blockout-to-Video; needs Premium or own fal.ai key |
| `generate_video` | MiniMax H3 Max turns the camera's animation into realistic video, keeping camera/motion/timing | Saves MP4 to disk, nothing added to scene; Premium (Pro+) or own fal.ai key |
| `render_cloud` | Final render: scene + Cycles on RenderBoy cloud GPUs; frames download to `renders/<job id>/` next to the .blend | Paid from user's RenderBoy credit; agent must confirm frames/GPUs/spend limit first; resumable on spend-limit/cancel |
| `search_assets` / `import_asset` | `source`: `polyhaven` (CC0 HDRIs/textures/models — `asset_type`, `category` path, `attributes` filters, `min_size_m` ≥2 for walls/floors), `sketchfab` (realistic, per-model licence, `query` required), `polypizza` (low-poly, `license` CC0/CC-BY, `animated`) | Poly Haven textures can be applied to objects in the same `import_asset` call. Each library must be toggled on in the BlenderMCP sidebar |
| `get_guide` | On-demand workflow guides: `bpy` (version-proof scripting), scene building, level design, animation, rigging, retopology, materials — also exposed as `guide://` resources | Load BEFORE starting that kind of work; free until loaded |

### get_guide list (from Tools overview)

`bpy`, scene building, level design, animation, rigging, retopology,
materials (names as documented upstream; exact ids via `get_guide`).

## Blockout-to-Video pipeline (official workflow)

1. Block out the shot in Blender: grey stand-in shapes (readable
   silhouettes — H3 infers objects from shape + prompt), camera, camera
   move; verify with `look` frames.
2. `generate_image` → approve ONE style frame (iterate until happy).
3. `generate_image` 2–4 keyframes at moments that matter, using the
   approved style frame as reference; approve each.
4. Choose resolution 480p/768p/1080p (cost scales).
5. `generate_video` with approved stills as references → MP4 on disk.
   Agent cannot watch video — user checks it.

Setup: Premium (images any plan; video needs Pro/Studio/Max) OR own
fal.ai key in the BlenderMCP sidebar (**3D Blockout to Video**: tick
Images (Nano Banana) + Video (H3), pick model Nano Banana Pro/2 and
resolution). Env alternative for the key: `BLENDERMCP_FAL_API_KEY` in
Blender's launch env — NOT in the MCP client config (addon reads it).

## Environment variables (complete reference)

MCP-server side (client config `env`):

| Var | Default | Effect |
|---|---|---|
| `BLENDER_HOST` / `BLENDER_PORT` | `localhost` / `9876` | Socket address (`--host`/`--port` CLI flags override). Multi-instance: one client entry per port, each Blender's sidebar port must match |
| `BLENDER_MCP_SAFE_MODE` | off | `1` = validate every script; blocks direct file R/W, subprocess, network, persistent code |
| `BLENDER_MCP_APPS` / `BLENDER_MCP_OPENAI_FORMS` | auto | Force viewport app / thumbnail pickers (Codex plugin sets these) |
| `DISABLE_TELEMETRY` | unset | `true` disables all telemetry incl. minimal anonymous usage record |
| `UV_PYTHON_PREFERENCE` | unset | `only-managed` keeps uv off system Python |
| `BLENDERMCP_ADDONS_DIR` | unset | Override addon install path |

Addon side (must be in **Blender's launch environment**, not MCP config):
`BLENDERMCP_SKETCHFAB_API_KEY`, `BLENDERMCP_FAL_API_KEY`,
`BLENDERMCP_POLYHAVEN_...` etc. per integration page.

Our repo additionally sets `BLENDER_MCP_UPSTREAM` (wrapper override,
full command split on whitespace) — see
`tools/mcp/blender-vision-filter-mcp.mjs`.

## Tool renames (pre-2.4 prompts/scripts)

| Old | Now |
|---|---|
| `get_viewport_screenshot` | `look` (repo: stripped — use file renders + vision analyze) |
| `get_object_info` | `get_scene_info(root=...)` or `execute_blender_code` |
| `search_polyhaven_assets`, `get_polyhaven_categories`, `get_polyhaven_asset_preview`, `search_sketchfab_models`, `get_sketchfab_model_preview`, `search_polypizza_models` | `search_assets` |
| `download_polyhaven_asset`, `set_texture`, `download_sketchfab_model`, `download_polypizza_model` | `import_asset` |
| `generate_hyper3d_model_via_text/images`, `generate_hunyuan3d_model`, `generate_tripo_model` + their `poll_*`/`import_generated_asset*` | `generate_3d` |
| `export_scene`, `describe_node_type`, `bpy_api_lookup` | `execute_blender_code` (capabilities list still advertises `bpy_api_lookup`/`describe_node_type` on our 2.7.x build — treat as aliases/legacy) |

## Changelog highlights

- **2.6.0**: `render_cloud` (RenderBoy cloud Cycles renders).
- **2.4.0**: `generate_image`/`generate_video` blockout-to-video; licence
  moved to **GPLv3+** (≤2.3.4 stays MIT) — our security_note strings
  already record this.
- **2.1**: `uvx mcp-for-blender setup` one-command client+addon install;
  Codex plugin (live viewport, thumbnail pickers, @-mentions); addon
  self-update on startup.
- Tool consolidation (the rename table above) landed in the 2.4/2.5
  series; `get_guide` + `guide://` resources added same wave.
- One-command update for everything:
  `uvx mcp-for-blender@latest update` (updates server AND every installed
  addon copy, keeps `.bak`; `--dry-run` previews). Our pin is `@2.7.1`
  (bumped from 2.7.0 on 2026-12-31 across `tools/mcp/blender-vision-filter-mcp.mjs`,
  `opencode.json`, `.kilo/kilo.jsonc`, Devin `mcp_config.json`, Windsurf
  `mcp_config.json`).

## Troubleshooting (official)

- `spawn uvx ENOENT`: GUI clients don't inherit terminal PATH — use the
  absolute `uvx` path in client config (our wrapper avoids this by going
  through `node` + absolute paths).
- Connection refused: addon enabled? 3D viewport sidebar → MCP for Blender
  tab → Connect; port 9876 free; only ONE MCP client at a time.
- 180 s timeouts: split prompts (layout → materials → lighting).
- Poly Haven downloads block Blender's UI thread — request 1k/2k unless
  hero-close.
- Poly Pizza CDN (`static.poly.pizza`) Cloudflare-blocks datacenter/VPN
  IPs — retry on residential or download `.glb` manually and import.
- First command after connect sometimes fails silently — retry once.
- Addon/server version mismatch: `uvx mcp-for-blender@latest update`,
  restart client, toggle addon.
- `get_addon_status(update=True)` does the same update through the MCP
  tool when the agent detects drift.

## Writing portable bpy (upstream `bpy` guide rules)

- Look shader nodes up by **type**, never name (names are localized):
  `next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")`.
- Never hardcode enum identifiers — read them from the API
  (`bl_rna.properties[...].enum_items`).
- Material colors go on **shader node inputs**;
  `material.diffuse_color` only affects the viewport.
- `scene.render.engine` under-reports — read current value, assign
  inside `try/except TypeError` (message lists valid engines).
- Imported/generated models arrive at arbitrary scale — size via reported
  `world_bounding_box`, put on ground.

## Related

- [[blender-5-3-bpy-api-compatibility-cheatsheet-2026|blender-5-3-bpy-api-compatibility-cheatsheet-2026]] :see-also
- [[blender-detail-quality-2026|blender-detail-quality-2026]] :see-also
- [[blender-headless-vs-mcp-character-pipeline-operations-guide-2026|blender-headless-vs-mcp-character-pipeline-operations-guide-2026]] :see-also
- [[stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026|stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026]] :see-also
- [[blender-mcp|blender-mcp]] :see-also
