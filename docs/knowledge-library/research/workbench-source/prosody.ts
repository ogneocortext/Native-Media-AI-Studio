// Prosody & hit-craft scan — text-only lyric checks codified from the
// 2026-10-28 hit-songwriting craft research (see DATA-PLAN.md).
//
// What this is: a heuristic estimator. There is no pronouncing dictionary
// in the browser bundle, so syllable counts come from a vowel-group
// counter and stress from a function-word list + first-syllable default
// for polysyllables. That is good enough to catch the mechanical faults
// the research says are mechanical — stress clash (*CLASH), stress lapse
// (*LAPSE), parallel-line mismatch, consonant-cluster load, plosive /
// closed-vowel endings on held positions, title placement and count,
// chorus verbatim repetition, line-length budgets, breath runs — and it
// is NOT good enough to judge stress-to-beat alignment, vowel-on-actual-
// highest-note, or melisma counts. Those need melody/MIDI; this module
// flags the *risk* only, exactly as the research prescribes.
//
// Threshold provenance (kept honest in the UI copy):
//  - [Evidence] numbers come from a cited study (Tough 2017 title
//    median 9 / mode 6 in 958 Hot 100 songs; HSD first chorus ~0:42 /
//    19% in; Nunes et al. 2015 chorus repetition helps, excess word
//    repetition cancels it).
//  - [Craft] rules come from named craft sources (Pattison stable /
//    unstable tools; Blume title in first/last chorus line; EduRev
//    plosive + cluster warnings).
//  - [Heuristic — calibrate] thresholds are operational starting points
//    invented for a checker (≥3 stress run, ≥4 lapse run, syllable
//    budgets). The research found NO empirical "ideal stresses per
//    line" or "ideal syllables per line" — do not treat these as gates.

export interface ProsodyFinding {
  kind: string;
  category: "Prosody" | "Hook" | "Structure" | "Singability";
  line: number | null; // 1-based line number in the raw lyrics, when known
  message: string;
  suggestion: string;
}

export interface SectionProfile {
  name: string; // e.g. "Chorus"
  kind: string; // normalized: verse | pre-chorus | chorus | bridge | intro | outro | post-chorus | other
  startLine: number; // 1-based raw line of the first lyric line
  lines: string[];
  syllablesPerLine: number[];
  stressesPerLine: number[];
  stable: boolean; // Pattison proxy: even line count + low variance
}

export interface ProsodyStats {
  totalLyricLines: number;
  titleCount: number; // exact-phrase appearances (normalized), 0 when no title
  chorusCount: number;
  firstChorusPct: number | null; // % of lyric lines before the first chorus line
  sections: SectionProfile[];
}

const FUNCTION_WORDS = new Set([
  "the", "a", "an", "and", "or", "but", "nor", "of", "in", "on", "at", "to",
  "for", "with", "by", "from", "as", "is", "are", "was", "were", "be", "been",
  "being", "am", "it", "its", "i", "you", "he", "she", "we", "they", "me",
  "him", "her", "us", "them", "my", "your", "his", "their", "our", "this",
  "that", "these", "those", "if", "when", "than", "then", "so", "just",
  "do", "does", "did", "have", "has", "had", "will", "would", "can", "could",
  "should", "may", "might", "must", "into", "onto", "over", "under", "per",
  "via", "not", "no", "yes", "oh", "ooh",
  // Function words + sung vocables the first pass missed (found in
  // testing, 2026-10-28): "till" is a preposition, prepositional "like"
  // demotes in delivery ("feels like home"), "what" as a relative is
  // weak, and la/na vocables are sung unstressed pickups, not content.
  "till", "like", "what", "la", "na",
]);

// Common iambic (weak-STRONG) words where the first-syllable default lies.
const IAMBIC = new Set([
  "again", "away", "alive", "alone", "around", "about", "above", "across",
  "along", "among", "until", "upon", "because", "before", "behind",
  "below", "between", "beyond", "tonight", "today", "tomorrow", "forever",
  "together", "without", "within", "inside", "outside", "believe",
  "become", "begin", "forget", "remember", "another",
]);

// Weak-form contractions — sung unstressed even though they are not in
// the function-word list ("songs we'd play" is SONGZ-(w)d-PLAY, not three
// stresses). Keys are apostrophe-stripped, as normalizeWord leaves them.
const WEAK_CONTRACTIONS = new Set([
  "wed", "well", "were", "dont", "cant", "wont", "aint", "ive", "im",
  "youre", "hes", "shes", "thats", "whats", "lets", "id", "youd", "hed",
  "itll", "thatll",
]);

// Short-i (/ɪ/) words — pinched on a held/high note (EduRev "sit" test).
const CLOSED_I_WORDS = new Set([
  "sit", "hit", "bit", "fit", "lit", "pit", "ship", "chip", "trip", "slip",
  "quick", "pick", "kick", "sick", "thick", "thin", "skin", "sing", "ring",
  "bring", "thing", "king", "wing", "still", "will", "fill", "hill", "kiss",
  "miss", "wish", "fish", "give", "live", "in", "is", "it", "if", "with",
  "this", "which", "rich", "switch", "pitch",
]);

