---
tags:
  - index
  - knowledge-library
  - music-video
  - production
aliases:
  - Knowledge Library Index
  - Music Video Knowledge Base
  - Production Reference
cssclasses:
  - knowledge-index
date: 2026-09-30
---

# 📚 Knowledge Library Index

> [!info] Purpose
> Centralized knowledge hub for AI agents and creators to produce compelling music videos for YouTube.
> Built for the Native Media AI Studio — a full-stack AI music video creation suite.

> [!tip] For AI Agents
> This vault is machine-readable. All documents use plain markdown with YAML frontmatter.
> Link between documents using wiki-links for cross-referencing.

---

## 🗂️ Library Structure

### 🎬 Production Pipeline (Workflow & Creative)
- [[mixing-and-finishing-guide-rap-hip-hop-memphis-phonk-2026|Phonk Mastering Guide]] — Mixing and Finishing Guide: Rap, Hip-Hop, Memphis Phonk
- [[ai-music-video-production-stills-first-identity-animation-drift-and-the-short-take-recipe-2026|AI Music Video Production: Stills-First Identity, Animation Drift, and the Short-Take Recipe]] — AI Music Video Production: Stills-First Identity, Animation Drift, and the Short-Take Recipe
- [[beat-synced-transitions-studio-process-2026|Beat Transition Process]] — Beat-Synced Transitions — Studio Process
- [[cheap-character-animation-lanes-while-musetalk-is-down-2026|Cheap Character Animation Lanes While MuseTalk Is Down]] — Cheap Character Animation Lanes While MuseTalk Is Down

- [[music-video-production|🎵 Music Video Production Guide]] — Complete production workflow from audio upload to final export
- [[youtube-optimization|📺 YouTube Optimization]] — Platform-specific optimization for reach and engagement
- [[audio-reactive-production|🎧 Audio-Reactive Production]] — Audio → visual mapping, beat sync
- [[audio-reactive-visualization-2026-11|🔬 Audio-Reactive Visualization 2026-11]] — Research update: onset-detection constants, latency/clock discipline, Canvas2D perf budgets, band→parameter craft for T-VIZ-16–24 (NEW 2026-11-05)
- [[a1-a6-media-pipeline-tooling-2026|🧰 A1–A6 Media-Pipeline Tooling Map]] — Concrete tooling for the six adopted backlog items: music brain, cost meter, beat-quantized assembler, lyric/Canvas products, stem-reactive viz, model routing (NEW 2026-09-29)
- [[stem-system-evaluation-2026|🎛️ Stem System Evaluation 2026]] — Full audit of the per-stem pipeline: separation, API, frontend mixer, viz integration, bugs, and recommended fix sequence (NEW 2026-09-30)
- [[ai-music-mastering-stems-2026|🎚️ Mastering & Stem Splitting for AI Music 2026]] — LUFS/true-peak targets, the AI-defect chain (mud/fizz/side fog), Demucs quality knobs, and where stems do and don't help (NEW 2026-10-02)
- [[prompt-engineering|✍️ Prompt Engineering]] — Effective prompts + repair/versioning workflow
- [[character-animation-2026-summer-synthesis|🎭 Character Animation 2026 — Summer Synthesis]] — Story-first puppet, beatPhase sync, performance-driven
- [[silhouette-character-animation|🎭 Silhouette Character Animation]] — Character rigging & motion
- [[character-driven-visualization-research|🔬 Character-Driven Visualization]] — Character research
- [[browser-character-pipeline-research-2026|🦴 Browser Character Pipeline — Research Agenda]] — The 11 unresearched engineering categories between character design and a rendered browser character: sourcing, auto-rigging, the house skeleton, retargeting, beat-mapped blending, character textures/KTX2, skinned LOD, mixer runtime, pose-pass encoding (NEW 2026-11-06)
- [[browser-character-pipeline-verdicts-2026|✅ Browser Character Pipeline — Verdicts]] — The agenda answered: hybrid sourcing, HouseRig_v1 (49/61 bones), retarget + beat architecture, KTX2/single-material rules, runtime + disposal — distilled from an external research report and corrected against the studio's budgets (NEW 2026-11-06)
- [[media-anti-patterns-audit-2026|🚫 Media Anti-Patterns — Audit]] — Measured verdict: the library teaches generation capability and almost no slop-avoidance (17 of 49 media docs carry any avoid-language; the 3 ComfyUI workflows ship positive-only adjective stacks with no negatives); the canonical anti-patterns doc + pointers + surface fixes are T-VID-25 (NEW 2026-11-07)
- [[media-anti-patterns-2026|🚫 Media Anti-Patterns — The Canon]] — The single-source slop list for all media work: slop as specification failure, the six-point brief discipline, defect-vs-pattern negatives, and per-medium pattern tables (image, video/motion, 3D, music, lyrics) each with its replacement move, plus the five-question grading checklist (NEW 2026-11-07)
- [[tracker-pattern-craft-2026|🎼 Tracker Pattern Craft]] — What a proper tracker pattern looks like: the 64-row grid, fixed channel roles, the 2-bar motif with ending-only variation, fake echo, effect discipline, and the nine named beginner failures — the chiptune generator's craft reference, with a built-to-spec exemplar set (NEW 2026-11-07)
- [[pro-dungeon-measured-profile-2026|🎼 Pro Dungeon, Measured]] — A professional dungeon track (Kondo, LttP) read measure-by-measure from notation and reduced to numbers: 140 BPM and quiet, one pitch per bar in the top voice, pitch-change rate as the density metric that coverage is not, bass discipline and articulation-as-arrangement (NEW 2026-11-07)
- [[lyric-beat-visualization-2026|🎵 Lyric + Beat Visualization 2026]] — Code-driven, deterministic beat-synced lyric videos for HyperFrames/HTML compositions
- [[music-video-vision-prompts|👁️ Music Video Vision Prompts]] — Structured vision-model prompts for section-aware, sync-checked still analysis and QA
- [[remix-prompt-architecture-2026|🎯 Remix Prompt Architecture 2026-10]] — Remix prompt architecture, decomposed into clean dependency DAG of sibling modules (NEW 2026-10-30)
- [[video-intro-recipe-schema-2026-10|🎬 Video Intro Recipe Schema 2026-10]] — Deterministic, parameterized 3–7 s video intro specification; brand elements explicit, nothing hard-coded per render (NEW 2026-10-27)
- [[organizational-consistency-2026|🧭 Organizational Consistency]] — One source per organizational fact: the 2026-11-06 drift census, canonical task-block/index/frontmatter rules (R1–R6), the area↔category crosswalk, and the checker that enforces them (NEW 2026-11-06)

