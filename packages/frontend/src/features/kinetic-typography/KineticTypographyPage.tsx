/**
 * KineticTypographyPage — kinetic-typography lyric video builder.
 *
 * Purpose: build a lyric/kinetic-typography video from an audio track. Picks a
 * song from the shared media library, loads its separated stems and analysis
 * (beats/sections), chooses a kinetic preset, edits the lyric lines, and
 * renders through the video backend.
 *
 * Audio-library rule (AGENTS.md D16): this page reads the track list from
 * useAudioLibrary() only. Do NOT call listAudioFiles() from this component —
 * that function has exactly one caller (the store). Six pages used to each call
 * listAudioFiles() with their own hash-stripping regex; two regexes leaked a
 * raw sha256[:8] prefix into 12 of 58 rows, so names rendered with a visible
 * hash. Render optionLabel and never re-derive a track name with a local regex.
 *
 * Backend endpoints used (see services/api): audio file listing, stem
 * separation, analysis lookup, and /api/video/generate-section for rendering.
 * Audio analysis results carry ANALYSIS_SCHEMA_VERSION (currently 2 in
 * backend app/api/audio_analysis.py); treat results below the current schema
 * as stale rather than serving them forever.
 */
import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { Play, Pause, Type, RotateCcw, Mic, Loader2, Edit3, Film, ChevronDown } from "lucide-react";
import {
  kineticPresets,
  kineticPresetList,
  selectPresetForTrack,
  type KineticPreset,
  type LyricLine,
} from "../visualizer/components/KineticPresets";
import {
  ensureAnalysis,
  transcribeAudio,
  getLyricsByFilename,
  type AudioAnalysisResult,
} from "../../services/api";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import { groupAudioEntries, parseVariantName, variantLabel } from "../../state/audioNaming";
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
import { KineticTransport } from "./components/KineticTransport";
import { PresetSelector, type VisualPreset } from "../visualizer/PresetSelector";
import { consumePendingTrack } from "../../utils/pendingTrack";
import { pairLyricsToBeats } from "../../shared/timingPairing";
import { generateKineticVideo, type KineticVideoResponse } from "../../services/api";
import { fetchWithTimeout } from "../../services/api/core";

// Word-level highlight component for karaoke-style display
function WordHighlight({
  line,
  time,
  color,
  glowIntensity,
}: {
  line: LyricLine;
  time: number;
  color: string;
  glowIntensity: number;
}) {
  if (!line.words || line.words.length === 0) {
    return <>{line.text}</>;
  }

  return (
    <>
      {line.words.map((word, i) => {
        const isPast = time >= word.end;
        const isCurrent = time >= word.start && time < word.end;

        return (
          <span key={i}>
            <span
              className={`kt-word ${isCurrent ? "current" : ""} ${isPast ? "past" : ""}`}
              style={{
                color: isPast || isCurrent ? color : `${color}60`,
                textShadow:
                  isCurrent && glowIntensity > 0
                    ? `0 0 ${18 * glowIntensity}px ${color}, 0 0 ${36 * glowIntensity}px ${color}80`
                    : "none",
                transition: "color 0.12s ease, text-shadow 0.12s ease",
              }}
            >
              {word.word}
            </span>
            {i < (line.words?.length ?? 0) - 1 ? " " : ""}
          </span>
        );
      })}
    </>
  );
}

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

// Shape of GET /api/jobs/{id} while a kinetic render is in flight.
interface KineticJobStatus {
  status?: string;
  progress?: number;
  message?: string;
  output_path?: string | null;
  result?: { output_path?: string } | null;
  error?: string | null;
}

// Helper: find the closest beat time index for a given time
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

