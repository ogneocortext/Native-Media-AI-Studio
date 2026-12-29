---
tags:
  - research
aliases:
  - MiniMax Music 3.0
cssclasses:
  - research-guide
date: 2026-12-29
type: source
---

> [!info] Purpose
> The platform card for MiniMax Music 3.0: caption anatomy, the web
> route's real controls, and field notes. Companion to
> `music-prompt-platforms.json` (the synced platform spec) and the
> Suno / Lyria brief libraries. Distilled from MiniMax's official
> model repo and prompt guide, the official caption-rewriter skill
> and its template corpus, and the owner's December 2026 field runs
> (private study; nothing here is copied source text). Filed
> 2026-12-29 (T-MUS-13) after a transfer scan of the official repo
> and community tooling found the card missing.

---

## What it is

- End-to-end song model from MiniMax: one Structured Caption plus a
  lyrics sheet produces a complete song with vocals, up to 5 minutes
  in a single pass. Architecture per the official model repo: an 8B
  global LLM for long-range structure, a 0.6B local LLM for
  frame-level acoustic detail, flow-matching synthesis.
- The owner's route is the MiniMax Audio web app (minimax.io/audio):
  Styles box (2,000 chars), Lyrics box (3,500 chars), Instrumental
  switch, Quantity 1-3, 300 credits per track on the owner's account,
  MP3 at 256 kbps only — no WAV, stems, or editing on this surface.
  Song Reference upload is members-only. There is no duration, key,
  or tempo control; those live inside the caption text.
- The hosted music APIs closed to new users on 2026-08-20 and the
  free variants were discontinued; the open weights (about 57 GB,
  BF16-native) are served via SGLang-Omni on CUDA servers. Older
  API-era material (lyrics_optimizer, audio_setting, --avoid) does
  not describe any surface the owner can use.

## The caption: three sections, fixed sub-fields

The official template corpus (1,000 reference captions in the model
repo) does not write free prose under the three headings. Every
sampled template uses the same labelled sub-fields, one per line:

- **Global Metadata:** `Basic Attributes:` (genre plus the tempo/key
  sentence, format `bpm is N. key is K, and scale is minor.`),
  `Global Emotional Progression:`, `Application Scenarios & Imagery:`,
  `Sonics & Production Profile:`
- **Vocal Details:** `Vocal Gender & Timbre:`, `Vocal Style:`,
  `Harmony/Backing Vocals:`, `Vocal FX:`
- **Arrangement:** `Instrument Lifecycle Description
  (Primary/Secondary Layering):`, `Groove & Foundation Progression:`,
  `Embellishments, Textures & Spatial FX:`

These labels are the model's training-aligned caption anatomy; use
them verbatim rather than inventing field names.

**Sizing caveat:** full corpus captions run about 570-600 words
(3,500-4,000 characters) — sized for the API/self-host prompt budget,
NOT the web Styles box's 2,000 characters. Any corpus template used
as a preset on the web route needs a compressed variant that keeps
the sub-field labels and cuts prose.

**Instrumental rule:** Vocal Details still exists for instrumental
pieces — state that the piece is instrumental and name the instrument
or texture carrying the lead melodic role. Always decide what leads
the track.

**No exclude mechanism exists on any surface.** There is no negative
or exclude parameter in the web app, the API schemas, or the official
skill. Exclusions are brief-level constraints: the caption honors
them by omission and positive phrasing. Never emit an exclude field
for this platform.

## Performance formulas (official prompt guide)

- **Instrument + Role + Performance:** name what plays, what job it
  does, and how it is played. Music 3 specifically recognizes slides,
  legato, staccato, and palm-muted as performance words.
- **Voice + Tone + Delivery + Emotion:** build vocal lines from those
  four dimensions rather than a bare voice label. The guide's warning
  is empirical: the rewriter's default "restrained vocal effects"
  phrasing produced the same clean dry voice across a large community
  sample — name concrete vocal effects (or explicitly raw, unprocessed
  delivery) to get a different voice.
- **Style construction:** one primary genre plus one or two supporting
  influences beats a stacked genre list. Structure arc: Introduce,
  Build, Release, Contrast, Resolve.

## Lyrics on this platform