### 🛠️ Technical Implementation (Code & Systems)
- [[mcp-for-blender-official-docs-digest-tool-semantics-env-config-and-upgrade-notes-2026|mcp-for-blender docs]] — MCP for Blender official docs digest: tool semantics, env config, and upgrade notes
- [[blender-5-3-bpy-api-compatibility-cheatsheet-2026|Blender 5.3 bpy API compatibility cheatsheet]] — Blender 5.3 bpy API compatibility cheatsheet
- [[comfyui-git-config-permission-issues-and-skip-worktree-protection-2026-12|Git Config Permission Protection]] — ComfyUI Git Config Permission Issues and skip-worktree Protection 2026-12
- [[visualizer-eq-baseline-bands-smoothing-and-auto-preamp-headroom-2026|visualizer EQ]] — Visualizer EQ baseline: bands, smoothing, and auto-preamp headroom
- [[retrieval-service-2026|Hybrid Search Service]] — Retrieval Service
- [[local-voice-stack-2026|Pocket TTS and ZONOS]] — Local Voice Stack
- [[character-adaptation-lora-best-practices-november-2026|Character LoRA best practices]] — Character adaptation LoRA best practices (November 2026)
- [[model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026|Model inventory system]] — Model inventory system for GTX 1070 Ti 8GB Pascal (November 2026)
- [[latentsync-lip-sync-on-gtx-1070-ti-pascal-8gb-november-2026|LatentSync lip sync Pascal 8GB]] — LatentSync lip-sync on GTX 1070 Ti 8GB Pascal (November 2026)
- [[go-sidecar-expansion-opportunities-november-2026|Go sidecar expansion]] — Go executables inventory (go-studio consolidation) and ranked expansion opportunities (November 2026)
- [[ai-video-editing-scene-detection-december-2026|AI video editing scene detection]] — Scene-cut/silence detection + rough-cut best practices and the go-media scene_detect implementation (December 2026)
- [[music-video-platform-workflows-december-2026|Music video platform workflows]] — Platform delivery specs (LUFS/TP/resolution), YouTube chapters, and beat-snapped cut points (December 2026)
- [[bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026|Bonsai 2 model family]] — Bonsai 2 model family on GTX 1070 Ti 8GB Pascal (November 2026)
- [[kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026|KV cache management Pascal 8GB]] — KV cache management for GTX 1070 Ti Pascal 8GB (November 2026)
- [[fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026|FP32 model sizing Pascal 8GB]] — FP32 precision and model sizing for GTX 1070 Ti Pascal 8GB (November 2026)
- [[best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026|torch 2.14 Pascal 8GB best practices]] — Best-utilizing torch 2.14+cu126 on GTX 1070 Ti Pascal 8GB (November 2026)
- [[custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026|Custom CUDA waveform peaks]] — Custom CUDA GPU-accelerated waveform peaks for audio DSP (November 2026)
- [[gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026|GPU compute avenues Pascal 8GB]] — GPU compute avenues for GTX 1070 Ti Pascal 8GB scoped to current stack (November 2026)
- [[custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026|Custom CUDA Pascal 8GB]] — Custom CUDA work possible on GTX 1070 Ti Pascal 8GB (November 2026)
- [[comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026|ComfyUI dtype Pascal 8GB]] — ComfyUI dtype management on GTX 1070 Ti Pascal 8GB (November 2026)
- [[loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026|LoRAs for current models 8GB Pascal]] — LoRAs beneficial for current models on GTX 1070 Ti 8GB Pascal (November 2026)
- [[comfyui-ipadapter-plus-8gb-pascal-2026|IP-Adapter Plus 8GB Pascal]] — ComfyUI IP-Adapter Plus on GTX 1070 Ti 8GB Pascal: model/encoder pairing, VRAM management, weight settings (NEW 2026-12-16)
- [[comfyui-rife-frame-interpolation-8gb-pascal-2026|RIFE Frame Interpolation 8GB Pascal]] — ComfyUI RIFE frame interpolation on GTX 1070 Ti 8GB Pascal: model placement, FPS math, music-video sync (NEW 2026-12-16)
- [[comfyui-codeformer-face-restore-8gb-pascal-2026|CodeFormer Face Restore 8GB Pascal]] — ComfyUI CodeFormer face restoration on GTX 1070 Ti 8GB Pascal: model placement, fidelity settings, face detectors (NEW 2026-12-16)
- [[comfyui-animatediff-evolved-8gb-pascal-2026|AnimateDiff Evolved 8GB Pascal]] — ComfyUI AnimateDiff Evolved on GTX 1070 Ti 8GB Pascal: motion modules, Motion LoRA, keyframe scheduling (NEW 2026-12-16)
- [[vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026|VAE nodes 8GB Pascal]] — VAE nodes and low-VRAM decode strategies for ComfyUI on GTX 1070 Ti 8GB Pascal (November 2026)
- [[three-js-interior-room-quality-2026|Three.js Interior Room Quality 2026]] — Three.js Interior Room Quality 2026
- [[kilo-code-plugin-hooks-2026|kilo hooks]] — Kilo Code Plugin Hooks
- [[comfyui-update-hardening-2026|ComfyUI Update Hardening]]
- [[npm-security-audit-2026|🛡️ npm Security Audit 2026]] — Package security audit for GTX 1070 Ti / 8 GB / Pascal: supply-chain risks, dependency management best practices, and container-level hardening — ComfyUI Update Hardening
- [[stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026|character modeling best practices]] — Stylized Character Modeling + Blender MCP Workflow Best Practices (Nov 2026)
- [[prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026|FLUX schnell prompting]] — Prompting guide for local GGUF image models — FLUX.1-schnell and SD3.5 Turbo
- [[voice-synthesis-api-2026|Voice API]] — Voice Synthesis API
- [[runtime-models-2026|Runtime Models]] — Runtime Models
- [[tools-checkpoints-models-2026|Tools Checkpoints Models]] — Tools Checkpoints Models
- [[stable-diffusion-local-models-2026|Stable Diffusion Models]] — Stable Diffusion Local Models
- [[comfyui-sd3-5-turbo-gguf-on-8gb-vae-triple-text-encoders-and-what-actually-broke-2026|SD3.5 turbo ComfyUI]] — ComfyUI SD3.5 Turbo GGUF on 8GB: VAE, triple text encoders, and what actually broke
- [[anime-checkpoint-selection-for-8gb-vram-inpainting-2026|anime checkpoint, illustrious, animagine, noobai, pony diffusion, sdxl anime, civitai model]] — Anime checkpoint selection for 8GB VRAM inpainting
- [[mp4-encoding-for-maximum-player-compatibility-2026|h264 encoding, mp4 compatibility, faststart, player compatibility, ffmpeg encoding]] — MP4 encoding for maximum player compatibility
- [[blender-headless-vs-mcp-character-pipeline-operations-guide-2026|Blender Headless vs MCP: Character Pipeline Operations Guide]] — Blender Headless vs MCP: Character Pipeline Operations Guide
- [[ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026|AI-Generated Mesh Topology: Why Local gen3d Output Is Not Rigging-Ready]] — AI-Generated Mesh Topology: Why Local gen3d Output Is Not Rigging-Ready
- [[texture-generation-stage-for-ai-generated-3d-assets-2026|Texture generation stage for AI-generated 3D assets]] — Texture generation stage for AI-generated 3D assets
- [[stylized-3d-environment-design-for-browser-music-visualizers-2026|3D environment]] — Stylized 3D Environment Design for Browser Music Visualizers
- [[facial-expression-systems-for-stylized-real-time-characters-2026|facial animation]] — Facial Expression Systems for Stylized Real-Time Characters
- [[stylized-3d-character-design-for-audio-reactive-visualization-2026|3D character design]] — Stylized 3D Character Design for Audio-Reactive Visualization
- [[frontend-typed-api-layer-2026|Frontend Typed API Layer]] — Frontend Typed API Layer
- [[playwright-e2e-2026|Playwright]] — Playwright E2E 2026
- [[database-operations-2026|🗄️ Database Operations 2026]] — studio.db paths/PRAGMAs, gpu_telemetry growth+retention, admin maintenance API, VACUUM/mmap caveat (NEW 2026-11-06)
- [[flux-vae-fp16-nan-black-images-pascal-2026|FLUX VAE fp16 NaN → black images on Pascal]] — FLUX VAE fp16 NaN black-image root cause and fix on GTX 1070 Ti sm_61 (NEW 2026-11-29)
- [[flux-3-klein-local-vs-muse-image-division-of-labor-2026|FLUX 3 Klein vs Muse Image]] — FLUX 3 Image Klein local install (int8, verified 768px on 8GB), prompting/upsampler research, LoRA path, and Klein-vs-Muse division of labor (NEW 2026-12-03)
- [[flux-1-dev-and-flux-2-klein-4b-local-gguf-2026|FLUX.1 dev + FLUX.2 Klein 4B GGUF]] — specs, prompting, and ComfyUI graph notes for the two remaining local FLUX GGUFs; patch_003 TE-prefix fix status (NEW 2026-12-13)
- [[agent-code-authoring-quick-reference-2026|📝 Agent Code Authoring Quick Reference]] — Code-level patterns for agents writing backend/frontend code: API endpoints, services, layering rules, gates, KB articles, file conventions (NEW 2026-12-01)
- [[agent-troubleshooting-2026|🔧 Agent Troubleshooting]] — Common agent issues and quick fixes: Ollama, port conflicts, Python interpreter, Node version, PowerShell, pre-commit hooks, ComfyUI queue, VRAM/OOM (NEW 2026-12-01)

