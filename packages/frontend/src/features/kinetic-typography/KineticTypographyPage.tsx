/**
 * KineticTypographyPage — kinetic-typography lyric video builder.
 *
 * Purpose: build a lyric/kinetic-typography video from an audio track. Picks a
 * song from the shared media library, loads its separated stems and analysis
 * (beats/sections), chooses a kinetic preset, edits the lyric lines, and
 * renders through the video backend.
 *
 * Layout: 3-column grid (track select | preview | presets + style) with a
 * transport bar across the bottom. All kt-* styling lives in
 * KineticTypography.module.css.
 *
 * Audio-library rule (AGENTS.md D16): this page reads the track list from
 * useAudioLibrary() only. Do NOT call listAudioFiles() from this component —
 * that function has exactly one caller (the store).
 */
import { useEffect, useRef, useState, useCallback, useMemo } from "react";
import {
  Play,
  Pause,
  Type,
  RotateCcw,
  Mic,
  Loader2,
  Edit3,
  Film,
  ChevronDown,
} from "lucide-react";
import {
  kineticPresets,
  kineticPresetList,
  selectPresetForTrack,
  flattenChars,
  type KineticPreset,
  type LyricLine,
} from "../visualizer/components/KineticPresets";
import {
  ensureAnalysis,
  transcribeAudio,
  getLyricsByFilename,
  getTranscription,
  type AudioAnalysisResult,
} from "../../services/api";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import {
  groupAudioEntries,
  isCatalogSong,
  parseVariantName,
  variantLabel,
} from "../../state/audioNaming";
import {
  formatElapsed,
  transcribeProgressText,
} from "./transcriptionProgress";
import { parseLyricsFromCsv, parseLrc } from "../visualizer/lyricsParser";
import {
  createDefaultLyricsData,
  lyricsDataToLegacy,
  legacyToLyricsData,
} from "../visualizer/lyricsData";
import {
  fetchTrackLyricsIndex,
  fetchTrackLyrics,
  toLyricLines,
  type TrackLyricsIndexEntry,
} from "../../data/trackLyrics";
import { LyricsEditorModal } from "./components/LyricsEditorModal";
import { LyricsPreview } from "./components/LyricsPreview";
import { TransportBar } from "./components/TransportBar";
import { PresetSelector, type VisualPreset } from "../visualizer/PresetSelector";
import { consumePendingTrack } from "../../utils/pendingTrack";
import { pairLyricsToBeats } from "../../shared/timingPairing";
import { generateKineticVideo, type KineticVideoResponse } from "../../services/api";
import { fetchWithTimeout } from "../../services/api/core";
import styles from "./KineticTypography.module.css";

// ── Constants ─────────────────────────────────────────────────────────

const DEFAULT_DEMO_DURATION = 60;
const DEFAULT_FONT_SIZE = 40;
const DEFAULT_GLOW_INTENSITY = 0.7;
const SEEK_STEP_SECONDS = 5;

// Sample lyrics for preview when no track is selected
const SAMPLE_LYRICS: LyricLine[] = [
  { start: 0, end: 4, text: "Feel the rhythm take control", section: "INTRO" },
  { start: 4, end: 12, text: "Walking through the neon lights", section: "VERSE" },
  { start: 12, end: 20, text: "Echoes in the midnight haze", section: "VERSE" },
  { start: 20, end: 30, text: "We rise together, breaking chains", section: "CHORUS" },
  { start: 30, end: 40, text: "Forever burning, never fade", section: "CHORUS" },
  { start: 40, end: 50, text: "The rhythm pulls us higher still", section: "BRIDGE" },
  { start: 50, end: 60, text: "We are the fire, we are the night", section: "FINAL CHORUS" },
];

// Transcription language options — "auto" lets Whisper auto-detect
const TRANSCRIPTION_LANGUAGES: { value: string; label: string }[] = [
  { value: "auto", label: "Auto-detect" },
  { value: "en", label: "English" },
  { value: "es", label: "Spanish" },
  { value: "fr", label: "French" },
  { value: "de", label: "German" },
  { value: "it", label: "Italian" },
  { value: "pt", label: "Portuguese" },
  { value: "ru", label: "Russian" },
  { value: "ja", label: "Japanese" },
  { value: "ko", label: "Korean" },
  { value: "zh", label: "Chinese" },
  { value: "ar", label: "Arabic" },
];

// In-memory transcript cache keyed by filename. Avoids re-fetching the same
// transcript JSON when navigating back to a track that was already transcribed.
const transcriptCache = new Map<string, Awaited<ReturnType<typeof getTranscription>>>();

async function getCachedTranscription(filename: string) {
  const cached = transcriptCache.get(filename);
  if (cached) return cached;
  const result = await getTranscription(filename);
  transcriptCache.set(filename, result);
  return result;
}

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

interface TrackInfo {
  filename: string;
  name: string;
  bpm?: number;
  duration?: number;
  energy?: number;
  beatTimes?: number[];
  energyCurve?: number[];
  sections?: { type: string; start: number; end: number; energy: number }[];
}

