# Packet: Split aiPresetCatalog.ts — preset data out of the catalog logic

Status: SPEC DRAFT — owner to mark READY TO FIRE. Lane suggestion: Devin (just landed the identical-shape canvas2dModes split).

## Owner-readable head

What this does: `aiPresetCatalog.ts` (1,172 lines) becomes an `aiPresetCatalog/` package — preset types and defaults in one module, the ~825-line `PRESET_LIBRARY` data literal in another, and the catalog functions plus a compatibility index in a third. What stays identical: every exported name, every function body, every import specifier. What changes: where the code lives. Why: same seam that made `canvas2dModes.ts` an easy first split — ~70% of this file is one data literal, and data files are the safest thing to move. What happens when it runs: one scoped commit, type-check + unit tests + lint quoted, zero importer diffs.

## Fixed inputs

- File: `packages/frontend/src/features/visualizer/aiPresetCatalog.ts` (1,172 lines).
- Structure (verified):
  - Lines ~14–227: interfaces (`ColorTheme`, `VisualizerConfig`, `CameraKeyframe`, `PostProcessingConfig`, `LyricAnimationConfig`, `AudioReactivityConfig`, `BeatMarkerConfig`, `VisualPreset`) + `DEFAULT_*` consts.
  - Lines ~228–1051: `export const PRESET_LIBRARY: VisualPreset[]` — pure data, ~825 lines. Entries reference `DEFAULT_VISUAL_PRESET` and the `VisualPreset` type — **verify** whether any other module-scope names are referenced and move those too.
  - Lines ~1052–end: functions — `getPresetById`, `getPresetsByTag`, `createPresetFromCurrent`, `exportPresetToString`, `importPresetFromString`, `isObject`, `isNumberTuple`, `applyCameraEasing`, `getConfigAtTime`.
- External importers of `"./aiPresetCatalog"` / `"../aiPresetCatalog"` (must not change): `aiPresetCatalog.test.ts`, `useVisualPresets.ts`, `useVisualizerState.ts`, `visualizerHelpers.ts`, `PresetSelector.tsx`, `components/{PresetFileUpload,AIVisualizerPrompt,AIPresetGallery}.tsx`.
- Names the outside world uses: `VisualPreset`, `PRESET_LIBRARY`, `DEFAULT_VISUAL_PRESET`, `getPresetById`, `getPresetsByTag`, `createPresetFromCurrent`, `exportPresetToString`, `importPresetFromString`, `getConfigAtTime` (test file imports all of these — index must re-export every one).
- Test commands from `packages/frontend/`: `npm run type-check`, `npx vitest run src/features/visualizer/aiPresetCatalog.test.ts`, `npx eslint` on touched files, `npx prettier --check`.

## Item 1: Convert to an `aiPresetCatalog/` package

Replace `aiPresetCatalog.ts` with `packages/frontend/src/features/visualizer/aiPresetCatalog/`:

- `types.ts` — all interfaces + all `DEFAULT_*` consts, verbatim. (Name it `types.ts` even though it holds consts — or `defaults.ts` if that reads better; pick one and keep it consistent.)
- `presets.ts` — `PRESET_LIBRARY` verbatim, importing `DEFAULT_VISUAL_PRESET` and `type VisualPreset` (plus any other module-scope names it references) from `./types`.
- `index.ts` — the module doc comment, the function implementations verbatim (importing `PRESET_LIBRARY` from `./presets` and types/defaults from `./types` as needed), then re-export everything the old file exported: `export * from "./types"`, `export { PRESET_LIBRARY } from "./presets"`, and the local functions are already exported.

`"./aiPresetCatalog"` resolves to `aiPresetCatalog/index.ts` once the `.ts` file is gone — **no importer changes**. Do not rename the directory.

## Item 2: Prove it is a pure move

- Function bodies and the `PRESET_LIBRARY` literal byte-identical (modulo prettier); `git diff` shows moves + import/export lines only.
- No circular import: `presets.ts` must import only from `./types`; `index.ts` imports from both; `types.ts` imports nothing local.
- Watch for the trap that bit the last split: names appearing in comments/strings can produce unused-import lint errors — run eslint, not just tsc.

## Out of scope

- Any change to preset contents, function logic, types, or defaults.
- Other large visualizer files (`Visualizer.tsx`, `aiPresetCatalog`'s consumers).
- Regrouping presets by tag into multiple data files — one `presets.ts` is enough; revisit only if a second data-heavy file appears.

## Acceptance (quote all of it)

- `aiPresetCatalog.ts` deleted; `aiPresetCatalog/` exists; `presets.ts` is the only module over ~500 lines and it is pure data.
- `npm run type-check` — PASS.
- `npx vitest run src/features/visualizer/aiPresetCatalog.test.ts` — all tests PASS, count quoted.
- `npx eslint` + `npx prettier --check` on the new directory — clean.
- Importer diffs empty: `git diff` on the 8 consumer files shows nothing.
- One commit. Report the hash. If a concurrent session sweeps the staged files into its own commit again, say so in the report rather than claiming the hash.

## Closing explainer (handover rule)

The visualizer's preset catalog was a 1,172-line file where three-quarters was a wall of preset data sitting on top of two hundred lines of actual code. It is now three small modules: the shapes and factory defaults, the preset library itself, and the functions that query and validate it — with the same front door so nothing that imports it noticed. This is the second file split under the same rule: find the seam that already exists (data vs. logic), move code without touching it, prove it with the same gates. `Visualizer.tsx` is the last visualizer file over 1,000 lines and the only one that needs real decomposition rather than a data move.
