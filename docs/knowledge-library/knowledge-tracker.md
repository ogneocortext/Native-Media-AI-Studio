---
tags:
  - technical
  - knowledge-library
  - documentation
  - migration
aliases:
  - Tag Migration Progress
  - Categorization Migration
cssclasses:
  - documentation-status
date: 2026-09-30
type: tracker
---

# 📋 Tag Migration Progress (2026-09-29)

> [!info] Status
> Migration to the hierarchical tagging system is **complete**. Every document in the library has a primary category tag; this document records the final state.

---

## Migration Summary

**Documents in library:** 124 content docs (`docs/knowledge-library/*.md`, excluding `index.md`, `README.md`, and the six other meta files per R4 of `organizational-consistency-2026.md`; count corrected 2026-12-27)
**Migrated:** all tagged (100%)
**Remaining:** 0

This tracker also lists `../ux/audit-report.md`, which is tagged but lives
outside the library, so it appears in a section but is not one of the 118.

Every document carries exactly one primary category as its **first** tag. The
per-section counts below are derived from the documents' actual frontmatter, not
maintained by hand; `tools/validation/validate-knowledge-tags.py` enforces this.

---

## ✅ Completed Migrations

### 🎬 Production Pipeline (27/27 completed) ✅
- ✅ `mixing-and-finishing-guide-rap-hip-hop-memphis-phonk-2026.md`  → `#production`
- ✅ `ai-music-video-production-stills-first-identity-animation-drift-and-the-short-take-recipe-2026.md`  → `#production`
- ✅ `beat-synced-transitions-studio-process-2026.md`  → `#production`
- ✅ `cheap-character-animation-lanes-while-musetalk-is-down-2026.md`  → `#production`

- ✅ `music-video-production.md`  → `#production`, `#platform-youtube`, `#audio`
- ✅ `youtube-optimization.md`  → `#production`, `#platform-youtube`
- ✅ `audio-reactive-production.md`  → `#production`, `#audio`, `#visualization`
- ✅ `prompt-engineering.md`  → `#production`, `#ai`
- ✅ `remix-prompt-architecture-2026.md`  → `#production`, `#prompt-engineering`, `#architecture`, `#2026`
- ✅ `character-animation-2026-summer-synthesis.md`  → `#production`, `#3d`
- ✅ `silhouette-character-animation.md`  → `#production`, `#3d`
- ✅ `character-driven-visualization-research.md`  → `#production`, `#3d`
- ✅ `browser-character-pipeline-research-2026.md`  → `#production`, `#3d`, `#research`
- ✅ `browser-character-pipeline-verdicts-2026.md`  → `#production`, `#3d`, `#research`
- ✅ `media-anti-patterns-audit-2026.md`  → `#production`, `#ai`, `#video-generation`
- ✅ `media-anti-patterns-2026.md`  → `#production`, `#ai`, `#video-generation`
- ✅ `tracker-pattern-craft-2026.md`  → `#production`, `#audio`
- ✅ `pro-dungeon-measured-profile-2026.md`  → `#production`, `#audio`
- ✅ `lyric-beat-visualization-2026.md`  → `#production`, `#audio`, `#platform-remotion`
- ✅ `music-video-vision-prompts.md`  → `#production`, `#ai`
- ✅ `a1-a6-media-pipeline-tooling-2026.md`  → `#production`, `#audio`, `#tooling`, `#platform-comfyui`
- ✅ `stem-system-evaluation-2026.md`  → `#production`, `#audio`, `#visualization`, `#technical`
- ✅ `ai-music-mastering-stems-2026.md`  → `#production`, `#audio`
- ✅ `storyboard-enrichment-from-track-practice-2026.md`  → `#production`, `#audio`, `#visualization`
- ✅ `acestep-agent-drive-2026.md`  → `#production`, `#audio`
- ✅ `video-intro-recipe-schema-2026-10.md`  → `#production`, `#schema`, `#documentation`
- ✅ `organizational-consistency-2026.md`  → `#production`, `#documentation`, `#knowledge-library`

