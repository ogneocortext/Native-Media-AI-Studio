// Deterministic assembly: builds the paste-boxes straight from the brief
// form using each engine's documented formula (PLATFORM_SPECS). No model
// involved — this always works, including when generation fails, which is
// the whole point of the standalone page.

import type { PlatformId } from "./preflight";

export interface BriefForm {
  theme: string;
  genre: string;
  mood: string;
  tempo: string;
  key: string;
  vocal: string;
  instruments: string;
  language: string;
  dialect: string;
  trickyWords: string;
  duration: string;
  exclude: string;
  useCase: string;
  lyricStyle: string;
  /** Lyria labelled-block fields (2026-12-30 rebuild): one field per
   *  block of the Gemini-tuned Lyria brief. Other engines ignore them. */
  structure: string;
  hookVocal: string;
  arrangement: string;
  callResponse: string;
  mix: string;
  /** Lyria constrained fields (Gemini tool-design consult, 2026-12-30):
   *  structured vocal choices, hook line, ordered section list,
   *  instruments by role, fixed arrangement shape, call-and-response
   *  toggle/pattern, fixed-list mix words, tempo-lock toggle. Other
   *  engines ignore them. */
  tempoLock: boolean;
  hookLine: string;
  vocalRegister: string;
  vocalTimbre: string;
  vocalDelivery: string;
  hookRegister: string;
  hookTimbre: string;
  hookDelivery: string;
  sections: string[];
  instRhythm1: string;
  instRhythm2: string;
  instBass: string;
  instHarmony: string;
  instColour: string;
  arrangementShape: string;
  callResponseOn: boolean;
  callResponsePattern: string;
  mixWords: string[];
  instrumental: boolean;
  timeline: boolean;
}

/** Fixed Lyria vocabularies (Gemini tool-design consult): the Lyria
 *  form picks from these lists instead of free text, so two briefs
 *  can be compared field by field and a version diff names the one
 *  changed field. */
export const LYRIA_KEYS = [
  "C major", "G major", "D major", "A major", "E major", "F major",
  "A minor", "E minor", "B minor", "D minor", "G minor", "F# minor",
] as const;
export const LYRIA_GENRES = [
  "Funk rap", "Memphis phonk", "Drift phonk", "Boom bap", "Lo-fi hip hop",
  "Dream pop", "Synthwave", "Indie folk", "Neo-soul", "R&B", "House",
  "Techno", "Ambient", "Cinematic ambient", "J-pop", "Bossa nova",
  "Rock anthem", "Piano ballad",
] as const;
export const LYRIA_DURATIONS = [
  "30 seconds", "1 minute", "1 minute 30 seconds", "2 minutes",
  "2 minutes 30 seconds", "3 minutes", "3 minutes 30 seconds", "4 minutes",
] as const;
export const LYRIA_REGISTERS = [
  "Bass", "Baritone", "Tenor", "Alto", "Mezzo-soprano", "Soprano",
  "Low male", "Mid male", "High male", "Low female", "Mid female",
  "High female", "Group chant, 4-6 voices", "Mixed group",
] as const;
export const LYRIA_TIMBRES = [
  "Warm", "Bright", "Raspy", "Smooth", "Gritty", "Airy", "Rich", "Dry",
] as const;
export const LYRIA_DELIVERIES = [
  "Playful and confident", "Fast and bouncy", "Laid-back", "Urgent",
  "Smooth and melodic", "Punchy and rhythmic", "Chant-style, unison",
  "Soft and close", "Belted",
] as const;
export const LYRIA_SECTIONS = [
  "Intro", "Hook", "Verse", "Pre-Chorus", "Chorus", "Post-Chorus",
  "Spoken Bridge", "Bridge", "Instrumental Break", "Outro",
] as const;
export const LYRIA_ARRANGEMENT_SHAPES = [
  "Sparse to Full", "Builds Steadily", "Full Throughout", "Drops to Sparse in Bridge",
] as const;
/** The expansion sentence each fixed shape carries in the Arrangement
 *  block — one contrast rule, stated the same way every time so a
 *  version diff shows the shape change and nothing else. */
