import { Minimize2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useUIStore } from "../../state/uiStore";
import { getApiBase } from "../../services/api";
import type { AudioAnalysisResult } from "../../services/api";
import type { BeatState } from "../../hooks/useBeatTimeline";
import { showToast } from "../../utils/toast";
import { AISceneGenerator } from "./components/AISceneGenerator";
import type {
  AnimObject,
  CameraMode,
  KeyframeTrack,
  ParticleConfig,
  SceneConfig,
} from "./types";
import { DEFAULT_OBJECTS, DEFAULT_PARTICLES, DEFAULT_SCENE } from "./threeStudioConfig";
import { SCENE_TEMPLATES } from "./sceneTemplates";
import { StudioHeader } from "./components/StudioHeader";
import { TrackInfoBar } from "./components/TrackInfoBar";
import { PlaybackControls } from "./components/PlaybackControls";
import { CodePanel } from "./components/CodePanel";
import { StudioHUD } from "./components/StudioHUD";
import { BottomDrawer } from "./components/BottomDrawer";
import { useMeshFactory } from "./hooks/useMeshFactory";
import { useCodeApplier } from "./hooks/useCodeApplier";
import { useThreeScene } from "./hooks/useThreeScene";
import { useObjectManager } from "./hooks/useObjectManager";
import { useTrackManager } from "./hooks/useTrackManager";
import { useSectionDriver } from "./hooks/useTrackMetadata";
import { planExport } from "./services/videoExport";
import { exportFramesDeterministic } from "../visualizer/services/frameAccurateExport";
import { generateImage } from "../../services/api/generation";