### 🛠️ Technical Implementation (77/77 completed) ✅
- ✅ `mcp-for-blender-official-docs-digest-tool-semantics-env-config-and-upgrade-notes-2026.md`  → `#technical`
- ✅ `blender-5-3-bpy-api-compatibility-cheatsheet-2026.md`  → `#technical`
- ✅ `comfyui-git-config-permission-issues-and-skip-worktree-protection-2026-12.md`  → `#technical`
- ✅ `visualizer-eq-baseline-bands-smoothing-and-auto-preamp-headroom-2026.md`  → `#technical`
- ✅ `retrieval-service-2026.md`  → `#technical`
- ✅ `local-voice-stack-2026.md`  → `#technical`
- ✅ `ai-video-editing-scene-detection-december-2026.md`  → `#technical`
- ✅ `music-video-platform-workflows-december-2026.md`  → `#technical`
- ✅ `character-adaptation-lora-best-practices-november-2026.md`  → `#technical`
- ✅ `model-inventory-system-for-gtx-1070-ti-8gb-pascal-november-2026.md`  → `#technical`
- ✅ `latentsync-lip-sync-on-gtx-1070-ti-pascal-8gb-november-2026.md`  → `#technical`
- ✅ `bonsai-2-model-family-on-gtx-1070-ti-8gb-pascal-november-2026.md`  → `#technical`
- ✅ `go-sidecar-expansion-opportunities-november-2026.md`  → `#technical`
- ✅ `kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026.md`  → `#technical`
- ✅ `fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026.md`  → `#technical`
- ✅ `best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026.md`  → `#technical`
- ✅ `custom-cuda-gpu-accelerated-waveform-peaks-for-audio-dsp-november-2026.md`  → `#technical`
- ✅ `gpu-compute-avenues-for-gtx-1070-ti-pascal-8gb-scoped-to-current-stack-november-2026.md`  → `#technical`
- ✅ `gtx-1070-ti-pascal-hardware-reference-2026.md`  → `#technical`
- ✅ `custom-cuda-work-possible-on-gtx-1070-ti-pascal-8gb-november-2026.md`  → `#technical`
- ✅ `comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026.md`  → `#technical`
- ✅ `loras-beneficial-for-current-models-on-gtx-1070-ti-8gb-pascal-november-2026.md`  → `#technical`
- ✅ `vae-nodes-and-low-vram-decode-strategies-for-comfyui-on-gtx-1070-ti-8gb-pascal-november-2026.md`  → `#technical`
- ✅ `three-js-interior-room-quality-2026.md`  → `#technical`
- ✅ `kilo-code-plugin-hooks-2026.md`  → `#technical`
- ✅ `comfyui-update-hardening-2026.md`  → `#technical`
- ✅ `stylized-character-modeling-blender-mcp-workflow-best-practices-nov-2026.md`  → `#technical`
- ✅ `prompting-guide-for-local-gguf-image-models-flux-1-schnell-and-sd3-5-turbo-2026.md`  → `#technical`
- ✅ `voice-synthesis-api-2026.md`  → `#technical`
- ✅ `runtime-models-2026.md`  → `#technical`
- ✅ `tools-checkpoints-models-2026.md`  → `#technical`
- ✅ `stable-diffusion-local-models-2026.md`  → `#technical`
- ✅ `comfyui-sd3-5-turbo-gguf-on-8gb-vae-triple-text-encoders-and-what-actually-broke-2026.md`  → `#technical`
- ✅ `anime-checkpoint-selection-for-8gb-vram-inpainting-2026.md`  → `#technical`
- ✅ `mp4-encoding-for-maximum-player-compatibility-2026.md`  → `#technical`
- ✅ `blender-headless-vs-mcp-character-pipeline-operations-guide-2026.md`  → `#technical`
- ✅ `ai-generated-mesh-topology-why-local-gen3d-output-is-not-rigging-ready-2026.md`  → `#technical`
- ✅ `texture-generation-stage-for-ai-generated-3d-assets-2026.md`  → `#technical`
- ✅ `stylized-3d-environment-design-for-browser-music-visualizers-2026.md`  → `#technical`
- ✅ `facial-expression-systems-for-stylized-real-time-characters-2026.md`  → `#technical`
- ✅ `stylized-3d-character-design-for-audio-reactive-visualization-2026.md`  → `#technical`
- ✅ `frontend-typed-api-layer-2026.md`  → `#technical`
- ✅ `scene-layering-and-render-pass-decomposition-2026.md`  → `#technical`
- ✅ `texture-pipeline-ktx2-authoring-and-ingest-2026.md`  → `#technical`
- ✅ `playwright-e2e-2026.md`  → `#technical`
- ✅ `database-operations-2026.md`  → `#technical`, `#database`, `#gpu`, `#telemetry`