export const LYRIA_ARRANGEMENT_EXPANSIONS: Record<string, string> = {
  "Sparse to Full":
    "Verses carry the rhythm and bass only, and each hook arrives with every instrument in.",
  "Builds Steadily":
    "Each section adds one layer, and the final hook is the biggest point of the song.",
  "Full Throughout":
    "Every section carries the complete instrument set from the first section to the last.",
  "Drops to Sparse in Bridge":
    "Sections carry every instrument, the bridge drops to one instrument and the vocal, then the final hook returns with every instrument in.",
};
export const LYRIA_MIX_WORDS = [
  "Warm", "Spacious", "Dry", "Punchy", "Airy", "Intimate", "Wide", "Vintage",
] as const;

/** Word count of an assembled brief (the Lyria length target is
 *  120-180 words; the count is shown live, never truncated). */
export function briefWordCount(text: string): number {
  const t = text.trim();
  return t ? t.split(/\s+/).length : 0;
}

export interface Assembled {
  title: string;
  style: string;
  exclude: string;
  lyrics: string;
}

const clean = (s: string) => s.trim().replace(/\s+/g, " ");
const splitList = (s: string) =>
  s.split(",").map((x) => x.trim()).filter(Boolean);

/** Compose a title from the theme when the user hasn't got one: first few
 *  words of the theme, title-cased. Only used as an editable starting point. */
function titleFromTheme(theme: string): string {
  const words = clean(theme).split(" ").filter(Boolean).slice(0, 5);
  if (words.length === 0) return "";
  return words
    .map((w) => (w.length > 2 ? w[0]!.toUpperCase() + w.slice(1) : w))
    .join(" ");
}

/** Deterministic MiniMax Production-line section arc: the brief's
 *  instruments named with their roles, then a compact section arc
 *  (intro establishes, verses carry, chorus lifts, bridge
 *  drops/contrasts, outro resolves). Built entirely from brief fields
 *  — never placeholder or instruction text, because whatever lands
 *  in the Style box gets pasted into MiniMax verbatim. */
function minimaxArrangementLine(
  brief: BriefForm,
  parts: { genre: string; mood: string; instruments: string },
): string {
  const inst = splitList(parts.instruments);
  const lead = inst[0];
  const rest = inst.slice(1);
  const texture = lead ?? (parts.genre ? `${parts.genre} instrumentation` : "the main instrumentation");
  const bits: string[] = [];
  bits.push(
    `Intro: ${texture} sets the groove${parts.mood ? ` and the ${splitList(parts.mood)[0] ?? parts.mood} mood` : ""} first`,
  );
  if (brief.instrumental) {
    bits.push(
      rest.length > 0
        ? `verses: ${rest[0]} carries the melodic theme over the groove, developing it in stages`
        : "verses: the lead texture carries the melodic theme over the groove, developing it in stages",
    );
    bits.push("chorus: full lift, every layer in, energy and width at their peak");
    bits.push("bridge: drums drop out, thins to a contrasting solo passage, then builds back");
    bits.push("outro: resolves on the lead texture, fades to a clean stop");
  } else {
    bits.push(
      rest.length > 0
        ? `verses: lean under the vocal, ${rest[0]} supporting without crowding it`
        : "verses: lean under the vocal, supporting the story without crowding it",
    );
    bits.push(
      lead
        ? `chorus: full lift, ${lead} drives the hook, energy peaks`
        : "chorus: full lift, energy peaks behind the hook",
    );
    bits.push("bridge: drops back, sparser and darker, then rebuilds to the final chorus");
    bits.push("outro: peels away and the vocal closes the story");
  }
  return bits.join("; ") + ".";
}

/** Genre texture expansions for the MiniMax Genre line, matched on
 *  keywords in the brief's own genre field — the concrete sound-world
 *  words the owner's liked briefs carry, without inventing a genre he
 *  didn't name. */
