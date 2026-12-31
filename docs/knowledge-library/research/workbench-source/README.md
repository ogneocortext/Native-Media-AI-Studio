# Music Prompts workbench — source mirror

This folder is a mirror of the Music Prompts Space source (slug
`music-prompts-standalone-workbench`), copied byte-for-byte on 2026-12-31
(T-MUS-21). **The Space remains the source of truth.** Nothing here is
hand-edited; when the workbench changes, this mirror is refreshed by
copying the new files over these, never by editing these copies.

## Files

- `assemble.ts` — the deterministic assembler: builds each engine's
  paste-box text from the brief form (Suno v6, MiniMax Music 3.0,
  HappyShrimp 2.0, Lyria 3.5 Pro).
- `preflight.ts` — the preflight checker: flag-for-review scans over the
  brief and the assembled output, per engine.
- `prosody.ts` — the lyric prosody scanner. Included because
  `preflight.ts` imports `scanProsody` from it; the mirror would not be
  complete without it. `assemble.ts` imports only a type from
  `preflight.ts`.

There is no separate platform-spec data module behind these files: the
platform formulas, limits, and rules are hard-coded inline in
`assemble.ts` and `preflight.ts`. (The `PLATFORM_SPECS` name in the
assemble.ts header comment refers to no constant or import in the file.)
The server-side library data behind the Space's `getlibrary` action is
synced separately, as the stamped JSONs at the knowledge-library root
(`music-prompt-platforms.json`, `music-prompt-presets.json`, and the
companion data files).

## State of the mirror

- The Lyria side of both files reflects the 2026-12-30 rebuild (labelled-
  paragraph brief shape, numbers stated once up front) plus the Gemini
  tool-design fold-in of the same night (constrained form fields,
  tempo-lock toggle, drift and flattening preflight checks, brief
  versioning and batch workflow support).
- Space source snapshot fingerprint:
  `eec58fa51611d87d0e0010d3c22dd41b5525d520269811361c16f43a7ac0a5fa`
  (build `9d138bb4-e512-4420-b35d-4c55aa1fd4ce`).
