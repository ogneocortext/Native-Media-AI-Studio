/**
 * timingPairing — pair lyric lines with the beat grid and section boundaries.
 *
 * The transcription service (faster-whisper) and the audio analysis (librosa)
 * run independently: words carry absolute timestamps, and beats/sections carry
 * their own. They share one time base (seconds from file start), so a word at
 * 7.51 s is the same instant as a beat at 7.50 s — but nothing *pairs* them. A
 * word can land mid-beat and a section can change mid-word.
 *
 * `pairLyricsToBeats` closes that gap as a pure function:
 *   - marks `phraseStart` on the first line, after a long gap, and on a section
 *     change, so phrase pulses and section transitions line up;
 *   - snaps each line's start to the nearest beat or section boundary within a
 *     tolerance, so a line that Whisper placed 40 ms off the downbeat lands on
 *     it.
 *
 * It never mutates its input and returns new objects, so callers can keep the
 * raw transcription in state and derive the paired view (no effect loops).
 */

/** Minimal shape a line must expose to be pairable. */
export interface PairableLine {
  start: number;
  end: number;
  section?: string;
}

/** A line after pairing. `start` may have been snapped; `snapped` says so. */
export type PairedLine<T extends PairableLine> = T & {
  phraseStart: boolean;
  snapped: boolean;
};

export interface PairingOptions {
  /** Max distance (s) a line start may move to reach a beat/boundary. Default 0.15. */
  beatSnapToleranceSec?: number;
  /** Gap (s) between a line's start and the previous line's end that begins a new phrase. Default 1.0. */
  phraseGapSec?: number;
  /** Also snap to section boundaries, not just beats. Default true. */
  alignToSections?: boolean;
}

const DEFAULTS: Required<PairingOptions> = {
  beatSnapToleranceSec: 0.15,
  phraseGapSec: 1.0,
  alignToSections: true,
};

/** Nearest value in `targets` to `t`, or null when none is within `tol`. */
function nearestWithin(
  targets: readonly number[],
  t: number,
  tol: number,
): number | null {
  let best: number | null = null;
  let bestDist = tol;
  for (const target of targets) {
    const d = Math.abs(target - t);
    if (d <= bestDist) {
      bestDist = d;
      best = target;
    }
  }
  return best;
}

/**
 * Pair lyric lines with beats and section boundaries.
 *
 * @param lines   Lyric lines (raw transcription / LRC / library timing).
 * @param beats   Beat times in seconds (analysis `beat_times`).
 * @param sections Section boundaries `{ start, end }` (analysis `sections`).
 * @param options Snapping / phrase-gap tuning.
 */
export function pairLyricsToBeats<T extends PairableLine>(
  lines: readonly T[],
  beats: readonly number[],
  sections: readonly { start: number; end: number }[],
  options: PairingOptions = {},
): PairedLine<T>[] {
  const opts = { ...DEFAULTS, ...options };
  if (lines.length === 0) return [];

  const sectionStarts = opts.alignToSections ? sections.map((s) => s.start) : [];
  const targets = [...beats, ...sectionStarts];
  const hasTargets = targets.length > 0;

  const out: PairedLine<T>[] = [];
  let prevEnd = Number.NEGATIVE_INFINITY;
  let prevSection: string | undefined;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const sectionChanged =
      i > 0 && (line.section ?? "") !== (prevSection ?? "");
    const phraseStart =
      i === 0 ||
      line.start - prevEnd > opts.phraseGapSec ||
      sectionChanged;

    let start = line.start;
    let snapped = false;
    if (hasTargets) {
      const target = nearestWithin(targets, line.start, opts.beatSnapToleranceSec);
      if (target !== null && target !== line.start) {
        start = target;
        snapped = true;
      }
    }

    out.push({ ...line, start, phraseStart, snapped });
    prevEnd = line.end;
    prevSection = line.section;
  }

  return out;
}