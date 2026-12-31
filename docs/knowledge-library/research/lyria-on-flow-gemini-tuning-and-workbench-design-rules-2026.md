---
tags:
  - research
aliases:
  - Lyria Flow prompting
cssclasses:
  - research-guide
date: 2026-12-31
type: source
---

> [!info] Purpose
> The platform card for Lyria on Flow (Flow Music) **as the owner uses it**:
> how the engine actually reads a brief, the brief shape that works, and the
> rules for building and checking Lyria briefs in the Music Prompts workbench.
> Filed 2026-12-31 (T-MUS-20) from two Gemini consults run 2026-12-30 at the
> owner's direction (Grok, the standing tuning consultant, was rate-limited
> that evening): a song-brief tuning for "Put It In The Library" and a
> tool-design consult for the workbench rebuild. Companion to the
> [[lyria-3.5-brief-library-README|Lyria 3.5 brief library]] (sentence-level
> building blocks) and the MiniMax / HappyShrimp platform cards.
>
> **Evidence grade: consult + partially verified.** The brief shape below is
> verified against the owner's approved "Put It In The Library" brief and the
> rebuilt workbench assembler (which reproduces that brief exactly). The
> field, preflight, and workflow rules are Gemini's design guidance, not yet
> exercised across a run of Flow batches; treat them as the working rules
> until the owner's own batches confirm or correct them.

---

## What Lyria obeys, and what it flattens

Lyria is literal about numbers and structure but tries to obey everything in
the brief, so an over-specified brief gets flattened into a generic loop.

**It obeys reliably:**

- Genre plus era anchor, BPM, key, and duration, stated once at the top.
- Section structure and approximate section order.
- Vocal type and delivery.
- Dominant instruments and their roles.
- A named call-and-response word.

**It ignores or flattens:**

- Exact bar-level events and per-bar choreography.
- Precise mix numbers (dB levels, reverb seconds); Flow has no such controls.
- Spelled-out drum programming; it has a genre backbeat prior, and spelling
  the pattern out makes the result rigid.
- Mood adjectives in bulk; it averages them into a flat mood.
- Negations; they flatten or invert. State positively what is in the track.

**Drift fix: repetition of the anchor, not more detail.** If takes land under
the target tempo, add a tempo-lock line (see Assembly rules), do not add
instructions.

## The brief shape

Labelled paragraphs, in this fixed order, every time:

1. **Numbers line** — genre, BPM, key, time signature, duration, each stated
   once. Verified form: `Funk rap, 110 BPM, G major, 4/4, 2 minutes 30 seconds.`
2. **Lead vocal** — register, timbre, delivery as one named singer.
3. **Hook vocal** — the hook as its own block, with the hook line (8 words or
   fewer).
4. **Structure** — one sentence of section names in order, every occurrence
   listed, no bar counts, no "x2".
5. **Instruments** — by role (Rhythm / Bass / Harmony / Colour), names only,
   no per-instrument parts.
6. **Arrangement** — one contrast rule (for example: verses are bass, drums,
   and rap only; hooks add guitar, piano, claps, brass, and the chant).
7. **Call and response** — only when used; the answer word is the one literal
   lyric token that belongs in a brief.
8. **Mix** — effect words only (bright, punchy, tight; vocal forward and dry;
   very short reverb, no wash). No numbers of any kind.

Total length target: **120-180 words.** Under 100, anchors are probably
missing; over 200, something has crept in that should have been cut.

**Open divergence, owner's call:** the tool-design consult puts genre inside
the Lead vocal paragraph and keeps the numbers line purely numeric. The
song-brief tuning of the same evening, and the owner's approved brief, put
genre in the numbers line. The workbench keeps the verified numbers-line
shape. This card records both; the numbers-line form governs until the owner
rules otherwise.

## Form fields (workbench, Lyria side)

Fewer, more constrained fields beat free text:

- **Tempo:** numeric only. No ranges, no feel words, no second tempo.
- **Key:** one key from a fixed list. No progressions, no modulations.
- **Duration:** one target length from fixed choices. Never a bar count.
- **Genre:** single-select, one label. A second genre word goes in
  Instruments, not here.
- **Lead vocal:** structured sub-fields (register / timbre / delivery), one
  choice each. Never a singer name or a celebrity comparison.
- **Hook vocal:** the same sub-fields plus the hook line, max ~8 words.
- **Structure:** an ordered checklist of section names, stored as an ordered
  list.
- **Instruments:** role-based multi-select, max 5 total, max 1 per role
  except Rhythm (max 2). Names only.
