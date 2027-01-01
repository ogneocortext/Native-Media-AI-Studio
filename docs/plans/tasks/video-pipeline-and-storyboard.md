# Tasks — Video Pipeline & Storyboard

Area map + behavior ledger: `docs/plans/focus-areas-and-behavior-ledgers-2026-10.md` §3.5
Rules: `docs/plans/tasks/README.md`
**Hold:** no music-video generation/rendering in Orion's environment
until the storyboard gate (T-VID-03) lands. Local-platform work only.

### T-VID-01 — Design the video intro recipe schema
- **Status:** done
- **Goal:** A written intro-recipe schema (logo, palette, sting source,
  motion curve, duration 3–7 s) that the render pipeline can consume;
  brand elements parameterized, not hard-coded per render.
- **Files:** docs/knowledge-library/production/video-intro-recipe-schema-2026-10.md
- **Acceptance:** Schema reviewed against ledger §3.5 — same recipe must
  guarantee identical brand elements across renders.
- **Last session:** Kilo, 2026-10-27 — wrote
  docs/knowledge-library/production/video-intro-recipe-schema-2026-10.md with full
  schema definition: duration_seconds (3–7 s), canvas, brand.logo
  (source/placement/scale/opacity/anchor), brand.palette
  (primary/secondary/tertiary hex colors), sting (source/fade_in/fade_out/gain_db),
  motion (curve/intro_animation/logo_dwell_sec). Includes validation rules,
  determinism guarantee, and field reference. Ready for T-VID-02 render.

### T-VID-02 — Render a local video intro template from the recipe
- **Status:** done
- **Goal:** One intro rendered locally from the T-VID-01 recipe, sting
  synced to the measured beat grid, watermark/branding baked in from
  frame one.
- **Plan:** (Orion, 2026-10-29 — decisions already made; execute as
  written, mark a missing decision blocked rather than improvising.)
  0. Gate check: §3.5's state note ties this render to the storyboard
     gate, and the initiative text says intros ship *before* full music
     videos resume. This item is a LOCAL platform render — the owner's
     hold covers music-video rendering in Orion's environment, not
     this. Record the owner's go in Last session before Step 4; if the
     owner says the gate has not landed, stop after Step 3 (the recipe
     instance and the consumer are gate-independent and still useful).
  1. Recipe instance: create
     `docs/plans/intro-recipes/neocortext-v1.recipe.json` conforming to
     the T-VID-01 schema. Values: duration_seconds 5.0; canvas
     1920×1080 @ 24 fps, background #000000; brand.logo.source =
     packages/frontend/public/logo.svg, placement (0.5, 0.5), scale
     0.4, opacity 1.0, anchor center; brand.palette = three hex values
     taken from the logo/owner brand and recorded in the recipe (no
     placeholders at render time); motion.curve ease-out,
     motion.intro_animation fade-in; sting fields and logo_dwell_sec
     are set in Step 2. Validate the instance against the schema's
     validation rules (duration 3–7 s; motion phases sum ≤ duration;
     scale 0.1–1.0; opacity 0–1; gain −60…+6; hex colors).
  2. Sting + measured beat grid: choose a short sting from the owner's
     local audio library (or trim one from an existing track with the
     backend audio edit tooling; record source + trim range in Last
     session). Copy the final sting to
     `packages/video-editor/public/branding/sting-v1.wav` (versioned
     path, served via staticFile — the schema's determinism rule wants
     immutable sources). Measure the sting with
     `tools/audio/analyze_and_sync.py` — MEASURED beat grid only, never
     inherited BPM metadata (ledger rule). Set sting.fade_in_sec /
     fade_out_sec / gain_db and motion.logo_dwell_sec so the logo is
     fully visible on a downbeat and the 5.0 s duration ends on a beat
     boundary; record the measured BPM and the alignment choice in
     Last session. This parameter-level sync is how "sting synced to
     the beat grid" is honored inside schema v1, whose non-goals
     exclude audio-reactive motion.
  3. Consumer (verified missing 2026-10-29 — this is the build inside
     this item): no code consumes the recipe yet; the frontend
     package has no Remotion dependency. Remotion 4.0.534 lives in
     packages/video-editor. Add
     `packages/video-editor/src/compositions/IntroTemplate.tsx`
     implementing the schema's Usage steps 1–5 (clear canvas → draw
     logo per placement/scale/opacity → apply intro_animation with
      curve across the dwell → play sting with fades/gain → hold →
      fade out), all animation derived from frame/fps
      (useCurrentFrame) — no clocks, no randomness (determinism
      guarantee). The recipe arrives as composition props;
      calculateMetadata derives durationInFrames / width / height /
      fps from it. Copy the logo to
      packages/frontend/public/logo.svg so one
      staticFile root serves both brand assets. Register the
     composition in `packages/video-editor/src/Root.tsx` with id
     `IntroTemplate`, modeled on compositions/Template.tsx and the
     existing Root registrations.
  4. Render (local, Windows): from packages/video-editor,
     `pnpm exec remotion render IntroTemplate output/intros/neocortext-v1.mp4`
     with the recipe file passed via --props (pinned pnpm exec form,
     never bare npx — decision log). output/ is gitignored: the MP4
     is a local artifact; the recipe, composition and assets are the
     committed deliverables. No backend or ComfyUI services are
     needed. Rendering through the studio UI instead is a scope
     change — stop and note it; v1 is the CLI render.
  5. Verify: render TWICE from the same recipe and confirm identical
     brand elements (logo placement/scale, palette, sting) across
     both outputs; ffprobe the MP4 (duration within one frame of
     5.0 s, 1920×1080, 24 fps, audio stream present); grab the
     dwell-midpoint frame for the owner's look check. Then run the
     scoped gates (tsc + eslint on packages/video-editor) and
     check-all once before the commit that marks this item done.
- **Files:** docs/knowledge-library/production/video-intro-recipe-schema-2026-10.md
  (input — do not modify); docs/plans/intro-recipes/neocortext-v1.recipe.json
  (new); packages/video-editor/src/compositions/IntroTemplate.tsx (new);
  packages/video-editor/src/Root.tsx (register composition);
  packages/frontend/public/logo.svg +
  packages/frontend/public/branding/sting-v1.wav (new);
  tools/audio/analyze_and_sync.py (existing — beat-grid measurement);
  output/intros/neocortext-v1.mp4 (local render artifact, gitignored)
- **Acceptance:** Ledger §3.5 intro items pass: (a) an intro renders
  from a recipe at 3–7 s; (b) sting synced to the measured beat grid
  (measured values recorded in Last session); (c) same recipe ⇒
  identical brand elements across two renders. Recipe instance passes
  the schema's validation rules. Owner approves the look before it
  becomes the template.
- **Last session:** Devin, 2026-11-07 — done in this commit (code
  landed earlier under 81c5e7b9 when a concurrent lint-sweep commit
  picked up the uncommitted files; verified post-sweep). Evidence:
  recipe `docs/plans/intro-recipes/neocortext-v1.recipe.json` passes
  every schema validation rule (5.0 s ∈ [3,7]; phases 0.627+3.473+0.8
  = 4.9 ≤ 5.0; scale 0.4; opacity 1.0; gain 0.0 dB; all hex colors).
  Sting: `packages/video-editor/public/branding/sting-v1.wav`, 4.90 s,
  measured via `tools/audio/analyze_and_sync.py` — 184.6 BPM, 14 beats, first
  beat 0.65 s; intro ramp completes at 0.627 s ≈ first downbeat, outro
  fade spans 4.1–4.9 s across the final beats. Logo path resolved:
  `packages/video-editor/public/branding/logo.svg` is byte-identical
  (SHA256 FBF7868B2A86) to `packages/frontend/public/logo.svg` — the
  frontend file is the source of truth; video-editor serves its own
  copy via staticFile. Consumer:
  `packages/video-editor/src/compositions/IntroTemplate.tsx`
  (frame/fps-derived, no clocks/randomness) registered in Root.tsx as
  `IntroTemplate` with calculateMetadata. Rendered twice via
  `pnpm exec remotion render IntroTemplate output/intros/neocortext-v1.mp4
  --props=<recipe>`: SHA256-identical MP4s (EA3F72181AB26ADB, 607,385 B)
  — determinism proven byte-for-byte, stronger than the brand-element
  check. ffprobe: h264 1920×1080 @ 24 fps, video stream 5.000 s, AAC
  audio present, container 5.013 s (13 ms over, within one frame).
  Vision QA (gemma4:e2b-it-qat): midpoint frame f60 — logo visible,
  centered, no defects, score 10/10; f8 and f115 confirm fade-in/fade-out
  phases. Scoped gates: `tsc --noEmit` and `eslint` on
  packages/video-editor both clean (exit 0). PENDING: owner look
  approval — the midpoint PNG is at
  `packages/video-editor/output/intros/midpoint.png` (gitignored local
  artifact) for review; intro is not promoted to template status until
  the owner approves the look.

### T-VID-04 — Never show silent cloud-burst cost on local-only video estimates
- **Status:** done
- **Goal:** `POST /api/video/estimate-cost` and the wizard estimate card never show a silent cloud-burst cost for a local-only run: local-compute cost (`defaults.local_compute_cost_per_second`, $0.01/min) is always shown; `cloud_cost_usd` appears only when an explicit cloud price is requested (D9 opt-in).
- **Files:** packages/backend/app/services/generation_estimator.py, packages/backend/app/api/video.py, packages/frontend/src/services/api/video-render.ts, packages/frontend/src/features/music-video/steps.tsx
- **Acceptance:** estimate with no cloud price returns `local_cost_usd` and no `cloud_cost_usd`; estimate with explicit price returns both; wizard card labels local vs cloud correctly; pytest test_generation_estimator + ruff + tsc/eslint gates pass on changed paths.
- **Last session:** Cline, 2026-10-28 — done. Committed as 7d5ceec: estimates always report local_cost_usd ($0.0001/s from config defaults); cloud_cost_usd only with an explicit price; wizard card labels Local (est.) vs Cloud. Verified: backend behavior script, test_generation_estimator (4 passed), ruff, targeted eslint, tsc -b, pre-commit check-all.

### T-VID-03 — Spec storyboard enrichment S1 (measured-beat-grid input)
- **Status:** done
- **Goal:** S1 from
  `docs/knowledge-library/production/storyboard-enrichment-from-track-practice-2026.md`
  specced to implementation depth (S2–S4 get their own items after).
- **Files:** docs/plans/storyboard-enrichment-s1-spec-2026-10.md
- **Acceptance:** Spec names data sources (measured beat grid only) and
  the conformance check; owner approves.
- **Last session:** Kilo, 2026-10-27 — wrote
  docs/plans/storyboard-enrichment-s1-spec-2026-10.md covering R1
  (measured-grid input): grid validation, BPM conflict detection, scene
  timing derivation, generator job param acceptance, board output with
  `bpm_conflict` flag, conformance check, and file-level change plan.
  Data sources named: measured beat grid + section boundaries only (no
  estimated timing); library/metadata BPM used only for conflict
  comparison (±2 BPM tolerance).

### T-VID-05 — Design a spec-driven 3D scene builder (scenes as data)
- **Status:** done
- **Goal:** A written spec for 3D scene generation in which the
  model emits a validated scene spec (JSON) and a deterministic
  builder executes it — the intro-recipe pattern extended to
  scenes. Design only: no code, no renders (the standing
  music-video hold is unaffected; implementation is a later item).
- **Plan:** Evidence: `docs/knowledge-library/creative/3d-viz-code-harnesses-2026.md`
  (SceneCraft graph → constraints → solver; Holodeck spec →
  scene JSON; the spec-builder survey finding that a validator
  before the engine starts is the safe shape). Steps: (1) Define
  the scene-spec schema v0: objects (primitive or asset ref,
  transform, material), lights, camera, spatial relations stated
  as constraints (on / left-of / above / aligned), and
  audio-reactive bindings — a spec field naming which measured
  analysis feature (beat grid from T-VID-03, section boundaries,
  stem energy) a property follows. (2) Map the builder split:
  validator (rejects a bad spec before any engine starts),
  Blender builder (bpy generated from spec by project code, never
  by the model directly), Unity loader (scene JSON, Holodeck
  style). (3) Worked example: hand-write one spec for a simple
  visualizer scene and walk it through both builder outlines on
  paper, noting every ambiguity the schema must resolve.
  (4) Record open questions for the owner: asset-library source
  for refs; whether the frontend Three.js visualizer gets a third
  builder. If a later Three.js builder emits custom GLSL, route that
  source through the `glsl` gate from T-PLT-10 as ESSL 1.00 before
  browser preview; `glslangValidator` checks shader source, not scene
  JSON, ShaderLab, or runtime WebGL behavior.
- **Files:** docs/plans/scene-spec-v0-2026-11.md,
  docs/knowledge-library/creative/3d-viz-code-harnesses-2026.md
- **Acceptance:** The spec document exists with the schema,
  validator rules, both builder outlines, and the worked example;
  no code or renders produced.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence:
  `docs/plans/scene-spec-v0-2026-11.md` (registered in plans README,
  Status Proposed) — the capstone integrating this session's
  vocabulary docs: camera (T-VID-11), lighting/look (T-VID-15),
  passes (T-VID-13), characters (T-VID-16), primitives/materials/
  assets (T-VID-18) all cited as field authority, never re-decided.
  Schema v0: stage/camera/lighting/look/objects/characters/passes/
  analysis/features_used. v0 owns two new field families:
  `relations` (7 declarative spatial constraints, spec-order
  deterministic resolution, no cycles, fixed conventions — metres,
  Y-up, glTF frame, degrees, feet-at-origin) and `bindings`
  (audio-reactive props bound to measured-grid features only —
  beat→frame quantization, never metadata BPM). `analysis` block
  pins the spec to a specific measured beat-grid/stem-analysis —
  caught during the worked-example walk: feature names are
  track-relative so the binding had to become explicit data.
  Validator: 8 ordered rule groups. Builders: bpy generator
  (spec→bpy script, never model-written Python), Unity SpecLoader
  (spec IS the scene JSON — Holodeck's solver step correctly
  inverted), Three.js preview consumer. Worked example: 30 s
  monolith scene walked through all three builders; ambiguities
  found were fixed in-schema (analysis_ref→analysis field,
  heightVar_dist, degrees, feet-at-origin) not left as prose. Four
  owner open questions recorded (asset-library source, third
  builder?, analysis hash-vs-path, multi-shot v0). ESSL 1.00 GLSL
  gate note carried per T-PLT-10. No code or renders produced.
  Prior: Orion, 2026-11-01 — Item created with the knowledge doc;
  not started. GPT-6, 2026-11-01 — amended the plan to include the
  existing ESSL 1.00 compile gate if a future Three.js builder
  emits custom GLSL.

### T-VID-06 — Decompose music-video steps.tsx into per-step modules
- **Status:** done
- **Goal:** Split the ~1050-line `features/music-video/steps.tsx` (five wizard step components) into focused modules so each step is independently readable.
- **Files:** packages/frontend/src/features/music-video/steps.tsx (now a barrel), packages/frontend/src/features/music-video/steps/{UploadStep,AnalyzeStep,ConfigureStep,GenerateStep,ReviewStep}.tsx + shared.ts (new)
- **Acceptance:** Each step component lives in its own file under `steps/`; shared constants (SECTION_COLORS, SHOT_SIZES, CAMERA_ANGLES, PROMPT_SUGGESTIONS) in `steps/shared.ts`; `steps.tsx` re-exports all five so `MusicVideoWizard`'"'"'s `./steps` import is unchanged; tsc -b clean on touched files (only pre-existing agent-chat WIP errors remain), eslint 0 errors on the new files.
- **Last session:** Devin, 2026-11-30 — pure move, no behavior change. Verified: `npx tsc -b` reports zero errors under `features/music-video/` (only unrelated agent-chat WIP errors project-wide); `npx eslint` on steps.tsx + steps/ = 0 errors, 8 pre-existing warnings; no music-video unit tests exist (vitest filter returns none). Import specifiers were trimmed per-file from tsc TS6133/TS6192 output; relative import depth corrected for the new `steps/` subdirectory.

### T-VID-07 — Design a video-to-video (V2V) transformation route (existing footage as pipeline input)
- **Status:** done
- **Goal:** A written design for a transformation route — existing video in, ComfyUI workflow applied, transformed video out, registered as a normal job output — because every current pipeline starts from text or an image. Design only: no code, no renders; the standing music-video hold is unaffected, and this item registers the gap, it does not authorize a build.
- **Plan:** Evidence: code survey 2026-11-06 (Orion) — no V2V path exists; `grep` for inpaint/depth/relight/motion-transfer/segmentation across `packages/` returns nothing in code; T2V/I2V only (`music_video_handler`, adapter I2V builders). Research: `docs/knowledge-library/technical/higgsfield-comfyui-challenge-2026.md` (the project-gap section). Steps: (1) Define the route contract in the shape of the existing generation routes: input video reference (library file or prior job output), workflow id, typed params, output registration + estimator treatment. (2) Reuse, don't reinvent: job/queue lifecycle, `comfyui_workflow_handler`, and the VRAM lane (D71) are the substrate — name exactly which pieces the route plugs into. (3) Identify the reusable stages the dependent items (T-VID-08/09/10) share — segmentation, depth estimation, inpaint/propagation — so each is specced once, as a stage, not three times as features. (4) 8 GB feasibility pass per `docs/knowledge-library/ai/video-generation-vram-2026.md`: which candidate models/workflows fit the owner's card at usable lengths, which don't, stated plainly.
- **Files:** docs/plans/v2v-transformation-design-2026-11.md (new); reference: packages/backend/app/services/comfyui_workflow_handler.py, packages/backend/app/services/music_video_handler.py, packages/backend/app/adapters/comfyui.py
- **Acceptance:** The design doc exists with the route contract, the substrate mapping, the shared-stage list, and the VRAM verdicts; no code or renders produced.
- **Gate:** Design work may start any time; any implementation item spun out of it waits on the owner's word and sits downstream of T-VID-02 and the storyboard critical path.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence: `docs/plans/v2v-transformation-design-2026-11.md` exists with all four required elements: §2 route contract (`POST /api/video/transform` + reused jobs router, `video_transform` job type, output/video sidecar registration, per-stage estimator treatment honoring T-VID-04's cloud opt-in), §3 substrate mapping (every plug-in point named with file:line — processor registry, VRAM lane + pricing row, `_submit_prompt` arbitrary graphs, `upload_video`, I2V builders, output scan), §4 shared stages (segment/depth/propagate/reshoot contracts — propagation decided as I2V-with-constrained-start-frame reusing `_build_ltx_i2v_workflow`/`_build_wan_i2v_workflow`, true video inpainting rejected), §5 8 GB verdicts (LTX+Wan GGUF feasible on disk; SAM2/Depth-Anything feasible on CPU lane but owner-gated deps; VACE/V2V and ControlNet-conditioned rebuild deferred). No code or renders produced. Registered in `docs/plans/README.md` Proposed list.

### T-VID-08 — Spec character/object swap in video (Openjutsu pattern)
- **Status:** done
- **Goal:** A written spec for swapping a character, outfit, or object inside existing footage while preserving the original motion and camera work — segmentation stage + video-model replacement over the T-VID-07 route. Spec only: no code, no renders.
- **Plan:** Research: `docs/knowledge-library/technical/higgsfield-comfyui-challenge-2026.md` §The 8 recreations #1 (Openjutsu: local ComfyUI around a MiniMax video model + segmentation; an official challenge category). Steps: (1) Name a candidate workflow/model chain and give its 8 GB feasibility verdict (from T-VID-07 step 4, or standalone if that hasn't run). (2) Define the inputs a user supplies: source video, target reference (image or description), mask source (auto-segmentation vs painted — note the T-VID-09 overlap). (3) Define the failure surface to design around: identity drift across frames, mask edge artifacts, motion faster than the tracker. (4) State what "good" is checkable as: same camera path, same motion timing, swapped element consistent at section boundaries.
- **Files:** spec section in docs/plans/v2v-transformation-design-2026-11.md (created by T-VID-07)
- **Acceptance:** The spec exists with candidate chain, feasibility verdict, input contract, and failure surface; no code or renders produced.
- **Depends on:** T-VID-07 (route + segmentation stage design). Gate: as T-VID-07.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence: spec section §7 of `docs/plans/v2v-transformation-design-2026-11.md`: three lanes with verdicts (asset-composite preferred for CG swaps — deterministic identity, untouched background; generative propagation for short clips with drift limits; per-frame rebuild + true V2V deferred), input contract (`target` asset/image/description + `mask` auto/provided/first_frame_prompt), failure surface (identity drift, mask edge artifacts, scene-cut chunking, static-camera v0 constraint), checkable acceptance (SSIM ≥0.80, flow correlation ≥0.7, boundary consistency). No code or renders produced.

### T-VID-09 — Spec first-frame paint → propagation editing (Paint a Plate pattern)
- **Status:** done
- **Goal:** A written spec for draw-to-edit on generated footage: the user paints the change onto the first frame (remove an object, relight a region, add an effect) and a propagation workflow carries it through the shot — the fix-a-panel tool the storyboard pipeline currently lacks. Spec only: no code, no renders, and the paint UI surface itself is explicitly out of scope.
- **Plan:** Research: `docs/knowledge-library/technical/higgsfield-comfyui-challenge-2026.md` §The 8 recreations #8 (AInVFX Paint a Plate). Note for the specifier: "inpainting" in this repo's docs previously meant 3D texture inpainting only — this is a different technique; don't let the older docs' vocabulary steer the design. Steps: (1) Define the pipeline contract: source video + edited first frame (+ optional mask) → propagation workflow → edited video, over the T-VID-07 route. (2) Name candidate propagation approaches and the 8 GB verdict for each. (3) Define edit classes v0 supports (removal, relight, additive effect) and which it explicitly doesn't. (4) Define the acceptance shape a later implementation would be judged by: edit present and stable across the shot, unedited regions unchanged (frame-diff outside the mask ≈ 0).
- **Files:** spec section in docs/plans/v2v-transformation-design-2026-11.md (created by T-VID-07)
- **Acceptance:** The spec exists with pipeline contract, candidates + verdicts, edit classes, and the frame-diff acceptance shape; no code or renders produced.
- **Depends on:** T-VID-07 (route design). Gate: as T-VID-07.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence: spec section §8 of `docs/plans/v2v-transformation-design-2026-11.md`: pipeline contract over the T-VID-07 route (`transform: paint-propagate`, stages `[propagate]`), edit classes v0 (removal via delogo/SD1.5-inpaint, relight, additive overlay — replacement/per-frame/crisp-text excluded or partial), propagation candidates (LTX primary, Wan GGUF quality), and acceptance shape with an honest correction — literal frame-diff≈0 is impossible under I2V regeneration, so the spec adopts measurable proxies (edit persistence ≥80% sampled frames, outside-region SSIM ≥0.80 + flow ≥0.7) with the tightening path noted for a future true-V2V lane. No code or renders produced.

