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
> The platform card for MiniMax Music 3.0 **as the owner uses it**:
> the web app's real controls, his own settled style and lyric
> formats, and the rules he earned in his Perplexity sessions
> (2025-09 to 2026-09, archive read in full 2026-12-29). Companion
> to `music-prompt-platforms.json` (the synced platform spec) and
> the Suno / Lyria brief libraries. Filed 2026-12-29 (T-MUS-13) from
> the official model repo and prompt guide; **rewritten the same
> day (T-MUS-18)** after the owner ruled that builder changes target
> the web app, not the API, and the archive read replaced the
> API-derived format with his own. The API-era caption schema that
> the first version of this card carried is recorded below as a
> correction, not as guidance.

---

## What it is

- End-to-end song model from MiniMax: one style text plus a lyrics
  sheet produces a complete song with vocals, up to 5 minutes in a
  single pass.
- The owner's route is the MiniMax Audio web app (minimax.io/audio):
  Styles box (2,000 chars), Lyrics box (3,500 chars), Instrumental
  switch (ON ignores the lyrics box entirely), Quantity 1-3, 300
  credits per track on the owner's account, MP3 at 256 kbps only --
  no WAV, stems, or editing on this surface. Song Reference upload
  is members-only. There is no duration, key, or tempo control in
  the UI; those live inside the style text. Put the versioned song
  title in the Song Name field at generation (the workbench rule:
  name it when you make it, not after).
- The hosted music APIs closed to new users on 2026-08-20 and the
  free variants were discontinued; the open weights (about 57 GB,
  BF16-native) are served via SGLang-Omni on CUDA servers. API-era
  material (the Structured Caption, lyrics_optimizer, audio_setting,
  --avoid) does not describe any surface the owner can use, and the
  API's caption format does not transfer to the web app by default
  (owner ruling, 2026-12-29).

## The style text: the owner's format

Settled by the owner in his own sessions, not by the API guide:

- **Shape A (default):** short labelled lines in this exact order --
  Genre: / Mood: / Tempo: / Key: / Instruments: / Vocals: /
  Production: -- each label carrying dense concrete prose. This is
  the format of his liked phonk tracks (Chips & Chains, Machine
  Genesis, From the Plague), all at 140 BPM in a named minor key.
  He settled the argument himself on 2026-05-14, correcting his
  assistant twice in one thread: "structured tags is what i need,
  your initial assumption is incorrect."
- **Shape B (accepted alternate):** one dense prose paragraph --
  genre and singer first, instruments and production named, tempo
  and key stated as numbers mid-flow (his Cold Coffee, New Ground
  and the Evolution Machine remake).
- **Density is the quality lever.** His working style texts run
  1,750-2,000 characters: named gear, frequencies, where elements
  sit in the mix, the singer described like a person. Thin briefs
  (the 803-character Let It Burn brief, 2026-12-29) are what
  produced his slow, dull takes. State tempo and key as numbers.
- **The split he ruled (2026-05-14):** the style text focuses on
  sound production; the lyrics focus on the vocal performance.
- Cast the vocal specifically in every song. Four songs in a row on
  the same vocalist is what pushed him to duet casting (2026-07-26);
  a bare voice category is not a casting.

**Correction -- the Structured Caption is not the web format.** The
first version of this card (T-MUS-13, hours old) taught the API
corpus's three-heading caption ([Global Metadata] / [Vocal Details]
/ [Arrangement] with fixed sub-fields). The owner's library refutes
it for his route: of 139 tracks, exactly 4 carry the caption format
-- Let It Burn V2.3/V2.4 and Unchanged V1/V1.2 -- and those are the
tracks he judged terrible. None of his 21 liked tracks uses it or
any of its sub-field labels. The corpus facts below stay on record
because they explain where the format came from; they do not make
it his format.

## Lyrics on this platform

- **Sung words only (owner rule, 2026-04-26).** The lyrics box
  holds only words that get sung. Production cues, sound
  descriptions, and role labels come OUT of the lyrics -- the model
  sings them (his April session: a take sang "(hazy synth swell...
  sub bass pulses in)" and its own MC direction line). Parentheses
  hold only short singable ad-libs. Directions live in the style
  text.
- **No production vocabulary in lyric lines (owner rule,
  2026-06-20):** no 808s, cowbells, BPM, sidechain -- the words of
  the studio stay out of the song's mouth.