- [[technical-reference|⚙️ Technical Reference]] — System architecture, API reference, service management. Includes a quick-navigation table for jumping to specific sections.
- [[comfyui-workflows|🎨 ComfyUI Workflows]] — Custom workflows for image/video generation
- [[frontend-build-pipeline|🔧 Frontend Build Pipeline]] — Vite + React + TS build: incremental tsc, Vite 8 audit notes, strictPort, HMR overlays
- [[backend-debugging-guide|🐛 Backend Debugging Guide]] — Debugging patterns for FastAPI/queue/VRAM
- [[notification-system-improvements-2026|🔔 Notification System Improvements 2026]] — Priority-based SSE routing, toast collapse, cross-tab sync, replay, notification center
- [[python-environment-management|🐍 Python Environment Management]] — venv mechanics, decoupling graph, PyTorch×Pascal (sm_61) wheel matrix, env migration recipes
- [[remotion-guide|🎬 Remotion Video Compositing]] — Programmatic video with React
- [[remotion-agent-skills-2026|🎬 Remotion Agent Skills]] — Agent skills for Remotion video work (indexed 2026-11-06)
- [[higgsfield-comfyui-challenge-2026|🎥 Open Source Higgsfield Challenge]] — ComfyUI's $10K challenge and its 8 open-source recreations: gap-checked against this library, 6 missing techniques recorded (indexed 2026-11-06)
- [[3d-bones-ai-skin-pipeline-2026|🦴 3D Bones, AI Skin — Pipeline Gap Analysis]] — Two routes to footage (3D standing alone vs 3D bones driving AI skin), the frame-package contract, and the five gaps between the current studio and that pipeline, each feasibility-checked against the verified hardware baseline (NEW 2026-11-06)
- [[three-js-studio-scene-quality-2026|🔍 Three.js Studio Scene Quality — Findings]] — Why generated studio scenes look like a mess: the crown-preset exhibit, the 7-shape vocabulary and 5-scalar material ceiling, the dead /generate-scene stub, and the fix shape (NEW 2026-11-06)
- [[backend-gpu-compute-layer-2026|🖥️ Backend GPU Compute Layer — As-Built Map]] — No custom CUDA kernels (verified): the live torch.cuda touchpoints, the orphaned services/cuda module nobody imports (T-PLT-47), the sm_61 kernel ladder verdicts, and VRAM arbitration as the real GPU discipline (NEW 2026-11-07)
- [[npx-best-practices-2026|🔒 npx Best Practices 2026]] — Supply-chain-safe npx usage, pinning, and audit habits (indexed 2026-11-06)
- [[e2e-test-plan-2026|🧪 E2E Test Plan 2026]] — Full-pipeline Play smoke + backend integration + real-service E2E plan
- [[modern-css-2026|🎨 Modern CSS 2026]] — Tailwind v4 @theme/layers, OKLCH theming, gradient spaces, a11y media queries, verification checklist
- [[javascript-upgrade-research-2026|🔧 JavaScript Upgrade Research 2026]] — TypeScript 7 adoption, deprecated mp4-muxer replacement, React 19 features, Vite 8/Rolldown optimization, Tailwind v4 container queries, CI gaps, Prettier adoption
- [[hyperframes-results-improvement-2026|🎬 HyperFrames Results Improvement 2026]] — Audit findings & fix specs: real spectral bands, per-frame tween smear, render defaults, composition variety, vendored GSAP
- [[wangp-local-video-generation-2026|🎬 WanGP Local Video Generation 2026]] — Local text-to-video on 8GB VRAM: GTX 10xx support, headless CLI/API integration paths, LTX alpha mattes, eval order
- [[texture-pipeline-ktx2-authoring-and-ingest-2026|🧱 Texture Pipeline — KTX2 Authoring & Ingest]] — KTX2/Basis texture authoring, mip generation, and the ingest path into ComfyUI/three.js consumers (indexed 2026-11-08)

### 🎮 MCP & Platform Integrations
- [[comfyui-gguf-node-display-name-mappings-fix-2026-12|GGUF Display Name Fix]] — ComfyUI GGUF NODE_DISPLAY_NAME_MAPPINGS Fix 2026-12
- [[comfyui-custom-node-audit-2026-12|ComfyUI Custom Node Audit]] — ComfyUI Custom Node Audit 2026-12
- [[atomic-chat-integration-2026|Atomic Chat Adapter]] — Atomic Chat Integration
- [[go-tools-operator-summary-2026|Go Studio Operator Summary]] — Go Tools Operator Summary
- [[acp-agent-registry-2026|ACP Agent Registry 2026]] — ACP Agent Registry 2026
- [[torch-cuda-support-windows-2026|Torch CUDA Support Windows 2026]] — Torch CUDA Support Windows 2026