export function ThreeJSStudio() {
  const [searchParams] = useSearchParams();
  const storyboardParam = searchParams.get("storyboard");
  const autoGenerateParam = searchParams.get("autogenerate");
  const storyboardSceneParam = searchParams.get("scene");
  const trackParam = searchParams.get("track");

  const { focusMode, toggleFocusMode } = useUIStore();

  // ---- State ----
  const [isPlaying, setIsPlaying] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<"objects" | "inspector" | "scene">("objects");
  const [sceneConfig, setSceneConfig] = useState<SceneConfig>(DEFAULT_SCENE);
  const [particleConfig, setParticleConfig] = useState<ParticleConfig>(DEFAULT_PARTICLES);
  const [objects, setObjects] = useState<AnimObject[]>(DEFAULT_OBJECTS);
  const [selectedObject, setSelectedObject] = useState<string | null>("crown-1");
  const [cameraMode, setCameraMode] = useState<CameraMode>("orbit");
  const [activeTemplateId, setActiveTemplateId] = useState<string | null>(null);
  const [backgroundImageUrl, setBackgroundImageUrl] = useState<string>("");
  const [backgroundImageVisible, setBackgroundImageVisible] = useState(true);
  const [libraryImages, setLibraryImages] = useState<{ url: string; label: string }[]>([]);
  const [generatingTexture, setGeneratingTexture] = useState(false);
  const [textureError, setTextureError] = useState<string | null>(null);
  const lastTextureRequestRef = useRef<{ prompt: string; objectId?: string } | null>(null);
  const [exportSettingsOpen, setExportSettingsOpen] = useState(false);
  const [exportDurationSec, setExportDurationSec] = useState(10);
  const [exportFps, setExportFps] = useState(30);

  const generateTexture = useCallback(
    async (prompt: string, objectId?: string) => {
      setGeneratingTexture(true);
      setTextureError(null);
      lastTextureRequestRef.current = { prompt, objectId };
      try {
        const result = await generateImage(prompt, {
          width: 512,
          height: 512,
          steps: 20,
          cfgScale: 7.0,
          sampler: "DPM++ 2M Karras",
          seed: -1,
        });
        const filename = result.output_path.split(/[/\\]/).pop();
        if (!filename) throw new Error("No output filename");
        const url = `/output/images/${filename}`;
        const label = `Generated: ${prompt.slice(0, 40)}${prompt.length > 40 ? "…" : ""}`;
        setLibraryImages((prev) => [...prev, { url, label }]);
        if (objectId) {
          // Auto-apply to selected object
          setObjects((prev) =>
            prev.map((o) => (o.id === objectId ? { ...o, textureUrl: url } : o)),
          );
        }
        return url;
      } catch (err) {
        const message = err instanceof Error ? err.message : "Texture generation failed";
        console.error("Texture generation failed:", err);
        setTextureError(message);
        showToast(`Texture generation failed: ${message}`, { type: "error", duration: 6000 });
        throw err;
      } finally {
        setGeneratingTexture(false);
      }
    },
    [setLibraryImages, setObjects],
  );
  const [bpm, setBpm] = useState(150);
  const [beatSync, setBeatSync] = useState(false);
  const [fps, setFps] = useState(24);
  // Mirrored from the shared audio library store by useTrackManager; each entry
  // carries a pre-computed `optionLabel` so the header needs no local naming logic.
  const [libraryTracks, setLibraryTracks] = useState<{ filename: string; optionLabel: string }[]>(
    [],
  );
  const [tracksLoading, setTracksLoading] = useState(true);
  const [tracksError, setTracksError] = useState<string | null>(null);
  const [trackMetadata, setTrackMetadata] = useState<
    Record<string, { bpm?: number; duration?: number }>
  >({});
  const [selectedTrack, setSelectedTrack] = useState<string>("");
  const [isAudioPlaying, setIsAudioPlaying] = useState(false);
  const [videoExportBusy, setVideoExportBusy] = useState(false);
  const [videoExportLabel, setVideoExportLabel] = useState("");
  const [beatActive, setBeatActive] = useState(false);
  const [animationTime, setAnimationTime] = useState(0);
  const [animationDuration, _setAnimationDuration] = useState(30);
  const [keyframeTracks, _setKeyframeTracks] = useState<KeyframeTrack[]>([]);
  const [codePanelOpen, setCodePanelOpen] = useState(false);
  const [pastedCode, setPastedCode] = useState("");
  const [codeError, setCodeError] = useState<string | null>(null);
  const [performanceMode, setPerformanceMode] = useState(false);
  const [renderPlaying, setRenderPlaying] = useState(false);

  // ---- Canvas refs ----
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // ---- Mesh factory ----
  // The mixer/anim-data refs are shared, not discarded: the scene loop
  // advances characterMixersRef, the Inspector reads characterAnimDataRef,
  // and disposeEntry clears both when an object is removed or its modelUrl
  // changes. Passing a throwaway map here is what froze GLB animation and
  // leaked every mixer (T-VIZ-23).
  const { createMeshForObject, characterMixersRef, characterAnimDataRef } = useMeshFactory();

  // ---- Code applier ----
  const { handleApplyCode, generatedSceneUpdateRef } = useCodeApplier({
    sceneRef: { current: null },
    setCodeError,
  });

  // ---- Three scene engine ----
  // beatAnalysis is read via ref (set by useTrackManager below) to avoid
  // hook-order conflict with useObjectManager which depends on useTrackManager.
  const beatAnalysisRef = useRef<AudioAnalysisResult | null>(null);
  // F4: the scene engine is built before useTrackManager (hook order),
  // but its beat source is the track manager's `getCurrentBeat`. These
  // late-bound refs let the scene read the real beat timeline — the
  // previous never-ready stub left every beat-driven path (F4's
  // beat-phrased pulse) dormant.
  const sceneGetBeatRef = useRef<((elapsedSec: number) => BeatState) | null>(null);
  const scenePlayheadRef = useRef<(() => number | null) | null>(null);
  // Set from useTrackManager's beat timeline below (hook order).
  const beatTimelineRef = useRef<((elapsedSec: number) => BeatState) | null>(null);
  const BEAT_NOT_READY: BeatState = {
    ready: false,
    isOnBeat: false,
    nextBeatIn: 0,
    timeSinceLastBeat: 0,
    lastBeatIndex: -1,
    beatWindowSec: 0,
    smoothedEnergy: 0,
  };
  // F2: section-aware motion driver. Reads the analysis through the ref
  // above (it lands after the scene engine is built) and is created here
  // so the scene engine can consume it on its first frame.
  const sectionDriver = useSectionDriver(
    () => beatAnalysisRef.current?.sections ?? [],
    () => beatAnalysisRef.current?.beat_times ?? [],
  );
  const activeTemplate = activeTemplateId
    ? SCENE_TEMPLATES.find((t) => t.id === activeTemplateId)
    : undefined;
  const {
    sceneRef: _sceneRef,
    rendererRef,
    cameraRef,
    sceneLoading,
    beatActive: sceneBeatActive,
    renderPlaying: sceneRenderPlaying,
    audioContextRef,
    analyserRef,
    audioSourceRef,
    audioElementRef,
    renderAtTime,
    beginDeterministicRun,
    endDeterministicRun,
  } = useThreeScene({
    canvasRef,
    containerRef,
    objects,
    sceneConfig,
    particleConfig,
    beatSync,
    bpm,
    cameraMode,
    isPlaying,
    isAudioPlaying,
    beatAnalysis: beatAnalysisRef.current,
    activeTemplateId,
    backgroundImageUrl,
    backgroundImageVisible,
    renderPlaying,
    animationDuration,
    keyframeTracks,
    createMeshForObject,
    characterMixersRef,
    characterAnimDataRef,
    generatedSceneUpdateRef,
    onAnimationTimeChange: setAnimationTime,
    onSelectObject: setSelectedObject,
    // F4: real beat timeline, sampled at the audio playhead (beat
    // times are track-relative); falls back to the render clock
    // before any audio element exists, and to not-ready when the
    // track manager has no analysis yet.
    getCurrentBeat: (elapsed: number) => {
      const getBeat = sceneGetBeatRef.current;
      if (!getBeat) return BEAT_NOT_READY;
      const playhead = scenePlayheadRef.current?.();
      const t = playhead ?? elapsed;
      try {
        return getBeat(t);
      } catch {
        return BEAT_NOT_READY;
      }
    },
    // F2: null while the active template opts out — the loop then
    // drives the template's cameraMode/beatPunch directly.
    sectionDriver: activeTemplate?.sectionDriven !== false ? sectionDriver : null,
    // The section playhead is the audio element's currentTime; null
    // (no element yet / not playing) keeps the driver inert.
    getPlayheadSec: () => audioElementRef.current?.currentTime ?? null,
  });

  // F4: bind the scene's late-bound beat source + playhead to the
  // real track timeline. The engine's audioElementRef is the same
  // object the hidden <audio> binds to, so the playhead reads live.
  scenePlayheadRef.current = () =>
    audioElementRef.current ? audioElementRef.current.currentTime : null;
  sceneGetBeatRef.current = beatTimelineRef.current;

  // Sync beatActive from scene engine
  useEffect(() => {
    setBeatActive(sceneBeatActive);
  }, [sceneBeatActive]);

  // Sync renderPlaying from scene engine
  useEffect(() => {
    setRenderPlaying(sceneRenderPlaying);
  }, [sceneRenderPlaying]);

  // ---- Object manager ----
  const {
    addObject,
    removeObject,
    updateObject,
    loadTemplate,
    characterAnimState,
    handleAnimPlayPause,
    handleAnimSeek,
    handleAnimSelect,
    handleViewportReset,
    exportFrame,
  } = useObjectManager({
    objects,
    setObjects,
    selectedObject,
    setSelectedObject,
    characterAnimDataRef,
    cameraRef,
    rendererRef,
    setParticleConfig,
    setCameraMode,
    setActiveTemplateId,
  });

  // User-initiated adds get explicit feedback: without it an object that
  // spawns out of frame reads as a no-op (audit F2).
  const handleAddObject = useCallback(
    (type: AnimObject["type"], overrides?: Omit<Partial<AnimObject>, "id" | "type">) => {
      addObject(type, overrides);
      const label = type.charAt(0).toUpperCase() + type.slice(1);
      showToast(`${label} added — pick it in the Objects list to edit`, {
        type: "success",
        duration: 3000,
      });
    },
    [addObject],
  );

  // F5: deterministic video export. The frame grid is planned up front
  // (exactly round(duration*fps) frames, frame i at i/fps) and each
  // frame is rendered through the engine's virtual clock — no rAF, no
  // wall clock — so a backgrounded tab drops nothing and two exports
  // of the same scene agree.
  const handleExportVideo = useCallback(
    async (durationSec: number, fps: number) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const plan = planExport(durationSec, fps);
      setVideoExportBusy(true);
      setVideoExportLabel(`0/${plan.totalFrames}`);
      try {
        const buffer = await exportFramesDeterministic({
          canvas,
          fps: plan.fps,
          durationSec: plan.durationSec,
          renderAtTime: (t) => renderAtTime(t, plan.dtSec),
          beginDeterministicRun: () => beginDeterministicRun(),
          endDeterministicRun: () => endDeterministicRun(),
          onProgress: (done) => setVideoExportLabel(`${done}/${plan.totalFrames}`),
        });
        if (!buffer) {
          showToast("Video export needs WebCodecs (Chrome/Edge). The frame PNG button still works.", {
            type: "error",
            duration: 6000,
          });
          return;
        }
        const url = URL.createObjectURL(new Blob([buffer], { type: "video/mp4" }));
        const a = document.createElement("a");
        a.href = url;
        a.download = `three-studio-${plan.totalFrames}f-${plan.fps}fps.mp4`;
        a.click();
        URL.revokeObjectURL(url);
        showToast(`Exported ${plan.totalFrames} frames (${plan.durationSec}s @ ${plan.fps} fps)`, {
          type: "success",
        });
      } catch (err) {
        showToast(`Video export failed: ${(err as Error).message}`, {
          type: "error",
          duration: 6000,
        });
      } finally {
        setVideoExportBusy(false);
        setVideoExportLabel("");
      }
    },
    [renderAtTime, beginDeterministicRun, endDeterministicRun],
  );

  // ---- Track manager ----
  const {
    beatAnalysis: beatAnalysisValue,
    beatLoading,
    beatError,
    getCurrentBeat: getCurrentBeatValue,
    handleSelectTrack,
    toggleAudio,
  } = useTrackManager({
    selectedTrack,
    setSelectedTrack,
    isAudioPlaying,
    setIsAudioPlaying,
    setIsPlaying,
    setRenderPlaying,
    setBeatSync,
    setBpm,
    setTrackMetadata,
    setLibraryTracks,
    setTracksLoading,
    setTracksError,
    addObject,
    // The scene engine owns the audio element and graph; these were
    // dummy refs before F2, which made the studio's audio transport a
    // no-op and left the analyser (audio-reactive motion) dead.
    audioElementRef,
    audioContextRef,
    analyserRef,
    audioSourceRef,
  });

  // Keep beatAnalysisRef in sync with latest value from useTrackManager
  beatAnalysisRef.current = beatAnalysisValue;
  // F4: hand the real beat timeline to the scene engine (stable
  // useCallback — safe to reassign each render).
  beatTimelineRef.current = getCurrentBeatValue;

  // ---- Effects that stay in main component ----

  // Auto-close panels when entering focus mode
  useEffect(() => {
    if (focusMode) {
      setDrawerOpen(false);
      setCodePanelOpen(false);
    }
  }, [focusMode]);

  // Escape key exits focus mode
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && focusMode) {
        toggleFocusMode();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [focusMode, toggleFocusMode]);

  // Delete/Backspace removes the selected object (audit F3). Skipped while
  // typing in a field so it never eats text input.
  useEffect(() => {
    const handleDelete = (e: KeyboardEvent) => {
      if (e.key !== "Delete" && e.key !== "Backspace") return;
      if (e.repeat) return;
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
      ) {
        return;
      }
      if (!selectedObject) return;
      e.preventDefault();
      removeObject(selectedObject);
    };
    window.addEventListener("keydown", handleDelete);
    return () => window.removeEventListener("keydown", handleDelete);
  }, [selectedObject, removeObject]);

  // Trigger canvas resize after focus mode toggle
  useEffect(() => {
    if (focusMode) {
      const timer = setTimeout(() => {
        window.dispatchEvent(new Event("resize"));
      }, 50);
      return () => clearTimeout(timer);
    }
  }, [focusMode]);

  // Auto-select track from URL param
  useEffect(() => {
    if (trackParam && trackParam !== selectedTrack) {
      setSelectedTrack(trackParam);
      setBeatSync(true);
    }
  }, [trackParam]);

  // Derived state
  const selectedObj = objects.find((o) => o.id === selectedObject);

  // ---- Render ----
  return (
    <div
      className={`relative w-full h-full flex flex-col bg-[#0a0a0f] text-white overflow-hidden ${focusMode ? "focus-mode" : ""}`}
    >
      <StudioHeader
        focusMode={focusMode}
        drawerOpen={drawerOpen}
        codePanelOpen={codePanelOpen}
        performanceMode={performanceMode}
        selectedTrack={selectedTrack}
        isAudioPlaying={isAudioPlaying}
        tracksLoading={tracksLoading}
        tracksError={tracksError}
        libraryTracks={libraryTracks}
        trackMetadata={trackMetadata}
        onExportFrame={exportFrame}
        onExportVideo={() => setExportSettingsOpen(true)}
        videoExportBusy={videoExportBusy}
        videoExportLabel={videoExportLabel}
        onToggleCodePanel={() => setCodePanelOpen((v) => !v)}
        onTogglePerformanceMode={() => setPerformanceMode((v) => !v)}
        onToggleFocusMode={toggleFocusMode}
        onToggleDrawer={() => setDrawerOpen((v) => !v)}
        onAddObject={handleAddObject}
        onSelectTrack={handleSelectTrack}
        onViewportReset={handleViewportReset}
      />

      <TrackInfoBar
        beatSync={beatSync}
        bpm={bpm}
        beatAnalysis={beatAnalysisValue}
        beatLoading={beatLoading}
        beatError={beatError}
        beatPunch={sceneConfig.beatPunch}
        focusMode={focusMode}
        onBpmChange={setBpm}
        onBeatSyncToggle={() => setBeatSync((v) => !v)}
        onBeatPunchChange={(value) => setSceneConfig((prev) => ({ ...prev, beatPunch: value }))}
      />

      <div ref={containerRef} className="flex-1 relative bg-[#0a0a0f] overflow-hidden min-h-0">
        <canvas ref={canvasRef} className="absolute inset-0 w-full h-full" />

        {sceneLoading && (
          <div className="absolute inset-0 bg-[#0a0a0f] flex items-center justify-center z-20">
            <div className="flex flex-col items-center gap-3">
              <div className="w-8 h-8 border-2 border-purple-500 border-t-transparent rounded-full animate-spin" />
              <span className="text-sm text-purple-300">Initializing 3D scene…</span>
            </div>
          </div>
        )}

        <div
          className={`ai-panel absolute top-2 right-2 w-72 max-h-[calc(100%-1rem)] overflow-y-auto z-10 ${focusMode ? "hidden" : ""}`}
        >
          <AISceneGenerator
            selectedTrack={selectedTrack || null}
            onApplyCode={handleApplyCode}
            storyboard={storyboardParam}
            autoGenerate={autoGenerateParam === "true"}
            storyboardScene={storyboardSceneParam ? parseInt(storyboardSceneParam, 10) : null}
          />
        </div>

        <CodePanel
          open={codePanelOpen}
          pastedCode={pastedCode}
          codeError={codeError}
          onCodeChange={setPastedCode}
          onApply={() => handleApplyCode(pastedCode)}
          onClose={() => setCodePanelOpen(false)}
        />

        <StudioHUD
          objects={objects}
          cameraMode={cameraMode}
          beatSync={beatSync}
          bpm={bpm}
          sceneConfig={sceneConfig}
          beatActive={beatActive}
          focusMode={focusMode}
        />

        {beatError && selectedTrack && (
          <a
            href="/audio-analysis"
            target="_blank"
            rel="noopener noreferrer"
            className="absolute bottom-2 right-2 bg-amber-900/70 hover:bg-amber-800/80 backdrop-blur px-2.5 py-1 rounded text-amber-100 text-[11px] border border-amber-700/50 pointer-events-auto transition-colors"
          >
            Open Audio Analysis →
          </a>
        )}

        <PlaybackControls
          renderPlaying={renderPlaying}
          animationTime={animationTime}
          animationDuration={animationDuration}
          isAudioPlaying={isAudioPlaying}
          keyframeTracks={keyframeTracks}
          focusMode={focusMode}
          onRenderPlayPause={() => setRenderPlaying((v) => !v)}
          onRenderRewind={() => {
            setRenderPlaying(false);
            setAnimationTime(0);
          }}
          onAudioPlayPause={() => void toggleAudio()}
          onAudioStop={() => {
            setIsAudioPlaying(false);
            setIsPlaying(false);
            setRenderPlaying(false);
          }}
          onTimelineChange={(time) => {
            setAnimationTime(time);
            setRenderPlaying(false);
          }}
        />
      </div>

      {focusMode && (
        <button
          onClick={toggleFocusMode}
          className="absolute top-2 left-2 z-20 p-2 bg-amber-600/80 hover:bg-amber-600 rounded-lg text-white shadow-lg backdrop-blur transition-colors"
          title="Exit focus mode (Esc)"
          aria-label="Exit focus mode (Esc)"
        >
          <Minimize2 size={16} />
        </button>
      )}

      <BottomDrawer
        open={drawerOpen}
        drawerTab={drawerTab}
        focusMode={focusMode}
        objects={objects}
        selectedObject={selectedObject}
        activeTemplateId={activeTemplateId}
        selectedObj={selectedObj}
        characterAnimState={characterAnimState}
        sceneConfig={sceneConfig}
        particleConfig={particleConfig}
        cameraMode={cameraMode}
        fps={fps}
        backgroundImageUrl={backgroundImageUrl}
        backgroundImageVisible={backgroundImageVisible}
        libraryImages={libraryImages}
        onDrawerTabChange={setDrawerTab}
        onSelectObject={setSelectedObject}
        onAddObject={handleAddObject}
        onRemoveObject={removeObject}
        onUpdateObject={updateObject}
        onLoadTemplate={loadTemplate}
        onSceneConfigChange={setSceneConfig}
        onParticleConfigChange={setParticleConfig}
        onCameraModeChange={setCameraMode}
        onFpsChange={setFps}
        onBackgroundImageChange={setBackgroundImageUrl}
        onBackgroundImageVisibleChange={setBackgroundImageVisible}
        onAnimationPlayPause={handleAnimPlayPause}
        onAnimationSeek={handleAnimSeek}
        onAnimationSelect={handleAnimSelect}
        onGenerateTexture={generateTexture}
        generatingTexture={generatingTexture}
        onClose={() => setDrawerOpen(false)}
      />

      {/* Texture generation error — sits above the bottom drawer with a retry */}
      {drawerOpen && textureError && (
        <div className="absolute bottom-24 right-4 z-20 max-w-xs rounded-lg border border-red-500/40 bg-red-950/90 backdrop-blur px-3 py-2 text-xs text-red-200 shadow-lg">
          <div className="flex items-start gap-2">
            <span className="flex-1">{textureError}</span>
            <button
              onClick={() => setTextureError(null)}
              className="text-red-300/70 hover:text-red-200"
              aria-label="Dismiss texture error"
            >
              <X size={14} />
            </button>
          </div>
          {lastTextureRequestRef.current && (
            <button
              onClick={() => {
                const last = lastTextureRequestRef.current;
                if (last) void generateTexture(last.prompt, last.objectId);
              }}
              className="mt-1.5 px-2 py-1 rounded bg-red-500/20 hover:bg-red-500/30 text-red-100 transition-colors"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {/* Export settings — duration/FPS for the deterministic MP4 export */}
      {exportSettingsOpen && (
        <div
          className="absolute inset-0 z-30 flex items-center justify-center bg-black/60 backdrop-blur-sm"
          onClick={() => setExportSettingsOpen(false)}
        >
          <div
            className="bg-[#12121a] border border-white/10 rounded-xl p-4 w-72 space-y-3 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="text-sm font-semibold text-white">Export video (MP4)</div>
            <div className="flex items-center gap-3">
              <label className="flex-1 text-xs text-gray-400">
                Duration (s)
                <input
                  type="number"
                  min={1}
                  max={120}
                  value={exportDurationSec}
                  onChange={(e) => setExportDurationSec(Math.max(1, Number(e.target.value) || 1))}
                  className="mt-1 w-full bg-gray-800 rounded px-2 py-1.5 text-sm text-white border border-gray-700 focus:border-purple-500 outline-none"
                />
              </label>
              <label className="flex-1 text-xs text-gray-400">
                Frame rate
                <select
                  value={exportFps}
                  onChange={(e) => setExportFps(Number(e.target.value))}
                  className="mt-1 w-full bg-gray-800 rounded px-2 py-1.5 text-sm text-white border border-gray-700 focus:border-purple-500 outline-none"
                >
                  <option value={24}>24 fps</option>
                  <option value={30}>30 fps</option>
                  <option value={60}>60 fps</option>
                </select>
              </label>
            </div>
            <p className="text-[11px] text-gray-500">
              {Math.round(exportDurationSec * exportFps)} frames, rendered deterministically.
            </p>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setExportSettingsOpen(false)}
                className="px-3 py-1.5 text-sm rounded-lg bg-white/5 hover:bg-white/10 text-gray-300 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  setExportSettingsOpen(false);
                  void handleExportVideo(exportDurationSec, exportFps);
                }}
                disabled={videoExportBusy}
                className="px-3 py-1.5 text-sm rounded-lg bg-purple-600 hover:bg-purple-500 disabled:opacity-50 text-white transition-colors"
              >
                Export
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Hidden playback element. The studio's transport, the analyser
          (audio-reactive motion) and the F2 section playhead all read
          through the scene engine's audioElementRef. */}
      <audio
        ref={audioElementRef}
        src={
          selectedTrack
            ? `${getApiBase()}/api/audio/file/${encodeURIComponent(selectedTrack)}`
            : undefined
        }
        preload="metadata"
        hidden
      />
    </div>
  );
}
