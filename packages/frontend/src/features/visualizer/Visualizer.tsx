/**
 * Visualizer — main 2D/3D audio-reactive visualizer page.
 *
 * Purpose: the studio's visualizer. Renders an audio-reactive scene (Three.js
 * @react-three/fiber 3D lane plus a Canvas2D 2D lane) driven by the track's
 * analysis (beats, downbeats, energy curve, spectral curves, sections) and LRC
 * lyrics sync. Owns the track picker, playback transport, style presets, EQ
 * bands, and capture/export controls.
 *
 * Module split (AGENTS.md D14): Visualizer.tsx used to be a 2,318-line
 * monolith mixing pure helpers, canvas capture, the Web Audio graph, track
 * selection, preset application, and JSX. Pure helpers now live in sibling
 * modules (canvas2dHelpers, canvas2dModeBudget, audioEQ, trackConceptAnalyzer,
 * useLrcSync, useSpectralTimeline, services/analysisAudioFrame,
 * services/frameAccurateExport). Capture and audio-graph lifecycles live in
 * hooks that own their own teardown. New visualizer work should go in the
 * matching module rather than growing this file.
 *
 * Audio-context rule (D4/D14): only one AudioContext may exist per visualizer
 * page. useAudioGraph.ensureAudioContext is the single creation site within
 * the visualizer. BeatTimeline and the StemMixer fallback still construct
 * their own outside the visualizer — app-wide consolidation is open (D14).
 *
 * Audio-library rule (D16): the track list comes from useAudioLibrary() only.
 * Do NOT call listAudioFiles() from this component.
 *
 * Backend endpoints used: ensureAnalysis, getStemsAnalysis (services/api).
 * Analysis results carry ANALYSIS_SCHEMA_VERSION (currently 2 in
 * backend app/api/audio_analysis.py); treat results below the current schema
 * as stale.
 */
import { useRef, useEffect, useCallback, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  setPendingTrack as handoffPendingTrack,
  setPendingRemixOpen,
} from "../../utils/pendingTrack";
import { AlertCircle, Music } from "lucide-react";
import { ensureAnalysis, getAnalysis, getStemsAnalysis } from "../../services/api";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import type { AudioData } from "./types";
import { useUIStore } from "../../state/uiStore";
import type { Canvas2DFrameAccurateApi } from "./Canvas2DVisualizer";
import { useLrcSync, computeSectionBounds } from "./useLrcSync";
import type { LrcSyncData } from "./useLrcSync";
import type { ShaderFrameAccurateApi } from "./ShaderVisualizer";
import { ACESFilmicToneMapping, type WebGLRenderer } from "three";
import { useWebGPUDector } from "./webgpu/WebGPURendererDetector";
import type { StemName } from "./components/StemMixer";
import { VizFooter } from "./components/VizFooter";
import { VizTopbar } from "./components/VizTopbar";
import { VizToolbar } from "./components/VizToolbar";
import { useVisualizerTrackEffects } from "./useVisualizerTrackEffects";
import { VizAudioBar } from "./components/VizAudioBar";
import { matchReactivityGenrePreset } from "./reactivityGenrePresets";
import { VizInspectorPanels } from "./components/VizInspectorPanels";
import { VisualizerStage } from "./components/VisualizerStage";
import { VizTestPanel } from "./components/VizTestPanel";
import { VizExportModal } from "./components/VizExportModal";
import { AnimationDemo } from "./components/AnimationDemo";
import { TheatreStudioPanel } from "./components/TheatreStudioPanel";
import { showToast } from "../../utils/toast";
import { visualPresets, selectVisualPreset } from "./visualPresets";
import { resolveTrackVisualProfile, buildTunedPreset } from "./trackVisualProfiles";
import { selectPresetForTrack } from "./components/KineticPresets";
import { buildStoryboard, getStoryState } from "./storyboard";
import { useMCPContextSync } from "./useMCPContextSync";
import { useVisualizerRecording } from "./useVisualizerRecording";
import { useAudioGraph } from "./useAudioGraph";
import { useVisualizerState } from "./useVisualizerState";
import { useTrackSelection } from "./useTrackSelection";
import { useVisualizerPlayback } from "./useVisualizerPlayback";
import { useVisualPresets } from "./useVisualPresets";
import { useVisualizerLifecycle } from "./useVisualizerLifecycle";
import { useVisualizerPanels } from "./useVisualizerPanels";
import {
  audioRefForFile,
  cleanTrackName,
  encodeAudioRef,
  visualizationStyleToPresetId,
  toAnalysisData,
  type LibraryFile,
  selectVizMode,
} from "./visualizerHelpers";

// Mirrors ANALYSIS_SCHEMA_VERSION in backend app/api/audio_analysis.py —
// cached analyses below this schema are treated as stale (header note).
const ANALYSIS_SCHEMA_VERSION = 3;

