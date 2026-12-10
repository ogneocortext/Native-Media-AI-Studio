/**
 * Typed loader for the track lyrics library in `public/track-lyrics/`.
 *
 * These are the user's own generated tracks (Suno / Flow Music) that have no
 * LRC files. The library exposes their lyric text, sectioned in song order,
 * so kinetic typography features have something real to work with.
 *
 * Timing note: the JSON carries no per-line timestamps. `toLyricLines()`
 * distributes lines evenly across the track duration as explicitly ESTIMATED
 * placeholder timing for previewing treatments — never for final renders.
 * When a real LRC or word-timing pass exists, it replaces the estimate.
 */
import type { LyricLine } from "../features/visualizer/components/KineticPresets";

export interface TrackLyricSection {
  name: string;
  lines?: string[];
}

export type LyricsStatus = "complete" | "missing";

export interface TrackLyricsIndexEntry {
  id: string;
  title: string;
  file: string;
  lyricsStatus: LyricsStatus;
  bpm?: number;
  durationSec?: number;
  hasLrc: boolean;
  source?: string;
}

export interface TrackLyricsIndex {
  tracks: TrackLyricsIndexEntry[];
}

export interface TrackLyricsDoc {
  id: string;
  title: string;
  variant?: string;
  source?: string;
  bpm?: number;
  bpmNote?: string;
  key?: string;
  durationSec?: number;
  urls?: string[];
  hasLrc: boolean;
  lyricsStatus: LyricsStatus;
  provenance?: string;
  notes?: string;
  sections?: TrackLyricSection[];
}

const BASE = "/track-lyrics";

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    throw new Error(`track-lyrics: ${res.status} fetching ${path}`);
  }
  return (await res.json()) as T;
}

/** Load the library manifest (lightweight: metadata only, no lyric text). */
export async function fetchTrackLyricsIndex(): Promise<TrackLyricsIndex> {
  return fetchJson<TrackLyricsIndex>(`${BASE}/index.json`);
}

/** Load one track's full lyric document by its index entry (or id). */
export async function fetchTrackLyrics(entry: TrackLyricsIndexEntry): Promise<TrackLyricsDoc> {
  return fetchJson<TrackLyricsDoc>(`${BASE}/${entry.file}`);
}

export interface ToLyricLinesOptions {
  /** Seconds to spread lines across when the doc has no durationSec. */
  fallbackDurationSec?: number;
}

/** Normalize a track name for matching against the track-lyrics library. */
export function normalizeTrackName(s: string): string {
  return (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}

/**
 * Find a track-lyrics library entry for an audio track name.
 * Exact normalized id/title match wins; otherwise the most specific
 * (longest) entry whose id/title contains or is contained in the name.
 * One entry per lyric set serves every take of that set: a render named
 * "One More Stop V1.2" matches the "one-more-stop" entry because the
 * entry id is contained in the render name.
 */
export function findLibraryTrack(
  name: string,
  entries: TrackLyricsIndexEntry[],
): TrackLyricsIndexEntry | null {
  const norm = normalizeTrackName(name);
  if (!norm) return null;
  const exact = entries.find(
    (e) => normalizeTrackName(e.id) === norm || normalizeTrackName(e.title) === norm,
  );
  if (exact) return exact;
  let best: TrackLyricsIndexEntry | null = null;
  let bestLen = -1;
  for (const e of entries) {
    const idNorm = normalizeTrackName(e.id);
    const titleNorm = normalizeTrackName(e.title);
    const matches =
      idNorm.includes(norm) ||
      norm.includes(idNorm) ||
      titleNorm.includes(norm) ||
      norm.includes(titleNorm);
    if (matches) {
      const len = Math.max(idNorm.length, titleNorm.length);
      if (len > bestLen) {
        best = e;
        bestLen = len;
      }
    }
  }
  return best;
}

/**
 * Convert a lyric doc to `LyricLine[]` for kinetic typography components.
 *
 * Lines are distributed evenly across the track duration — ESTIMATED timing.
 * Empty docs (lyricsStatus "missing") yield an empty array.
 */
export function toLyricLines(doc: TrackLyricsDoc, opts: ToLyricLinesOptions = {}): LyricLine[] {
  const flat: { text: string; section: string }[] = [];
  for (const section of doc.sections ?? []) {
    for (const text of section.lines ?? []) {
      const trimmed = text.trim();
      if (trimmed) flat.push({ text: trimmed, section: section.name });
    }
  }
  if (flat.length === 0) return [];

  const duration = doc.durationSec ?? opts.fallbackDurationSec ?? 180;
  const perLine = duration / flat.length;
  return flat.map((line, i) => ({
    start: i * perLine,
    end: (i + 1) * perLine,
    text: line.text,
    section: line.section,
  }));
}
