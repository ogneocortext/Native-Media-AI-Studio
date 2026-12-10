---
tags:
  - creative
aliases:
  - Songwriting for AI Engines 2026
cssclasses:
  - creative-guide
date: 2026-12-08
type: synthesis
---

# Songwriting for AI Engines — Translating Craft into Engine Vocabularies

> [!info] Purpose
> The craft articles teach how a song works; this document teaches
> how to *say* it to the engines this house actually fires. Every
> rule in [[songwriting-craft-structure-hook-lyric-melody-energy-2026]]
> and [[genre-writing-craft-phonk-synthwave-dubstep-trance-blues-and-rnb-soul-2026]]
> is engine-neutral. No engine accepts engine-neutral instructions.
> This is the adapter layer: each craft decision, re-expressed in
> the control vocabulary of Suno v6-mini, HappyShrimp V1.1,
> ACE-Step 1.5, and MiniMax conversions.

---

## Overview

**The translation principle (owner rule): work within each model's
own tag/caption vocabulary; outside craft helps only where it
translates into that vocabulary.** A direction the engine has no
word for is not a weaker direction — it is no direction at all, and
on Suno it is worse than nothing, because unrecognized text in the
lyrics field gets sung. The corollary: the same song is four
different documents, one per engine. What travels unchanged is the
lyric set itself — the words are the constant, and the cross-engine
A/B control depends on them staying constant (the HappyShrimp
platform card's studio rule: same lyric set + same brief intent,
each platform's render records its own prompt). Everything around
the words — tags, prose, caption — is rewritten per engine, every
time.

The four control surfaces are fundamentally different:

| Engine | You write | It hears | It cannot hear |
| --- | --- | --- | --- |
| Suno v6-mini | A style field (comma descriptors) + a lyrics field (lyrics + bracketed metatags) | Tonal palette from the style field; structure and delivery from metatags | Numbers as specs, negation, a prose roadmap in the style field |
| HappyShrimp V1.1 | One prose brief (up to 5,000 chars) + a lyrics mode | Situation, genre, voice, instruments, tempo, arc — as sentences | Tag strings; the platform card's rule is never paste one |
| ACE-Step 1.5 (local) | A style caption (1-2000 chars) + section-tagged lyrics (1-10000 chars) | Descriptive prose, with BPM and key stated inside the text | Numeric tempo/key/duration parameters — none exist |
| MiniMax | A proven Suno song, as conversion source | The song being converted | A from-scratch brief — that route is closed in this house |

Method note: every engine claim below traces to the Suno v6
style-tag library ([[suno-v6-style-tags-README]] and its JSON),
the HappyShrimp platform card ([[happyshrimp-platform-2026]]), the
ACE-Step agent-drive doc ([[acestep-agent-drive-2026]]), or a house
Suno package that produced a real song. Where the record is thin,
the text says so instead of filling the gap.

## 1. Suno v6-mini: tags, metatags, and the sung-literal field

### The two fields

Suno gives you exactly two channels, and they do different jobs:

- **The style field is a tonal palette, not a roadmap.** Genre,
  mood, vocal identity, instruments, production color. Structural
  directions buried in it are largely ignored (tag library).
  Mechanics that matter: front-load genre/mood/vocals in the first
  ~200 characters, because word order is weighted; keep descriptors
  to roughly 5-8 — fewer goes generic, more than ~10 starts to
  conflict; conflicting descriptors ("aggressive, peaceful") cancel
  into a bland middle rather than blending. Artist names are
  stripped by policy: decompose the sound (tempo, vocals,
  instruments, production, mood) or use an era descriptor.
- **The lyrics field is the song plus its stage directions.** The
  words are sung; the bracketed metatags are the only non-sung
  channel, and only *recognized* tags work — invented section tags
  are at best ignored and at worst sung as lyrics.

### Dimension by dimension

**Genre identity** goes first in the style field, as descriptors.
Parameterized mood/atmosphere tags exist for the lyrics field and
as local direction: `[Mood: ...]`, `[Atmosphere: ...]` (e.g.
`[Atmosphere: Cyberpunk]`), `[Vibe: Cinematic]`. The word
`cinematic` alone is a documented universal quality modifier —
in the library's 1000+ prompt analysis it consistently elevates
production quality.

**Tempo and energy** are where craft most often dies in
translation, because Suno does not take numbers as specs. The tag
library's measurements: a song tagged 60 BPM delivered at 95.7 BPM;
a set 92 BPM came back at 124. Bracketed BPM in the style field is
explicitly debunked. What works instead:

- **Rhythm nouns** — `double-time driving`, `halftime groove`,
  `breakbeat`, `shuffle`: named drum patterns Suno can interpret,
  far more reliable than tempo adjectives or numbers.
- **Glossary tempo words** — `allegro`, `presto`, `andante`,
  `adagio`, plus `syncopation`, `polyrhythm`, `groove`/`pocket`.
- **Lyric density** — the felt-tempo lever the writer fully
  controls. Suno delivers one steady BPM per song; packed lines
  feel faster, fragmented lines feel slower. "Tempo changes"
  render as arrangement-density changes, never as a moved grid:
  plan one tempo per song and write the *feel* of speed into the
  lines (the Screen Said Wait package, §1.4 below, is built on
  exactly this).
- **Energy tags** — the style descriptor `driving`; the standalone
  tags `[Driving]` and `[Explosive]`; and the production-tested
  section-level family `[Energy: building]`, `[Energy: stripped,
  minimal]`, `[Energy: massive]`, which is how the craft article's
  section-by-section energy curve (§7 there) is actually said.

**Instrumentation** rewards hyper-specific naming over generic
words: `vintage Rhodes` beats "piano"; `gated drums` names an
era-defining kit sound outright. Production vocabulary from the
library: `atmospheric`, `airy`, `lush`, `punchy`, `wide stereo`,
`lo-fi warmth`, `polished radio-ready`, `unpolished room sound`
(use it, or `natural room ambience`, instead of the `raw live
recording` family). The colon-syntax families are HIGH-confidence:
`[Effect: Sidechain]`, `[Effect: Bitcrusher]`, `[Texture: ...]`
(e.g. `[Texture: Grainy]`). Solo placement — the genre article's
solo slot — is a section tag: `[Synth Solo]`, `[Sax Solo]`,
`[Guitar Solo]`, `[Violin Solo]`, `[Piano Solo]`, `[Bass Solo]`,
`[Drum Solo]` (typically 10-25 s), or the parameterized
`[Instrument: solo piano]` placed before a section. Event tags:
`[Bass Drop]`, `[Drum Break]`, `[Strings Rise]`, `[Crescendo]`,
`[Silence]` (a brief moment).

**Vocal character** has reliability tiers, and the tiers are the
translation. HIGH-reliability in the library's testing:
`[Raspy]`, `[Breathy]`, `[Powerful]`, `[Gritty]`, `[Monotone]`,
`[Breathless]`, `[Spoken Word]`, `[Narrator]`, `[Choir]`,
`[Gospel Choir]`, `[Stacked Harmonies]`, `[Backing Vocals]`.
Documented: `[Belted]`, `[Crooning]`, `[Vocal Run]` / `[Melisma]`,
`[Call and Response]`, `[Vocoder]`, `[Distorted Vocals]`,
`[Telephone Effect]`. LOW reliability — often ignored entirely:
`[Falsetto]`, `[Growling]`, `[Yodeling]`; for falsetto the library's
workaround is style-field prose ("natural falsetto, airy high
register, effortless"). Three cautions that override instinct:

- Grit words (`grit`, `gravel`, `rasp`) roughen a saved Voice
  wherever they appear — attach them to instruments, not the vocal
  description, unless the roughening is wanted. And `[Vocal Style:
  gritty]` + high energy + high Weirdness produces screaming even
  with screaming in Exclude Styles.
- A tag can request a device; it cannot ration it. RnB melisma
  discipline (one run per phrase, on the title word, on an open
  vowel) is enforced by how the melody line is written, with
  `[Vocal Run]` / `[Melisma]` only marking where. Blues
  call-and-response maps to `[Call and Response]` plus
  parenthesized backing lines — and the *gaps* the form exists for
  are written into the lyric set itself, not tagged.
- Dual voices are the known weak joint: `[Duet]` alone, `[Voice 1]`
  / `[Voice 2]`, and "dual vocals trading" in the style field are
  ignored or collapse to one timbre; describing two equal vocalists
  makes the model average them into one voice. The tested sweet
  spot is `[Vocal Style: harmonized]`, and a Persona fights vocal
  variation by design — off, for dual-voice attempts.

**Structure** lives only in the lyrics field, as metatags:
`[Verse]`, `[Chorus]`, `[Pre-Chorus]` (a genuine lift — Suno adds
percussion, harmony layers, vocal intensity), `[Post-Chorus]`
(extension or cooldown: chant, vocal chops, instrumental hook),
`[Bridge]` (something NEW: new chords, melody, possibly key),
`[Breakdown]` (something LESS: subtractive, strips drums and/or
bass), `[Build]`, `[Drop]`, `[Interlude]` (a palette cleanser that
neutralizes energy), `[Hook]`. Use `[Instrumental Intro]`, never a
bare `[Intro]` (notoriously unreliable), and `[Instrumental Break]`
over a bare `[Break]`. Parameterized section tags carry function
inside the tag — `[Verse 1: hushed, tense]` (tempo, dynamics, vocal
style, mood, energy) — while narrative labels (`[VERSE 1 — THE
ROOM]`) carry no signal and may be sung.

**Dynamics and endings** translate the craft article's escalation
ladder (§3 there) piece by piece: progressive layer addition ->
`[Energy: ...]` steps between sections, or the documented
texture-contrast style move `sparse verse, dense wall-of-sound
chorus`; the final-chorus key lift -> `[Key Change]` (HIGH); final
chorus doubling -> `[Chorus x2]` or a written-out `[Final
Chorus]`. Ending control: `[End]` is the most reliable single
ending tag (expect 5-15 s of trailing instrumental anyway);
`[Big Finish]` for the grand climactic ending; `[Unresolved
tension]` ends on a suspended chord; `[Fade Out]` when a fade is
truly wanted. **Never `[Stop]`** — Suno vocalizes it; it sings the
word "Stop" instead of stopping. Production testing also prefers
`[Final Verse]` over `[Outro]` where conclusion behavior and long
instrumental tails are a problem.

**Negatives go in the Exclude Styles field, only.** On v6, inline
negation in the style prompt is read as inclusion (the library
marks this VENDOR x2 + COMMUNITY). The one house exception is a
form limitation, not a preference: the v6-mini form usually has no
Exclude field, and the Don't Recommend package (§1.4) appends its
"no ..." list at the END of the style box in that case. Treat that
as the fallback it is.

### The literal rule

v6-mini sings everything in the lyrics field literally. Three
consequences, all house law:

1. **No instruction or preface text in the lyrics box, ever.** It
   will be sung as part of the song. (This is also the Preflight
   rule the ACE-Step drive doc imports for its own lyrics field.)
2. **Production-direction words are lyrics too.** The house
   Preflight scanner flags riddim/brostep vocabulary (wobble,
   growl bass, reese) in lyric sets precisely because, sitting in
   a Suno lyrics field, those words get sung — they belong in the
   style field.
3. **The words themselves are the tempo and density controls**
   (§1.2 above): syllable packing is a style decision made inside
   the lyric set.

### Worked example: Outrun the Dawn (Suno, fired 2026-12-05)

The Gunship-inspired package that produced the keeper. Its style
field:

> synthwave, darksynth, cinematic male lead vocal, analog synth
> arpeggios, gated reverb drums, deep pulsing bassline, soaring
> saxophone solo, VHS tape warmth, neon-noir atmosphere, late
> night desert highway, anthemic chorus, layered harmonies,
> 100 BPM

Mapping it against the genre article's synthwave chapter (§2
there) and the tag library:

| Craft decision | Package text |
| --- | --- |
| Frame chosen first (synthwave/darksynth, slow edge) | `synthwave, darksynth` — genre front-loaded, inside the weighted first ~200 characters |
| Vocal cast like a film role; smooth, inside the synth bed | `cinematic male lead vocal` — `cinematic` is the library's universal quality modifier |
| The arpeggio is the melodic engine; program it first | `analog synth arpeggios` |
| Gated drums are a writing choice | `gated reverb drums` (library: `gated drums`) |
| The bassline is the engine and never sits still | `deep pulsing bassline` |
| The solo slot is the emotional peak (Gunship's sax device) | `soaring saxophone solo` in the style field + a `[Sax Solo]` section tag at the rock-solo position, after verse 2 |
| Period mix color encodes the mood | `VHS tape warmth` (cf. library `lo-fi warmth`) |
| Scene as mood | `neon-noir atmosphere, late night desert highway` (cf. `[Atmosphere: ...]`) |
| Anthemic chorus, stacked voices | `anthemic chorus, layered harmonies` (cf. `[Stacked Harmonies]`) |

In the lyrics field: the spoken cold open is `[Intro, spoken]`
plus three spoken lines — the genre chapter's film-framing device,
riding the parameterized-tag route; the package's own settings
note names its fragility (if the intro gets sung instead of
spoken, regenerate; the library's HIGH-reliability spoken tags are
`[Spoken Word]` and `[Narrator]`). The chorus is pure craft-article
hook design: the title phrase is three words, imperative, and
bookended — doubled at the chorus's open and close. The verses do
the showing (dashboard glow, one headlight long cold, a neon motel
with one letter dead) so the chorus can be pure declaration. The
bridge departs — new image, quieter register — and `[Final
Chorus]` collects the reset, per the craft article's
bridge-as-reset mechanism.

Where the package **bends** the library, honestly noted: `100 BPM`
is a bare number, which the library rates ballpark at best — the
keeper measured 99 BPM (genre article house note), so the ballpark
landed this time; that is luck ratified, not a method. The string
carries 13 descriptors against the library's 5-8 guidance. And the
closer is a bare `[Outro]`, where the library's production testing
prefers `[Final Verse]` discipline against long tails. The package
is a proven take, not a template.

A second, smaller data point — A Year in Sixty Days (V1 package,
2026-11-19): its style field is written as prose sentences rather
than a comma stack ("female alto vocal with real range and life,
a smile you can hear in the voice"), its tempo hedged as "about
100 BPM", and its lyrics use plain section tags only. Its final
chorus rewrites several lines, past the craft article's
one-changed-word allowance for final choruses — recorded here as
the package as fired, not endorsed as method. And the same song
family's instrumental variant makes the opposite point: on the
current interface there is no instrumental toggle, so the
instrumental package's lyrics field is simply **empty** —
instrumental is an absence, not a tag.

The Screen Said Wait package (Lyric Set 5, V5.2) is the house
proof for the tempo doctrine: its style field is built from rhythm
nouns and weight words — `breakbeat`, `double-time drums`,
`driving`, `down-tuned` + `crushing` (the library files those two
as anecdotal, v5-tested, re-test on v6 — the package says the same
on its face) — its Exclude Styles field is used properly
(`screaming, growling vocals, pop, cheerful, ballad`), and its
felt tempo is written into the lyric set: verses packed at 7-10
syllables, hook cells kept short so repetition carries them.

## 2. HappyShrimp V1.1: the same craft as prose

HappyShrimp inverts Suno. One description field (up to 5,000
characters) takes a natural-language brief; the model plans
lyrics, melody, arrangement, and vocals together in a single
pass, and parses professional vocabulary (genre, tempo, key,
instrumentation) *inside prose*. One generation returns two
songs. Every published song carries its recipe — the prompt
behind it — so public tracks double as a prompt-format corpus.

**The recipe** (platform card, from the public guides): Situation
+ Genre + Voice + Instruments + Tempo + Arc, written as prose
sentences — explicitly NOT a comma-separated tag string. Lead
with the human situation; the model derives mood and dynamics
from it. The studio rule (owner, 2026-11-01) is symmetric and
absolute: never paste a Suno tag string into a HappyShrimp brief,
and never carry its prose style into a Suno style field.

Translation moves, craft dimension by dimension:

- **The energy architecture becomes the Arc layer, in sentences.**
  Name the arc explicitly — verse intimate, chorus opens into a
  climax, bridge strips back, final chorus at full power —
  because the default arc is the model's choice, not the brief's.
  This is the craft article's §7 curve, said as narrative instead
  of section tags.
- **Section functions become descriptions of behavior**, not
  labels: what the verse *does* (stays close, withholds), what
  the bridge *does* (strips back, changes the light), in the
  brief's own sentences.
- **Vocal character is a described person, not a tag.** The
  documented house example is the Performance Review re-brief's
  "android-precise vocal" — an identity in three words of prose,
  where Suno would need a metatag and a reliability tier.
- **Tempo is a number, stated in prose — the opposite of Suno.**
  First-party field data: the owner's first run (2026-09-23,
  "Rinse and Repeat", Smart Lyrics) came back "awfully slow."
  The adopted mitigation: state the BPM explicitly in the brief,
  and if a take still drags, raise the stated BPM as the single
  changed variable.

**Smart Lyrics vs. Custom Lyrics** decides whose words survive.
Smart Lyrics: the model writes the words (on the first run the
model-written lyrics were judged good — as exploration, the mode
works). Custom Lyrics: the owner's words, sectioned with bracket
tags such as `[Verse]`, `[Chorus]`, `[Bridge]`, `[Outro]`.
Keeper lyric sets always go in via Custom Lyrics — Smart Lyrics
rewrites the words, which breaks the cross-engine A/B control
that this whole document exists to protect. A third mode,
Instrumental Only, needs no lyric set at all.

**Worked example** (constructed from the platform card's recipe
and the documented 2026-11-07 re-brief of Lyric Set 6,
"Performance Review" — a pivot to progressive trance / melodic
house at 128 BPM with a build/climax arc; not a pasted historical
prompt):

> A night-shift engineer sings to the machine she is about to
> ship, half confession, half performance review. Progressive
> trance with melodic-house warmth at 128 BPM. The voice is
> android-precise — exact diction, level tone, emotion carried
> by the harmony instead of the delivery. Warm add9 piano chords
> and a soft plucked motif over a steady four-on-the-floor
> groove; no supersaw wall. The verse stays intimate and close,
> the pre-chorus gathers parts one at a time, the chorus opens
> into the track's one climax, the bridge strips back to piano
> and voice alone, and the final chorus returns at full power.

Every craft element is present — situation, genre, the described
voice, instruments, the stated tempo, the named arc — and there
is not one tag in it.

**Scarcity is part of the interface.** First-party: 40 credits
per generation (two songs); the owner's reported ceiling is
roughly four songs per day. One generation is therefore the
standard A/B unit against a Suno run of the same lyric set, and
translation must be *finished* before firing — this is not a
surface to iterate on. Version caveat: the owner sees a 1.1 label
in the app, but no public changelog could be verified; the
working rule is to assume the 1.0 contract above and read the
confirm screen before firing (1.1 credit pricing is unverified).

## 3. ACE-Step 1.5: caption and lyrics, agent as planner

The local lane's defining fact is architectural: in this stack,
**the driving agent is the planner.** ACE-Step 1.5 pairs a small
language-model planner with a diffusion renderer, but neither of
the studio's two API surfaces exposes the planner — `/generate`
requires finished `style` + `lyrics`. So on this engine the
translation is not a preliminary step; it is the whole job. The
agent writes what the 0.6B local LM would have drafted, at agent
quality, and the renderer renders it.

**The caption** (`style`, required, 1-2000 chars) is descriptive
prose: genre, instruments, mood, tempo, vocal type. BPM and key
live in the text — there are no numeric tempo/key parameters.
The drive doc's own sample call shows the register:

> Driving synth-pop, 128 BPM, bouncy synth bass, bright plucky
> leads, crisp percussion, playful male vocal

That is a noun-phrase stack — closer to Suno's style field than
to HappyShrimp's sentences — but written as prose, and with the
tempo/key stated inline because the caption is the only place
they can be stated.

**The lyrics** (required, 1-10000 chars) carry full text with
section tags: `[Verse]` / `[Chorus]` / `[Bridge]`. Two limits,
stated plainly. First, the house record documents section tags
only — there are no reliability tiers for ACE-Step metatags, and
Suno's bracket vocabulary (`[Energy: ...]`, `[Raspy]`,
parameterized section tags) must not be imported on the
assumption it transfers; that transfer is unverified. Second,
the literal discipline still applies: the drive doc's agent loop
imports the Suno Preflight rule — no instruction text inside the
lyrics field.

**What the local lane cannot be told:**

- **Duration.** There is no duration parameter; output length is
  a property of the model config (`acestep-v15-sft`). Craft
  decisions about total length — how many sections, how long the
  lyric set runs — must be made in the lyric set itself, not
  requested of the engine. (The drive doc's A3 check owns the
  question of explicit duration control.)
- **Tempo as fact.** A prompt's BPM is intent, not outcome: the
  drive doc's ground-truth pass measured a "locked 140 BPM"
  prompt at 103.4. Any tempo claim about a take comes from the
  studio analyzer, never from the caption that requested it —
  measured over stated, on this engine above all.
- **Suno-grade finish.** Ecosystem coverage is consistent that
  ACE-Step output sits below Suno's; on this hardware a ~75 s
  song takes on the order of 3 minutes (the drive doc's estimate,
  pending its A2 measurement). The lane's value is that it is
  local, private, and unlimited-iteration — a sketchpad, not a
  replacement.

`cfg_scale`, `inference_steps`, and `seed` are render dials, not
songwriting vocabulary; they belong to the take log, not the
translation. The seed is provenance: record the seed the response
echoes with any take that might be kept, or the take cannot be
reproduced.

The craft consequence of the economics: because iteration here
is free and local while Suno credits reset daily and HappyShrimp
generations are scarce, ACE-Step is the natural first render for
a new lyric set — the place to learn whether the structure and
density survive contact with a renderer (drive doc loop: draft,
review, explicit build; agent output is a draft until the owner
accepts it as a track) before the same set is spent on the
scarcer surfaces.

## 4. MiniMax: conversions only

The shortest section, because the house record is a rule, not an
interface contract — no dedicated MiniMax platform card exists in
this library, and this section does not invent one.

**House rule: MiniMax is a conversion bench.** The from-scratch
route is closed by the owner's ear. The keeper pattern is
conversions of proven Suno songs only — a song that already
earned its keep on Suno is handed over for a second performance,
never a fresh brief.

What carries over is the lyric set and the proven song's
identity: the hook, the structure, the words — the things the
Suno run already validated. What is re-rolled is the render: the
conversion is a new performance of the song, with its own voice,
arrangement, and production, not a transfer or a master of the
Suno audio. Judge it the way a cover is judged — same song,
different singer — and keep it only if the new performance earns
its place next to the original.

The one genre-specific data point in the record: the genre
article's phonk house note names phonk as the lane where this
house's engines are strongest — chopped vocals, flat grid-locked
delivery, and low end play to MiniMax's strengths (2026-12-07
genre research). Conversion candidates are therefore strongest
where the source song's virtues are the ones this engine renders
well; a song whose whole value is a Suno-specific vocal texture
is the weakest candidate, because the texture is exactly what a
conversion re-rolls.