const PLOSIVE_FINAL = /(?:p|b|t|d|k|g|ck|ct)$/;

function normalizeWord(raw: string): string {
  return raw.toLowerCase().replace(/['’]/g, "").replace(/[^a-z-]/g, "");
}

/** Join sustain spellings back into the word they stretch:
 *  "lo-o-ove" -> "love", "da-a-ays" -> "days", "staaay" -> "stay". */
export function desustain(word: string): string {
  let w = word;
  if (w.includes("-")) {
    const parts = w.split("-").filter(Boolean);
    if (parts.length > 1) w = parts.join("");
  }
  // Collapse 3+ repeated letters to one ("staaay" -> "stay", "loooove" -> "love")
  w = w.replace(/([a-z])\1{2,}/g, "$1");
  // Collapse doubled vowel pairs left by joining ("daays" -> "days")
  w = w.replace(/aa+/g, "a").replace(/oo{2,}/g, "oo");
  return w;
}

/** Expand one written token into the words actually sung.
 *  Hyphenated sustain spellings ("lo-o-ove", "da-a-ays") contain a
 *  single-letter fragment and join back into one word; hyphenated
 *  compounds ("screen-name", "hand-made", "do-not-call-me-back") are
 *  separate sung words and must count/stress separately — treating
 *  "screen-name" as one word is exactly how a scanner would miss the
 *  SCREEN-NAME-DAYS clash that motivated this module. */
export function expandToken(raw: string): string[] {
  const cleaned = normalizeWord(raw);
  if (!cleaned) return [];
  if (!cleaned.includes("-")) return [desustain(cleaned)];
  const parts = cleaned.split("-").filter(Boolean);
  if (parts.length <= 1) return [desustain(cleaned)];
  if (parts.some((p) => p.length <= 1)) return [desustain(cleaned)];
  return parts.map((p) => desustain(p));
}

function countSyllablesSingle(w: string): number {
  if (!w) return 0;
  if (w.length <= 3) return 1;
  let count = 0;
  let prevVowel = false;
  const vowels = "aeiouy";
  for (const ch of w) {
    const isVowel = vowels.includes(ch);
    if (isVowel && !prevVowel) count += 1;
    prevVowel = isVowel;
  }
  // Silent final -e (but not -le after a consonant: "table" keeps 2)
  if (w.endsWith("e") && !w.endsWith("le") && count > 1) count -= 1;
  // Silent -e before a plural -s ("names" = 1) — but -es after a sibilant
  // or soft g/c IS a syllable ("pages", "wishes", "dances" = 2)
  if (w.endsWith("es") && !/(?:s|x|z|ch|sh|ge|ce)es$/.test(w) && count > 1) count -= 1;
  if (w.endsWith("ed") && !/[td]ed$/.test(w) && count > 1) count -= 1;
  return Math.max(1, count);
}

export function countSyllables(rawWord: string): number {
  return expandToken(rawWord).reduce((n, part) => n + countSyllablesSingle(part), 0);
}

function stressSingle(w: string): number[] {
  const n = countSyllablesSingle(w);
  if (n <= 1) return [FUNCTION_WORDS.has(w) || WEAK_CONTRACTIONS.has(w) ? 0 : 1];
  if (FUNCTION_WORDS.has(w)) return new Array(n).fill(0);
  if (IAMBIC.has(w)) {
    const arr = new Array(n).fill(0);
    arr[n - 1] = 1;
    return arr;
  }
  // -tion / -sion / -ic stress the penultimate syllable
  if (/(?:tion|sion|cian)$/.test(w) || w.endsWith("ic")) {
    const arr = new Array(n).fill(0);
    arr[Math.max(0, n - 2)] = 1;
    return arr;
  }
  const arr = new Array(n).fill(0);
  arr[0] = 1;
  return arr;
}

/** Stress contour for one written token: 1 = primary stress, 0 = unstressed. */
export function wordStress(rawWord: string): number[] {
  return expandToken(rawWord).flatMap((part) => stressSingle(part));
}

export interface LineAnalysis {
  text: string;
  words: string[];
  syllables: number;
  stresses: number; // primary-stress count
  contour: number[]; // per-syllable 0/1
  wordIndexBySyllable: number[]; // contour index -> words index
  maxCluster: number; // longest consonant run (phoneme-ish, across word gaps)
  clusterCount3: number; // clusters of >=3 consonants
}

export function analyzeLine(text: string): LineAnalysis {
  const words = text.split(/\s+/).map((t) => t.trim()).filter(Boolean);
  const contour: number[] = [];
  const wordIndexBySyllable: number[] = [];
  let syllables = 0;
  words.forEach((word, wi) => {
    const s = wordStress(word);
    contour.push(...s);
    for (let i = 0; i < s.length; i++) wordIndexBySyllable.push(wi);
    syllables += countSyllables(word);
  });
  // Consonant clusters. Letter digraphs that spell ONE sound (ch sh th
  // ph gh ck ng) are compressed first, or ordinary words false-positive.
  // Clusters count within a word, and across a word boundary ONLY when
  // both neighbours are content words — function words and contractions
  // reduce in sung delivery ("pages and the…" is not a cluster pile-up,
  // "next street" is).
  const parts: { word: string; content: boolean }[] = [];
  for (const word of words) {
    for (const part of expandToken(word)) {
      parts.push({ word: part, content: !FUNCTION_WORDS.has(part) && !WEAK_CONTRACTIONS.has(part) });
    }
  }
  const compress = (w: string) => w.replace(/ch|sh|th|ph|gh|ck|ng/g, "ç");
  const leadRun = (w: string) => {
    let n = 0;
    for (const ch of compress(w)) {
      if (/[bcdfghjklmnpqrstvwxzç]/.test(ch)) n += 1;
      else break;
    }
    return n;
  };
  const trailRun = (w: string) => {
    let n = 0;
    const c = compress(w);
    for (let i = c.length - 1; i >= 0; i--) {
      if (/[bcdfghjklmnpqrstvwxzç]/.test(c[i] ?? "")) n += 1;
      else break;
    }
    return n;
  };
  let maxCluster = 0;
  let clusterCount3 = 0;
  const noteRun = (n: number) => {
    if (n > maxCluster) maxCluster = n;
    if (n >= 3) clusterCount3 += 1;
  };
  for (const part of parts) {
    let run = 0;
    for (const ch of compress(part.word)) {
      if (/[bcdfghjklmnpqrstvwxzç]/.test(ch)) run += 1;
      else if (/[aeiou]/.test(ch)) {
        noteRun(run);
        run = 0;
      }
    }
    noteRun(run);
  }
  for (let i = 1; i < parts.length; i++) {
    const prev = parts[i - 1];
    const cur = parts[i];
    if (prev && cur && prev.content && cur.content) {
      noteRun(trailRun(prev.word) + leadRun(cur.word));
    }
  }
  return {
    text,
    words,
    syllables,
    stresses: contour.filter((c) => c === 1).length,
    contour,
    wordIndexBySyllable,
    maxCluster,
    clusterCount3,
  };
}

const SECTION_RE = /^\s*\[([^\]]+)\]\s*(.*)$/;

export function sectionKind(tag: string): string {
  const t = tag.toLowerCase();
  if (t.includes("pre") && t.includes("chorus")) return "pre-chorus";
  if (t.includes("post") && t.includes("chorus")) return "post-chorus";
  if (t.includes("chorus") || t.includes("hook")) return "chorus";
  if (t.includes("verse")) return "verse";
  if (t.includes("bridge")) return "bridge";
  if (t.includes("intro")) return "intro";
  if (t.includes("outro") || t.includes("tag")) return "outro";
  return "other";
}

interface RawSection {
  name: string;
  kind: string;
  startLine: number;
  lines: { raw: number; text: string }[];
}

function parseSections(lyrics: string): RawSection[] {
  const rawLines = lyrics.split("\n");
  const sections: RawSection[] = [];
  let current: RawSection = { name: "Opening", kind: "other", startLine: 1, lines: [] };
  sections.push(current);
  rawLines.forEach((raw, i) => {
    const m = raw.match(SECTION_RE);
    if (m) {
      const tag = (m[1] ?? "").trim();
      current = {
        name: tag || "Section",
        kind: sectionKind(tag),
        startLine: i + 1,
        lines: [],
      };
      sections.push(current);
      const rest = (m[2] ?? "").replace(/\([^)]*\)/g, "").trim();
      if (rest) current.lines.push({ raw: i + 1, text: rest });
      return;
    }
    const text = raw.replace(/\[[^\]]*\]/g, "").trim();
    // Parenthetical-only lines ((yeah), (ooh)) are ad-libs, not lyric lines.
    if (!text) return;
    if (/^\([^)]*\)$/.test(text)) return;
    const sung = text.replace(/\(([^)]*)\)/g, "$1").trim();
    if (sung) current.lines.push({ raw: i + 1, text: sung });
  });
  return sections.filter((s) => s.lines.length > 0);
}