const MINIMAX_GENRE_TEXTURE: [RegExp, string][] = [
  [/phonk/, "classic sample-led underground tape sound"],
  [/boom\s?bap/, "dusty sample chops and hard dry drums, no polish"],
  [/\btrap\b/, "dark modern trap sound, sparse and heavy in the low end"],
  [/house/, "four-on-the-floor club sound, warm and driving"],
  [/techno/, "repetitive machine groove, dark warehouse sound"],
  [/ambient/, "slow-moving texture music, space over rhythm"],
  [/folk/, "acoustic and close, the room sound kept in"],
  [/rock/, "live-band sound, amps and real drums, no grid polish"],
  [/jazz/, "live small-combo sound, brushes and upright warmth"],
  [/soul|r&b|rnb/, "warm band sound, Rhodes-and-bass pocket, gospel-tinged backing"],
  [/funk/, "tight pocket playing, everything locked to the bass line"],
  [/country/, "front-porch band sound, fiddle and fingerpicked guitar up front"],
  [/metal/, "down-tuned and aggressive, double-kick drive, walls of guitar"],
  [/punk/, "fast, raw, three-chord drive, recorded loud and close"],
  [/blues/, "small-room band sound, the guitar answering the vocal line by line"],
  [/reggae|dub/, "deep bass-and-drum foundation, echo on the off-beats"],
  [/afrobeat/, "interlocking percussion and guitar figures, horn stabs, long groove"],
  [/synthwave|retrowave/, "analog synth arps and gated drums, night-drive sheen"],
  [/lo[-\s]?fi/, "dusty, wobbling, low-pass warmth over everything"],
];

function minimaxGenreTexture(genre: string): string {
  for (const [re, texture] of MINIMAX_GENRE_TEXTURE) {
    if (re.test(genre)) return texture;
  }
  return "";
}

/** Per-instrument detail for the MiniMax Instruments line: each named
 *  instrument gets its role, frequency pocket, and place in the mix,
 *  matched on keywords in the brief's own instrument names. This is
 *  how Assemble reaches the owner's working density — detail about
 *  the instruments he named, never new instruments he didn't. */
const MINIMAX_INSTRUMENT_DETAIL: [RegExp, string][] = [
  [/\b808\b/, "tuned to the root, long decay, sub energy mono below 100 Hz, ducking lightly against the kick"],
  [/sub[-\s]?bass/, "felt more than heard, mono below 100 Hz, out of the vocal's way"],
  [/kick/, "hard transient, low thump around 60-80 Hz, dead center"],
  [/snare/, "cracks on the backbeat, short dry tail, just left of center"],
  [/clap/, "layered over the snare, dry and wide, small-room tight"],
  [/hi[-\s]?hat|closed hat/, "tight 16th ticks, high-passed above 8 kHz, right of center"],
  [/open hat/, "short sizzling accents on the off-beats, high and wide"],
  [/cowbell/, "carries a simple repetitive melodic riff, dry and bright around 800 Hz, forward in the mix"],
  [/sample|loop/, "looped tight with the seams audible, warm midrange body, up front as the lead texture"],
  [/piano|keys/, "close-mic'd and dry, midrange-forward, under the vocal"],
  [/guitar/, "dry and close, off-center, chords stabbing not strumming"],
  [/bass guitar|electric bass/, "round and low, locked to the kick, mono below 120 Hz"],
  [/\bbass\b/, "round and low, locked to the kick, kept out of the sub's pocket"],
  [/synth|pad/, "wide stereo layer at the edges, low in level, felt as atmosphere"],
  [/strings?|violin|cello/, "sustained lines under the choruses, wide and behind the lead"],
  [/horn|brass|trumpet|sax/, "short stabs answering the vocal, bright and dry, off-center"],
  [/vinyl|crackle|tape hiss|hiss/, "underneath everything as texture, low in the mix"],
  [/shaker|tambourine/, "steady 16ths at the edge of the mix, high-passed and quiet"],
  [/percussion|conga|bongo/, "hand-played feel, off-center, dry with a short room tail"],
  [/organ/, "sustained chords under the verses, warm and slightly left of center"],
  [/flute|whistle/, "short melodic answers between vocal lines, bright and dry"],
  [/bell|chime|music box/, "sparse high figures, wide stereo echoes, space around them"],
  [/drums?|beat/, "dry and punchy, every hit close and centered"],
];

/** One Instruments-line entry. An entry the user already wrote out
 *  with its own detail (>45 chars) stays verbatim; a bare name gains
 *  the matched detail. Level 1 shortens each detail to its first
 *  clause — the fit fallback when a very full brief would otherwise
 *  push the Style box past the 2,000-char cap. */
function minimaxInstrumentPhrase(name: string, level: 0 | 1): string {
  const item = name.trim();
  if (item.length > 45) return item;
  for (const [re, detail] of MINIMAX_INSTRUMENT_DETAIL) {
    if (re.test(item)) {
      const use = level === 1 ? (detail.split(", ")[0] ?? detail) : detail;
      return `${item} — ${use}`;
    }
  }
  return level === 1
    ? item
    : `${item} — placed clearly in the mix with its own frequency pocket, level steady under the lead`;
}