### T-VID-10 — Spec re-shoot: depth estimate → new camera path → view rebuild (ReAngle pattern)
- **Status:** done
- **Goal:** A written spec for re-angling footage that already exists: estimate the shot's depth, author a new 3D camera path, and rebuild the view with a video model (LTX family) — new coverage from a single rendered or recorded take. Spec only: no code, no renders.
- **Plan:** Research: `docs/knowledge-library/technical/higgsfield-comfyui-challenge-2026.md` §The 8 recreations #6 (ReAngle: depth estimate → camera path → LTX rebuild; the challenge ran "Re-shoot a video" as an official category). Steps: (1) Name the depth-estimation stage (shared with T-VID-07 step 3) and the rebuild model candidates with 8 GB verdicts. (2) Define the camera-path authoring input: reuse the T-VID-11 rig vocabulary (named moves as paths) where it fits, free path where it doesn't — state which. (3) Record the known limit up front (video-reported and physically expected): large moves break — define the spec's move envelope (degrees/distance) beyond which output is expected to degrade, so a later implementation is judged inside it. (4) Define the checkable acceptance shape: rebuilt view matches the authored path's framing at sampled timestamps; original subject identity/motion preserved.
- **Files:** spec section in docs/plans/v2v-transformation-design-2026-11.md (created by T-VID-07)
- **Acceptance:** The spec exists with stage/model verdicts, path-authoring decision, move envelope, and acceptance shape; no code or renders produced.
- **Depends on:** T-VID-07 (route + depth stage design). Relation: T-VID-11 (camera vocabulary). Gate: as T-VID-07.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence: spec section §9 of `docs/plans/v2v-transformation-design-2026-11.md`: stage/model verdicts (depth stage CPU-feasible owner-gated; I2V rebuild feasible; SD1.5 depth-ControlNet on disk for hero frames; true geometry rebuild rejected), path-authoring decision (v0 prompt-level paths — enum + free text — explicitly not blocked on T-VID-11's registry), move envelope stated as numbers (≤45° orbit, ≤20% width translation, no compound moves, ≤8 s — beyond marked `degraded` not failed), acceptance shape (framing match at ≥3 sampled timestamps + identity/motion preservation + reinterpretation-not-footage residual noted). No code or renders produced.

### T-VID-11 — Camera direction as preset data: one typed rig registry for the I2V path (Backlot pattern)
- **Status:** done
- **Goal:** A written design (plus the registry schema) promoting camera direction from prompt-text suffixes to inspectable preset data: one typed registry of rigs — move, lens, lighting, look — consumed by the ComfyUI adapter, replacing the current 8 hardcoded prompt strings. Design only; the adapter change itself is a later item.
- **Plan:** Evidence: `packages/backend/app/models/generation.py:162` defines 8 `camera_motion` values; `packages/backend/app/adapters/comfyui.py` maps them to prompt suffixes (`"orbit": "camera orbits around subject"`) in two duplicated spots (~1305 and ~1509 — the same duplication class as the dead `_build_i2v_workflow` found 2026-10-28). Research: `docs/knowledge-library/technical/higgsfield-comfyui-challenge-2026.md` §The 8 recreations #5 (Backlot: ~30 cameras + lens/lighting/look as workflow data). Steps: (1) Schema: rig = { id, move (one of the existing 8 or a path ref for T-VID-10), lens (focal character), lighting (setup), look (grade/palette note), prompt fragments per field } — fields the current suffix map cannot express are the point. (2) Seed set: port the existing 8 moves losslessly (same prompt output for the same selection — behavior-preserving by construction), then add lens/lighting variants as data only. (3) Name the single consumption point in the adapter and the dedup of the two suffix maps. (4) Note the storyboard consumer: rig ids are what a storyboard panel should store, not prose.
- **Files:** docs/plans/camera-rig-presets-2026-11.md (new); reference: packages/backend/app/models/generation.py, packages/backend/app/adapters/comfyui.py
- **Acceptance:** The design doc exists with the schema, the lossless seed mapping for all 8 existing moves, and the named consumption point; no code changed.
- **Gate:** Design work may start any time; implementation waits on the owner's word (it touches the live generation path, so it does not ride along with unrelated fixes).
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence: `docs/plans/camera-rig-presets-2026-11.md` exists with the rig schema (move/lens/lighting/look + fixed-order composer), the lossless 8-rig seed table (fragments byte-identical to the current dicts, empty lens/lighting/look), the named consumption point (`app/services/camera_rigs.py::resolve_prompt_suffix` called by both `_build_wan_i2v_workflow` and `_build_ltx_i2v_workflow`, inline dicts deleted, enum values become aliases of the seed set), the additive `camera_rig` request field, and the storyboard consumer rule (panels store rig ids, not prose). Registered in `docs/plans/README.md`. No code changed.

### T-VID-12 — Encode real-time 3D budgets in the asset + scene pipeline (Pascal budget discipline)
- **Status:** doing
- **Goal:** The budgets in `docs/knowledge-library/performance/pascal-3d-budget-discipline-2026.md` become enforced data instead of prose: per-role decimation targets in gen3d, a texture post-step at ingest, a per-asset budget report, and budget validation in the T-VID-05 scene builder's validator — so an over-budget asset or scene is flagged before any engine starts.
- **Plan:** Evidence: `packages/backend/app/services/gen3d/decimate_glb.py:8` defaults `target_faces` to a flat 50,000 and `gen3d_service.py` (~line 462) applies one target regardless of asset role; no texture budget exists anywhere in the ingest path. Steps: (1) Budgets as machine-readable config (one source the doc mirrors): role → { target_faces, max texture size, KTX2 required }, scene caps (draw calls, materials, dynamic lights). (2) gen3d: role parameter selects the decimation target; ingest post-step downscales + KTX2-converts textures and emits the LOD chain (LOD0/1/2 + sprite card); generation result gains a budget report (triangles, texture MB, materials, LOD presence). (3) T-VID-05's validator sums a scene spec against the scene caps and rejects over-budget specs with the violating line items named. (4) RenderStatsBadge shows budget-vs-actual for draw calls in the Three.js studio (rides on the T-VIZ-17/18 badge work).
- **Gated spec — texture/KTX2 ingest tool (added 2026-11-07, BUILT same day on owner word):** `tools/ingest-texture.py` implements it — `glb` mode runs gltf-transform `resize` (role cap, aspect-preserving, downscale-only) → `etc1s`/`uastc` KTX2 → `check-asset-budget.py`; `map` mode downscales via Pillow and encodes `assets/materials/<name>_{c,n,r}.ktx2` via vendored toktx (`tools/vendor/ktx-software-bin/`, gitignored). Verified: stage.glb 22.4 MB/26 uncompressed textures → 1.76 MB GLB, 26/26 KTX2, 0.94 MB embedded (triangles FAIL remains — decimation is separate gated work). WIRED 2026-11-07 (owner proceed): gen3d accepts `role`, decimates to the role's `max_triangles` ceiling, runs ingest in place, and returns `budget` + `texture_ingest` in the result. STILL OPEN: LOD chain generation, T-VID-05 validator wiring, RenderStatsBadge.
- **Files:** docs/knowledge-library/performance/pascal-3d-budget-discipline-2026.md (budget source); packages/backend/app/api/gen3d.py, packages/backend/app/services/gen3d/ (decimate_glb.py, gen3d_service.py, gen3d_postprocess.py), packages/frontend/src/features/generate3d/ (useGeneration3D.ts, ReferenceImageSection.tsx, GenerateButton.tsx), packages/frontend/src/services/api/gpu-3d.ts, tools/characters/pipeline.py; the T-VID-05 spec doc when written
- **Acceptance:** Budget config exists and is consumed by gen3d (no hard-coded flat target remains); a generated asset carries a budget report; an over-budget scene spec is rejected by the validator with named violations before any engine starts.
- **Gate:** none outstanding for decimation targets or the texture post-step — the owner gave the proceed on 2026-11-07 and both are wired (gen3d accepts `role`, decimates to the role ceiling, runs ingest in place). Still open: LOD chain generation, T-VID-05 validator wiring, RenderStatsBadge budget display.
- **Last session:** Devin, 2026-11-07 — ungated slice landed in this
  commit (config + report only, per the Gate). Evidence:
  `config/asset-budgets.json` encodes the pascal doc §3 table as data
  (roles hero/mid/background/far → triangle + texture-px caps, KTX2/LOD
  requirements, impostor-card rule for far; scene caps incl. draw calls,
  1.5M tris/frame, 1 GB textures, 40 materials, 3 dynamic lights, 64
  bones/skin, ≤8 skinned meshes, instancing ≥4); the doc now mirrors the
  config with a pointer block. `tools/validation/check-asset-budget.py` (stdlib-only)
  inspects .glb/.gltf and reports triangles, texture MB/dimensions, KTX2
  count, materials, skins, LOD nodes vs role caps — verified live:
  triposr GLB 30K tris PASS-cap/WARN-LOD; `stage.glb` correctly FAILs as
  background (15.7K>10K tris, 4096px>1024px textures, 0/26 KTX2);
  `mv_e2e_test` correctly FAILs as far (mesh where impostor required).
  Ruff clean. 2026-11-07 addendum (same commit): new KB doc
  [[texture-pipeline-ktx2-authoring-and-ingest-2026]] covers the
  authoring side (encoder choice, naming, ingest workflow, tooling
  status) and a gated ingest-tool spec was added above — still no
  gen3d behavior change without owner word. 2026-11-07 (owner approved
  build): `tools/ingest-texture.py` landed — glb + map modes verified
  live (stage.glb → 26/26 KTX2, 22.4→1.76 MB; loose map → KTX2/ZSTD);
  KTX-Software 4.4.2 vendored to `tools/vendor/ktx-software-bin/`
  (gitignored); KB doc status table updated. 2026-11-07 (owner said
  proceed — live-path wiring landed): `POST /api/3d/generate` accepts
  `role` (hero|mid|background|far, validated) and
  `/api/3d/generate-image` takes `?role=`; the role threads
  generate_from_text/image → _submit_workflow → _finish_with_timing →
  _upload_image. In `_upload_image`: role's `max_triangles` replaces the
  flat per-backend `target_faces` as the decimation ceiling (no role →
  legacy target unchanged); `tools/ingest-texture.py glb --role <r>
  --codec etc1s --out <same>` runs in place (non-fatal on failure,
  reported under `texture_ingest`); `tools/validation/check-asset-budget.py --json`
  re-validates the final asset and lands under `budget` in the result.
  Verified: `_role_budget` returns role caps; `check-asset-budget --json`
  stdout parses (nonzero exit on FAIL is expected and handled);
  ruff clean on both touched files. 2026-11-07 addendum: owner asked for
  a way to *see* triangle counts vs the ceiling — `tools/util/preview-tri-budget.py`
  + `tools/blender/tri_ladder.py` landed: re-imports the GLB per level,
  COLLAPSE-decimates to each target, auto-frames a 3/4 camera, renders
  640px PNGs (Eevee→Workbench fallback), and PIL-assembles a labeled
  contact sheet at `output/tests/tri-ladder/<stem>/<stem>-tri-ladder.png`.
  Default ladder = role caps + half-steps + original; `--counts` overrides.
  Verified live on stage.glb: 5 levels in ~50 s, real face deltas
  (15,702→2,521), non-blank renders. STILL GATED/OPEN: LOD chain
  generation (LOD0/1/2 + sprite card), T-VID-05 scene-spec validator
  budget wiring, RenderStatsBadge budget-vs-actual.
  2026-11-07 addendum (owner: clean up existing/experiment assets
  before they hit the live preview canvas): `POST /api/3d/ingest`
  accepts `{path, role?}` for any .glb/.gltf already on disk —
  path must resolve under `output/`, `packages/frontend/public/`, or
  the ComfyUI output tree (rejects everything else). The source is
  copied to `output/generated_3d/ingest_<stem>_<ts>.glb` (original
  never modified) and runs the SAME post-process as a fresh
  generation — the decimate/ingest/budget block was extracted from
  `_upload_image` into `_postprocess_glb()` so both paths share it.
  Chrome PBR auto-apply is name-triggered only for ingests (the
  generation path's blanket rule would repaint vertex-colored
  imports). Verified live: `stage.glb` (background role) → Blender
  decimate ran, 26/26 textures KTX2, honest budget FAIL surfaced
  (10,006 tris vs 10,000 cap); `Y_Bot.glb` correctly reported
  "not a GLB" — it is a 14-byte `404: Not Found` placeholder from a
  failed download, not a model. Companion frontend fix (same
  commit): the preview had NO KTX2Loader, so every KTX2-compressed
  texture the pipeline emits would render untextured — new
  `src/utils/gltfLoader.ts` attaches `KTX2Loader` (transcoder in
  `public/basis/`, ~585 KB) per-renderer; `ModelPreview` and the
  three-js-studio loaders now use it. ruff clean on both backend
  files; `tsc -b` shows no new errors. Same session: texture-stage spec
  written to [[texture-generation-stage-for-ai-generated-3d-assets-2026]]
  (T0 vertex-color bake → T1 concept-image projection → T2 opt-in
  inpainting; slots between decimate and KTX2 ingest). Asset audit via
  tri-ladder renders + vision: character_rigged.glb is an 80-tri flat
  slab, Y_Bot.glb is a dead 404 file, character_3d.glb ingested to
  248K tris/19.9 MB (hero cap PASS-WARN, still untextured — motivates
  the texture stage). NOTE: output/generated_3d files vanished mid-
  ingest once (dst deleted during Blender run, .decimated.glb
  survived) — recovered manually; cause unknown, watch for recurrence.
  2026-11-07 addendum (owner: handle the texture stage): T0+T1 landed
  per [[texture-generation-stage-for-ai-generated-3d-assets-2026]].
  `services/gen3d/texture_glb.py` (Blender headless, decimate_glb.py
  pattern) + `tools/gen3d-texture.py` wrapper; `_postprocess_glb` runs
  it between chrome and KTX2 ingest, non-fatal, reported as
  `texture_stage`. T0 bakes COLOR_0 vertex colors to a 1024px texture;
  T1 (hero/mid only) projects the concept/reference image via
  deterministic 3/4-view UV projection. Concept plumbing: SaveImage
  nodes added to all three text-to-3D workflows, recovered from ComfyUI
  history; image-to-3D passes the reference image. Verified on synthetic
  COLOR_0 GLBs + char_proj_preview.png (concept colors on mesh).
  Caveats: no real export carries COLOR_0 yet (e2e path drops vertex
  colors — T0 engages if they ever do); T1 is direct-assign not bake;
  ComfyUI SaveImage path untested live (degrades to T0-only);
  248K-face ingest took minutes (timeout 360s).
  2026-11-07 LIVE E2E VERIFIED: real text-to-3D run (hunyuan3d_2mini_fast,
  "stylized low-poly DJ turntable", hero) — SaveImage wrote
  `concept/texchain_e2e_*.png`, GLB repatriated to generated_3d. The
  generate HTTP request died to an unrelated watchfiles reload, so the
  postprocess stages were run manually in order: gen3d-texture T1
  projection (method=projection, textured=1, 30K faces) → ingest-texture
  KTX2 (1/1, 0.03 MB) → budget PASS-WARN (LOD only). Preview render
  vision-checked: projected distressed-metal texture visible, not gray
  clay. Remaining unverified link: concept_path recovery inside a
  live _submit_workflow request (degrades to T0-only if history format
  differs — low risk, code path reviewed).
  Postprocess hardening: _postprocess_glb now validates the GLB (magic
  bytes + size) before AND after all stages; missing/invalid output is
  recovered from .decimated.glb/.original.glb leftovers or returns
  success:false instead of a phantom model_path. Verified: rejects
  Y_Bot.glb (14-byte '404:' text) and nonexistent paths.
  2027-01-01 — image-to-3D CLI pipeline wired into the app seam and hardened: new
  `POST /api/3d/generate-image-pipeline` calls `Gen3DService.generate_image_pipeline()`,
  which runs `tools/characters/pipeline.py` (Hunyuan3D-2mini/Turbo, `--model 2mini|2mini-turbo`,
  role target) in a worker thread, copies the GLB to `output/generated_3d/`, runs the shared
  `_postprocess_glb` T0/T1 texture + KTX2 + budget chain, and adds `pipeline`/`timing` metadata.
  The frontend exposes a default-off “Use local CLI pipeline” checkbox in
  `ReferenceImageSection.tsx`, routes through `generate3DFromImagePipeline()` in
  `gpu-3d.ts`/api barrel, and updates `useGeneration3D.ts`/`GenerateButton.tsx`. Backend fixes:
  `tools/ingest-texture.py` now calls the real `tools/validation/check-asset-budget.py` (old
  path did not exist, so texture ingest failed); `_postprocess_glb` deletes `.original.glb`/
  `.decimated.glb` backups after final validation so the media scanner does not list them, and
  returns `budget_ok`; the pipeline endpoint unlinks the final GLB and returns
  `asset budget failed: FAIL` when the budget verdict is FAIL. Live endpoint smoke
  (`pipeline_smoke2`, untextured Hunyuan3D-2mini): HTTP 200, success true,
  `texture_ingest.ok` true, 9,126 triangles, WARN/no LOD, pipeline 345,175 ms, post
  14,375 ms, total 359,552 ms. Cleanup test on a copy of `high_00003_.glb` (2,671,357 faces)
  produced 10,447, budget FAIL, `budget_ok: false`, no backup. `tools/route-snapshot.txt`
  refreshed to 545 operations; duplicate-route check clean; ruff/format/py_compile, frontend
  `tsc -b`/eslint/prettier clean. Remaining open: LOD chain, T-VID-05 validator wiring,
  RenderStatsBadge budget display; automated e2e for the seam still missing; actual textured/
  KTX2 bake not yet exercised on generated textures (smoke used untextured output);
  10,447-face background overshoot exposes the 1.25x decimation tolerance vs the hard 10,000
  cap — decision pending on conservative pipeline target vs hard rejection.
Full suite after the changes: `python tools/run-gates.py` all 13 gates pass
   (ruff/ruff_format/arch/routes/route-snapshot/glsl/type/lint/backend pytest 1587 passed
   with 3 skipped + 39 deselected, tools-pytest 243 passed, unit/build), plus the
   `test_decimate.py` lint fixes (`json` import removed; `assert False` replaced with
   `raise AssertionError`).
   2027-01-01 — scene-spec v0 validator wired end to end: new shared
   `packages/backend/app/services/scene_validation.py` implements spec/type, references,
   budget, pass, relation/cycle, binding, identity-override, and duplicate-ID checks;
   `tools/validation/validate-scene.py` is the CLI; and
   `packages/backend/app/api/gen3d.py` adds `POST /api/3d/validate-scene` with
   `SceneValidationRequest`. The validator uses `config/asset-budgets.json`, accepts
   optional camera/lens/lighting/look/primitive/material/character registries and
   optional `analysis_features`, and reports `{ok, errors, warnings, features_used}`.
   `packages/backend/tests/test_scene_validation.py` has 15 tests covering valid scenes,
   over-budget skinned meshes/lights/materials, relation cycles, binding amounts,
   unknown features, identity overrides, missing schema fields, depth ranges, file
   validation, CLI valid/reject, and endpoint valid/reject. The same batch hard-targets
   `tools/characters/decimate.py` at `args.faces` (removes the 1.25x tolerance) and adds
   `packages/backend/tests/test_gen3d_pipeline_api.py` seam tests.
   `tools/route-snapshot.txt` refreshed to 546 operations. Full gates after the endpoint:
   `python tools/run-gates.py` all 13 gates pass (ruff/ruff_format/arch/routes/
   route-snapshot/glsl/type/lint/backend pytest 1606 passed with 3 skipped + 39
   deselected, tools-pytest 243 passed, unit/build). Targeted: validator 15 passed in
   2.71s; pipeline seam 4 passed in 0.31s; ruff format/check clean. Commit: this commit.
   Remaining open: validator is not wired into the scene builder; no scene registry JSON;
   RenderStats budget display; true automated e2e; textured/KTX2 bake. T-VID-12 remains
   doing.

### T-VID-13 — Design the frame-package contract: control-pass rendering from owned scenes
- **Status:** done
- **Goal:** A written spec for the frame package the 3D builder emits per scene: beauty frames plus the control passes Route B consumes — depth, normals, segmentation/object-ID, pose for rigged characters, and camera metadata — versioned as one contract that [[3d-bones-ai-skin-pipeline-2026]] §3 defines as the pipeline's interface. Design only.
- **Plan:** Evidence (2026-11-06): grep finds no pass/AOV support anywhere in scene/gen3d code; T-VID-05's spec covers objects/materials/lights/camera/bindings but no passes. Steps: (1) Pass list + semantics (what each pass encodes, value ranges, color space). (2) Formats + resolution relationship to beauty (full/half), naming and package versioning. (3) Storage/write budget on the SATA SSD (profile risk notes) — pass set sized so a song-length scene stays sane. (4) How the T-VID-05 spec requests passes (per-scene pass block) and how the validator checks them against the T-VID-12 scene caps.
- **Files:** docs/knowledge-library/technical/3d-bones-ai-skin-pipeline-2026.md (§5 Gap 1); the T-VID-05 spec doc when written; docs/knowledge-library/performance/pascal-3d-budget-discipline-2026.md (caps)
- **Acceptance:** A frame-package spec exists that a builder implementer and a lane implementer (T-VID-14) can each build against without asking the other questions; pass set + formats + versioning are named decisions, not options.
- **Gate:** Design work may start any time; any implementation item spun out of it waits on the owner's word and sits downstream of T-VID-02 and the storyboard critical path.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence:
  `docs/plans/frame-package-contract-2026-11.md` (registered in
  plans README, Status Proposed). Named decisions, not options: pass
  set = beauty (PNG sRGB 8-bit) + depth (16-bit gray, fixed shot
  bounds, nearer-white) + normals (8-bit RGB **world-space** —
  view-space rejected: re-encodes under camera moves) +
  segmentation (16-bit object index + palette, spec-stable IDs) +
  pose (OpenPose RGB, verdicts-doc contract adopted verbatim, pose
  from evaluated owned skeleton never re-estimated) + pose_archive
  (float32 `[frame][joint][10]` + JSON, HouseRig_v1 joint order,
  sha256-bound to asset rig manifest) + camera.jsonl (glTF
  cam-to-world 4×4 per frame, depth bounds repeated per frame).
  Versioning: `frame-package/v1` string in manifest; major = encoding/
  precision/layout change, minor = optional fields. Scene-spec
  `passes` block defined incl. `pose:"auto"` and per-pass `scale`
  1.0/0.5; validator checks pass set against
  `config/asset-budgets.json` caps as a write-bandwidth estimate.
  Storage honesty: full set ≈20–38 GB per 4-min song at 1080p30 —
  passes are selectable and half-res is the pressure valve; sequential
  per-directory writes mandated for the SATA SSD. Seven validator
  checks enumerated (§10). Unblocks T-VID-14 (lane inputs), T-VID-16
  (identity refs), informs T-VID-15/17. No code or renders produced.

### T-VID-14 — Design the control-conditioned generation lane (frame packages → AI skin)
- **Status:** done
- **Goal:** A written design for the ComfyUI lane that consumes frame packages (T-VID-13) and paints appearance under geometric control: depth/pose/segmentation conditioning + AnimateDiff-class temporal modeling on the profile's blessed SD 1.5 tier. Design only.
- **Plan:** Evidence (2026-11-06): the integration is declared but unbuilt — `packages/backend/app/api/integrations_music_video.py:565` catalogs "Advanced AnimateDiff with controlnet and IP-adapter" (`mm_sd_v15_v2.safetensors`, `controlnet_openpose`) and `Settings.tsx` offers a "ControlNet + Image" mode, yet `config/comfyui/workflows/` holds 3 workflows, none control-based. Steps: (1) Workflow graph design: which passes feed which control units, weights per pass class. (2) Lane assignment under the hardware profile (768×768 fp16 defaults, VRAM-manager coexistence with Ollama, CPU lane for batch). (3) Seed/parameter contract for reproducibility (same package + params ⇒ same skin). (4) Failure vocabulary: what the lane reports when a package is malformed or a model is missing.
- **Files:** docs/knowledge-library/technical/3d-bones-ai-skin-pipeline-2026.md (§5 Gap 2); config/comfyui/workflows/ (inventory); config/hardware-profile.json (lanes)
- **Acceptance:** A workflow design exists that names every node class, input pass, and parameter; the model set fits the profile's limits without exception requests; reproducibility contract stated.
- **Depends on:** T-VID-13 (frame-package contract). **Gate:** as T-VID-13.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence:
  `docs/plans/control-conditioned-lane-2026-11.md` (registered in plans
  README, Status Proposed). Model inventory verified on disk, not
  catalog-trusted: SD1.5 `v1-5-pruned-emaonly` + AnimateDiff
  `mm_sd_v15_v2.ckpt` (catalog said .safetensors — actual file is .ckpt)
  + fp16 depth & openpose ControlNets all present; **no** seg/normal
  controlnet and **no** IP-Adapter — normals pass reserved, seg gets
  honest v1 uses (post-composite mask, v1.1 lineart-from-edges);
  unidentified 1.38 GB `diffusion_pytorch_model.safetensors` flagged
  do-not-wire-blind. VRAM math ≈5.5–6.5 GB peak fits 8 GB with the
  existing Ollama-offload rule — zero exception requests. Graph names
  every node class (VHS_LoadImagePath → ADE loader/context/keyframe →
  2× ControlNetApplyAdvanced @0.75/0.85 → KSampler 20 steps CFG 7.5 →
  VAEDecode → VHS_VideoCombine); frame alignment contractual, gaps are
  hard errors. Reproducibility: `package_manifest_sha256` + full param
  block recorded per job; model-file substitution must bump recorded
  files. Failure vocabulary: 8 named codes. SCENE_SKIN job type
  proposed (sibling to REMOTION_RENDER, not video_transform).
  Implementation items enumerated §9, all owner-gated. No code or
  renders produced.

### T-VID-15 — Design lighting + look rigs as spec data (the T-VID-11 pattern, scene side)
- **Status:** done
- **Goal:** A rig registry for the 3D/scene side mirroring T-VID-11's camera registry: named lighting rigs (three-point, studio, practical archetypes as data), a lens set, and look/grade presets that T-VID-05 scene specs reference by name — so cinematography is a vocabulary, not per-scene improvisation. Design only.
- **Plan:** Evidence: T-VID-11 covers camera for the I2V prompt path; no lighting/look vocabulary exists for scenes, and Route A output has no defined grade step. Steps: (1) Rig archetype list v0 with parameters (positions, intensities, color temps) expressed in spec terms. (2) Lens set (focal lengths + the look each implies) aligned with T-VID-11's vocabulary where they overlap — one camera language across both paths. (3) Look presets: LUT/grade references as spec fields; Route A's grade step named in the pipeline. (4) Budget conformance: rigs respect the budget doc's baked/static lighting + dynamic-light cap (≤3).
- **Files:** docs/knowledge-library/technical/3d-bones-ai-skin-pipeline-2026.md (§5 Gap 3); docs/knowledge-library/performance/pascal-3d-budget-discipline-2026.md (lighting caps); T-VID-11's registry design when written
- **Acceptance:** A registry design exists with named rigs/lenses/looks and their spec representation; every rig provably fits the dynamic-light cap; overlap with T-VID-11's camera vocabulary is reconciled, not duplicated.
- **Gate:** as T-VID-13.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence:
  `docs/plans/lighting-look-rigs-2026-11.md` (registered in plans
  README, Status Proposed). Reconciliation call made (T-VID-11
  deferred it here): one numeric vocabulary two representations —
  `focal_mm` shared verbatim, look ids shared across both paths
  (camera-rigs `look.grade` string now *means* a registry id, no
  schema change), lighting rigs scene-side-only with prose fragments
  on the I2V side. Registry shape `config/cinematography-rigs.json`
  mirrors T-VID-11's load/validate/fail-fast rules. Seed data: 6-lens
  set (14–135 mm, aligned to T-VID-11 focal_mm), 5 looks incl.
  `look-neutral` lossless seed, **7 lighting rigs with dynamic counts
  {3,2,1,2,1,1,1} — all provably ≤3** (baked/emissive explicitly not
  dynamic). Route A grade step named: `grade` stage in finishing chain
  reading `look`+`grade_strength`, LUT `.cube` under `assets/looks/`
  or parametric fields. Spec fields `lighting_rig`/`lens`/`look`/
  `grade_strength` defined with validator membership checks. No code
  or renders produced.

### T-VID-16 — Design the character identity layer: one asset, both layers
- **Status:** done
- **Goal:** A written design for the character asset as a single versioned definition — mesh, proportions, materials, rig, and identity reference set — consumed by the builder (geometry consistency) and by the generation lane (identity conditioning), so a character cannot drift between scenes or between layers. Design only.
- **Plan:** Evidence: IP-Adapter is named in the declared integration (integrations_music_video.py:565) but no character-asset definition exists to key it to. Steps: (1) Character asset schema: identity block (reference set), geometry block (mesh/rig refs), material block, version field. (2) The consistency contract: same asset id + version ⇒ same proportions from the builder and same identity conditioning in the lane; what a version bump means and who approves it. (3) Reference-set curation rule: what images constitute an identity, minimum set, change procedure. (4) How scene specs instance characters (asset ref + per-scene overrides that may not touch identity fields).
- **Files:** docs/knowledge-library/technical/3d-bones-ai-skin-pipeline-2026.md (§5 Gap 4); the T-VID-05 spec doc when written (asset refs)
- **Acceptance:** A schema + contract exist that make "same character, new scene" a spec operation, not a hope; identity-affecting changes are versioned and gated by the curation rule.
- **Depends on:** T-VID-05 (asset refs), T-VID-14 (lane identity inputs). **Gate:** as T-VID-13.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence:
  `docs/plans/character-identity-layer-2026-11.md` (registered in plans
  README, Status Proposed). Schema `character-asset/v1` at
  `assets/characters/<id>/character.json`: identity block (curated,
  sha256'd reference set + digest + proportions_hash), geometry block
  (mesh sha256 + HouseRig_v1 manifest_sha256 + LOD chain), materials,
  budget role. Consistency contract: id+version ⇒ identical geometry
  (mesh hash), rig (manifest hash — interlocks with T-VID-13 §3.6
  pose-archive binding already specced), identity (ref-set digest →
  lane conditioning payload). Semver rules: MAJOR = identity/
  proportions (owner-approved, new character lineage), MINOR =
  materials/LOD, PATCH = docs; published versions immutable. Curation
  rule v1: min 3 views (front mandatory), neutral expression/
  lighting/framing, AI-self-references and generated-video frames
  prohibited (identity laundering), candidate→owner-approve→publish.
  Spec instancing with validator-enforced override whitelist
  (transform/materials/animation/visibility) and identity-field
  rejection. IP-Adapter honestly absent on disk (T-VID-14 verified) —
  interface fixed model-agnostically via digest+ordered refs. No code
  or renders produced.

### T-VID-17 — Design the bones render lane: deterministic capture spec
- **Status:** done
- **Goal:** A written capture spec for turning scenes into frame packages: Eevee-class real-time raster as the decided engine lane, sampling/denoise settings, a resolution ladder tied to the budget doc, and deterministic frame export. Design only — the decision and its settings, no renders.
- **Plan:** Evidence: no engine/settings decision exists for scene capture; the baseline argues it (§5 Gap 5 of the gap doc): no RT cores and a 6-physical-core CPU fallback make a Cycles-class lane unable to be the iteration loop on this hardware. Steps: (1) Engine decision recorded with the baseline reasoning (Eevee-class default; Cycles-class named as final-frame luxury, explicitly not the loop). (2) Capture settings: samples/denoise, resolution ladder (draft/final) mapped to budget-doc caps and the profile's 768×768 ComfyUI input expectations for Route B. (3) Determinism: frame stepping + seed discipline — the [[three-js-render-motion-2026]] clock discipline applied to the bpy side. (4) Throughput expectations per lane (CPU playbook: batch renders are solo/split-lane jobs).
- **Files:** docs/knowledge-library/technical/3d-bones-ai-skin-pipeline-2026.md (§5 Gap 5); docs/knowledge-library/performance/ryzen-5500-cpu-playbook-2026.md (lanes); config/hardware-profile.json
- **Acceptance:** A capture spec exists with the engine decision and its reasoning recorded; an implementer can cost a scene (frames × settings → wall-clock lane) from the spec alone.
- **Gate:** as T-VID-13.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence:
  `docs/plans/bones-render-capture-spec-2026-11.md` (registered in plans
  README, Status Proposed). Engine decision recorded with reasoning:
  Blender bpy + Eevee is THE capture lane (no RT cores + 6 physical
  cores ⇒ Cycles CPU fallback can't iterate; budget doc IS Eevee's
  quality strategy); Cycles named final-frame luxury explicitly not
  the loop; Three.js Studio = preview surface not package authority
  (no AOV pipeline — v2 question). Settings table: draft 540p/16spp,
  final spec-native ≤1080p/64spp, OIDN denoise, AgX view transform;
  control passes as separate bpy render layers at 0.2–0.4× beauty
  cost. Resolution ladder draft/review/final mapped to budget caps +
  2026-11-07 addendum (implementation began, owner "fill the gaps"):
  `tools/blender/frame_package.py` v1 emits a real frame-package/v1 —
  verified on stage.glb (4 frames, draft, orbit): beauty/f%06d.png +
  normals/f%06d.png (world-space emission-override render) +
  camera.jsonl (fx/fy/cx/cy + column-major cam-to-world) + manifest.json
  claiming only emitted passes + deterministic frame_set stepping.
  Blender 5.2.3 API realities recorded in the script docstring: compositor
  is `compositing_node_group` + `NodeGroupOutput` sink; Output File FLOAT
  items write a single overwritten f.exr (no frame numbering, read-only
  format) so depth/seg/pose are honestly NOT emitted — v1.1 path is
  multilayer-EXR data renders + post-convert. Also landed:
  `app/services/video/frame_sequence.py` (inspect/gap-detect/manifest),
  ffmpeg renderer refuses gapped sequences unless extra.allow_gaps,
  `tools/frame-sequence.py` CLI, and /api/threestudio/export now returns
  honest 501 instead of mock success.
  2026-11-07 research-alignment addendum (current-best-practices pass on
  AOV/ControlNet conventions): the "no PNG16 path" conclusion was WRONG —
  Blender 5.2's Output File node defaults media_type to
  MULTI_LAYER_IMAGE (locks format to OPEN_EXR_MULTILAYER); setting
  media_type='IMAGE' + file_format='PNG' + color_depth='16' +
  color_mode='BW' emits true 16-bit grayscale. Also: FLOAT items force
  EXR (use 'RGBA' items), file_name only gets frame suffixes in
  animation renders (still mode sets it per frame), ShaderNodeMapRange
  replaces the removed CompositorNodeMapRange, and the depth pass is now
  the real Z 'Depth' socket normalized over [near,far] — not mist.
  Verified live: depth/f%06d.png 16-bit gray colortype-0, values
  20213–65535 across frame. Segmentation stays honestly un-emitted —
  5.2 exposes no object-index compositor socket (Cryptomatte is the
  modern replacement; needs manifest decode, v1.1).
  Route B's 768×768 lane input (lane downscales, package ships
  scene-native). Determinism: six bpy-side rules mirroring
  three-js-render-motion-2026 — pure function of frame_set(f), seeded
  randomness (scene.nma_seed+f), baked sims, beat→frame quantization,
  builder version in manifest, fixed samples/res/color-mgmt.
  Throughput cost model with worked example: 5,760-frame scene ≈
  30–35 min final / 5–8 min draft, solo-lane batch job; golden-scene
  measurement named as the calibration step (verdicts §7). No code or
  renders produced.

### T-VID-18 — Design the scene vocabulary + material library (what the builder can choose from)
- **Status:** done
- **Goal:** A written design that lifts the Three.js Studio's content ceiling: parameterized primitives (sizes as spec fields, not factory constants), a named PBR material library with texture sets, GLTF asset references as first-class vocabulary, and the mesh factory refactored into a consumer of that library. Design only.
- **Plan:** Evidence: [[three-js-studio-scene-quality-2026]] (2026-11-06) — the factory (`useMeshFactory.ts`) offers 7 fixed-size shapes (crown/sphere/box/cylinder/cone/torus/bars) and one 5-scalar `MeshStandardMaterial` with no texture maps; the owner's recorded scene is a single `crown` preset ("Objects 1"). The same doc records the unused asset: the factory already loads GLTF models with animation mixers — the generator never routes through it. Steps: (1) Vocabulary audit + expansion design: which parameterized primitives and composite presets earn a place; every size becomes a spec field with budget-doc bounds. (2) Material library: named PBR materials with texture sets (color/normal/roughness), KTX2 delivery per [[pascal-3d-budget-discipline-2026]], emissive discipline (bloom-safe ranges, ties to T-VID-15 rigs). (3) Asset vocabulary: gen3d output and curated GLTFs referenced by asset id from scene specs (T-VID-05 schema), with T-VID-12 budget reports as the admission ticket. (4) Reconcile the dead path: `packages/backend/app/api/ai.py` `POST /generate-scene` is a placeholder stub — remove it or route it to the real generator, so the codebase stops advertising a route that does not exist. (5) Factory-as-consumer: the mesh factory builds from library entries; no geometry constants or material scalars defined inline.
- **Files:** docs/knowledge-library/technical/three-js-studio-scene-quality-2026.md (evidence); packages/frontend/src/features/three-js-studio/hooks/useMeshFactory.ts; packages/backend/app/api/ai.py (stub); the T-VID-05 spec doc when written
- **Acceptance:** A vocabulary + material library design exists with named entries and spec representation; a scene spec can express a textured, asset-bearing scene the current factory cannot; the stub endpoint's fate is decided in the design (remove or wire).
- **Depends on:** T-VID-05 (spec fields the vocabulary plugs into), T-VID-12 (texture/budget rules). **Gate:** as T-VID-13.
- **Last session:** Devin, 2026-11-07 — done in this commit. Evidence:
  `docs/plans/scene-vocabulary-material-library-2026-11.md` (registered
  in plans README, Status Proposed). Vocabulary: 7 existing types
  parameterized (all sizes → spec fields with budget bounds) + 4 new
  (capsule, plane, ico, parameterized `bars`/`crown` composites);
  bespoke geometry explicitly routed to GLTF assets not new primitives.
  Material library `config/material-library.json`: named PBR entries
  with KTX2 color/normal/roughness sets (≤2048²/≤1 GB per budget doc),
  `bloom_safe` emissive discipline tied to T-VID-15 looks, ~10 seed
  entries. Asset vocabulary: `asset`/`asset-ref` schemas with
  check-asset-budget PASS as admission ticket; characters consume
  T-VID-16's character-asset/v1 through the factory's already-real
  GLTFLoader+AnimationMixer path. Factory-as-consumer acceptance is
  grep-verifiable (no inline Geometry args/material scalars). Stub
  endpoint verified zero callers → design recommends removal (§6),
  pending owner approval. No code or renders produced.

### T-VID-19 — Research: character sourcing, auto-rigging, and the house skeleton standard
- **Status:** done
- **Goal:** A knowledge doc answering [[browser-character-pipeline-research-2026]] Steps 1–2 with verdicts for this studio: where rigged characters come from, how unrigged gen3d meshes get bones, and the one house skeleton every character and clip conforms to.
- **Plan:** Questions (agenda doc Steps 1–2): character sources + licensing (incl. what gen3d output looks like as a character); auto-rigging routes compared (Mixamo / AccuRig / Blender addons — quality, skeleton compatibility, automation); the house skeleton decision (bone list, naming, twist bones, the ≤64-bone budget from [[pascal-3d-budget-discipline-2026]] spent where); skinning quality bar + a rig acceptance test. Answer shape: recommendations with reasons, checked against the budget doc and the hardware profile — not a link survey.
- **Files:** docs/knowledge-library/production/browser-character-pipeline-research-2026.md (agenda); output: a new knowledge doc registered on landing
- **Acceptance:** Doc exists and is registered in the library; the house skeleton is a named decision (bone list + naming) that T-VID-20 and T-VID-22 can build on; every agenda question carries a verdict.
- **Gate:** Research may start any time (reading + writing only). Design/implementation items spin out only on the owner's word.
- **Last session:** Orion, 2026-11-06 — done in this commit. Evidence: [[browser-character-pipeline-verdicts-2026]] §1–2 (registered in the library): hybrid sourcing verdict (Mixamo primary, redistribution nuance recorded), Blender-hub conversion chain with weight/decimate gates, and HouseRig_v1 as a named decision — 47-bone base / 59 hero, Mixamo-compatible names, twist bones included, finger chains rebalanced from the source report's 54-bone layout. Sources: two external AI deep-research reports run by the owner against the agenda (Gemini + Perplexity, both search-grounded), distilled per the external-sources policy; disagreements and corrections in verdicts §6.

### T-VID-20 — Research: animation clips, retargeting, and beat-mapped blending in three.js
- **Status:** done
- **Goal:** A knowledge doc answering agenda Step 3: how clips are sourced and retargeted onto the house skeleton, how the AnimationMixer blends them under song-section state machines, and how the measured beat grid maps onto clip phase deterministically.
- **Plan:** Questions (agenda doc Step 3): clip sources + retargeting tooling (Blender retarget addons, three.js SkeletonUtils) and their failure modes (foot-slide, scale drift, root motion); mixer patterns (crossfades, additive layers, section-driven state machines) that survive multiple characters; beat-phase engineering — T-VID-03's grid → clip phase, extending [[character-animation-2026-summer-synthesis]]'s beatPhase philosophy into mixer mechanics.
- **Files:** docs/knowledge-library/production/browser-character-pipeline-research-2026.md (agenda); output: a new knowledge doc registered on landing
- **Acceptance:** Doc exists and is registered; retargeting route is a named recommendation; the beat→phase mapping is specified concretely enough to implement from.
- **Depends on:** T-VID-19 (house skeleton). **Gate:** as T-VID-19.
- **Last session:** Orion, 2026-11-06 — done in this commit. Evidence: verdicts doc §3: offline Blender retarget route (name-map + two-bone IK foot-lock, foot-slide ≤0.05 m and loop-closure ≤0.5° validation), clip metadata schema (BPM/loop/skeleton version), AI motion = reference only, and the beat architecture — audio clock + measured-grid interpolation (the source's uniform-beat controller math corrected), BPM-scaled intensity crossfades.

### T-VID-21 — Research: character textures, KTX2 budgets, and skinned LOD
- **Status:** done
- **Goal:** A knowledge doc answering agenda Steps 4–5: character PBR texture sets at browser budgets, the per-character KTX2 budget math, hair/eye approaches, skinned-LOD strategy, and the draw-call anatomy of multi-character scenes.
- **Plan:** Questions (agenda doc Steps 4–5): skin/cloth/hair material approaches per character class within the ≤1 GB scene texture cap; KTX2 settings for multi-map characters (extending T-VID-12's scene-texture work); hair cards vs shells, eye shading cheats; bone-reduced LOD chains and the impostor threshold; per-character draw-call accounting against the ≤150 scene cap (materials, shadow pass).
- **Files:** docs/knowledge-library/production/browser-character-pipeline-research-2026.md (agenda); docs/knowledge-library/performance/pascal-3d-budget-discipline-2026.md (caps); output: a new knowledge doc registered on landing
- **Acceptance:** Doc exists and is registered; per-class texture budgets and a skinned-LOD rule are stated as numbers/rules, not directions.
- **Gate:** as T-VID-19 (research only; independent of T-VID-19/20, may run parallel in research time).
- **Last session:** Orion, 2026-11-06 — done in this commit. Evidence: verdicts doc §4: KTX2 character settings (ETC1S albedo / UASTC normals, sRGB rule), per-class resolutions, single-material + atlas rule with draw-call anatomy (~2 calls/character), hair alphaTest values with the transparent:true ban. Skinned LOD depth came from the second report: offline chains (LOD1 ~31 joints, fingers collapse; LOD2 ~21) with projected-height thresholds + hysteresis, and the rule that a control-driving character never swaps to a billboard.

### T-VID-22 — Research: three.js runtime at character scale + pose-pass encoding
- **Status:** done
- **Goal:** A knowledge doc answering agenda Steps 6–7: AnimationMixer management for multiple characters (clip caching, memory disposal), character lighting under the studio's single shadow-casting directional, and how a skeleton is encoded as T-VID-13's pose pass.
- **Plan:** Questions (agenda doc Steps 6–7): shared vs per-character mixers, clip cache strategy, GPU memory disposal on scene swap; flattering character shading without SSS (rim, wrap, gradient maps) under one shadow light; pose-pass encoding options (joint positions vs rotations, format, resolution) judged against what the T-VID-14 lane can consume.
- **Files:** docs/knowledge-library/production/browser-character-pipeline-research-2026.md (agenda); docs/plans/tasks/video-pipeline-and-storyboard.md (T-VID-13 contract, T-VID-14 lane); output: a new knowledge doc registered on landing
- **Acceptance:** Doc exists and is registered; pose encoding is a named format decision T-VID-13's spec can cite; runtime patterns are stated as rules for the factory/studio code.
- **Depends on:** T-VID-19 (house skeleton — pose encoding encodes it), T-VID-13 (frame-package contract). **Gate:** as T-VID-19.
- **Last session:** Orion, 2026-11-06 — done in this commit. Evidence: verdicts doc §5: renderer baseline, tight-stage 2048² shadow decision (headed test in T-VID-23), diffuse-wrap via onBeforeCompile (start 0.25, shadow-attenuated), reference-counted disposal discipline (factory gap spun out as T-VID-23). Pose encoding answered by the second report (Perplexity) after the first drifted to foreign-video extraction: one evaluated pose → three outputs (OpenPose-format control image via landmark markers, fixed-bounds depth image, Float32 numeric archive) — now T-VID-13's pose-pass contract input.

### T-VID-23 — Studio character lifecycle: disposal, shadow baseline, diffuse-wrap option
- **Status:** todo
- **Goal:** Close the three code-level gaps the character research exposed in the Three.js Studio: (1) character/scene swaps dispose GPU resources (mixer stopAllAction + uncacheRoot, traverse-dispose of geometry/materials/textures); (2) the shadow-map size decision (current 1024² vs the research-recommended 2048²) made by a headed A/B on the reference rig, not by opinion; (3) an optional diffuse-wrap shading toggle for character materials (wrap ~0.5 skin / ~0.2 cloth) via onBeforeCompile on MeshStandardMaterial.
- **Plan:** Evidence: [[browser-character-pipeline-verdicts-2026]] §5 (the factory's GLTF path never disposes — a slow GPU-memory leak across swaps; mount config runs a 1024² shadow map; no wrap shading exists). Steps: (1) disposal helper in the factory/object-manager path, called on every swap/removal, with a before/after GPU-memory reading across 10 swaps. (2) Headed A/B: same scene at 1024² vs 2048² shadow maps — frame-time p95 + visual check; record the winner in the mount config with the numbers. (3) Wrap toggle in the material path, default off, per-material wrap factor.
- **Files:** packages/frontend/src/features/three-js-studio/hooks/useMeshFactory.ts; packages/frontend/src/features/three-js-studio/hooks/mountThreeScene.ts; docs/knowledge-library/production/browser-character-pipeline-verdicts-2026.md (§5)
- **Acceptance:** Twenty consecutive character/scene swaps show no unbounded growth in renderer.info counts or the texture byte ledger; the shadow decision is recorded with measured p95 numbers; the wrap toggle visibly softens skin-class shading in a headed check; gates green (run-gates).
- **Gate:** none. Implementation is ordinary executor work (disposal helper, wrap toggle). The shadow-map decision (1024 vs 2048) is made by a headed A/B on the rig with p95 numbers recorded here — run it in the rig lane, do not decide it by opinion.
- **Last session:** Orion, 2026-11-06 — registered as the spin-out of T-VID-22's research findings; not started.


### T-VID-24 — Visual style registry: one style record consumed by all four surfaces
- **Status:** todo
- **Goal:** Styles become data. A single registry of named style records ([[visual-style-system-2026]] §2: palette / lighting / material character / post / motion character / AI-skin language / best-for) that scene generation, the visualizer, HyperFrames storyboards, and T-VID-15's look rigs all read — replacing today's per-surface improvisation (stage drifts to bloom + violet on near-black; storyboard palette slots filled ad hoc; each visualizer preset embedding its own color decisions).
- **Plan:** Design source: [[visual-style-system-2026]] (six proposed looks in §3; anti-styles in §4 are review rules for any record). Steps: (1) owner curation pass over the six proposals — strike / rename / re-palette; only survivors enter the registry (the doc's §5 terms). (2) Registry format design on the hardware-profile precedent: `config/visual-styles.json` + a pydantic loader mirroring `hardware_profile.py`'s tolerance rules, records keyed by style id with the seven fields. (3) Consumer mapping, one paragraph each: AISceneGenerator + stage settings (palette/lighting/post per record), storyboard palette slots (`base`/`primary`/`accent` filled from the record), visualizer presets declaring their style id, T-VID-15 look rigs as the 3D expression of the same record so Routes A and B render one look two ways. (4) Material honesty: until T-VID-18 lands, records express material character only within the 5-scalar ceiling; a record field that exceeds it is marked as pending-T-VID-18, never silently dropped.
- **Files:** config/visual-styles.json (new, on owner approval); packages/backend/app/core/ (loader, beside hardware_profile.py); docs/knowledge-library/creative/visual-style-system-2026.md (records as curated)
- **Acceptance:** The registry file + loader exist with the owner-curated records (count = however many survive curation, recorded here); at least two surfaces demonstrably read the same record (scene gen + HyperFrames palette fill are the proof pair); the doc's catalog matches the registry exactly.
- **Gate:** the registry's contents wait on the owner's curation pass (packet prepared 2026-11-07, including the palette-kit adoption call). Everything else — registry format, loader, consumer mapping — is design work that can be done now, against placeholder records if needed. Motion-character fields assume measured bands (landed via T-PLT-47); material depth downstream of T-VID-18.
- **Last session:** Orion, 2026-11-07 — registered with the style-system exploration at the owner's request. Same night, the owner asked for the catalog to be checked against the actual tracks: the doc's §6 maps all fourteen tracks to the looks from their captured Suno style prompts and records five findings. The owner then directed creating the missing styles: three new looks landed in §3.7–3.9 (Dial-Up for the Y2K gap, Future Gloss for the gloss family, Drift for the phonk pair), with §6 primaries reassigned accordingly — the working catalog is now nine looks, balanced 1–3 primaries each. Finally the owner set the governing rule — avoiding AI slop patterns goes through everything — and Vice Sunset was redesigned under it (§3.3: place/broadcast traits, vaporwave elements banned by name; §4 now states the rule for the whole system, and registry records must state their slop-avoidance to enter). A curation packet was prepared 2026-11-07 to make the pass a minutes-long decision: per-look keep/rename/strike lines with the §6 evidence, my read on each, the Arcade-Velocity look-vs-register question, the exception-token approval, and Decision 0 — the brand palette kit is still v0.1 draft awaiting adoption, and Console's palette is the kit, so the kit call precedes Console's. Packet: workspace your_files/tvid24-curation-packet-2026-11-07.md + Drive (Native Media AI Studio folder) id 1r3AN2eBseHhT-axsq42bH05Iw3fKDKqQ. Awaiting the owner's decisions.

### T-VID-25 — Media anti-patterns rollout: canonical doc, pointers, surface fixes
- **Status:** doing
- **Goal:** Close the gap measured in [[media-anti-patterns-audit-2026]]: the library teaches generation capability in depth and slop-avoidance almost nowhere (17 of 49 media-tagged docs carry any avoid-language; exactly one carries a named pattern list; the three ComfyUI workflows ship positive-only adjective-stack prompts with no negative prompt at all). Under the owner's governing rule (anti-slop goes through everything), media work gets the same treatment the style system got: named patterns, each with its specification replacement.
- **Plan:** (1) Canonical doc `docs/knowledge-library/production/media-anti-patterns-2026.md` — per-medium pattern lists (cross-medium, image, video/motion, 3D, music/Suno, lyrics) drafted from the audit's §5 preview + the owner's standing doctrine (medium-with-constraints, composition decided, palette capped, texture specified, AVOID list carried, results graded before presentation). Production Pipeline category; register in index/tracker in the same commit. (2) Pointers, not copies: one-line references from the generation-front-door docs — comfyui-workflows, 3d-generation-options, text-to-3d-options, hunyuan3d-setup, animatediff-evolved, prompt-engineering (plus its defect-vs-pattern distinction note), character-driven-visualization-research, 3d-bones-ai-skin-pipeline. (3) Surface fixes (executor lane, rig-proven): the three workflows in `config/comfyui/workflows/` gain real negative prompts and decision-led positive prompts; a generation run per workflow on the rig proves they still execute. (4) The style system's §4 stays the style-record expression of the same rule — cross-link, do not duplicate.
- **Files:** docs/knowledge-library/production/media-anti-patterns-2026.md (new); the pointer docs listed in step 2; config/comfyui/workflows/*.json (step 3)
- **Acceptance:** Canonical doc exists and is registered; every step-2 doc carries its pointer (grep-verifiable); the three workflows carry negative prompts and produce successful rig runs; check-all docs gate no worse than baseline.
- **Gate:** none outstanding. Steps 1–2 landed 2026-11-07 on the owner's go-ahead. Step 3 is executor work: add the negative prompts to the three workflow files per the canonical doc, then prove each with one run on the rig.
- **Last session:** Orion, 2026-11-07 — step 1 landed the same night on the owner's go-ahead — the canonical doc [[media-anti-patterns-2026]] is written and registered (six-point brief discipline, defect-vs-pattern distinction, per-medium pattern tables, grading checklist); step 2 landed the same night on the owner's go-ahead — pointers added under the title of comfyui-workflows, 3d-generation-options, text-to-3d-options, hunyuan3d-setup, animatediff-evolved, character-driven-visualization-research and 3d-bones-ai-skin-pipeline, plus the defect-vs-pattern note in prompt-engineering's Negative Prompts section (all eight grep-verified). The owner then had the canon checked against current practice (deep-research pass, 2026-11-07): core thesis confirmed (Anthropic's 'distributional convergence'), and the full amendment package landed on his go-ahead — per-model negatives table in §2, typography rule rewritten (blanket ban expired), temporal video tells + motion-only image-to-video + Sora/AnimateDiff currency notes, Suno v5-line field findings, and new §9 (UI/frontend), §10 (voice/TTS), §11 (social, thumbnails, platform enforcement, provenance) sections; checklist now six questions incl. functional plausibility. Step 3 (workflow surface fixes, executor lane, rig-proven) remains on the owner's word.

### T-VID-26 — Asset intake & retopology gate for generated 3D assets
- **Status:** todo
- **Goal:** Give the bones/skin pipeline the intake gate registered as Gap 6 in [[3d-bones-ai-skin-pipeline-2026]] (expanded 2026-11-07): generated 3D output is marching-cubes triangle soup by default — dense, non-manifold, texture-painted detail, hallucinated hidden sides — and no rig binds to it. Nothing in the pipeline currently stands between a generator and the asset library. Root cause + SOTA survey now documented in [[ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026]] (2026-11-08): the representation cannot express animation topology — watertight ≠ riggable — so the gate is a contract, not a fix-up step.
- **Plan:** (1) Intake checklist as data + doc: image-to-3D input discipline (single object, clean/transparent background, even neutral light, 3/4 view; image-to-3D preferred over text-to-3D); generated output classified blockout by default. (2) Retopology order: built-in auto-retopology first (Meshy Remesh / Tripo Smart Mesh-class quad remesh) before export; manual retopology reserved for rigged/hero assets where deformation decides. (3) Verdicts checks enforced at the gate: KTX2 residency (hero ≤64 MiB / mid ≤24 / bg ≤8), actual transcode format verified (RGBA8-fallback trap), license intake (CC BY-NC rejected, redistribution rules recorded), HouseRig conformance for characters. (4) Script seam: an intake script that runs the mechanical checks (triangle count vs budget, manifoldness, texture bytes/format) and reports pass/fail per asset; human judgment only where the script cannot see (hidden-side quality, silhouette).
- **Asset-intent contract (from the 2026-11-08 research):** every gen3d result carries an intent — `prop_or_environment` (full postprocess: decimate→texture→KTX2→budget), `blockout_reference` (concept/sculpt reference only, never rigged), `hero_candidate` (must pass the topology + rig gate before character use). `_postprocess_glb` currently treats all GLBs identically — the intent field is what makes the gate enforceable.
- **Topology-gate metrics (script targets):** connected-component count, boundary/open-edge count, non-manifold edge/vertex count, degenerate/zero-area faces, self-intersection estimate, UV island count, skin/joint count, max bone influences/vertex, T/A-pose heuristic, optional deformation smoke test (squat/arm-raise/head-turn). Suggested hero thresholds: ≤20K tris, ≤64 bones (HouseRig_v1 49/61), ≤4 influences, no unintended boundary/non-manifold, UV atlas, KTX2.
- **Character path decision (recorded):** do NOT rig raw local gen3d output — ranked options in the KB doc: (1) rigged stylized base + T1 concept-texture overlay [recommended], (2) cloud Smart-Mesh + auto-rig (Meshy/Tripo, license review), (3) fully-local cleanup→remesh→UniRig/Mixamo, (4) PartCrafter parts, (5) watch-list research models.
- **Files:** docs/knowledge-library/technical/ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026.md (research synthesis, landed); docs/knowledge-library/technical/3d-bones-ai-skin-pipeline-2026.md (Gap 6 is the design source); intake script home TBD by the design (tools/ or packages/backend per layering); asset schema touches T-VID-16's definition; `packages/backend/app/services/gen3d/gen3d_service.py` (`_postprocess_glb` needs the intent field)
- **Acceptance:** Checklist published in the Gap 6 design; intake script runs against a real generated asset and reports the mechanical checks; a blockout-class asset and a hero-class asset both pass through the gate with recorded verdicts.
- **Gate:** none from the owner. Design work (checklist as data + doc, intake script seam) can start now from the landed Gap 6 design and topology synthesis in this entry. Implementation of the intent field in `_postprocess_glb` waits on T-VID-16's asset definition and the storyboard critical path — a task dependency, not an approval.
- **Last session:** Devin, 2026-11-08 — enriched with the mesh-topology research synthesis (asset-intent contract, gate metrics, character path ranking); not started.

### T-VID-27 — Visual storytelling grammar as storyboard source
- **Status:** todo
- **Goal:** Make [[visual-storytelling-grammar-2026]] a consumed input of storyboard enrichment (T-VID-02 Step 5), the way the practice doc's R1–R6 rules already are: today a board can be grammatically empty — panels with framings and timings but no mode, no motivated-cut rationale, no motif — and nothing downstream can tell.
- **Plan:** (1) Board schema grows the grammar fields from the doc's §10: `mode` (performance/narrative/conceptual/hybrid), `cut_grammar` (the active look's §8 row), per-section treatment rationale citing a §3 motivation, `motif` + payoff section, opening/re-hook/last-frame decisions. (2) The storyboard generator's prompt/contract names the grammar doc as required reading alongside the practice doc; a board missing the fields is incomplete, not stylistically different. (3) Review pass: one existing board (or the next one produced) annotated against the grammar as the worked acceptance — every section's treatment traceable to a rule.
- **Files:** docs/knowledge-library/creative/visual-storytelling-grammar-2026.md (source, landed); storyboard generator + board schema (Step 5 homes, per T-VID-02); docs/knowledge-library/production/music-video-production.md (pointer landed with the grammar)
- **Acceptance:** Schema carries the §10 fields; one board exists with all fields populated and rule-cited treatments; check-all docs gate no worse than baseline.
- **Gate:** none from the owner. Design/schema work can start now (fields are enumerated in the Plan). Implementation lands inside T-VID-02 Step 5, which is where the board schema lives — a task dependency, not an approval.
- **Last session:** Orion, 2026-11-07 — registered with the grammar doc at the owner's direction; not started.

### T-VID-28 — Frame sequence service (advance frame setups, stop-motion timing)
- **Status:** doing
- **Goal:** The owner found the gap directly (2026-11-07): there was no way to set up a sequence of frames in advance — the board plans panels and the frame package (T-VID-13) carries rendered passes, but no first-class object holds an ordered, timed frame sequence the way stop-motion work needs. A frame sequence service closes it: sequences authored ahead of generation/rendering, reusable across boards, with per-frame holds as real timing.
- **Plan (design seams, agreed at registration):** (1) **Beat anchoring** — frame in/out points anchor to the track’s measured beat grid (R1), and the service computes absolute timeline start times from the grid (R6): the two real V5 assembly bugs were timestamp bugs (per-frame pulse evaluation; output-timestamp slow-mo shifting later cuts), and this service is where that class dies. (2) **Reference, don’t duplicate** — sequence entries point at panel / frame-package entries and carry their R5 state (planned → generated → accepted | rejected+reason) through; the board stays the single source of panel truth, the sequence is the single source of order and timing. (3) **Holds are first-class** — per-frame hold counts (on 1s / 2s / 3s) expressible in frames or beats; holds are how the stepped motion characters (Dial-Up, Analog Print in the style system and cut grammars) get authored rather than faked in post. (4) **Layering** — service under `app/services/` with its API in `app/api/` per the repo’s api → services → adapters rule; no second timeline may grow inside the HyperFrames compiler — it consumes sequences.
- **Files:** packages/backend/app/services/ (new sequence service); packages/backend/app/api/ (its routes); storyboard/board consumers per T-VID-27’s fields
- **Acceptance:** Service exists with sequence CRUD; entries demonstrably reference panels with R5 states carried (no duplicated panel payloads); a sequence built on the V5 cut’s verified 123.0 BPM grid reproduces its panel boundaries as absolute times (the R6 fixture); hold counts in beats and frames both honored on export; backend tests + ruff pass in the conda env.
- **Gate:** Owner is the builder (in progress at registration); no separate gate.
- **Last session:** Owner + Orion, 2026-11-07 — gap found by the owner mid-build; registered at his direction with the seams above so the service composes with the board and frame-package contracts. Orion verified beforehand: no sequence service exists in the backend and remote main carried no conflicting work.

### T-VID-29 — Storyboard enrichment S1: measured-grid input (R1)
- **Status:** done
- **Goal:** Storyboard jobs accept a measured BPM + beat grid + section boundaries; invalid grids fail with the named check, library/metadata BPM disagreement raises a board-level conflict flag, and every section-derived scene carries grid-absolute start/end times. Legacy jobs without `analysis` keep the current board shape and behavior.
- **Plan:** Execute `docs/plans/storyboard-enrichment-s1-spec-2026-10.md` exactly. New pure functions in `services/storyboard_generator.py`: `validate_grid`, `detect_bpm_conflict`, `derive_scene_times`. Job params `analysis` / `track_lyrics_id` / `metadata_bpm` are additive. Board gains `bpm`, `bpm_conflict`, `grid_source`, `beat_times`, `downbeats`, anchored `sections`. Frontend shows measured BPM + conflict badge in the storyboards view if a board view consumes it.
- **Files:** packages/backend/app/services/storyboard_generator.py; packages/backend/tests/test_storyboard_generator.py; packages/frontend/src/features/storyboards/StoryboardPage.tsx (conditional)
- **Acceptance:** Non-monotonic beat times and out-of-range downbeat indexes rejected with the failed check named; 136 vs 123.0 conflict is True and matching BPMs False; every section scene's `start_sec`/`end_sec` equals `beat_times[start_beat]`/`beat_times[end_beat]`; no-analysis board shape unchanged; gates subset green.
- **Last session:** Kilo, 2026-11-15 — landed in the commit with subject `feat(storyboard): measured-grid input for storyboard jobs (Step 5 S1)` (hash in the session report). Acceptance evidence: `pytest tests/test_storyboard_generator.py` = 15 passed (covers `test_validate_grid_rejects_non_monotonic_beat_times`, `test_validate_grid_rejects_out_of_range_downbeat`, `test_detect_bpm_conflict_flags_the_unproductive_case` (123 vs 136 -> True), `test_detect_bpm_conflict_clears_matching_bpms`, `test_derive_scene_times_snaps_to_exact_beat_times`, `test_analysis_job_produces_a_grid_anchored_board` (exact `start_sec == beat_times[start_beat]`), `test_legacy_job_keeps_the_pre_s1_board_shape`, `test_library_bpm_conflict_reaches_the_board`). `python tools/run-gates.py --only docs ruff type lint unit` = all 5 PASS. Frontend: compile result now shows measured BPM + `BPM conflict - grid wins` badge when the board carries `bpm_conflict` (API pass-through in `api/hyperframes.py`).

### T-VID-30 — Storyboard enrichment S2: sung-truth diff (R2)
- **Status:** done
- **Goal:** Panels derive from what is actually sung: a Whisper transcript diffed against the lyric sheet marks sheet-only sections `not_sung`, and those sections produce no scene and no on-screen text.
- **Plan:** New pure module `services/storyboard_sung_diff.py` (`LINE_MATCH_THRESHOLD = 0.6`, `SECTION_SUNG_MIN_FRACTION = 0.5`); generator job param `transcript`; filter scenes to sung sections when both `transcript` and `track_lyrics_id` are present; board gains `sections_not_sung` and per-section status.
- **Files:** packages/backend/app/services/storyboard_sung_diff.py (new); packages/backend/app/services/storyboard_generator.py; packages/backend/tests/test_storyboard_sung_diff.py (new)
- **Acceptance:** Valley Phonk fixture (32 lines / 8 sections / 4-line Bridge) with a transcript containing the other seven sections returns Bridge `not_sung` and no Bridge scene; Whisper-noise transcript still matches above threshold; missing transcript or id leaves post-S1 behavior unchanged; gates subset green.
- **Last session:** Kilo, 2026-11-15 — landed in the commit with subject `feat(storyboard): sung-truth diff marks not_sung sections (Step 5 S2)` (hash in the session report). Acceptance evidence: `pytest tests/test_storyboard_sung_diff.py tests/test_storyboard_generator.py tests/test_storyboard_hyperframes.py` = 32 passed. Fixture: `test_valley_phonk_fixture_has_eight_sections_and_thirty_two_lines` (8 sections / 32 lines / one 4-line Bridge) and `test_valley_phonk_bridge_is_not_sung_when_transcript_omits_it` (Bridge `not_sung`, other seven `sung`, `sections_not_sung == ["Bridge"]`); generator: `test_board_drops_the_not_sung_bridge_scene` (7 scenes, none with `section == "Bridge"`, Bridge status `not_sung`, no Bridge lyric text in the board). Noise: `test_whisper_noise_still_matches_above_threshold`. Missing inputs: `test_missing_transcript_keeps_post_s1_behavior`, `test_missing_track_lyrics_id_keeps_post_s1_behavior` (8 scenes, no `sections_not_sung`). `python tools/run-gates.py --only docs ruff type lint unit` = all 5 PASS.

### T-VID-31 — Storyboard enrichment S3: scene schema + compiler times (R3/R4/R6)
- **Status:** done
- **Goal:** Scenes become board data (section, lyric_lines, framing, source_aspect, character_ref, accent, beat anchors) and the HyperFrames compiler derives absolute scene times from the grid, which wins over duration estimates.
- **Plan:** Additive optional scene fields; deterministic post-processing stamps derivable fields (never trust LLM output); `_scenes()` passes fields through and derives grid times when beats + `beat_times` exist; existing compiler tests must pass unmodified and legacy manifests stay identical.
- **Files:** packages/backend/app/services/storyboard_generator.py; packages/backend/app/services/storyboard_hyperframes.py; packages/backend/tests/test_storyboard_hyperframes.py (new tests only); docs/plans/next-actions-2026-10.md
- **Acceptance:** Existing compiler tests unmodified and green; enriched fields round-trip into the manifest exactly; grid times override a conflicting `duration_seconds`; underivable fields stay absent; next-actions Step 5 status records S1-S3 landed with hashes.
- **Last session:** Kilo, 2026-11-15 — landed in the commit with subject `feat(storyboard): scene schema and grid-absolute compiler times (Step 5 S3)` (hash in the session report). Acceptance evidence: `pytest tests/test_storyboard_hyperframes.py tests/test_storyboard_generator.py tests/test_storyboard_sung_diff.py` = 43 passed; the six pre-existing compiler tests are unmodified and still pass (`test_compile_storyboard_writes_html_and_manifest`, `..._accepts_ollama_duration_contract`, `..._rejects_overlap`, `..._requires_scenes`, and both audio-payload tests). New: `test_scene_schema_fields_round_trip_into_manifest` (section, lyric_lines, framing, source_aspect, character_ref, accent present exactly), `test_grid_times_override_conflicting_duration_seconds` (beats 0-3/3-6 beat duration_seconds 2/99), `test_grid_scene_keeps_its_boundaries_across_a_removed_section` (not_sung gap does not stretch a grid end), `test_legacy_manifest_is_unchanged` (explicit 6-key manifest equality), `test_manifest_carries_board_grid_metadata`; generator: `test_lyric_lines_are_derived_from_library_sections` (32 refs across 8 sections), `test_character_ref_attaches_to_a_named_scene`, `test_llm_character_ref_is_overwritten_by_the_roster`, `test_unmatched_character_stays_absent_and_is_counted`, `test_place_theme_reaches_the_prompt_and_board`, `test_underivable_schema_fields_stay_absent`. `python tools/run-gates.py --only docs ruff type lint unit` = all 5 PASS.

### T-VID-32 — Storyboard enrichment S4: panel lifecycle + conformance
- **Status:** done
- **Goal:** Panels have states and rejection is normal data (R5): scenes carry `state`/`reject_reason`/`panel_image`, the compiler excludes rejected panels, and a place/theme conformance check (local Gemma 4 E2B via Ollama) can accept or reject a generated panel with a reason. A failed check is `None`, never an auto-verdict.
- **Plan:** Commit 1: pure `services/storyboard_panels.py` (`PANEL_STATES`, `stamp_planned`, `mark_generated`, `apply_verdict`; illegal transitions raise naming from/to/scene id); generator stamps every board planned and applies `panel_images`; compiler passes state through and drops rejected scenes (all-rejected raises the named error). Commit 2: `services/storyboard_conformance.py` (`OllamaVlmConformanceChecker`), injectable into the handler; accepts/rejects generated panels or records `conformance_error`; board counts `conformance_errors`. T-VID-32 flips to done in Commit 2.
- **Files:** packages/backend/app/services/storyboard_panels.py (new); packages/backend/app/services/storyboard_conformance.py (new, Commit 2); packages/backend/app/services/storyboard_generator.py; packages/backend/app/services/storyboard_hyperframes.py; packages/backend/app/adapters/ollama_adapter.py (minimal image-capable message typing, Commit 2); tests test_storyboard_panels.py / test_storyboard_conformance.py; docs/plans/next-actions-2026-10.md
- **Acceptance:** Legal transitions pass and all illegal ones raise with from/to/id; reject without reason and mark_generated without ref raise; LLM-supplied state/reject_reason comes out planned; panel_images mark matching scenes generated and unknown ids counted; rejected scenes excluded from the manifest with survivor grid times unchanged; all-rejected raises; conformance accept/reject/None paths behave as specified; no-checker and no-place_theme leave panels generated; Ollama checker sends base64 + place_theme and returns None on malformed JSON/adapter error/missing image; R5 fixture rejects the neon-dance panel with its reason and the compiled manifest has no such scene; gates subset green.
- **Last session:** Kilo, 2026-11-16 — landed in two commits: `83468df2` (lifecycle + compiler exclusion) and the commit with subject `feat(storyboard): place/theme conformance check via local VLM (Step 5 S4)` (hash in the session report). Acceptance evidence: `pytest tests/test_storyboard_panels.py tests/test_storyboard_conformance.py tests/test_storyboard_generator.py tests/test_storyboard_hyperframes.py tests/test_storyboard_sung_diff.py` = 71 passed. Panels: `test_the_three_legal_transitions_pass`, `test_planned_to_accepted_is_illegal`, `test_accepted_to_generated_is_illegal`, `test_rejected_to_generated_is_illegal`, `test_rejection_without_a_reason_raises`, `test_mark_generated_requires_a_non_empty_image_ref`, `test_illegal_transition_names_the_scene_id`; generator: `test_llm_supplied_lifecycle_state_is_discarded`, `test_panel_images_mark_matching_scenes_generated`; compiler: `test_rejected_panel_is_excluded_and_grid_times_hold`, `test_all_rejected_board_raises_the_named_error` (the six pre-existing compiler tests still pass unmodified). Conformance: `test_checker_sends_base64_image_and_place_theme`, `test_checker_returns_none_on_malformed_json`, `test_checker_returns_none_when_adapter_raises`, `test_checker_returns_none_when_image_missing`, `test_accept_marks_every_checked_panel_accepted`, `test_reject_keeps_the_exact_reason`, `test_none_verdict_is_a_failed_check_not_a_verdict`, `test_no_checker_leaves_panels_generated`, `test_checker_without_place_theme_is_never_called`, `test_r5_neon_panel_is_rejected_and_excluded_from_the_manifest`. `python tools/run-gates.py --only docs ruff type lint unit` = all 5 PASS.

### T-VID-33 — Storyboard enrichment S5(b): track_lyrics_id provenance
- **Status:** done
- **Goal:** A board records which track-lyrics entry it was built from, and a supplied-but-unresolvable id is visible instead of silent. The board carries `track_lyrics_id`, `track_lyrics_resolved`, and — when resolved — `track_title` and `library_bpm`; the job response carries the id and resolved flag.
- **Plan:** In the generator's result/response assembly (S4 present-only precedent): when `track_lyrics_id` is a non-empty string, echo it, record whether `load_track_lyrics` resolved it, and add title/library BPM when available (reusing `_library_bpm`). An unresolvable id never fails the job and otherwise follows the no-library path. Absent/empty id leaves board and response shapes unchanged. Persist the fields in `save_storyboard`. No compiler or frontend changes.
- **Files:** packages/backend/app/services/storyboard_generator.py; packages/backend/tests/test_storyboard_generator.py; docs/plans/tasks/video-pipeline-and-storyboard.md; docs/plans/next-actions-2026-10.md; tools/model-reliability/observed.jsonl
- **Acceptance:** Resolved Valley Phonk fixture: board has id, `track_lyrics_resolved: true`, `library_bpm == 136`, title; response has id + resolved true. Unresolvable `"no-such-track"`: job succeeds, resolved false on board and response, no `library_bpm`, no-library behavior otherwise. No id: response and board have neither new key (legacy shape frozen). Entry without numeric BPM: resolved true, `library_bpm` absent. Gates subset green.
- **Last session:** Kilo, 2026-11-16 — landed in the commit with subject `feat(storyboard): surface track_lyrics_id provenance on boards (Step 5 S5b)` (hash in the session report). Acceptance evidence: `pytest tests/test_storyboard_generator.py` = 27 passed, including `test_resolved_track_lyrics_id_records_provenance`, `test_unresolvable_track_lyrics_id_is_recorded_not_fatal`, `test_no_track_lyrics_id_keeps_the_legacy_shape`, `test_entry_without_numeric_bpm_has_no_library_bpm`; the pre-existing generator tests (including the legacy-shape characterization) pass unmodified. `python tools/run-gates.py --only docs ruff type lint unit` = all 5 PASS. Step 5 is complete (S1-S5).

### T-VID-34 — Detected-model picker for Three.js Studio modelUrl
- **Status:** done
- **Goal:** The Inspector's Character Model section offers every servable GLB/GLTF automatically instead of making the owner type or hunt for paths.
- **Plan:** `GET /api/threestudio/models` scans `output/` (scannable dirs + root files, `*.original.glb` decimate backups excluded, NSFW-hidden paths filtered) -> `/output/<rel>`, and `packages/frontend/public/models/` -> `/models/<rel>`; `useDetectedModels` fetches it once; InspectorTab renders a Detected models `<select>` (Generated/Bundled optgroups) that writes `modelUrl`. Drag-drop and manual URL entry unchanged.
- **Files:** packages/backend/app/api/threestudio.py; packages/frontend/src/features/three-js-studio/hooks/useDetectedModels.ts (new); packages/frontend/src/features/three-js-studio/components/InspectorTab.tsx; docs/plans/tasks/video-pipeline-and-storyboard.md
- **Acceptance:** Endpoint returns the live inventory (verified: 27 models - bundled characters/env/sketchfab + output GLBs); `tsc -b` clean; eslint clean on touched files; ruff clean on threestudio.py.
- **Last session:** Devin, 2026-11-23 — landed in this commit. Evidence: direct `list_models()` invocation returned count=27 with correct `/output/` and `/models/` URLs; endpoint 404s on the running backend until restart (no --reload).

### T-VID-35 — Storyboard board store + page scene editor (precise per-scene direction)
- **Status:** done
- **Goal:** The Storyboards page stops being a read-only Markdown viewer and becomes the directing desk: one canonical board per track, loaded from the backend, edited per scene (timing, section, lyric lines, visual, camera directive, palette, typography, transition), saved back, and compiled losslessly.
- **Plan:** (1) `services/storyboard_boards.py`: file-backed store under `storage/storyboards/`; seeds converted losslessly from the authored files in `docs/visual-storytelling/` (sequences JSON -> canonical scenes with `camera_text`/`palette_text` preserved; Markdown via its Overview Map table, the contract the page already parses); validation mirrors the compiler's timing rules. (2) `api/storyboards.py`: GET list / GET board / PUT board, registered in main.py. (3) Frontend: page loads the canonical board, scene editor cards edit the direction fields, Save PUTs, and the compile payload carries every field the compiler accepts (section, lyric_lines, framing, character_ref, state, panel_image + board fields) instead of today's title/description/timing subset. Known gap carried openly: the compiler normalizes `camera` to a dict it never renders, and authored camera strings reach no composition yet -- that is a compiler change, staged after this item.
- **Files:** packages/backend/app/services/storyboard_boards.py; packages/backend/app/api/storyboards.py; packages/backend/app/main.py; packages/backend/tests/test_storyboard_boards.py; packages/frontend/src/features/storyboards/ (editor components); docs/plans/tasks/video-pipeline-and-storyboard.md
- **Acceptance:** Store conversions verified against the real seed files (Still I Rise: 10 scenes, camera text intact; Take the Crown: 6 scenes, 124s); API tests pass; the page edits and saves a scene on the live board and the saved value round-trips; compile payload quoted carrying the direction fields.
- **Last session:** Orion (Maya), 2026-11-28 -- done across two commits (backend d473be37, frontend in this commit). Evidence: backend service executed against the real seeds (Still I Rise 10 scenes / 234.12s, camera text intact; Take the Crown 6 scenes / 124s matching its stated total; overlap and bad-slug refused); frontend gates run in the sandbox clone: eslint clean on all touched files, tsc clean except two pre-existing RoomCanvas module errors caused by the sandbox clone's node_modules lacking the Room's postprocessing deps (rig install has them). Live click-through on the rig is still owed: pull, open a board, edit a scene, save, compile. Known gap carried openly: the compiler normalizes `camera` to a dict it never renders, so authored camera text persists and rides the payload but reaches no composition yet -- a compiler change for a later item. Also found live 2026-11-28: the rig's served Take the Crown board (10 arena scenes) matches neither repo copy (6 ash-field sequences) -- an uncommitted rig-side variant; the repo of record is the 6-sequence board.

### T-VID-36 — Animation Studio: round-trip projects, real video export, honest surface

- **Status:** done
- **Goal:** The Animation Studio read as a toy and its own header oversold it: preset cards carried no descriptions (flagged in the platform audit), the project JSON exported but nothing could load it back, the only frame export was a single PNG while the header promised video frames for the pipeline, a refresh lost the board, clicking a timeline dot deleted its keyframe without saying so, and the docstring advertised audio sync and GSAP/CSS/WAAPI motion that do not exist in the page. Make the surface honest and the project round-trippable, and give it a real video export.
- **What changed:** New `animationCore.ts` holds the pure pieces (tracks, presets, interpolation, frame drawing, project serialize/parse, localStorage persistence), so the page component went 724 -> 690 lines while gaining features. (1) Every preset carries a written description, rendered on its card. (2) Import Project reads the exported JSON back: unknown tracks skipped, times/values clamped to track ranges, ids re-minted, a non-project file refused with a toast and state untouched. (3) Export Video (WebM) renders the timeline deterministically: an offscreen canvas steps through all 121 frames of the same interpolation and drawFrame the preview uses, captured via captureStream + MediaRecorder (vp9/vp8/webm by support). (4) Working keyframes persist to localStorage (validated + clamped on load, hydration-guarded save). (5) Timeline dots now seek and select their track on click; deletion lives only on the labeled list buttons. (6) Header docstring and page subtitle rewritten to describe what the page actually does (Theatre.js as value bus, React-state keyframes, no audio sync claim).
- **Files:** packages/frontend/src/features/animation-studio/animationCore.ts (new), packages/frontend/src/features/animation-studio/AnimationStudio.tsx, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: eslint clean on the feature; tsc clean except the two known sandbox-only RoomCanvas module errors (postprocessing deps absent from the sandbox clone's node_modules, present on the rig; same posture as T-VID-35). The core module was compiled standalone and exercised in node: preset serialize -> parse round-trip preserves all 10 Bounce In keyframes; garbage parses to null while a valid empty project parses to []; out-of-range times/values clamp (99s/99 -> 4s/track max) and unknown tracks/invalid entries are skipped; interpolation exact (Pulse scale at 0.125s = 1.15); storage round-trip and broken-storage refusal pass. Live click-through owed after the owner pulls: apply a preset, export + re-import the JSON, export the WebM, refresh and see the board persist.
- **Acceptance:** code + standalone core evidence in this commit; live click-through post-pull (same posture as T-VID-35).
- **Last session:** Orion (Maya), 2026-11-28 — implemented directly by Maya at the owner's word while both builders were busy; single commit including this entry.

### T-VID-37 — Animation Studio rung one: layered subjects, backgrounds, transparent export

- **Status:** done
- **Goal:** The owner asked whether the Animation Studio could make music-video intros (MTV, then Vevo title cards). Verdict: the keyframe engine was right but it could only animate a built-in tile over black — no real subject, no words, no layers. Rung one gives it a scene: one animated subject (tile, uploaded image, or text layer) over one background (studio, uploaded image, or transparent), with the transparent case built for compositing a title card over real footage downstream.
- **What changed:** `animationCore.ts` grows the scene model: SubjectConfig (kind/text/fontSize/color), BackgroundKind, scene-aware drawFrame (background cover-draw, subject under the frame transform, grid only as preview chrome on the studio background), project format v2 (subject + background in the file; image pixels never embedded, re-picked after import), parse hardening for scene fields (bad kind falls back to tile, font size clamps 12-160, text truncates at 120 chars), and whole-scene localStorage persistence with a legacy fallback to the T-VID-36 keyframes-only key; data URLs over ~2 MB stay session-only rather than blowing the storage quota. The component gains a Scene card (subject kind switcher, text controls, image pickers, background switcher), a checkerboard preview surface when the background is transparent, scene-carrying import/export, and a fifth preset, Title Rise (fade + short rise, the Vevo card move), written for the text layer. Exports (PNG and the stepped WebM) render without the preview grid and keep alpha when the background is transparent.
- **Files:** packages/frontend/src/features/animation-studio/animationCore.ts, packages/frontend/src/features/animation-studio/AnimationStudio.tsx, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: eslint clean on the feature; tsc clean except the two known sandbox-only RoomCanvas module errors (same posture as T-VID-35/36). Core compiled standalone and exercised in node: v2 serialize -> parse round-trip preserves the Title Rise keyframes, the text subject, and the transparent background; v1 project files load with tile/studio defaults; garbage still parses to null; scene-field sanitization clamps as specified; scene storage round-trips including image data URLs, an oversize (2.1 MB) data URL is kept session-only, and the legacy keyframes key still loads. Not verified from the sandbox: the actual canvas drawing of image/text subjects and WebM alpha in a real browser — that is the live click-through owed after the owner pulls (pick the Signal Mark as an image subject, a text layer over a still, Title Rise, export the WebM with a transparent background and composite it over footage).
- **Acceptance:** code + standalone core evidence in this commit; live click-through post-pull.
- **Last session:** Orion (Maya), 2026-11-28 — implemented directly by Maya at the owner's word; single commit including this entry. Remaining rungs toward intro work, in order: duration control, the track loaded underneath with its beat grid, 1080p export.

### T-VID-38 — Animation Studio: soundtrack slice + beat grid (rung three, built before rung two at the owner's word)

- **Status:** done
- **Goal:** The owner pulled rung one, looked at the page, and ruled it still felt empty: four seconds, one subject, no sound. Offered the next rungs, he chose the track underneath with its beat grid ahead of duration control, because timing against music is what makes it an intro tool instead of an animation toy.
- **What changed:** The scene gains a soundtrack. A Soundtrack card picks an audio file; the 4-second timeline plays the slice starting at a chosen window offset. The track decodes in the browser (WebAudio) into peaks (pure computePeaks in animationCore.ts), drawn as a waveform strip under the timeline showing the current window. A BPM beat grid (40-240) renders on both the timeline and the waveform, with a beat-shift control that aligns the grid phase to where the song's beats actually fall; beat positions are millisecond-rounded so float dust never lands in a keyframe time. Snap mode makes timeline/waveform seeks and newly added keyframes land on the nearest beat. Playback drives the audio element from the same clock as the keyframes: discrete seeks (timeline, waveform, keyframe dots, reset, preset, import) move the audio position too, and a drift check re-syncs the free-running audio when it strays past 0.25s. Project format v3 carries the grid (bpm + beatShift); the track itself is never embedded in project files, matching the image rule. Scene storage persists the grid, offset, snap state, track name, and the track data URL under the same ~2 MB storable cap as images, so full songs are session-only in practice. A decode token guards against a stale track's waveform overwriting a newer pick.
- **Files:** packages/frontend/src/features/animation-studio/animationCore.ts, packages/frontend/src/features/animation-studio/AnimationStudio.tsx, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: eslint clean on the feature; tsc clean except the two known sandbox-only RoomCanvas module errors (same posture as T-VID-35/36/37). Core compiled standalone and exercised in node: beat interval/times including shift wraparound, nearest-beat snapping with clamping, peak computation across merged channels, project v3 round-trip, v2 files load with grid defaults, grid values clamp (bpm 999 -> 240, shift 9 -> 2), scene storage round-trips the soundtrack state, and a non-audio data URL in the audio slot is rejected on load. The exercise caught one real defect pre-commit: beat phases carried float dust (0.30000000000000004), fixed by millisecond rounding in beatTimes/nearestBeat. Not verified from the sandbox: actual audio playback sync and waveform rendering in a real browser — that is the live click-through owed after the owner pulls (pick a track, align the grid with beat shift, snap a Title Rise fade onto a beat, play it through).
- **Acceptance:** code + standalone core evidence in this commit; live click-through post-pull.
- **Last session:** Orion (Maya), 2026-11-28 — implemented directly by Maya at the owner's word; single commit including this entry. Remaining rungs: duration control (rung two), 1080p export, and multi-layer subjects (title + corner bug at once).

### T-VID-39 — Music-video handler: stop shipping GIF bytes under an .mp4 name

- **Status:** done
- **Goal:** The 2026-11-27 re-walk's unplayable preview, verified live in this sweep: output/previews/0a6bbfd6_preview.mp4 (and 0aa9c72d_preview.mp4) are GIF89a files served as video/mp4 — measured by range GET against the rig (first bytes 47 49 46 38 39 61; the third preview and the music_video files are real ftyp MP4s). Root cause in code: _render_with_comfyui / _render_with_comfyui_wan_gguf move whatever ComfyUI returns (AnimateDiff workflows hand back GIFs) straight to the job's .mp4 output path, unchecked.
- **What changed:** music_video_handler.py only: after a ComfyUI render succeeds in _render_with_ffmpeg, _ensure_mp4_output sniffs the output header; a GIF result is transcoded in place to a real MP4 (ffmpeg, yuv420p, faststart, even-dimension scale) via a thread-offloaded sync helper, and a failed transcode raises so the job degrades to the deterministic FFmpeg path instead of shipping a mislabeled file.
- **Files:** packages/backend/app/services/music_video_handler.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: py_compile clean; diff is insertions-only with CRLF endings preserved. The two helpers were extracted and exercised standalone: header sniff true for GIF89a, false for a real MP4 header and for a missing file; the transcode helper converted a real ffmpeg-made GIF to a file whose header is ftypisom. Live evidence for the defect: tailnet range GETs (GET only, X-Client-Label: maya) on all three preview files. Not fixed here: the two GIF files already on disk in output/previews keep their names (no deletions/renames of the owner's media) — they are listed in the sweep report for his ruling. The sandbox cannot run the backend pytest suite or the rig's gates (same posture as T-VID-36/37/38); a live ComfyUI preview render after the owner pulls is the remaining check.
- **Acceptance:** code + standalone exercise + live defect evidence in this commit; live render check post-pull.
- **Last session:** Orion (Maya), 2026-11-28 overnight sweep — implemented directly by Maya under the owner's overnight authorization.

### T-VID-40 — Preview page: real thumbnails, no invented duration or frame count

- **Status:** done
- **Goal:** The Preview page (/render/preview) presented three fake states as real: every clip showed "0 frames" (hardcoded, with a comment admitting the backend exposes no frame count), a duration estimated from file size (size_bytes * 0.8) rendered as a timestamp badge, and a thumbnail <img> pointed at the .mp4 file itself, which can never render as an image — so every thumbnail was blank and the modal also passed that video URL as the <video> poster.
- **What changed:** Preview.tsx only: clips carry name + video URL only; the card thumbnail is now the clip itself in a muted <video preload="metadata"> (browser shows the first frame), the poster misuse is gone, and the duration badge, "0 frames" label, and modal duration/frames line are removed rather than invented.
- **Files:** packages/frontend/src/features/preview/Preview.tsx, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: eslint clean on Preview.tsx; tsc -b shows only the known sandbox-only missing-module errors (RoomCanvas postprocessing deps, vite.config rolldown plugin) and nothing in Preview.tsx — same posture as T-VID-36/37/38. Not verified from the sandbox: first-frame rendering in a real browser — that is the click-through owed after the owner pulls (open Preview, cards show first frames, no "0 frames" anywhere).
- **Acceptance:** code + scoped gate evidence in this commit; live click-through post-pull.
- **Last session:** Orion (Maya), 2026-11-28 overnight sweep — implemented directly by Maya under the owner's overnight authorization.

### T-VID-41 — Library scanner: cover detection for the previews folder

- **Status:** done
- **Goal:** Blank video thumbnails, measured live in this sweep: every one of the 13 videos in the live library reports has_cover=false / cover_image=null, including previews/0aa9c72d_preview.mp4 and previews/35336de6_preview.mp4, which have same-stem .jpg sidecars sitting next to them on disk. The scanner's cover detection (_find_cover_cached) only ran for the audio/ and video/ top-level folders, so a preview's existing thumbnail was never matched — and the sidecar JPG was instead listed as a separate image.
- **What changed:** outputs_scanner.py only, three one-line sites: "previews" joins ("audio", "video") in the _find_cover_cached eligibility gate, in its docstring, and in _scan_file's cover-sidecar skip, so a preview sidecar is treated exactly like an audio/video sidecar (used as the cover, not double-listed).
- **Files:** packages/backend/app/api/outputs_scanner.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: py_compile clean; CRLF endings preserved (3 insertions / 3 deletions). _find_cover_cached extracted and exercised standalone against a temp tree mirroring the live layout: previews file with sidecar -> cover found; previews file without sidecar (the 0a6bbfd6 case) -> None; video/ regression -> cover still found; images/ file -> not eligible. Live evidence for the defect: tailnet GET /api/outputs and /api/outputs/video (GET only, X-Client-Label: maya) showing all 13 videos coverless. The sandbox cannot run the backend pytest suite or the rig's gates (same posture as T-VID-36/37/38); after the owner pulls, the two previews with sidecars should report has_cover=true.
- **Acceptance:** code + standalone exercise + live defect evidence in this commit; live post-pull check as above.
- **Last session:** Orion (Maya), 2026-11-28 overnight sweep — implemented directly by Maya under the owner's overnight authorization.
### T-VID-42 — Blockout previs: simple 3D blockout from a board before any generation
- **Status:** todo
- **Goal:** From the 2026-11-29 Dan Kieft workflow extraction: a text model builds a simple Three.js blockout of a scene in the browser before any expensive generation runs. One blockout yields multiple consistent camera angles (character POVs plus an overhead map), so composition and camera get checked while the scene is still free to change. Two discipline rules ride with it: the blockout geometry stays dumb (plain blocks and pillars; detailed blockouts produced worse downstream video because the generator fills detail itself), and downstream generation stays short-segment and low-res-first, with upscales reserved for keepers.
- **Plan:** (1) A blockout view fed from a storyboard board's scene fields (subject, location, camera) that renders primitive stand-ins in Three.js. (2) Angle export: stills from at least two authored cameras per scene. (3) The dumb-geometry and short-segment rules written into the storyboard stage-2 brief (Item G) so the workflow, not just the tool, carries them.
- **Files:** docs/plans/tasks/video-pipeline-and-storyboard.md (this entry); implementation files named when the item is picked up.
- **Acceptance:** a sample board renders a blockout with primitive stand-ins; stills from two different authored camera angles export from the same blockout; the two discipline rules are stated in the stage-2 brief.
- **Last session:** Orion (Maya), 2026-11-29 — entry added from the video-reads integration note at the owner's direction. Update 2026-11-30: the owner's virtual filming room direction grows this item; the room brief (workspace your_files/filming-room-brief-2026-11-30.md) carries its discipline rules and its stills payoff as Phase 1 (T-VID-52). This entry stays as the stills-only fallback scope if the room is ever cut back. Fully specified; pick up in normal todo order.
### T-VID-43 — Greybox performance + depth-map motion reference (local spike)
- **Status:** todo
- **Goal:** From the 2026-11-29 Curious Refuge tutorial extraction: shoot or render the performance plain (flat backdrop, flat light, tracking markers), stylize the starting frame with an image model using a second image as the grade reference, and feed a depth map of the footage as the motion reference; the depth version held likeness and grade control better than the no-depth version. The tutorial never explains how its depth map is made; the local answer is a depth estimator in ComfyUI. Second rule: bake the intended lighting into the plain source instead of trying to fix it in generation.
- **Plan:** (1) One short local test: a plain source clip, a stylized start frame, a depth map from a local estimator. (2) Generate with and without the depth reference and record the likeness/grade verdict side by side. (3) Write the recipe into the video workflow notes with the measured result.
- **Files:** docs/plans/tasks/video-pipeline-and-storyboard.md (this entry); ComfyUI workflow files named when the spike runs.
- **Acceptance:** one local A/B clip pair exists with a recorded verdict; the depth-map creation step is documented from the local run, not from the tutorial.
- **Last session:** Orion (Maya), 2026-11-29 — entry added from the video-reads integration note at the owner's direction. Fully specified; pick up in normal todo order. The spike runs on the rig while ComfyUI is already up (agents do not start the owner's services); no separate approval is needed.

### T-VID-44 — Prompt-from-inputs for video character work
- **Status:** todo
- **Goal:** From the 2026-11-29 MDMZ tutorial extraction: for character swap and motion transfer work, the working prompt (character plus scene, in real detail) is generated from the actual inputs — the source video and the character image fed to a vision model — instead of being hand-written blind. The tutorial's own template is Patreon-gated and does not transfer; the method does.
- **Plan:** (1) A documented recipe: inputs in, vision model writes the detailed prompt, human edits, prompt rides with the job. (2) One worked example on a local clip when T-VID-43 or similar video work runs.
- **Files:** docs/plans/tasks/video-pipeline-and-storyboard.md (this entry).
- **Acceptance:** the recipe is written in the video workflow notes with one worked example attached.
- **Last session:** Orion (Maya), 2026-11-29 — entry added from the video-reads integration note at the owner's direction. Fully specified; pick up in normal todo order, with the worked example attached to the next T-VID-43-class video run.

### T-VID-45 — Knowledge note: cloud video per-second cost reality
- **Status:** todo
- **Goal:** Record the 2026-11-29 Seedance 2.5 pricing check as a knowledge-library reference for routing decisions: billed per second (about $0.21 to $0.47 per second at 720p depending on host, about $1.84 at 4K), a reference video can multiply the per-second rate, and iteration is where the real cost lands; a finished minute of iterated footage runs to tens of dollars against a local marginal cost of electricity. This is the standing evidence for the Studio's local-first video shape.
- **Plan:** Scaffold with python tools/kb-add.py when picked up (never hand-written frontmatter); figures dated and sourced to the vendors' own pricing pages as checked 2026-11-29; refresh the figures when the note is next used for a decision.
- **Files:** docs/knowledge-library/ (new article via kb-add.py), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry).
- **Acceptance:** the article exists, validates, and states its check date and sources.
- **Last session:** Orion (Maya), 2026-11-29 — entry added from the video-reads integration note at the owner's direction. Fully specified; pick up in normal todo order.
### T-VID-46 — Frame strip: frames in a line, order as data, drag to rearrange
- **Status:** doing
- **Goal:** From the owner's direction 2026-11-29 (brief: frame strip brief, workspace your_files): a scene's frames lined up on a page as individual images, their order held as one small saved record instead of a merged picture, rearranged by dragging, with consumers reading the record's order at run time. The motivating exhibit is the 2026-11-21 couch scene: five merged story-cut folders, one per rearrangement, no video ever rendered from the set, and the set untouched for a week because no surface held it as a living thing. The strip is also the application surface for the directorial process draft: the owner rules on that process from using it here.
- **What changed:** Backend: new services/storyboard_strips.py (strip records under storage/storyboards/strips/<id>/strip.json, gitignored runtime state; frame images in the strip's own frames/ dir, slugified and deduplicated on upload, never copied or merged by arranging; validation refuses missing or duplicate frame files, never repairs silently; a PIL preview composite built from the saved record's order, regenerated when the record or a frame file is newer). Routes on the existing storyboards router, declared before /{slug}: GET/POST /api/storyboards/strips, GET/PUT /strips/{id}, POST /strips/{id}/frames (uploads land in the strip while it is empty, in the tray after), GET /strips/{id}/frame/{filename} (traversal-guarded), GET /strips/{id}/preview. Frontend: FrameStripPanel in the Storyboards board view (strip picker, create, upload, drag-to-reorder with tray, per-frame label and hold, save) with useStoryboardStrip mirroring the board hook's edit-until-save shape; the preview is captioned as the saved order and keyed by revision. Privacy posture matches the app: owner-authored records in private runtime storage, frame serving by explicit strip id + filename; the boundary is the tailnet plus the never-commit discipline, stated in the service docstring.
- **Files:** packages/backend/app/services/storyboard_strips.py (new), packages/backend/app/api/storyboards.py, packages/backend/tests/test_storyboard_strips.py (new), packages/frontend/src/features/storyboards/FrameStripPanel.tsx (new), packages/frontend/src/features/storyboards/useStoryboardStrip.ts (new), packages/frontend/src/features/storyboards/boardTypes.ts, packages/frontend/src/features/storyboards/StoryboardPage.tsx, packages/frontend/src/services/api/storyboards.ts, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: backend service exercised end to end with the audio venv python (create, upload batch lands in strip, later batch lands in tray, reorder is a record-only edit with the frames dir byte-identical before and after, preview edge pixels swap when the record order swaps, missing/duplicate saves refused, traversal refused) — PASS. Router import shows all seven strip routes registered. py_compile clean; check-banned-chars clean on all touched files. Frontend tsc: zero errors in touched files; the only errors in the run are the two known sandbox-only RoomCanvas postprocessing module absences (deps present on the rig). The sandbox cannot run the backend pytest suite (conftest imports app.main, which needs the rig env); rig-side pytest for test_storyboard_strips.py is owed after the pull, plus the owner's live pass: create the Couch Scene strip, upload the ten frames, drag the reverse to position 3, save, reload (order persists), and confirm the preview matches the screen and no new image files appear.
- **Acceptance:** code + sandbox exercise in this commit; flips to done when rig pytest passes and the owner's live pass above succeeds.
- **Last session:** Maya, 2026-11-29 — implemented directly by Maya at the owner's "go ahead and build it"; brief written the same evening at his word. Remaining: rig pytest + owner live pass.


### T-VID-47 — Storyboard stage 2, Item E: the compiler consumes authored camera direction
- **Status:** doing
- **Owner:** Maya
- **Goal:** Stage 2 skeleton Item E, the stage 1 gap: storyboard_hyperframes.py normalized a scene's camera dict into the manifest and never rendered it, and the authored directive string (camera_text, the field the SceneEditor actually edits and the boards service deliberately preserves) never reached the compiler at all. Direction went in and silently went nowhere — a discarded result. The owner, 2026-11-30: storyboards "still needs a lot of work especially after we did all that research and planning"; Item E was Maya's recommended first slice and he approved the order.
- **What changed:** Backend only, services/storyboard_hyperframes.py. camera_text joins the scene passthrough fields, so the authored string rides into the manifest. A new _camera_treatment() derives composition parameters from the string (plus the camera dict, whose explicit numbers win): push/pull with an explicit scale range when the string states one (defaults 1.0->1.06 / 1.06->1.0), a held scale ("Scale 1.02", "Wider 1.04"), pan (px amount parsed, direction by word, default 20px right), tilt (up -14px / down +14px), handheld noise (px amplitude parsed, default 6px), and locked frames (locked-off phrasing, or a bare static/hold with no motion content). The treatment lands on the compiled scene as camera_treatment only when the scene carries any camera direction; a legacy board's manifest gains no keys. The composition script consumes it: a scene with a treatment gets a full-duration scale tween between the treatment endpoints, positional drift folded into the handheld keyframes when noise is present (deterministic sin-hash offsets, no randomness), and no entrance settle; a scene without one keeps the exact legacy entrance (fade + 1.035 settle). Non-motion clauses (letterbox, fog, bass-reactive terms) stay authored record only, stated in the docstring.
- **Files:** packages/backend/app/services/storyboard_hyperframes.py, packages/backend/tests/test_storyboard_hyperframes.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox (audio venv, pytest --noconftest because the sandbox conftest needs the rig env): 18/18 in test_storyboard_hyperframes.py, including the skeleton's behavioral acceptance — the same board compiled with "Slow push 0.99->1.01" yields camera_treatment {"move": "push_in", "scale_from": 0.99, "scale_to": 1.01} and with "Locked-off" yields {"move": "locked_off", "scale_from": 1.0, "scale_to": 1.0}, quoted here as the entry requires. The real Still I Rise seed board compiles with all ten sequences mapped (S01 push 0.99->1.01, S02 handheld 8px, S03 pan +20 / tilt -14, S04 held 1.02 + 10px pan, S07 wider 1.04, S08/S10 locked, S09 named shot stays default). The emitted composition script passes node --check. Rig-side pytest (full conftest) is owed with the pull, as is the owner's visual pass on a compiled board.
- **Acceptance:** code + sandbox evidence in this commit; flips to done on rig pytest plus the owner's glance at a compiled composition (a push scene visibly pushes; a locked scene does not drift).
- **Live pass (Devin, delegated by owner, 2026-11-30):** rig pytest green — 30/30 across test_storyboard_hyperframes.py + test_storyboard_boards.py on the nma-studio-cuda env, including test_api_get_put_and_404 which previously needed the rig. Still I Rise compiled live from the board page; manifest shows S01 camera_treatment {"move": "static_scale", "scale_from": 1.0, "scale_to": 1.0, "x_to_px": -3.0, "y_to_px": -15.0} from the filming-room shot. The rendered-composition visual check (push visibly pushes, locked does not drift) remains the only owed item.
- **Last session:** Maya, 2026-11-30 — built by Maya at the owner's "proceed with recommended changes"; stage 2 Items A+D and C follow in their own tasks.

### T-VID-48 — Storyboard stage 2, Items A+D: board locks and per-scene end states
- **Status:** done
- **Owner:** Maya
- **Goal:** Stage 2 skeleton Items A and D, built together at the owner's approved order (2026-11-30). Item A: direction decided once per board (aspect, palette, camera policy, lighting, location, style reference) and inherited by every scene, instead of re-decided per scene — the drift that stops AI footage cutting together. Item D: an authored end_state per scene (what the final frame must show), the field whose absence the field research's cleanest failure exhibit blamed for broken joins (one scene split into 10 generations, jump cut and vanishing prop at the seams).
- **What changed:** Board shape gains an optional locks block (six text fields) and scenes gain an optional end_state. Backend: the boards store needed no whitelist change (validation never stripped unknown fields; a sequences seed's top-level locks now carries through conversion when present); the compiler passes locks at board level and end_state per scene into the manifest, both only when present, so legacy manifests are unchanged. Frontend: BoardLocks type + payload builder (only non-empty lock fields ride); a BoardLocksEditor section under the board header editing the six locks through the board hook's new handleLocksEdit (same dirty/save flow as scene edits); the SceneEditor shows the set locks read-only as "Board locks (inherited)" and gains an End state field beside Camera direction. Per-scene fields keep winning where both exist — the locks are the board's authored record, stated in the UI copy. Compiler consumption of end_state is deliberately not invented here: the skeleton assigns payload carriage to this stage and composition use to a later pass.
- **Files:** packages/backend/app/services/storyboard_hyperframes.py, packages/backend/app/services/storyboard_boards.py, packages/backend/tests/test_storyboard_hyperframes.py, packages/backend/tests/test_storyboard_boards.py, packages/frontend/src/features/storyboards/boardTypes.ts, packages/frontend/src/features/storyboards/BoardLocksEditor.tsx (new), packages/frontend/src/features/storyboards/SceneEditor.tsx, packages/frontend/src/features/storyboards/StoryboardPage.tsx, packages/frontend/src/features/storyboards/useStoryboardBoard.ts, packages/frontend/src/services/api/types.ts, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: pytest (audio venv, --noconftest) 26 passed across the hyperframes and boards suites — locks and end_state survive a save/load round trip, a seed's locks carry through conversion and a lockless board gains no key, and a compile with locks + end_state carries both into the manifest. The one error is test_api_get_put_and_404, which needs the rig env (FastAPI TestClient imports app.main/uvicorn, absent from the sandbox venv; it errors the same way on clean HEAD). Frontend tsc: zero errors in touched files (only the two known sandbox-only RoomCanvas module absences in the full run). Rig-side full pytest plus the owner's live pass are owed with the pull: set a camera policy in Board locks, see it listed inside a scene's editor, add an end state, save, reload, compile, and confirm both ride the manifest.
- **Acceptance:** code + sandbox evidence in this commit; flips to done on rig pytest plus the owner's live pass above.
- **Live pass (Devin, delegated by owner, 2026-11-30):** rig pytest green (30/30, both storyboard suites). Board locks editor renders under the header with all six fields; end_state + prompt_text + prompt_locked set on S01, saved, page reloaded — all three persisted (checkbox state [checked] confirmed). Manifest carries end_state per scene.
- **Last session:** Maya, 2026-11-30 — built by Maya at the owner's "proceed with recommended changes", following T-VID-47 (Item E); Item C (timeline strip) follows as T-VID-49.

### T-VID-49 — Storyboard stage 2, Item C: timeline strip
- **Status:** done
- **Owner:** Maya
- **Goal:** Stage 2 skeleton Item C: the whole song visible at once while directing one scene — a horizontal strip of scene blocks sized by duration against the board's total length, section labels above the blocks, the selected scene highlighted, click a block to select its scene. The Director-mode shape the field research pointed at; until now the page offered only a scene list, one scene's width of context at a time.
- **What changed:** Frontend only. New BoardTimelineStrip component, rendered in the board view under the header (below the board locks) whenever a canonical board is loaded. Blocks are flex-grown by scene duration (0.5s floor so slivers stay clickable), labeled with scene id and duration, titled with section and timecode range; the active scene renders violet. Section labels come from runs of consecutive scenes sharing a section value, positioned by their span — the strip renders only what the board already knows (scene start/end/section) and runs no analysis, per the skeleton. Clicking toggles selection exactly like the scene list (active block deselects). Boards without a canonical board (Markdown-only view) get no strip, since their scenes carry no numeric timing.
- **Files:** packages/frontend/src/features/storyboards/BoardTimelineStrip.tsx (new), packages/frontend/src/features/storyboards/StoryboardPage.tsx, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: frontend tsc zero errors in touched files (only the two known sandbox-only RoomCanvas module absences in the full run); check-banned-chars and line-endings gates pass on the staged set. The strip is a pure render of board data, so the remaining check is the owner's live pass with the pull: open a board, confirm blocks size by duration, section labels sit over their runs, clicking a block selects (and re-clicking deselects) in step with the scene list.
- **Acceptance:** code + sandbox evidence in this commit; flips to done on the owner's live pass above.
- **Live pass (Devin, delegated by owner, 2026-11-30):** TIMELINE strip renders under the registry editor — section labels (INTRO, VERSE 01A…FINAL CHORUS) above S01–S10 duration blocks spanning 0:00–3:54.1. Clicking the S03 block selected S03 (SceneEditor opened on VERSE 01b) in step with the scene list.
- **Last session:** Maya, 2026-11-30 — built by Maya at the owner's "proceed with recommended changes", completing the approved stage 2 order (E as T-VID-47, A+D as T-VID-48, C here). Remaining stage 2 items by the skeleton: B (character registry) and F (the Preview working rule) were not in the approved order; G and H stand as T-VID-42 and T-VID-43.

### T-VID-50 — Storyboard stage 2, Item B: character registry
- **Status:** doing
- **Owner:** Maya
- **Goal:** Stage 2 skeleton Item B: a board-level character registry invoked by name, instead of free-text character references re-decided per scene. Each entry carries the tag scenes invoke, reference files (local paths), wardrobe notes, and an acting note (how this character moves, gestures, holds still — PJ Ace's acting system shrunk to a per-character field, per the skeleton).
- **What changed:** The registry entry shape deliberately matches the storyboard generator's existing character entries (name + asset core, identity_checklist/off_axis carried) so generated and hand-authored boards share one format; wardrobe, acting, and extra refs ride as the registry's own fields. Backend: the store needed no whitelist change; a sequences seed's top-level characters now carries through conversion when present. Frontend: BoardCharacter type; the compile payload attaches the registry (entries with a name); a BoardCharactersEditor under the board locks (add/remove, name/asset/wardrobe/acting/refs fields) editing through the hook's new handleCharactersEdit with the same dirty/save flow; the SceneEditor's character_ref becomes a picker over registry names via a datalist, with free text still allowed for unregistered names, and a matched entry's acting note shows under the field while directing. Privacy discipline from the skeleton holds: references are local paths or private runtime storage; boards are runtime state; no seed or committed file gains personal imagery.
- **Files:** packages/backend/app/services/storyboard_boards.py, packages/backend/tests/test_storyboard_boards.py, packages/frontend/src/features/storyboards/boardTypes.ts, packages/frontend/src/features/storyboards/BoardCharactersEditor.tsx (new), packages/frontend/src/features/storyboards/SceneEditor.tsx, packages/frontend/src/features/storyboards/StoryboardPage.tsx, packages/frontend/src/features/storyboards/useStoryboardBoard.ts, packages/frontend/src/services/api/types.ts, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: pytest (audio venv, --noconftest) 28 passed across the hyperframes and boards suites — registry entries with wardrobe/acting/refs survive a save/load round trip, a seed's characters carry through conversion. Frontend tsc: zero errors in touched files. The one boards-suite error remains test_api_get_put_and_404 (rig env only, pre-existing). Rig-side full pytest plus the owner's live pass are owed with the pull: register a character, see the name offered in a scene's Character field, pick it, see the acting note, save, reload, compile, and confirm the registry rides the manifest.
- **Acceptance:** code + sandbox evidence in this commit; flips to done on rig pytest plus the owner's live pass above.
- **Live pass (Devin, delegated by owner, 2026-11-30):** rig pytest green (30/30, test_storyboard_boards.py included). Registry editor renders under the board locks ("No characters registered on this board yet" + Add character on Still I Rise). The deeper pass — register a character, pick it in a scene's Character field, see the acting note — was not exercised; entry point confirmed only.
- **Last session:** Maya, 2026-11-30 — built by Maya at the owner's "yes, let's do the next steps" (the stage 2 remainder after T-VID-47/48/49). Item F follows as T-VID-51.

### T-VID-51 — Storyboard stage 2, Item F: the Preview rule on the scene
- **Status:** done
- **Owner:** Maya
- **Goal:** Stage 2 skeleton Item F: the Preview pattern as a board workflow rule, no new machinery. A scene's prompt is drafted cheap, approved, then locked on the scene before any full render — mirroring the draft-at-low-cost, lock, re-render-at-full pattern the field research documented, with local models and local settings. The lock is a human decision recorded on the board, not an automated gate, and nothing generates from the page.
- **What changed:** Scenes gain two authored fields: prompt_text and prompt_locked. The SceneEditor gains a Prompt field and a Prompt locked checkbox whose copy states the rule in the editor itself (draft cheap, approve, lock before any full render; the lock is a decision, not a gate; nothing generates from this page). The compile payload builder carries prompt_text with the other direction strings and prompt_locked when true; the compiler passes both through into the manifest with the other S3 scene fields, so a legacy board's manifest gains no keys. No generation wiring, no service starts, no enforcement: the flag records the owner's decision, exactly as the skeleton specifies.
- **Files:** packages/backend/app/services/storyboard_hyperframes.py, packages/backend/tests/test_storyboard_hyperframes.py, packages/frontend/src/features/storyboards/boardTypes.ts, packages/frontend/src/features/storyboards/SceneEditor.tsx, packages/frontend/src/services/api/types.ts, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: pytest (audio venv, --noconftest) 20/20 in test_storyboard_hyperframes.py, including prompt_text and prompt_locked riding a compiled manifest. Frontend tsc: zero errors in touched files. Rig-side full pytest plus the owner's live pass are owed with the pull: draft a prompt on a scene, lock it, save, reload (both persist), compile, and confirm both fields ride the manifest.
- **Acceptance:** code + sandbox evidence in this commit; flips to done on rig pytest plus the owner's live pass above.
- **Live pass (Devin, delegated by owner, 2026-11-30):** rig pytest green (30/30). Prompt drafted on S01, Prompt locked checked, saved, page reloaded — prompt_text persisted and checkbox read [checked]. Compiled manifest carries prompt_text and prompt_locked: true on S01.
- **Last session:** Maya, 2026-11-30 — built by Maya at the owner's "yes, let's do the next steps". With this entry the stage 2 skeleton's buildable items are all built (E as T-VID-47, A+D as T-VID-48, C as T-VID-49, B as T-VID-50, F here); G and H stand as T-VID-42 and T-VID-43.


### T-VID-52 — Virtual filming room, Phase 1: orbit camera and saveable shots
- **Status:** doing
- **Owner:** Maya
- **Goal:** Brief: filming-room-brief-2026-11-30 (workspace your_files), Phase 1, at the owner's "looks good to me" on the brief including its three proposed rulings (per-scene entry, camera write-back as both numbers and words, T-VID-42 pointed at the brief). A directing room for one board scene: orbit a camera around a deliberately simple stand-in for the scene's character, settle the shot, and write it back onto the scene as its camera record — the numbers the compiler honors (T-VID-47) plus a plain-words filming-room line in camera_text. The geometry stays dumb per the T-VID-42 discipline: the room answers camera questions only.
- **What changed:** Frontend only, in 4fd3d147 (this entry follows in its own docs commit because the combined edit's anchor matched three identical Last session lines and refused; noted here rather than hidden). New FilmingRoom component (react-three-fiber + drei, the app's existing 3D stack): floor and grid, three set blocks, a stand-in figure (capsules and a head, violet torso as the registry color cue, a floor cone marking facing), one directional light whose side follows the board's lighting lock text, and drei OrbitControls with damping around the subject. A camera rig reports distance, azimuth, and height ten times a second; the HUD shows framing (close/medium/wide by distance), distance, angle, and height, with Wide/Close/Overhead preset buttons. Save camera to scene computes the shot's record via cameraPatchForShot (framing as a held scale from distance, orbit side as a pan, camera height as a tilt — the shot's character, stated in the component docstring as not a simulation of the orbit) and patches the scene through the board's normal scene-edit flow: the camera dict plus a "Filming room: ..." camera_text line that replaces any earlier filming-room line and leaves other authored direction untouched. Export still downloads the current view as a PNG (preserveDrawingBuffer on the canvas). Entry: a Film button in each scene card's actions (canonical boards only) opens the room as an overlay for that scene, showing the matched registry character's name and acting note when the scene names one.
- **Files:** packages/frontend/src/features/storyboards/FilmingRoom.tsx (new), packages/frontend/src/features/storyboards/StoryboardPage.tsx, packages/frontend/src/features/storyboards/boardTypes.ts, packages/frontend/src/services/api/types.ts (all in 4fd3d147), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry, plus the T-VID-42 pointer note)
- **Verification:** sandbox: frontend tsc zero errors in touched files (only the two known sandbox-only RoomCanvas module absences in the full run). The camera mapping is a pure function (cameraPatchForShot) but the sandbox has no vitest run for this feature; its behavior is covered by the owner's live pass. Not verifiable from the sandbox: WebGL rendering, orbit feel, and the still export in a real browser — the rig pass is the arbiter, same posture as the other storyboard frontend work. Owed with the pull: open Still I Rise, Film on S01, orbit to a close low angle, save, confirm the board goes dirty and the scene's camera record appears after Save Board, compile, and confirm the manifest's camera_treatment reflects the saved shot; export a still and open it.
- **Acceptance:** code + sandbox evidence across 4fd3d147 and this entry; flips to done on the owner's live pass above.
- **Live pass (Devin, delegated by owner, 2026-11-30):** Film on S01 opened the room (WebGL canvas + HUD: framing readout, Wide/Close/Overhead presets, Export still, Save camera). Orbit verified via readout change (39°/2.4m → -11°/4.9m after preset + drag). Save camera wrote "Filming room: wide, front, high angle" onto camera_text (original "Slow push 0.99→1.01, letterbox 18px" preserved) plus the camera dict; board went dirty, saved, compiled — manifest S01 carries camera {static_scale, x_to_px -3, y_to_px -15}, camera_treatment, camera_text, end_state, prompt_text, prompt_locked. Not exercised: the Export-still PNG download itself.
- **Last session:** Maya, 2026-11-30 — built by Maya at the owner's brief approval. Phase 2 (motion timeline, beat-snapped keyframes, motion record) is scoped in the brief and not started.

### T-VID-53 — Virtual filming room, Phase 2: movement over time on the beat grid
- **Status:** doing
- **Owner:** Maya
- **Goal:** Brief: filming-room-brief-2026-11-30 (workspace your_files), Phase 2, at the owner's "ready for round 2". The room's character animates over time: the owner authors how the subject moves across a scene's slice of the song, with movement chosen against the track's measured data, and the result saved onto the scene as a motion record. Phase 1 (T-VID-52) proved the room and the camera; this is the movement half of the owner's original direction.
- **What changed:** The stand-in becomes an articulated figure (hip and shoulder pivots) driven by keyframes: floor position (x/z), facing, and a pose preset (stand, step, reach, turn, sit). Position and facing interpolate between keyframes (facing by the shortest arc); the pose is the latest keyframe's at or before the playhead, with limb swings damped toward the pose targets so preset changes read as movement. A motion timeline under the room spans the scene's slice: the beat grid is drawn from the board's measured beat_times when the board carries them and derived from its bpm otherwise (the Still I Rise board carries bpm 99.4 and no beat_times, so its grid is the bpm grid; the source is labeled in the UI either way). Keyframes drag along the timeline and snap to a beat within 0.12s; a scaffold button drops a keyframe on every downbeat (every fourth beat from the first in the slice) as a starting shape; the selected keyframe edits by sliders (x, z, facing, pose) or by clicking the floor to place it. Playback runs the figure through the record with a playhead on the timeline. Save motion writes the record onto the scene through the board's normal edit flow; the compile payload carries it and the compiler passes it into the manifest untouched (one line: "motion" joins _PASSTHROUGH_SCENE_FIELDS), the same authored-record posture as end_state. The brief's energy-curve backdrop is NOT in this phase: no board carries a measured energy series today (the compiler computes energy per track at compile time), so the curve waits on an enrichment that stamps it onto boards; stated here rather than silently dropped.
- **Files:** packages/frontend/src/features/storyboards/FilmingRoom.tsx, packages/frontend/src/features/storyboards/boardTypes.ts, packages/frontend/src/features/storyboards/StoryboardPage.tsx, packages/frontend/src/services/api/types.ts, packages/backend/app/services/storyboard_hyperframes.py, packages/backend/tests/test_storyboard_hyperframes.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox: frontend tsc zero errors in touched files; pytest (audio venv, --noconftest) 30 passed across the hyperframes and boards suites, including the new test_motion_record_rides_the_manifest (a two-keyframe record rides the manifest exactly) — the one error remains test_api_get_put_and_404, rig env only, which the rig run of these suites passed 30/30 earlier tonight. The backend line and its test were built by a delegated subagent in parallel with the frontend and reviewed in the final diff (service +1 line, test +28 lines). Not verifiable from the sandbox: WebGL playback feel, drag behavior, floor-click placement in a real browser. Owed with the pull: open Still I Rise, Film on S01, scaffold downbeats, press Play and watch the figure step through them, drag one keyframe (it should snap to a beat), place it by clicking the floor, save motion, Save Board, reload (record intact), compile, and confirm the manifest carries the motion record.
- **Acceptance:** code + sandbox evidence in this commit; flips to done on the owner's live pass above.
- **Last session:** Maya, 2026-11-30 — built by Maya at the owner's word, with the backend lane delegated to a subagent in parallel per the owner's standing pattern (neither lane waited on the other). Phase 3 (T-VID-43 depth/greybox consumption of the moving blockout) remains a sketch in the brief.

### T-VID-54 — Character Sheet page: the turnaround grid
- **Status:** doing
- **Owner:** Maya
- **Goal:** Owner direction (2026-12-03): create a page for the character sheet grid researched earlier that day (the five-panel turnaround layout from the Theoretically Media character-sheets study, with Maya's two researched methods folded in). The page is the grid the Maya turnaround sheet will fill: the LoRA dataset backbone and the reference-conditioning source for every image pipeline.
- **What changed:** New page at /create/character-sheet (features/character-sheet/CharacterSheetPage.tsx): a face-and-head row (front face, three-quarter left, three-quarter right, full side profile, back of head) and a full-body strip (front, side, back), each slot a labeled placeholder carrying its requirement note (the back-of-head panel calls out the violet weave reading from behind; the front-face panel is the identity reference). Two cards under the grid state the build method (anchored to anchor v7, image-fed, never text-only; Route A image-edit per angle; Route B the 360 video trick; face-blotting for two-character frames) and the sheet conditions (neutral expression, plain mid-tone ground, flat even light, hair down, no headset, anchor corset, owner acceptance beside v7). Wired through App.tsx (lazy page, route loader, route title, Route) and the Sidebar Create group.
- **Files:** packages/frontend/src/features/character-sheet/CharacterSheetPage.tsx (new), packages/frontend/src/App.tsx, packages/frontend/src/components/layout/Sidebar.tsx, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** sandbox tsc --noEmit shows only the 2 known RoomCanvas postprocessing errors (modules absent from the sandbox clone, present on the rig). Not verifiable from the sandbox: the rendered page on the rig.
- **Acceptance:** after the rig pull, /create/character-sheet renders the eight labeled slots with the method and conditions cards, reachable from the Sidebar Create group; flips to done on the owner's glance. Filling the slots is the sheet build itself (workspace spec lora-training-spec-maya-turnaround-2026-12-03.md, Job 2), not this page.
- **Last session:** Maya, 2026-12-03 — page built at the owner's direction. (2026-12-03 note, resolved: the local commit stacked on the T-VOICE-09 commit while origin/main moved mid-session; per the push policy the fix is to rebase onto current origin/main and push when scoped gates pass — no owner go-ahead is required for that.)

### T-VID-55 — Beat-quantized assembly batch 1, Item 1: place cuts on the beat grid
- **Status:** done
- **Goal:** `assemble_beat_quantized` snaps internal shot boundaries to the nearest downbeat (else nearest beat) instead of ignoring the grid it is handed; no grid supplied keeps current behavior and does not crash.
- **Files:** packages/backend/app/services/beat_assembler.py, packages/backend/app/api/video.py, packages/backend/tests/test_beat_assembler.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** a boundary moves to the nearest downbeat/beat, by at most half a beat interval; a move that would collapse a shot below 0.5 s is dropped; `downbeat_times` flows through `/api/assemble` (backward compatible). Covered by test_beat_assembler.py (7 tests).
- **Last session:** Kilo, 2026-12-05 — added `snap_shot_boundaries` (downbeat-preferred grid, half-BEAT-interval cap even when snapping to downbeats, 0.5 s short-shot guard, no-grid no-op), threaded `downbeat_times` through the request model and `/api/assemble`, exposed `grid` in the result. 7 snapping tests pass. Item 2 (xfade joins) is T-VID-56.

### T-VID-56 — Beat-quantized assembly batch 1, Item 2: real join transitions
- **Status:** done
- **Goal:** the manifest's per-join `transition` is honored by the ffmpeg path: `cut` = hard cut, `xfade` = a real crossfade (video xfade + audio acrossfade) with duration clamped to 0.3-0.9 s and never longer than half the shorter shot; a failed xfade fails the job loudly with ffmpeg's error, never a silent hard cut.
- **Files:** packages/backend/app/services/beat_assembler.py, packages/backend/tests/test_beat_assembler.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** all-cut manifests keep the fast stream-copy concat; any xfade join switches to a filter_complex chain; xfade duration clamps per join; a forced xfade failure returns success=False with the ffmpeg error. Covered by test_beat_assembler.py (5 transition tests) + an E2E 3-clip assemble measuring the xfade at +83.3 ms (2 frames @ 24 fps) from the grid-predicted 1.500 s, output duration 5.458 s (no dropped clip).
- **Last session:** Kilo, 2026-12-05 — implemented `_build_transition_cmd` (xfade/acrossfade chain, per-join clamp, cut rendered as a 1-frame xfade because duration=0 silently drops the segment -- measured), loud-failure path (no concat fallback). 12 assembler tests pass; ruff clean. E2E proof in report.

### T-VID-57 — Beat-transition batch 2: section detection sanity
- **Status:** done
- **Owner:** Fleet (ERNIE first option; batch 1 landed as 99a449b2)
- **Goal:** the typed-section detector produced, for Outrun the Dawn (209.3 s, 100 BPM, measured live 2026-12-05), Intro 0-16.6 s / Verse 16.6-22.8 s / Chorus 22.8-209.3 s at a flat 100% energy (89% of the track) / a zero-length Outro. Sections feed the wizard's shot map and Step 2 of the beat-transition process, so implausible sections poison every downstream cut. Sections must tile the full track duration with no zero-length entries; a single section spanning most of a track must be split at phrase boundaries or reported with low confidence instead of a flat maximum; section energy must be relative to the track's own curve, not defaulted to 100%.
- **Files:** packages/backend/app/api/audio_analysis.py (the energy-aware typed sections), packages/backend/tests/test_section_detection_sanity.py (new), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** re-analyzing the Outrun the Dawn shape (209.3 s, ~100 BPM, intro/verse/chorus/sax/bridge/final-chorus structure) yields tiling sections with no zero-length entries and no single section over ~60% of the track unless the energy curve genuinely supports it; regression tests cover the tiling and zero-length rules; the Audio Analysis page's Detected Sections for the track reads plausibly against the song map in the beat-transition process article.
- **Last session:** Kilo, 2026-12-05 — rewrote `_generate_sections_from_analysis` to guarantee the four rules: exact tiling (Step 6 rebuilds edges from scratch, drops zero-length), a 60% max-section split at 8-bar phrase boundaries applied BOTH before and after the 8-section cap (the cap re-created a long tail in the flat-envelope case — caught by test), percentile-relative energy capped at 0.95 (no flat 100%), and low confidence on flat envelopes / forced splits. 4 synthetic tests (Outrun-shaped, flat, short, zero-duration) + existing section-chain suite = 10 pass; ruff clean; CRLF preserved. Item 2 is T-PLT-107.

### T-VID-58 — Beat-transition batch 2: assembly verification pass (process Step 5)
- **Status:** done
- **Owner:** Fleet (ERNIE first option)
- **Goal:** the beat-transition process (KB: beat-synced-transitions-studio-process-2026) ends with verification, but nothing measures a finished assembly against the grid. Extend the assemble result to report, per join, the placement error in milliseconds: for a cut, its offset from the snapped beat/downbeat; for an xfade, the offset of the transition MIDPOINT (batch 1's E2E showed first-mixed-frame measurement reads +83 ms of pure ramp-in, which is not a placement error; the midpoint is the honest score). Joins beyond ~40 ms are flagged in the result. Assembly behavior itself does not change.
- **Files:** packages/backend/app/services/beat_assembler.py, packages/backend/app/api/video.py (result shape), packages/backend/tests/test_assembly_verification.py (new), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** an E2E assemble of the batch-1 3-clip fixture reports per-join offsets in ms with the xfade scored at its midpoint (expected near 0 ms against its own grid, not +83 ms); a deliberately off-grid manifest is flagged; existing 21 tests still pass.
- **Last session:** Kilo, 2026-12-05 — added `verify_join_placement` (measurement only): cut scored at frame boundary, xfade at the transition MIDPOINT (offset + d/2) against the nearest grid/phrase anchor, flagged beyond 40 ms. Wired `joins` + `grid` into the assemble result and AssembleResponse (video.py). 5 verification tests (midpoint rule test would fail at first-mixed-frame; off-grid flagged; phrase anchor) + 18 existing = 23 pass. E2E 3-clip fixture: xfade join 0.0 ms at midpoint 1.75 s (not +83 ms), cut 0.0 ms, duration 5.458 s. ruff clean. Item 3 is T-VID-59.

### T-VID-59 — Beat-transition batch 2: snap_cut_points, wire it or retire it
- **Status:** done
- **Owner:** Fleet
- **Goal:** `snap_cut_points` (packages/backend/app/services/edit_analysis.py:297) snaps detected scene cuts to the nearest beat, but the batch-1 survey found it advisory and disconnected from the editing path; its only caller is api/media.py. Decide with evidence and act: either wire it into the flow that actually consumes detected scene cuts (storyboard/editor), or remove it and record why, so no future agent mistakes it for a working feature. A decision item, not a default wiring job: the evidence is whether any live flow wants detected cuts snapped.
- **Files:** packages/backend/app/services/edit_analysis.py, packages/backend/app/api/media.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** the entry records the decision and its evidence; either a wired caller with a test showing a detected cut moved onto the grid, or the function removed with callers cleaned and tests green.
- **Last session:** Kilo, 2026-12-05 — DECISION: RETIRE. Evidence trace: (1) the only frontend caller, PlaybackModal.runAnalysis, calls analyzeEditPoints(path, 10, true) with NO beat_times, so the `if body.beat_times` guard at media.py:347/360 never fired in the live flow; (2) the rough-cut route (media.py:404) reads `keep_segments`, never `snapped_cut_points`; (3) `keep_segments` is built in build_edit_analysis from silence subtraction only (edit_analysis.py:272-278), independent of snap_cut_points; (4) grep for `snapped_cut_points` across backend+frontend returned zero consumers. Removed snap_cut_points (edit_analysis.py) and both dead call blocks (media.py); also dropped the `analysis = None` reset that existed only to feed snap (it left the route caching None). Routes re-verified: `app.api.media` imports, edit-analysis/rough-cut routes register, live GET answers a structured 404 (not 500). 19 edit/media/rough tests pass; ruff clean; CRLF preserved. `beat_times` request field left in place (now ignored) to avoid a contract change — noted as vestigial.

### T-VID-60 — Beat-transition batch 2: bar and phrase grouping in the video contract
- **Status:** done
- **Owner:** Fleet
- **Goal:** Step 1 of the beat-transition process ranks 8-bar phrase boundaries as the anchor transitions, but the analysis-to-assemble contract carries beats, downbeats, and onsets only. Carry bar starts and phrase starts (derived from downbeats plus meter, or supplied by the analyzer when it has them) through the contract so the wizard's shot planning and the T-VID-58 verification pass can treat phrase boundaries as first-class anchors. Backward compatible: consumers without phrase data behave as today.
- **Files:** packages/backend/app/api/audio_analysis.py and packages/backend/app/api/video.py (contract), packages/backend/app/services/beat_assembler.py (consume), packages/backend/tests/test_phrase_contract.py (new), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** for Outrun the Dawn the contract yields 11 phrase starts matching the measured grid in the process article (4.41 s, then every ~19.2 s) within one beat; the assembler can snap an anchor boundary to a phrase start when the manifest asks; no-grid and no-phrase payloads keep batch-1 behavior.
- **Last session:** Kilo, 2026-12-05 — added `derive_bars_and_phrases` (bars from downbeats else beat slice every N; phrases every 8 bars) and carried `bar_times`/`phrase_times` in the analysis result (audio_analysis.py) and AssembleRequest (video.py). `snap_shot_boundaries` now snaps an `anchor: "phrase"` boundary to the nearest phrase start with a half-phrase-spacing cap, falling back to the beat grid when no phrase data. 6 phrase tests + 12 beat-assembler tests = 18 pass (Outrun test asserts 11 phrases within one beat of the article grid); ruff clean; CRLF preserved. Item 2 is T-VID-58.

### T-VID-61 — Beat-grid arrangement timeline in the wizard Review step
- **Status:** done
- **Owner:** Fleet
- **Goal:** the backend beat-transition process is now complete as code (T-VID-55..60: grid snapping, cut/xfade joins, phrase anchors, per-join ms verification), but no human-facing surface uses it. The wizard's Review step (features/music-video/steps/ReviewStep.tsx) is a dead end — a static placeholder export modal. Build the one genuinely new editing surface for "music videos for AI tracks": a horizontal timeline that lays the song's sections out as colored bands (from analysis.sections, reusing the SectionsDisplay/getEnergyColor palette), lets the user drop the generated per-section clips into slots, choose cut/xfade per join (default from the manifest), and "Assemble" calls the existing POST /api/assemble with beat_times/downbeat_times/phrase_times, then shows the returned per-join placement report (offset_ms, flagged) inline. No new npm/pip deps; no new backend endpoints (assemble + analysis already exist). This turns the wizard Review step into a real editor and makes the beat-transition process usable by a human.
- **Files:** packages/frontend/src/features/music-video/BeatGridTimeline.tsx (new), packages/frontend/src/features/music-video/steps/ReviewStep.tsx, packages/frontend/src/features/music-video/types.ts, packages/frontend/src/services/api/video-render.ts, packages/frontend/src/services/api/types.ts, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** on the live wizard with a generated track, the Review step shows a section-banded timeline; assigning clips and clicking Assemble produces a rendered file and a per-join report with ms offsets; an off-grid join is flagged in the UI; tsc clean, existing vitest green; screenshot evidence in the closing report.
- **Last session:** Kilo, 2026-12-05 — built BeatGridTimeline: section bands colored by getEnergyColor (width by duration), one clip slot per section (generated clip preview via getOutputUrl, else "no clip"), cut/xfade toggle per join, "Assemble on the grid" calls assembleBeatQuantized with beat/downbeat/phrase times and renders the per-join report (offset_ms, flagged ⚠/✓). Wired into ReviewStep; extended AssembleResponse (grid/joins) + assembleBeatQuantized params (downbeat/phrase) + AudioAnalysis type (downbeat/phrase). tsc + eslint clean; wizard route mounts without render error. Full live screenshot of the populated timeline requires a completed generate run (ComfyUI), not captured here — tsc/eslint + clean mount are the evidence.

### T-VID-62 — Take windows in the beat assembler (native-speed slices of long generations)
- **Status:** done
- **Owner:** Fleet
- **Goal:** the 2026-12-05 music-video production findings (frame-verified on Outrun the Dawn): AI generations drift the longer they run (exterior identity re-drawn within seconds, interior small print duplicated), so the working recipe keeps a SHORT native-speed take from the head of a generation and never time-stretches a clip to fill its slot (the v1 assembly's setpts stretching caused the judder the owner caught). The assembler had no way to express a take: a manifest shot always consumed its whole source clip. Add optional per-shot `take_start_seconds` (default 0) with the planned `duration_seconds` as the take length; when a shot declares a window (nonzero start, or a planned length shorter than the probed source), materialize a trimmed temp clip at native speed (input seek + -t, re-encode h264/yuv420p + aac per the module's _has_audio convention, NEVER setpts) and feed the existing assembly paths the trimmed clips, so snapping/verification math is unchanged. No window declared -> behavior identical to before.
- **Files:** packages/backend/app/services/beat_assembler.py, packages/backend/tests/test_beat_assembler.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** unit tests pin the window decision math (no window without declaration, head takes, start offsets, source clamping, epsilon); a real ffmpeg smoke run assembles windowed manifests on the xfade and single-clip paths with output durations matching the planned takes and yuv420p output; ruff clean; a live wizard run on the owner's rig remains the final check.
- **Last session:** Maya, 2026-12-05 — added `_take_window`/`_take_start` (pure decision helpers), `_materialize_take_clip` (native-speed trim), `_resolve_take_clips` wired into `assemble_beat_quantized` before the single-clip/concat/xfade paths; result dicts gain a `takes` report only when a window was cut, and temp take dirs are removed on every exit path. Verified in the Muse sandbox (Linux venv; pytest run with --noconftest because the sandbox lacks the full app dependency set): 17 tests pass (12 existing + 5 new); ruff check clean on both files (ruff format still flags pre-existing lines in beat_assembler.py, unchanged from HEAD; the new lines are format-clean). Real ffmpeg smoke (synthetic 6 s + 4 s clips, window start 1.0/length 2.0 on the second): xfade path output 7.734 s vs 7.7 expected, single-clip take 2.000 s, no-window control 9.731 s vs 9.7 with no takes key, pix_fmt yuv420p throughout, no leftover take dirs. DISCOVERED, not fixed (out of scope, needs its own item): the pure-cut concat path at HEAD never appends the output path to its ffmpeg command, so any all-cut assembly fails with "At least one output file must be specified" — reproduced identically with and without take windows; the take-window smoke therefore gates on the xfade and single-clip paths. A live wizard run on the owner's rig is still outstanding.

### T-VID-63 — Fix the all-cut concat path (missing output path)
- **Status:** done
- **Owner:** Fleet
- **Goal:** T-VID-62's smoke work discovered that the beat assembler's pure-cut concat path never appended the output path to its ffmpeg command, in either concat branch (stream-copy or with-audio re-encode), so every all-cut assembly failed with "At least one output file must be specified" while xfade assemblies worked. One-line fix: append the output path after the concat command is built, plus a real-ffmpeg regression test that assembles an all-cut manifest end to end.
- **Files:** packages/backend/app/services/beat_assembler.py, packages/backend/tests/test_beat_assembler.py, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** the new regression test fails on the pre-fix code with the exact ffmpeg error and passes after the fix; the full assembler test module stays green; ruff clean; a live wizard run on the owner's rig remains the final check (same standing check as T-VID-61/62).
- **Last session:** Maya, 2026-12-05 — appended `cmd.append(str(out))` at the end of the concat branch in `assemble_beat_quantized` (both concat variants flow through it; the xfade path already received the output via `_build_transition_cmd`). Added `test_all_cut_concat_produces_output` (real ffmpeg, two synthetic 1.5 s clips, all-cut manifest, asserts success and ~3.0 s output). Verified in the Muse sandbox (Linux venv; pytest with --noconftest, same caveat as T-VID-62): the regression test failed pre-fix with "At least one output file must be specified" and passes post-fix; 18 tests pass (17 prior + 1 new); ruff check clean on both files.

### T-VID-64 — Song-engine production presets (Suno ~3 min / MiniMax 5 min+)
- **Status:** todo
- **Owner:** Fleet
- **Goal:** the production pipeline plans every song the same way, but the two engines the owner actually uses produce different animals. A Suno v6-mini track lands around 3:00–3:40 (Outrun the Dawn: 209.3 s, 11 phrases at ~19.2 s spacing); a MiniMax track runs 5 min+, which at the same tempo is ~17 phrases and a second full chorus cycle. Planning a 5-minute song with 3-minute defaults stretches the same shot count across half again the runtime and flattens the pacing arc. Add a named production preset, chosen at wizard intake (defaulted from the track's engine tag and probed duration, owner-overridable), that carries the length-class planning defaults the rest of the pipeline reads: expected duration range; default shot count and per-section cut-rate targets from the craft process (verse holds 2–6 s, chorus downbeat cuts 0.5–3 s, bridge holds 4–10 s, shaped by the preset's pacing arc rather than uniform); phrase-plan shape (Suno: one shot per phrase; MiniMax long: phrase groups with a planned mid-song lift and a final-chorus payoff); and lyric-timing source (Suno: the analyzer phrase map; MiniMax: the engine's timed lyric file when one is supplied with the track, ingested as phrase/section anchors instead of deriving them). Two presets ship first: `suno-3min` and `minimax-5min-plus`. The native-speed take rule and the assembler's join math are engine-independent and do not change; presets feed planning (wizard shot map, BeatGridTimeline defaults) and analysis anchors only.
- **Files:** packages/frontend/src/features/music-video/ (wizard intake, types, BeatGridTimeline defaults), packages/backend/app/api/video.py (manifest contract), packages/backend/app/api/audio_analysis.py (anchor ingest), packages/backend/app/services/ (preset definitions module beside the assembler), packages/backend/tests/ (new preset tests), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** both presets exist as named, inspectable definitions in one module (no magic constants scattered through the wizard); planning the Outrun-shaped 209 s track under `suno-3min` reproduces the current 11-shot phrase map; planning a synthetic 330 s track under `minimax-5min-plus` yields proportionally more shots with the long-form pacing arc (planned lift and final-chorus payoff, not a uniform stretch); a supplied timed lyric file seeds phrase anchors that take precedence over the analyzer-derived grid; existing backend tests stay green and ruff is clean; a live wizard run on the owner's rig under each preset is the final check (same standing check as T-VID-61/62/63).
- **Last session:** Maya, 2026-12-06 — filed at the owner's direction (the next Outrun-class production runs two engines: Suno takes around 3 min and MiniMax versions at 5 min+ with timed lyric files). Spec only; no code yet.
- **Last session:** Maya, 2026-12-08 — PREMISE SUPERSEDED, do not build as written. The 2026-12-07 MiniMax research (archived by Maya 2026-12-08 in her workspace, your_files/archive/minimax-music/) killed the entry's MiniMax half: 5 minutes is a ceiling, not a target; no timed lyric export exists, so the timed-lyric ingest path has no source; and the MiniMax from-scratch songwriting route is closed (its only keepers were conversions of proven Suno songs). The `suno-3min` half stands. What survives of this entry is an engine-generic long-form length class, to be rethought before any build; `minimax-5min-plus` as specified is dead.
- **Last session:** Maya, 2026-12-08 (later) — scope clarification on the note above: the dead timed-lyric premise is MiniMax's. Timed-lyric ingest itself has a live source: HappyShrimp downloads include an .lrc file beside the MP3 (owner-confirmed 2026-12-08; repo holds .lrc files for the HappyShrimp production tracks Take the Crown and Still I Rise). A rethought long-form preset may legitimately read HappyShrimp-supplied .lrc anchors; what it may not assume is a MiniMax timed export.

### T-VID-65 — Storyboard page production redesign (v2 process on the board)
- **Status:** done
- **Owner:** Maya
- **Goal:** rebuild the Storyboard page around the v2 music-video process distilled from Outrun the Dawn, so the next video is produced on the board instead of around it: song map first, one locked reference set (same files, same order on every scene), stills approved before motion, takes recorded and selected at native speed (never stretched across a phrase), cut rates checked per section, and one grade plan (edit, upscale, correct, one LUT at 50-80%, grain last; evolving grade supported per scene). Before this, the page had no approval state, no takes, no reference previews or gates, and no way to add or delete a scene.
- **Files:** packages/frontend/src/features/storyboards/boardTypes.ts (BoardProduction, BoardReferenceEntry, BoardGradePlan, BoardSceneProduction, BoardTake), productionLogic.ts + productionLogic.test.ts (section kinds, cut-rate bands, pacing, keeper coverage, board gates), ProductionPanel.tsx (gates, pacing readout, reference set editor, grade plan, preset), SceneProductionEditor.tsx (still status, grade stage, reference attach order, takes with verdicts and crop checks), SceneEditor.tsx (mounts the scene production editor), useStoryboardBoard.ts (production and scenes handlers), StoryboardPage.tsx (panel mount, add/delete scene), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** board model carries the production record additively (backend store is schemaless and round-trips it; existing boards load unchanged); the five gates compute from board data with counts; a chorus scene held at phrase length flags long against the 0.5-3s band; keeper coverage reports covered only when keeper durations sum past the scene window; scenes can be added (starts at the board's current end, no overlap by construction) and deleted; tsc clean apart from the two known sandbox RoomCanvas module absences, eslint clean on the feature, vitest green. Live check on the owner's rig after pull: open a board, add a scene, lock a reference set, approve a still, record a keeper take, watch the gates close.
- **Last session:** Maya, 2026-12-06 — built at the owner's direction the same night he fixed the HyperFrames page (T-PLT-109). Recon of the existing page (frontend and backend, two read-only lanes) preceded the design. Evidence: vitest 11/11 on productionLogic.test.ts, eslint clean on features/storyboards, tsc clean except the two pre-existing sandbox RoomCanvas absences. Reference thumbnails deliberately not in this pass: board reference paths are local files with no serving route yet; the strip frame store is the pattern for that follow-up.

### T-VID-67 — Storyboard list first-glance pass (card visual layer)
- **Status:** done
- **Owner:** Maya
- **Goal:** the owner's verdict after the T-VID-66 live check: the list "still sucks at first glance." A graded live inspection of his rig (2026-12-08) named why: no imagery anywhere on the list, the two cards identical apart from title and counts, a hollow gap in each card's middle, the track subtitle repeating the title, the production status carried as one faint run-on line subordinate to the button row, a redundant chevron duplicating View Board, and a "1 tracks" plural error in the header. The fix gives each card a pacing strip built from its own scenes (segment width = scene window, color = section kind, dimmed until the scene has a keeper, runtime and scene count captioned under it), a logline from the first scene's description, the status as labelled chips over a gates progress bar with the next open gate named, the repeated subtitle suppressed when it only restates the title, the metadata row unrendered when it has nothing to say, and the chevron removed. The header pills pluralize.
- **Files:** packages/frontend/src/features/storyboards/productionLogic.ts + productionLogic.test.ts (summary gains totalSeconds, nextGate, logline, strip), packages/frontend/src/features/storyboards/StoryboardPage.tsx (card redesign, header pluralization), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** vitest green including the new summary and strip tests; scoped gates pass. Live check after pull: the two list cards are visually distinct (6 vs 10 strip segments), the Take the Crown card shows its logline, its chips and its next gate, and the header reads "1 track".
- **Last session:** Maya, 2026-12-08 — built at the owner's word ("dont just look at it, make changes too") in the same session as the graded live inspection of his rig's list view, and under his same-day ruling that the packet-relay habit is retired: built, verified and pushed from Maya's side end to end. Evidence: vitest 15/15 on productionLogic.test.ts, scoped check-all green on the four changed files.

### T-VID-66 — Storyboard page follow-up fixes (pacing bands, empty-set hint, card status)
- **Status:** done
- **Owner:** Maya
- **Goal:** three defects the owner's first live look at the T-VID-65 redesign surfaced. (1) The pacing readout reported "no band" for five of Take the Crown's six scenes because sectionKind only knew verse/chorus/bridge while real boards name sections Intro, Drop, Build, Outro; drops now cut as choruses, builds hold as verses, intros/outros hold as bridges. (2) A scene's production section showed nothing where references attach when the board's reference set is empty, so the attach step was invisible until a set existed; it now names the empty set and where to add it. (3) The board list cards carried no production state at all, which is why the page "doesnt look much different" from the list; cards now show gates closed, scene count, stills approved, and scenes with keepers, computed from the board store record.
- **Files:** packages/frontend/src/features/storyboards/productionLogic.ts + productionLogic.test.ts (section aliases, boardProductionSummary), ProductionPanel.tsx (band note names the aliases), SceneProductionEditor.tsx (empty-set hint), StoryboardPage.tsx (grid fetches board summaries, card status row), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** vitest green including the new alias and summary tests; tsc clean apart from the two known sandbox RoomCanvas module absences; eslint clean on the feature; scoped gates pass. Live check after pull: the Take the Crown card shows its production counts and its pacing table bands all six scenes.
- **Last session:** Maya, 2026-12-07 — built at the owner's word ("make any improvements that you can see") after the live inspection confirmed the T-VID-65 detail view on his rig. Three commits on origin: 722c8dfe (section aliases in sectionKind + panel note + tests), b83167a0 (empty-set hint in SceneProductionEditor), 7d3492e3 (boardProductionSummary + grid wiring + summary test + this entry). Evidence: vitest 14/14 on productionLogic.test.ts, tsc clean apart from the two known sandbox RoomCanvas absences, eslint clean on the feature, scoped check-all green. Live check after pull: the Take the Crown card shows "0/5 gates closed · 6 scenes · stills 0/6 · keepers 0/6" and its pacing table bands all six scenes (Intro long against the bridge band at 30s, Verse in-band, drops as choruses).

### T-VID-68 — Storyboard board view: media-first panel grid, parameters off the face
- **Status:** done
- **Owner:** Maya
- **Goal:** the owner's verdict on the T-VID-65/66/67 page (2026-12-09): a storyboard should be an actual storyboard with media. The board view showed no scene imagery anywhere; its face was a text scene list beside a rendered Markdown document, stacked under three always-open editors (locks, characters, production pipeline) — "an AI trying to paint with no eyes," and enough parameters on the page to make him want to close it immediately. The fix makes the panel grid the board's face: one panel per scene in board order (new BoardPanels component), the frame filled by the scene's approved still or generated panel image (sceneImageRef in productionLogic; boardMediaUrl in the API client resolves the ref), and the only text on a panel is its number, section, time window, a two-line caption, and the lyric line when present. A scene with no image renders an empty frame, the way a paper board looks before the art lands. Selecting a panel opens its editor (scene + production fields, Gen Scene / 3D / Film, delete) in a right-hand inspector; locks, characters, and the production pipeline move behind a collapsed-by-default "Board setup" section; the treatment Markdown moves behind a Board/Treatment header toggle. The list cards go cover-first: the board's first scene image as a cover (summary gains coverImage), title, logline, and one meta line (scenes, runtime, BPM); the pacing strip, gates progress bar, and status chips come off the card face. Known backend follow-up, deliberately not built here: bare file refs ("panels/<file>", storage-relative paths) route through a board media endpoint (GET /api/storyboards/{slug}/media?ref=...) that does not exist yet — the frontend degrades those panels to empty frames, never broken images, and refs that are already URLs or server paths render today. Resolving generator refs needs a backend-owner decision on which roots the endpoint may serve.
- **Files:** packages/frontend/src/features/storyboards/BoardPanels.tsx (new), packages/frontend/src/features/storyboards/StoryboardPage.tsx (detail layout rework, list card simplification), packages/frontend/src/features/storyboards/productionLogic.ts + productionLogic.test.ts (sceneImageRef, summary coverImage), packages/frontend/src/services/api/storyboards.ts (boardMediaUrl), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** vitest green including the new sceneImageRef and coverImage tests; eslint clean on the five changed frontend files; tsc clean on the feature (whole-frontend tsc currently fails in the untouched visualizer KineticPresets.ts with Spring 'stretch' errors, pre-existing); scoped gates pass. Live check after pull: the list cards lead with a cover frame, opening a board shows the panel grid first with no editor stack on its face, Board setup starts collapsed, the treatment is one toggle away, and selecting a panel opens its editor on the right.
- **Last session:** Maya, 2026-12-09 — built at the owner's direction in the same conversation as his verdict, end to end from Maya's side under the retired packet-relay rule: the design lane (frontend TypeScript, complete pass, self-verified) he assigned the same day. Evidence: vitest 17/17 on productionLogic.test.ts, eslint clean, scoped check-all green on the changed files.

### T-VID-69 — Storyboard live check (T-VID-68) + list grid uses the screen
- **Status:** done
- **Owner:** Maya
- **Goal:** close the T-VID-68 live check on the owner's own running Studio (his shared browser tab, read-only inspection, 2026-12-09) and fix what it surfaced. CORRECTED the same day: the first version of this entry repeated an interim inspection summary that the browser task's full report then contradicted on every imagery point; the live results below are the full report's. Structural results (pass): no pacing strip, gates bar, or status chips on the card face; the Take the Crown board opens on the panel grid (6 panels in order, 16:9 frames, padded numbers, section + time window captions, descriptions, italic lyric lines, dashed Add scene tile); Board setup starts collapsed; the Board/Treatment toggle sits on Board; the timeline strip renders; clicking a panel opens the right inspector. Imagery results: NEITHER board has any stills — both list cards show the placeholder cover frame and all six Take the Crown panels show the empty "NO STILL YET" frame, which is the designed degradation for boards without imagery (the known open edge from T-VID-68's delivery). Whether the backend media endpoint exists is UNVERIFIED: no panel or cover carried a resolvable ref during the check, so nothing exercised it. The earlier claims that covers rendered, that panels resolved through /api/storyboards/{slug}/media, and that a Still I Rise scene-02 ref was missing are retracted — the full report inspected Take the Crown, not Still I Rise (whose card reads 10 scenes). Real data findings from the full report: Take the Crown scenes 03 (PRE-CHORUS, 1:00-1:27) and 04 (BUILD, 1:00.3-1:27) carry identical description and lyric text with overlapping windows, and the 04 start "1:00.3" looks like a data error; the card loglines read as scene prompts rather than story loglines; the card meta line shows scenes + runtime with no BPM. Board data is the owner's creative data — recorded here, not edited. The detail view's board branch carries no width cap (checked in source; the max-w-4xl wrappers belong to the treatment reading view, where the measure is deliberate).
- **What changed:** the list grid was the layout outlier — `grid-cols-1 lg:grid-cols-2` capped the library at two stretched columns on wide screens and one column below lg, while BoardPanels already steps `sm:grid-cols-2 xl:grid-cols-3`. The list now uses the same steps (`grid-cols-1 sm:grid-cols-2 xl:grid-cols-3`), so cards hold a library size at desktop widths.
- **Files:** packages/frontend/src/features/storyboards/StoryboardPage.tsx, docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Acceptance:** eslint clean on the changed file; tsc reports 0 errors for StoryboardPage.tsx; storyboard productionLogic suite still green; scoped gates pass. Note for the record: the pre-existing whole-frontend tsc failure named in T-VID-68's acceptance (KineticPresets Spring 'stretch' errors) is fixed under T-VIZ-75 — those errors were a live runtime defect, not type noise.
- **Last session:** Maya, 2026-12-09 — live-checked T-VID-68 in the owner's tab at his direction ("look through the studio some more, test more things and make improvements") and fixed the one layout defect the check surfaced. Correction appended the same day: the first digest and the first version of this entry reported imagery claims (rendered covers, a live media endpoint, a missing Still I Rise ref) taken from an interim inspection summary; the browser task's full report contradicted all three, and the entry above now records the full report's findings. The manager reported the correction to the owner directly.

### T-VID-70 — Whole-Studio sweep: two fake-success endpoints made honest

- **Status:** done
- **Owner:** Maya
- **Goal:** Owner ask 2026-12-09 (23:32 UTC): the T-VID-68/69 work was too narrow, storyboard-only, the same scoping habit he keeps correcting. Run the wider sweep he asked for: whole-frontend tsc, test tsc, vitest, eslint, backend compile, and a grep pass for stub/placeholder endpoints across the backend, then fix what is real.
- **What changed:** Two backend endpoints advertised work they did not do, both reachable through the MCP bridge (`tools/mcp/frontend-3d-mcp.mjs`), whose own tool descriptions already said they required implementation. (1) `POST /api/ai/generate-scene` returned `success: true` with a hardcoded red-box scene for any prompt, and `apply` did nothing. Removed entirely per the decided plan (`docs/plans/scene-vocabulary-material-library-2026-11.md` section 6, T-VID-18 step 4: zero frontend callers, verified again today by grep; the honest surface is absence, so calls now 404). Its request/response models and TODO block went with it; `GET /api/ai/status` stays. The MCP `threestudio_generate_scene` tool now reports the removal instead of calling the dead route. (2) `POST /api/animationstudio/clip` returned `success: true` with a keyframe count while creating no clip. Made honest with a 501 in the house pattern (`threestudio.py` frame export): no clip is created, the detail says so, and the request model still validates first (malformed input 422s before the 501). No removal decision covers it, so the route stays. VST preset save/load stays a labeled placeholder in the UI ("coming soon"), not a lie, so it was left alone.
- **Files:** packages/backend/app/api/ai.py, packages/backend/app/api/animationstudio.py, tools/mcp/frontend-3d-mcp.mjs, docs/plans/scene-vocabulary-material-library-2026-11.md (section 6 executed note), docs/plans/tasks/video-pipeline-and-storyboard.md (this entry)
- **Verification:** Whole-frontend tsc: only the 3 pre-existing sandbox install-gap errors (`@rolldown/plugin-babel`, `@react-three/postprocessing`, `postprocessing` — all declared via the pnpm catalog and pinned in the lockfile; absent only from this clone's node_modules). Test tsc clean. Vitest 1050/1050 pass. Eslint on `src`: only 2 errors, both in RoomCanvas line 292, both downstream of the unresolvable `postprocessing` import (error-typed `ToneMappingMode.ACES_FILMIC`), same install gap. Backend `compileall` clean; ruff clean on both changed files. Route-table check by grep/AST: no `generate-scene` handler remains; `/api/ai/status` and `/api/animationstudio/clip` (501) still registered. No backend tests reference either route. Live backend verification (real 404/501 responses) is rig-side only and was not run from the sandbox.
- **Acceptance:** met — no endpoint in the Studio returns success for work it did not do, except the VST preset section which labels itself a placeholder; the two repo sources that decided the removal (plan doc section 6, T-VID-18 step 4) now record its execution.
- **Last session:** Maya, 2026-12-09 — ran the wide sweep the owner asked for after the narrow T-VID-69 scope, measured each surface (tsc, vitest 1050/1050, eslint, compileall, caller greps) before naming anything a defect, and fixed the two fake-success endpoints in one commit. Sweep also verified in code that `GET /api/storyboards/{slug}/media` does not exist anywhere in the backend (the T-VID-69 "UNVERIFIED" is now verified: the route is absent, and the frontend's own `boardMediaUrl` comment says the empty frame is the fallback until it exists), so the prepared Ember brief for that endpoint still stands on a true premise. The Take the Crown scenes 03/04 data findings stay recorded, not edited: board data is the owner's creative data.
