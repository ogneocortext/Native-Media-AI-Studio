/**
 * useTrackSelection &mdash; "pick a track &rarr; parse &rarr; decode &rarr; reset derived state".
 *
 * Extracted from Visualizer.tsx (T-VIZ-10). The hook owns everything that
 * happens between the user picking a track (file picker, library dropdown or
 * pending-track handoff) and that track being ready to render:
 *
 * - resolving the file ref + object URL,
 * - kicking off (or reusing) stem/tempo analysis,
 * - loading LRC lyrics,
 * - auto-selecting kinetic preset, genre reactivity preset and visual preset,
 * - resetting per-track derived audio state so stale beats/peaks/lyrics
 *   never linger on the canvas.
 *
 * The component supplies state, setters, refs and api collaborators; the hook
 * returns the callbacks the component wires into JSX. Zero behavior change.
 */
import { useCallback, useEffect, useRef } from "react";
import { parseLrcContent } from "./lyricsParser";
import type { LyricLine } from "./components/LyricOverlay";
import type { AudioAnalysisData, AudioData } from "./types";
import { DEFAULT_VIZ_PARAMS } from "./types";
import type { VizMode } from "./visualizerHelpers";
import type { LibraryFile } from "./visualizerHelpers";
import type { ReactivityGenrePreset } from "./reactivityGenrePresets";
import type { VisualPreset } from "./visualPresets";
import type { TrackVisualProfile } from "./trackVisualProfiles";
import type { VisualizerState, VisualizerStateSetters } from "./useVisualizerState";
import type { LrcSyncData } from "./useLrcSync";
import { consumePendingTrack } from "../../utils/pendingTrack";

/** localStorage key for the last-selected library track (session restore). */
const LAST_TRACK_KEY = "viz:lastTrack";
import type { ToastOptions, ToastType } from "../../utils/toast";

// Function-typed properties (not method shorthand) so destructuring `api`
// can't trip unbound-method — these collaborators never use `this`.
export interface UseTrackSelectionApi {
  ensureAnalysis: (fileRef: string) => Promise<{ analysis?: unknown } | null>;
  ensureAudioContext: () => Promise<void>;
  cleanTrackName: (fileRef: string) => string;
  encodeAudioRef: (fileRef: string) => string;
  audioRefForFile: (file: LibraryFile) => string;
  showToast: (message: string, typeOrOptions?: ToastType | ToastOptions) => void;
  selectPresetForTrack: (cleanName: string, energy: number) => string;
  matchReactivityGenrePreset: (names: string[]) => ReactivityGenrePreset | null;
  resolveTrackVisualProfile: (cleanName: string) => TrackVisualProfile | null;
  selectVisualPreset: (
    cleanName: string,
    kineticPreset: string | undefined,
    energy: number,
    realBpm: number | undefined,
  ) => string;
  visualizationStyleToPresetId: (style: string) => string | null;
  visualPresets: Record<string, VisualPreset>;
  buildTunedPreset: (profile: TrackVisualProfile) => VisualPreset;
  selectVizMode: (
    cleanName: string,
    kineticPreset: string | undefined,
    energy: number,
    realBpm: number | undefined,
  ) => VizMode;
  toAnalysisData: (raw: unknown) => AudioAnalysisData | null;
  resetClock: () => void;
  resetGraph: () => void;
}