/** Lyria duration for the numbers-first line: "2-minute song" reads as
 *  "2 minutes", "90-second clip" as "90 seconds", "2:30 song" as "2:30".
 *  Anything else (e.g. "full song") passes through as written. */
function lyriaDurationText(duration: string): string {
  const d = clean(duration);
  if (!d) return "";
  if (/^full\b/i.test(d)) return d;
  return d
    .replace(/(\d+(?:\.\d+)?)\s*-\s*minutes?\b/gi, "$1 minutes")
    .replace(/(\d+(?:\.\d+)?)\s*-\s*seconds?\b/gi, "$1 seconds")
    .replace(/\s+(song|clip)$/i, "")
    .trim();
}

/** Join structured vocal choices (register / timbre / delivery) into
 *  one descriptive phrase. Falls back to the legacy free-text field
 *  when no choice is set (presets that predate the constrained form). */
function vocalPhrase(
  register: string,
  timbre: string,
  delivery: string,
  fallback: string,
): string {
  const parts: string[] = [];
  const reg = clean(register);
  const tim = clean(timbre);
  const del = clean(delivery);
  if (reg) parts.push(reg);
  if (tim) parts.push(`${tim.toLowerCase()} timbre`);
  if (del) parts.push(`${del.charAt(0).toLowerCase()}${del.slice(1)} delivery`);
  if (parts.length > 0) return parts.join(", ");
  return clean(fallback).replace(/\.+$/, "");
}

/** Parse a legacy free-text structure string into an ordered section
 *  list: split on commas, drop any "x2"-style compression token and
 *  bar counts — the assembled Structure sentence lists every section
 *  occurrence in order, never compressed. */
function sectionsFromLegacy(structure: string): string[] {
  return clean(structure)
    .split(",")
    .map((s) => s.trim().replace(/\s+x\s?\d+$/i, "").replace(/\b\d+\s*bars?\b/gi, "").trim())
    .filter(Boolean);
}

/** The Gemini-tuned Lyria 3.5 brief (rebuilt 2026-12-30 on the
 *  song-brief tuning; constrained fields + versioning folded in from
 *  the tool-design consult the same day). Lyria tries to obey
 *  everything, so the brief is SHORT, LABELLED, and built from
 *  constrained choices rather than free text:
 *    line 1 — genre, BPM, key, time signature, duration, stated once
 *             (numbers front-loaded; Lyria weights the first tokens
 *             heaviest). Genre stays in this line — the placement
 *             verified against the approved "Put It In The Library"
 *             brief; the tool-design consult's genre-in-Lead-Vocal
 *             placement was NOT adopted (open point with the owner).
 *    Lead vocal / Hook vocal — structured register / timbre /
 *             delivery choices; the hook line lives in Hook vocal
 *             only; the tempo-lock repetition ("at [N] BPM") lives
 *             there too, and only when the toggle is on;
 *    Structure — ONE sentence listing every section occurrence in
 *             order, never "x2", never bar counts;
 *    Instruments — names by role only (Rhythm / Bass / Harmony /
 *             Colour), never a name followed by a verb;
 *    Arrangement — one fixed energy shape plus its fixed expansion;
 *    Call and response — only when the toggle is on; when off, the
 *             block is omitted entirely, never negated;
 *    Mix — 2-4 words from the fixed list, never numbers.
 *  Mood adjectives and theme/story prose are never emitted. Language
 *  reaches the brief only inside Lead vocal, once, as "sung in
 *  [language]", and only when it is not English; never for an
 *  instrumental brief, and never with a dialect note. Instrumental
 *  briefs omit Lead vocal and Hook vocal entirely (absence is the
 *  signal) and move genre to the start of the Instruments block.
 *  Blocks the brief leaves empty are omitted, never padded. */
