---
tags:
  - platform
aliases:
  - AI Agent Navigation
  - Agent KB
  - Knowledge Index
cssclasses:
  - platform-guide
date: 2026-09-29
type: tracker
---

# AI Agent Knowledge Navigation

> [!info] Purpose
> This document helps AI agents quickly find and use knowledge from the Native Media AI Studio knowledge library.

## Knowledge Map

### 🎬 Music Video Production

- [[music-video-production]] — Full pipeline workflow
- [[youtube-optimization]] — YouTube platform optimization
- See [[../visual-storytelling/VISUAL_STORYTELLING_2026.md|Visual Storytelling 2026]] — Visual narrative craft (external link to docs/visual-storytelling/)
- See [[../visual-storytelling/MINDFUL_LAYERING_2026.md|Mindful Layering 2026]] — Mindful design principles (external link to docs/visual-storytelling/)

### 🔧 Technical Reference

- [[technical-reference]] — System architecture + API + services
- [[backend-debugging-guide]] — Backend debugging patterns
- [[kilo-code-subagent-orchestration]] — Subagent architecture

### 🤖 AI Integration

- [[integration-ollama]] — Local LLM integration
- [[comfyui-workflows]] — AI image/video workflows
- [[prompt-engineering]] — Prompt craft
- [[ai-video-trends-2026]] — Industry research

### 🎨 3D & Visualization

- [[three-js-studio]] — Browser 3D scene builder
- [[3d-rendering]] — GPU rendering, EEVEE Next
- [[blender-mcp]] — Blender 3D via MCP
- [[hunyuan3d-setup]] — Hunyuan3D-2mini setup
- [[visualization-effects]] — WebGPU/TSL/particles/shaders

## Quick Lookup by Task

| Task                         | Knowledge File                       |
| ---------------------------- | ------------------------------------ |
| Create a music video         | [[music-video-production]]           |
| Set up Ollama models         | [[integration-ollama]]               |
| Generate images with ComfyUI | [[comfyui-workflows]]                |
| Build 3D scenes in browser   | [[three-js-studio]]                  |
| Render with Blender          | [[blender-mcp]]                      |
| Optimize for YouTube         | [[youtube-optimization]]             |
| Debug backend issues         | [[backend-debugging-guide]]          |
| Use subagents                | [[kilo-code-subagent-orchestration]] |
| Add a backend API endpoint   | [[agent-code-authoring-quick-reference-2026]] §1 |
| Add a backend service        | [[agent-code-authoring-quick-reference-2026]] §2 |
| Add a frontend component     | [[agent-code-authoring-quick-reference-2026]] §3 |
| Find where feature code lives| [[agent-code-authoring-quick-reference-2026]] §8 |
| Troubleshoot a broken build  | [[agent-troubleshooting-2026]]       |

## JSON Registries (Machine-Readable)

| Registry | Path                  | Purpose            |
| -------- | --------------------- | ------------------ |
| Prompts  | `prompts.json`        | Prompt templates   |
| Codebase | `codebase.json`       | Code index         |
| Agent    | `agent.manifest.json` | Agent metadata     |
| API      | `api-registry.json`   | API endpoints      |
| MCP      | `mcp-registry.json`   | MCP server configs |

## New Research (2026-08-29)

> [!tip] Recent Additions
> These newer docs live in `docs/knowledge/` and contain the latest research:

- `docs/knowledge-library/creative/webgl-webgpu-audio-viz-2026.md` — WebGPU/WebGL audio viz
- `docs/knowledge-library/platform/three-js-studio.md` — Three.js r185 + TSL studio notes
- `docs/knowledge/kinetic-typography-techniques-2026.md` — Advanced kinetic type
- `docs/knowledge/audio-visualization-techniques-2026.md` — Audio reactivity

## External Resources

> [!note] Three.js Ecosystem 2026
>
> - **WebGPU**: Production-ready with WebGL fallback
> - **TSL**: Three Shading Language for node-based materials
> - **R3F**: React Three Fiber v9-v10 with WebGPU support
> - **Performance**: Instancing, baked lighting, BVH collision

> [!note] Audio Visualization Projects
>
> - **Phase-Viz**: Open-source browser audio-reactive 3D visualizer with MP4 export
> - **AUDIOLAB**: Meditation-focused R3F audio visualizer
> - **Singularity**: Interactive music video with R3F