- ✅ `technical-reference.md`  → `#technical`, `#platform-comfyui`, `#platform-blender`, `#hardware-8gb`
- ✅ `comfyui-workflows.md`  → `#technical`, `#platform-comfyui`
- ✅ `frontend-build-pipeline.md`  → `#technical`
- ✅ `backend-debugging-guide.md`  → `#technical`
- ✅ `python-environment-management.md`  → `#technical`, `#hardware-pascal`
- ✅ `remotion-guide.md`  → `#technical`, `#platform-remotion`
- ✅ `notification-system-improvements-2026.md`  → `#technical`
- ✅ `e2e-test-plan-2026.md`  → `#technical`, `#testing`
- ✅ `modern-css-2026.md`  → `#technical`, `#design`
- ✅ `javascript-upgrade-research-2026.md`  → `#technical`
- ✅ `stack-extensions-2026.md`  → `#technical`, `#python`
- ✅ `blender-detail-quality-2026.md`  → `#technical`, `#3d`, `#platform-blender`
- ✅ `tagging-guide.md`  → `#technical`, `#documentation`, `#tagging`
- ✅ `hyperframes-results-improvement-2026.md`  → `#technical`, `#creative`, `#performance`
- ✅ `wangp-local-video-generation-2026.md`  → `#technical`, `#ai`, `#performance`
- ✅ `npx-best-practices-2026.md`  → `#technical`, `#security`, `#nodejs`, `#npx`, `#supply-chain`
- ✅ `remotion-agent-skills-2026.md`  → `#technical`, `#remotion`, `#skills`, `#ai-agents`
- ✅ `higgsfield-comfyui-challenge-2026.md`  → `#technical`, `#comfyui`, `#video-generation`, `#open-source`
- ✅ `3d-bones-ai-skin-pipeline-2026.md`  → `#technical`, `#3d`, `#comfyui`, `#video-generation`
- ✅ `backend-gpu-compute-layer-2026.md`  → `#technical`, `#cuda`, `#hardware-pascal`, `#hardware-8gb`
- ✅ `three-js-studio-scene-quality-2026.md`  → `#technical`, `#3d`, `#three-js`
- ✅ `programmatic-tool-calling-2026.md`  → `#technical`, `#ai-agents`, `#tooling`
- ✅ `flux-vae-fp16-nan-black-images-pascal-2026.md`  → `#technical`, `#hardware-pascal`, `#platform-comfyui`, `#cuda`
- ✅ `npm-security-audit-2026.md`  → `#technical`, `#hardware-8gb`, `#platform-comfyui`, `#cuda`, `#security`
- ✅ `kilo-desktop-mcp-configuration-november-2026.md`  → `#technical`, `#platform-comfyui`
- ✅ `agent-code-authoring-quick-reference-2026.md`  → `#technical`, `#documentation`
- ✅ `agent-troubleshooting-2026.md`  → `#technical`, `#documentation`
- ✅ `comfyui-ipadapter-plus-8gb-pascal-2026.md`  → `#technical`, `#platform-comfyui`, `#performance`, `#ai`, `#music-video`
- ✅ `comfyui-rife-frame-interpolation-8gb-pascal-2026.md`  → `#technical`, `#platform-comfyui`, `#performance`, `#music-video`, `#video`
- ✅ `comfyui-codeformer-face-restore-8gb-pascal-2026.md`  → `#technical`, `#platform-comfyui`, `#performance`, `#music-video`, `#ai`
- ✅ `comfyui-animatediff-evolved-8gb-pascal-2026.md`  → `#technical`, `#platform-comfyui`, `#performance`, `#music-video`, `#video`

### 🎮 MCP & Platform Integrations (18/18 completed) ✅
- ✅ `comfyui-gguf-node-display-name-mappings-fix-2026-12.md`  → `#platform`
- ✅ `comfyui-custom-node-audit-2026-12.md`  → `#platform`
- ✅ `atomic-chat-integration-2026.md`  → `#platform`
- ✅ `go-tools-operator-summary-2026.md`  → `#platform`
- ✅ `acp-agent-registry-2026.md`  → `#platform`
- ✅ `torch-cuda-support-windows-2026.md`  → `#platform`