export interface UseTrackSelectionOptions {
  state: {
    analysisData: VisualizerState["analysisData"];
    trackMetadata: VisualizerState["trackMetadata"];
    vizMode: VisualizerState["vizMode"];
    pendingTrack: VisualizerState["pendingTrack"];
    currentFilename: VisualizerState["currentFilename"];
    libraryFiles: LibraryFile[];
  };
  setters: Pick<
    VisualizerStateSetters,
    | "setError"
    | "setCurrentFilename"
    | "setAudioUrl"
    | "setDemoEnabled"
    | "setIsPaused"
    | "setActiveVisualPresetId"
    | "setLoopRegion"
    | "setLoopAnchor"
    | "setAnalyzing"
    | "setTrackMetadata"
    | "setLyrics"
    | "setLyricsVisible"
    | "setKineticPreset"
    | "setReactivityTriad"
    | "setFrequencyFocus"
    | "setReactivityGain"
    | "setActiveGenrePresetId"
    | "setVizParams"
    | "setBgColor"
    | "setMeshColor"
    | "setVisualizationStyle"
    | "setVizMode"
    | "setLiveAudioData"
    | "setPendingTrack"
    | "setElapsed"
    | "setAnalysisData"
    | "setModeFade"
  >;
  refs: {
    audioElRef: React.MutableRefObject<HTMLAudioElement | null>;
    objectUrlRef: React.MutableRefObject<string | null>;
    liveAudioDataRef: React.MutableRefObject<AudioData>;
    lastBeatIdxRef: React.MutableRefObject<number>;
    lastBeatAtRef: React.MutableRefObject<number>;
    last3DUiUpdateRef: React.MutableRefObject<number>;
    lrcSyncLiveRef: React.MutableRefObject<LrcSyncData | null>;
    audioElapsedRef: React.MutableRefObject<number>;
    userPickedGenrePresetRef: React.MutableRefObject<boolean>;
    userPickedVizModeRef: React.MutableRefObject<boolean>;
    visualPresetLockRef: React.MutableRefObject<number>;
  };
  api: UseTrackSelectionApi;
}

// Function-typed properties so destructuring can't trip unbound-method.
export interface UseTrackSelectionResult {
  handleFile: (file: File) => void;
  handleSelectLibraryTrack: (fileRef: string) => Promise<void>;
  parseLyricsForTrack: (trackName: string, folder?: string) => Promise<LyricLine[]>;
  deriveTrackMeta: (analysis: AudioAnalysisData | null) => {
    bpm?: number;
    energy?: number;
    duration_seconds?: number;
  } | null;
  /** Reset per-track derived audio state so a new track never inherits stale beats/peaks/lyrics timing. */
  resetAudioDerivedState: () => void;
}