- **Arrangement:** one choice from fixed energy shapes (Sparse to Full,
  Builds Steadily, Full Throughout, Drops to Sparse in Bridge).
- **Call-and-response:** toggle plus one short pattern. Off means the block
  is omitted entirely, never written as a negation.
- **Mix:** 2-4 effect words from a fixed list (Warm, Spacious, Dry, Punchy,
  Airy, Intimate, Wide, Vintage). The form rejects numbers here.

**Kept away from Lyria output:** mood adjectives (carried instead by genre,
vocal timbre/delivery, and arrangement); per-instrument detail; exclude /
negative styles; theme or story prose (if it reduces to the hook line, it
lives there); reference tracks and artist names. **Language** stays in the
form but reaches the brief only when it changes the vocal, once, inside Lead
vocal as "sung in [language]", never as its own line, never with a dialect
note, and never for instrumental briefs.

## Assembly rules

- Fixed paragraph order (above). No reordering, no extra paragraphs.
- Each anchor stated exactly once: tempo, key, duration in the numbers line;
  hook line in Hook vocal only; instrument names in Instruments only. A
  second statement reads as a correction or contradiction and starts drift.
- **Tempo-lock:** a toggle, default ON for vocal briefs, OFF for
  instrumental ones. ON repeats the tempo once inside the Hook vocal block
  ("at [N] BPM") and nowhere else.
- **Instrumental briefs:** Lead vocal and Hook vocal blocks are omitted
  entirely (their absence is the signal; never write a "none" paragraph).
  Genre moves to the start of the Instruments block. Arrangement stays a
  full block; it is the main energy control.
- The assembler shows a live word count and never silently truncates.

## Preflight checks (on the assembled brief)

Drift checks are blocking; flattening checks are prominent.

**Drift — anchors missing, buried, or contradicted:**

- Numbers line missing or not first.
- Tempo stated more than twice, or more than once with tempo-lock OFF.
- Key repeated after the numbers line.
- Two different tempos, keys, or durations anywhere.
- Vocal brief with no hook line.
- Genre missing, or appearing in two blocks.
- Structure containing numbers, "x2", "bars", or line breaks instead of one
  clean sentence.

**Flattening — choreography, numeric mix, overload:**

- Bar-level choreography: "bar", "bars", "measure", timestamps, "on beat",
  a section name followed by a verb phrase.
- Numeric mix instructions: dB, Hz, kHz, %, ratio, ms, reverb seconds,
  "pan", or any number in the Mix block.
- Negation language: "no ", "not ", "without", "avoid", "never", "exclude".
- Over 200 words.
- More than 8 adjectives total, or more than 3 in one block.
- Per-instrument verbs: an instrument name followed within a few words by
  plays / arpeggiates / strums / pulses / drives / soars.
- Reference comparisons: "like", "in the style of", "similar to", or an
  artist name.

These sit alongside the workbench's existing Lyria checks (Lyrics: prefix,
timeline marks, long-word warning) and all shared lyric scans.

## Workflow in Flow

- **Fire 3-4 takes with the exact brief; do not tweak between takes.**
  Compare takes, not prompts. A fault in 2 of 3 takes is a brief problem; a
  fault in 1 of 3 is engine variance, so regenerate that take instead of
  rewriting the brief.
- **Briefs are versioned and freeze per batch.** The exact assembled text,
  the form values behind it, and the version number are stored read-only
  once a batch starts. Editing a field creates a new version and a new
  batch.
- **Change one thing per batch**, diagnosed by fault:
  - *Tempo wrong:* change the BPM number only, in 2-4 BPM steps. Drifting by
    the chorus means tempo-lock ON or a stray tempo repeat, never a BPM
    raise to compensate.
  - *Key wrong:* check duplicates first, then change key only. A right key
    with a wrong sound is a genre or instruments problem, not a key problem.
  - *Energy wrong:* Arrangement first, then Instruments by role. Never
    change tempo or key to fix energy.
  - *Vocal wrong:* one vocal sub-field at a time. A hook that will not land
    gets shortened, not repeated more.
- **Log every batch against its brief version:** date, take identifiers in
  order, per-take outcome (Kept / Discarded plus a one-line note), a batch
  verdict (Keep / Iterate / Discard) with a reason (Tempo / Key / Energy /
  Vocal / Other), and the single next change. Warn before re-running a
  version that already carries a Discard verdict with no change.

## Related

- [[lyria-3.5-brief-library-README|Lyria 3.5 brief library]] :see-also
- [[minimax-music-3-platform-2026|MiniMax Music 3.0 platform card]] :see-also
- [[artist-study-bbno-flow-and-production-craft-for-prompting-2026|bbno$ artist study]] :see-also