function variance(xs: number[]): number {
  if (xs.length === 0) return 0;
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
  return xs.reduce((a, x) => a + (x - mean) ** 2, 0) / xs.length;
}

function normalizeForMatch(text: string): string {
  return text
    .toLowerCase()
    .split(/\s+/)
    .flatMap((w) => expandToken(w))
    .filter(Boolean)
    .join(" ");
}

export function analyzeLyrics(lyrics: string, title: string): { findings: ProsodyFinding[]; stats: ProsodyStats } {
  const findings: ProsodyFinding[] = [];
  const add = (
    kind: string,
    category: ProsodyFinding["category"],
    line: number | null,
    message: string,
    suggestion: string,
  ) => findings.push({ kind, category, line, message, suggestion });

  const sections = parseSections(lyrics);
  const profiles: SectionProfile[] = sections.map((s) => {
    const analyses = s.lines.map((l) => analyzeLine(l.text));
    const syllablesPerLine = analyses.map((a) => a.syllables);
    const stressesPerLine = analyses.map((a) => a.stresses);
    const stable =
      s.lines.length % 2 === 0 && variance(syllablesPerLine) <= 2.5 && variance(stressesPerLine) <= 1;
    return {
      name: s.name,
      kind: s.kind,
      startLine: s.lines[0]?.raw ?? s.startLine,
      lines: s.lines.map((l) => l.text),
      syllablesPerLine,
      stressesPerLine,
      stable,
    };
  });

  const totalLyricLines = sections.reduce((n, s) => n + s.lines.length, 0);
  const choruses = sections.filter((s) => s.kind === "chorus");
  const verses = sections.filter((s) => s.kind === "verse");

  // --- Per-line checks -------------------------------------------------
  for (const section of sections) {
    const isChorusLike = section.kind === "chorus" || section.kind === "post-chorus";
    section.lines.forEach((line, li) => {
      const a = analyzeLine(line.text);
      const where = `${section.name} line ${li + 1} (lyrics line ${line.raw})`;

      // 1. Stress clash — runs of primary stresses [Heuristic thresholds;
      //    *CLASH itself is phonology craft]. Calibration (from testing
      //    against a human-approved lyric): natural English stacks stressed
      //    monosyllables constantly ("blue screen light") and speech
      //    demotes them, so a bare run of 3 is a *warning* — it becomes a
      //    full flag only at 4+, or at 3 in the positions the user's own
      //    case proved matter: the hook line itself, or a run crushed
      //    against the end of a chorus line with no recovery syllable.
      const isHookLine =
        li === 0 && (section.kind === "chorus" || section.kind === "intro" || section.kind === "outro");
      let runStart = -1;
      let runLen = 0;
      const flushRun = (endIdx: number) => {
        if (runLen >= 3) {
          const startWord = a.wordIndexBySyllable[runStart] ?? 0;
          const endWord = a.wordIndexBySyllable[endIdx] ?? startWord;
          const clashWords = a.words.slice(startWord, endWord + 1).join(" ");
          const runAtEnd = endIdx === a.contour.length - 1;
          if (runLen >= 4 || isHookLine || (isChorusLike && runAtEnd)) {
            add(
              "stress_clash",
              "Prosody",
              line.raw,
              `Stress clash in ${where}: ${runLen} stressed syllables in a row ("${clashWords}") — the mouth lurches here, and the say-it test fails at tempo.`,
              `Break the run with a weak word ("of", "in those", "and") or restructure — e.g. move the sustain onto the open vowel instead of stacking stresses after it.`,
            );
          } else {
            add(
              "stress_clash_warn",
              "Prosody",
              line.raw,
              `Three stressed syllables in a row in ${where} ("${clashWords}") — noun phrases do this naturally and singers demote the middle one; only a problem if it trips the say-it test at tempo. It matters most in the hook.`,
              `Say it aloud twice at tempo; if it lurches, break it with a weak word.`,
            );
          }
        } else if (runLen === 2 && isChorusLike) {
          add(
            "stress_clash_warn",
            "Prosody",
            line.raw,
            `Two stressed syllables back-to-back in ${where} — fine if deliberate, but a chorus repeats it every time; say it aloud twice at tempo to check.`,
            `If it trips, demote one stress with a weak word between them.`,
          );
        }
        runLen = 0;
        runStart = -1;
      };
      a.contour.forEach((c, idx) => {
        if (c === 1) {
          if (runLen === 0) runStart = idx;
          runLen += 1;
        } else {
          flushRun(idx - 1);
        }
      });
      flushRun(a.contour.length - 1);

      // 2. Stress lapse — >=4 unstressed in a row [Heuristic]
      let lapse = 0;
      for (const c of a.contour) {
        lapse = c === 0 ? lapse + 1 : 0;
        if (lapse === 4) {
          add(
            "stress_lapse",
            "Prosody",
            line.raw,
            `Stress lapse in ${where}: 4+ unstressed syllables in a row read as rushed gabble where no word can land.`,
            `Give the line an anchor word — one stressed content syllable in the run.`,
          );
          break;
        }
      }

      // 12. Consonant-cluster load [Craft warning; counts Heuristic]
      if (a.maxCluster >= 5 && section.kind !== "other") {
        add(
          "consonant_cluster",
          "Singability",
          line.raw,
          `${where} has a ${a.maxCluster}-consonant cluster — clusters are the tongue-twister mechanism and blur first at tempo.`,
          `Swap one word for a vowel-led alternative, especially in fast sections.`,
        );
      } else if (isChorusLike && a.clusterCount3 >= 2) {
        add(
          "consonant_cluster",
          "Singability",
          line.raw,
          `${where} carries ${a.clusterCount3} heavy (3+) consonant clusters — a lot of mouth-work for the line that repeats most.`,
          `Keep at most one heavy cluster per chorus line; prefer short words with vowels between consonants.`,
        );
      } else if (!isChorusLike && a.clusterCount3 >= 4) {
        add(
          "consonant_cluster",
          "Singability",
          line.raw,
          `${where} carries ${a.clusterCount3} heavy (3+) consonant clusters — say it at tempo before keeping it.`,
          `Loosen one cluster; verses can carry more than a chorus, but not unlimited.`,
        );
      }

      // 10/11. Line budgets [Heuristic operationalising craft ranges]
      if (isChorusLike && a.syllables > 14) {
        add(
          "line_budget",
          "Prosody",
          line.raw,
          `${where} is ${a.syllables} syllables — over the chorus budget. The chorus should be the sparsest, most singable section.`,
          `Cut to 12 syllables or fewer; move detail to a verse.`,
        );
      } else if (isChorusLike && a.syllables > 12) {
        add(
          "line_budget",
          "Prosody",
          line.raw,
          `${where} is ${a.syllables} syllables — long for a chorus line at pop tempo (~117–120 BPM is the Hot 100 norm).`,
          `Trim if it feels crowded aloud; the hook/title line sings best at 4–9 syllables.`,
        );
      }
      if (section.kind === "verse" && a.syllables > 16) {
        add(
          "line_budget",
          "Prosody",
          line.raw,
          `${where} is ${a.syllables} syllables — long even for a verse line.`,
          `Split it or drop a clause; verses are denser than choruses, not unlimited.`,
        );
      }
      if (isChorusLike && (a.stresses === 0 || a.stresses >= 6)) {
        add(
          "hook_stresses",
          "Prosody",
          line.raw,
          `${where} has ${a.stresses} primary stresses — outside the singable 2–5 zone for a hook line (heuristic; no study fixes an ideal count).`,
          `Aim for 2–4 strong stresses the melody can land on.`,
        );
      }

      // 18. Breath — long line, no internal rest mark [Heuristic]
      if (a.syllables > 14 && !/[,;—–-]/.test(line.text)) {
        add(
          "breath",
          "Singability",
          line.raw,
          `${where} runs ${a.syllables} syllables with no comma or break — no place to breathe.`,
          `Add a rest: split the phrase or punctuate the breath point.`,
        );
      }

      // 13. Held-note risk on chorus line-final words [Evidence/Craft proxy]
      if (isChorusLike && a.words.length > 0) {
        const lastRaw = a.words[a.words.length - 1] ?? "";
        const lastParts = expandToken(lastRaw);
        const last = lastParts[lastParts.length - 1] ?? "";
        if (last && PLOSIVE_FINAL.test(last) && !last.endsWith("ing")) {
          add(
            "held_note_plosive",
            "Singability",
            line.raw,
            `${where} ends on "${lastRaw}" — a plosive-final word (/${last.slice(-1)}/) cannot be sustained; it amputates a held note.`,
            `End held lines on open vowels or continuants instead: love, go, stay, free, -ing, -m/-n/-l/-v endings. (Risk flag only — pitch decides; see the craft notes.)`,
          );
        } else if (last && CLOSED_I_WORDS.has(last)) {
          add(
            "held_note_closed_vowel",
            "Singability",
            line.raw,
            `${where} ends on "${lastRaw}" — a short-i (/ɪ/) word pinches on a high or held note (the "sit" test).`,
            `If this line end is held or high, swap to an open-vowel word (stay /eɪ/, go /oʊ/, fire /aɪ/). Mid-range lines can carry it fine.`,
          );
        }
      }
    });

    // 5. Stability profile — report for the chorus (declared intent for a
    //    chorus is "resolved" by hit convention) [Craft: Pattison]
    if (section.kind === "chorus") {
      const profile = profiles.find((p) => p.name === section.name && p.startLine === (section.lines[0]?.raw ?? 0));
      if (profile && !profile.stable && section.lines.length >= 3) {
        const odd = section.lines.length % 2 === 1;
        add(
          "section_stability",
          "Structure",
          section.lines[0]?.raw ?? null,
          `Chorus stability (Pattison): this chorus reads unstable — ${odd ? `odd line count (${section.lines.length}), ` : ""}syllables per line ${profile.syllablesPerLine.join("/")}, stresses ${profile.stressesPerLine.join("/")}. Stable structure (even lines, matched lengths and stress counts) is what makes a chorus feel resolved.`,
          `If the chorus is meant to land/resolve, even out the line lengths and stress counts. Odd/varied is the right tool for yearning verses — on purpose, not by accident.`,
        );
      }
      // 20. Chorus rhyme presence — chorus end-rhymes should be tighter
      //     than verse [Craft]. Proxy: shared line-final word endings.
      const finals = section.lines.map((l) => {
        const ws = l.text.split(/\s+/);
        return desustain(normalizeWord(ws[ws.length - 1] ?? "")).slice(-2);
      });
      const hasRhymePair = finals.some((f, i) => f.length >= 2 && finals.indexOf(f) !== i);
      if (section.lines.length >= 4 && !hasRhymePair) {
        add(
          "chorus_rhyme",
          "Structure",
          section.lines[0]?.raw ?? null,
          `No rhyming line-end pair detected in this chorus — hit choruses rhyme tighter than verses so the hook locks in.`,
          `Give at least one chorus couplet a shared ending sound.`,
        );
      }
      // 16/17. Chorus simplicity & vocabulary load [Evidence direction —
      //        hit lyrics average ~grade 2–3 (commercial SeatSmart analysis
      //        via Tough); cut-offs Heuristic]
      const chorusWords = section.lines.flatMap((l) => l.text.split(/\s+/).map((w) => desustain(normalizeWord(w)))).filter(Boolean);
      const longWords = chorusWords.filter((w) => countSyllables(w) >= 4);
      if (longWords.length > 0) {
        add(
          "chorus_simplicity",
          "Hook",
          section.lines[0]?.raw ?? null,
          `Chorus contains ${longWords.length} word(s) of 4+ syllables (${[...new Set(longWords)].slice(0, 4).join(", ")}) — the chorus should be the lowest-reading-level section: short common words, one idea per line.`,
          `Move the long word to a verse; give the chorus a word a 7-year-old knows.`,
        );
      }
      const uniqueContent = new Set(chorusWords.filter((w) => !FUNCTION_WORDS.has(w)));
      if (uniqueContent.size > 25) {
        add(
          "chorus_vocab_load",
          "Hook",
          section.lines[0]?.raw ?? null,
          `Chorus introduces ${uniqueContent.size} unique content words — a heavy memorability load for the section the audience must learn in one listen.`,
          `Repeat fewer ideas harder: hooks win on 1–2 repeated phrases, not coverage.`,
        );
      }
    }
  }

  // 3/4. Parallel-line match across verses [Craft: Pattison matching]
  if (verses.length >= 2) {
    const first = verses[0];
    if (first) {
      for (let v = 1; v < verses.length; v++) {
        const other = verses[v];
        if (!other) continue;
        const n = Math.min(first.lines.length, other.lines.length);
        for (let i = 0; i < n; i++) {
          const aLine = first.lines[i];
          const bLine = other.lines[i];
          if (!aLine || !bLine) continue;
          const da = analyzeLine(aLine.text);
          const db = analyzeLine(bLine.text);
          const delta = Math.abs(da.syllables - db.syllables);
          if (delta >= 2) {
            add(
              "parallel_syllables",
              "Prosody",
              bLine.raw,
              `Parallel-line mismatch: ${other.name} line ${i + 1} is ${db.syllables} syllables vs ${da.syllables} in ${first.name} line ${i + 1} — both must fit the same melody.`,
              `Match syllable counts within ±1 and keep stressed syllables in the same positions.`,
            );
          } else if (delta === 1 && da.stresses !== db.stresses) {
            add(
              "parallel_stress",
              "Prosody",
              bLine.raw,
              `Parallel lines ${first.name}/${other.name} line ${i + 1} differ by a syllable AND a stress count (${db.syllables}/${db.stresses} vs ${da.syllables}/${da.stresses}) — the singer will have to cram or stretch.`,
              `Align the stress contour, not just the count.`,
            );
          }
        }
      }
    }
  }

  // 8. Chorus verbatim repetition [Evidence/Craft; 90% Heuristic]
  if (choruses.length >= 2) {
    const firstNorm = (choruses[0]?.lines ?? []).map((l) => normalizeForMatch(l.text)).join("\n");
    for (let c = 1; c < choruses.length; c++) {
      const sec = choruses[c];
      if (!sec) continue;
      const norm = sec.lines.map((l) => normalizeForMatch(l.text)).join("\n");
      const aToks = firstNorm.split(/\s+/).filter(Boolean);
      const bToks = norm.split(/\s+/).filter(Boolean);
      const same = aToks.filter((t, i) => bToks[i] === t).length;
      const sim = aToks.length ? same / Math.max(aToks.length, bToks.length) : 1;
      if (sim < 0.9) {
        add(
          "chorus_verbatim",
          "Hook",
          sec.lines[0]?.raw ?? null,
          `${sec.name} is only ~${Math.round(sim * 100)}% identical to the first chorus — choruses should repeat verbatim; variation belongs in the verses and in production, not rewritten chorus words.`,
          `Paste the first chorus exactly; differentiate repeats by arrangement or a doubled final chorus instead.`,
        );
      }
    }
  }

  // 6/7. Title placement & repetition [Evidence: Tough 2017; Craft: Blume]
  const titleNorm = normalizeForMatch(title);
  let titleCount = 0;
  // Sung-form matching: the title phrase counts when its words appear in
  // sequence allowing plural/singular drift ("Screen Name Days" sung as
  // "…days of screen names" still places every title word in the hook —
  // the placement checks below distinguish exact from near matches).
  const stem = (w: string) => w.replace(/s$/, "");
  const phraseHits = (haystack: string[], needle: string[]): number => {
    if (needle.length === 0 || haystack.length < needle.length) return 0;
    let hits = 0;
    for (let i = 0; i + needle.length <= haystack.length; i++) {
      if (needle.every((w, j) => stem(haystack[i + j] ?? "") === stem(w))) hits += 1;
    }
    return hits;
  };
  const lineHasTitle = (text: string): boolean => {
    const words = normalizeForMatch(text).split(" ").filter(Boolean);
    const needle = titleNorm.split(" ").filter(Boolean);
    if (phraseHits(words, needle) > 0) return true;
    // Near match: every title word appears somewhere in the line.
    return needle.length > 0 && needle.every((w) => words.some((x) => stem(x) === stem(w)));
  };
  if (titleNorm) {
    const wholeWords = normalizeForMatch(lyrics.replace(/\[[^\]]*\]/g, " ").replace(/\([^)]*\)/g, " "))
      .split(" ")
      .filter(Boolean);
    titleCount = phraseHits(wholeWords, titleNorm.split(" ").filter(Boolean));
    // Fallback: count the title's key (last content) word if the exact
    // phrase never lands — still useful signal for placement warnings.
    if (choruses.length === 0) {
      add(
        "title_placement",
        "Hook",
        null,
        `No [Chorus] section found — the title/hook has no home. Hits put the title inside the chorus, first or last line.`,
        `Add section tags and place "${title}" in the chorus.`,
      );
    } else {
      const inChorus = choruses.some((s) => s.lines.some((l) => lineHasTitle(l.text)));
      const anywhere = sections.some((s) => s.lines.some((l) => lineHasTitle(l.text)));
      if (!anywhere && titleCount === 0) {
        add(
          "title_placement",
          "Hook",
          null,
          `Title "${title}" never appears in the lyrics — only 4% of 2014–15 Hot 100 songs omitted the title from the lyric (Tough 2017, n=958).`,
          `Build the chorus around the title phrase.`,
        );
      } else if (!inChorus) {
        add(
          "title_placement",
          "Hook",
          null,
          `Title "${title}" appears in the song but not in any chorus — Penn (via Blume) reports the title inside the chorus in 71% of 2022–23 Top-10 hits (secondary citation).`,
          `Move the title into the chorus.`,
        );
      } else {
        const firstChorus = choruses[0];
        const lines = firstChorus?.lines ?? [];
        const firstHas = lines[0] ? lineHasTitle(lines[0].text) : false;
        const lastHas = lines[lines.length - 1]
          ? lineHasTitle((lines[lines.length - 1] as { text: string }).text)
          : false;
        if (!firstHas && !lastHas) {
          add(
            "title_placement",
            "Hook",
            lines[0]?.raw ?? null,
            `Title is in the chorus but in neither its first nor its last line (Blume's convention) — bookending the chorus with the title is the strongest placement.`,
            `Open or close the chorus with "${title}".`,
          );
        }
        if (titleCount === 0) {
          add(
            "title_repetition",
            "Hook",
            lines[0]?.raw ?? null,
            `The chorus uses the title's words but never sings the exact title phrase "${title}" in sequence — hits usually sing the title verbatim (Tough 2017 median: 9 exact appearances). A sung-form hook can still work; know that it's the exception, not the norm.`,
            `If the exact phrase sings cleanly, use it at least in the chorus's first or last line.`,
          );
        }
      }
      if (titleCount > 0 && titleCount < 6) {
        add(
          "title_repetition",
          "Hook",
          null,
          `Title appears ${titleCount}× in the song — below the observed hit range (Tough 2017: median 9, mode 6, mean 11.75 across 958 Hot 100 songs). A norm, not a proven lever — Tough found no significant title-count→success correlation.`,
          `Repeat the title at least twice per chorus if it still feels natural.`,
        );
      } else if (titleCount > 25) {
        add(
          "title_repetition",
          "Hook",
          null,
          `Title appears ${titleCount}× — past the point where Nunes et al. (2015) found word-level over-repetition cancels the chorus-repetition benefit.`,
          `Let verses carry new information instead of more title repeats.`,
        );
      }
    }
  }

  // 9. Word-level over-repetition (non-title word repeated more than the
  //    title) [Evidence direction: Nunes ceiling; threshold Heuristic]
  {
    const counts = new Map<string, number>();
    for (const section of sections) {
      for (const line of section.lines) {
        for (const w of line.text.split(/\s+/)) {
          const n = desustain(normalizeWord(w));
          // Weak-form contractions ("don't", "we'll") are function
          // words in delivery — counting them as repeated content words
          // false-flags every song whose hook leans on "don't"
          // (testing, 2026-10-28: "dont repeats 16×" on a clean lyric).
          if (n && !FUNCTION_WORDS.has(n) && !WEAK_CONTRACTIONS.has(n) && n.length > 2)
            counts.set(n, (counts.get(n) ?? 0) + 1);
        }
      }
    }
    const titleWords = new Set(titleNorm.split(" ").filter(Boolean));
    for (const [word, count] of counts) {
      if (titleWords.has(word)) continue;
      if (count >= 14 && count > Math.max(titleCount, 8)) {
        add(
          "word_repetition",
          "Hook",
          null,
          `"${word}" repeats ${count}× — more than the title hook. Nunes et al. (2015): chorus repetition helps, but excess word-level repetition negates it.`,
          `Vary the word or cut repeats; save saturation for the title.`,
        );
        break;
      }
    }
  }

  // 19. Structure timing proxy [Evidence for timing; line-% Heuristic]
  let firstChorusPct: number | null = null;
  if (choruses.length > 0 && totalLyricLines > 0) {
    const first = choruses[0];
    const before = sections
      .filter((s) => (s.lines[0]?.raw ?? Infinity) < (first?.lines[0]?.raw ?? Infinity))
      .reduce((n, s) => n + s.lines.length, 0);
    firstChorusPct = Math.round((before / totalLyricLines) * 100);
    if (firstChorusPct > 33) {
      add(
        "first_chorus_position",
        "Structure",
        first?.lines[0]?.raw ?? null,
        `First chorus arrives after ${firstChorusPct}% of the lyric lines — hit timing puts it ~19% in (Hit Songs Deconstructed Top-10 average 0:42; "don't bore us, get to the chorus" ~45 s max). Line share is a text proxy for timing.`,
        `Shorten the first verse/pre-chorus, or open with the chorus (21% of 2014–15 Hot 100 songs were chorus-first).`,
      );
    }
    if (choruses.length < 3 && totalLyricLines >= 24) {
      add(
        "chorus_count",
        "Structure",
        null,
        `Only ${choruses.length} chorus occurrence(s) in a full-length lyric — three choruses is the Top-10 default (Hit Songs Deconstructed).`,
        `Add the post-bridge final chorus (often doubled).`,
      );
    }
  }
  // Post-chorus: hook-only, no new content words [Craft]
  for (const pc of sections.filter((s) => s.kind === "post-chorus")) {
    const chorusWords = new Set(
      choruses.flatMap((s) => s.lines.flatMap((l) => l.text.split(/\s+/).map((w) => desustain(normalizeWord(w))))),
    );
    const fresh = pc.lines
      .flatMap((l) => l.text.split(/\s+/).map((w) => desustain(normalizeWord(w))))
      .filter((w) => w && !FUNCTION_WORDS.has(w) && !chorusWords.has(w));
    if (fresh.length >= 3) {
      add(
        "post_chorus_content",
        "Structure",
        pc.lines[0]?.raw ?? null,
        `Post-chorus introduces new content words (${[...new Set(fresh)].slice(0, 5).join(", ")}) — a post-chorus is a secondary earworm: hook chant or vocables only, no new information.`,
        `Cut it back to the hook phrase or an "oh / na-na" vocable.`,
      );
    }
  }
  // Pre-chorus acceleration proxy [Heuristic]: line lengths should
  // shorten or hold toward the chorus in at least half the pairs.
  for (const pc of sections.filter((s) => s.kind === "pre-chorus")) {
    if (pc.lines.length >= 3) {
      const syl = pc.lines.map((l) => analyzeLine(l.text).syllables);
      let shrinking = 0;
      for (let i = 1; i < syl.length; i++) {
        if ((syl[i] ?? 0) <= (syl[i - 1] ?? 0)) shrinking += 1;
      }
      if (shrinking < (syl.length - 1) / 2) {
        add(
          "prechorus_acceleration",
          "Structure",
          pc.lines[0]?.raw ?? null,
          `Pre-chorus lines grow instead of tightening (${syl.join(" → ")} syllables) — a pre-chorus builds pressure by shortening toward the chorus, and it should point at the title without stating it.`,
          `Trim each pre-chorus line shorter than the last.`,
        );
      }
    }
  }

  // Dedup: a verbatim-repeated chorus (which is what we WANT) would
  // otherwise report every chorus finding once per occurrence. Collapse
  // findings with the same kind, same quoted text, and same line position
  // within their section; note the repeat count on the survivor.
  const deduped: ProsodyFinding[] = [];
  const seen = new Map<string, { finding: ProsodyFinding; count: number }>();
  for (const f of findings) {
    const quote = f.message.match(/"([^"]+)"/)?.[1];
    const linePos = f.message.match(/line (\d+)/)?.[1] ?? "";
    // With a quoted span, kind+quote+section-position identifies the
    // finding. Without one (budgets, hook-stress counts), the raw
    // message embeds the absolute lyrics line number, which differs per
    // chorus occurrence and defeated dedup entirely (testing,
    // 2026-10-28: the same chorus budget finding reported 3×) — so
    // normalize digits out of the fallback key.
    const key = quote
      ? `${f.kind}|${quote}|${linePos}`
      : `${f.kind}|${f.message.replace(/\d+/g, "#")}|${linePos}`;
    const existing = seen.get(key);
    if (existing) {
      existing.count += 1;
    } else {
      const copy = { ...f };
      seen.set(key, { finding: copy, count: 1 });
      deduped.push(copy);
    }
  }
  for (const { finding, count } of seen.values()) {
    if (count > 1) finding.message += ` [Same finding in ${count} places — repeated sections report once.]`;
  }

  return {
    findings: deduped,
    stats: { totalLyricLines, titleCount, chorusCount: choruses.length, firstChorusPct, sections: profiles },
  };
}

/** Convenience wrapper used by the preflight validator: messages only. */
export function scanProsody(lyrics: string, title: string): ProsodyFinding[] {
  if (!lyrics.trim()) return [];
  return analyzeLyrics(lyrics, title).findings;
}