export function useTrackSelection({
  state,
  setters,
  refs,
  api,
}: UseTrackSelectionOptions): UseTrackSelectionResult {
  const { analysisData, trackMetadata, vizMode, pendingTrack, currentFilename, libraryFiles } = state;
  const {
    setError,
    setCurrentFilename,
    setAudioUrl,
    setDemoEnabled,
    setIsPaused,
    setActiveVisualPresetId,
    setLoopRegion,
    setLoopAnchor,
    setAnalyzing,
    setTrackMetadata,
    setLyrics,
    setLyricsVisible,
    setKineticPreset,
    setReactivityTriad,
    setFrequencyFocus,
    setReactivityGain,
    setActiveGenrePresetId,
    setVizParams,
    setBgColor,
    setMeshColor,
    setVisualizationStyle,
    setVizMode,
    setLiveAudioData,
    setPendingTrack,
    setElapsed,
    setAnalysisData,
    setModeFade,
  } = setters;
  const {
    audioElRef,
    objectUrlRef,
    liveAudioDataRef,
    lastBeatIdxRef,
    lastBeatAtRef,
    last3DUiUpdateRef,
    lrcSyncLiveRef,
    audioElapsedRef,
    userPickedGenrePresetRef,
    userPickedVizModeRef,
    visualPresetLockRef,
  } = refs;
  const {
    ensureAnalysis,
    ensureAudioContext,
    cleanTrackName,
    encodeAudioRef,
    audioRefForFile,
    showToast,
    selectPresetForTrack,
    matchReactivityGenrePreset,
    resolveTrackVisualProfile,
    selectVisualPreset,
    visualizationStyleToPresetId,
    visualPresets,
    buildTunedPreset,
    selectVizMode,
    toAnalysisData,
    resetClock,
    resetGraph,
  } = api;

  const trackRequestRef = useRef(0);

  const parseLyricsForTrack = useCallback(
    async (trackName: string, folder?: string): Promise<LyricLine[]> => {
      if (!trackName) return [];

      // Ensure the filename has .lrc extension
      const lrcBase = trackName.endsWith(".lrc")
        ? trackName
        : trackName.replace(/\.(mp3|wav|flac|ogg|m4a)$/i, "") + ".lrc";
      const candidates = folder ? [`${folder}/${lrcBase}`, lrcBase] : [lrcBase];

      // Try public directory first (fast, no backend needed)
      for (const candidate of candidates) {
        try {
          const publicLrc = await fetch(`/audio/${encodeAudioRef(candidate)}`);
          if (publicLrc.ok) {
            const lrcContent = await publicLrc.text();
            const lrcLyrics = parseLrcContent(lrcContent);
            if (lrcLyrics.length > 0) return lrcLyrics;
          }
        } catch {
          // Fall through
        }
      }

      // Try backend API
      for (const candidate of candidates) {
        try {
          const apiLrc = await fetch(`/api/audio/file/${encodeAudioRef(candidate)}`);
          if (apiLrc.ok) {
            const lrcContent = await apiLrc.text();
            const lrcLyrics = parseLrcContent(lrcContent);
            if (lrcLyrics.length > 0) return lrcLyrics;
          }
        } catch {
          // Fall through
        }
      }

      // No LRC found — return empty so the canvas stays text-free.
      return [];
    },
    [],
  );

  /** Reset per-track derived audio state so a new track never inherits stale beats/peaks/lyrics timing. */
  const resetAudioDerivedState = useCallback(() => {
    audioElapsedRef.current = 0;
    setElapsed(0);
    resetClock();
    lrcSyncLiveRef.current = null;
    // Lyrics are strictly LRC-derived: a new track starts wordless so stale
    // lines can never linger on the canvas when the next track has no LRC.
    setLyrics([]);
    setLyricsVisible(false);
    lastBeatIdxRef.current = -1;
    lastBeatAtRef.current = 0;
    last3DUiUpdateRef.current = 0;
    // Fade the main track back in (hard gain cuts cause clicks/pops) and
    // reset its EQ to flat on track change.
    resetGraph();
    const idle: AudioData = {
      bass: 0,
      mid: 0,
      treble: 0,
      overall: 0,
      beat: false,
      peak: 0,
      energy: 0,
      drumType: null,
      nextBeatIn: 0,
    };
    liveAudioDataRef.current = idle;
    setLiveAudioData(idle);
  }, []);

  const handleFile = useCallback(
    (file: File) => {
      setError(null);
      // Stop the previous element before revoking its object URL — revoking mid-play
      // aborts playback with a network error on the remounting element.
      audioElRef.current?.pause();
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = null;
      }
      const url = URL.createObjectURL(file);
      objectUrlRef.current = url;
      resetAudioDerivedState();
      setCurrentFilename(null);
      setAudioUrl(url);
      setDemoEnabled(false);
      setIsPaused(false);
      // Ensure shared AudioContext exists so stems can reuse it.
      void ensureAudioContext();
    },
    [resetAudioDerivedState, ensureAudioContext],
  );

  const handleSelectLibraryTrack = useCallback(
    async (fileRef: string) => {
      if (!fileRef) return;
      const requestId = ++trackRequestRef.current;
      const isStale = () => requestId !== trackRequestRef.current;
      const presetLockAtStart = visualPresetLockRef.current;
      setError(null);
      resetAudioDerivedState();
      setCurrentFilename(fileRef);
      try {
        localStorage.setItem(LAST_TRACK_KEY, fileRef);
      } catch {
        /* storage unavailable (private mode) — restore just won't happen */
      }
      // Segment-wise encoding keeps subfolder slashes intact for :path routes.
      setAudioUrl(`/api/audio/file/${encodeAudioRef(fileRef)}`);
      setDemoEnabled(false);
      setIsPaused(false);
      // Ensure shared AudioContext exists before stems can load.
      void ensureAudioContext();
      // New track: clear manual preset lock so auto-apply is allowed to run.
      setActiveVisualPresetId(null);
      // New track: an A-B loop from the previous track makes no sense.
      setLoopRegion(null);
      setLoopAnchor(null);
      // New track: the manual genre-preset and viz-mode guards reset so
      // auto-apply may run again (a pick made mid-load still wins — see
      // below). Done via a helper: assigning `.current = false` inline
      // would let TS narrow the refs to `false` for the rest of this
      // callback and flag the mid-load guards as dead — they are not,
      // because UI events can flip them during the awaits.
      const clearManualPickGuards = () => {
        userPickedGenrePresetRef.current = false;
        userPickedVizModeRef.current = false;
      };
      clearManualPickGuards();
      const trackFolder = fileRef.includes("/") ? fileRef.slice(0, fileRef.lastIndexOf("/")) : "";
      const cleanName = cleanTrackName(fileRef);
      // Lyrics fetch runs concurrently with analysis — presets used to wait
      // on the slow sequential path (analysis → lyrics) before applying.
      const lyricsPromise = parseLyricsForTrack(cleanName, trackFolder);
      // Record index signatures don't include `undefined` (no
      // noUncheckedIndexedAccess), but a missing key really can be absent —
      // widen the lookup so the null checks below stay meaningful.
      const cachedAnalysis = analysisData[fileRef] as AudioAnalysisData | undefined;
      let analysis: AudioAnalysisData | null = cachedAnalysis ?? null;
      const cachedMeta = trackMetadata[fileRef] as
        | { bpm?: number; duration?: number }
        | undefined;
      // Cached/hydrated analyses carry tempo_bpm too — don't lose the BPM
      // hint just because trackMetadata hasn't been populated yet.
      let realBpm =
        cachedMeta?.bpm ??
        (analysis?.tempo_bpm ? Math.round(analysis.tempo_bpm) : undefined);
      if (!analysis) {
        // Surface progress: a fresh analysis can take a while, during which the
        // visualizer runs on the fallback (threshold) beat detector — visibly
        // looser timing than analysis beat_times. The Analyze button doubles as
        // the progress indicator via the shared `analyzing` flag.
        setAnalyzing(true);
        try {
          // Try to get cached analysis first, then ensure analysis (runs if needed)
          const result = await ensureAnalysis(fileRef);
          if (isStale()) return;
          const ensuredAnalysis = toAnalysisData(result?.analysis);
          if (ensuredAnalysis) {
            analysis = ensuredAnalysis;
            setAnalysisData((prev) => ({ ...prev, [fileRef]: ensuredAnalysis }));
            realBpm = ensuredAnalysis.tempo_bpm ? Math.round(ensuredAnalysis.tempo_bpm) : undefined;
            if (realBpm) setTrackMetadata((prev) => ({ ...prev, [fileRef]: { bpm: realBpm } }));
          } else if (result && !result.analysis) {
            showToast("Analysis came back empty — visuals use live audio only", "warning");
          }
        } catch {
          // Never fail silently: without analysis there is no beat sync.
          showToast("Track analysis failed — visuals use live audio only", "error");
        } finally {
          if (!isStale()) setAnalyzing(false);
        }
      }
      if (isStale()) return;

      // Load lyrics for this track (LRC only — no LRC means a text-free canvas)
      const trackLyrics = await lyricsPromise;
      if (isStale()) return;
      setLyrics(trackLyrics);
      setLyricsVisible(trackLyrics.length > 0);

      const energy = analysis?.energy_curve.length
        ? analysis.energy_curve.reduce((a, b) => a + b, 0) / analysis.energy_curve.length
        : 0.5;
      // Kinetic preset resolution happens ONCE below: the visual preset
      // bundle carries its own kineticPreset and used to overwrite an
      // earlier standalone write — two systems fighting in one batch.
      // This heuristic (genre match + confident backend suggestion) is the
      // fallback for when no visual preset applies.
      let fallbackKineticId = selectPresetForTrack(cleanName, energy);
      if (
        fallbackKineticId === "cinematic" &&
        analysis?.suggested_kinetic_preset &&
        (analysis.suggested_kinetic_preset_confidence ?? 0) > 0.6
      ) {
        fallbackKineticId = analysis.suggested_kinetic_preset;
      }
      if (isStale()) return;

      // Plan 2.3 — auto-select a genre reactivity preset from the
      // track name (the same signal the kinetic auto-select uses).
      // Guard: a preset the user picked by hand while analysis was
      // loading wins over the auto-apply.
      if (!userPickedGenrePresetRef.current) {
        const genrePreset = matchReactivityGenrePreset([cleanName]);
        if (genrePreset) {
          setReactivityTriad(genrePreset.triad);
          setFrequencyFocus(genrePreset.focus);
          setReactivityGain(genrePreset.gain);
          setActiveGenrePresetId(genrePreset.id);
        } else {
          setActiveGenrePresetId(null);
        }
      }

      // Auto-apply optimized visual preset based on track characteristics.
      // Track-specific tuned profiles (trackVisualProfiles.ts) win over the
      // generic genre/energy/BPM guess; unknown tracks fall back to
      // selectVisualPreset(). Guard: if the user manually picked a preset
      // while we were awaiting ensureAnalysis()/parseLyrics, do not clobber
      // that choice.
      const trackProfile = resolveTrackVisualProfile(cleanName);
      let visualPresetId = selectVisualPreset(cleanName, undefined, energy, realBpm);
      let usedBackendVisualFallback = false;
      // Backend decision-model fallback: when no tuned profile exists and the
      // generic selector returned the balanced default, promote a confident
      // backend visualization suggestion onto a matching preset.
      if (
        !trackProfile &&
        visualPresetId === "balanced" &&
        analysis?.suggested_visualization &&
        (analysis.suggested_visualization_confidence ?? 0) > 0.55
      ) {
        const styleMapped = visualizationStyleToPresetId(analysis.suggested_visualization);
        // Record index signatures hide `undefined` — annotate so the
        // existence check below stays meaningful (missing keys are real).
        const mappedPreset: VisualPreset | undefined = styleMapped
          ? visualPresets[styleMapped]
          : undefined;
        if (styleMapped && mappedPreset) {
          visualPresetId = styleMapped;
          usedBackendVisualFallback = true;
        }
      }
      // `visualPresets[...]` can really miss — widen the expression itself
      // (a `T | undefined` annotation alone is narrowed back to `T`).
      let visualPreset = visualPresets[visualPresetId] as VisualPreset | undefined;
      let tunedTitle: string | null = null;
      const tunedBasePreset: VisualPreset | undefined = trackProfile
        ? visualPresets[trackProfile.basePresetId]
        : undefined;
      if (trackProfile && tunedBasePreset) {
        visualPreset = buildTunedPreset(trackProfile);
        visualPresetId = trackProfile.basePresetId;
        tunedTitle = trackProfile.title;
      }
      if (visualPreset) {
        if (visualPresetLockRef.current !== presetLockAtStart || isStale()) {
          // Skip auto-apply: user manually picked a preset while we were awaiting analysis/lyrics.
        } else {
          // Two-phase cover transition (T-VIZ-45): the old code applied the
          // whole bundle and pulsed the fade in ONE batch — the black cover
          // started fading in the same frame the new style/colors mounted,
          // so it never actually covered the swap and every track change
          // read as a hard cut ("whiplash"). Now: cover fully (~380ms > the
          // 300ms CSS fade-in), apply the bundle under full black, then
          // reveal. The style swap is a remount — only a real cover hides it.
          setModeFade(1);
          window.setTimeout(() => {
            if (isStale() || visualPresetLockRef.current !== presetLockAtStart) return;
            // One kinetic write: the preset bundle's own kineticPreset wins;
            // the genre heuristic is only the fallback when no preset applies.
            setKineticPreset(visualPreset.kineticPreset);
            setVizParams({ ...DEFAULT_VIZ_PARAMS, ...visualPreset.vizParams });
            setBgColor(visualPreset.bgColor);
            setMeshColor(visualPreset.meshColor);
            setVisualizationStyle(visualPreset.visualizationStyle);
            setActiveVisualPresetId(visualPresetId);
            // Let the swap commit a frame under full cover, then reveal.
            window.setTimeout(() => {
              if (!isStale()) setModeFade(0);
            }, 80);
          }, 380);
          showToast(
            tunedTitle
              ? `Applied tuned visuals for "${tunedTitle}" (based on ${visualPreset.name})`
              : usedBackendVisualFallback
                ? `Applied "${visualPreset.name}" preset — ${visualPreset.description} (suggested by analysis)`
                : `Applied "${visualPreset.name}" preset — ${visualPreset.description}`,
            "info",
          );
        }
      } else {
        // No catalog preset resolved — still apply the kinetic fallback
        // (previously written unconditionally before the preset block).
        setKineticPreset(fallbackKineticId);
      }

      // Q4 — auto-select the viz mode from the track's characteristics,
      // falling back down VIZ_MODE_PRIORITY if the top choice isn't suitable.
      // A manual pick made while loading wins (guard ref). Only set when it
      // differs, to avoid a needless re-render / crossfade.
      // Delayed ~400ms: the preset identity swap and the mode crossfade used
      // to land in the same frame (double transition). Letting the preset
      // fade finish first makes the mode swap its own clean beat.
      if (!userPickedVizModeRef.current && !isStale()) {
        const autoMode = selectVizMode(cleanName, undefined, energy, realBpm);
        if (vizMode !== autoMode) {
          window.setTimeout(() => {
            if (isStale() || userPickedVizModeRef.current) return;
            setVizMode(autoMode);
          }, 400);
        }
      }

      // Store analysis for manual AI enrichment — user explicitly clicks "Enhance with AI"
      // (previous fire-and-forget auto-generation removed: it overwrote the visible preset silently)
    },
    [
      analysisData,
      trackMetadata,
      parseLyricsForTrack,
      resetAudioDerivedState,
      setError,
      setCurrentFilename,
      setAudioUrl,
      setDemoEnabled,
      setIsPaused,
      setActiveVisualPresetId,
      setLoopRegion,
      setLoopAnchor,
      setAnalyzing,
      setTrackMetadata,
      setLyrics,
      setLyricsVisible,
      setKineticPreset,
      setReactivityTriad,
      setFrequencyFocus,
      setReactivityGain,
      setActiveGenrePresetId,
      setVizParams,
      setBgColor,
      setMeshColor,
      setVisualizationStyle,
      setVizMode,
      ensureAnalysis,
      ensureAudioContext,
      showToast,
      selectPresetForTrack,
      matchReactivityGenrePreset,
      resolveTrackVisualProfile,
      selectVisualPreset,
      visualizationStyleToPresetId,
      visualPresets,
      buildTunedPreset,
      selectVizMode,
      vizMode,
      setModeFade,
    ],
  );

  const deriveTrackMeta = useCallback((analysis: AudioAnalysisData | null) => {
    if (!analysis) return null;
    const energyAvg = analysis.energy_curve.length
      ? analysis.energy_curve.reduce((a, b) => a + b, 0) / analysis.energy_curve.length
      : undefined;
    return {
      bpm: analysis.tempo_bpm ? Math.round(analysis.tempo_bpm) : undefined,
      energy: energyAvg,
      duration_seconds: analysis.duration_seconds || undefined,
    };
  }, []);

  // Media Library handoff: auto-select a pending track exactly once. The handoff
  // may carry a bare filename while the library entry lives in a subfolder, so
  // resolve against the loaded library (by ref or bare name) before selecting.
  useEffect(() => {
    const pending = consumePendingTrack();
    if (pending) setPendingTrack(pending);
  }, []);

  useEffect(() => {
    if (!pendingTrack || libraryFiles.length === 0) return;
    const match = libraryFiles.find(
      (f) => audioRefForFile(f) === pendingTrack || f.filename === pendingTrack,
    );
    void handleSelectLibraryTrack(match ? audioRefForFile(match) : pendingTrack);
    setPendingTrack(null);
  }, [pendingTrack, libraryFiles]);

  // Last-track restore: a fresh visit with no pending handoff and nothing
  // selected re-selects the last library track once the library loads, so
  // returning users land on their music instead of the empty state. Only
  // fires when the stored ref still resolves to a library file — a deleted
  // track is skipped silently. Runs at most once per mount.
  const lastTrackRestoreRef = useRef(false);
  useEffect(() => {
    if (
      lastTrackRestoreRef.current ||
      pendingTrack ||
      currentFilename ||
      libraryFiles.length === 0
    ) {
      return;
    }
    lastTrackRestoreRef.current = true;
    let last: string | null = null;
    try {
      last = localStorage.getItem(LAST_TRACK_KEY);
    } catch {
      /* storage unavailable — skip restore */
    }
    if (!last) return;
    const match = libraryFiles.find(
      (f) => audioRefForFile(f) === last || f.filename === last,
    );
    if (match) void handleSelectLibraryTrack(audioRefForFile(match));
  }, [pendingTrack, currentFilename, libraryFiles, handleSelectLibraryTrack, audioRefForFile]);

  return {
    handleFile,
    handleSelectLibraryTrack,
    parseLyricsForTrack,
    deriveTrackMeta,
    resetAudioDerivedState,
  };
}