## 5. Genre translation table

Each row renders one family's craft signature (from the genre
article) in the three writable vocabularies. The synthwave Suno
cell is the fired Outrun the Dawn package (§1.4) and the dubstep
Suno cell leans on the fired Screen Said Wait levers; the other
strings are constructed from the tag library and the genre
chapters' own terms — starting drafts to be corrected by takes,
not proven prompts.

| Family | Craft signature | Suno v6-mini (style + key tags) | HappyShrimp (prose) | ACE-Step (caption) |
| --- | --- | --- | --- | --- |
| Phonk | Pitched cowbell topline in Phrygian; 808 locked to the riff; the loop is the form; degradation is structural | `drift phonk, Memphis rap, pitched cowbell lead, distorted booming 808 bass, chopped pitched-down vocal chops, halftime groove, lo-fi warmth` + `[Texture: Grainy]` | A Memphis phonk track built on one loop that never develops, only tightens: a pitched cowbell riff carries the melody over a distorted 808 that follows the riff's own notes, chopped pitched-down vocal fragments answering like ghosts, everything hazed with tape wear except the dry, forward drums. | `Drift phonk, pitched 808 cowbell lead, distorted 808 bass, chopped vocal samples, lo-fi tape texture, dark Phrygian minor, half-time drums` |
| Synthwave / outrun / darksynth | The saw lead theme; the bass is the engine and never sits still; the grid never swings; gated drums; form by addition | The Outrun the Dawn string in full, §1.4 — genre front-loaded, `gated reverb drums`, `deep pulsing bassline`, `[Sax Solo]` at the solo slot | Two people driving out of a neon city before sunrise, outrun synthwave at the slow, moody end. A smooth male vocal sits inside the synth bed — analog arpeggios, a pulsing bassline that never sits still, gated drums — while the arrangement builds by addition: pads first, then bass, then the full kit and lead, a saxophone taking the emotional peak where a guitar solo would go. | `Synthwave, 100 BPM, F minor, analog synth arpeggios, deep pulsing bassline, gated reverb drums, bright saw lead, VHS warmth, smooth male vocal` |
| Dubstep family (incl. riddim) | About 140 felt at half time; the drop is the chorus; the bass riff is the melody; riddim: one 2-3 note triplet motif, timbral variation only | `dubstep, halftime groove, breakbeat, crushing reese bass, deep sub bass, driving` + `[Build]`, `[Drop]`, `[Breakdown]` as section tags; wobble/growl/reese vocabulary lives here, in the style field — in the lyrics field it would be sung | A dubstep track at 140 that treats the drop as its chorus: sparse half-time verses leave the pocket after the beat-3 snare empty, the build strips the low end away and leaves a breath of silence, then the drop lands on one composed bass riff — sub holding the root, the moving mid-bass carrying the tune. | `Dubstep, 140 BPM, half-time drums, deep sub bass, wobble bass lead riff, sparse verses, silence before the drop` |
| Trance / melodic house | 138 pocket (progressive 118-134); the two-bar lead motif, stated in the breakdown; exactly one peak; the breakdown is the price of the drop | `uplifting trance, driving, euphoric, lush, supersaw lead, minor key` + `[Energy: building]`, `[Breakdown]`, `[Drop]`; vocal density written into the lyric set (2-4 syllables per bar in verses, a 4-8 syllable hook at the drop) | Melodic house at 128 BPM with a build-and-climax arc: warm add9 chords and a two-bar plucked motif over a steady groove, the breakdown stating the theme quietly on piano before the single peak, one new element at a time and never five at once — patience is the arrangement. | `Melodic trance, 138 BPM, A minor, supersaw lead motif, add9 pads, four-on-the-floor kick, long breakdown, euphoric drop` |
| Blues | 12-bar I-IV-V; AAB — line, repeat, answer; the gaps are written in; blue notes worried over dominant 7ths; shuffle feel | `Chicago blues, shuffle, gritty male vocal, minor pentatonic over dominant 7th chords, lo-fi warmth` + `[Call and Response]`; each lyric line written to fill about half its phrase — the instrument's reply is a lyric-set decision, not a tag | A slow Chicago blues over the twelve bars: the singer states a line as a picture, says it again with one word changed, then answers it — and leaves the rest of every phrase empty for the guitar to talk back. Bent notes lean against major chords; nothing hurries and nothing is filled in. | `Chicago blues, shuffle groove, dominant 7th chords, gritty vocal, guitar call and response, 12-bar form` |
| RnB / soul | Extended harmony (7ths, 9ths); the pre-chorus lift is load-bearing; runs rationed to the words that matter; direct address; vamp-and-ad-lib ending | `contemporary RnB, smooth male vocal, vintage Rhodes, lush extended chords, laid-back groove, polished radio-ready` + `[Stacked Harmonies]`; `[Vocal Run]` / `[Melisma]` exist, but the rationing is written — the run sits on the title word's long note, nowhere else | A slow RnB ballad sung to one person in one room: talky, close verses over Rhodes and soft 7th-and-9th chords, a pre-chorus that lifts register and density, a chorus that opens up and declares it plainly, and an ending that vamps and overflows with ad-libs instead of cadencing. | `RnB ballad, 72 BPM, Rhodes piano, extended 7th and 9th chords, smooth vocal, stacked harmonies, one melisma run on the title` |