// Helper: m:ss time display
// Normalize a track name for matching against the track-lyrics library
function normalizeTrackName(s: string): string {
  return (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}

// Find a track-lyrics library entry for an audio track name.
// Exact normalized id/title match wins; otherwise the most specific
// (longest) entry whose id/title contains or is contained in the name.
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

export function KineticTypographyPage() {
  const [activePreset, setActivePreset] = useState("cinematic");
  const [isPlaying, setIsPlaying] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [lyrics, setLyrics] = useState<LyricLine[]>(SAMPLE_LYRICS);
  const [fontSize, setFontSize] = useState(40);
  const [glowIntensity, setGlowIntensity] = useState(0.7);
  const [showSectionLabel, setShowSectionLabel] = useState(true);
  const [beatPulse, setBeatPulse] = useState(true);
  const [selectedTrack, setSelectedTrack] = useState<TrackInfo | null>(null);
  // Shared media-library source: deduplicated, display-name-tagged, and loaded
  // once for the whole app rather than per page.
  const { entries: audioLibrary, isLoading: audioLibraryLoading } = useAudioLibrary();
  const libraryFiles = useMemo<TrackInfo[]>(
    () => audioLibrary.map((f) => ({ filename: f.filename, name: f.optionLabel })),
    [audioLibrary],
  );
  // Grouped for rendering: a track and its preset variants become one
  // <optgroup> instead of interleaved rows. Built from `audioLibrary` rather than
  // `libraryFiles` because the grouping needs the filename plus the computed
  // label, and deriving it here keeps the flat `libraryFiles` list intact for
  // every other consumer on this page.
  const libraryGroups = useMemo(() => groupAudioEntries(audioLibrary), [audioLibrary]);
  // Track-lyrics library: the user's own tracks with lyrics but no LRC.
  // Selecting one previews kinetic typography in demo mode (estimated timing).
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

  const previewRef = useRef<HTMLDivElement>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const lastBeatIdxRef = useRef(-1);
  const pendingTrackRef = useRef<string | null>(null);
  // Tracks which filenames have already had their LRC file probed (and not
  // found), so the late csvContent/libraryTracks retry doesn't re-request the
  // same missing .lrc files and flood the console with 404s.
  const lrcAttemptedRef = useRef<Set<string>>(new Set());
  const preset =
    (kineticPresets as Record<string, KineticPreset | undefined>)[activePreset] ??
    kineticPresets.cinematic;
  const lyricsContainerRef = useRef<HTMLDivElement>(null);

  // Audio URL for selected track
  const audioUrl = selectedTrack
    ? `/api/audio/file/${encodeURIComponent(selectedTrack.filename)}`
    : null;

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

  // Compute current line and its index for distance-based effects
  const currentLineIndex = previewLines.findIndex((l) => elapsed >= l.start && elapsed < l.end);
  const currentLine = currentLineIndex >= 0 ? previewLines[currentLineIndex] : null;

  // Load library files and normalized lyrics CSV
  useEffect(() => {
    // Load the track-lyrics library index (user's own tracks, no LRC needed)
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
    // Load normalized lyrics CSV (fallback to legacy if not found)
    fetch("/track-lyrics-normalized.csv")
      .then(async (r) => r.text())
      .then(setCsvContent)
      .catch(() => {
        // Fallback to legacy CSV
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
    // Store in ref so we can match it once libraryFiles loads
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

  // Demo-mode playback — advance elapsed on a timer when no audio element exists.
  // Without this, Play in "Demo Mode (Sample Lyrics)" toggles state but the
  // preview never advances because nothing drives `elapsed`.
  // Playback duration: real audio track first, then the lyric-library
  // preview track (estimated timing), then the 60s demo default.
  const playbackDuration = selectedTrack?.duration ?? libraryTrackDuration ?? 60;
  const demoDuration = playbackDuration;
  const elapsedRef = useRef(elapsed);
  const demoBaseRef = useRef(0);
  useEffect(() => {
    elapsedRef.current = elapsed;
  }, [elapsed]);
  useEffect(() => {
    if (!isPlaying || audioUrl) return;
    demoBaseRef.current = performance.now() - elapsedRef.current * 1000;
    const timer = window.setInterval(() => {
      const t = (performance.now() - demoBaseRef.current) / 1000;
      if (t >= demoDuration) {
        setElapsed(0);
        setIsPlaying(false);
      } else {
        elapsedRef.current = t;
        setElapsed(t);
      }
    }, 100);
    return () => window.clearInterval(timer);
  }, [isPlaying, audioUrl, demoDuration]);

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

  // Sync volume (re-applied when the audio element remounts on track change)
  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.volume = isMuted ? 0 : volume;
    }
  }, [volume, isMuted, audioUrl]);

  // Beat detection from analysis data
  useEffect(() => {
    if (!beatPulse || !isPlaying || !selectedTrack?.beatTimes) return;
    const idx = findBeatIndex(selectedTrack.beatTimes, elapsed);
    if (idx >= 0 && idx !== lastBeatIdxRef.current) {
      lastBeatIdxRef.current = idx;
      const lineEl = previewRef.current?.querySelector(".kt-preview-line--active");
      if (lineEl && preset.beatAnimation) {
        preset.beatAnimation(lineEl as HTMLElement);
      }
      const bassEl = previewRef.current?.querySelector(".kt-bass-bar");
      if (bassEl) {
        const el = bassEl as HTMLElement;
        el.style.transform = "scaleY(1.25)";
        el.style.transition = "transform 0.08s ease-out";
        setTimeout(() => {
          (bassEl as HTMLElement).style.transform = "scaleY(1)";
        }, 100);
      }
    }
  }, [elapsed, beatPulse, isPlaying, selectedTrack, preset]);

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
      // Space on a focused button already activates it — don't double-toggle.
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
        seekTo(elapsedRef.current - 5);
      }
      if (e.code === "ArrowRight") {
        e.preventDefault();
        seekTo(elapsedRef.current + 5);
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

  // Trigger enter animation on line change (animate the newly active line)
  const prevLineRef = useRef<LyricLine | null>(null);
  const prevLineIndexRef = useRef<number>(-1);
  useEffect(() => {
    if (currentLine && currentLine !== prevLineRef.current) {
      prevLineRef.current = currentLine;
      prevLineIndexRef.current = currentLineIndex;
      const el = previewRef.current?.querySelector(".kt-preview-line--active");
      if (el) preset.enterAnimation(el as HTMLElement);
    }
  }, [currentLine, currentLineIndex, preset]);

  // Auto-scroll lyrics to keep current line centered.
  // The scrollable element is .kt-preview-lines (overflow-y: auto);
  // offsets are measured against their common offset parent.
  useEffect(() => {
    const wrapper = lyricsContainerRef.current;
    if (!wrapper || currentLineIndex < 0) return;
    const scroller = wrapper.querySelector<HTMLElement>(".kt-preview-lines");
    const activeEl = wrapper.querySelector<HTMLElement>(`[data-line-index="${currentLineIndex}"]`);
    if (!scroller || !activeEl) return;
    const targetScroll =
      activeEl.offsetTop -
      scroller.offsetTop -
      scroller.clientHeight / 2 +
      activeEl.offsetHeight / 2;
    scroller.scrollTo({ top: Math.max(0, targetScroll), behavior: "smooth" });
  }, [currentLineIndex, lyrics]);

  // Parse lyrics from CSV for a track (fallback)
  const loadLyricsForTrack = useCallback(
    async (trackName: string, filename: string, duration: number) => {
      setLyricsNotice(null);
      // First try to load from database
      try {
        const dbLyrics = await getLyricsByFilename(filename);
        const dbLines = (dbLyrics as { lines?: LyricLine[] }).lines;
        if (dbLines && dbLines.length > 0) {
          // Ensure section is always a string
          const lines: LyricLine[] = dbLines.map((l) => ({
            ...l,
            section: (l as { section?: string }).section ?? "VERSE",
          }));
          setLyrics(lines);
          setLyricsData(legacyToLyricsData(lines));
          setLyricsSource("database");
          return;
        }
      } catch {
        // No database lyrics found, try LRC
      }

      // Try bundled LRC file (prefer over CSV when available).
      // Public dir first (/audio/*.lrc in vite public), then the backend's
      // audio file endpoint — mirrors Visualizer.tsx's fallback chain.
      // LRC files never appear magically, so if we already probed this track
      // and found nothing, skip re-requesting (avoids duplicate 404s when the
      // late csvContent/libraryTracks retry re-runs this chain).
      if (!lrcAttemptedRef.current.has(filename)) {
        lrcAttemptedRef.current.add(filename);
        try {
          // Try exact track name first, then with spaces normalized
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
                  return;
                }
              }
            }
          }
        } catch {
          // No LRC file found, try CSV
        }
      }

      // Track-lyrics library: the user's own tracks with no LRC — match by
      // normalized title and use the library's estimated timing.
      const libraryEntry = findLibraryTrack(trackName, libraryTracksRef.current);
      if (libraryEntry) {
        try {
          const doc = await fetchTrackLyrics(libraryEntry);
          const libraryLines = toLyricLines(doc, { fallbackDurationSec: duration });
          if (libraryLines.length > 0) {
            setLyrics(libraryLines);
            setLyricsData(legacyToLyricsData(libraryLines));
            setLyricsSource("track-lyrics");
            return;
          }
        } catch {
          // Library fetch failed — fall through to CSV
        }
      }

      // Fallback to CSV parsing
      const parsedLyrics = parseLyricsFromCsv(csvContent, trackName, duration);
      if (parsedLyrics.length > 0) {
        setLyrics(parsedLyrics);
        setLyricsData(legacyToLyricsData(parsedLyrics));
        setLyricsSource("csv");
      } else {
        setLyricsSource("none");
        setLyricsNotice(
          "No lyrics found for this track - you can edit them manually or transcribe.",
        );
      }
    },
    [csvContent],
  );

  // Apply visual preset to current settings
  const applyVisualPreset = useCallback((preset: VisualPreset) => {
    // Apply lyric animation settings
    setFontSize(preset.lyrics.fontSize);
    setGlowIntensity(preset.lyrics.glowIntensity);
    // Store preset for use by visualizer
    // (In a full implementation, this would update a context or emit an event)
  }, []);

  // Transcribe audio and load synced lyrics.
  // transcribeAudio() already returns word-timed segments — use them directly
  // instead of a second fetch (the old /transcript/lyrics endpoint doesn't exist).
  const handleTranscribe = useCallback(async (filename: string) => {
    setIsTranscribing(true);
    setTranscriptionStatus("Starting transcription...");

    try {
      setTranscriptionStatus("Transcribing with Whisper...");
      const result = await transcribeAudio(filename);

      const segments = (result as { segments?: LyricLine[] }).segments;
      if (segments && segments.length > 0) {
        const lines: LyricLine[] = segments.map((l) => ({
          start: l.start,
          end: l.end,
          text: l.text,
          words: l.words,
          section: (l as { section?: string }).section ?? "VERSE",
        }));
        setLyrics(lines);
        setLyricsData(legacyToLyricsData(lines));
        setLyricsSource("database");
        setTranscriptionStatus(`Transcribed ${lines.length} lines (edit to refine)`);
      } else {
        setTranscriptionStatus("Transcription returned no lyrics");
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setTranscriptionStatus(`Transcription failed: ${msg}`);
    } finally {
      setIsTranscribing(false);
    }
  }, []);

  const trackRequestRef = useRef(0);
  const handleTrackSelect = useCallback(
    async (filename: string) => {
      const file = libraryFiles.find((f) => f.filename === filename);
      if (!file) return;

      // Leaving lyric-library mode: an audio file takes over playback
      setSelectedLibraryTrackId(null);
      setLibraryTrackDuration(null);

      // Guard against out-of-order responses when switching tracks quickly:
      // only the latest request may update state.
      const requestId = ++trackRequestRef.current;

      // Pause current audio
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

      try {
        // Ensure analysis exists (runs if not cached)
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
          // Load lyrics from database (or CSV fallback)
          void loadLyricsForTrack(file.name, filename, analysis.duration_seconds || 60);
        }
      } catch {
        if (trackRequestRef.current !== requestId) return;
        // Fallback to basic info
        setSelectedTrack({ ...file, duration: 60 });
      } finally {
        if (trackRequestRef.current === requestId) setIsLoadingAnalysis(false);
      }
    },
    [libraryFiles, autoPreset, loadLyricsForTrack],
  );

  // Select a track from the track-lyrics library (no audio file).
  // Loads the library lyrics with estimated timing and previews them in
  // demo mode — the demo timer drives `elapsed` since there is no audio.
  const handleLibraryTrackSelect = useCallback(
    async (id: string) => {
      if (!id) {
        setSelectedLibraryTrackId(null);
        setLibraryTrackDuration(null);
        return;
      }
      const entry = libraryTracks.find((e) => e.id === id);
      if (!entry) return;

      // Guard against out-of-order responses when switching tracks quickly
      const requestId = ++trackRequestRef.current;

      // Stop any playing audio — library tracks have no audio file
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

  // If the lyrics CSV or the track-lyrics index finished loading after a
  // track was selected (all load in parallel on mount), retry the fallback
  // chain once instead of leaving stale sample lyrics with source "none".
  useEffect(() => {
    if ((csvContent || libraryTracks.length > 0) && selectedTrack && lyricsSource === "none") {
      void loadLyricsForTrack(
        selectedTrack.name,
        selectedTrack.filename,
        selectedTrack.duration ?? 60,
      );
    }
  }, [csvContent, libraryTracks.length, selectedTrack, lyricsSource, loadLyricsForTrack]);

  // When library files load, check for pending track from Audio Analysis
  // or auto-select the first real track
  useEffect(() => {
    if (pendingTrackRef.current && libraryFiles.length > 0) {
      const match = libraryFiles.find((f) => f.filename === pendingTrackRef.current);
      if (match) {
        void handleTrackSelect(match.filename);
        pendingTrackRef.current = null;
        return;
      }
    }
    // Auto-select first real track when library loads and nothing is selected
    // (a lyric-library preview selection also counts as "something selected")
    if (!selectedTrack && !selectedLibraryTrackId && libraryFiles.length > 0) {
      void handleTrackSelect(libraryFiles[0].filename);
    }
  }, [libraryFiles.length, handleTrackSelect, selectedTrack, selectedLibraryTrackId]);

  const handlePresetChange = useCallback((id: string) => {
    setAutoPreset(false);
    setActivePreset(id);
  }, []);

  const resetSettings = useCallback(() => {
    setFontSize(40);
    setGlowIntensity(0.7);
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
      // The endpoint queues a render job — poll /api/jobs/{id} like the
      // music-video wizard does until it completes or fails.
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

  const sectionColors: Record<string, string> = {
    INTRO: "#818cf8",
    VERSE: "#60a5fa",
    CHORUS: "#c084fc",
    BRIDGE: "#f59e0b",
    "FINAL CHORUS": "#f472b6",
  };
  const currentColor = currentLine ? sectionColors[currentLine.section] || "#a5b4fc" : "#a5b4fc";

  return (
    <div className="kt-page">
      {/* Hidden audio element for real playback */}
      {audioUrl && (
        <audio
          ref={audioRef}
          src={audioUrl}
          crossOrigin="anonymous"
          preload="auto"
          className="kt-audio-hidden"
        />
      )}

      <header className="kt-header">
        <div className="kt-title-row">
          <Type size={22} className="kt-title-icon" />
          <div>
            <h1 className="kt-title">Kinetic Typography</h1>
            <p className="kt-subtitle">Configure animated lyric visuals for your tracks</p>
          </div>
        </div>
        <div className="kt-header-actions">
          {isLoadingAnalysis && <span className="kt-loading-badge">Loading analysis...</span>}
          <button className="kt-btn kt-btn-primary" onClick={togglePlay}>
            {isPlaying ? <Pause size={14} /> : <Play size={14} />}
            {isPlaying ? "Pause" : "Play"}
          </button>
        </div>
      </header>

      <div className="kt-content">
        {/* Preview Panel */}
        <div className="kt-preview-panel" ref={previewRef}>
          <div className="kt-preview-stage">
            <div className="kt-preview-bg">
              <div className="kt-preview-grid" />
              {/* Audio visualizer bars */}
              <div className="kt-audio-bass">
                <div
                  className="kt-bass-bar"
                  style={{
                    height: `${Math.min(100, (selectedTrack?.energy ?? 0.5) * 100 * (isPlaying ? 1.2 : 0.3))}%`,
                  }}
                />
              </div>
            </div>
            <div className="kt-preview-lyrics" ref={lyricsContainerRef}>
              {showSectionLabel && currentLine && (
                <div className="kt-preview-section" style={{ color: currentColor }}>
                  {currentLine.section}
                </div>
              )}
              <div className="kt-preview-lines">
                {previewLines.length === 0 && selectedTrack && (
                  <div className="kt-preview-line kt-preview-line--empty">
                    No lyrics for this track — transcribe or edit to add them
                  </div>
                )}
                {previewLines.map((line, idx) => {
                  const isCurrent = idx === currentLineIndex;
                  const distance = currentLineIndex >= 0 ? Math.abs(idx - currentLineIndex) : 99;
                  const opacity =
                    distance === 0 ? 1 : distance <= 1 ? 0.55 : distance <= 2 ? 0.25 : 0.08;
                  const scale = distance === 0 ? 1 : distance <= 1 ? 0.97 : 0.94;
                  const filter =
                    distance >= 3 ? "blur(2px)" : distance === 2 ? "blur(1px)" : "none";
                  const isPast = currentLineIndex >= 0 && idx < currentLineIndex;
                  const lineColor = isCurrent
                    ? currentColor
                    : isPast
                      ? `${currentColor}60`
                      : "#52525b";
                  return (
                    <div
                      key={idx}
                      data-line-index={idx}
                      className={`kt-preview-line ${isCurrent ? "kt-preview-line--active" : ""} ${isPast ? "kt-preview-line--past" : ""}`}
                      style={{
                        color: lineColor,
                        fontSize: `${fontSize * scale}px`,
                        opacity,
                        filter,
                        textShadow:
                          isCurrent && glowIntensity > 0
                            ? `0 0 ${20 * glowIntensity}px ${currentColor}, 0 0 ${40 * glowIntensity}px ${currentColor}40`
                            : "none",
                        transition:
                          "opacity 0.35s ease, transform 0.35s ease, filter 0.35s ease, color 0.35s ease, font-size 0.2s ease",
                      }}
                    >
                      {line.words && line.words.length > 0 ? (
                        <WordHighlight
                          line={line}
                          time={elapsed}
                          color={lineColor}
                          glowIntensity={isCurrent ? glowIntensity : 0}
                        />
                      ) : (
                        line.text ||
                        (selectedTrack ? "Press Play to start" : "Select a track and press Play")
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          <KineticTransport
            isPlaying={isPlaying}
            elapsed={elapsed}
            elapsedRef={elapsedRef}
            playbackDuration={playbackDuration}
            isMuted={isMuted}
            volume={volume}
            onTogglePlay={togglePlay}
            onSeek={seekTo}
            onToggleMute={() => setIsMuted((m) => !m)}
            onVolumeChange={(v) => {
              setVolume(v);
              setIsMuted(false);
            }}
          />
        </div>

        {/* Controls Panel */}
        <div className="kt-controls">
          {/* Track Selector */}
          <div className="kt-section-collapsible">
            <button
              className="kt-section-toggle"
              data-open={openSections.track ? "true" : "false"}
              onClick={() => toggleSection("track")}
            >
              <ChevronDown size={12} />
              <span>Track Selection</span>
            </button>
            <div className="kt-section-body" data-open={openSections.track ? "true" : "false"}>
              <div className="kt-section">
                <label className="kt-field-label" htmlFor="kt-track-select">
                  Track
                </label>
                <select
                  id="kt-track-select"
                  className="kt-select"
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
                  {/* Grouped: a track heads its own block and its preset
                      variants nest under it, so the list stays navigable once
                      variants exist. A group with no original (the source was
                      deleted) still renders its variants. */}
                  {libraryGroups.map((g) => (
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
                  ))}
                </select>
                {!audioLibraryLoading && libraryFiles.length === 0 && (
                  <span className="kt-transcription-status">
                    No audio in the library yet — upload a track from Audio Analysis to enable real
                    playback.
                  </span>
                )}
                <label className="kt-field-label" htmlFor="kt-lyrics-library-select">
                  Your tracks (lyric library)
                </label>
                <select
                  id="kt-lyrics-library-select"
                  className="kt-select"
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
                  <span className="kt-transcription-status">
                    Lyric library is empty or unreachable — check /track-lyrics/index.json.
                  </span>
                )}
                {selectedLibraryTrackId && lyricsSource !== "loading" && (
                  <span className="kt-transcription-status text-amber-400">
                    Lyrics: track-lyrics library (estimated timing — no LRC)
                  </span>
                )}
                {selectedTrack && (
                  <div className="kt-track-meta">
                    {selectedTrack.bpm && <span className="kt-badge">{selectedTrack.bpm} BPM</span>}
                    {selectedTrack.duration && (
                      <span className="kt-badge">{Math.round(selectedTrack.duration)}s</span>
                    )}
                    {selectedTrack.energy && (
                      <span className="kt-badge">
                        Energy {(selectedTrack.energy * 100).toFixed(0)}%
                      </span>
                    )}
                    {selectedTrack.beatTimes && (
                      <span className="kt-badge">{selectedTrack.beatTimes.length} beats</span>
                    )}
                  </div>
                )}
                {selectedTrack && lyricsSource !== "none" && lyricsSource !== "loading" && (
                  <span
                    className={`kt-transcription-status ${lyricsSource === "lrc" ? "text-emerald-400" : lyricsSource === "database" ? "text-blue-400" : "text-amber-400"}`}
                  >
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
                {selectedTrack && (
                  <button
                    className="kt-transcribe-btn"
                    onClick={() => void handleTranscribe(selectedTrack.filename)}
                    disabled={isTranscribing}
                  >
                    {isTranscribing ? (
                      <>
                        <Loader2 size={12} className="kt-spin" /> Transcribing...
                      </>
                    ) : (
                      <>
                        <Mic size={12} /> Transcribe
                      </>
                    )}
                  </button>
                )}
                {selectedTrack && (
                  <button className="kt-transcribe-btn" onClick={() => setShowLyricsEditor(true)}>
                    <>
                      <Edit3 size={12} /> Edit Lyrics
                    </>
                  </button>
                )}
                {selectedTrack && (
                  <button
                    className="kt-btn kt-btn-primary"
                    onClick={() => void handleGenerateVideo()}
                    disabled={isGeneratingVideo}
                  >
                    {isGeneratingVideo ? (
                      <>
                        <Loader2 size={12} className="kt-spin" /> Generating...
                      </>
                    ) : (
                      <>
                        <Film size={12} /> Generate Lyric Video
                      </>
                    )}
                  </button>
                )}
                {videoJob && (
                  <span className="kt-transcription-status text-emerald-400">
                    {videoJob.message ?? `Queued job ${videoJob.job_id?.slice(0, 8)}`}
                  </span>
                )}
                {videoJobStatus && (
                  <span className="kt-transcription-status">{videoJobStatus}</span>
                )}
                {videoJobError && (
                  <span className="kt-transcription-status text-red-400">
                    {videoJobError}{" "}
                    <button
                      className="underline hover:text-red-300"
                      onClick={() => void handleGenerateVideo()}
                    >
                      Retry
                    </button>
                  </span>
                )}
                {selectedTrack && lyricsNotice && (
                  <span className="kt-transcription-status text-amber-400">{lyricsNotice}</span>
                )}
                {transcriptionStatus && (
                  <span className="kt-transcription-status">{transcriptionStatus}</span>
                )}
              </div>
            </div>
          </div>

          {/* Preset Selector */}
          <div className="kt-section-collapsible">
            <button
              className="kt-section-toggle"
              data-open={openSections.preset ? "true" : "false"}
              onClick={() => toggleSection("preset")}
            >
              <ChevronDown size={12} />
              <span>Animation Preset</span>
            </button>
            <div className="kt-section-body" data-open={openSections.preset ? "true" : "false"}>
              <div className="kt-section">
                <label className="kt-auto-toggle">
                  <input
                    type="checkbox"
                    checked={autoPreset}
                    onChange={(e) => setAutoPreset(e.target.checked)}
                  />
                  Auto
                </label>
                <div className="kt-preset-grid">
                  {kineticPresetList.map((p) => (
                    <button
                      key={p.id}
                      className={`kt-preset-card ${activePreset === p.id ? "active" : ""}`}
                      onClick={() => handlePresetChange(p.id)}
                      aria-pressed={activePreset === p.id}
                    >
                      <span className="kt-preset-name">
                        {activePreset === p.id && <span className="kt-preset-check">✓ </span>}
                        {p.name}
                      </span>
                      <span className="kt-preset-desc">{p.description}</span>
                      <div className="kt-preset-genres">
                        {p.genres.slice(0, 3).map((g) => (
                          <span key={g} className="kt-preset-genre">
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
          <div className="kt-section-collapsible">
            <button
              className="kt-section-toggle"
              data-open={openSections.visualPreset ? "true" : "false"}
              onClick={() => toggleSection("visualPreset")}
            >
              <ChevronDown size={12} />
              <span>Visual Preset</span>
            </button>
            <div
              className="kt-section-body"
              data-open={openSections.visualPreset ? "true" : "false"}
            >
              <div className="kt-section">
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
          <div className="kt-section-collapsible">
            <button
              className="kt-section-toggle"
              data-open={openSections.style ? "true" : "false"}
              onClick={() => toggleSection("style")}
            >
              <ChevronDown size={12} />
              <span>Style</span>
            </button>
            <div className="kt-section-body" data-open={openSections.style ? "true" : "false"}>
              <div className="kt-section">
                <div className="kt-slider-row">
                  <label>Size</label>
                  <input
                    type="range"
                    min="24"
                    max="96"
                    value={fontSize}
                    onChange={(e) => setFontSize(parseInt(e.target.value))}
                  />
                  <span className="kt-slider-val">{fontSize}px</span>
                </div>
                <div className="kt-slider-row">
                  <label>Glow</label>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    value={glowIntensity}
                    onChange={(e) => setGlowIntensity(parseFloat(e.target.value))}
                  />
                  <span className="kt-slider-val">{(glowIntensity * 100).toFixed(0)}%</span>
                </div>
              </div>
            </div>
          </div>

          {/* Display Options */}
          <div className="kt-section-collapsible">
            <button
              className="kt-section-toggle"
              data-open={openSections.display ? "true" : "false"}
              onClick={() => toggleSection("display")}
            >
              <ChevronDown size={12} />
              <span>Display</span>
            </button>
            <div className="kt-section-body" data-open={openSections.display ? "true" : "false"}>
              <div className="kt-section">
                <label className="kt-toggle">
                  <input
                    type="checkbox"
                    checked={showSectionLabel}
                    onChange={(e) => setShowSectionLabel(e.target.checked)}
                  />
                  <span>Show section labels</span>
                </label>
                <label className="kt-toggle">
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
          <div className="kt-section-collapsible">
            <button
              className="kt-section-toggle"
              data-open={openSections.presetDetails ? "true" : "false"}
              onClick={() => toggleSection("presetDetails")}
            >
              <ChevronDown size={12} />
              <span>Active Preset: {preset.name}</span>
            </button>
            <div
              className="kt-section-body"
              data-open={openSections.presetDetails ? "true" : "false"}
            >
              <div className="kt-section">
                <p className="kt-preset-detail">{preset.description}</p>
                <div className="kt-preset-genres">
                  {preset.genres.map((g) => (
                    <span key={g} className="kt-preset-genre">
                      {g}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* Reset */}
          <button className="kt-reset-btn" onClick={resetSettings}>
            <RotateCcw size={14} /> Reset All
          </button>
        </div>
      </div>

      {/* Lyrics Editor Modal */}
      <LyricsEditorModal
        isOpen={showLyricsEditor}
        onClose={() => setShowLyricsEditor(false)}
        lyricsData={lyricsData}
        onSave={(data) => {
          setLyricsData(data);
          // Convert to legacy format for the current display
          const legacyLines = lyricsDataToLegacy(data);
          setLyrics(legacyLines);
        }}
        trackName={selectedTrack?.name}
        currentTime={elapsed}
        isPlaying={isPlaying}
        onCaptureTime={(_type) => {
          // Return the current playback time for capture
          return elapsed;
        }}
      />
    </div>
  );
}
