---
tags:
  - research
  - audio
aliases:
  - Suno Dubstep Prompting Research
  - Suno v6 Riddim Brostep Prompting Brief
cssclasses:
  - research-guide
date: 2026-12-10
type: source
---

> Imported from Downloads 2026-12-10. Source file:
> `suno-dubstep-prompting-research-2026-12-10.md`.
> Paste-ready packages built from this brief:
> [[suno-dubstep-test-fire-packages-2026]].

# Suno v6 / v6-mini Prompting Brief: Riddim & Brostep

## Summary

**The core recipe that recurs across independent v6-era sources:** put the exact subgenre **first** in Styles (`riddim dubstep` or `brostep` — never bare `dubstep`/`EDM`), give **one numeric BPM** (brostep 140; riddim 140–150, most riddim-specific prompts use 150), say **`half-time`** (ideally `half-time drums, snare on beat 3`), name **one bass character in plain texture words** (riddim: repetitive / triplet / wonky-bouncy wobble, robotic, minimal; brostep: growling, screaming, metallic, distorted mid-range), describe the **build→silence→drop arc in Styles**, and mirror that arc with **short bracket tags in Lyrics** in the order `[Intro] [Verse/Build] [Drop] [Breakdown] [Build] [Drop 2] [Outro]` — with **nothing (or one chant word) under `[Drop]`**.

**v6-specific mechanics that change old (v4/v5) habits:**
- **Variety = 0** if you want your tags used as written — above 0, v6 rewrites/expands your Styles prompt. Style Influence **75–85** is the reported working range when results drift. (music2prompt v6 guide; Undetectr v6 section)
- **Negatives never go in Styles.** In v6, words in Styles are read as things to *include* — `no vocals` / `no EDM` in Styles can summon them. Negatives go in **Exclude Styles as bare terms** (`vocals`, not `no vocals`), 2–4 items preferred.
- **⚠️ v6-mini / free-plan caveat (verified by one Nov 2026 hands-on check):** on a free v6-mini account, music2prompt found **no Exclude Styles field and no Instrumental button in Advanced mode** — the Lyrics box placeholder itself says “Leave this empty for an instrumental.” So on v6-mini the reliable instrumental levers are: **empty Lyrics box + `instrumental` as the last Styles tag**. Treat every Exclude line in this brief as “use it if your account shows the field; otherwise the empty-lyrics + terminal `instrumental` fallback is the v6-mini path.” Other v6 guides (musegen walkthrough, SONIQ) describe Exclude as present in Advanced Options on accounts that show it — plan/UI availability conflicts across sources; see Could Not Verify.
- **Tags are hints/weights, not switches**, on every model. Judge a prompt change over several takes, not one render.

**Confidence:** High for the field-split, BPM/half-time, subgenre-first, singing-hazard and Exclude mechanics (multiple independent sources agree). Medium/low — flagged inline with ⚠¹ — for exact tag counts, lyric-word-count timing rules, and any single-guide claim. There is **no Suno-specific evidence found** that `laser` or `wonky` as standalone terms move the model; `reese` is only weakly attested for dubstep (see Q1).

---

## Findings

### 1. Style field: riddim vs brostep descriptors, and which sound-design terms move the model

**Ordering and weight.** Suno weights the earliest Styles words most; later tags are progressively diluted/averaged, and long tag lists average into a generic result. Put subgenre first, keep the list tight: HookGenius recommends **6–10 tags** for dubstep; music2prompt's v6 guide says **~12–20 specific tags** and warns “stacked adjectives compete… v6 averages them”; a style-descriptor troubleshooting guide recommends cutting to the strongest few and raising Style Influence to ~80. ⚠¹ Exact sweet-spot counts disagree by source (6–10 vs 12–20) — the agreement is only: *subgenre first, no kitchen sink, no contradictory tags.*

**Riddim vs brostep — the descriptor swap does more than the label alone** (Lyro: “Naming the subgenre helps, but the descriptor swap does more work than the label”):

| Slot | Riddim | Brostep |
|---|---|---|
| Lead tag | `riddim` / `riddim dubstep` | `brostep` |
| BPM | 150 in most riddim-specific prompts (140 also used) | 140 |
| Groove | `half-time drums`, `repetitive`, `minimal`, `bouncy`, `triplet bass pattern` | `half-time drums`, maximal, loud |
| Bass words | repetitive wobble bass, robotic filtered bass tone, detuned bass triplets, heavy sub-bass, minimal melody / minimal arrangement | aggressive growling bass wobble, distorted mid-range bass, screaming / metallic screeches, talking robot growl |
| Mood/mix | dark, mechanical, hypnotic, headbang groove, tight mix | filthy, raw, chaotic, high energy, festival, loud mix |
| Vocals | almost always `instrumental` | almost always `instrumental` |