interface KineticJobStatus {
  status?: string;
  progress?: number;
  message?: string;
  output_path?: string | null;
  result?: { output_path?: string } | null;
  error?: string | null;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** Find the closest beat time index for a given time. */
function findBeatIndex(beatTimes: number[], time: number): number {
  if (beatTimes.length === 0) return -1;
  let closest = -1;
  let minDist = Infinity;
  for (let i = 0; i < beatTimes.length; i++) {
    const dist = Math.abs(beatTimes[i] - time);
    if (dist < minDist) {
      minDist = dist;
      closest = i;
    }
  }
  return minDist < 0.1 ? closest : -1;
}

/** Normalize a track name for matching against the track-lyrics library. */
function normalizeTrackName(s: string): string {
  return (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}

/**
 * Find a track-lyrics library entry for an audio track name.
 * Exact normalized id/title match wins; otherwise the most specific
 * (longest) entry whose id/title contains or is contained in the name.
 */
function findLibraryTrack(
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

/** Section color map — keeps section → color mapping in one place. */
const SECTION_COLORS: Record<string, string> = {
  INTRO: "#818cf8",
  VERSE: "#60a5fa",
  CHORUS: "#c084fc",
  BRIDGE: "#f59e0b",
  "FINAL CHORUS": "#f472b6",
};

function sectionColor(section: string | undefined): string {
  return section ? SECTION_COLORS[section] ?? "#a5b4fc" : "#a5b4fc";
}

/** Status badge color based on lyrics source. */
function statusColorFor(source: string): string {
  return source === "lrc"
    ? "text-emerald-400"
    : source === "database"
    ? "text-blue-400"
    : "text-amber-400";
}

export function KineticTypographyPage() {
  // ─── State ──────────────────────────────────────────────────────────

  const [activePreset, setActivePreset] = useState("cinematic");
  const [isPlaying, setIsPlaying] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [lyrics, setLyrics] = useState<LyricLine[]>(SAMPLE_LYRICS);
  const [fontSize, setFontSize] = useState(DEFAULT_FONT_SIZE);
  const [glowIntensity, setGlowIntensity] = useState(DEFAULT_GLOW_INTENSITY);
  const [showSectionLabel, setShowSectionLabel] = useState(true);
  const [beatPulse, setBeatPulse] = useState(true);
  const [selectedTrack, setSelectedTrack] = useState<TrackInfo | null>(null);
  const { entries: audioLibrary, isLoading: audioLibraryLoading } = useAudioLibrary();
  const [trackView, setTrackView] = useState<"songs" | "all">("songs");
  const [libraryTracks, setLibraryTracks] = useState<TrackLyricsIndexEntry[]>([]);
  const libraryTracksRef = useRef<TrackLyricsIndexEntry[]>([]);
  const [selectedLibraryTrackId, setSelectedLibraryTrackId] = useState<string | null>(null);
  const [libraryTrackDuration, setLibraryTrackDuration] = useState<number | null>(null);
  const [autoPreset, setAutoPreset] = useState(true);
  const [volume, setVolume] = useState(0.8);
  const [isMuted, setIsMuted] = useState(false);
  const [isLoadingAnalysis, setIsLoadingAnalysis] = useState(false);
  const [csvContent, setCsvContent] = useState<string>("");
  const [isTranscribing, setIsTranscribing] = useState(false);
const [transcriptionStatus, setTranscriptionStatus] = useState<string>("");
const [transcriptionLanguage, setTranscriptionLanguage] = useState<string>("auto");
const [hasCachedTranscript, setHasCachedTranscript] = useState<boolean | null>(null);
const [transcribeError, setTranscribeError] = useState<string | null>(null);
const [transcribeElapsed, setTranscribeElapsed] = useState(0);
const abortControllerRef = useRef<AbortController | null>(null);
  const [showLyricsEditor, setShowLyricsEditor] = useState(false);
  const [lyricsData, setLyricsData] = useState(createDefaultLyricsData());
  const [visualPresetId, setVisualPresetId] = useState("default");
  const [lyricsSource, setLyricsSource] = useState<string>("none");
  const [isGeneratingVideo, setIsGeneratingVideo] = useState(false);
  const [videoJob, setVideoJob] = useState<KineticVideoResponse | null>(null);
  const [videoJobError, setVideoJobError] = useState<string | null>(null);
  const [videoJobStatus, setVideoJobStatus] = useState<string | null>(null);
  const [lyricsNotice, setLyricsNotice] = useState<string | null>(null);
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({
    track: true,
    preset: true,
    visualPreset: false,
    style: false,
    display: false,
    presetDetails: false,
  });

  // ─── Refs ───────────────────────────────────────────────────────────

  const previewRef = useRef<HTMLDivElement>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const lastBeatIdxRef = useRef(-1);
  const pendingTrackRef = useRef<string | null>(null);
  const lrcAttemptedRef = useRef<Set<string>>(new Set());
  const elapsedRef = useRef(elapsed);
  const demoBaseRef = useRef(0);
  const trackRequestRef = useRef(0);

  const elapsedRefCurrent = useRef(elapsed);
  elapsedRefCurrent.current = elapsed;

  // ─── Derived state ────────────────────────────────────────────────

  const libraryFiles = useMemo<TrackInfo[]>(
    () => audioLibrary.map((f) => ({ filename: f.filename, name: f.optionLabel })),
    [audioLibrary],
  );

  // The track select defaults to the song catalog: the library also holds
  // test fixtures, voice clips and QC renders, and in the full list they bury
  // the tracks this page exists for. "All audio" restores the unfiltered list.
  const visibleEntries = useMemo(
    () => (trackView === "songs" ? audioLibrary.filter((f) => isCatalogSong(f)) : audioLibrary),
    [audioLibrary, trackView],
  );

  const visibleFiles = useMemo<TrackInfo[]>(
    () => visibleEntries.map((f) => ({ filename: f.filename, name: f.optionLabel })),
    [visibleEntries],
  );

  const visibleGroups = useMemo(() => groupAudioEntries(visibleEntries), [visibleEntries]);

  const audioUrl = selectedTrack
    ? `/api/audio/file/${encodeURIComponent(selectedTrack.filename)}`
    : null;

  const playbackDuration = selectedTrack?.duration ?? libraryTrackDuration ?? DEFAULT_DEMO_DURATION;

  const preset =
    (kineticPresets as Record<string, KineticPreset | undefined>)[activePreset] ??
    kineticPresets.cinematic;

  // Pair the raw lyrics with the analyzed beat grid and section boundaries so
  // phrase starts and line entrances land on the music's transitions rather
  // than at Whisper's raw timestamps. Derived (not stored) so the editor keeps
  // editing the raw transcription and there is no re-pair effect loop.
  const pairedLyrics = useMemo(
    () =>
      pairLyricsToBeats(
        lyrics,
        selectedTrack?.beatTimes ?? [],
        selectedTrack?.sections ?? [],
      ),
    [lyrics, selectedTrack?.beatTimes, selectedTrack?.sections],
  );

  // In demo mode (no track chosen) the sample lyrics stand in. When a real
  // track is selected but has no lyrics, show an explicit placeholder rather
  // than the sample lines, which would read as the track's own lyrics.
  const previewLines: LyricLine[] =
    selectedTrack && lyricsSource === "none" ? [] : pairedLyrics;

  const currentLineIndex = previewLines.findIndex((l) => elapsed >= l.start && elapsed < l.end);
  const currentLine = currentLineIndex >= 0 ? previewLines[currentLineIndex] : null;

  const currentColor = sectionColor(currentLine?.section);

  // Unified seek — works for real audio and demo-mode timer playback.
  const seekTo = useCallback(
    (t: number) => {
      const clamped = Math.max(0, Math.min(t, playbackDuration));
      if (audioRef.current) {
        audioRef.current.currentTime = clamped;
      } else {
        elapsedRef.current = clamped;
        if (isPlaying) demoBaseRef.current = performance.now() - clamped * 1000;
      }
      setElapsed(clamped);
    },
    [isPlaying, playbackDuration],
  );

  // ─── Effects ────────────────────────────────────────────────────────

  // Load library files and normalized lyrics CSV
  useEffect(() => {
    fetchTrackLyricsIndex()
      .then((idx) => {
        const complete = (idx as { tracks?: TrackLyricsIndexEntry[] }).tracks?.filter(
          (t) => t.lyricsStatus === "complete",
        ) ?? [];
        libraryTracksRef.current = complete;
        setLibraryTracks(complete);
      })
      .catch(() => {
        void 0;
      });
    fetch("/track-lyrics-normalized.csv")
      .then(async (r) => r.text())
      .then(setCsvContent)
      .catch(() => {
        fetch("/track-prompts-lyrics.csv")
          .then(async (r) => r.text())
          .then(setCsvContent)
          .catch(() => {
            void 0;
          });
      });
  }, []);

  // Auto-select pending track from Audio Analysis handoff
  useEffect(() => {
    const pending = consumePendingTrack();
    if (!pending) return;
    pendingTrackRef.current = pending;
  }, []);

  // Real audio playback — drive elapsed from audio currentTime
  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    const onTimeUpdate = () => setElapsed(audio.currentTime);
    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);
    const onEnded = () => {
      setIsPlaying(false);
      setElapsed(0);
    };
    audio.addEventListener("timeupdate", onTimeUpdate);
    audio.addEventListener("play", onPlay);
    audio.addEventListener("pause", onPause);
    audio.addEventListener("ended", onEnded);
    return () => {
      audio.removeEventListener("timeupdate", onTimeUpdate);
      audio.removeEventListener("play", onPlay);
      audio.removeEventListener("pause", onPause);
      audio.removeEventListener("ended", onEnded);
    };
  }, [audioUrl]);