- ✅ `mcp-contracts-2026.md`  → `#platform`, `#mcp`
- ✅ `unity-integration-2026.md`  → `#platform`, `#platform-unity`, `#3d`, `#audio`
- ✅ `blender-mcp.md`  → `#platform`, `#platform-blender`, `#3d`
- ✅ `integration-ollama.md`  → `#platform`
- ✅ `go-integration-2026.md`  → `#platform`
- ✅ `hunyuan3d-setup.md`  → `#platform`, `#platform-comfyui`, `#3d` (redirects to 3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026.md)
- ✅ `three-js-studio.md`  → `#platform`, `#3d`
- ✅ `go-benefits-deep-dive-2026.md`  → `#platform`
- ✅ `kilo-code-subagent-orchestration.md`  → `#platform`
- ✅ `kilo-code-subagent-optimization.md`  → `#platform`
- ✅ `ai-agent-navigation.md`  → `#platform`
- ✅ `unity-audio-visualization-2026.md`  → `#platform`, `#platform-unity`,
  `#audio`, `#visualization`

### 🎨 Creative & Visual (46/46 completed)
- ✅ `artist-study-bbno-flow-and-production-craft-for-prompting-2026.md`  → `#creative`
- ✅ `artist-machinery-study-bassnectar-2026.md`  → `#creative`
- ✅ `artist-machinery-study-klaypex-and-complextro-2026.md`  → `#creative`
- ✅ `artist-machinery-study-celldweller-2026.md`  → `#creative`
- ✅ `artist-machinery-study-nine-inch-nails-2026.md`  → `#creative`
- ✅ `music-video-directing-mistakes-the-checklist-2026.md`  → `#creative`
- ✅ `the-director-s-treatment-document-commissioning-reference-breakdowns-2026.md`  → `#creative`
- ✅ `genre-grammars-for-music-videos-conventions-and-sanctioned-breaks-2026.md`  → `#creative`
- ✅ `performance-direction-for-music-videos-coverage-address-energy-sync-2026.md`  → `#creative`
- ✅ `color-scripting-for-music-videos-palette-as-an-arc-2026.md`  → `#creative`
- ✅ `lyric-interpretation-illustration-amplification-counterpoint-2026.md`  → `#creative`
- ✅ `narrative-construction-for-music-videos-the-song-is-the-beat-sheet-2026.md`  → `#creative`
- ✅ `full-song-pacing-architecture-shot-length-curves-and-development-2026.md`  → `#creative`
- ✅ `chorus-payoff-design-withholding-release-escalation-2026.md`  → `#creative`
- ✅ `artist-machinery-study-method-and-the-gunship-worked-example-2026.md`  → `#creative`
- ✅ `plate-criteria-pre-flight-and-grading-standard-2026.md`  → `#creative`
- ✅ `brand-palette-kit-2026.md`  → `#creative`
- ✅ `consistent-character-sheets-design-and-use-2026.md`  → `#creative`
- ✅ `genre-writing-craft-phonk-synthwave-dubstep-trance-blues-and-rnb-soul-2026.md`  → `#creative`
- ✅ `songwriting-for-ai-engines-translating-craft-into-engine-vocabularies-2026.md`  → `#creative`
- ✅ `songwriting-craft-structure-hook-lyric-melody-energy-2026.md`  → `#creative`
- ✅ `transition-taxonomy-for-music-videos-2026.md`  → `#creative`

