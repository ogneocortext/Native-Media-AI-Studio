---
tags:
  - technical
  - music-video
  - audio
  - ffmpeg
  - platform
aliases:
  - Music video platform workflows
date: 2026-12-19
type: synthesis
cssclasses:
  - technical-guide
---

# Music-Video Platform Workflows: Delivery Specs, Chapters & Beat-Snapped Cuts

Second research pass (companion to
[[ai-video-editing-scene-detection-december-2026]]): workflows that cut
across audio mastering, export, and edit tooling. Sources: platform docs
and measured-behavior writeups (Post Flow export-settings guide, Clyper,
Level Rebel spec tables, Tools for Film aspect-ratio guide), plus
music-video workflow skills (PopNow, Soundverse, Muvora, agskills
music-video-production, muvid lyricvid, AutoFlip reframing research).

## What the research converged on

### 1. Loudness is a delivery spec, not a mix decision

- **Streaming family (YouTube, TikTok, Reels, Shorts): -14 LUFS integrated,
  -1 dBTP true peak.** YouTube only attenuates toward -14; a hotter file
  loses punch to gain reduction, a quieter file plays back as-is. TikTok
  and Reels publish no target but share the same working standard.
- **Broadcast is a different master:** -24 LKFS (ATSC A/85 US) or -23 LUFS
  (EBU R128 EU) at -2/-1 dBTP, ProRes/MXF, closed captions. A -14 LUFS
  streaming master **fails broadcast QC** — it must be re-mastered, not
  re-exported.
- **Spotify Canvas** is a 3–8 s visual loop, not a video export — no
  loudness target at all.
- Container rules that actually cause rejection: MP4 moov-at-front
  (faststart), H.264 High, AAC-LC 48 kHz; vertical/square <3 min on YouTube
  routes to Shorts automatically.

### 2. Chapters are free metadata — if you respect YouTube's rules

First chapter at 0:00, minimum 3 chapters, each >= 10 s. Section
detection (already in `audio_analysis`) maps directly; sub-10 s sections
fold forward into the previous chapter.

### 3. Cut on musical reasons, detect on visual ones

The recurring pro advice: scene detection finds *where* the shot changes;
the beat grid decides *when* the cut lands. Downbeats, phrase starts, and
section boundaries beat mechanical every-beat cutting ("flattens the song
into a metronome"). Section-aware density: ballads 4–8 beats/shot, verses
2–4, choruses 1–2, drops half-beat stutters used once or twice.

### 4. Pre-production artifacts that pay off

- **Song map first**: sections + tempo + downbeats + energy before any
  shot list. Bar math: 4/4 bar = 240/BPM seconds.
- **Shot list as a table**: timecode range, bars, framing, camera move,
  sync requirement, take status. This platform's storyboards/shot-manifest
  flow already matches.
- **Generate half a bar extra** at each end of a shot so cuts land on
  the beat in the edit, not in the generator.
- **Auto-reframe honesty**: true subject-tracked reframing needs CV
  (MediaPipe face/pose or YOLO-seg + tracking — AutoFlip, auto-vertical-
  reframe). Cheap center-crop (what `export_matrix` does) is fine for
  centered subjects; per-scene crop windows without subject detection add
  nothing. Documented as future work, not faked.

## What we implemented

- **`services/platform_specs.py`** — the spec table: youtube,
  youtube_shorts, tiktok, instagram_reels, instagram_feed,
  spotify_canvas, broadcast_us, broadcast_eu with lufs/tp/resolution/
  container/notes.
- **`GET /api/media/platform-specs`** — the table for any client.
- **`POST /api/media/loudness-check`** — measure LUFS/true-peak vs a
  platform target; `passed` = within 1 LU and under the peak ceiling.
- **`POST /api/media/normalize`** — render a `<stem>_<platform>_norm.mp4`
  copy at the platform's loudnorm target. Uses the go-media `normalize`
  job (now with configurable `lufs`/`tp` fields) with a local ffmpeg
  loudnorm fallback.
- **`GET /api/audio/chapters/{filename}`** — YouTube-rule chapters from
  cached audio analysis (>=3 chapters, >=10 s each, 0:00 start, short
  sections folded forward). Never triggers analysis — cache only.
- **Beat-snapped cut points** — `POST /api/media/edit-analysis` accepts
  optional `beat_times`; `snap_cut_points` moves each scene cut to the
  nearest beat within ±0.75 s and returns `snapped_cut_points` alongside
  the detected `cut_points`.

## Verified live

- `platform-specs`: 8 presets served.
- `loudness-check` on a test clip: -21.8 LUFS vs -14 target → `passed:
  false`, delta -7.8 LU. After `normalize`: -14.0 LUFS, TP -5.6 →
  `passed: true`.
- `chapters` on an analyzed track: 7 sections → 4 valid YouTube chapters
  (brides folded forward correctly).
- `edit-analysis` + beat grid: cuts 47.917/79.875/... snapped to
  48.0/80.0/112.0/... on a 0.5 s grid.

## Follow-up: both deferred items shipped (same day)

- **Auto chapters for videos** — `POST /api/media/video-chapters` extracts
  the audio track to a temp `.m4a` (`video_import.extract_audio`), runs the
  full `AudioAnalyzer` + `_build_analysis_result` DSP chain on it, then folds
  sections through `_sections_to_chapters` (moved into `audio_analysis.py`
  so both the audio and media APIs share it — no api→api import). Verified:
  239 s phonk video → 7 sections → 3 valid YouTube chapters.
- **Subject-tracked reframe** — `services/face_reframe.py` +
  `POST /api/media/reframe`. Scene boundaries come from `edit_analysis`
  (uniform 5 s windows as fallback), one midpoint frame per segment goes
  through insightface `buffalo_l` (SCRDF detector, CPUExecutionProvider,
  reusing the LatentSync model pack at
  `LatentSync/checkpoints/auxiliary` — insightface wants `root` such that
  `root/models/buffalo_l` exists), the largest face sets a smoothed crop-x
  (EMA α=0.6, hold-last when no face), and one ffmpeg `filter_complex`
  pass does trim+crop+scale+concat per segment with the source audio
  mapped. Aspects: `vertical` 9:16, `portrait4x5`, `square`, `widescreen`;
  output long side fixed at 1920 px. `dry_run=true` returns the plan
  (segment count, face coverage) without encoding. Verified: 1080p →
  1920×1920 square with audio, ~10 s render on a 10 s clip.

Honest limits, documented in the module docstring: framing is scene-level
(one crop position per scene segment, sampled at the midpoint) — faces
entering mid-scene are not tracked. Dense per-frame tracking is a separate
CV pass, not an ffmpeg filter graph.

New dependency: `insightface` in the `nma-studio-cuda` backend env (was
only in user-site Python). buffalo_l weights already on disk — no download.

## Deliberately not built

- Broadcast QC package (captions, MXF, loudness *range* metering) —
  specs are in the table; the render path is a separate deliverable.
- Dense per-frame subject tracking — the reframe above is scene-level;
  per-frame would need a tracked-crop filter or per-frame crop decisions
  rendered segment-by-segment.