Two reading notes. First, the dubstep row writes against a known
headwind: the tag library lists DnB/EDM among v6's narrower-reach
genres, which is exactly why the house's fired attempt (Screen
Said Wait) leans on rhythm nouns — `breakbeat`, `double-time
drums` — instead of genre labels alone. Second, in the blues and
RnB rows the decisive craft (the gaps, the rationed run) is
carried by the *lyric set's construction* on every engine: no
engine in this table has a tag for restraint.

## 6. Failure modes: craft that does not survive translation

Craft fails translation in three ways: **no vocabulary** (the
direction silently vanishes), **wrong channel** (structure
written into Suno's style field; a tag string pasted into
HappyShrimp prose), and **literal capture** (the direction is
sung). Per engine:

**Suno v6-mini**

- Precision tempo, tempo changes, and odd meters in 4/4 genres:
  numbers are ballparks, the grid never moves inside a song, and
  the genre's 4/4 pull overrides odd-time instructions. Write
  rhythm nouns and lyric density instead.
- Equal dual voices: the model averages two described vocalists
  into one timbre; `[Duet]` alone is unreliable. One lead plus
  `[Vocal Style: harmonized]` is the tested shape.
- Low-tier delivery tags (`[Falsetto]`, `[Growling]`,
  `[Yodeling]`) are often ignored outright; route around them
  with style-field prose.