Sources: Undetectr (“Riddim is the stripped, bouncy, repetitive cousin… Almost always instrumental”); Lyro riddim/brostep prompts; HookGenius “Riddim Heavy” / “Brostep Filthy”; ToneDraft riddim prompt (150 BPM, repetitive wobble bass, minimal drums, mechanical sound design).

**Sound-design terms — what the evidence supports:**

- **Moves the model (multiple sources use them as the operative bass descriptor):** `wobble bass` / `wobbling … bass` — but only when qualified. Lyro: generic `bass` alone defaults to a plain sub-bass line; describe **speed + texture** — `slow grinding wobble`, `fast stuttering wobble`, `robotic filtered bass`, `growling mid-range bass`. SunoDownloader: “naming the bass character steers the sound design more than almost anything else”; texture words `gritty, growling, metallic, detuned, screaming` push aggression. Session Sheet's v6 dubstep parts list: `growling talking wobble bass riffs and LFO fills`, `metallic screeches`, `a sub drop after each build`, `half-time drop with the snare on beat 3`.
- **`growl / growling`** — brostep-defining, attested everywhere (Undetectr “screaming metallic growl bass”, Lyro, SunoDownloader).
- **`metallic` (+ `screech / screeching / screeches`)** — brostep/tearout colour, attested in Undetectr, HookGenius (“screeching synths”), Session Sheet (“metallic screeches”).
- **`triplet`** — riddim-defining when attached to the bass/groove: Lyro `repetitive triplet bass pattern`; Undetectr `bouncy detuned bass triplets`; SunoDownloader's riddim row: “rolling triplet grooves”. As a bare hi-hat word it is not the riddim signal.
- **`half-time`** — not a colour word, a structural must: see Q4.
- **Weak / unproven for dubstep specifically:** `reese` — SunoDownloader lists reese as a general bass character (“thick detuned drone”), and Undetectr uses `distorted reese bass` in a *techno* prompt, but **no dubstep prompt example found uses it** ⚠¹. Expect it to read as a detuned drone, not a riddim/brostep drop bass; do not spend a front slot on it.
- **No Suno-specific evidence found:** `laser` / `laser bass` and `wonky` — neither appears in any dubstep prompt example or guide retrieved. Treat as general EDM vocabulary, **untested on Suno**; if you try `wonky`, pair it with attested riddim words (`bouncy, repetitive, triplet`) so the prompt still works if `wonky` is ignored.
- **Ignored / counterproductive in Styles:** plugin/DAW names, dB or percentage values (`bass +12dB` “not read reliably” — Lyro), quality words (`masterpiece`, `radio-ready`, `professional` — Session Sheet: mix placement like “kick and sub own the center” beats quality words), artist names (music2prompt: v6 blocks/describes-attributes-instead; note Undetectr's older prompts do use “in the style of Skrillex / Subtronics” — v6-era advice is to describe the sound instead ⚠ conflict, follow the v6 advice for v6-mini), and contradictory moods (`calm` + `aggressive`).

### 2. The drop: build/drop structure, metatags, order and proportions

**Two places, same arc.** (a) **In Styles**, state the arc in words — Undetectr's EDM formula makes BPM + drop structure the two non-negotiables: e.g. `8-bar build with riser and snare roll into a heavy drop`; SunoDownloader: `a rising build with a snare roll, then a beat of silence before the drop` — the pre-drop beat of silence is repeatedly singled out as the highest-impact build detail. (b) **In Lyrics**, place the tags. Genprompt: “the style box sets the overall arrangement, the tags place it in time… When the two disagree, the result is a coin toss.”

**Tags that are attested for this job** (ToneDraft metatag guide; PaddyStudio; Genprompt; Undetectr):
`[Intro]`, `[Build]` / `[Build-Up]` / `[Rise]`, `[Drop]`, `[Bass Drop]` (listed as an instrumental cue by PaddyStudio — ⚠¹ less widely attested than plain `[Drop]`; prefer `[Drop]`, optionally stacked as `[Drop]` + `[Instrumental]` per ToneDraft's EDM pattern), `[Breakdown]` / `[Break]`, `[Instrumental]` / `[Instrumental Break]`, `[Second Drop]` / `[Drop 2]`, `[Outro]`, `[End]`.

**Canonical order** (Undetectr tag sequence; Genprompt EDM skeleton; SunoDownloader structure row — three sources agree):

```
[Intro] [Build] [Drop] [Breakdown] [Build] [Second Drop] [Outro]
```
Genprompt's version inserts a short `[Verse]` before the first `[Build]` and uses `[Break]` for `[Breakdown]`. MixMaster's “EDM / Drop” structure is the same idea: `Intro, Build, Drop, Verse, Build, Drop, Outro — built around the drop instead of a sung chorus`.

**Proportions / timing — the one concrete v6 arrangement found** (Session Sheet, dubstep, 140 BPM, 2:58 “radio edit”; ⚠¹ single source, but it is v6-specific and internally consistent):

| Section | Bars | Starts | What plays |
|---|---|---|---|
| Intro | 16 | 0:00 | filtered chords + riser, hook teased |
| Verse | 16 | 0:27 | plucked chords, vocal close/dry |
| Build | 8 | 0:55 | snare roll, white-noise riser |
| **Drop** | **16** | **1:09** | full kick + sub, wobble bass, chopped hook |
| Breakdown | 16 | 1:36 | kick out, piano/pads |
| Build | 8 | 2:03 | snare roll, pitch riser, one-beat gap |
| Drop 2 | 16 | 2:17 | switch-up, new bass pattern, heavier |
| Outro | 8 | 2:45 | drums strip away |

i.e. **first drop at ~39% through the track (≈1:09 of 2:58), builds are half the length of drops (8 vs 16 bars), second drop bigger/heavier than the first.**

**Keeping the drop from arriving too early / late, or becoming a chorus:**
- **Lyric volume is the timing dial when Lyrics is non-empty.** MusicFlowAI (⚠¹ single source, festival-EDM): total lyrics 250–500 words for a full track; under ~200 words Suno often produces <90 s (sections compress / drop lands early); over ~600 words structure compresses and choruses truncate. Keep pre-drop sections short and sparse (Intro 2–4 short lines; Pre-Chorus/Build 4–6 short, repetitive lines) and the drop section empty — section *length in lines* is what you control, not timestamps.
- **Do not use `[Chorus]` where you mean `[Drop]`.** A `[Chorus]` with repeated singable lines invites a sung topline hook — that is literally how a drop “turns into a chorus.” Use the drop-centred skeleton above; if a vocal hook is wanted, put it in the Verse/Build/Breakdown and let the drop chop it (Session Sheet).
- **Leave `[Drop]` empty, or one short line.** Genprompt: “Leave the drops empty, or put one short repeated line under them. A full verse under `[Drop]` tends to pull the vocal over the part that should belong to the kick.” ToneDraft's pattern stacks `[Drop]` then `[Instrumental]` with no lyrics under either.
- **Short tags, own line, blank line between sections.** Long bracket sentences are ignored or partly sung (see Q3). v6 does read short per-section cues — `[Drop: hard kick]`, and Session Sheet's `[Section | how it's performed]` headers, and music2prompt reports v6 section cues like `[Chorus: full band, doubled harmonies]` carrying real weight ⚠¹ (cue-in-bracket style is attested but keep cues to a few words; Genprompt warns long cues lose to the Styles box).
- Tags are probabilistic: Genprompt's fallback is “regenerate before rewriting — two or three renders of the same lyrics usually include one that follows the tags.”

### 3. The literal-singing hazard

**Rule: everything in Lyrics that is not a short square-bracket tag on its own line is candidate sung text — including parentheses.**

- Suno-engineer skill (GitHub), verbatim warning: “CRITICAL: Suno literally sings EVERYTHING in the lyrics box” — `(Machine-gun snare, guitars explode)`, `(Instrumental break)`, stage directions and production notes “will be sung as words.” Only `[section tags]` + actual lyrics belong there.
- Roo's v6 commands cheat sheet gives the three syntax rules: **(1) one tag per line, alone** — mid-line tags get sung; **(2) short beats clever** — `[Bridge]` works, a bracketed *sentence* gets sung (“Suno sings sentences”); **(3) sound goes in Style, position goes in Lyrics.**
- **Parentheses are sung**, usually as backing vocal/echo (Roo; Genprompt; MusicFlowAI). `(wobble bass drop!)`, `(build up)`, `(crowd noise)` in Lyrics will be vocalised. Parentheses are only for things you *want* sung quietly — echoes, `(oh-oh)`, ad-libs.
- So production words — `wobble, growl, drop, riser, snare roll, silence` — belong **only** in Styles (global) or inside a *short* bracket cue (`[Build]`, `[Drop: …]` a few words). CreatorMusicPrompts' fix list: keep singable lyrics visually distinct, move genre/instrumentation/mix language into Styles, use concise cues like `[Verse] [Chorus] [Instrumental Break]`.
- **What goes wrong, concretely:** the singer belts your production notes over the track (the classic “Slow… heavy… breakdown…” over the bridge — TagASong); a `[Drop]` section filled with descriptive text becomes a *sung* drop; and writing `no vocals / do not sing / instrumental only` **as sentences in Lyrics** is self-defeating — those sentences are themselves performable text (CreatorMusicPrompts' “conflicted setup” example). For no vocals, use the instrumental path in Q5/Q7, not sentences.
- Note the v6 nuance: v6 reads *short* direction inside section headers (music2prompt) — that is not a licence for prose in Lyrics; every guide that reports it also keeps cues to a few words.

### 4. Tempo and rhythm: BPM, half-time, triplet feel

- **Brostep: 140 BPM.** Every brostep/dubstep prompt found uses 140 (Lyro, Undetectr, HookGenius, SunoDownloader “140–150 standard for dubstep and brostep”).
- **Riddim: 140–150, with 150 the riddim-specific default** in Lyro (`riddim dubstep, 150 BPM…`), Undetectr (`Riddim, 150 BPM…`), and ToneDraft (150 BPM). Session Sheet's (generic) dubstep range: “140–150 BPM, usually around 140.” ⚠ Riddim at 140 also appears (MusicProductionWiki: riddim at 140) — 150 is a tendency, not a law.
- **State the number.** “State the BPM as a number… ‘Medium tempo’ gives Suno nothing; ‘128 BPM’ anchors the whole arrangement” (Undetectr, general EDM). One BPM only in v6 Styles (music2prompt formula: “one BPM”).
- **Half-time is expressed in Styles, not Lyrics.** Write `half-time` / `half-time drums` in Styles — omitting it is Lyro's #1 dubstep mistake (“makes the model default to a regular backbeat”). The explicit expansion that SunoDownloader and Session Sheet use: `140 BPM with a half-time drop, kick on one and snare on three, lots of space for the bass to breathe`. The felt tempo is then 70–75 BPM (Undetectr: “drop hits on the 70–75 feel”). One Lyro variant writes the felt tempo directly (`70 BPM half-time feel…`) ⚠¹ — the mainstream convention is 140 + `half-time`, not 70 alone; writing only `70 BPM` risks a genuinely slow track.
- **Triplet feel is a Styles phrase attached to the bass**, not a lyrics-structure device: `repetitive triplet bass pattern` (Lyro), `bouncy detuned bass triplets` (Undetectr), `rolling triplet grooves` (SunoDownloader, riddim). No source found expresses triplet feel through Lyrics layout; Lyrics controls *where sections are*, Styles controls *how they groove*. `[Half-Time]` exists in PaddyStudio's dynamics tag list ⚠¹ — a single listing, far less attested than the Styles phrase; do not rely on it as the primary half-time signal.

### 5. Exclude Styles / negative prompting

**Mechanics (v6):**
- Exclude Styles (Advanced Options / More Options) is “the only reliable negative path” (GitHub best-practices). Exclusions are **probabilistic — they shift odds, don't hard-block, and won't override a Styles prompt that strongly implies the excluded thing.**
- **Bare terms, never `no …`**: write `drums`, not `no drums` — “the field is the negation.” In Styles, `no X` is actively harmful in v6: the model “keeps the noun and drops the negation” (ReplayedStudio; corroborated by music2prompt and Session Sheet: “a negative in Styles names the thing and often adds it”).
- **Keep it short: 2–4 items** (GitHub best-practices; over-specifying dilutes). ⚠ One v6 vocal guide uses a much longer exclude list for a dry-vocal use case — for dubstep, follow the short-list consensus and add only the exact offender you actually heard (music2prompt instrumental guide: “if a voice still appears, add the exact thing you heard — `female vocals`, `humming`, `spoken word`”).
- **⚠️ v6-mini availability conflict:** music2prompt's Nov 20 2026 free-account check found **no Exclude Styles field on v6-mini**; musegen's walkthrough and SONIQ describe Exclude as a normal Advanced Options field in v6. See Could Not Verify. Draft packages below give the Exclude line *and* the no-field fallback.

**What dubstep/riddim/brostep creators actually exclude (attested examples):**
- **Vocals (the big one):** `vocals, singing, choir` (music2prompt canonical instrumental exclude); HookGenius's instrumental two-move example: Exclude `vocals, rap, festival edm, ad-libs` with Lyrics empty.
- **Pop/neighbour-genre drift (v6-specific):** Session Sheet, verbatim rationale: “v6 leans toward pop and toward whatever the neighbouring genres share. For dubstep that means acoustic guitar strumming, live drums and lo-fi tape hiss creeping in” → Exclude those three.
- **Melodic/festival elements to keep out of riddim/brostep:** no verbatim dubstep-specific list was found for `melodic lead / supersaw / festival house`; the closest attested analogues are Undetectr's v6 techno Exclude (`vocals, humming, choir, piano, supersaws, vocal chops, pads`) and its trance Exclude (`…dubstep wobble, trap hats…` — showing subgenre-marker terms are used as excludes). ⚠¹ The packages below therefore use `supersaw lead, melodic lead, piano` as *inferred* excludes, marked as such — they follow the attested pattern, they are not quoted from a dubstep source.
- **Does v6-mini honor it?** Where the field exists, guides treat it as working probabilistically. On free v6-mini, per the one hands-on check, the field may not exist at all — in which case nothing is “honored” because there is nowhere to put it; use empty Lyrics + terminal `instrumental` in Styles (Q7).

### 6. Failure modes specific to dubstep on Suno, and the fix for each

| Failure | Cause (per sources) | Prompt fix |
|---|---|---|
| **Generic EDM / festival filler** | Bare `dubstep` or `EDM` tag; genre name alone with no drum pattern, bass texture or drop instruction (Lyro; HookGenius EDM guide: “Saying ‘EDM’ alone gets you generic festival filler”) | Subgenre first (`riddim dubstep`/`brostep`) + `half-time drums` + one qualified bass phrase + explicit drop arc. Name the parts, not the vibe (Session Sheet). |
| **No real drop — flat loop that “builds toward nothing”** | Nobody told Suno where the release is (Undetectr: “an EDM prompt without an explicit drop instruction will almost never produce a satisfying drop”) | Drop structure in Styles (`8-bar build with riser and snare roll into a heavy drop`, + `a beat of silence before the drop`) **and** `[Build]`→`[Drop]` tags in Lyrics. |
| **Drop arrives as a sung chorus** | `[Chorus]` used as the peak; singable repeated lines under the peak tag | Drop-centred skeleton with no `[Chorus]`; peak tagged `[Drop]` (+`[Instrumental]`), left empty or one chant word (Q2). |
| **Vocals over the drop** | Lyrics written under `[Drop]`; vocal terms in Styles; no instrumental instruction | Leave `[Drop]` blank; `instrumental` last in Styles; Exclude `vocals, singing, choir` if field available; keep any topline in Verse/Build/Breakdown only. |
| **Trap drift** | Neighbour-genre pull at 140 half-time: `trap-influenced… rolling hi-hats, heavy 808` phrasing pulls the low end to trap (SunoDownloader presents this as a lever — it is equally the drift path ⚠ inferred); trap hats are a standard *exclude* example in v6 guides | Avoid `808`, `trap hi-hats`, `hi-hat rolls` wording for riddim/brostep; centre `kick and sub` / wobble bass instead. If trap hats appear, add `trap hi-hats` to Exclude (pattern attested in Undetectr's trance exclude). |
| **Pop / acoustic drift (v6)** | “v6 leans toward pop” (Session Sheet) | Exclude `acoustic guitar, live drums, lo-fi tape hiss` (Session Sheet's dubstep list); keep Styles free of pop-ballad vocabulary (`anthemic chorus`, `soulful`). |
| **Thin / weak drop** | Under-specified synth character; single thin lead (Undetectr FAQ) | Richer bass stack in words: growl + sub layering (`deep sub bass under the growl`), `heavier, grittier wobble bass with more distortion` on the re-roll — change **one element at a time** (SunoDownloader). |
| **Cluttered, impactless drop** | No space in the groove | Ask for space directly: `lots of space for the bass to breathe`, `minimal arrangement` (riddim), `sparse hi-hats`. |
| **Style tags ignored / prompt rewritten** | Variety > 0 rewrites Styles (v6); Style Influence too low; tag overload averaging | Variety 0, Style Influence 75–85, trim tags, subgenre first; judge over several takes (music2prompt). |
| **Singer performs your directions** | Prose/parentheses in Lyrics | See Q3. |
| **Wrong (regular) backbeat, feels too fast** | No `half-time` instruction | `half-time drums, snare on beat 3` in Styles (Q4). |

### 7. Vocals: sparse chops / shouts in riddim (and brostep)

Three routes, in order of reliability:

1. **Avoid vocals entirely (the riddim default).** “Techno and riddim lean instrumental” (Undetectr); riddim prompts found are uniformly `instrumental`. On v6: **leave Lyrics completely empty** (the box's own placeholder: “Leave this empty for an instrumental”), end Styles with `instrumental`, and — if your account shows it — Exclude `vocals, singing, choir`. ⚠ Trade-off: with empty Lyrics you give up tag-level drop placement; the Styles arrangement sentence must carry the whole arc (Undetectr's v6 instrumental examples do exactly this, with a section map used only as a checklist).
2. **Chops/shouts described in Styles (wordless voice, no lyrics).** music2prompt's instrumental guide, verbatim distinction: for chopped vocal samples put `vocal chops` in Styles, keep `instrumental` at the end, and Exclude **`lead vocal, rap`** — *not* `vocals` (excluding `vocals` fights the chops tag). Lyro's attested style string: `dubstep, 140 BPM, half-time drums, wobble bass, chopped vocal samples as a lead hook, sub-bass drop, dark energetic mood, wide mix` — “vocal fragments used as a melodic or rhythmic instrument instead of full sung lyrics,” and Lyro's vocal FAQ: for riddim/brostep “chopped vocal samples used as a hook fit the style better than a full lead vocal.” The older GitHub metatag guide's dubstep profile likewise specifies `Male Shouts (sampled)` in Styles.
3. **Chop anchor written in Lyrics (when you do use Lyrics).** Put **one one-syllable word alone on its own line under `[Drop]`, repeated 2–3 times on separate lines** — MusicFlowAI: “‘fire’, ‘now’, ‘go’… reinforces the chop pattern”; “place a single repeated word or short chant… to give Suno a vocal chop anchor. Do not write production notes here — they will be sung.” Session Sheet's dubstep vocal design agrees: short topline in Verse/Build, then “one hook phrase the drop can chop into syllables… build it on open vowels (oh, ay, I) with a hard consonant to cut on. The last line before each drop is short, unresolved and sung word for word both times: it is the countdown… echoes of the hook's last word go in parentheses.” Keep verse lines ~8 syllables, hook lines ~6 (Session Sheet ⚠¹).
   - Placement rule for any vocal EDM (Undetectr): specify *where* the voice lives — “female topline in the breakdown, vocal chops in the drop” beats a vague “with vocals” every time.

---

## Verbatim example prompts (quoted exactly, with sources)

### Example A — Complete v6 package: Style + Exclude + Lyrics layout (future-bass drop; suno.bi, written for v6 / v6-mini)

Source: https://suno.bi/en/blog/suno-prompt-tips-guide — “Full prompt: future bass drop”

> Style: Future bass, sidechained supersaw chords, pitched vocal chops, big festival drop, airy female vocal, euphoric, 150 BPM
>
> Exclude: acoustic, country, ballad

> ```
> [Verse 1]
> (two short lines)
> [Build]
> (one line, repeated)
> [Drop]
> (vocal chops)
> [Chorus]
> (one big line)
> ```

*(Note: this is the closest complete, v6-labelled Style+Exclude+Lyrics package retrieved. It is future bass, not dubstep — quoted because it demonstrates the exact package form and the `[Build]`→`[Drop]`→chop placement that the dubstep sources prescribe. Its `(vocal chops)` line under `[Drop]` is a placeholder for a chant word, per MusicFlowAI's rule, not a production note to paste literally.)*

### Example B — Complete dubstep package: Style tag line + Lyric structure (GitHub SunoAI meta-tags guide)

Source: https://github.com/entrepeneur4lyf/suno_ai_meta_tags_guide — “Dubstep” genre profile

> Dubstep: `Dubstep, 70/140 BPM, Half-Time Groove, Wobble Bass, Heavy, Aggressive, Synth Stabs, Male Shouts (sampled), Dark`

> **Lyric Structure:**
> ```
> [Intro | Beat Intro]
> [Build-up | Rising Tension]
> [Drop | Full Beat Drops]
> (drop section with main riff)
> [Breakdown | No Beat Pad Melody]
> (atmospheric break)
> [Build-up 2 | Build to climax]
> [Drop 2 | Peak Energy]
> [Outro | DJ-friendly outro beat]
> ```

*(Pre-v6 source — quoted for the dubstep-specific structure and the sampled-shouts style line; its parenthetical lines under sections predate the current “parentheses get sung” guidance in Q3, so do not copy those two parenthetical lines literally.)*

### Example C — Style strings verbatim, riddim vs brostep (Undetectr, pre-v6 section of a v6-updated guide)

Source: https://undetectr.com/blog/suno-prompts-for-edm

> Riddim, 150 BPM, half-time, bouncy detuned bass triplets, minimal and repetitive groove, dark and hypnotic, heavy festival-pit energy, instrumental, in the style of Subtronics

> Brostep, 140 BPM, talking robot growl bass and aggressive wobbles, hard-hitting drop with metallic screeches, raw and chaotic, instrumental, in the style of Skrillex

### Example D — Style strings verbatim (Lyro, updated 2026-10-06)

Source: https://lyromusic.com/prompts/dubstep

> brostep, 140 BPM, half-time drums, aggressive growling bass wobble, distorted mid-range bass, big drop, loud mix, energetic mood, instrumental

> riddim dubstep, 150 BPM, half-time drums, repetitive triplet bass pattern, robotic filtered bass tone, minimal melody, dark mood, tight mix, instrumental

### Example E — Full-sentence brostep brief verbatim (SunoDownloader)

Source: http://sunodownloader.ai/blog/ai-dubstep-generator

> aggressive brostep with festival energy, 140 bpm half-time drop with kick on one and snare on three, heavy growling wobble bass, gritty and detuned, a rising snare roll and pitch riser with a beat of silence before the drop, fast hi-hat rolls and deep sub bass, structure of intro, build, heavy drop, breakdown, second bigger drop

---

## Draft test-fire prompt packages

*Settings for both (per v6 guides): Custom Mode, model v6-mini, **Variety 0**, Style Influence ~80 if available, Weirdness ~50/neutral. If your v6-mini account shows no Exclude Styles field (see Q5), skip the Exclude line and rely on the empty/short Lyrics handling noted per package.*

### Package 1 — RIDDIM (instrumental, chop-shout variant built in)

**Styles**
```
riddim dubstep, 150 BPM, half-time drums, snare on beat 3, repetitive triplet bass pattern, bouncy detuned wobble bass, robotic filtered bass tone, heavy sub-bass, minimal arrangement, minimal melody, lots of space for the bass to breathe, dark and mechanical, hypnotic headbang groove, tight mix, short build with a snare roll and a beat of silence before each drop, chopped vocal shouts as a rhythmic hook, instrumental
```

**Exclude Styles** *(bare terms; use only if the field is shown)*
```
singing, lead vocal, choir, supersaw lead, melodic lead, piano, acoustic guitar, trap hi-hats
```
*(First three follow music2prompt's chops rule — exclude `lead vocal`-type terms, here `singing, lead vocal, choir`, rather than `vocals`, so the `chopped vocal shouts` tag is not fought. `supersaw lead, melodic lead, piano` are inferred from attested v6 exclude patterns, not quoted from a dubstep source — see Q5.)*

**Lyrics** *(placeholder lines in italics logic — replace the two short lines; leave every `[Drop]` blank except the single chant word)*
```
[Intro]

[Build]
*one short line, eight syllables or less*
*one short countdown line — repeat it word for word before Drop 2*

[Drop]
go

[Breakdown]

[Build]
*one short line, eight syllables or less*
*the same countdown line, word for word*

[Drop 2]
go

[Outro]
```
*Fallback if any singing creeps over the drops: delete the Lyrics box entirely (empty = instrumental on v6-mini) and keep the Styles string as-is — the build/silence/drop arc is already stated in Styles.*

### Package 2 — BROSTEP (fully instrumental)

**Styles**
```
brostep, 140 BPM, half-time drums, snare on beat 3, aggressive growling bass wobble, distorted mid-range bass, screaming metallic screeches, talking robot growl bass, heavy sub-bass under the growl, dark and chaotic, loud mix, festival energy, 8-bar build with a rising snare roll and pitch riser, a beat of silence before a hard-hitting drop, breakdown, second build, bigger second drop, instrumental
```

**Exclude Styles** *(bare terms; use only if the field is shown)*
```
vocals, singing, choir, melodic lead, piano, acoustic guitar, live drums, lo-fi tape hiss
```
*(`vocals, singing, choir` = music2prompt's canonical instrumental exclude; `acoustic guitar, live drums, lo-fi tape hiss` = Session Sheet's v6 dubstep drift list; `melodic lead, piano` inferred per Q5.)*

**Lyrics**
```
[Intro]

[Build]

[Drop]
[Instrumental]

[Breakdown]

[Build]

[Drop 2]
[Instrumental]

[Outro]
[End]
```
*This is the pure-tag skeleton (Genprompt EDM skeleton + ToneDraft's `[Drop]`/`[Instrumental]` stack). If v6-mini ignores bare tags on your account and produces a loop, switch to the alternative the instrumental guides prescribe: clear the Lyrics box completely, leave Styles unchanged — on v6-mini, empty Lyrics is the documented instrumental signal.*

---

## Could not verify

- **Exclude Styles / Instrumental UI on v6-mini:** directly conflicting reports. music2prompt (hands-on, free account, 20 Nov 2026): no Exclude field, no Instrumental button in Advanced mode. musegen walkthrough and SONIQ describe Exclude (and musegen an instrumental toggle in Custom) as present. Likely plan-, mode- (Simple vs Custom vs Advanced) or rollout-dependent. **Verify in the actual account before relying on any Exclude line.**
- **No first-hand r/SunoAI or YouTube-transcript dubstep thread** with a tested riddim/brostep prompt was retrieved — Reddit results were not returned by search for these queries, and the strongest sources are creator-guide sites (several are prompt-tool vendors: Undetectr, HookGenius, music2prompt, Session Sheet, Lyro). Their dubstep examples are presented as tested/copy-paste, but none publishes generation audio or take-by-take test logs in the pages read. Treat all “works” claims as creator-reported, not independently verified.
- **`laser`, `wonky`, `screech` as isolated terms, and `reese` for dubstep:** no Suno-specific test evidence found (see Q1). `screeching/screeches` is attested only inside full brostep strings.
- **Exact timing control:** no source claims Suno honors bar counts or timestamps in the prompt; Session Sheet's bar/time table is an *arrangement target/checklist*, and lyric-length rules (MusicFlowAI) are a single source. Drop timing on Suno remains probabilistic.
- **Artist-name prompts:** older guides use “in the style of Skrillex/Subtronics/Excision”; v6-era guides say artist names are blocked / should be replaced by sound descriptions. Unresolved in sources; packages above use no artist names.
- Session Sheet's actual Styles/Exclude code blocks did not render in the fetched text (only its rationale and arrangement table were readable); its exclude rationale is quoted from its prose, not from its code block.

## Sources

All read 2026-12-10 via web search / page fetch (index); no live Suno generation was performed.

- Undetectr — Suno Prompts for EDM (v6 section + dubstep/riddim/brostep prompts) — https://undetectr.com/blog/suno-prompts-for-edm
- Lyro Music — Suno prompt for dubstep (updated 2026-10-06) — https://lyromusic.com/prompts/dubstep
- HookGenius — Suno Dubstep Prompts: Brostep, Melodic, Riddim Drops (May 2026) — https://hookgenius.app/learn/suno-dubstep-prompts/
- SunoDownloader — Using an AI dubstep generator to build heavy drops — http://sunodownloader.ai/blog/ai-dubstep-generator
- music2prompt — Suno v6 Prompts: How to Write Them (updated 2026-12-04) — https://music2prompt.app/blog/suno-v6-prompt-guide/
- music2prompt — Suno v6 Instrumental: How to Get No Vocals — https://music2prompt.app/blog/suno-instrumental-prompt/
- Session Sheet — Suno Dubstep prompt: Styles, BPM and song structure (updated 2026-10-27) — https://sessionsheet.com/suno-prompts/dubstep
- Genprompt — Suno Meta Tags: Song Structure Tags That Actually Work (2026-10-06) — https://www.genprompt.site/learn/suno-meta-tags-song-structure
- MusicFlowAI — EDM Lyrics Generator for Festival Drops — https://www.musicflowai.com/suno-lyrics/edm/festival-drop
- SunoMV / suno.bi — 30 Suno Prompts to Copy and Paste, by Genre (v6, 2026) — https://suno.bi/en/blog/suno-prompt-tips-guide
- ToneDraft — Suno Metatags Explained; Riddim prompt guide — https://www.tonedraft.com/en/blog/suno-metatags-guide and https://www.tonedraft.com/en/genres/riddim
- PaddyStudio — Suno Meta Tags List (updated 2026-10-14) — https://paddystudio.com/blog/suno-meta-tags-list/
- Roo — Suno Commands: The Cheat Sheet Suno Never Published (v6, 2026-11-01) — http://roo.beehiiv.com/p/suno-commands
- GitHub — suno-engineer SKILL.md (lyrics-box warning) — https://github.com/mojanuari/claude-ai-music-skills/blob/HEAD/skills/suno-engineer/SKILL.md
- GitHub — Suno best practices (v6 models, Exclude Styles) — https://github.com/bitwize-music-studio/claude-ai-music-skills/blob/HEAD/reference/suno/best-practices.md
- GitHub — SunoAI Complete Meta Tags Guide (dubstep profile, Example B) — https://github.com/entrepeneur4lyf/suno_ai_meta_tags_guide
- Creator Music Prompts — How to Stop Suno From Singing Your Prompt (2026) — https://www.creatormusicprompts.com/how-to-stop-suno-from-singing-your-prompt
- ReplayedStudio — Suno V6 Vocals Flat and Rushed? (negation/Exclude mechanism) — https://replayedstudio.com/blog/suno-v6-vocals-flat-rushed/
- TagASong — Simple Suno Guide: Lyrics Format, Style Tags & Syntax — https://tagasong.com/suno-guide-lyrics-styles-syntax/
- AI Tools Guidebook — Suno Style Descriptors Being Ignored — https://aitoolsguidebook.com/en/articles/suno-style-descriptors-ignored/
- musegen.ai — How to Use Suno AI: A Practical Walkthrough (v6-mini / Exclude availability) — https://www.musegen.ai/blog/how-to-use-suno-ai
- SONIQ — Suno Negative Prompts: How to Exclude Styles & Instruments — https://www.mysoniq.com/blog/suno-negative-prompts