- **Fill the sheet.** His working sheets run 2,800-3,500 characters
  against the 3,500 box. The song ends when the words run out: his
  ~1,000-character Let It Burn set 3 rendered 2:15-2:29 while fuller
  sheets filled their songs. A short sheet is a short song by
  arithmetic, not by taste.
- Section tags: [Intro], [Verse], [Pre-Chorus], [Chorus],
  [Post-Chorus], [Interlude], [Bridge], [Hook], [Build Up],
  [Solo], [Instrumental], [Outro]. One tag per line.
- Requested duration is a ceiling, not a promise: the model ends
  the song itself. Lyric volume drives actual length.
- Non-English lyrics are a known weak surface: a December 2026
  benchmark measured lyric-word accuracy at Japanese 86, English
  77, Hindi 50, Spanish 34, Mandarin 31, French 10. Only English
  and Mandarin are officially documented.

## Duets and casting

- Duet casting is his fix for same-vocalist fatigue (2026-07-26):
  split the song between two described voices (his Code in the Dark
  (feat. AI): male MC on the verses, female vocalist on the drops).
- Open question in his own history: his April rule says role labels
  inside the lyrics get sung, while Perplexity's July duet research
  recommended labelling vocalists per section. Until he rules on
  it, casting lives in the style text and lyrics carry no labels.

## Working the loop (his sessions, not a manual)

- Fixes happen on the text, in the open, one correction at a time,
  exactly the correction he gives. Bad takes get a full replacement
  sheet in the same pass, not a patch list.
- A song that fails two or three generations gets restarted as a
  different song (new name, new angle), not repaired across
  engines. "Weights & Biases" died twice in March 2026 and came
  back as a different song; Let It Burn went nine rounds across
  four engines in December 2026 and he parked it.
- Character counts are stated and honored: when he says fit the
  box, the reply counts (his May thread: 2,490 admitted, trimmed
  to 1,991).
- Generation is the last step of a text loop, not the first: the
  sheet he approved is the sheet that fires.

## Corpus coverage (sets expectations)

The official 1,000-template corpus contains zero phonk and zero
Memphis material. Its hip-hop family (74 cards) runs dark-trap at
128-167 BPM written double-time over half-time grooves with
distorted-808 anchors, and it holds exactly one true synthwave
template. For Memphis phonk work the owner's house briefs remain
the authority; the corpus cannot anchor the format.

## Hardware note (local route)

Local Music 3 is not viable on the owner's GTX 1070 Ti, for three
independent reasons: the fast community path uses NVFP4, a
Blackwell-only format; the INT8-convrot checkpoints need INT8
tensor kernels that start at Turing; and the model is BF16-native,
which Pascal does not support. Recheck only if a 12-16 GB
Turing-or-newer card from the GPU buy box lands (INT8 path);
NVFP4 specifically requires Blackwell.

## Provenance

- The owner's Perplexity archive (1,025 conversations, exported
  2026-12-17), song threads read in full 2026-12-29: 2026-03-21
  (first MiniMax session), 2026-04-26 (the sung-words rule),
  2026-05-14 (his format ruling; origin of The Other Side of Now /
  Evolution Machine / Machine Genesis), 2026-06-20 (production
  terms out of lyrics), 2026-07-26 (Music 3.0, duet casting).
- The owner's MiniMax library, read 2026-12-29: 139 tracks, 21
  liked, full Styles text of every liked track; the 4 caption
  tracks identified by name.
- Official model repo and caption-rewriter skill (SKILL.md,
  genre-router, template corpus), MiniMax-AI/MiniMax-Music3, read
  2026-12-29 -- the source of the caption schema this card no
  longer teaches, kept here so the correction stays traceable.
- Community parameters and web-surface facts: the December 2026
  research pass behind `music-prompt-platforms.json` and the
  owner's own account (300 credits per track, MP3 256 only).
- Deliberately excluded: MuAPI-based tooling (paid middleman; its
  model notes describe the wrapper, not the model) and one
  community catalog whose 21 prompt entries are all self-marked
  untested.

## Related

- [[ai-music-video-platforms-2026|ai-music-video-platforms-2026]] :see-also
- [[music-video-platform-workflows-december-2026|music-video-platform-workflows-december-2026]] :see-also
- [[youtube-optimization|youtube-optimization]] :see-also