- [[mcp-contracts-2026|🤝 MCP Tool Contracts 2026]] — Canonical Unity/Ollama/Vision/HyperFrames tool schemas
- [[unity-integration-2026|🎮 Unity MCP Integration]] — Canonical Unity workflow, render-path, hardware-fit, and operations guide
- [[unity-audio-visualization-2026|🎮 Unity Audio Visualization 2026]] — Unity audio visualization reference (moved from docs/knowledge/)
- [[blender-mcp|🧊 Blender MCP]] — Blender MCP integration for 3D scene construction
- [[blender-detail-quality-2026|🎨 Blender Detail & Quality]] — Make MCP-rendered models look less "basic": AI mesh cleanup, PBR materials, 3-point lighting, EEVEE Next quality settings
- [[integration-ollama|🤖 Ollama Integration]] — Local LLM inference, tool calling, agent loop patterns
- [[hunyuan3d-setup|🧊 Hunyuan3D-2mini Setup (redirect)]] — ComfyUI 3D generation with Kijai wrapper → see [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026]]
- [[three-js-studio|🌐 Three.js Studio]] — Browser-based 3D scene builder with particles & reflections
- [[go-integration-2026|🔀 Go Integration 2026]] — Split-stack architecture: Go for dashboard/SSE, media workers, gateway; Python for AI/model layer
- [[go-benefits-deep-dive-2026|🔀 Go Benefits Deep Dive 2026]] — Measured memory/startup/concurrency wins, code patterns, deployment model, failure-mode comparison, future expansion candidates
- [[kilo-code-subagent-orchestration|🤖 Kilo Code Subagent Orchestration]] — Subagent architecture, provider errors, optimization strategies
- [[kilo-code-subagent-optimization|🚀 Kilo Code Subagent Optimization]] — Config implementations, concurrency limits, retry jitter, verification
- [[kilo-desktop-mcp-configuration-november-2026|⚙️ Kilo Desktop MCP Configuration]] — Consolidated Kilo config reference: config paths, kilo.jsonc fields, MCP clients/servers, Node version, PowerShell escaping (NEW 2026-11-30)
- [[ai-agent-navigation|🤖 AI Agent Navigation]] — Quick lookup table for agents