- ✅ `visualization-effects.md`  → `#creative`, `#visualization`, `#webgpu`, `#3d`, `#audio`
- ✅ `3d-visualization-best-practices-2026.md`  → `#creative`, `#visualization`, `#webgpu`, `#3d`
- ✅ `color-strategy-2026.md`  → `#creative`, `#design`
- ✅ `visual-style-system-2026.md`  → `#creative`, `#design`
- ✅ `visual-storytelling-grammar-2026.md`  → `#creative`, `#design`
- ✅ `design-philosophy-2026.md`  → `#creative`, `#design`
- ✅ `visualizer-state-analysis-2026.md`  → `#creative`, `#visualization`, `#ai`
- ✅ `2d-visualization-2026.md`  → `#creative`, `#visualization`, `#audio`
- ✅ `webgl-webgpu-audio-viz-2026.md`  → `#creative`, `#visualization`, `#webgpu`, `#audio`
- ✅ `hyperframes-audio-reactive-2026.md`  → `#creative`, `#audio`, `#platform-remotion`
- ✅ `3d-rendering.md`  → `#creative`, `#3d`, `#platform-blender`
- ✅ `3d-object-design-2026.md`  → `#creative`, `#3d`
- ✅ `3d-viz-code-harnesses-2026.md`  → `#creative`, `#3d`, `#ai-agents`
- ✅ `advanced-visualization-techniques-2026.md`  → `#creative`, `#visualization`
- ✅ `canvas2d-bar-visualization-research.md`  → `#creative`, `#visualization`, `#audio`
- ✅ `design-auditing-2026.md`  → `#creative`, `#design`, `#testing`
- ✅ `dark-ui-color-system-2026.md`  → `#creative`, `#design`
- ✅ `shader-color-science-2026.md`  → `#creative`, `#visualization`, `#design`
- ✅ `unity-audio-reactive-shader-research-2026.md`  → `#creative`,
  `#platform-unity`, `#3d`, `#audio`
- ✅ `visualization-vision-prompts.md`  → `#creative`, `#visualization`, `#ai`
- ✅ `visualizer-ux-audit-2026-10.md`  → `#creative`, `#design`, `#visualization`, `#audio`
- ✅ `audio-reactive-best-practices-2026.md`  → `#creative`, `#visualization`, `#audio`
- ✅ `three-js-render-motion-2026.md`  → `#creative`, `#3d`
- ✅ `video-to-glsl-shader-recreation-2026.md`  → `#creative`, `#visualization`

### ⚙️ Performance & Hardware (12/12 completed)
- ✅ `running-video-image-and-3d-gen-models-on-gtx-1070-ti-8gb-pascal-november-2026.md`  → `#performance`
- ✅ `performance-optimization-guide-november-2026.md`  → `#performance`
- ✅ `comfyui-pascal-gpu-performance-guide-november-2026.md`  → `#performance`

- ✅ `pascal-gpu-optimization-2026.md`  → `#performance`, `#hardware-pascal`, `#hardware-8gb`
- ✅ `pascal-3d-budget-discipline-2026.md`  → `#performance`, `#hardware-pascal`, `#3d`, `#three-js`
- ✅ `ryzen-5500-cpu-playbook-2026.md`  → `#performance`, `#audio`
- ✅ `hardware-verified-models.md`  → `#performance`, `#hardware-8gb`
- ✅ `music-gen-hardware-fit-2026.md`  → `#performance`, `#hardware-8gb`, `#hardware-pascal`
- ✅ `hardware-benchmark-harness.md`  → `#performance`, `#hardware-8gb`
- ✅ `cuda-pytorch-directx-upgrades-2026.md`  → `#performance`, `#hardware-pascal`
- ✅ `unsloth-triton-windows-fixes-2026.md`  → `#performance`, `#hardware-pascal`
- ✅ `video-model-test-protocol-2026.md`  → `#performance`, `#hardware-8gb`, `#hardware-pascal`, `#testing`

### 🤖 AI & ML (35/35 completed) ✅
- ✅ `uncensored-anime-image-models-on-this-rig-2026.md`  → `#ai`
- ✅ `prompt-dialects-follow-training-data-2026.md`  → `#ai`
- ✅ `real-time-duplex-voice-open-source-landscape-and-local-cascade-plan-2026.md`  → `#ai`
- ✅ `agent-skill-authoring-and-maintenance-lessons-2026.md`  → `#ai`
- ✅ `danbooru-the-tag-vocabulary-behind-anime-diffusion-models-2026.md`  → `#ai`
- ✅ `animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026.md`  → `#ai`
- ✅ `illustrious-xl-v2-0-prompting-guide-2026.md`  → `#ai`
- ✅ `pony-diffusion-v6-xl-prompting-guide-2026.md`  → `#ai`
- ✅ `defect-analysis-for-ai-generated-images-multi-pass-vision-qa-2026.md`  → `#ai`
- ✅ `owner-judgment-pack-for-small-models-2026.md`  → `#ai`
- ✅ `musetalk-quality-and-stylized-lip-sync-options-2026.md`  → `#ai`

