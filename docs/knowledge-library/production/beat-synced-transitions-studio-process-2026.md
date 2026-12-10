---
tags:
  - production
aliases:
  - Beat Transition Process
  - Beat-Sync Editing
cssclasses:
  - production-guide
date: 2026-12-05
type: concept
---

> [!info] Purpose
> The Studio's repeatable process for placing transitions on a song's beat grid: build the song map, choose which boundaries earn a transition, set cut density per section, pick the transition type by energy delta, and verify the finished cuts against the grid. Companion: [[transition-taxonomy-for-music-videos-2026]].

---

## Overview

The Studio already computes everything this process needs (neural beat tracking, true downbeats, onset envelope, typed sections). Historically almost none of it placed an edit: beat data drove reactive visuals, while the one editing path that claimed beat sync (the Music Video Wizard's assembler) did not use the grid it was handed. This document is the process that closes that gap, established 2026-12-05 from a full survey of the beat/transition surface and a craft audit of the music-video knowledge base.

## 1. Ingredients the Studio already computes

- Backend `audio_analyzer.py` (madmom-infer): tempo, `beat_times`, true `downbeat_times` (with meter-inference fallback), superflux onset envelope, beat-to-onset snapping, beat-confidence score.
- `api/audio_analysis.py`: energy-aware typed sections.
- The frontend contract carries beats, downbeats, onsets, energy, and sections; the visualizer's per-frame `AudioData` adds `beatPhase`, `isDownbeat`, and the T-VIZ-16 onset envelope.
- Benchmarks show librosa, sonara, and madmom agreeing on the test track: the grid is trustworthy enough to cut on.

## 2. The process

### Step 1 — Build the song map
From the analysis: tempo, beat grid, downbeat grid, phrase grouping (8-bar phrases by default), typed sections with per-section energy, and the onset envelope. No editing decisions happen before this map exists.

### Step 2 — Mark the boundaries that earn a transition
Rank section boundaries by the **energy delta** between the sections they join.
- Large delta, either direction: earns a real transition (taxonomy decides which).
- Small delta: a cut on the downbeat is enough; a transition here spends the audience's attention for nothing.
- The largest positive delta in the song (usually the final chorus entrance) is the **anchor transition**. Everything else is budgeted relative to it.

### Step 3 — Set cut density per section
Promoted from the Orelon research already in this library to a standing rule:
- Ballads / low energy: 4–8 beats per shot
- Verses: 2–4 beats per shot
- Choruses: 1–2 beats per shot
- Drops / peaks: half-beat stutters allowed, sparingly

### Step 4 — Choose the transition type
By energy delta and intent, per [[transition-taxonomy-for-music-videos-2026]]: hard cut on the downbeat (default), anticipation cut, crossfade, match cut / visual rhyme, stutter cut, or deliberately no transition.

### Step 5 — Verify against the grid
After assembly, measure every cut's offset from its intended grid position and report the distribution. A cut more than ~40 ms off its beat is a miss at music-video tempos. Claiming beat sync without this measurement is how the wizard's overclaim survived: its assembler accepted `beat_times` and never used them, and its `xfade` existed only in a function signature while the render was a plain concat join.

## 3. Worked example — "Outrun the Dawn" V1 (measured 2026-12-05)

- Grid: 99.4 BPM, 335 beats, zero drift; first beat 3.81 s; downbeats from 4.41 s.
- 8-bar phrase starts: 4.4, 24.0, 43.2, 62.4, 81.6, 100.8, 120.0, 139.2, 158.4, 177.6, 196.8 s — eleven phrases mapping onto spoken intro, verse 1, pre-chorus, chorus, verse 2, sax solo, bridge, final chorus.
- Strongest onset in the song: 202.4 s, inside the final phrase, matching the measured loudest moment (199.8 s). Under this process the final chorus entrance at the 196.8 phrase boundary is the anchor transition, and the 202.4 hit is the accent cut inside it.
- Density sketch at the Step 3 rules: verses cut every 2–4 beats, choruses every 1–2 beats, the sax solo breathes at verse density or longer, the bridge takes the song's one crossfade.

## 4. Implementation status (2026-12-05)

- Batch 1 (landed 2026-12-05, ERNIE, commit 99a449b2 as T-VID-55 + T-VID-56 in one commit): shot boundaries snap to the grid inside `beat_assembler.assemble_beat_quantized`; real per-join transitions (cut / xfade) render in the ffmpeg path and fail loudly instead of silently falling back to a hard cut. Verified on the remote by Maya: 12 assembler tests, E2E xfade measured +83.3 ms by first-mixed-frame (the midpoint rule in Step 5 exists because of this measurement).
- Batch 2 (landed 2026-12-05, ERNIE, graded by Maya): T-VID-57 section detection sanity (audio_analysis.py changes + tests landed inside cf1efc64, a concurrent agent's commit — attribution recorded in the task entry; the section detector now guarantees tiling, splits sections over ~60% at phrase boundaries, and reports percentile energy) and T-PLT-107 (d4f558bb: the Audio Analysis page's two stub charts render real data; ANALYSIS_SCHEMA_VERSION bumped 3 to 4).
- Batch 3 (landed 2026-12-05, ERNIE, graded by Maya): T-VID-60 (7b6405d6: bar_times/phrase_times derived from the grid and carried through the contract; the assembler snaps anchor boundaries to phrase starts), T-VID-58 (9b6343bc: verify_join_placement scores every join in ms, xfades at their midpoint — the batch-1 fixture now reads 0.0 ms at the midpoint, not +83 ms), T-VID-59 (17bfa871: snap_cut_points RETIRED on evidence — no live flow ever consumed it; function and both call sites removed).
- All five process steps now exist as working, tested code. One open measurement note: the analyzer's madmom grid and the hand-extracted librosa grid used for this article's worked example diverge by ~1.2 s of phase on Outrun the Dawn; the pipeline is internally consistent on the analyzer's grid, which is what the contract carries.

## Related

- [[unity-audio-visualization-2026|unity-audio-visualization-2026]] :cites
- [[audio-reactive-production|audio-reactive-production]] :see-also
- [[lyric-beat-visualization-2026|lyric-beat-visualization-2026]] :see-also
- [[silhouette-character-animation|silhouette-character-animation]] :see-also
- [[hyperframes-audio-reactive-2026|hyperframes-audio-reactive-2026]] :see-also
