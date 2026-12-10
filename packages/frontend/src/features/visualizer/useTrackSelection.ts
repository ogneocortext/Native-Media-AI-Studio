/**
 * useTrackSelection &mdash; "pick a track &rarr; parse &rarr; decode &rarr; reset derived state".
 *
 * Extracted from Visualizer.tsx (T-VIZ-10). The hook owns everything that
 * happens between the user picking a track (file picker, library dropdown or
 * pending-track handoff) and that track being ready to render:
 *
 * - resolving the file ref + object URL,
 * - kicking off (or reusing) stem/tempo analysis (beat sync only —
 *   nothing visual waits on it or reacts to it),
 * - loading LRC lyrics,
 * - restoring the look the user previously applied to this track
 *   (trackLookMemory), or offering the track's tuned profile on the
 *   stage when one exists — a track pick never auto-selects a look,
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
import type { LibraryFile } from "./visualizerHelpers";
import type { VisualPreset } from "./visualPresets";
import { trackVisualProfiles, type TrackVisualProfile } from "./trackVisualProfiles";
import { readTrackLook } from "./trackLookMemory";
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
  resolveTrackVisualProfile: (cleanName: string) => TrackVisualProfile | null;
  visualPresets: Record<string, VisualPreset>;
  buildTunedPreset: (profile: TrackVisualProfile) => VisualPreset;
  toAnalysisData: (raw: unknown) => AudioAnalysisData | null;
  resetClock: () => void;
  resetGraph: () => void;
}

export interface UseTrackSelectionOptions {
  state: {
    analysisData: VisualizerState["analysisData"];
    trackMetadata: VisualizerState["trackMetadata"];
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
    | "setVizParams"
    | "setBgColor"
    | "setMeshColor"
    | "setVisualizationStyle"
    | "setLiveAudioData"
    | "setPendingTrack"
    | "setElapsed"
    | "setAnalysisData"
    | "setTrackLookOffer"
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
  const { analysisData, trackMetadata, pendingTrack, currentFilename, libraryFiles } = state;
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
    setVizParams,
    setBgColor,
    setMeshColor,
    setVisualizationStyle,
    setLiveAudioData,
    setPendingTrack,
    setElapsed,
    setAnalysisData,
    setTrackLookOffer,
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
  } = refs;
  const {
    ensureAnalysis,
    ensureAudioContext,
    cleanTrackName,
    encodeAudioRef,
    audioRefForFile,
    showToast,
    resolveTrackVisualProfile,
    visualPresets,
    buildTunedPreset,
    toAnalysisData,
    resetClock,
    resetGraph,
  } = api;

  const trackRequestRef = useRef(0);
  // Which track request currently owns the shared `analyzing` flag. A
  // request takes ownership when it starts an analysis; only the owner
  // may lower the flag when it settles. A pick with cached analysis
  // never takes ownership, so it cannot strand the flag up (T-VIZ-78).
  const analyzingRequestRef = useRef(0);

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
      setTrackLookOffer(null);
      setAudioUrl(url);
      setDemoEnabled(false);
      setIsPaused(false);
      // Ensure shared AudioContext exists so stems can reuse it.
      void ensureAudioContext();
    },
    [resetAudioDerivedState, ensureAudioContext, setTrackLookOffer],
  );

  const handleSelectLibraryTrack = useCallback(
    async (fileRef: string) => {
      if (!fileRef) return;
      const requestId = ++trackRequestRef.current;
      const isStale = () => requestId !== trackRequestRef.current;
      setError(null);
      setTrackLookOffer(null);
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
      // New track: an A-B loop from the previous track makes no sense.
      setLoopRegion(null);
      setLoopAnchor(null);
      const trackFolder = fileRef.includes("/") ? fileRef.slice(0, fileRef.lastIndexOf("/")) : "";
      const cleanName = cleanTrackName(fileRef);
      // Lyrics fetch runs concurrently with analysis — presets used to wait
      // on the slow sequential path (analysis → lyrics) before applying.
      const lyricsPromise = parseLyricsForTrack(cleanName, trackFolder);
      // Look resolution (T-VIZ-69): a track pick never decides a look.
      // A look the user applied to this track before is restored as
      // part of the pick — their own recorded choice, landing with the
      // track change itself. A tuned profile that has never been
      // applied is offered on the stage instead of applied. No
      // remembered look and no profile: the current look persists.
      const applyLookBundle = (preset: VisualPreset, activeId: string) => {
        setKineticPreset(preset.kineticPreset);
        setVizParams({ ...DEFAULT_VIZ_PARAMS, ...preset.vizParams });
        setBgColor(preset.bgColor);
        setMeshColor(preset.meshColor);
        setVisualizationStyle(preset.visualizationStyle);
        setActiveVisualPresetId(activeId);
      };
      const remembered = readTrackLook(fileRef);
      let lookRestored = false;
      if (remembered?.kind === "tuned") {
        const profile = trackVisualProfiles[remembered.profileId] as
          | TrackVisualProfile
          | undefined;
        const base = profile
          ? (visualPresets[profile.basePresetId] as VisualPreset | undefined)
          : undefined;
        if (profile && base) {
          applyLookBundle(buildTunedPreset(profile), profile.basePresetId);
          lookRestored = true;
        }
      } else if (remembered?.kind === "preset") {
        const preset = visualPresets[remembered.presetId] as VisualPreset | undefined;
        if (preset) {
          applyLookBundle(preset, remembered.presetId);
          lookRestored = true;
        }
      }
      if (!lookRestored) {
        const profile = resolveTrackVisualProfile(cleanName);
        if (profile) setTrackLookOffer({ profileId: profile.id, title: profile.title });
      }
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
        analyzingRequestRef.current = requestId;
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
          // Lower the flag only while this request still owns it. The
          // old stale guard stranded the flag: pick an uncached track,
          // then a cached one (which never enters this block), and the
          // first request's settle skipped the clear because a newer
          // pick had made it stale — leaving `analyzing` true with
          // nothing running.
          if (analyzingRequestRef.current === requestId) setAnalyzing(false);
        }
      }
      if (isStale()) return;

      // Load lyrics for this track (LRC only — no LRC means a text-free canvas)
      const trackLyrics = await lyricsPromise;
      if (isStale()) return;
      setLyrics(trackLyrics);
      setLyricsVisible(trackLyrics.length > 0);

      // Analysis now serves beat sync only. Nothing visual is decided
      // from it here — no genre reactivity match, no preset guess, no
      // backend-suggestion promotion (T-VIZ-69 removed the whole
      // auto-apply chain; looks change only when the user applies one).
      // (The auto-apply chain that used to decide a look here — tuned
      // profile, backend suggestion, generic guess, kinetic fallback,
      // all under a cover fade — is gone. See the look resolution at
      // the top of this callback.)

      // The viz mode is NOT auto-selected on a track change: the mode
      // stays where the user put it (owner ruling, T-VIZ-68). The old Q4
      // auto-select snapped the mode ~400ms after every track pick,
      // stacking a mode crossfade on top of the old preset cover
      // transition — the multi-transition whiplash the owner kept
      // reporting.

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
      setVizParams,
      setBgColor,
      setMeshColor,
      setVisualizationStyle,
      setTrackLookOffer,
      ensureAnalysis,
      ensureAudioContext,
      showToast,
      resolveTrackVisualProfile,
      visualPresets,
      buildTunedPreset,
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
