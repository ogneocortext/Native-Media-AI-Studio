// Preflight: lyric contamination + pronunciation scan and per-engine output
// validation, ported from the studio repo —
//   packages/backend/app/services/lyric_safety.py  (scan_lyrics)
//   packages/backend/app/services/music_prompt_generator.py (validate_output)
//
// Philosophy from the original: flag-for-review, never silently rewrite.
// Findings carry a suggestion; the user decides. Bracketed section tags
// ([Verse], [Chorus]) are legitimate and are stripped before scanning.

export type PlatformId = "suno_v6" | "minimax_30" | "happyshrimp_20" | "lyria_35";

export interface Finding {
  kind: string;
  line: number | null;
  text: string;
  suggestion: string;
  message: string;
}

const INSTRUCTION_PATTERNS = [
  /do not change any words/i,
  /sing exactly as written/i,
  /here are the lyrics/i,
  /here is the (song|lyrics|track)/i,
  /below (is|are) the lyrics/i,
  /\bi('ve| have) written\b/i,
  /\bas an ai\b/i,
  /^of course,? here/i,
  /^certainly,? here/i,
  /^note:/i,
  /^remember to\b/i,
  /^make sure to\b/i,
  /^keep in mind\b/i,
];
const INSTRUCTION_RE = new RegExp(
  INSTRUCTION_PATTERNS.map((r) => r.source).join("|"),
  "i",
);

// Placeholder / repeat directives: shorthand a human reader expands
// mentally ("[Chorus] — same as above", "Repeat chorus twice then
// fade") but an engine sings literally, word for word. Found in testing
// (2026-10-28): the workbench's own lyric drafts circulate in exactly
// this shorthand, and nothing flagged it.
const PLACEHOLDER_RES = [
  /\bsame as above\b/i,
  /^repeat\s+(the\s+)?(chorus|verse|bridge|pre-?chorus|hook|intro|outro)\b/i,
  /^(chorus|verse|bridge|pre-?chorus|hook)\s+(again|×\s?2|x\s?2)\b/i,
];

const PRODUCTION_WORDS = [
  "wobble",
  "growl bass",
  "reese",
  "reese bass",
  "bpm",
  "time signature",
  "producer tag",
  "metronome",
  "count in",
  "count-in",
  "punch in",
  "punch-in",
  "sidechain",
  "bass drop",
  "beat drop",
];
const PRODUCTION_RES = PRODUCTION_WORDS.map(
  (w) => new RegExp(`\\b${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i"),
);
const TAKE_RE = /\btake\s+\d+\b/i;
const BRACKET_RE = /\[[^\]\n]*\]/g;
const ABBREV_RE = /\b(?:[A-Z]\.){2,}(?:[A-Z]\.?)?/;

function stripTags(line: string): string {
  return line.replace(BRACKET_RE, "").trim();
}

export function parseBpm(value: string | null | undefined): number | null {
  if (!value) return null;
  const m = String(value).match(/\d+(?:\.\d+)?/);
  return m ? parseFloat(m[0]) : null;
}

function isCapsChant(line: string): boolean {
  const letters = [...line].filter((ch) => /[A-Za-z]/.test(ch));
  return letters.length >= 4 && letters.every((ch) => ch === ch.toUpperCase() && /[A-Z]/.test(ch));
}

/** Port of scan_lyrics: contamination + pronunciation hazards in lyrics. */
export function scanLyrics(lyrics: string, bpm: number | null): Finding[] {
  const findings: Finding[] = [];
  const lines = lyrics.split("\n");
  const add = (kind: string, line: number | null, text: string, suggestion: string, message: string) =>
    findings.push({ kind, line, text, suggestion, message });

  lines.forEach((raw, i) => {
    const idx = i + 1;
    const content = stripTags(raw);
    if (!content) return;
    const instruction = content.match(INSTRUCTION_RE);
    if (instruction) {
      const hit = instruction[0].trim();
      add(
        "instruction_text",
        idx,
        hit,
        "Delete this line — it is not a lyric. Put directions in the Style field.",
        `Lyric line ${idx} looks like an instruction/preface ('${hit}') — engines sing it literally. Delete it or move it to Style.`,
      );
      return;
    }
    const placeholder = PLACEHOLDER_RES.map((re) => content.match(re)).find(Boolean);
    if (placeholder) {
      const hit = (placeholder?.[0] ?? "").trim();
      add(
        "placeholder_text",
        idx,
        hit,
        "Write the repeated section out in full — engines sing placeholders literally.",
        `Lyric line ${idx} is a placeholder ('${hit}') — engines sing it literally, word for word. Write the section out in full before pasting.`,
      );
      return;
    }
    for (const pattern of PRODUCTION_RES) {
      const hit = content.match(pattern);
      if (hit) {
        add(
          "production_direction",
          idx,
          hit[0],
          "Move production notes to the Style/prompt field, or reword the line.",
          `Production-direction word '${hit[0]}' in lyric line ${idx} may get sung — move it to Style or reword.`,
        );
        break;
      }
    }
    const takeHit = content.match(TAKE_RE);
    if (takeHit) {
      add(
        "production_direction",
        idx,
        takeHit[0],
        "Remove take markers from lyrics.",
        `'${takeHit[0]}' in lyric line ${idx} looks like a studio take marker — engines will sing it. Remove it.`,
      );
    }
    if (isCapsChant(content)) {
      const preview = content.slice(0, 42) + (content.length > 42 ? "..." : "");
      add(
        "caps_chant",
        idx,
        preview,
        "Use mixed case; put delivery direction in [bracketed] section tags.",
        `ALL-CAPS lyric line ${idx} ('${preview}') risks chant/shout delivery — use mixed case and put direction in [tags].`,
      );
    }
    const abbrev = content.match(ABBREV_RE);
    if (abbrev) {
      const plain = abbrev[0].replace(/\./g, "");
      add(
        "abbreviation_periods",
        idx,
        abbrev[0],
        `Write it without periods: ${plain}.`,
        `Abbreviation '${abbrev[0]}' (line ${idx}) with periods stumbles — write '${plain}'.`,
      );
    }
  });

  // Density heuristic: near-continuous vocals at high BPM slur.
  if (bpm !== null && bpm >= 135) {
    const lyricLines = lines.map(stripTags).filter(Boolean);
    if (lyricLines.length >= 12) {
      const avgWords = lyricLines.reduce((sum, l) => sum + l.split(/\s+/).length, 0) / lyricLines.length;
      if (avgWords > 9) {
        add(
          "dense_vocals",
          null,
          `${lyricLines.length} lines, ~${Math.round(avgWords)} words/line`,
          "Add rests, breaks, or ad-lib space between phrases.",
          `Dense vocals at ${bpm} BPM (${lyricLines.length} lines averaging ~${Math.round(avgWords)} words) risk slurring — add rests/breaks.`,
        );
      }
    }
  }
  return findings;
}

import { scanProsody } from "./prosody";

const STUMBLE_PRONE = [
  "strengths", "sixths", "twelfths", "rural", "jewelry", "squirrel",
  "colonel", "worcestershire", "isthmus", "anemone", "otorhinolaryngologist",
  "synecdoche", "abysmal", "nocturnal",
];

export interface OutputDraft {
  title: string;
  style: string;
  exclude: string;
  lyrics: string;
}

export interface BriefLike {
  tempo: string;
  instrumental: boolean;
  timeline: boolean;
  trickyWords: string;
  genre: string;
  exclude?: string;
  language?: string;
  key?: string;
  /** Lyria constrained fields (tool-design consult) — optional so
   *  older callers keep compiling; the Lyria drift checks use them
   *  when present. */
  tempoLock?: boolean;
  hookLine?: string;
  duration?: string;
}

/** One preflight warning. `soft` marks the scanner's deliberately
 *  downgraded tier (stress_clash_warn — natural stress stacks the code
 *  itself says are only a problem if they trip the say-it test). The UI
 *  renders soft items as muted NOTEs so the handful of hard FLAGs stay
 *  visible in a long list (testing, 2026-10-28: a clean, user-approved
 *  lyric produced 28 identically-styled FLAG rows, 16 of them soft). */
export interface PreflightWarning {
  text: string;
  soft: boolean;
}

/** Port of validate_output: structural checks on the paste-boxes for the
 *  chosen engine, plus the lyric scan. Returns human-readable warnings. */
export function validateOutput(platform: PlatformId, data: OutputDraft, brief: BriefLike): PreflightWarning[] {
  const warnings: PreflightWarning[] = [];
  const push = (text: string, soft = false) => warnings.push({ text, soft });
  const { title, style, lyrics, exclude } = data;
  if (title && title.length > 100) {
    push(`Title ${title.length} chars exceeds the ~100-char title field; shorten it.`);
  }
  if (platform === "suno_v6") {
    if (style.length > 1000) {
      push(`Style prompt ${style.length} chars exceeds Suno 1000-char field; front-load key tags.`);
    }
    const tags = style.split(",").map((t) => t.trim()).filter(Boolean);
    if (tags.length > 10) {
      push(`${tags.length} descriptors — trim to 5-8 to avoid mush.`);
    }
    if (lyrics.trim() && !lyrics.includes("[Verse]") && !lyrics.includes("[Chorus]")) {
      push("Add [Verse]/[Chorus] section tags to lyrics for structure.");
    }
    if (exclude && exclude.length > 500) {
      push("Exclude Styles is very long; keep it to a few comma-separated tags.");
    }
  } else if (platform === "minimax_30") {
    if (style.length > 2000) push("Prompt exceeds MiniMax 2000-char limit.");
    if (lyrics.length > 3500) push("Lyrics exceed MiniMax 3500-char limit.");
    // Density target (owner's ruling, 2026-12-29): his own working
    // MiniMax style texts run 1,750-2,000 chars; the thin 600-1,000
    // char briefs are what produced slow, dull takes. A sparse brief
    // may legitimately land shorter — this flags the thin zone, it
    // does not demand padding.
    if (style.trim() && style.length < 1200) {
      push(
        `MiniMax Style brief is ${style.length} chars — the working target is 1,750-2,000 chars of dense concrete detail (named gear, frequencies, mix placement, the vocal cast described like a person). Thin briefs are what produced slow, dull takes.`,
      );
    }
    // Lyric-sheet length: song length is lyric-driven only, and the
    // song ends when the words run out — a sheet well under ~1,800
    // chars will likely come out short. The working shape is a sheet
    // written toward the full 3,500-char limit.
    if (lyrics.trim() && lyrics.length < 1800) {
      push(
        `MiniMax lyrics run ${lyrics.length} chars — well under the 3,500-char limit. The song ends when the words run out, so a sheet this short will likely come out short. Write toward the full 3,500 (repeat whole sections, written out in full each time).`,
      );
    }
    if (brief.instrumental && lyrics.trim()) {
      push("Instrumental mode: clear the lyrics and let the prompt carry the arrangement.");
    }
    if (brief.exclude?.trim()) {
      push(
        "MiniMax has no exclude field — the web form takes positives only. Fold the Exclude styles wording into the Style box as positive statements (say what the track is, not what it isn't).",
      );
    }
    if (/add your section-level evolution|placeholder/i.test(style)) {
      push(
        "The Style box still contains placeholder / instruction text — MiniMax would read it as part of the prompt. Replace it with the actual arrangement before pasting.",
      );
    }
    // The caption format's record in the owner's own library (full
    // read 2026-12-29: 139 tracks, 21 marked liked): 0-for-21 in his
    // liked tracks, 4-for-4 in his judged-terrible set. His house
    // format is Shape A labelled lines (Genre: / Mood: / Tempo: /
    // Key: / Instruments: / Vocals: / Production:) or a Shape B prose
    // paragraph — flag the caption hard when it shows up.
    if (/\[Global Metadata\]/i.test(style)) {
      push(
        "This Style uses the [Global Metadata] Structured Caption — in your own MiniMax library (read in full 2026-12-29) the caption format has a 0-for-21 record in your liked tracks and a 4-for-4 record in your judged-terrible set (Let It Burn V2.3/V2.4, Unchanged V1/V1.2). Rewrite it in Shape A labelled lines — Genre: / Mood: / Tempo: / Key: / Instruments: / Vocals: / Production: — or as one dense Shape B prose paragraph.",
      );
    }
    if (lyrics.trim()) {
      // The lyrics box holds only words that get sung (the owner's
      // rule, earned in April 2026 after stage directions in a sheet
      // got sung back at him): parentheses are only for short singable
      // ad-libs like (yeah) or (ooh). A long parenthetical, or one
      // carrying direction words, is an instruction or stage direction
      // MiniMax will sing literally — flag it hard.
      const PAREN_DIRECTION_WORDS =
        /\b(drums?|guitar|bass|beat|kick|snare|fade|repeat|louder|softer|faster|slower|build|drop|enters?|breakdown|instrumental|solo|echo|whisper|shout|singing|rapping|music|silence|pause)\b/i;
      lyrics.split("\n").forEach((rawLine, i) => {
        if (/^\s*\[/.test(rawLine)) return; // notes after a section tag are a web-app feature
        for (const m of rawLine.matchAll(/\(([^)]+)\)/g)) {
          const inner = (m[1] ?? "").trim();
          const wordCount = inner.split(/\s+/).filter(Boolean).length;
          if (wordCount > 4 || PAREN_DIRECTION_WORDS.test(inner)) {
            push(
              `Parenthetical direction '(${inner})' in MiniMax lyric line ${i + 1} — MiniMax sings parentheses as words. Parentheses are only for short singable ad-libs like (yeah) or (ooh); move directions and production cues into the Styles box, and describe harmonies in the Vocals: line.`,
            );
          }
        }
      });
      // Production terms inside lyric lines get sung literally — the
      // lyrics box holds only words that get sung. (BPM and sidechain
      // are already caught by the shared contamination scan below;
      // these are the MiniMax-specific additions.)
      const MM_PRODUCTION_TERMS: [RegExp, string][] = [
        [/\b808s?\b/i, "808"],
        [/\bcowbell\b/i, "cowbell"],
        [/\bhi[-\s]?hats?\b/i, "hi-hat"],
        [/\bsub[-\s]?bass\b/i, "sub-bass"],
      ];
      const lyricLines = lyrics.split("\n");
      for (const [re, label] of MM_PRODUCTION_TERMS) {
        const idx = lyricLines.findIndex((l) => re.test(stripTags(l)));
        if (idx >= 0) {
          push(
            `Production term '${label}' in MiniMax lyric line ${idx + 1} — MiniMax sings lyric lines literally, instrument names included. Move instrument and production words into the Styles box; the lyrics box holds only words that get sung.`,
          );
        }
      }
      // Bracket tags outside the canonical tag set: no web-app tag
      // list is published, so anything else may not survive the render.
      const MINIMAX_TAG_KEYS = new Set([
        "intro", "verse", "prechorus", "chorus", "postchorus",
        "interlude", "bridge", "hook", "buildup", "solo",
        "instrumental", "inst", "outro",
      ]);
      const offenders = new Set<string>();
      for (const m of lyrics.matchAll(/\[([^\]\n]+)\]/g)) {
        const key = (m[1] ?? "").trim().toLowerCase().replace(/\s+\d+$/, "").replace(/[\s-]+/g, "");
        if (!MINIMAX_TAG_KEYS.has(key)) offenders.add(`[${m[1]}]`);
      }
      if (offenders.size > 0) {
        push(
          `Bracket tags outside MiniMax's canonical tag set: ${[...offenders].join(", ")} — stick to [Intro] [Verse] [Pre-Chorus] [Chorus] [Post-Chorus] [Interlude] [Bridge] [Hook] [Build Up] [Solo] [Instrumental] [Outro].`,
        );
      }
      // Sections lengthen a song more than words do; very few sections
      // risks a short, abruptly-ending render. Web-app length is
      // lyric-driven only (no length setting) and varies a lot take to
      // take.
      const sectionCount = (lyrics.match(/^\s*\[[^\]]+\]/gm) ?? []).length;
      if (sectionCount > 0 && sectionCount < 5) {
        push(
          `Only ${sectionCount} lyric sections — on the web app, song length is lyric-driven only (there is no length setting) and varies widely take to take; a full-length sheet runs toward the 3,500-char limit across ~10 sections, with whole sections repeated in full. Add sections if you want a full-length song; abrupt endings usually mean too few.`,
          true,
        );
      }
    }
    // Only English and Mandarin are officially documented for MiniMax;
    // measured lyric-word accuracy falls off sharply for other languages.
    const lang = (brief.language ?? "").trim().toLowerCase();
    if (lang && lang !== "english" && lang !== "en") {
      push(
        `MiniMax singing in ${brief.language}: only English and Mandarin are officially documented, and a 2026-12-12 benchmark measured lyric-word accuracy at Japanese 86, English 77, Hindi 50, Spanish 34, Mandarin 31, French 10. Keep the Style brief in English, lyrics in ${brief.language}, and expect accuracy loss.`,
        true,
      );
    }
  } else if (platform === "happyshrimp_20") {
    if (style.length > 5000) push("Prompt exceeds HappyShrimp 5000-char box.");
    const genreWords = brief.genre.replace(/\//g, ",").split(",").map((g) => g.trim()).filter(Boolean);
    if (genreWords.length > 2) {
      push("HappyShrimp is weak at genre fusions — pick one anchor genre instead of blending.");
    }
    // Tempo rule (twice-verified in the field on 2.0): the platform
    // reads tempo loosely, so the brief must carry the BPM as an
    // explicit number — in the Tempo field or written into the prompt.
    if (parseBpm(brief.tempo) === null && !/\d+(?:\.\d+)?\s*bpm/i.test(style)) {
      push(
        "No BPM number in this HappyShrimp brief — 2.0 reads tempo loosely and a brief without an explicit BPM drags. State the tempo as a number (e.g. '134 BPM'); if a take still comes back slow, raise the stated BPM as the single changed variable.",
      );
    }
  } else if (platform === "lyria_35") {
    if (lyrics.trim() && !lyrics.includes("Lyrics:") && !style.includes("Lyrics:")) {
      push("Prefix custom lyrics with 'Lyrics:' for Lyria 3.5.");
    }
    if (exclude.trim()) {
      push("Lyria 3.5 has no negative prompting — describe what you want instead of pasting Exclude.");
    }
    if (brief.timeline && !style.includes("[0:") && !style.includes("[00:")) {
      push("Timeline requested but no [mm:ss] marks found — add a timestamped timeline to the prompt.");
    }
    // Gemini-tuned shape checks (2026-12-30 rebuild): the brief is a
    // short set of labelled paragraphs with the numbers front-loaded
    // on line 1. Lyria tries to obey everything, so density past the
    // labelled blocks flattens the track — these flags keep a pasted
    // or hand-edited brief in the tuned shape.
    if (style.trim()) {
      const firstLine = style.split("\n").map((l) => l.trim()).find(Boolean) ?? "";
      // Tempo / key belong on the first line, stated once — Lyria
      // weights the first tokens heaviest.
      if (!/\d+(?:\.\d+)?\s*bpm/i.test(firstLine)) {
        push(
          "Lyria brief: no BPM number on the first line — Lyria weights the first tokens heaviest, so the tempo belongs up front with the genre, key, time signature and duration, stated once. A brief that buries the tempo is how a 110 BPM song comes back at 99.",
        );
      }
      const keyNeedle = (brief.key ?? "").trim().toLowerCase().replace(/^(key of|in)\s+/, "");
      const keyOnFirstLine = keyNeedle
        ? firstLine.toLowerCase().includes(keyNeedle)
        : /\b(key of\s+)?[a-g][#b]?\s+(major|minor)\b/i.test(firstLine);
      if (!keyOnFirstLine) {
        push(
          "Lyria brief: the key is missing from the first line — state it up front with the BPM (e.g. 'Funk rap, 110 BPM, G major, 4/4, 2 minutes 30 seconds'), not buried later in the brief.",
        );
      }
      // Bar counts / per-bar choreography: Lyria can't count bars.
      const barHit = style.match(
        /\b\d+\s*-\s*bar\b|\b\d+\s+bars?\b|\bbars?\s+\d+\b|\bevery\s+\d+\s+bars?\b/i,
      );
      if (barHit) {
        push(
          `Lyria brief: bar counting ('${barHit[0]}') — Lyria can't count bars, and per-bar choreography is exactly the instruction density that flattens a track. Name sections instead (Hook / Verse / Spoken Bridge) and let one Arrangement contrast rule carry the movement.`,
        );
      }
      // Numeric mix instructions: dB values and reverb seconds map to
      // no Lyria control — effect words only.
      const dbHit = style.match(/\b\d+(?:\.\d+)?\s*dB\b/i);
      if (dbHit) {
        push(
          `Lyria brief: a dB number ('${dbHit[0]}') in the mix instructions — Lyria has no control that maps to it. Mix in effect words only: forward, dry, bright, short reverb.`,
        );
      }
      const reverbLine = style
        .split("\n")
        .find(
          (l) =>
            /reverb/i.test(l) &&
            (/\d+(?:\.\d+)?\s*(s|sec|seconds?)\b/i.test(l) ||
              /\b(half|quarter)\s+(of\s+)?a\s+second\b/i.test(l)),
        );
      if (reverbLine) {
        push(
          "Lyria brief: the reverb is timed in seconds — Lyria has no reverb-time control. Say it in effect words instead ('very short reverb', 'no wash').",
        );
      }
      // Instruction density beyond the labelled blocks.
      const LYRIA_LABEL = /^(lead vocal|hook vocal|structure|instruments|arrangement|call and response|mix|lyrics)\s*:/i;
      const paragraphs = style.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
      const labelHits = style.match(
        /(^|\n)\s*(lead vocal|hook vocal|structure|instruments|arrangement|call and response|mix|lyrics)\s*:/gi,
      );
      if (!labelHits) {
        push(
          "Lyria brief: no labelled blocks — the tuned shape is short labelled paragraphs (Lead vocal / Hook vocal / Structure / Instruments / Arrangement / Call and response / Mix) under a numbers-first line. A dense block of instructions is the style Lyria flattens worst.",
        );
      } else if (paragraphs.length > 1) {
        const extras = paragraphs.slice(1).filter((p) => !LYRIA_LABEL.test(p));
        if (extras.length > 0) {
          push(
            `Lyria brief: ${extras.length} instruction block${extras.length === 1 ? "" : "s"} beyond the labelled blocks — Lyria tries to obey everything, so instructions past Lead vocal / Hook vocal / Structure / Instruments / Arrangement / Call and response / Mix flatten the track into a generic loop. Fold each one into a labelled block or cut it.`,
          );
        }
      }
      // Stray quoted prompt words can leak into the vocal and get
      // sung. The one intentional exception is the call-and-response
      // answer token, quoted inside the Call and response block.
      const crBlock = paragraphs.find((p) => /^call and response\s*:/i.test(p)) ?? "";
      const hookBlockForQuotes = paragraphs.find((p) => /^hook vocal\s*:/i.test(p)) ?? "";
      const allowedTokens = new Set(
        [...`${crBlock}\n${hookBlockForQuotes}`.matchAll(/["“”]([^"“”]+)["“”]/g)]
          .map((m) => (m[1] ?? "").trim().toLowerCase())
          .filter(Boolean),
      );
      const styleBeforeLyrics = style.split(/\n\s*lyrics\s*:/i)[0] ?? style;
      const strays = new Set<string>();
      for (const m of styleBeforeLyrics.matchAll(/["“”]([^"“”]{1,40})["“”]/g)) {
        const token = (m[1] ?? "").trim();
        if (token && !allowedTokens.has(token.toLowerCase())) strays.add(token);
      }
      if (strays.size > 0) {
        push(
          `Lyria brief: quoted word${strays.size === 1 ? "" : "s"} (${[...strays].map((s) => `"${s}"`).join(", ")}) outside the call-and-response answer and the hook line — prompt words in quotes can leak into the vocal and get sung. The call-and-response token and the hook line are the only literal lyric words that belong in the brief; unquote or cut the rest.`,
        );
      }
      // --- Tool-design consult checks (2026-12-30): drift checks are
      // hard FLAGs, flattening checks prominent. These run on the
      // assembled brief text, so a hand-edited or AI-generated brief
      // is held to the same shape as an assembled one.
      const styleBlocks = style.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
      const firstBlock = styleBlocks[0] ?? "";
      const afterFirstLine = styleBlocks.slice(1).join("\n\n");
      const briefBpm = parseBpm(brief.tempo);
      // Tempo repetitions: at most twice total, and the second one is
      // only legitimate as the tempo-lock repetition in Hook vocal.
      const tempoHits = [...style.matchAll(/(\d+(?:\.\d+)?)\s*bpm/gi)];
      if (tempoHits.length > 2) {
        push(
          `Lyria brief: the tempo is stated ${tempoHits.length} times — each anchor is stated once (numbers line, plus the tempo-lock repetition in Hook vocal when it is on). Extra tempo statements are drift bait.`,
        );
      } else if (tempoHits.length > 1 && brief.tempoLock === false) {
        push(
          "Lyria brief: the tempo is stated more than once with tempo-lock OFF — with the lock off, tempo appears only in the numbers line. Turn tempo-lock on if the Hook vocal repetition is deliberate.",
        );
      }
      // Conflicting anchors: two different tempos, keys, or durations
      // anywhere in the brief.
      const distinctTempos = new Set(tempoHits.map((m) => m[1]));
      if (distinctTempos.size > 1) {
        push(
          `Lyria brief: conflicting tempos (${[...distinctTempos].map((t) => `${t} BPM`).join(" vs ")}) — one tempo, stated in the numbers line (plus the tempo-lock repetition). Lyria splits the difference and drifts.`,
        );
      }
      const KEY_RE = /\b([a-g][#b]?)\s+(major|minor)\b/gi;
      const distinctKeys = new Set(
        [...style.matchAll(KEY_RE)].map((m) => `${(m[1] ?? "").toLowerCase()} ${m[2]?.toLowerCase()}`),
      );
      if (distinctKeys.size > 1) {
        push(
          `Lyria brief: conflicting keys (${[...distinctKeys].join(" vs ")}) — one key, in the numbers line only. Check for a duplicate before changing the key.`,
        );
      }
      // Durations are compared as total seconds, so one duration
      // written as two units ("2 minutes 30 seconds" = 150) is a
      // single anchor, not a conflict.
      const DUR_RE = /(\d+(?:\.\d+)?)\s*minutes?(?:\s+(\d+(?:\.\d+)?)\s*seconds?)?|(\d+(?:\.\d+)?)\s*seconds?/gi;
      const distinctDurations = new Set(
        [...style.matchAll(DUR_RE)].map((m) =>
          m[3] !== undefined
            ? Math.round(parseFloat(m[3]))
            : Math.round(parseFloat(m[1] ?? "0") * 60 + (m[2] ? parseFloat(m[2]) : 0)),
        ),
      );
      if (distinctDurations.size > 1) {
        push(
          `Lyria brief: conflicting durations (${[...distinctDurations].map((s) => `${s}s`).join(" vs ")}) — one duration, in the numbers line only.`,
        );
      }
      // Key repeated after the numbers line.
      if (keyNeedle && afterFirstLine.toLowerCase().includes(keyNeedle)) {
        push(
          "Lyria brief: the key is repeated after the numbers line — the key is stated once, up front. A repeated key reads as a second anchor.",
        );
      }
      // Vocal brief with no hook line: the hook line lives in the
      // Hook vocal block, quoted, and nowhere else.
      const hookBlock = styleBlocks.find((p) => /^hook vocal\s*:/i.test(p)) ?? "";
      const hookLineFromBrief = (brief.hookLine ?? "").trim();
      const hookLineInBlock = /hook line\s*"[^"]+"/i.test(hookBlock) || (hookLineFromBrief !== "" && hookBlock.includes(hookLineFromBrief));
      if (!brief.instrumental && !hookLineInBlock) {
        push(
          "Lyria brief: vocal brief with no hook line — add the hook line (at most ~8 words) to the Hook vocal block. It lives there and nowhere else in the brief.",
        );
      }
      if (hookLineFromBrief && hookLineFromBrief.split(/\s+/).filter(Boolean).length > 8) {
        push(
          `Lyria brief: the hook line is ${hookLineFromBrief.split(/\s+/).filter(Boolean).length} words — keep it to ~8 words or fewer; shorten an over-long hook line before touching anything else in the vocal.`,
        );
      }
      // Genre: exactly one block carries it. Vocal briefs carry it in
      // the numbers line (the verified placement); instrumental
      // briefs carry it at the start of the Instruments block.
      const genreLabel = (brief.genre ?? "").split(",")[0]?.trim().toLowerCase() ?? "";
      if (genreLabel) {
        const genreBlocks = styleBlocks.filter((p) => p.toLowerCase().includes(genreLabel));
        if (genreBlocks.length === 0) {
          push(
            "Lyria brief: the genre is missing — one genre label, in the numbers line (or at the start of the Instruments block for an instrumental brief).",
          );
        } else if (genreBlocks.length > 1) {
          push(
            `Lyria brief: the genre ('${brief.genre.split(",")[0]?.trim()}') appears in ${genreBlocks.length} blocks — it belongs in exactly one (the numbers line; the Instruments block for an instrumental brief). A second genre mention splits the anchor.`,
          );
        }
      }
      // Structure: one clean sentence — no numbers, no "x2", no
      // "bars", no line breaks inside the block.
      const structureBlock = styleBlocks.find((p) => /^structure\s*:/i.test(p)) ?? "";
      if (structureBlock) {
        const bad = structureBlock.match(/\d+\s*bars?\b|\bbars?\b|\bx\s?2\b|\d+\s*-\s*bar\b/i) ??
          (/\d/.test(structureBlock.replace(/^structure\s*:/i, "")) ? structureBlock.match(/\d+/) : null);
        if (bad) {
          push(
            `Lyria brief: the Structure block contains '${bad[0]}' — Structure is one sentence listing every section occurrence in order, with no numbers, no 'x2' compression, and no bar counts.`,
          );
        }
        if (structureBlock.includes("\n")) {
          push(
            "Lyria brief: the Structure block breaks across lines — write it as one clean sentence listing every section in order.",
          );
        }
      }
      // Negation language anywhere in the brief text.
      const negation = style.match(/\b(no|not|without|avoid|never|exclude)\b/i);
      if (negation) {
        push(
          `Lyria brief: negation language ('${negation[0]}') — Lyria has no negative prompting, and a switched-off block is shown by its absence, never by a sentence saying there is none. Describe what the track is.`,
        );
      }
      // Adjective load: Lyria flattens under descriptive pile-up.
      const ADJECTIVES = new Set([
        "warm", "spacious", "dry", "punchy", "airy", "intimate", "wide", "vintage",
        "bright", "dark", "heavy", "light", "smooth", "gritty", "playful", "confident",
        "bouncy", "upbeat", "satirical", "funky", "crisp", "round", "prominent", "loud",
        "driving", "melodic", "rhythmic", "energetic", "joyful", "tender", "raw", "short",
        "deep", "soft", "hard", "fast", "slow", "full", "sparse", "steady",
      ]);
      // The fixed arrangement-shape names are one structured choice,
      // not descriptive pile-up, so their words are stripped before
      // counting — the budget targets adjectives beyond the choices.
      const countAdjectives = (text: string) => {
        const stripped = text
          .replace(/sparse to full|builds steadily|full throughout|drops to sparse in bridge/gi, " ")
          .toLowerCase();
        return (stripped.match(/[a-z][a-z-]*/g) ?? []).filter((w) => ADJECTIVES.has(w)).length;
      };
      const totalAdjectives = countAdjectives(style);
      if (totalAdjectives > 8) {
        push(
          `Lyria brief: ${totalAdjectives} adjectives across the brief — more than 8 total flattens the track. Mood is carried by genre, vocal timbre/delivery, and the arrangement shape, not by adjective pile-up.`,
        );
      }
      for (const block of styleBlocks.slice(1)) {
        const n = countAdjectives(block);
        if (n > 3) {
          push(
            `Lyria brief: one block carries ${n} adjectives — more than 3 in a single block is the density Lyria flattens worst. Cut it back to the structured choices.`,
          );
          break;
        }
      }
      // An instrument name followed within a few words by a verb:
      // per-instrument parts are choreography, not roles.
      const instrumentsBlock = styleBlocks.find((p) => /^instruments\s*:/i.test(p)) ?? "";
      if (instrumentsBlock) {
        const verbHit = instrumentsBlock.match(
          /\b(plays|playing|arpeggiates|arpeggiating|strums|strumming|pulses|pulsing|drives|driving|soars|soaring)\b/i,
        );
        if (verbHit) {
          push(
            `Lyria brief: an instrument part ('${verbHit[0]}') in the Instruments block — instruments are names by role only (Rhythm / Bass / Harmony / Colour). A name followed by a verb for what it plays is per-instrument choreography.`,
          );
        }
      }
      // Reference comparisons.
      const comparison = style.match(/\blike\b|\bin the style of\b|\bsimilar to\b/i);
      if (comparison) {
        push(
          `Lyria brief: a reference comparison ('${comparison[0]}') — name the traits themselves instead of comparing to an artist or another track.`,
        );
      }
      // Length target: 120-180 words (warn under 100 / over 200).
      const wordCount = style.trim().split(/\s+/).filter(Boolean).length;
      if (wordCount > 0 && wordCount < 100) {
        push(
          `Lyria brief: ${wordCount} words — under the 100-word floor of the 120-180 target. Anchors are probably missing: check the numbers line, both vocal blocks, Structure, Instruments by role, Arrangement, and Mix are all present.`,
          true,
        );
      } else if (wordCount > 200) {
        push(
          `Lyria brief: ${wordCount} words — over the 200-word overload line (target 120-180). Lyria tries to obey everything; cut blocks back to the structured choices instead of adding prose.`,
        );
      }
      // Keep the first-block reference so the drift checks above stay
      // anchored to the numbers line even when it is the only block.
      void firstBlock;
      void briefBpm;
    }
  }
  if (!style && !lyrics && !title) {
    push("Nothing in the paste-boxes yet — assemble from the form or generate.");
  }
  if (lyrics.trim()) {
    const stumbled = STUMBLE_PRONE.filter((w) => new RegExp(`\\b${w}\\b`, "i").test(lyrics)).sort();
    if (stumbled.length > 0) {
      push(`Stumble-prone words in lyrics (${stumbled.join(", ")}) — respell or replace before pasting.`);
    }
    const tricky = brief.trickyWords.replace(/,/g, "\n").split("\n").map((t) => t.trim().toLowerCase()).filter(Boolean);
    const unhandled = tricky.filter((t) => new RegExp(`\\b${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i").test(lyrics));
    if (unhandled.length > 0) {
      push(`Previously stumbled words still verbatim (${unhandled.join(", ")}) — respell them (e.g. stretched vowels) or swap them out.`);
    }
    if (platform === "lyria_35") {
      const longWords = [...new Set([...lyrics.matchAll(/[A-Za-z]{11,}/g)].map((m) => m[0]))].filter(
        (w) => w.toLowerCase() !== "instrumental",
      );
      if (longWords.length > 3) {
        push(
          `Lyria pronounces worse than Suno v6-mini — simplify long words (${longWords.slice(0, 5).join(", ")}) or test on v6-mini first.`,
        );
      }
    }
    for (const finding of scanLyrics(lyrics, parseBpm(brief.tempo))) {
      push(finding.message);
    }
    // Prosody & hit-craft scan (2026-10-28 research): stress clash/lapse,
    // parallel-line match, clusters, held-note risk, title placement and
    // repetition, chorus verbatim, budgets, structure. Heuristic text-only
    // estimator — flags risk, never rewrites. See lib/prosody.ts header.
    for (const finding of scanProsody(lyrics, title)) {
      push(
        `${finding.category} — ${finding.message} Fix: ${finding.suggestion}`,
        finding.kind.endsWith("_warn"),
      );
    }
  }
  // House rules (the user's standing lyric rules, labeled as such).
  if (/\bzona\b/i.test(lyrics) || /\bzona\b/i.test(style)) {
    push('House rule: "Zona" appears — you banned that word from your lyrics. Swap it (e.g. "the Valley").');
  }
  if (/in the style of/i.test(style) || /in the style of/i.test(lyrics)) {
    push('House rule: "in the style of …" is artist-imitation shorthand — name the style itself instead (e.g. "Memphis drift phonk").');
  }
  return warnings;
}