### 🎨 Creative & Visual (Design & Effects)
- [[artist-study-bbno-flow-and-production-craft-for-prompting-2026|bbno$ Prompt Craft]] — Artist Study: bbno$ Flow and Production Craft for Prompting
- [[artist-machinery-study-bassnectar-2026|Artist Machinery Study: Bassnectar]] — Artist Machinery Study: Bassnectar
- [[artist-machinery-study-klaypex-and-complextro-2026|Artist Machinery Study: Klaypex and Complextro]] — Artist Machinery Study: Klaypex and Complextro
- [[artist-machinery-study-celldweller-2026|Artist Machinery Study: Celldweller]] — Artist Machinery Study: Celldweller
- [[artist-machinery-study-nine-inch-nails-2026|Artist Machinery Study: Nine Inch Nails]] — Artist Machinery Study: Nine Inch Nails
- [[music-video-directing-mistakes-the-checklist-2026|Music Video Directing Mistakes — The Checklist 2026]] — Music Video Directing Mistakes — The Checklist 2026
- [[the-director-s-treatment-document-commissioning-reference-breakdowns-2026|The Director's Treatment — Document, Commissioning, Reference Breakdowns 2026]] — The Director's Treatment — Document, Commissioning, Reference Breakdowns 2026
- [[genre-grammars-for-music-videos-conventions-and-sanctioned-breaks-2026|Genre Grammars for Music Videos — Conventions and Sanctioned Breaks 2026]] — Genre Grammars for Music Videos — Conventions and Sanctioned Breaks 2026
- [[performance-direction-for-music-videos-coverage-address-energy-sync-2026|Performance Direction for Music Videos — Coverage, Address, Energy, Sync 2026]] — Performance Direction for Music Videos — Coverage, Address, Energy, Sync 2026
- [[color-scripting-for-music-videos-palette-as-an-arc-2026|Color Scripting for Music Videos — Palette as an Arc 2026]] — Color Scripting for Music Videos — Palette as an Arc 2026
- [[lyric-interpretation-illustration-amplification-counterpoint-2026|Lyric Interpretation — Illustration, Amplification, Counterpoint 2026]] — Lyric Interpretation — Illustration, Amplification, Counterpoint 2026
- [[narrative-construction-for-music-videos-the-song-is-the-beat-sheet-2026|Narrative Construction for Music Videos — The Song Is the Beat Sheet 2026]] — Narrative Construction for Music Videos — The Song Is the Beat Sheet 2026
- [[full-song-pacing-architecture-shot-length-curves-and-development-2026|Full-Song Pacing Architecture — Shot-Length Curves and Development 2026]] — Full-Song Pacing Architecture — Shot-Length Curves and Development 2026
- [[chorus-payoff-design-withholding-release-escalation-2026|Chorus Payoff Design — Withholding, Release, Escalation 2026]] — Chorus Payoff Design — Withholding, Release, Escalation 2026
- [[artist-machinery-study-method-and-the-gunship-worked-example-2026|Artist Machinery Study: Method and the GUNSHIP Worked Example]] — Artist Machinery Study: Method and the GUNSHIP Worked Example
- [[plate-criteria-pre-flight-and-grading-standard-2026|Plate Criteria: Pre-Flight and Grading Standard]] — Plate Criteria: Pre-Flight and Grading Standard
- [[brand-palette-kit-2026|Brand Palette Kit]] — Brand Palette Kit
- [[consistent-character-sheets-design-and-use-2026|Consistent Character Sheets: Design and Use]] — Consistent Character Sheets: Design and Use
- [[genre-writing-craft-phonk-synthwave-dubstep-trance-blues-and-rnb-soul-2026|Genre Writing Craft 2026]] — Genre Writing Craft — Phonk, Synthwave, Dubstep, Trance, Blues and RnB/Soul 2026
- [[songwriting-for-ai-engines-translating-craft-into-engine-vocabularies-2026|Songwriting for AI Engines 2026]] — Songwriting for AI Engines — Translating Craft into Engine Vocabularies 2026
- [[songwriting-craft-structure-hook-lyric-melody-energy-2026|Songwriting Craft 2026]] — Songwriting Craft — Structure, Hook, Lyric, Melody, Energy 2026
- [[transition-taxonomy-for-music-videos-2026|Transition Taxonomy]] — Transition Taxonomy for Music Videos

- [[visualization-effects|✨ Visualization Effects]] — WebGPU/TSL, particles, shaders, post-processing, volumetrics
- [[3d-visualization-best-practices-2026|🎛️ 3D Visualization Best Practices 2026]] — Full audit of all 13 viz styles + 7 studio templates, R3F/WebGPU/perf/a11y rules
- [[2d-visualization-2026|🎨 2D Visualization 2026]] — Canvas2D/PixiJS/p5.js/Waviz 2026 open source 2D stacks
- [[webgl-webgpu-audio-viz-2026|🎵 WebGL/WebGPU Audio Viz 2026]] — ⚠️ Consolidated 2026-10-06 → see [[visualization-effects]] §11
- [[hyperframes-audio-reactive-2026|🎬 HyperFrames Audio-Reactive Visualizations 2026]] — Pre-extracted audio data, per-frame GSAP sampling, Three.js/WebGPU scenes, lyric/beat/section sync, genre-aware presets, integration with studio backend
- [[3d-rendering|🧊 3D Rendering]] — GPU rendering, Blender EEVEE Next / Cycles CUDA, optimization
- [[3d-object-design-2026|🧊 3D Object Design 2026]] — Procedural abstract 3D objects for visualizers: chrome blobs, materials, beat-synced morphing
- [[advanced-visualization-techniques-2026|✨ Advanced Visualization Techniques 2026]] — ⚠️ Consolidated 2026-10-06 → see [[visualization-effects]] §11
- [[canvas2d-bar-visualization-research|📊 Canvas2D Bar Visualization Research]] — Modern bar-mode improvements: smoothing, glow, reflections, HiDPI rendering
- [[color-strategy-2026|🎨 Color Strategy 2026]] — APCA vs WCAG dark-mode contrast, measured token audit, tier rules
- [[visual-style-system-2026|🎭 Visual Style System — House Looks]] — Nine named looks spec'd as shared style records across scene gen, visualizer, HyperFrames and the AI skin: the original six (Studio Console, Arcade Velocity, Vice Sunset, Analog Print, Monochrome Signal, Night Broadcast) plus three created from the 14-track comparison (Dial-Up, Future Gloss, Drift); §6 maps every real track to its look; registry as T-VID-24 (NEW 2026-11-07)
- [[visual-storytelling-grammar-2026|🎬 Visual Storytelling Grammar]] — The grammar the shot lists never had: the four modes and choosing per track, the motivated cut (four legal motivations, on-beat vs off-beat semantics), measured section grammar (the delta rule, stillness budget), coverage/motif/retention rules, per-look cut grammars for all nine looks, and worked paper boards (Human in the Loop, The Last Original) beside the V5 reference; storyboard source for T-VID-02 Step 5, registered as T-VID-27 (NEW 2026-11-07)
- [[design-auditing-2026|🔍 Design Auditing 2026]] — Contrast+axe+VLM audit layers, runbook for `contrast_audit.py`
- [[dark-ui-color-system-2026|🌙 Dark UI Color System 2026]] — OKLCH dark-mode tokens, contrast, accessibility
- [[design-philosophy-2026|💭 Design Philosophy 2026]] — UX principles and design-system philosophy
- [[shader-color-science-2026|🎨 Shader Color Science 2026]] — GLSL color science: OKLCH, tonemapping, dithering for audio-reactive shaders
- [[unity-audio-reactive-shader-research-2026|🎮 Unity Audio-Reactive Shader Research 2026]] — AudioLink patterns, FFT-band textures, GPU-driven beat-reactive HLSL for URP
- [[video-to-glsl-shader-recreation-2026|🎞️ Video-to-GLSL Shader Recreation 2026]] — shader-skills verified GLSL library (186 functions) + the Video 2 GLSL recreation workflow, mapped to the FX shader lane; local-VLM critique routing with Gemma 4 E2B (NEW 2026-10-21)
- [[storyboard-enrichment-from-track-practice-2026|🎬 Storyboard Enrichment from Track Practice 2026]] — growing the storyboard generator from theme-driven to track-driven: measured beat grids, sung-truth lyric diffs, character lock, panel lifecycle, and the track-lyrics library inventoried as storyboard source data (NEW 2026-10-22)
- [[acestep-agent-drive-2026|🎵 ACE-Step Agent Drive 2026]] — driving the local ACE-Step 1.5 service from an agent: the two API surfaces (backend /api/music-gen, service :8201), the Tier 3/Pascal contract, the agent-as-planner loop, sample calls, and the A1–A4 open checks (NEW 2026-10-22)
- [[visualization-vision-prompts|👁️ Visualization Vision Prompts]] — Vision-model prompts for visualization analysis and VFX review
- [[3d-viz-code-harnesses-2026|🔧 3D Viz Code Harnesses 2026]] — Agent code harnesses for 3D and visualization work (indexed 2026-11-06)
- [[visualizer-ux-audit-2026-10|🔍 Visualizer UX Audit 2026-10]] — Screenshot-driven friction audit of /visualizer, /audio-analysis, /three-js-studio; two live bugs (stem separation down, shader analysis 404s) (NEW 2026-10-02)
- [[audio-reactive-best-practices-2026|🎵 Audio-Reactive Best Practices 2026]] — 2026 research: signal stack, mel/gamma perception, <30 ms latency, per-band envelopes, genre routing — with verified gap analysis (NEW 2026-10-02)
- [[three-js-render-motion-2026|🎥 Three.js Render + Motion 2026]] — Deterministic frame-accurate export (mediabunny, clock-hijack), headless Playwright 4K pipeline, motion-craft easing/choreography anchors, transparent-video codecs (NEW 2026-10-06)
- [[scene-layering-and-render-pass-decomposition-2026|🧱 Scene Layering & Render-Pass Decomposition]] — Decomposing generated scenes into layered passes for compositing, ordering, and per-layer control (indexed 2026-11-08)

### ⚙️ Performance & Hardware (Optimization)
- [[running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026|Gen models on 8GB Pascal]] — Running video, image and 3D gen models on GTX 1070 Ti 8GB Pascal (November 2026)
- [[performance-optimization-guide-november-2026|React Vite 8 performance]] — Performance Optimization Guide November 2026
- [[comfyui-pascal-gpu-performance-guide-november-2026|Pascal ComfyUI]] — ComfyUI Pascal GPU Performance Guide (November 2026)

- [[pascal-gpu-optimization-2026|🐴 Pascal GPU Optimization 2026]] — GTX 1070 Ti / sm_61 constraints: torch version, SDPA backends, torch.compile limits, VRAM optimization stack for ACE-Step Tier 3
- [[gtx-1070-ti-pascal-hardware-reference-2026|🖥️ GTX 1070 Ti Pascal Hardware Reference]] — Master hardware reference: specs, precision, VRAM budget, torch pinning, driver ceiling, diagnostic commands (NEW 2026-12-27)
- [[pascal-3d-budget-discipline-2026|🎮 Pascal 3D Budget Discipline 2026]] — Real-time render budgets for the 1070 Ti: draw calls, per-role triangle/texture caps, LOD + impostors, baked lighting, CPU-side frame rules — the render-side companion to Pascal GPU Optimization (NEW 2026-11-06)
- [[ryzen-5500-cpu-playbook-2026|🧮 Ryzen 5 5500 CPU Playbook 2026]] — Thread budgets and concurrency lanes for the 6C/12T Zen 3: Demucs/faster-whisper/llama.cpp caps, Blender decimate parallelism, NVENC-vs-x264 encode rule, PCIe 3.0 platform facts (NEW 2026-11-06)
- [[hardware-verified-models|🖥️ Hardware-Verified Models]] — 8GB VRAM model matrix
- [[music-gen-hardware-fit-2026|🎵 Music Gen Hardware Fit 2026]] — ACE-Step 1.5 on GTX 1070 Ti; install paths, VRAM budgets
- [[hardware-benchmark-harness|🖥️ Hardware Benchmark Harness]] — Workstation hardware profile + bounded Ollama/ComfyUI benchmark runner with SQLite history
- [[cuda-pytorch-directx-upgrades-2026|🚀 CUDA/PyTorch/DirectX Upgrades 2026]] — CUDA 12.6 toolkit features, torchaudio CUDA migration, TorchAO INT8 quantization, WebGPU compute shaders (Three.js TSL), DirectX 12 Ultimate applicability (Pascal limits) — upgrade recommendations for the current stack
- [[unsloth-triton-windows-fixes-2026|🐛 Unsloth Triton Windows Fixes 2026]] — Triton-on-Windows MSVC bug, workarounds, cross-entropy replacement (Unsloth 2026.8.6)
- [[stack-extensions-2026|🔧 Stack Extensions 2026]] — Optional languages (CUDA C++, Rust/PyO3, WGSL, **Go**) + high-value Python tools for audio/video/3D (core-flux, madmom-infer, sonara, MovieLite, essentia, audiofeat, videopython, BeatSync Engine, gsplat) — benchmark-first adoption

### 🤖 AI & ML (Models & Training)
- [[uncensored-anime-image-models-on-this-rig-2026|Uncensored Anime Models]] — Uncensored Anime Image Models on This Rig
- [[prompt-dialects-follow-training-data-2026|Prompt Dialect Theory]] — Prompt Dialects Follow Training Data
- [[real-time-duplex-voice-open-source-landscape-and-local-cascade-plan-2026|Real-time duplex voice: open-source landscape and local cascade plan (2026)]] — Real-time duplex voice: open-source landscape and local cascade plan (2026)
- [[agent-skill-authoring-and-maintenance-lessons-2026|Agent Skills Best Practices]] — Agent Skill Authoring and Maintenance Lessons 2026
- [[danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026|Danbooru Tags]] — Danbooru: The Tag Vocabulary Behind Anime Diffusion Models
- [[animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026|Animagine XL Tag Guide]] — Animagine XL 4.0 Tag Reference: Order, Rating, Score and Temporal Tags
- [[illustrious-xl-v2-0-prompting-guide-2026|Illustrious XL Prompting]] — Illustrious XL v2.0 Prompting Guide: Hybrid Tag+NLP Dialect, CFG Sweet Spot, Negative Prompts
- [[pony-diffusion-v6-xl-prompting-guide-2026|Pony Diffusion V6 XL Prompting]] — Pony Diffusion V6 XL Prompting Guide: Danbooru Tags, CLIP Skip 2, score_ Quality Prefix, Rating Tags
- [[defect-analysis-for-ai-generated-images-multi-pass-vision-qa-2026|AI Image Defect Analysis]] — Defect Analysis for AI-Generated Images: Multi-Pass Vision QA
- [[owner-judgment-pack-for-small-models-2026|Owner Judgment Pack for Small Models]] — Owner Judgment Pack for Small Models
- [[musetalk-quality-and-stylized-lip-sync-options-2026|MuseTalk lip sync quality]] — MuseTalk Quality and Stylized Lip-Sync Options 2026

- [[ollama-utilization-2026|🧠 Ollama Model Utilization 2026]] — Installed model inventory, task → model routing, VRAM-aware scheduling, integration points, gaps, and expansion for the 8GB workstation
- [[nemotron-3-5-bolt-e4b-2026|🤖 Nemotron 3.5 Bolt E4B 4GB]] — Local agent model reference: strengths (multi-turn tool use, instruction following, structured output, brevity, conversational mode), measured latency vs Ollama models, routing guidance for cloud models (NEW 2026-11-01)
- [[local-model-operating-brief-2026|📋 Local Model Operating Brief]] — The six-part system-prompt method for small local models (role, grounding, output contract, stopping rule, sampling discipline, verification), with the 2026-11-06 before/after evidence on Bolt E4B (NEW 2026-11-06)
- [[nemotron-3-5-super-vl-prompting-2026|👁️ Nemotron 3.5 Super VL Prompting]] - Prompting reference for Nemotron 3.5 Super VL via the Kilo route (indexed 2026-11-06)
- [[custom-agent-design|🤖 Custom Agent Design]] - Native Media AI Studio agent architecture and design notes (indexed 2026-11-06)
- [[programmatic-tool-calling-2026|🛠️ Programmatic Tool Calling 2026]] - PTC patterns taken from Factory Droid 1.0 (indexed 2026-11-06)
- [[agent-chat-architecture-2026|💬 Agent Chat Architecture 2026]] — End-to-end agent chat: skill discovery, tool-def conversion, SSE tool-execution loop, reliability heuristics (NEW 2026-11-06)
- [[vision-model-reliability-2026|🖼️ Vision Model Reliability 2026]] — qwen3-vl degenerate reasoning loop (Ollama #17978), measured evidence, the gemma4 primary routing fix, and the 2026-10-10 model pruning (NEW 2026-10-10)
- [[ollama-prompting-2026|🤖 Ollama Prompting 2026]] — Vision grounding/uncertainty, structured-output schemas, code-gen contracts, VRAM latency policy
- [[ollama-thinking-structured-outputs|🧠 Ollama Thinking & Structured Outputs]] — `think` + `format:json`, plus the client-side validation pattern (merged 2026-12-01)
- [[minicpm-v-best-practices|🔍 MiniCPM-V 2.6 Best Practices]] — `minicpm-v:8b` local vision guide (model pruned 2026-10-22; kept for reference): 1.8MP any-aspect OCR, multi-image/video, RLAIF-V trustworthy, 640-token efficiency on GTX 1070 Ti
- [[gemma4-comfyui-mcp-2026|🤖 Gemma 4 ComfyUI MCP 2026]] — QLoRA-tuned Gemma 4 for ComfyUI MCP tool-use on 8GB VRAM
- [[finetuning-best-practices-2026|🎓 Fine-Tuning Best Practices 2026]] — LoRA/QLoRA method selection, Unsloth vs Axolotl, VRAM budgets for consumer GPUs
- [[character-lora-training-on-8gb-pascal-2026|🎭 Character LoRA Training 8GB Pascal]] — kohya sd-scripts SDXL character-LoRA runbook for the 1070 Ti: verified low-VRAM flags, dataset spec, ~2.5–4.5 h runtime, and the silent 69–203× slowdown trap (NEW 2026-12-03)
- [[small-llm-landscape-2026|🧠 Small LLM Landscape 2026]] — Mid-2026 small models (Gemma 4 family et al.) suitable for LoRA/QLoRA fine-tuning on ≤8GB VRAM
- [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026|🧊 3D Generation on GTX 1070 Ti / 8 GB Pascal]] — Complete local 3D generation landscape: image-to-3D (TripoSR, Hunyuan3D-2mini/2/2mv, Stable Fast 3D, MoGe), text-to-3D (Hunyuan3D-2mini/2.1 local; Hunyuan3D-3.x cloud API only), TRELLIS-text, Point-E, Shap-E, GSGEN, Super-3D-Pro, MyMeshy), ComfyUI integration, VRAM budgets, texture strategies, PyTorch 2.14 optimizations, troubleshooting. Consolidated from 3d-generation-options-2026, text-to-3d-options-2026, 3d-generation-2026-updates, and hunyuan3d-setup (NEW 2026-11-29)
- [[3d-generation-options-2026|🧊 3D Generation Options 2026 (redirect)]] — Redirects to [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026]]
- [[text-to-3d-options-2026|💬 Text-to-3D Options 2026 (redirect)]] — Redirects to [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026]]
- [[3d-generation-2026-updates|🧊 3D Generation 2026 Updates (redirect)]] — Redirects to [[3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026]]
- [[video-generation-vram-2026|🎬 Video Generation VRAM 2026]] — 8GB GPU video generation with quantization breakthroughs
- [[synced-technical-scan-sample-2026-10|🛰️ Synced Technical Scan Sample 2026-10]] — first 机器之心 (Synced) engineering scan: agent resource hijacking + the ResGate deterministic-authorization pattern (verdict: adopt), SpanUQ span-level uncertainty quantification (verdict: test), the week's lane-filtered yield, and the free-surface access report (NEW 2026-10-22)
- [[agent-llm-loop-spec-2026-10|🤖 Agent LLM Loop Spec 2026-10]] — LLM-driven decision loop on top of the deterministic NMA agent pipeline; tool-calling over NMAApiClient (NEW 2026-10-27)
- [[skill-eval-harness-spec-2026-11|🧪 Skill Eval Harness Spec 2026-11]] — trigger-precision and description-quality evals for the project skillset: query bank, lint + simulated-route runner modes, thresholds, build order (NEW 2026-11-19)