- Inline negation is read as inclusion — every negative belongs
  in Exclude Styles (or, on the field-less v6-mini form, in the
  appended fallback list, §1.2).
- Invented or narrative section tags, and any instruction text in
  the lyrics field, are sung. The lyrics field has exactly one
  non-sung channel: recognized brackets.
- Length itself: late-song degradation (muffled mix, tinny
  cymbals, synthetic drums) is reported past ~2-4 minutes, worst
  in rock/metal — the library's weak-spot list also names
  metal/high-gain guitar, DnB/EDM, reggae skank, Italo disco, and
  glam as the narrowest genre reach, with pop, lighter rock, and
  folk the strongest.

**HappyShrimp V1.1**

- A Suno tag string pasted into the brief: the studio rule exists
  because the surface parses prose; a tag stack is the wrong
  language entirely (wrong channel, total loss).
- Keeper words sent through Smart Lyrics: the mode rewrites
  them, and the cross-engine control is gone. Custom Lyrics or
  nothing, for keeper sets.
- An unnamed arc: the default arc is the model's choice. The
  energy curve — the craft article's central arrangement
  decision — survives only if the brief narrates it.
- Unstated tempo: the one first-party failure on record is drag.
  State the BPM; correct drag with the BPM alone.
- Iteration as a workflow: at ~40 credits a generation and
  roughly four songs a day, "generate and see" burns the day.
  The failure mode is procedural — unfinished translation fired
  anyway.