- ✅ `ollama-utilization-2026.md`  → `#ai`, `#hardware-8gb`
- ✅ `nemotron-3-5-bolt-e4b-2026.md`  → `#ai`, `#ai-agents`, `#platform-atomic-chat`
- ✅ `local-model-operating-brief-2026.md`  → `#ai`, `#ai-agents`
- ✅ `vision-model-reliability-2026.md`  → `#ai`, `#hardware-8gb`
- ✅ `finetuning-best-practices-2026.md`  → `#ai`, `#hardware-8gb`
- ✅ `3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026.md`  → `#ai`, `#hardware-pascal`, `#hardware-8gb`, `#platform-comfyui`
- ✅ `3d-generation-options-2026.md`  → `#ai`, `#hardware-pascal`, `#hardware-8gb`, `#platform-comfyui` (redirects to 3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026.md)
- ✅ `ollama-prompting-2026.md`  → `#ai`
- ✅ `nemotron-3-5-super-vl-prompting-2026.md`  → `#ai`, `#ai-agents`
- ✅ `ollama-thinking-structured-outputs.md`  → `#ai`
- ✅ `minicpm-v-best-practices.md`  → `#ai`, `#hardware-8gb`
- ✅ `gemma4-comfyui-mcp-2026.md`  → `#ai`, `#hardware-8gb`, `#platform-comfyui`
- ✅ `small-llm-landscape-2026.md`  → `#ai`, `#hardware-8gb`
- ✅ `text-to-3d-options-2026.md`  → `#ai`, `#hardware-pascal`, `#hardware-8gb` (redirects to 3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026.md)
- ✅ `3d-generation-2026-updates.md`  → `#ai`, `#hardware-8gb` (redirects to 3d-generation-on-gtx-1070-ti-8gb-pascal-november-2026.md)
- ✅ `video-generation-vram-2026.md`  → `#ai`, `#hardware-8gb`
- ✅ `synced-technical-scan-sample-2026-10.md`  → `#ai`
- ✅ `custom-agent-design.md`  → `#ai`, `#technical`, `#documentation`
- ✅ `agent-llm-loop-spec-2026-10.md`  → `#ai`, `#agent`, `#documentation`
- ✅ `agent-chat-architecture-2026.md`  → `#ai`, `#agent`, `#architecture`, `#documentation`
- ✅ `skill-eval-harness-spec-2026-11.md`  → `#ai`, `#agent`, `#skills`, `#documentation`
- ✅ `flux-3-klein-local-vs-muse-image-division-of-labor-2026.md`  → `#ai`, `#platform-comfyui`, `#research`
- ✅ `flux-1-dev-and-flux-2-klein-4b-local-gguf-2026.md`  → `#ai`, `#platform-comfyui`, `#technical`
- ✅ `character-lora-training-on-8gb-pascal-2026.md`  → `#ai`, `#hardware-8gb`, `#hardware-pascal`, `#platform-comfyui`, `#technical`

### 📊 Research & Reference (30/30 completed)
- ✅ `lyria-on-flow-gemini-tuning-and-workbench-design-rules-2026.md`  → `#research`
- ✅ `minimax-music-3-platform-2026.md`  → `#research`
- ✅ `suno-dubstep-prompting-research-2026.md`  → `#research`
- ✅ `suno-dubstep-test-fire-packages-2026.md`  → `#research`

- ✅ `mashup-arrangement-theory-2026.md` → `#research`, `#audio`, `#creative-guide`