### 📊 Research & Reference (Industry & Analysis)
- [[lyria-on-flow-gemini-tuning-and-workbench-design-rules-2026|Lyria Flow prompting]] — Lyria on Flow — Gemini tuning and workbench design rules
- [[minimax-music-3-platform-2026|MiniMax Music 3.0]] — MiniMax Music 3 Platform
- [[suno-dubstep-prompting-research-2026|Suno Dubstep Prompting Research]] — Suno Dubstep Prompting Research
- [[suno-dubstep-test-fire-packages-2026|Suno Dubstep Test-Fire Packages]] — Suno Dubstep Test-Fire Packages

- [[ai-video-trends-2026|📈 AI Video Trends 2026]] — 5 industry shifts, model landscape, pipeline upgrades
- [[youtube-algorithm-2026-updates|📺 YouTube Algorithm 2026 Updates]] — Viewer satisfaction shift, new view counting rules, format-aware discovery
- [[music-viz-trends-2026|📈 Music Visualizer Trends 2026]] — 2025–2026 aesthetic shifts: liquid glass, aurora, organic layered visuals
- [[ai-music-video-platforms-2026|🏟️ AI Music-Video Platforms 2026]] — Competitive landscape: music-first agents, clip generators, cost/min table, gaps a local studio can exploit, 6 adopted backlog items
- [[creative-onboarding-patterns-2026|🎬 Creative Onboarding Patterns 2026]] — CapCut/Resolve/Runway first-run teardowns, 7-pattern catalog, recommendations behind the 5-minute path (O1)
- [[knowledge-retrieval-evaluation-2026|🔎 Knowledge Retrieval Evaluation 2026]] — Measured: hybrid BM25+nomic RRF beats either alone (doc@5 90%); parent-child and whole-document return are not worth it; the context cliff is the real limit
- [[local-rag-redesign-2026|🔧 Local-First RAG Redesign 2026]] — Standalone sqlite-vec + Ollama RAG replacing backend /api/retrieval; hybrid BM25+vector, incremental indexing, MCP server (NEW 2026-11-06)
- [[ascii-art-trends-2026|🎨 ASCII Art Trends & Techniques 2026]] — Shape-aware rendering, Braille/Unicode, chafa/PyFiglet/Rich, AI generation, tooling (NEW 2026-11-06)
- [[app-research-gaps-2026|🔍 App Research Gaps 2026]] — 15 research areas: video models, audio analysis, music gen, frontend, Go sidecars, testing, deployment, a11y, Pascal perf, lyrics, HyperFrames, WebGPU, agents, data, knowledge maintenance
- [[feature-utilization-audit-2026|🎯 Feature Utilization & Gap Analysis 2026]] — False-confidence dead code, orphaned capabilities, data-flow breaks, and true missing features
- [[ollama-benchmarks|🏁 Ollama Three.js Scene Benchmark]] — Model benchmarking for scene generation
- [[coding-benchmarks|🧪 Coding Model Benchmark]] — Python code, test generation, tool use, edge-case benchmarks for AI test harness selection
- [[track-similarity-measurement-2026|🔎 Track Similarity Measurement 2026]] — measured on our own stems: librosa BPM is grid-quantised and octave-aliased, chroma fails a white-noise control; resolved via essentia in WSL as a 3-estimator gate
- [[mashup-arrangement-theory-2026|🎼 Mashup Arrangement Theory 2026]] — arrangement theory that survives without key detection: stretch ratios, phrase alignment, frequency slotting, explicit shift ladder
- [[video-model-test-protocol-2026|🧪 Video Model Test Protocol 2026]] — LTX/Mochi sweep protocol for 8GB VRAM video generation
- [[visualizer-state-analysis-2026|🔍 Visualizer State Analysis 2026]] — Gemma 4 vision feedback on visualizer state, improvement report
- [[../ux/audit-report|🔍 UX Audit Report]] — User experience findings and recommendations
- [[social-platform-video-research-2026|🔍 Social-Platform Video Research 2026]] — LinkedIn/Substack/Medium findings: reference-video breakdown, transparent overlays, music-first directing methodology
- [[x-platform-video-research-2026|🔍 X-Platform Video Research 2026]] — HyperFrames Studio eval (Oct 5 launch), style-learning loop, scripted pipeline template, QC-as-code
- [[tempo-estimation-octave-errors-2026|⏱️ Tempo Estimation Octave Errors 2026]] — Measured octave errors on real tracks; madmom vs librosa comparison; recommended tempo-candidate rescoring pass (NEW 2026-10-21)
- [[lyria-3.5-brief-library-README|🎵 Lyria 3.5 Brief Library]] - Research briefs on Lyria 3.5 music generation (indexed 2026-11-06)
- [[suno-v6-style-tags-README|🎼 Suno v6 Style-Tag Library]] - Suno v6 style-tag reference for music prompts (indexed 2026-11-06)
- [[happyshrimp-platform-2026|🦐 HappyShrimp Platform]] — Alibaba's one-prompt song model: prose brief recipe (Situation+Genre+Voice+Instruments+Tempo+Arc), Custom Lyrics mode, owner field data (40 credits/generation, ~4 songs/day, tempo-drag mitigation), and the unverified 1.1 label (NEW 2026-11-07)
- [[cobus-harness-engineering-2026|🧰 Harness Engineering (Cobus Greyling)]] — Six distilled Substack posts with studio verdicts: model/harness/agent vocabulary, overclaiming + claim-ledger verification (strongest transfer), protect-the-monitors, PayPal gateway governance (principles only), data layering, harness-aware distillation (NEW 2026-11-07)
- [[external-book-sources-2026|📚 External Book Sources]] — Which free-EPUB sources actually apply to agent work here: the public-repo license rule, per-title license verdicts (Think DSP, DSP Guide, D2L, Goodfellow), the distill-don't-dump pattern, and the pandoc extraction recipe (NEW 2026-11-06)
- [[sheet-music-reference-rotation-2026|🎼 Sheet-Music Reference Rotation]] — The curated rotation for professional-arrangement study (MuseScore viewing, NinSheetMusic, Ichigo's, VGMusic, Hooktheory TheoryTab, IMSLP), the two-source agreement rule for measured baselines, and the private-study protocol (NEW 2026-11-07)
- [[animatediff-evolved-2026|🎬 AnimateDiff Evolved 2026]] — ComfyUI-AnimateDiff-Evolved (Kosinkadink) reference: node contract, motion-module workflow, and Pascal/8 GB VRAM fit notes (NEW 2026-11-06)

---

## 🏷️ Tags Index

### Hierarchical Tags

|| Tag Category | Description | Documents |
||--------------|-------------|-----------|
|| `#production/*` | Production workflow & creative guides | 27 documents |
|| `#technical/*` | System implementation & code | 78 documents |
|| `#platform/*` | Platform-specific integrations | 18 documents |
|| `#creative/*` | Design, effects & visualization | 46 documents |
|| `#performance/*` | Hardware & optimization | 12 documents |
|| `#ai/*` | AI models, training & ML | 35 documents |
|| `#research/*` | Industry trends & analysis | 29 documents |

### Cross-Cutting Tags

|| Tag | Description | Documents |
||-----|-------------|-----------|
|| `#platform-youtube` | YouTube-specific content | 4 documents |
|| `#platform-unity` | Unity-specific integration | 3 documents |
|| `#platform-blender` | Blender-specific | 4 documents |
|| `#platform-comfyui` | ComfyUI-specific | 34 documents |
|| `#platform-remotion` | Remotion video compositing | 3 documents |
|| `#hardware-8gb` | 8GB VRAM constraints | 38 documents |
|| `#hardware-pascal` | Pascal architecture specifics | 28 documents |
|| `#mcp` | Model Context Protocol | 1 document |
|| `#ascii-art` | ASCII art generation, rendering & tools | 1 document |
|| `#testing` | Testing & QA | 6 documents |
|| `#design` | Design systems & UX | 8 documents |
|| `#audio` | Audio analysis & processing | 31 documents |
|| `#visualization` | Visualization techniques | 19 documents |
|| `#3d` | 3D generation & rendering | 22 documents |
|| `#webgpu` | WebGPU/TSL/compute shaders | 3 documents |

---

## 🔗 Quick Links

### By Role

- **🎬 Director** → [[music-video-production]] → [[youtube-optimization]]
- **💻 Developer** → [[technical-reference]] → [[comfyui-workflows]] → [[blender-mcp]]
- **🎨 Artist** → [[prompt-engineering]] → [[3d-rendering]] → [[music-video-production]]
- **🤖 AI Agent** → [[kilo-code-subagent-orchestration]] → [[technical-reference]] → [[prompt-engineering]]

### By Pipeline Phase

```mermaid
graph LR
    A[Upload Audio] --> B[Analyze Beats]
    B --> C[Configure Generation]
    C --> D[Generate per Section]
    D --> E[Review & Export]
    E --> F[Upload to YouTube]
```

---

## 📝 How to Use This Vault

### Library Constitution

- [[_schema]] — frontmatter schema, page types (`concept`/`entity`/`source`/
  `comparison`/`synthesis`/`tracker`/`index`), typed wiki-link relations, and
  health rules. Read this before adding new documents.
- [[log]] — append-only operations log; every structural change is recorded
  here with an ISO 8601 date heading.
- [[tagging-guide|Tagging Guide]] — hierarchical tag taxonomy and selection
  rules for the knowledge library.
- [[knowledge-tracker|Tag Migration Progress]] — migration tracker and
  per-category completion status for the tagging system.

### For Creators

1. Start with [[music-video-production]] to understand the full workflow
2. Use [[prompt-engineering]] to craft better prompts
3. Reference [[youtube-optimization]] before publishing

### For AI Agents

1. Read [[technical-reference]] for system capabilities — use the quick-navigation table to jump to specific sections (architecture, API, SSE, service management, data models, GPU, debugging)
2. Read [[agent-code-authoring-quick-reference-2026]] before writing any code — backend API patterns, service layering, gate commands, file conventions
3. Read [[agent-troubleshooting-2026]] when something breaks — Ollama, ports, Python interpreter, Node version, PowerShell, pre-commit hooks, VRAM
4. Follow the workflow in [[music-video-production]]
5. Use [[comfyui-workflows]], [[blender-mcp]], and [[unity-integration-2026]] for technical operations
6. Return here to update knowledge as new techniques are discovered

### Adding New Knowledge

1. Create a new `.md` file in this vault
2. Add YAML frontmatter with `tags`, `aliases`, and `date`
3. Use `[[wiki-links]]` to connect to related documents
4. Update this index with the new entry under the appropriate category

---

## 🔄 Maintenance

> [!warning] Keep Updated
> This knowledge library should be updated when:
>
> - New features are added to the pipeline
> - UX improvements are implemented
> - New models or tools are integrated
> - YouTube platform requirements change
> - New research on AI music video production emerges

---

## 📊 Vault Statistics

|| Metric | Count |
|| --------------- | ----------------------------------------------------------------------------- |
|| Total Documents | 193 (markdown articles) + 16 (JSON data files, incl. 4 under `benchmarks/`) = 209 total |
|| Total Tags | 70 |
|| Total Links | 115+ |
|| Last Updated | 2026-12-01 (counts reconciled against the tree) |
|| Latest Add | 2026-12-01 (agent-code-authoring-quick-reference-2026, agent-troubleshooting-2026) |

---

_Last updated: 2026-11-05 (documentation statistics updated)_