**ACE-Step 1.5**

- Suno's bracket vocabulary imported on faith: beyond section
  tags, no metatag behavior is documented in the house record.
  Directions that need `[Energy: ...]`-style section control
  have no verified home here; say it in the caption globally or
  restructure the lyric set.
- Duration and section-length specs: there is no parameter to
  receive them. A craft plan that assumes a 3:30 runtime must be
  enforced by the lyric set's size, not requested.
- Stated tempo trusted as outcome: prompt BPM is intent (140
  requested, 103.4 measured). Any downstream work — beat grids,
  storyboards — that consumes the *stated* tempo inherits the
  error; measure the take.
- Polish expectations: the lane renders below Suno's finish.
  Craft that depends on production sheen to land (the synthwave
  chapter's "production is writing") translates only partially;
  what survives the crossing is structure, density, and the
  lyric set itself.

**MiniMax**

- A from-scratch brief: the route is closed, so the failure mode
  is attempting it. The bench converts proven songs; it does not
  originate them.
- Expecting the Suno render to survive: the conversion re-rolls
  voice and arrangement, so a keeper whose value *is* its Suno
  vocal texture loses exactly that in conversion. Convert songs
  whose strength is the writing.

## Sources

- [[songwriting-craft-structure-hook-lyric-melody-energy-2026]]
  and [[genre-writing-craft-phonk-synthwave-dubstep-trance-blues-and-rnb-soul-2026]]
  — the craft being translated; every craft claim above is theirs.
- [[suno-v6-style-tags-README]] and `suno-v6-style-tags.json` —
  the 122-tag vocabulary, its confidence tiers (community-verified
  / documented / anecdotal, from HookGenius testing and Suno's own
  glossary), the mechanics, and the caution list. Tier language in
  §1 follows the library's own.
- [[happyshrimp-platform-2026]] — the brief recipe, modes, credit
  math, and the owner's first-party run data (2026-09-23 onward).
- [[acestep-agent-drive-2026]] — the `/generate` contract, the
  agent-as-planner pattern, the Pascal-era drive loop, and the
  measured-tempo ground-truth pass.
- House Suno packages (owner's files, fired and kept): Outrun the
  Dawn (Gunship-inspired package, 2026-12-05); A Year in Sixty
  Days, Lyric Set 1 -> V1 (2026-11-19); Don't Recommend (Lyric
  Set 1); Screen Said Wait (Lyric Set 5, V5.2, 2026-11-01).
- MiniMax §4 rests on the genre article's phonk house note
  (2026-12-07 genre research) and the owner's standing
  conversion-only rule; the library holds no MiniMax platform
  card, and none is implied.

## Related

- [[songwriting-craft-structure-hook-lyric-melody-energy-2026|songwriting-craft-structure-hook-lyric-melody-energy-2026]] :extends
- [[genre-writing-craft-phonk-synthwave-dubstep-trance-blues-and-rnb-soul-2026]] :see-also
- [[suno-v6-style-tags-README]] :see-also
- [[acestep-agent-drive-2026]] :see-also
- [[happyshrimp-platform-2026]] :see-also