  // Abort any in-flight transcription on unmount to avoid orphaned GPU jobs
  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  // Demo-mode playback — advance elapsed on a timer when no audio element exists.
  useEffect(() => {
    if (!isPlaying || audioUrl) return;
    demoBaseRef.current = performance.now() - elapsedRef.current * 1000;
    const timer = window.setInterval(() => {
      const t = (performance.now() - demoBaseRef.current) / 1000;
      if (t >= DEFAULT_DEMO_DURATION) {
        setElapsed(0);
        setIsPlaying(false);
      } else {
        elapsedRef.current = t;
        setElapsed(t);
      }
    }, 100);
    return () => window.clearInterval(timer);
  }, [isPlaying, audioUrl]);

  // Sync volume (re-applied when the audio element remounts on track change)
  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.volume = isMuted ? 0 : volume;
    }
  }, [volume, isMuted, audioUrl]);

  // Beat detection from analysis data — pulses the active line and bass bar.
  useEffect(() => {
    if (!beatPulse || !isPlaying || !selectedTrack?.beatTimes || !previewRef.current) return;
    const idx = findBeatIndex(selectedTrack.beatTimes, elapsed);
    if (idx >= 0 && idx !== lastBeatIdxRef.current) {
      lastBeatIdxRef.current = idx;
      const wrapper = previewRef.current;
      const lineEl = wrapper.querySelector(".kt-preview-line--active");
      if (lineEl && preset.beatAnimation) {
        preset.beatAnimation(lineEl as HTMLElement);
      }
      const bassEl = wrapper.querySelector(".kt-bass-bar");
      if (bassEl) {
        const el = bassEl as HTMLElement;
        el.style.transform = "scaleY(1.25)";
        el.style.transition = "transform 0.08s ease-out";
        setTimeout(() => {
          (bassEl as HTMLElement).style.transform = "scaleY(1)";
        }, 100);
      }
    }
  }, [elapsed, beatPulse, isPlaying, selectedTrack, preset, previewRef]);

  // Trigger enter animation on line change, and replay it when the
  // preset itself changes so switching presets is visible on the line
  // already showing. The outgoing line gets the exit animation of the
  // preset that entered it.
  const prevLineRef = useRef<LyricLine | null>(null);
  const prevPresetRef = useRef<KineticPreset>(preset);
  useEffect(() => {
    if (!currentLine) return;
    const lineChanged = currentLine !== prevLineRef.current;
    const presetChanged = preset !== prevPresetRef.current;
    if (!lineChanged && !presetChanged) return;
    const prevPreset = prevPresetRef.current;
    const wrapper = previewRef.current;
    if (lineChanged && prevLineRef.current && wrapper) {
      const prevIdx = previewLines.indexOf(prevLineRef.current);
      const prevEl =
        prevIdx >= 0
          ? wrapper.querySelector(`[data-line-index="${prevIdx}"]`)
          : null;
      if (prevEl) {
        prevPresetRef.current.exitAnimation(prevEl as HTMLElement);
      }
    }
    prevLineRef.current = currentLine;
    prevPresetRef.current = preset;
    const el = wrapper?.querySelector(".kt-preview-line--active");
    if (el) {
      // A character preset leaves the active line split into spans; when a
      // preset that does not split takes over the same line, restore the
      // plain text first or the spans and their transforms stay behind
      // under the new animation.
      if (presetChanged && prevPreset.splitsChars && !preset.splitsChars) {
        flattenChars(el as HTMLElement);
      }
      preset.enterAnimation(el as HTMLElement);
    }
  }, [currentLine, currentLineIndex, preset, previewLines]);

  // Keyboard shortcuts (disabled while the lyrics editor modal is open)
  useEffect(() => {
    if (showLyricsEditor) return;
    const handler = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLSelectElement ||
        target instanceof HTMLTextAreaElement ||
        target?.isContentEditable
      )
        return;
      if (e.code === "Space" && target instanceof HTMLButtonElement) return;
      if (e.code === "Space") {
        e.preventDefault();
        if (audioRef.current) {
          if (audioRef.current.paused)
            audioRef.current.play().catch(() => {
              void 0;
            });
          else audioRef.current.pause();
        } else {
          setIsPlaying((p) => !p);
        }
      }
      if (e.code === "ArrowLeft") {
        e.preventDefault();
        seekTo(elapsedRef.current - SEEK_STEP_SECONDS);
      }
      if (e.code === "ArrowRight") {
        e.preventDefault();
        seekTo(elapsedRef.current + SEEK_STEP_SECONDS);
      }
      if (e.code === "KeyR") {
        e.preventDefault();
        seekTo(0);
      }
      if (e.code === "KeyM") {
        e.preventDefault();
        setIsMuted((m) => !m);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [seekTo, showLyricsEditor]);

  // ─── Callbacks ──────────────────────────────────────────────────────

  // Parse lyrics from CSV for a track (fallback)
  const loadLyricsForTrack = useCallback(
    async (
      trackName: string,
      filename: string,
      duration: number,
      grid?: {
        beatTimes: readonly number[];
        sections: readonly { start: number; end: number }[];
      },
    ): Promise<boolean> => {
      setLyricsNotice(null);
      try {
        const dbLyrics = await getLyricsByFilename(filename);
        const dbLines = (dbLyrics as { lines?: LyricLine[] }).lines;
        if (dbLines && dbLines.length > 0) {
          const lines: LyricLine[] = dbLines.map((l) => ({
            ...l,
            section: (l as { section?: string }).section ?? "VERSE",
          }));
          setLyrics(lines);
          setLyricsData(legacyToLyricsData(lines));
          setLyricsSource("database");
          return true;
        }
      } catch {
        // No database lyrics found, try LRC
      }

      if (!lrcAttemptedRef.current.has(filename)) {
        lrcAttemptedRef.current.add(filename);
        try {
          const candidates = [
            `${trackName}.lrc`,
            `${trackName.replace(/[^a-z0-9]+/gi, " ").trim()}.lrc`,
          ];
          const sources = [
            (f: string) => `/audio/${encodeURIComponent(f)}`,
            (f: string) => `/api/audio/file/${encodeURIComponent(f)}`,
          ];
          for (const lrcFile of candidates) {
            for (const toUrl of sources) {
              const lrcResponse = await fetch(toUrl(lrcFile));
              if (lrcResponse.ok) {
                const lrcContent = await lrcResponse.text();
                const lrcLines = parseLrc(lrcContent);
                if (lrcLines.length > 0) {
                  setLyrics(lrcLines);
                  setLyricsData(legacyToLyricsData(lrcLines));
                  setLyricsSource("lrc");
                  return true;
                }
              }
            }
          }
        } catch {
          // No LRC file found, try CSV
        }
      }

      const libraryEntry = findLibraryTrack(trackName, libraryTracksRef.current);
      if (libraryEntry) {
        try {
          const doc = await fetchTrackLyrics(libraryEntry);
          const spread = toLyricLines(doc, { fallbackDurationSec: duration });
          // Library timing is an even-spread estimate. When the track's
          // analysis grid is available, run the same beat pairing the
          // transcript path uses, so estimated line starts snap to beats
          // and section boundaries instead of landing mid-beat.
          const libraryLines =
            grid && grid.beatTimes.length > 0
              ? pairLyricsToBeats(spread, grid.beatTimes, grid.sections)
              : spread;
          if (libraryLines.length > 0) {
            setLyrics(libraryLines);
            setLyricsData(legacyToLyricsData(libraryLines));
            setLyricsSource("track-lyrics");
            return true;
          }
        } catch {
          // Library fetch failed — fall through to CSV
        }
      }

      const parsedLyrics = parseLyricsFromCsv(csvContent, trackName, duration);
      if (parsedLyrics.length > 0) {
        setLyrics(parsedLyrics);
        setLyricsData(legacyToLyricsData(parsedLyrics));
        setLyricsSource("csv");
        return true;
      } else {
        setLyricsSource("none");
        setLyricsNotice(
          "No lyrics found for this track - you can edit them manually or transcribe.",
        );
        return false;
      }
    },
    [csvContent],
  );

  // Apply visual preset to current settings
  const applyVisualPreset = useCallback((preset: VisualPreset) => {
    setFontSize(preset.lyrics.fontSize);
    setGlowIntensity(preset.lyrics.glowIntensity);
  }, []);

  // Live elapsed clock for an in-flight transcription. The transcribe
  // request is blocking with no server progress stream, so the clock is
  // the feedback (see transcriptionProgress.ts, T-VIZ-80).
  useEffect(() => {
    if (!isTranscribing) return;
    setTranscribeElapsed(0);
    const id = window.setInterval(() => {
      setTranscribeElapsed((s) => s + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [isTranscribing]);

  // Transcribe audio and load synced lyrics.
  const handleTranscribe = useCallback(
    async (
      filename: string,
      language: string = transcriptionLanguage,
      beatTimes: number[] = selectedTrack?.beatTimes ?? [],
      sections: { type: string; start: number; end: number; energy: number }[] =
        selectedTrack?.sections ?? [],
    ) => {
      // Cancel any in-flight transcription first
      abortControllerRef.current?.abort();
      const controller = new AbortController();
      abortControllerRef.current = controller;

      setIsTranscribing(true);
      setTranscribeError(null);
      setTranscriptionStatus("Starting transcription...");
      try {
        setTranscriptionStatus("Transcribing with Whisper...");
        const result = await transcribeAudio(
          filename,
          language,
          undefined,
          controller.signal,
        );
        const segments = (result as { segments?: LyricLine[] }).segments;
        if (segments && segments.length > 0) {
          const lines: LyricLine[] = segments.map((l) => ({
            start: l.start,
            end: l.end,
            text: l.text,
            words: l.words,
            section: (l as { section?: string }).section ?? "VERSE",
          }));
          // Pair transcribed lines with the beat grid and section boundaries
          // so phrase starts snap to musical transitions immediately.
          const paired = pairLyricsToBeats(lines, beatTimes, sections);
          setLyrics(paired);
          setLyricsData(legacyToLyricsData(paired));
          setLyricsSource("database");
          setLyricsNotice(null);
          setTranscriptionStatus(
            `Transcribed ${paired.length} lines (paired to ${beatTimes.length} beats)`,
          );
          setHasCachedTranscript(true);
        } else {
          setTranscriptionStatus("Transcription returned no lyrics");
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          setTranscriptionStatus("Transcription cancelled");
          return;
        }
        const msg = err instanceof Error ? err.message : String(err);
        setTranscriptionStatus(`Transcription failed: ${msg}`);
        setTranscribeError(msg);
      } finally {
        setIsTranscribing(false);
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
      }
    },
    [transcriptionLanguage, selectedTrack?.beatTimes, selectedTrack?.sections],
  );

  const handleTrackSelect = useCallback(
    async (filename: string) => {
      const file = libraryFiles.find((f) => f.filename === filename);
      if (!file) return;

      // Cancel any in-flight transcription when selecting a new track
      abortControllerRef.current?.abort();

      const requestId = ++trackRequestRef.current;

      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current.currentTime = 0;
      }

      setSelectedTrack(file);
      setElapsed(0);
      lastBeatIdxRef.current = -1;
      setIsLoadingAnalysis(true);
      setLyricsSource("loading");
      setLyricsNotice(null);
      setHasCachedTranscript(null);

      try {
        const result = await ensureAnalysis(filename);
        if (trackRequestRef.current !== requestId) return;
        const analysis = result.analysis as AudioAnalysisResult | undefined;
        if (analysis) {
          const energy = analysis.energy_curve.length
            ? analysis.energy_curve.reduce((a: number, b: number) => a + b, 0) /
              analysis.energy_curve.length
            : 0.5;
          const trackInfo: TrackInfo = {
            ...file,
            bpm: Math.round(analysis.tempo_bpm),
            duration: Math.round(analysis.duration_seconds),
            energy,
            beatTimes: analysis.beat_times,
            energyCurve: analysis.energy_curve,
            sections: analysis.sections,
          };
          setSelectedTrack(trackInfo);
          if (autoPreset) {
            const presetId = selectPresetForTrack(file.name, energy);
            setActivePreset(presetId);
          }
          const hasLyrics = await loadLyricsForTrack(
            file.name,
            filename,
            analysis.duration_seconds || 60,
            { beatTimes: trackInfo.beatTimes ?? [], sections: trackInfo.sections ?? [] },
          );
          if (trackRequestRef.current !== requestId) return;
          if (!hasLyrics) {
            // Check for a cached transcript before auto-transcribing
            try {
              const transcript = await getCachedTranscription(filename);
              if (transcript.segments.length) {
                const lines: LyricLine[] = transcript.segments.map((l) => ({
                  start: l.start,
                  end: l.end,
                  text: l.text,
                  words: l.words,
                  section: (l as { section?: string }).section ?? "VERSE",
                }));
                const paired = pairLyricsToBeats(
                  lines,
                  trackInfo.beatTimes ?? [],
                  trackInfo.sections ?? [],
                );
                setLyrics(paired);
                setLyricsData(legacyToLyricsData(paired));
                setLyricsSource("database");
                setLyricsNotice(null);
                setTranscriptionStatus(
                  `Loaded cached transcript (${paired.length} lines)`,
                );
                setHasCachedTranscript(true);
              } else {
                void handleTranscribe(
                  filename,
                  transcriptionLanguage,
                  trackInfo.beatTimes,
                  trackInfo.sections,
                );
              }
            } catch {
              // No cached transcript — auto-transcribe
              void handleTranscribe(
                filename,
                transcriptionLanguage,
                trackInfo.beatTimes,
                trackInfo.sections,
              );
            }
          }
        }
      } catch {
        if (trackRequestRef.current !== requestId) return;
        setSelectedTrack({ ...file, duration: 60 });
      } finally {
        if (trackRequestRef.current === requestId) setIsLoadingAnalysis(false);
      }
    },
    [
      libraryFiles,
      autoPreset,
      loadLyricsForTrack,
      getCachedTranscription,
      pairLyricsToBeats,
      handleTranscribe,
      transcriptionLanguage,
    ],
  );

  const handleLibraryTrackSelect = useCallback(
    async (id: string) => {
      if (!id) {
        setSelectedLibraryTrackId(null);
        setLibraryTrackDuration(null);
        return;
      }
      const entry = libraryTracks.find((e) => e.id === id);
      if (!entry) return;

      const requestId = ++trackRequestRef.current;

      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current.currentTime = 0;
      }

      setSelectedTrack(null);
      setSelectedLibraryTrackId(id);
      setElapsed(0);
      lastBeatIdxRef.current = -1;
      setIsLoadingAnalysis(true);
      setLyricsSource("loading");

      try {
        const doc = await fetchTrackLyrics(entry);
        if (trackRequestRef.current !== requestId) return;
        const lines = toLyricLines(doc, { fallbackDurationSec: entry.durationSec ?? 180 });
        if (lines.length > 0) {
          setLyrics(lines);
          setLyricsData(legacyToLyricsData(lines));
          setLyricsSource("track-lyrics");
          setLibraryTrackDuration(doc.durationSec ?? entry.durationSec ?? null);
        } else {
          setLyricsSource("none");
        }
      } catch {
        if (trackRequestRef.current !== requestId) return;
        setLyricsSource("none");
      } finally {
        if (trackRequestRef.current === requestId) setIsLoadingAnalysis(false);
      }
    },
    [libraryTracks],
  );

  // Auto-load lyrics when CSV/library data becomes available for the selected track
  useEffect(() => {
    if ((csvContent || libraryTracks.length > 0) && selectedTrack && lyricsSource === "none") {
      void loadLyricsForTrack(
        selectedTrack.name,
        selectedTrack.filename,
        selectedTrack.duration ?? 60,
        { beatTimes: selectedTrack.beatTimes ?? [], sections: selectedTrack.sections ?? [] },
      );
    }
  }, [csvContent, libraryTracks.length, selectedTrack, lyricsSource, loadLyricsForTrack]);

  // Auto-select pending track
  useEffect(() => {
    if (pendingTrackRef.current && libraryFiles.length > 0) {
      const match = libraryFiles.find((f) => f.filename === pendingTrackRef.current);
      if (match) {
        void handleTrackSelect(match.filename);
        pendingTrackRef.current = null;
        return;
      }
    }
    if (!selectedTrack && !selectedLibraryTrackId && visibleFiles.length > 0) {
      void handleTrackSelect(visibleFiles[0].filename);
    }
  }, [libraryFiles.length, visibleFiles, handleTrackSelect, selectedTrack, selectedLibraryTrackId]);

  const handlePresetChange = useCallback((id: string) => {
    setAutoPreset(false);
    setActivePreset(id);
  }, []);

  const resetSettings = useCallback(() => {
    setFontSize(DEFAULT_FONT_SIZE);
    setGlowIntensity(DEFAULT_GLOW_INTENSITY);
    setShowSectionLabel(true);
    setBeatPulse(true);
    setActivePreset("cinematic");
    setAutoPreset(true);
    setVolume(0.8);
    setIsMuted(false);
    setVisualPresetId("default");
    setVideoJob(null);
    setVideoJobError(null);
    setTranscriptionStatus("");
  }, []);

  const toggleSection = useCallback((key: string) => {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  }, []);

  const handleGenerateVideo = useCallback(async () => {
    if (!selectedTrack) return;
    setIsGeneratingVideo(true);
    setVideoJob(null);
    setVideoJobError(null);
    setVideoJobStatus(null);
    try {
      const result = await generateKineticVideo({
        audio_filename: selectedTrack.filename,
        duration: selectedTrack.duration ?? 60,
        preset_id: activePreset,
        lyrics: pairedLyrics,
        prompt: `Kinetic typography lyric video with ${activePreset} preset`,
      });
      if (result.job_id && !result.output_path) {
        const jobId = result.job_id;
        const started = Date.now();
        while ((Date.now() - started) / 1000 < 600) {
          await new Promise((r) => setTimeout(r, 2000));
          let job: KineticJobStatus | null = null;
          try {
            const r = await fetchWithTimeout(`/api/jobs/${jobId}`, { timeout: 10000 });
            if (r.ok) job = (await r.json()) as KineticJobStatus;
          } catch {
            // Transient poll failure — keep waiting.
          }
          if (!job) continue;
          if (typeof job.progress === "number") {
            setVideoJobStatus(`Rendering lyric video - ${Math.round(job.progress * 100)}%`);
          } else if (job.message) {
            setVideoJobStatus(job.message);
          }
          if (job.status === "completed") {
            const outPath =
              job.output_path ??
              (typeof job.result?.output_path === "string" ? job.result.output_path : null);
            setVideoJob({ ...result, output_path: outPath, message: job.message ?? result.message });
            setVideoJobStatus(null);
            return;
          }
          if (job.status === "failed") {
            throw new Error(job.error ?? "Lyric video render failed");
          }
        }
        throw new Error("Timed out waiting for the render job - check the Queue page");
      }
      setVideoJob(result);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setVideoJobError(msg);
    } finally {
      setVideoJobStatus(null);
      setIsGeneratingVideo(false);
    }
  }, [selectedTrack, activePreset, pairedLyrics]);

  const togglePlay = useCallback(() => {
    if (audioRef.current) {
      if (audioRef.current.paused)
        audioRef.current.play().catch(() => {
          void 0;
        });
      else audioRef.current.pause();
    } else {
      setIsPlaying((p) => !p);
    }
  }, []);

  // ─── Render ─────────────────────────────────────────────────────────

  return (
    <div className={styles.page}>
      {/* Hidden audio element for real playback */}
      {audioUrl && (
        <audio
          ref={audioRef}
          src={audioUrl}
          crossOrigin="anonymous"
          preload="auto"
          className={styles.audioHidden}
        />
      )}

      <header className={styles.header}>
        <div className={styles.titleRow}>
          <Type size={20} className={styles.titleIcon} />
          <div>
            <h1 className={styles.pageTitle}>Kinetic Typography</h1>
            <p className={styles.pageSubtitle}>Configure animated lyric visuals for your tracks</p>
          </div>
        </div>
        <div className={styles.headerActions}>
          {isLoadingAnalysis && <span className={styles.loadingBadge}>Loading analysis…</span>}
          <button className={styles.btnPrimary} onClick={togglePlay}>
            {isPlaying ? <Pause size={14} /> : <Play size={14} />}
            <span>{isPlaying ? "Pause" : "Play"}</span>
          </button>
          <button
            className={styles.btn}
            onClick={() => void handleGenerateVideo()}
            disabled={isGeneratingVideo || !selectedTrack}
          >
            {isGeneratingVideo ? (
              <>
                <Loader2 size={12} className={styles.spin} /> Generating…
              </>
            ) : (
              <>
                <Film size={12} /> Generate Lyric Video
              </>
            )}
          </button>
        </div>
      </header>

      <div className={styles.main}>
        {/* Left: Track Selection */}
        <div className={styles.left}>
          <div className={styles.section}>
            <label className={styles.fieldLabel}>Track</label>
            <div className={styles.viewToggle} role="group" aria-label="Track list view">
              <button
                type="button"
                className={`${styles.viewToggleBtn} ${trackView === "songs" ? styles.active : ""}`}
                onClick={() => setTrackView("songs")}
                aria-pressed={trackView === "songs"}
              >
                Songs
              </button>
              <button
                type="button"
                className={`${styles.viewToggleBtn} ${trackView === "all" ? styles.active : ""}`}
                onClick={() => setTrackView("all")}
                aria-pressed={trackView === "all"}
              >
                All audio
              </button>
            </div>
            <select
              id="kt-track-select"
              className={styles.select}
              aria-label="Select track"
              value={selectedTrack?.filename ?? ""}
              onChange={(e) => {
                if (e.target.value) {
                  void handleTrackSelect(e.target.value);
                } else {
                  setSelectedTrack(null);
                }
              }}
            >
              <option value="">Demo Mode (Sample Lyrics)</option>
              {visibleGroups.map((g) =>
                g.source && g.variants.length === 0 ? (
                  <option key={g.source.filename} value={g.source.filename}>
                    {g.source.optionLabel}
                  </option>
                ) : (
                  <optgroup key={g.name} label={g.label}>
                    {g.source && (
                      <option key={g.source.filename} value={g.source.filename}>
                        {g.source.optionLabel}
                      </option>
                    )}
                    {g.variants.map((v) => (
                      <option key={v.filename} value={v.filename}>
                        {variantLabel(
                          parseVariantName(v.filename) ?? { source: g.name, preset: v.filename },
                        )}
                      </option>
                    ))}
                  </optgroup>
                ),
              )}
            </select>
            {!audioLibraryLoading && libraryFiles.length === 0 && (
              <span className={styles.status}>
                No audio in the library yet — upload a track from Audio Analysis to enable real
                playback.
              </span>
            )}
            <label className={styles.fieldLabel}>Your tracks (lyric library)</label>
            <select
              id="kt-lyrics-library-select"
              className={styles.select}
              aria-label="Select a track from the lyric library"
              value={selectedLibraryTrackId ?? ""}
              onChange={(e) => void handleLibraryTrackSelect(e.target.value)}
            >
              <option value="">None — use audio library above</option>
              {libraryTracks.map((t) => (
                <option key={t.id} value={t.id}>
                  {`${t.title}${t.bpm ? ` · ${t.bpm} BPM` : ""}${t.durationSec ? ` · ${Math.round(t.durationSec)}s` : ""}`}
                </option>
              ))}
            </select>
            {libraryTracks.length === 0 && (
              <span className={styles.status}>
                Lyric library is empty or unreachable — check /track-lyrics/index.json.
              </span>
            )}
          </div>

          {selectedTrack && (
            <div className={styles.section}>
              <div className={styles.metaGrid}>
                {selectedTrack.bpm && (
                  <span className={styles.badge}>{selectedTrack.bpm} BPM</span>
                )}
                {selectedTrack.duration && (
                  <span className={styles.badge}>{Math.round(selectedTrack.duration)}s</span>
                )}
                {selectedTrack.energy && (
                  <span className={styles.badge}>
                    Energy {(selectedTrack.energy * 100).toFixed(0)}%
                  </span>
                )}
                {selectedTrack.beatTimes && (
                  <span className={styles.badge}>{selectedTrack.beatTimes.length} beats</span>
                )}
              </div>
              {lyricsSource !== "none" && lyricsSource !== "loading" && (
                <span className={`${styles.transcriptionStatus} ${statusColorFor(lyricsSource)}`}>
                  Lyrics:{" "}
                  {lyricsSource === "lrc"
                    ? "LRC file"
                    : lyricsSource === "database"
                      ? "Saved lyrics"
                      : lyricsSource === "track-lyrics"
                        ? "Track library (estimated timing)"
                        : "CSV fallback"}
                </span>
              )}
              {/* Language selector + transcribe controls */}
              <div className={styles.transcribeGroup}>
                <label className={styles.fieldLabel}>Transcribe language</label>
                <select
                  className={styles.select}
                  value={transcriptionLanguage}
                  onChange={(e) => setTranscriptionLanguage(e.target.value)}
                  disabled={isTranscribing}
                >
                  {TRANSCRIPTION_LANGUAGES.map((l) => (
                    <option key={l.value} value={l.value}>
                      {l.label}
                    </option>
                  ))}
                </select>
                <button
                  className={`${styles.transcribeBtn} ${hasCachedTranscript ? styles.transcribeBtnExisting : ""}`}
                  onClick={() =>
                    void handleTranscribe(
                      selectedTrack.filename,
                      transcriptionLanguage,
                      selectedTrack.beatTimes ?? [],
                      selectedTrack.sections ?? [],
                    )
                  }
                  disabled={isTranscribing || !selectedTrack}
                >
                  {isTranscribing ? (
                    <>
                      <Loader2 size={12} className={styles.spin} /> Transcribing…{" "}
                      {formatElapsed(transcribeElapsed)}
                    </>
                  ) : hasCachedTranscript ? (
                    <>
                      <Mic size={12} /> Re-transcribe
                    </>
                  ) : (
                    <>
                      <Mic size={12} /> Transcribe
                    </>
                  )}
                </button>
                {hasCachedTranscript && (
                  <span className={styles.transcriptionStatus}>
                    ✓ Cached transcript available
                  </span>
                )}
              </div>
              <button className={styles.btn} onClick={() => setShowLyricsEditor(true)}>
                <Edit3 size={12} /> Edit Lyrics
              </button>
            </div>
          )}

          {selectedTrack && lyricsNotice && (
            <span className={`${styles.transcriptionStatus} text-amber-400`}>
              {lyricsNotice}
            </span>
          )}
          {transcriptionStatus && (
            <span className={styles.transcriptionStatus}>
              {isTranscribing
                ? transcribeProgressText(transcribeElapsed)
                : transcriptionStatus}
            </span>
          )}
          {transcribeError && (
            <span className={`${styles.transcriptionStatus} text-amber-400`}>
              {transcribeError}
            </span>
          )}
        </div>

        {/* Center: Preview Stage */}
        <div className={styles.center}>
          <LyricsPreview
            lines={previewLines}
            currentLineIndex={currentLineIndex}
            currentLine={currentLine}
            fontSize={fontSize}
            glowIntensity={glowIntensity}
            currentColor={currentColor}
            showSectionLabel={showSectionLabel}
            elapsed={elapsed}
            previewRef={previewRef}
            presetClassName={preset.containerClass}
          />
        </div>

        {/* Right: Presets + Style Controls */}
        <div className={styles.right}>
          {/* Animation Preset */}
          <div className={styles.sectionCollapsible}>
            <button
              className={styles.sectionToggle}
              data-open={openSections.preset ? "true" : "false"}
              onClick={() => toggleSection("preset")}
            >
              <ChevronDown size={12} />
              <span>Animation Preset</span>
            </button>
            <div className={styles.sectionBody} data-open={openSections.preset ? "true" : "false"}>
              <div className={styles.section}>
                <label className={styles.autoToggle}>
                  <input
                    type="checkbox"
                    checked={autoPreset}
                    onChange={(e) => setAutoPreset(e.target.checked)}
                  />
                  Auto
                </label>
                <div className={styles.presetGrid}>
                  {kineticPresetList.map((p) => (
                    <button
                      key={p.id}
                      className={`${styles.presetCard} ${
                        activePreset === p.id ? styles.active : ""
                      }`}
                      onClick={() => handlePresetChange(p.id)}
                      aria-pressed={activePreset === p.id}
                    >
                      <span className={styles.presetName}>
                        {activePreset === p.id && <span className={styles.presetCheck}>✓</span>}
                        {p.name}
                      </span>
                      <span className={styles.presetDesc}>{p.description}</span>
                      <div className={styles.presetGenres}>
                        {p.genres.slice(0, 3).map((g) => (
                          <span key={g} className={styles.presetGenre}>
                            {g}
                          </span>
                        ))}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Visual Preset Selector */}
          <div className={styles.sectionCollapsible}>
            <button
              className={styles.sectionToggle}
              data-open={openSections.visualPreset ? "true" : "false"}
              onClick={() => toggleSection("visualPreset")}
            >
              <ChevronDown size={12} />
              <span>Visual Preset</span>
            </button>
            <div
              className={styles.sectionBody}
              data-open={openSections.visualPreset ? "true" : "false"}
            >
              <div className={styles.section}>
                <PresetSelector
                  currentPresetId={visualPresetId}
                  onSelect={(preset) => {
                    setVisualPresetId(preset.id);
                    setFontSize(preset.lyrics.fontSize);
                    setGlowIntensity(preset.lyrics.glowIntensity);
                    applyVisualPreset(preset);
                  }}
                />
              </div>
            </div>
          </div>

          {/* Style Controls */}
          <div className={styles.sectionCollapsible}>
            <button
              className={styles.sectionToggle}
              data-open={openSections.style ? "true" : "false"}
              onClick={() => toggleSection("style")}
            >
              <ChevronDown size={12} />
              <span>Style</span>
            </button>
            <div className={styles.sectionBody} data-open={openSections.style ? "true" : "false"}>
              <div className={styles.section}>
                <div className={styles.sliderRow}>
                  <label>Size</label>
                  <input
                    type="range"
                    min="24"
                    max="96"
                    value={fontSize}
                    onChange={(e) => setFontSize(parseInt(e.target.value))}
                  />
                  <span className={styles.sliderVal}>{fontSize}px</span>
                </div>
                <div className={styles.sliderRow}>
                  <label>Glow</label>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    value={glowIntensity}
                    onChange={(e) => setGlowIntensity(parseFloat(e.target.value))}
                  />
                  <span className={styles.sliderVal}>{(glowIntensity * 100).toFixed(0)}%</span>
                </div>
              </div>
            </div>
          </div>

          {/* Display Options */}
          <div className={styles.sectionCollapsible}>
            <button
              className={styles.sectionToggle}
              data-open={openSections.display ? "true" : "false"}
              onClick={() => toggleSection("display")}
            >
              <ChevronDown size={12} />
              <span>Display</span>
            </button>
            <div className={styles.sectionBody} data-open={openSections.display ? "true" : "false"}>
              <div className={styles.section}>
                <label className={styles.toggle}>
                  <input
                    type="checkbox"
                    checked={showSectionLabel}
                    onChange={(e) => setShowSectionLabel(e.target.checked)}
                  />
                  <span>Show section labels</span>
                </label>
                <label className={styles.toggle}>
                  <input
                    type="checkbox"
                    checked={beatPulse}
                    onChange={(e) => setBeatPulse(e.target.checked)}
                  />
                  <span>Beat pulse animation</span>
                </label>
              </div>
            </div>
          </div>

          {/* Preset Details */}
          <div className={styles.sectionCollapsible}>
            <button
              className={styles.sectionToggle}
              data-open={openSections.presetDetails ? "true" : "false"}
              onClick={() => toggleSection("presetDetails")}
            >
              <ChevronDown size={12} />
              <span>Active Preset: {preset.name}</span>
            </button>
            <div className={styles.sectionBody} data-open={openSections.presetDetails ? "true" : "false"}>
              <div className={styles.section}>
                <p className={styles.presetDetail}>{preset.description}</p>
                <div className={styles.presetGenres}>
                  {preset.genres.map((g) => (
                    <span key={g} className={styles.presetGenre}>{g}</span>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Reset */}
          <button className={styles.resetBtn} onClick={resetSettings}>
            <RotateCcw size={14} /> Reset All
          </button>
        </div>
      </div>

      {/* Transport Bar */}
      <div className={styles.transport}>
        <TransportBar
          isPlaying={isPlaying}
          elapsed={elapsed}
          duration={playbackDuration}
          volume={volume}
          onTogglePlay={togglePlay}
          onSeek={seekTo}
          onVolumeChange={(v) => {
            setVolume(v);
            setIsMuted(false);
          }}
          videoJob={videoJob}
          videoJobStatus={videoJobStatus}
          videoJobError={videoJobError}
          onRetry={() => void handleGenerateVideo()}
        />
      </div>

      {/* Lyrics Editor Modal */}
      <LyricsEditorModal
        isOpen={showLyricsEditor}
        onClose={() => setShowLyricsEditor(false)}
        lyricsData={lyricsData}
        onSave={(data) => {
          setLyricsData(data);
          const legacyLines = lyricsDataToLegacy(data);
          setLyrics(legacyLines);
        }}
        trackName={selectedTrack?.name}
        currentTime={elapsed}
        isPlaying={isPlaying}
        onCaptureTime={() => elapsed}
      />
    </div>
  );
}