function assembleLyria(brief: BriefForm): string {
  // Genre is a single label: the first entry of the genre field wins.
  const genre = clean(brief.genre).split(",")[0]?.trim() ?? "";
  const tempo = clean(brief.tempo);
  const key = clean(brief.key);
  const vocal = clean(brief.vocal);
  const language = clean(brief.language);
  const instrumentalTrack =
    brief.instrumental || /\binstrumental\b/i.test(vocal) || /\bno vocals?\b/i.test(vocal);

  // Tempo is numeric only: the first number in the tempo field is the
  // BPM; feel words and ranges never reach the brief.
  const bpmMatch = tempo.match(/\d+(?:\.\d+)?/);
  const bpm = bpmMatch ? bpmMatch[0].replace(/\.0$/, "") : "";
  // Time signature: stated in the tempo/key field when present,
  // otherwise the default 4/4 the verified brief carries.
  const sigMatch = `${tempo} ${key}`.match(/\b\d+\s*\/\s*\d+\b/);
  const sig = sigMatch ? sigMatch[0].replace(/\s+/g, "") : "4/4";
  const durationText = lyriaDurationText(brief.duration);

  const blocks: string[] = [];

  // Numbers line (fixed order, each anchor stated once here — plus the
  // tempo-lock exception in Hook vocal). For an instrumental brief the
  // genre leaves this line and starts the Instruments block instead.
  const head: string[] = [];
  if (!instrumentalTrack && genre) head.push(genre);
  if (bpm) head.push(`${bpm} BPM`);
  if (key) head.push(key);
  head.push(sig);
  if (durationText) head.push(durationText);
  blocks.push(`${head.join(", ")}.`);

  if (!instrumentalTrack) {
    const lead = vocalPhrase(brief.vocalRegister, brief.vocalTimbre, brief.vocalDelivery, vocal);
    if (lead) {
      const sung =
        language && language.toLowerCase() !== "english" ? `, sung in ${language}` : "";
      blocks.push(`Lead vocal: ${lead}${sung}.`);
    }
    // Hook vocal: structured choices + the hook line (here and nowhere
    // else) + the tempo-lock repetition (here and nowhere else).
    const hookDesc = vocalPhrase(
      brief.hookRegister,
      brief.hookTimbre,
      brief.hookDelivery,
      brief.hookVocal,
    );
    const hookLine = clean(brief.hookLine);
    const hookParts: string[] = [];
    if (hookDesc) hookParts.push(hookDesc);
    if (hookLine) hookParts.push(`hook line "${hookLine}"`);
    if (hookParts.length > 0) {
      const lock = brief.tempoLock && bpm ? ` at ${bpm} BPM` : "";
      blocks.push(`Hook vocal: ${hookParts.join(", ")}${lock}.`);
    } else if (brief.tempoLock && bpm) {
      // Tempo-lock with no hook description yet: the repetition still
      // needs its home in the Hook vocal block.
      blocks.push(`Hook vocal: group voices together at ${bpm} BPM.`);
    }
  }

  const sections = brief.sections.length > 0 ? brief.sections : sectionsFromLegacy(brief.structure);
  if (sections.length > 0) blocks.push(`Structure: ${sections.join(", ")}.`);

  // Instruments by role — names only, no verbs, no parts. Rhythm
  // carries at most 2 names; Bass / Harmony / Colour at most 1 each.
  const roleBits: string[] = [];
  const rhythm = [clean(brief.instRhythm1), clean(brief.instRhythm2)].filter(Boolean);
  if (rhythm.length > 0) roleBits.push(`Rhythm — ${rhythm.join(", ")}`);
  if (clean(brief.instBass)) roleBits.push(`Bass — ${clean(brief.instBass)}`);
  if (clean(brief.instHarmony)) roleBits.push(`Harmony — ${clean(brief.instHarmony)}`);
  if (clean(brief.instColour)) roleBits.push(`Colour — ${clean(brief.instColour)}`);
  if (roleBits.length > 0) {
    const prefix = instrumentalTrack && genre ? `${genre} — ` : "";
    blocks.push(`Instruments: ${prefix}${roleBits.join("; ")}.`);
  } else if (clean(brief.instruments)) {
    // Legacy fallback (presets): the instruments field as a name list.
    const names = splitList(clean(brief.instruments)).slice(0, 5).join(", ");
    const prefix = instrumentalTrack && genre ? `${genre} — ` : "";
    if (names) blocks.push(`Instruments: ${prefix}${names}.`);
  }

  const shape = clean(brief.arrangementShape);
  if (shape) {
    const expansion = LYRIA_ARRANGEMENT_EXPANSIONS[shape];
    blocks.push(`Arrangement: ${shape}.${expansion ? ` ${expansion}` : ""}`);
  } else if (clean(brief.arrangement)) {
    blocks.push(`Arrangement: ${clean(brief.arrangement).replace(/\.+$/, "")}.`);
  }

  // Call and response: toggle-gated. Off = the block is absent, never
  // a sentence saying there is none.
  if (brief.callResponseOn) {
    const pattern = clean(brief.callResponsePattern) || clean(brief.callResponse);
    if (pattern) blocks.push(`Call and response: ${pattern.replace(/\.+$/, "")}.`);
  }

  // Mix: fixed-list words only, 2-4 of them, never numbers. A legacy
  // free-text mix contributes only the words that are on the list.
  let mixWords = brief.mixWords.filter((w) =>
    (LYRIA_MIX_WORDS as readonly string[]).includes(w),
  );
  if (mixWords.length === 0 && clean(brief.mix)) {
    const legacy = clean(brief.mix).toLowerCase();
    mixWords = LYRIA_MIX_WORDS.filter((w) => legacy.includes(w.toLowerCase()));
  }
  if (mixWords.length > 0) blocks.push(`Mix: ${mixWords.slice(0, 4).join(", ")}.`);

  return blocks.join("\n\n");
}

