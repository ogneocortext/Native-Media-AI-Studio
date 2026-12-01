# Frontend Features

This directory groups the React app by **feature domain** so agents can jump straight to the relevant code during development sessions.

## Feature Modules

| Directory             | Purpose                                               | Status     |
| --------------------- | ----------------------------------------------------- | ---------- |
| `about/`              | About page                                            | Routed     |
| `admin/`              | Admin dashboard                                       | Routed     |
| `agent-chat/`         | Agent chat integration UI                             | Routed     |
| `ai-tools/`           | AI-assisted tooling panels                            | Routed     |
| `animation-studio/`   | Animation studio timeline                             | Routed     |
| `art-direction/`      | Art direction and style controls                      | Orphaned   |
| `audio-analysis/`     | Audio analysis UI and waveform displays               | Routed     |
| `chiptune/`           | Chiptune music generator                              | Routed     |
| `dashboard/`          | Main dashboard shell and health indicators            | Routed     |
| `data-management/`    | Data management UI                                    | Routed     |
| `database/`           | Database browser and tools                            | Routed     |
| `docs/`               | In-app documentation and help panels                  | Routed     |
| `generate3d/`         | 3D generation workflows and previews                  | Orphaned   |
| `gpu/`                | GPU diagnostics and profiling UI                      | Routed     |
| `health/`             | Backend/adapter health status widgets                 | Routed     |
| `hyperframes/`        | HyperFrames composition previews                      | Routed     |
| `image-generation/`   | Image generation queue and gallery                    | Routed     |
| `image-processing/`   | Image processing pipeline                             | Routed     |
| `kinetic-typography/` | Kinetic typography / lyric animations                 | Routed     |
| `log-analytics/`      | Log viewing and analytics dashboards                  | Routed     |
| `mastering/`          | Audio mastering controls                              | Routed     |
| `media-library/`      | Media library browser and asset picker                | Routed     |
| `music-gen/`          | Music generation page                                 | Routed     |
| `music-prompts/`      | Music prompt presets and management                   | Routed     |
| `music-video/`        | Music video creation wizard                           | Routed     |
| `not-found/`          | 404 page                                              | Routed     |
| `notifications/`      | Notification center                                   | Routed     |
| `office/`             | Maya's Office (shared persistent space)               | Routed     |
| `onboarding/`         | First-run onboarding wizard                           | Routed     |
| `presence/`           | Presence awareness widgets                            | Routed     |
| `preview/`            | Composition preview and playback                      | Routed     |
| `queue/`              | Job queue UI and progress tracking                    | Routed     |
| `remix/`              | Remix / mashup builder                                | Routed     |
| `room/`               | The Room (shared persistent space)                    | Routed     |
| `settings/`           | App settings and configuration panels                 | Routed     |
| `storyboards/`        | Storyboard editing and timeline                       | Routed     |
| `sub-agent/`          | Local sub-agent chat                                  | Routed     |
| `three-js-studio/`    | Three.js 3D studio integration                        | Routed     |
| `unity-control/`      | Unity Editor control panel                            | Routed     |
| `upscale/`            | Image upscaling                                       | Routed     |
| `video-generation/`   | Video generation workflows                            | Routed     |
| `visualizer/`         | Canvas2D / shader visualizer (bars, waveform, radial) | Routed     |
| `voice-call/`         | Voice call panel                                      | Orphaned   |
| `voice-live/`         | Voice live integration UI                             | Routed     |
| `vst/`                | VST plugin host                                       | Routed     |

## Orphaned Directories

The following directories exist on disk but are **not imported anywhere** in the app (no route, no component reference). They may be work-in-progress or legacy code:

- `generate3d/` — 17 files including `Generation3DPage.tsx` and `useGeneration3D.ts`. No route references it. Consider either wiring it up or archiving it.
- `art-direction/` — 2 files (`ArtDirection.tsx`, `art-direction-data.ts`). No route references it.
- `voice-call/` — 1 file (`CallPanel.tsx`). No route references it.

If you intend to use one of these, add a route in `packages/frontend/src/App.tsx` and import the page component. If it's legacy, move it to `docs/scratch/` or delete it.

## Deprecated Names

| Old name | Replaced by | Notes |
|----------|-------------|-------|
| `ollama-chat/` | `ai-tools/` | Merged into AI Tools; route `/ollama-chat` redirects to `/analyze/ai` |

## Cross-Cutting Paths

- Shared components: `../components/`
- Shared hooks: `../hooks/`
- Shared types/utils: `../shared/`, `../utils/`
- API services: `../services/`
- Global state: `../state/`
- Styles: `../styles/`