export function Visualizer() {
  const {
    // Colors
    bgColor,
    setBgColor,
    meshColor,
    setMeshColor,
    // Demo
    demoEnabled,
    setDemoEnabled,
    // Audio
    audioUrl,
    setAudioUrl,
    currentFilename,
    setCurrentFilename,
    isPlaying,
    setIsPlaying,
    isPaused,
    setIsPaused,
    error,
    setError,
    // Live audio
    liveAudioData,
    setLiveAudioData,
    // Render
    adaptiveDpr,
    setAdaptiveDpr,
    renderStats,
    setRenderStats,
    aiEnhancing,
    setAiEnhancing,
    // UI overlays
    openOverlay,
    setOpenOverlay,
    // Presets
    activeVisualPresetId,
    setActiveVisualPresetId,
    activeShaderPreset,
    setActiveShaderPreset,
    // Reactivity
    reactivityGain,
    setReactivityGain,
    frequencyFocus,
    setFrequencyFocus,
    reactivityTriad,
    setReactivityTriad,
    activeGenrePresetId,
    setActiveGenrePresetId,
    // Mixer
    stemsMixerState,
    setStemsMixerState,
    proMixerMeters,
    useProMixer,
    setUseProMixer,
    // Playback
    elapsed,
    setElapsed,
    audioDuration,
    setAudioDuration,
    // Viz mode
    vizMode,
    setVizMode,
    vizComplexity,
    setVizComplexity,
    canvas2DMode,
    setCanvas2DMode,
    sceneFrozen,
    setSceneFrozen,
    prefersReducedMotion,
    setPrefersReducedMotion,
    // Timing refs
    lastBeatIdxRef,
    lastBeatAtRef,
    lastAudioDataAtRef,
    last3DUiUpdateRef,
    // Test harness
    testStateRef,
    prevTestState,
    // Visibility
    visualsVisible,
    setVisualsVisible,
    lyricsVisible,
    setLyricsVisible,
    characterVisible,
    setCharacterVisible,
    // Dev panels/modals
    showTestPanel,
    setShowTestPanel,
    showAnimDemo,
    setShowAnimDemo,
    showTheatreStudio,
    setShowTheatreStudio,
    showExportModal,
    setShowExportModal,
    showAudioBrowser,
    setShowAudioBrowser,
    // Pending track / loop
    pendingTrack,
    setPendingTrack,
    loopAnchor,
    setLoopAnchor,
    loopRegion,
    setLoopRegion,
    // Kinetic / style / scale / preset
    kineticPreset,
    setKineticPreset,
    visualizationStyle,
    setVisualizationStyle,
    perceptualScale,
    setPerceptualScale,
    loadedPreset,
    setLoadedPreset,
    // Library / analysis / stem data (moved out of local state)
    csvContent,
    setCsvContent,
    vizParams,
    setVizParams,
    trackMetadata,
    setTrackMetadata,
    analysisData,
    setAnalysisData,
    stemsData,
    setStemsData,
    analyzing,
    setAnalyzing,
    // Canvas / renderer state
    rendererReady,
    setRendererReady,
    rendererBackend,
    setRendererBackend,
    // Lyrics + mode crossfade
    lyrics,
    setLyrics,
    modeFade,
    setModeFade,
  } = useVisualizerState();
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);
  // Schema provenance for the topbar staleness badge. toAnalysisData drops
  // schema_version/computed_on, so they are tracked alongside analysisData.
  const [analysisMeta, setAnalysisMeta] = useState<
    Record<string, { schemaVersion?: number; computedOn?: string | null } | undefined>
  >({});
  const demoBpm = 120;
  // Shared media-library source. `LibraryFile` consumers still work because the
  // store entries are a superset (they add `displayName`, `optionLabel`, `ref`).
  const {
    entries: sharedLibraryEntries,
    isLoading: libraryLoading,
    error: libraryError,
    refresh: refreshLibrary,
  } = useAudioLibrary();
  const libraryFiles = useMemo<LibraryFile[]>(
    () => sharedLibraryEntries.map((f) => ({ ...f })),
    [sharedLibraryEntries],
  );
  const liveAudioDataRef = useRef<AudioData>({
    bass: 0,
    mid: 0,
    treble: 0,
    overall: 0,
    beat: false,
    peak: 0,
    energy: 0,
    drumType: null,
    nextBeatIn: 0,
  });
  // A-B loop region on the timeline. `loopAnchor` holds the pending
  // start while the user walks to the end point: one button cycles
  // set-A → set-B → clear (see handleLoopToggle).
  const loopRegionRef = useRef<{ start: number; end: number } | null>(null);
  // The playback rAF loop reads the region through this ref (stable identity);
  // without the sync the A-B loop painted its UI but never wrapped.
  useEffect(() => {
    loopRegionRef.current = loopRegion;
  }, [loopRegion]);

  const prevModeRef = useRef(vizMode);
  // Panel chrome: stage auto-hide, inspector drawer, overlay state
  // (useVisualizerPanels — T-VIZ-60 slice 1).
  const {
    chromePinned,
    setChromePinned,
    chromeVisible,
    revealStageChrome,
    inspectorOpen,
    setInspectorOpen,
    inspectorTab,
    setInspectorTab,
    postfxEnabled,
    setPostfxEnabled,
    toggleOverlay,
    showShortcuts,
    showMoreMenu,
  } = useVisualizerPanels({ isPlaying, openOverlay, setOpenOverlay });

  const navigate = useNavigate();
  // Mashup building lives on /create/remix — the visualizer only previews.
  // The pending-track + pending-open handoffs carry this track over so the
  // studio opens on the same song with the panel expanded (same mechanism
  // Media Library's LineagePanel uses in reverse).
  const openRemixStudio = useCallback(() => {
    if (currentFilename) handoffPendingTrack(currentFilename);
    setPendingRemixOpen();
    void navigate("/create/remix");
  }, [currentFilename, navigate]);
  // One definition of the mode list, in visualizerHelpers.ts. This used to be an
  // inline 12-member union that had already drifted from the picker's list (it
  // was missing `aurora`), which is how an implemented, budgeted mode ended up
  // unreachable from the UI.
  // Single source of truth for which visual preset is currently active (fixes
  // Plan 2.3 — genre reactivity presets. The active chip highlight;
  // the guard ref mirrors the visual-preset lock: a preset the user
  // picks by hand while a track is loading wins over auto-apply.
  const userPickedGenrePresetRef = useRef(false);
  // Q4 — guard ref so a manual viz-mode pick mid-load is never clobbered by
  // auto-apply on the next track. Mirrors userPickedGenrePresetRef.
  const userPickedVizModeRef = useRef(false);
  // Monotonic lock so a manual preset click that happens while
  // handleSelectLibraryTrack is still awaiting ensureAnalysis() is not
  // clobbered by the pending auto-apply.
  const visualPresetLockRef = useRef(0);

  const { focusMode, toggleFocusMode, autoPlay, toggleAutoPlay } = useUIStore();

  // WebGPU detection — prefer WebGPURenderer when available (r185 TSL-native path)
  const gpuResult = useWebGPUDector();

  const currentAnalysisData = currentFilename ? (analysisData[currentFilename] ?? null) : null;
  const currentAnalysisDataRef = useRef(currentAnalysisData);
  currentAnalysisDataRef.current = currentAnalysisData;
  const currentStemsData = currentFilename ? (stemsData[currentFilename] ?? null) : null;
  const currentStemsDataRef = useRef(currentStemsData);
  currentStemsDataRef.current = currentStemsData;
  // Toggle between simple stem mixer and professional mixer
  // Build stems URL record for the professional mixer from current stems data
  const proMixerStems = useMemo(() => {
    if (!currentStemsData || !currentFilename) return null;
    const stems: Record<StemName, string> = {
      vocals: currentStemsData.vocals?.url ?? "",
      drums: currentStemsData.drums?.url ?? "",
      bass: currentStemsData.bass?.url ?? "",
      other: currentStemsData.other?.url ?? "",
    };
    return Object.values(stems).some((v) => v) ? stems : null;
  }, [currentStemsData, currentFilename]);

  const audioElapsedRef = useRef(0);
  const audioElRef = useRef<HTMLAudioElement | null>(null);

  // Shared Web Audio graph (context + EQ + analyser + gain). Owns setup/reset/teardown.
  const {
    audioCtxRef,
    analyserRef,
    transientRef,
    mainGainRef,
    eqRef,
    ensureAudioContext,
    setupAudio,
    sampleAudio,
    resetGraph,
    resetClock,
    audioClockRef,
    latencyRef,
  } = useAudioGraph(audioElRef);

  // Plan 2.4 — retry audio context initialization when the user clicks "Retry"
  // in the Audio Latency card (shown when the context is not initialized).
  useEffect(() => {
    const onRetry = () => {
      void ensureAudioContext();
    };
    window.addEventListener("viz-audio-ctx-retry", onRetry);
    return () => window.removeEventListener("viz-audio-ctx-retry", onRetry);
  }, [ensureAudioContext]);

  // Latest vizParams for callbacks that must not re-subscribe on every slider tick.
  const vizParamsRef = useRef(vizParams);
  vizParamsRef.current = vizParams;

  // LRC sync for precise phrase-synchronized visuals — now reactive via elapsed state
  const lrcSync = useLrcSync(lyrics, elapsed);
  // Storyboard: LRC sections + analysis energy → narrative beats (acts).
  // Rebuilds per track/lyrics/analysis; state lookup below runs at lyric-DOM rate.
  const storyboard = useMemo(
    () =>
      buildStoryboard(
        cleanTrackName(currentFilename ?? "") || "untitled",
        lyrics,
        currentAnalysisData,
      ),
    [currentFilename, lyrics, currentAnalysisData],
  );
  const storyState = useMemo(() => getStoryState(storyboard, elapsed), [storyboard, elapsed]);
  // Per-frame LRC state for rAF/useFrame consumers (see useLrcSync note): written by
  // the elapsed loop at full frame rate. The React-state `lrcSync` above remains for
  // DOM and slow consumers; frame-critical visuals read this ref (never stale).
  const lrcSyncLiveRef = useRef<LrcSyncData | null>(null);
  const sectionBounds = useMemo(() => computeSectionBounds(lyrics), [lyrics]);
  // Mirrors for the elapsed rAF loop (its deps can't include per-track lyrics data
  // without re-subscribing mid-playback and capturing stale closures).
  const liveTimingRefs = useRef({ lyrics, sectionBounds });
  liveTimingRefs.current = { lyrics, sectionBounds };
  // Sync key visualizer state to shared MCP context for prompt/context-aware tools.
  useMCPContextSync({
    visualization: { style: visualizationStyle, mode: vizMode, preset: loadedPreset?.name },
    audio: {
      filename: currentFilename ?? undefined,
      bpm: currentAnalysisData?.tempo_bpm,
      energy: currentAnalysisData?.energy_curve.length
        ? currentAnalysisData.energy_curve.reduce((a, b) => a + b, 0) /
          currentAnalysisData.energy_curve.length
        : undefined,
      beat: false,
    },
  });
  // Handle Canvas onCreated. R3F types `gl` as WebGLRenderer; the opt-in
  // factory can hand us a WebGPURenderer, which shares the tone-mapping
  // members but adds `isWebGPURenderer` — probe via a narrow intersection.
  const handleCanvasCreated = useCallback(
    ({ gl }: { gl: WebGLRenderer & { isWebGPURenderer?: boolean } }) => {
      gl.toneMappingExposure = 0.8;
      if (gl.isWebGPURenderer) {
        // WebGPU renderer (Three.js r185) handles tone mapping via TSL node materials;
        // ACESFilmicToneMapping is supported on both backends.
        try {
          gl.toneMapping = ACESFilmicToneMapping;
        } catch {
          /* WebGPU tone mapping handled by TSL pipeline */
        }
        setRendererBackend("WebGPU");
      } else {
        gl.toneMapping = ACESFilmicToneMapping;
        setRendererBackend("WebGL2");
      }
      setRendererReady(true);
    },
    [],
  );
  // Interpolated, latency-compensated audio clock lives in useAudioGraph.
  const containerRef = useRef<HTMLDivElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  // Canvas capture (MP4 via WebCodecs, else WebM). Owns its recorder + timer teardown.
  // Plan 2.9 — each render path publishes its deterministic render API here
  // for frame-accurate export: shader mode and 2D mode each have a ref, and
  // the exporter is given the one the current mode publishes (3D mode has its
  // own studio-lane exporter in StudioHeader).
  const shaderFrameAccurateApiRef = useRef<ShaderFrameAccurateApi | null>(null);
  const canvas2dFrameAccurateApiRef = useRef<Canvas2DFrameAccurateApi | null>(null);
  const {
    isRecording,
    recordingTime,
    recordedBlob,
    startRecording,
    stopRecording,
    downloadRecording,
    isExporting,
    exportProgress,
    startFrameAccurateExport,
  } = useVisualizerRecording(containerRef, setError, () =>
    vizMode === "2d" ? canvas2dFrameAccurateApiRef.current : shaderFrameAccurateApiRef.current,
  );
  // Track selection: file picker, library dropdown and pending-track handoff.
  // Owned by useTrackSelection (T-VIZ-10); the component only wires JSX to it.
  const { handleFile, handleSelectLibraryTrack, deriveTrackMeta, resetAudioDerivedState } =
    useTrackSelection({
      state: {
        analysisData,
        trackMetadata,
        vizMode,
        pendingTrack,
        libraryFiles,
      },
      setters: {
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
      },
      refs: {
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
      },
      api: {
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
      },
    });
  // Playback clock, seek and blob-URL lifecycle (T-VIZ-11).
  const { togglePlayPause, cycleVizMode, handlePlayheadClick } = useVisualizerPlayback({
    state: { isPlaying, audioUrl },
    setters: { setElapsed, setVizMode },
    refs: {
      audioElRef,
      objectUrlRef,
      audioElapsedRef,
      lrcSyncLiveRef,
      liveTimingRefs,
      loopRegionRef,
      userPickedVizModeRef,
    },
    api: { audioClockRef, latencyRef },
  });
  // Preset application and AI enrichment (T-VIZ-12).
  const {
    handleGenrePresetSelect,
    handleVisualPresetSelect,
    handlePresetLoaded,
    handleClearPreset,
    handleEnhanceWithAI,
  } = useVisualPresets({
    state: {
      currentFilename,
      currentAnalysisData,
      csvContent,
      vizMode,
      aiEnhancing,
    },
    setters: {
      setActiveGenrePresetId,
      setReactivityTriad,
      setFrequencyFocus,
      setReactivityGain,
      setActiveVisualPresetId,
      setVizMode,
      setVizParams,
      setBgColor,
      setMeshColor,
      setVisualizationStyle,
      setKineticPreset,
      setLoadedPreset,
      setAiEnhancing,
      setError,
    },
    refs: {
      userPickedGenrePresetRef,
      visualPresetLockRef,
      vizParamsRef,
    },
  });

  const handleAnalyzeTrack = useCallback(
    async (filename: string) => {
      if (!filename || analyzing) return;
      setAnalyzing(true);
      try {
        const result = await ensureAnalysis(filename);
        const analysis = toAnalysisData(result.analysis);
        if (!analysis) {
          setAnalyzeError("Analysis returned an unusable payload — try again");
          return;
        }
        setAnalysisData((prev) => ({ ...prev, [filename]: analysis }));
        setTrackMetadata((prev) => ({
          ...prev,
          [filename]: {
            bpm: Math.round(analysis.tempo_bpm),
            duration: Math.round(analysis.duration_seconds),
          },
        }));
        setAnalysisMeta((prev) => ({
          ...prev,
          [filename]: {
            schemaVersion: result.analysis.schema_version,
            computedOn:
              result.analysis.computed_on ?? result.analysis.metadata?.computed_on ?? null,
          },
        }));
      } catch (e) {
        const msg = e instanceof Error ? e.message : "Analysis failed";
        setAnalyzeError(msg);
      } finally {
        setAnalyzing(false);
      }
    },
    [analyzing],
  );

  // Lifecycle: global input, loop, capture, crossfade, reduced motion,
  // outside-click dismisser and the __VIZ_TEST__ harness (T-VIZ-13).
  const { handleLoopToggle, captureFrame } = useVisualizerLifecycle({
    state: {
      vizMode,
      loopRegion,
      loopAnchor,
      prefersReducedMotion,
      openOverlay,
      showTestPanel,
      currentFilename,
      isPlaying,
      liveAudioData,
      visualizationStyle,
      kineticPreset,
      storyboard,
      loadedPreset,
      visualsVisible,
      lyricsVisible,
      characterVisible,
      canvas2DMode,
      activeVisualPresetId,
      activeShaderPreset,
    },
    setters: {
      setLoopRegion,
      setLoopAnchor,
      setPrefersReducedMotion,
      setShowTestPanel,
      setVizMode,
      setCanvas2DMode,
      setOpenOverlay,
      setVisualsVisible,
      setLyricsVisible,
      setCharacterVisible,
      setModeFade,
      setVisualizationStyle,
      setActiveShaderPreset,
    },
    refs: {
      audioElRef,
      audioElapsedRef,
      prevModeRef,
      testStateRef,
      prevTestState,
    },
    api: {
      togglePlayPause,
      cycleVizMode,
      toggleFocusMode,
      toggleOverlay,
      handleAnalyzeTrack,
      handleSelectLibraryTrack,
    },
  });
  // Latest perceptual scale for the shader/2D rAF loop (which only re-subscribes
  // on mode/playback changes, not on scale changes).
  const perceptualScaleRef = useRef(perceptualScale);
  perceptualScaleRef.current = perceptualScale;
  // Load CSV and library
  useEffect(() => {
    fetch("/track-prompts-lyrics.csv")
      .then(async (r) => r.text())
      .then(setCsvContent)
      .catch(() => {
        void 0;
      });
  }, []);

  // Track selection loads analysis through useTrackSelection, which does not
  // record schema metadata — backfill it once per track from the cached
  // analysis endpoint so the staleness badge covers that path too.
  useEffect(() => {
    if (!currentFilename || !currentAnalysisData) return;
    if (analysisMeta[currentFilename]) return;
    let cancelled = false;
    void getAnalysis(currentFilename)
      .then((a) => {
        if (cancelled) return;
        setAnalysisMeta((prev) =>
          prev[currentFilename]
            ? prev
            : {
                ...prev,
                [currentFilename]: {
                  schemaVersion: a.schema_version,
                  computedOn: a.computed_on ?? a.metadata?.computed_on ?? null,
                },
              },
        );
      })
      .catch(() => {
        /* no cached analysis payload — the badge simply stays hidden */
      });
    return () => {
      cancelled = true;
    };
  }, [currentFilename, currentAnalysisData, analysisMeta]);

  // Track/audio side-effects: lazy stems fetch, auto-play on select, and
  // playback resume across a track switch (extracted — T-VIZ-33).
  useVisualizerTrackEffects({
    state: {
      currentFilename,
      vizMode,
      inspectorOpen,
      inspectorTab,
      audioUrl,
      autoPlay,
      isPlaying,
    },
    refs: { audioElRef },
    setters: { setStemsData },
    api: { getStemsAnalysis },
  });

  // (was: always-on loop re-rendering ~12fps when idle).

  // A-B loop and lifecycle handlers now live in useVisualizerLifecycle (T-VIZ-13).

  // Media Library handoff: auto-select a pending track exactly once. The handoff
  // may carry a bare filename while the library entry lives in a subfolder, so
  // resolve against the loaded library (by ref or bare name) before selecting.

  const currentAnalysisMeta = currentFilename ? analysisMeta[currentFilename] : undefined;
  const analysisStatus =
    currentAnalysisData && currentAnalysisMeta?.schemaVersion != null
      ? {
          stale: currentAnalysisMeta.schemaVersion < ANALYSIS_SCHEMA_VERSION,
          schemaVersion: currentAnalysisMeta.schemaVersion,
          targetVersion: ANALYSIS_SCHEMA_VERSION,
          computedOn: currentAnalysisMeta.computedOn ?? null,
        }
      : null;

  return (
    <div
      className={`viz-page ${focusMode ? "viz-focus-mode" : ""} ${chromeVisible ? "" : "viz-chrome-hidden"}`}
      data-viz-overlay={openOverlay ?? ""}
    >
      {/* Animated mesh gradient background — responds to audio energy */}
      <div className={`viz-mesh-bg ${isPlaying ? "viz-mesh-active" : ""}`} />
      {/* Audio-reactive pulse rings behind stage */}
      <div className={`viz-bg-reactive ${isPlaying ? "viz-bg-active" : ""}`}>
        <div className="viz-bg-ring" />
        <div className="viz-bg-ring" />
      </div>
      {/* Plan 1.3 — dims the stage while a floating overlay is open; the
          document outside-click listener above closes the overlay on tap. */}
      {openOverlay !== null && <div className="viz-overlay-scrim" aria-hidden="true" />}
      {!libraryLoading && libraryFiles.length === 0 && (
        <div className="viz-empty-hero">
          <div className="viz-empty-card">
            <div className="viz-empty-icon">
              <Music size={32} />
            </div>
            <h3 className="viz-empty-card-title">No audio tracks yet</h3>
            <p className="viz-empty-sub">
              Add audio files to your media library to use the visualizer. Drag and drop
              audio files anywhere in the Studio, or browse the Media Library.
            </p>
            <div className="viz-empty-actions">
              <button
                onClick={() => setShowAudioBrowser(true)}
                className="viz-empty-cta"
              >
                Browse Library
              </button>
              <button
                onClick={() => void navigate("/create/music-video")}
                className="viz-empty-link"
              >
                Create Music Video
              </button>
            </div>
            <p className="viz-empty-tip">
              Tip: you can also drop audio files directly onto the visualizer canvas.
            </p>
          </div>
        </div>
      )}
      <VizTestPanel
        showTestPanel={showTestPanel}
        currentFilename={currentFilename}
        libraryFiles={libraryFiles}
        trackMetadata={trackMetadata}
        analysisData={analysisData}
        vizMode={vizMode}
        setVizMode={setVizMode}
        userPickedVizModeRef={userPickedVizModeRef}
        canvas2DMode={canvas2DMode}
        setCanvas2DMode={setCanvas2DMode}
        setShowTestPanel={setShowTestPanel}
        isPlaying={isPlaying}
        liveAudioData={liveAudioData}
        visualizationStyle={visualizationStyle}
        kineticPreset={kineticPreset}
        loadedPreset={loadedPreset}
        handleSelectLibraryTrack={handleSelectLibraryTrack}
      />
      <header className={`viz-topbar${openOverlay !== null ? " viz-topbar--overlay" : ""}`}>
        <VizTopbar
          openOverlay={openOverlay !== null}
          currentFilename={currentFilename}
          libraryFiles={libraryFiles}
          onSelectTrack={(fileRef) => void handleSelectLibraryTrack(fileRef)}
          autoPlay={autoPlay}
          onToggleAutoPlay={toggleAutoPlay}
          analyzing={analyzing}
          onAnalyzeTrack={(filename) => void handleAnalyzeTrack(filename)}
          currentAnalysisData={currentAnalysisData}
          trackMetadata={trackMetadata}
          analysisData={analysisData}
          activeVisualPresetId={activeVisualPresetId}
          visualPresets={visualPresets}
          onEnhanceWithAI={() => void handleEnhanceWithAI()}
          aiEnhancing={aiEnhancing}
          loadedPreset={loadedPreset}
          libraryLoading={libraryLoading}
          libraryError={libraryError}
          onBrowseLibrary={() => setShowAudioBrowser(true)}
          analysisStatus={analysisStatus}
          onReanalyzeAnalysis={() => {
            if (currentFilename) void handleAnalyzeTrack(currentFilename);
          }}
          onToggleShortcuts={() => toggleOverlay("shortcuts")}
          shortcutsOpen={showShortcuts}
        />
        {analyzeError && (
          <div className="viz-error-bar" role="alert">
            <AlertCircle size={14} className="mr-2" />
            <span className="flex-1">{analyzeError}</span>
            <button
              onClick={() => {
                setAnalyzeError(null);
                if (currentFilename) {
                  void handleAnalyzeTrack(currentFilename);
                }
              }}
              className="text-[11px] px-2 py-1 rounded bg-white/10 hover:bg-white/20 text-white transition-colors"
            >
              Retry Analysis
            </button>
          </div>
        )}
        <VizToolbar
          vizMode={vizMode}
          onSelectMode={(m) => {
            userPickedVizModeRef.current = true;
            setVizMode(m);
          }}
          vizComplexity={vizComplexity}
          setVizComplexity={setVizComplexity}
          visualsVisible={visualsVisible}
          onToggleVisuals={() => setVisualsVisible((v) => !v)}
          lyricsVisible={lyricsVisible}
          onToggleLyrics={() => setLyricsVisible((v) => !v)}
          lyricsLength={lyrics.length}
          characterVisible={characterVisible}
          onToggleCharacter={() => setCharacterVisible((v) => !v)}
          onCaptureFrame={captureFrame}
          focusMode={focusMode}
          onToggleFocus={toggleFocusMode}
          inspectorOpen={inspectorOpen}
          onToggleInspector={() => setInspectorOpen((v) => !v)}
          chromePinned={chromePinned}
          onToggleChromePin={() => setChromePinned((v) => !v)}
          onOpenRemixStudio={openRemixStudio}
          showShortcuts={showShortcuts}
          onToggleShortcuts={() => toggleOverlay("shortcuts")}
          showMoreMenu={showMoreMenu}
          onToggleMore={() => toggleOverlay("more")}
          canvas2DMode={canvas2DMode}
          onSelect2DMode={(m) => setCanvas2DMode(m)}
          isRecording={isRecording}
          recordingTime={recordingTime}
          onStartRecording={() => void startRecording()}
          onStopRecording={() => void stopRecording()}
          onExportFrameAccurate={(seconds) => void startFrameAccurateExport(seconds)}
          isExporting={isExporting}
          exportProgress={exportProgress}
          recordedBlob={recordedBlob}
          onDownloadRecording={downloadRecording}
          onToggleExportModal={() => setShowExportModal(!showExportModal)}
          onToggleLoop={handleLoopToggle}
          loopRegion={loopRegion}
          loopAnchor={loopAnchor}
          sceneFrozen={sceneFrozen}
          onToggleSceneFrozen={() => setSceneFrozen(!sceneFrozen)}
          onToggleFocusFromMenu={toggleFocusMode}
          onToggleSettings={() => {
            setInspectorTab("scene");
            setInspectorOpen(true);
            setOpenOverlay(null);
          }}
          showSettings={inspectorOpen && inspectorTab === "scene"}
          onToggleAnimDemo={() => setShowAnimDemo(!showAnimDemo)}
          showAnimDemo={showAnimDemo}
          onToggleTheatre={() => setShowTheatreStudio(!showTheatreStudio)}
          showTheatreStudio={showTheatreStudio}
          onToggleAIPanel={() => {
            setInspectorTab("ai");
            setInspectorOpen(true);
          }}
          showAIPanel={inspectorOpen && inspectorTab === "ai"}
          onCloseOverlay={() => setOpenOverlay(null)}
          prefersReducedMotion={prefersReducedMotion}
          onToggleReducedMotion={() => setPrefersReducedMotion((p) => !p)}
        />
      </header>

      <AnimationDemo visible={showAnimDemo} onClose={() => setShowAnimDemo(false)} />
      <TheatreStudioPanel
        visible={showTheatreStudio}
        onClose={() => setShowTheatreStudio(false)}
        activePresetId={kineticPreset}
        onPresetChange={setKineticPreset}
      />

      {showExportModal && (
        <VizExportModal
          onClose={() => setShowExportModal(false)}
          onStartRecording={() => {
            setShowExportModal(false);
            if (!isRecording) void startRecording();
          }}
        />
      )}

      <div className="viz-content">
        {/* Mode crossfade overlay */}
        <div className="viz-mode-fade" style={{ opacity: modeFade }} />
        {/* Stage subtree — canvas wrap, mode lanes, chrome overlays
            (VisualizerStage — T-VIZ-60 slice 3). */}
        <VisualizerStage
          containerRef={containerRef}
          revealStageChrome={revealStageChrome}
          audioUrl={audioUrl}
          currentFilename={currentFilename}
          libraryFiles={libraryFiles}
          libraryLoading={libraryLoading}
          libraryError={libraryError}
          refreshLibrary={refreshLibrary}
          showAudioBrowser={showAudioBrowser}
          setShowAudioBrowser={setShowAudioBrowser}
          handleSelectLibraryTrack={handleSelectLibraryTrack}
          handleFile={handleFile}
          elapsed={elapsed}
          audioDuration={audioDuration}
          loopRegion={loopRegion}
          loopAnchor={loopAnchor}
          handlePlayheadClick={handlePlayheadClick}
          isPlaying={isPlaying}
          isPaused={isPaused}
          adaptiveDpr={adaptiveDpr}
          setAdaptiveDpr={setAdaptiveDpr}
          handleCanvasCreated={handleCanvasCreated}
          setPostfxEnabled={setPostfxEnabled}
          setRenderStats={setRenderStats}
          lastAudioDataAtRef={lastAudioDataAtRef}
          visualsVisible={visualsVisible}
          vizMode={vizMode}
          bgColor={bgColor}
          meshColor={meshColor}
          demoEnabled={demoEnabled}
          demoBpm={demoBpm}
          analyserRef={analyserRef}
          transientRef={transientRef}
          sampleAudio={sampleAudio}
          audioCtxRef={audioCtxRef}
          liveAudioDataRef={liveAudioDataRef}
          lastBeatAtRef={lastBeatAtRef}
          last3DUiUpdateRef={last3DUiUpdateRef}
          setLiveAudioData={setLiveAudioData}
          visualizationStyle={visualizationStyle}
          vizParams={vizParams}
          currentAnalysisData={currentAnalysisData}
          audioElapsedRef={audioElapsedRef}
          sceneFrozen={sceneFrozen}
          lyrics={lyrics}
          lrcSync={lrcSync}
          storyboard={storyboard}
          storyState={storyState}
          prefersReducedMotion={prefersReducedMotion}
          postfxEnabled={postfxEnabled}
          perceptualScale={perceptualScale}
          characterVisible={characterVisible}
          lyricsVisible={lyricsVisible}
          kineticPreset={kineticPreset}
          liveAudioData={liveAudioData}
          lrcSyncLiveRef={lrcSyncLiveRef}
          liveTimingRefs={liveTimingRefs}
          currentStemsData={currentStemsData}
          stemsMixerState={stemsMixerState}
          proMixerMeters={proMixerMeters}
          reactivityTriad={reactivityTriad}
          reactivityGain={reactivityGain}
          frequencyFocus={frequencyFocus}
          openOverlay={openOverlay}
          setOpenOverlay={setOpenOverlay}
          activeShaderPreset={activeShaderPreset}
          setActiveShaderPreset={setActiveShaderPreset}
          shaderFrameAccurateApiRef={shaderFrameAccurateApiRef}
          canvas2DMode={canvas2DMode}
          setCanvas2DMode={setCanvas2DMode}
          canvas2dFrameAccurateApiRef={canvas2dFrameAccurateApiRef}
          rendererReady={rendererReady}
          rendererBackend={rendererBackend}
          renderStats={renderStats}
          gpuResult={gpuResult}
          loadedPreset={loadedPreset}
          handleClearPreset={handleClearPreset}
          activeVisualPresetId={activeVisualPresetId}
          handleVisualPresetSelect={handleVisualPresetSelect}
          setVizMode={setVizMode}
        />
        {/* Tabbed inspector — one docked drawer hosts scene settings,
            reactivity tuning, stem mixer, master EQ, remix and the AI
            preset tools (VizInspectorPanels — T-VIZ-60 slice 2). */}
        <VizInspectorPanels
          open={inspectorOpen}
          tab={inspectorTab}
          onTabChange={setInspectorTab}
          currentFilename={currentFilename}
          currentAnalysisData={currentAnalysisData}
          deriveTrackMeta={deriveTrackMeta}
          visualizationStyle={visualizationStyle}
          setVisualizationStyle={setVisualizationStyle}
          vizParams={vizParams}
          setVizParams={setVizParams}
          bgColor={bgColor}
          setBgColor={setBgColor}
          meshColor={meshColor}
          setMeshColor={setMeshColor}
          demoEnabled={demoEnabled}
          setDemoEnabled={setDemoEnabled}
          kineticPreset={kineticPreset}
          setKineticPreset={setKineticPreset}
          vizMode={vizMode}
          setVizMode={setVizMode}
          vizComplexity={vizComplexity}
          setVizComplexity={setVizComplexity}
          activeVisualPresetId={activeVisualPresetId}
          handleVisualPresetSelect={handleVisualPresetSelect}
          perceptualScale={perceptualScale}
          setPerceptualScale={setPerceptualScale}
          audioCtxRef={audioCtxRef}
          liveAudioData={liveAudioData}
          isPlaying={isPlaying}
          reactivityGain={reactivityGain}
          setReactivityGain={setReactivityGain}
          frequencyFocus={frequencyFocus}
          setFrequencyFocus={setFrequencyFocus}
          reactivityTriad={reactivityTriad}
          setReactivityTriad={setReactivityTriad}
          activeGenrePresetId={activeGenrePresetId}
          setActiveGenrePresetId={setActiveGenrePresetId}
          handleGenrePresetSelect={handleGenrePresetSelect}
          useProMixer={useProMixer}
          setUseProMixer={setUseProMixer}
          proMixerStems={proMixerStems}
          setStemsMixerState={setStemsMixerState}
          audioElRef={audioElRef}
          mainGainRef={mainGainRef}
          eqRef={eqRef}
          openRemixStudio={openRemixStudio}
          loadedPreset={loadedPreset}
          handlePresetLoaded={handlePresetLoaded}
          handleClearPreset={handleClearPreset}
        />
      </div>

      {audioUrl && (
        <VizAudioBar
          audioUrl={audioUrl}
          audioElRef={audioElRef}
          setupAudio={setupAudio}
          setIsPlaying={setIsPlaying}
          setIsPaused={setIsPaused}
          setAudioDuration={setAudioDuration}
          setError={setError}
          resetAudioDerivedState={resetAudioDerivedState}
        />
      )}

      {/* Spectrum meters sit above the transport so play/pause stays the
          bottom-most, thumb-reachable control. */}
      <VizFooter audioData={liveAudioData} />

      {error && (
        <div className="viz-error-bar viz-glass" role="alert">
          <AlertCircle size={14} />
          <span className="flex-1">{error}</span>
          <button
            onClick={() => {
              setError(null);
              // Force the audio element to remount and retry loading.
              setAudioUrl(null);
              setTimeout(() => {
                if (currentFilename) {
                  setAudioUrl(`/api/audio/file/${encodeAudioRef(currentFilename)}`);
                }
              }, 50);
            }}
            className="viz-interactive viz-glass-accent text-xs"
          >
            Retry
          </button>
        </div>
      )}
    </div>
  );
}
