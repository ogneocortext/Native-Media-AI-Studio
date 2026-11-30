---
title: "AI-Driven Video Editing: Scene Detection & Rough-Cut Best Practices (December 2026)"
date: 2026-12-19
tags: [technical, video, ffmpeg, go-media, editing]
status: active
---

# AI-Driven Video Editing: Scene Detection & Rough-Cut Best Practices

Research pass for wiring go-media's async `/process` job API into real
video-editing features. Sources: FFmpeg docs/cookbooks, PySceneDetect docs,
Kapwing/Filmora/AetherCut product writeups, and music-video workflow guides
(PopNow, AutoEdit, Vyra, Orelon, freebeat).

## What the category converged on

Every serious tool splits the same way:

1. **Detect** — find candidate boundaries (visual scene cuts, silence
   gaps, beat grid).
2. **Review** — present candidates with thumbnails + timecodes; the human
   (or agent) keeps/deletes/moves them. Detection output is *never* a
   finished edit.
3. **Assemble** — cut on the approved points, snap to beat where music
   drives pacing.

Kapwing's Smart Cut (silence removal) and Find Scenes (split on scene
changes) are the canonical pair. Filmora exposes the same as a results
panel with per-scene thumbnails, durations, and timecodes plus per-item
remove. AetherCut's framing is the honest one: scene detection finds
*visual discontinuity*; it does not know what is worth keeping.

## Detection mechanics (FFmpeg)

Two detectors, different scales — do not mix thresholds:

- **`scdet=threshold=N`** (0–100 scale, default 10): dedicated scene
  filter, logs `lavfi.scd.score` + `lavfi.scd.time` per crossing.
  Docs suggest 8–14 for documentary/film content; lower = more false
  positives on fast motion.
- **`select='gt(scene,X)'`** (0–1 scale, saturates at 1.0): same idea as
  a frame variable inside filter chains. Typical cuts score >0.3.

Hard-won operational details:

- **Deduplicate hits < ~0.5 s apart** — a cut often fires twice, one
  frame apart (the frame after a cut can still differ enough from the
  new shot's first frame). Without dedup you get 33 ms "scenes".
- **`-v info` matters** — scdet logs at info level; `-v error` hides all
  results.
- **Set a minimum scene length** (~0.5 s / 15–30 frames) to reject
  flashes, strobes, and compression artifacts.
- **Gradual transitions** (slow fades, dissolves) are systematically
  missed by frame-diff detectors — acceptable; document it.
- **silencedetect** (`-af silencedetect=n=-50dB:d=0.5`) is the audio-side
  complement: dead air is the cheapest thing to cut and the most common
  rough-cut win. Pair noise floor (`n`) and min duration (`d`) to content.

## Music-video specifics (the differentiator for this platform)

The music-video tools all do the same thing differently-named:

- **Beat grid first.** PopNow/Vyra/freebeat/AutoEdit all analyze tempo,
  beats, downbeats, and section energy *before* cutting, then snap shot
  boundaries to the grid. This platform already has that:
  `audio_analysis` produces `beat_times`/`downbeat_times`/sections, and
  `beat_assembler.assemble_beat_quantized` cuts on it. The missing half
  was detecting boundaries in *existing footage* — that is what
  `scene_detect` adds.
- **Cut density follows energy, not a fixed grid.** Orelon's rule of
  thumb: ballads 4–8 beats/shot, verses 2–4, choruses 1–2, drops
  half-beat stutters *used once or twice*. Cutting on every beat for
  three minutes "flattens the song into a metronome." Section-aware
  pacing is the pro move.
- **Shot lists over prompts.** Batch generation works from a table:
  timecode range, bar count, description, prompt, take status. The
  platform's storyboards/shot-manifest flow already matches this.
- **Review artifacts.** Contact sheets / storyboard frames per detected
  scene are how every tool lets humans verify cuts fast. Per-scene
  thumbnails at the cut midpoint are cheap (go-media `thumbnail` op).

## What we implemented

- **go-media `scene_detect` async op** (`POST /process`) — one ffmpeg
  pass runs `scdet` + `silencedetect`, parses `lavfi.scd.*` and
  `silence_*` log lines, dedupes sub-0.5 s hits, writes a JSON result
  file. First real caller of the async job API.
- **`services/edit_analysis.py`** — submits the job, polls for the
  result file, falls back to a local ffmpeg pass when the sidecar is
  down; merges scenes+silences into suggested keep/drop segments.
- **`POST|GET /api/media/edit-analysis`** — analyze and cache under the
  media sidecar JSON (`edit_analysis` key, `analyzed_mtime` stamp).
- **`POST /api/media/rough-cut`** — ffmpeg `select`/`aselect` +
  `setpts`/`asetpts` re-encode of approved keep-segments to
  `output/video/rough_cut_<ts>.mp4`.

## Deliberately not built

- PySceneDetect AdaptiveDetector — its rolling-average false-positive
  suppression is nicer, but adds a Python dep + its own detect loop;
  scdet+dedupe covers the same ground with zero deps.
- Auto-reframe / subject tracking — needs CV models, separate feature.
- Transcription-based editing (caption-driven cuts) — whisper infra
  exists for LatentSync; a later pass could cut on transcript gaps.