- ✅ `track-similarity-measurement-2026.md` → `#research`, `#audio`
- ✅ `ai-video-trends-2026.md`  → `#research`, `#ai`
- ✅ `youtube-algorithm-2026-updates.md`  → `#research`, `#platform-youtube`
- ✅ `music-viz-trends-2026.md`  → `#research`, `#visualization`
- ✅ `tempo-estimation-octave-errors-2026.md` → `#research`, `#audio`, `#beat-tracking`, `#octave-errors`, `#tempo-estimation`
- ✅ `ai-music-video-platforms-2026.md`  → `#research`, `#platform-youtube`, `#ai`
- ✅ `app-research-gaps-2026.md`  → `#research`
- ✅ `audio-reactive-visualization-2026-11.md`  → `#research`, `#visualization`, `#audio`
- ✅ `creative-onboarding-patterns-2026.md`  → `#research`, `#design`
- ✅ `knowledge-retrieval-evaluation-2026.md`  → `#research`, `#technical`, `#documentation`
- ✅ `feature-utilization-audit-2026.md`  → `#research`, `#features`
- ✅ `ollama-benchmarks.md`  → `#research`, `#benchmark`, `#ai`
- ✅ `coding-benchmarks.md`  → `#research`, `#ai`
- ✅ `../ux/audit-report.md`  → `#research`, `#design`, `#testing`
- ✅ `social-platform-video-research-2026.md`  → `#research`, `#creative`
- ✅ `x-platform-video-research-2026.md`  → `#research`, `#creative`
- ✅ `suno-v6-style-tags-README.md` → `#research`, `#audio`
- ✅ `lyria-3.5-brief-library-README.md` → `#research`, `#audio`
- ✅ `local-rag-redesign-2026.md` → `#research`, `#architecture`
- ✅ `ascii-art-trends-2026.md` → `#research`, `#ascii-art`, `#terminal`, `#generative-art`, `#visualization`
- ✅ `animatediff-evolved-2026.md` → `#research`, `#animate-diff`, `#comfyui`, `#video-generation`, `#animate-diff-evolved`
- ✅ `external-book-sources-2026.md` → `#research`, `#documentation`, `#knowledge-library`
- ✅ `sheet-music-reference-rotation-2026.md` → `#research`, `#documentation`, `#knowledge-library`
- ✅ `happyshrimp-platform-2026.md` → `#research`, `#documentation`, `#knowledge-library`
- ✅ `cobus-harness-engineering-2026.md` → `#research`, `#documentation`, `#knowledge-library`

## 📝 Migration Template

For each remaining document, apply this pattern:

```yaml
---
tags:
  - [primary-category]  # production, technical, platform, creative, performance, ai, research
  - [cross-cutting-1]   # Optional: platform-youtube, hardware-8gb, etc.
  - [cross-cutting-2]   # Optional: visualization, design, etc.
aliases:
  - [existing-aliases]
cssclasses:
  - [category]-guide    # production-guide, technical-guide, etc.
date: 2026-09-29
---
```

---

## Follow-ups (the migration itself is complete)

No documents remain to migrate. Done since this tracker was first written:

- Tag drift resolved. The 35 tags in use but absent from the guide are now
  documented in its extended-vocabulary table, and the two self-referential ones
  (`coding-benchmarks`, `stack-extensions`, which only restated the filename)
  were replaced with `benchmark` and `tooling`.
- Duplicate tags merged: `#benchmarking` into `#benchmark`, and
  `#design-system` into `#design`. Six tags left behind with no document using
  them were dropped from the guide rather than left as dead vocabulary.
- Four documents exceeded the guide's 5-tag target; three are now within it.
  `dark-ui-color-system-2026.md` keeps 7 because its tags each describe a
  distinct concern (OKLCH, dark mode, contrast, a11y, CSS).
- The primary-tag rule is enforced by `tools/validation/validate-knowledge-tags.py`, which
  also checks mojibake, tracker membership, index counts, line endings, and
  vocabulary drift in both directions. A pre-commit hook runs it automatically
  for changes to this directory (see D10 in the decision log); there is no CI.
- `.gitattributes` pins markdown to LF, after a text-mode rewrite on Windows
  turned a 20-line count edit into a 234-line diff.

Still open:

1. **Backfill frontmatter on new docs as they are written** - a primary category
   tag as the *first* tag, per `tagging-guide.md`. This is the only remaining
   item, and it is a habit rather than a task.

---

_Last updated: 2026-09-29_

## Related
- [[scene-layering-and-render-pass-decomposition-2026]] :see-also — Scene layering and render-pass decomposition
- [[texture-pipeline-ktx2-authoring-and-ingest-2026]] :see-also — Texture Pipeline — KTX2 Authoring and Ingest
- [[playwright-e2e-2026]] :see-also — Playwright E2E 2026

- [[tagging-guide.md]] :see-also