export function assemble(platform: PlatformId, brief: BriefForm, trayTags: string[]): Assembled {
  const genre = clean(brief.genre);
  const mood = clean(brief.mood);
  const tempo = clean(brief.tempo);
  const vocal = clean(brief.vocal);
  const instruments = clean(brief.instruments);
  const theme = clean(brief.theme);
  const key = clean(brief.key);
  const duration = clean(brief.duration);
  const language = clean(brief.language);
  const title = titleFromTheme(theme);
  // Lyria has no negative prompting and the MiniMax web form has no
  // exclude field at all — neither gets an Exclude box, so assembly
  // never emits one for them.
  const exclude = platform === "lyria_35" || platform === "minimax_30" ? "" : clean(brief.exclude);

  if (platform === "suno_v6") {
    // Formula: Genre+Era, Mood, 2-3 Instruments, Vocal, Production.
    // Tray tags lead when present — in Suno the early tags weigh most.
    const parts: string[] = [];
    if (trayTags.length > 0) parts.push(...trayTags);
    else if (genre) parts.push(genre);
    if (mood) parts.push(...splitList(mood).slice(0, 3));
    if (instruments) parts.push(...splitList(instruments).slice(0, 3));
    if (vocal) parts.push(vocal);
    if (tempo) parts.push(tempo.toLowerCase().includes("bpm") ? tempo : `${tempo} BPM`);
    if (brief.instrumental) parts.unshift("instrumental only");
    if (language && language.toLowerCase() !== "english") parts.push(`${language} lyrics`);
    return { title, style: parts.join(", "), exclude, lyrics: "" };
  }

  if (platform === "minimax_30") {
    // The owner's proven house format (his MiniMax library read in
    // full 2026-12-29: 139 tracks, 21 liked — none of the 21 uses the
    // three-section Structured Caption; the only 4 caption tracks are
    // the two pairs he judged terrible). SHAPE A, the default: short
    // labelled lines in this exact order — Genre: / Mood: / Tempo: /
    // Key: / Instruments: / Vocals: / Production: — with tempo and
    // key as numbers on their own lines, a specific vocal cast, and
    // concrete production detail. (Shape B, one dense prose paragraph,
    // is the accepted alternate — Assemble always builds Shape A.)
    // DENSITY TARGET: 1,750-2,000 chars for a full brief — the range
    // of the owner's own working MiniMax style texts (Chips & Chains
    // V3 is ~1,750 chars). The thin 600-1,000-char briefs this builder
    // used to emit are what produced slow, dull takes (his verdict on
    // the 2026-12-29 Let It Burn V3 pair), so every label carries
    // dense concrete detail: named instruments and gear with
    // frequencies and mix placement, the vocal cast described like a
    // person. Sparse briefs land shorter. Built entirely from brief
    // fields — never placeholder or instruction text.
    const instList = splitList(instruments);
    const leadInst = instList[0];
    const themeClause = theme ? theme.replace(/\.$/, "").toLowerCase() : "";
    const texture = genre ? minimaxGenreTexture(genre) : "";
    const buildLines = (level: 0 | 1 | 2): string[] => {
      const lines: string[] = [];
      lines.push(
        `Genre: ${genre || "Song"}${texture ? `, ${texture}` : ""}${themeClause ? ` — ${themeClause}` : ""}`,
      );
      if (mood) lines.push(`Mood: ${mood}`);
      if (tempo) {
        lines.push(`Tempo: ${tempo.toLowerCase().includes("bpm") ? tempo : `${tempo} BPM`}`);
      }
      if (key) lines.push(`Key: ${key}`);
      if (instruments) {
        lines.push(
          `Instruments: ${instList.map((n) => minimaxInstrumentPhrase(n, level === 2 ? 1 : 0)).join(", ")}`,
        );
      }
      if (brief.instrumental) {
        lines.push(
          `Vocals: none — instrumental; ${leadInst ?? (genre ? `${genre} instrumentation` : "the main texture")} carries the lead melodic role, phrased like a sung line with clear attacks and breathing space between phrases; no vocal samples, chops, or choir pads anywhere in the track`,
        );
      } else {
        const ls = clean(brief.lyricStyle);
        const vocalCore = vocal || `${genre || "Song"} lead vocal`;
        // Skip the stock delivery clause when the cast text already
        // carries its own delivery description.
        const delivery = ls
          ? /deliver/i.test(ls)
            ? ls
            : `${ls} delivery`
          : /deliver/i.test(vocalCore)
            ? ""
            : "clear, rhythmic delivery locked to the groove";
        lines.push(
          `Vocals: ${vocalCore}${delivery ? `; ${delivery}` : ""}${language && language.toLowerCase() !== "english" ? `, sung in ${language}` : ""}; one lead voice only, a real person in a real room — chest resonance, consonants crisp, breaths audible between phrases; sits dry, close, and centered at the front of the mix; self-harmonies of the lead only, stacked under the chorus; plate reverb, short slap delay, gentle saturation, no heavy pitch correction`,
        );
      }
      const productionDetail =
        level === 0
          ? "low end owned by kick and sub-bass alone — mono below 100 Hz, nothing else down there; lead element dry and centered, loudest in the mix; melodic layers wide, lead texture up front; percussion and hats at the edges; tape-saturated master, loud but not crushed"
          : "tight low end, a dry centered lead, wide secondary layers, tape-saturated master";
      lines.push(
        `Production: ${productionDetail}. Section arc: ${minimaxArrangementLine(brief, { genre, mood, instruments })}`,
      );
      return lines;
    };
    // Fit ladder: full detail first; then the short Production block;
    // then first-clause instrument details — so a full brief lands in
    // the 1,750-2,000 target band instead of blowing the 2,000 cap.
    let style = buildLines(0).join("\n");
    if (style.length > 2000) style = buildLines(1).join("\n");
    if (style.length > 2000) style = buildLines(2).join("\n");
    if (style.length > 2000) {
      // Extreme brief (very long user fields): trim at a clause
      // boundary so the box still ends on complete words.
      const cut = style.lastIndexOf(", ", 1995);
      style = (cut > 1200 ? style.slice(0, cut) : style.slice(0, 2000)).trimEnd();
    }
    return { title, style, exclude, lyrics: "" };
  }

  if (platform === "happyshrimp_20") {
    // Formula: Situation + Genre + Voice + Instruments + Tempo + Arc — a
    // natural-language scene, not a tag stack.
    const bits: string[] = [];
    if (theme) bits.push(theme);
    if (genre) bits.push(`A ${genre} song`);
    if (mood) bits.push(`Mood: ${mood}`);
    if (vocal) bits.push(`Voice: ${vocal}`);
    if (instruments) bits.push(`Built on ${instruments}`);
    if (tempo) bits.push(`Tempo ${tempo.toLowerCase().includes("bpm") ? tempo : `${tempo} BPM`}, energy rises toward the final chorus`);
    if (duration) bits.push(`Length: ${duration}`);
    if (brief.instrumental) bits.push("Instrumental, no vocals");
    return { title, style: bits.join(". ") + (bits.length ? "." : ""), exclude: "", lyrics: "" };
  }

  // lyria_35 — the Gemini-tuned labelled-paragraph brief (see
  // assembleLyria above): numbers front-loaded on line 1, then short
  // labelled blocks. No Exclude box (Lyria has no negative prompting).
  return { title, style: assembleLyria(brief), exclude: "", lyrics: "" };
}
