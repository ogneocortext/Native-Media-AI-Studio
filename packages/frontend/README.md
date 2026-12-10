# Frontend Package Guide

## Purpose
React + Vite + TypeScript + Remotion music video generation frontend.

## Key Directories
- `src/` - Main source code
- `hooks/` - Custom React hooks, notably `useAudioLibrary()`
- `state/` - State management stores, notably `audioLibraryStore.ts`
- `features/remix/` - Remix creation UI and logic (`RemixPanel.tsx`, `/create/remix`)
- `features/visualizer/` - Audio-reactive visualization (Canvas2D, shader, 3D modes)
- `features/log-analytics/` - Live Traffic digest strip (T-PLT-76 through T-PLT-78)
- `features/image-generation/` - Image generation UI
- `tests/` - Test files (vitest unit, Playwright E2E)

## Critical Rules (from AGENTS.md)
- **One audio selector** - `useAudioLibrary()` from `hooks/useAudioLibrary`, backed by `state/audioLibraryStore.ts`
- **Never call `listAudioFiles()` from a component** - it now has exactly one caller (the store)
- **Naming and dedup rules** live in `state/audioNaming.ts`
- **Render `optionLabel`** - never re-derive a track name with a local regex
- **Two incompatible regexes** previously leaked 12 of 58 rows into some selectors with a visible hash
- `cleanTrackName()` in `visualizerHelpers.ts` covers names used outside selectors

## Audio Library Store
The single source of truth for audio tracks. All audio selectors read from this store.

## Remix UI
The `RemixPanel.tsx` (`features/remix/`, the `/create/remix` page) is the UI — it moved out of the visualizer; the visualizer reaches it via the `pendingTrack`/`pendingRemixOpen` handoff.
Reaches `/api/audio/remix/{name}/...` for build/enhance/file operations.

## Visualizer Integration
The visualizer (`unity-visualizer/`) is a standalone Unity project. It communicates via:
- `pendingTrack`/`pendingRemixOpen` handoff
- `RemixPanel.tsx` at `features/remix/`

## Testing
- Unit tests: `pnpm test:unit` (vitest)
- E2E tests: `pnpm test` (Playwright, opt-in with `--e2e`)

## Related Knowledge Library Articles
- `docs/knowledge-library/technical/comfyui-dtype-management-on-gtx-1070-ti-pascal-8gb-november-2026.md` - Pascal dtype rules
- `docs/knowledge-library/technical/fp32-precision-and-model-sizing-for-gtx-1070-ti-pascal-8gb-november-2026.md` - VRAM sizing per model
- `docs/knowledge-library/technical/kv-cache-management-for-gtx-1070-ti-pascal-8gb-november-2026.md` - KV cache budgets
- `docs/knowledge-library/technical/best-utilizing-torch-2-14-cu126-on-gtx-1070-ti-pascal-8gb-november-2026.md` - torch 2.14 best practices
- `docs/knowledge-library/technical/character-adaptation-lora-best-practices-november-2026.md` - Character LoRA best practices