- Canonical section tags (official guide + web research): [Intro],
  [Verse], [Pre-Chorus], [Chorus], [Post-Chorus], [Interlude],
  [Bridge], [Hook], [Build Up], [Solo], [Instrumental], [Outro].
  One tag per line; text on the same line as a tag is dropped.
- Arrangement, vocal, and mood direction belongs on its own lines
  under a section tag, as section content distinct from sung lines —
  the official skill preserves such tag-attached instructions into
  the Arrangement.
- Everything in the lyrics field is sung. Keep production notes out
  of lyric lines.
- Community rule of thumb (single-source, labeled as such): keep
  lines short, roughly 6-12 syllables; the official guide corroborates
  the direction (shorten long lines, keep nearby lines similar in
  length) without the numeric range.
- Requested duration is a ceiling, not a promise: the model ends the
  song itself. A local-deployment report had a 300-second request
  yield about 185 seconds. Lyric volume drives actual length; more
  sections for a longer song, fewer for a shorter one.
- Non-English lyrics are a known weak surface: a December 2026
  benchmark measured lyric-word accuracy at Japanese 86, English 77,
  Hindi 50, Spanish 34, Mandarin 31, French 10. Only English and
  Mandarin are officially documented.

## Duets and casting

- Two lead singers maximum in normal practice, labelled Singer A and
  Singer B only. Assign singers by section type and trade whole
  sections, never lines; repeat the singer label in every section
  they sing. Backing and harmonies are "self-harmonies of Singer A
  only," described in Vocal Details — parenthetical backing lines in
  the lyrics are contested between sources, so treat them as a
  review item, not a default.

## Failure fixes (official guide mapping)

- Parts of the brief ignored: cut competing details; order essentials
  first (Style, Mood, Key Sounds, Focus).
- Vocals wrong: change tone and delivery only, nothing else.
- Chorus does not lift: state explicitly what changes in the chorus.
- Too busy: reduce instrument count and restate each one's role.
- Flat overall: add section development.
- Sections feel disconnected: keep recurring anchors (vocal
  character, core instrument, motif, emotional direction).
- Generic result: add a scene or purpose to the brief.
- Iteration rule: one problem, one change, one new test. When vocals
  garble, write a fuller caption; when the model invents vocals,
  reduce lyric volume; it sometimes adds an unwritten chorus —
  re-roll rather than fight it. Fill outro lines and end on an
  open-vowel word.

## Corpus coverage (sets expectations)

The official 1,000-template corpus contains zero phonk and zero
Memphis material. Its hip-hop family (74 cards) runs dark-trap at
128-167 BPM written double-time over half-time grooves with
distorted-808 anchors, and it holds exactly one true synthwave
template. For Memphis phonk work the owner's house briefs remain the
authority; the corpus cannot anchor that caption.

## Hardware note (local route)

Local Music 3 is not viable on the owner's GTX 1070 Ti, for three
independent reasons: the fast community path uses NVFP4, a
Blackwell-only format; the INT8-convrot checkpoints need INT8 tensor
kernels that start at Turing; and the model is BF16-native, which
Pascal does not support. Recheck only if a 12-16 GB Turing-or-newer
card from the GPU buy box lands (INT8 path); NVFP4 specifically
requires Blackwell.

## Provenance

- Official model repo and caption-rewriter skill (SKILL.md,
  genre-router, template corpus), MiniMax-AI/MiniMax-Music3, read
  2026-12-29.
- MiniMax's official blog prompt guide (minimax-music.com), verified
  first-hand 2026-12-29 via the transfer scan.
- Community parameters and web-surface facts: the December 2026
  research pass behind `music-prompt-platforms.json` and the owner's
  own account (9,400 credits, 300 per track, MP3 256 only).
- Full scan with per-item sourcing lives in the manager's research
  notes (minimax-transfer-scan, 2026-12-29), outside this repo.
- Deliberately excluded: MuAPI-based tooling (paid middleman; its
  model notes describe the wrapper, not the model) and one
  community catalog whose 21 prompt entries are all self-marked
  untested. An unverified `##` energy-lift lyric marker from that
  same source is an A/B candidate only and is not recorded here as
  fact.

## Related

- [[ai-music-video-platforms-2026|ai-music-video-platforms-2026]] :see-also
- [[music-video-platform-workflows-december-2026|music-video-platform-workflows-december-2026]] :see-also
- [[youtube-optimization|youtube-optimization]] :see-also
