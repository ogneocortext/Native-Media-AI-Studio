/**
 * VisualizerStage — the `.viz-canvas-wrap` stage subtree.
 *
 * Extracted from Visualizer.tsx (T-VIZ-60 slice 3). Owns everything inside
 * the canvas wrap: empty state, playhead, audio browser, upload prompt, the
 * always-mounted R3F Canvas + VisualizerScene (WebGL context must survive
 * mode/visibility toggles — do not make this conditional), the per-mode
 * visual layers (shader / Canvas2D / 3D loading overlay) and the hidden-
 * visuals layer. The glanceable overlays on top (quick presets, latency
 * chip, lyrics, letterbox, builder) live in VizStageOverlays.
 *
 * Props are the visualizer's existing state/hooks threaded through — this
 * component holds no state of its own.
 */
import type {
  ComponentProps,
  Dispatch,
  DragEvent as ReactDragEvent,
  MouseEvent as ReactMouseEvent,
  MutableRefObject,
  SetStateAction,
} from "react";
import { Canvas } from "@react-three/fiber";
import { AudioFileBrowser } from "./AudioFileBrowser";
import { VizEmptyState } from "./VizEmptyState";
import { VizPlayhead } from "./VizPlayhead";
import { UploadPrompt } from "./UploadPrompt";
import { Canvas2DVisualizer, type Canvas2DFrameAccurateApi } from "../Canvas2DVisualizer";
import { VisualizerScene } from "../VisualizerScene";
import { ShaderVisualizer, type ShaderFrameAccurateApi } from "../ShaderVisualizer";
import { VizStageOverlays, type VizStageOverlaysProps } from "./VizStageOverlays";
import { QualityGovernorProbe, RenderStatsProbe } from "./RenderStats";
import {
  createVisualizerRenderer,
  isWebGPUOptIn,
  type useWebGPUDector,
} from "../webgpu/WebGPURendererDetector";
import type { computeSectionBounds } from "../useLrcSync";
import { computeLrcSync, type LrcSyncData } from "../useLrcSync";
import type { buildStoryboard } from "../storyboard";
import {
  cleanTrackName,
  BEAT_LATCH_MS,
  type Canvas2DMode,
  type LibraryFile,
  type VizMode,
} from "../visualizerHelpers";
import type { useVisualizerState } from "../useVisualizerState";
import type { useAudioGraph } from "../useAudioGraph";
import type { AudioAnalysisData, AudioData, StemAnalysisData } from "../types";
import type { WebGLRenderer } from "three";
import type { LyricLine } from "./LyricOverlay";

type VizState = ReturnType<typeof useVisualizerState>;
type VizGraph = ReturnType<typeof useAudioGraph>;
type Setter<T> = Dispatch<SetStateAction<T>>;

interface VisualizerStageProps extends VizStageOverlaysProps {
  // Canvas wrap chrome
  containerRef: MutableRefObject<HTMLDivElement | null>;
  revealStageChrome: () => void;
  // Track / library
  audioUrl: VizState["audioUrl"];
  currentFilename: VizState["currentFilename"];
  libraryFiles: LibraryFile[];
  libraryLoading: boolean;
  libraryError: string | null;
  refreshLibrary: () => Promise<void>;
  showAudioBrowser: VizState["showAudioBrowser"];
  setShowAudioBrowser: VizState["setShowAudioBrowser"];
  handleSelectLibraryTrack: (fileRef: string) => Promise<void>;
  handleFile: ComponentProps<typeof UploadPrompt>["onFile"];
  // Playback / playhead
  elapsed: VizState["elapsed"];
  audioDuration: VizState["audioDuration"];
  loopRegion: VizState["loopRegion"];
  loopAnchor: VizState["loopAnchor"];
  handlePlayheadClick: ComponentProps<typeof VizPlayhead>["onSeek"];
  isPlaying: VizState["isPlaying"];
  isPaused: VizState["isPaused"];
  // R3F canvas + 3D scene
  adaptiveDpr: VizState["adaptiveDpr"];
  setAdaptiveDpr: VizState["setAdaptiveDpr"];
  handleCanvasCreated: (args: { gl: WebGLRenderer & { isWebGPURenderer?: boolean } }) => void;
  setPostfxEnabled: Setter<boolean>;
  setRenderStats: VizState["setRenderStats"];
  lastAudioDataAtRef: VizState["lastAudioDataAtRef"];
  visualsVisible: VizState["visualsVisible"];
  vizMode: VizMode;
  bgColor: VizState["bgColor"];
  meshColor: VizState["meshColor"];
  demoEnabled: VizState["demoEnabled"];
  demoBpm: number;
  analyserRef: VizGraph["analyserRef"];
  transientRef: VizGraph["transientRef"];
  sampleAudio: VizGraph["sampleAudio"];
  liveAudioDataRef: MutableRefObject<AudioData>;
  lastBeatAtRef: VizState["lastBeatAtRef"];
  last3DUiUpdateRef: VizState["last3DUiUpdateRef"];
  setLiveAudioData: VizState["setLiveAudioData"];
  visualizationStyle: VizState["visualizationStyle"];
  vizParams: VizState["vizParams"];
  currentAnalysisData: AudioAnalysisData | null;
  audioElapsedRef: MutableRefObject<number>;
  sceneFrozen: VizState["sceneFrozen"];
  lyrics: LyricLine[];
  lrcSync: LrcSyncData;
  storyboard: ReturnType<typeof buildStoryboard>;
  prefersReducedMotion: VizState["prefersReducedMotion"];
  postfxEnabled: boolean;
  perceptualScale: VizState["perceptualScale"];
  characterVisible: VizState["characterVisible"];
  // Shader / Canvas2D lanes
  lrcSyncLiveRef: MutableRefObject<LrcSyncData | null>;
  liveTimingRefs: MutableRefObject<{
    lyrics: LyricLine[];
    sectionBounds: ReturnType<typeof computeSectionBounds>;
  }>;
  currentStemsData: StemAnalysisData | null;
  stemsMixerState: VizState["stemsMixerState"];
  proMixerMeters: VizState["proMixerMeters"];
  reactivityTriad: VizState["reactivityTriad"];
  reactivityGain: VizState["reactivityGain"];
  frequencyFocus: VizState["frequencyFocus"];
  openOverlay: VizState["openOverlay"];
  setOpenOverlay: VizState["setOpenOverlay"];
  activeShaderPreset: VizState["activeShaderPreset"];
  setActiveShaderPreset: VizState["setActiveShaderPreset"];
  shaderFrameAccurateApiRef: MutableRefObject<ShaderFrameAccurateApi | null>;
  canvas2DMode: Canvas2DMode;
  canvas2dFrameAccurateApiRef: MutableRefObject<Canvas2DFrameAccurateApi | null>;
  rendererReady: VizState["rendererReady"];
  rendererBackend: VizState["rendererBackend"];
  gpuResult: ReturnType<typeof useWebGPUDector>;
}

export function VisualizerStage(props: VisualizerStageProps) {
  const {
    containerRef,
    revealStageChrome,
    audioUrl,
    currentFilename,
    libraryFiles,
    libraryLoading,
    libraryError,
    refreshLibrary,
    showAudioBrowser,
    setShowAudioBrowser,
    handleSelectLibraryTrack,
    handleFile,
    elapsed,
    audioDuration,
    loopRegion,
    loopAnchor,
    handlePlayheadClick,
    isPlaying,
    isPaused,
    adaptiveDpr,
    setAdaptiveDpr,
    handleCanvasCreated,
    setPostfxEnabled,
    setRenderStats,
    lastAudioDataAtRef,
    visualsVisible,
    vizMode,
    bgColor,
    meshColor,
    demoEnabled,
    demoBpm,
    analyserRef,
    transientRef,
    sampleAudio,
    liveAudioDataRef,
    lastBeatAtRef,
    last3DUiUpdateRef,
    setLiveAudioData,
    visualizationStyle,
    vizParams,
    currentAnalysisData,
    audioElapsedRef,
    sceneFrozen,
    lyrics,
    lrcSync,
    storyboard,
    prefersReducedMotion,
    postfxEnabled,
    perceptualScale,
    characterVisible,
    lrcSyncLiveRef,
    liveTimingRefs,
    currentStemsData,
    stemsMixerState,
    proMixerMeters,
    reactivityTriad,
    reactivityGain,
    frequencyFocus,
    openOverlay,
    setOpenOverlay,
    activeShaderPreset,
    setActiveShaderPreset,
    shaderFrameAccurateApiRef,
    canvas2DMode,
    canvas2dFrameAccurateApiRef,
    rendererReady,
    rendererBackend,
    gpuResult,
    // Forwarded to VizStageOverlays
    lyricsVisible,
    kineticPreset,
    liveAudioData,
    storyState,
    setVizMode,
    activeVisualPresetId,
    handleVisualPresetSelect,
    setCanvas2DMode,
    audioCtxRef,
    renderStats,
    loadedPreset,
    handleClearPreset,
    trackLookOffer,
    onApplyTrackLook,
    onDismissTrackLook,
  } = props;
  // Empty-state stage interactions live on the wrap: the UploadPrompt
  // layer renders inert in quiet mode (see .viz-upload.quiet), so the
  // hero's own buttons stay clickable and file drops / stage clicks are
  // handled here, scoped to the empty state only.
  const isEmptyState = !audioUrl && !currentFilename;
  const stageInputActive = isEmptyState && !showAudioBrowser;
  const handleStageDragOver = (e: ReactDragEvent<HTMLDivElement>) => {
    if (!stageInputActive) return;
    e.preventDefault();
    e.currentTarget.classList.add("viz-drag-over");
  };
  const handleStageDragLeave = (e: ReactDragEvent<HTMLDivElement>) => {
    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
      e.currentTarget.classList.remove("viz-drag-over");
    }
  };
  const handleStageDrop = (e: ReactDragEvent<HTMLDivElement>) => {
    if (!stageInputActive) return;
    e.preventDefault();
    e.currentTarget.classList.remove("viz-drag-over");
    const file = e.dataTransfer.files[0] as File | undefined;
    if (file) handleFile(file);
  };
  const handleStageClick = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (!stageInputActive) return;
    // Clicks on the card's own controls (and any stage chrome) are
    // theirs; a click anywhere else on the empty stage opens the
    // picker, as the old upload layer did.
    if ((e.target as Element).closest("button, a, input, select, textarea, [role='button']")) {
      return;
    }
    document.getElementById("viz-file-input")?.click();
  };
  return (
    <div
      className="viz-canvas-wrap"
      ref={containerRef}
      onPointerMove={revealStageChrome}
      onDragOver={handleStageDragOver}
      onDragLeave={handleStageDragLeave}
      onDrop={handleStageDrop}
      onClick={handleStageClick}
    >
      {!audioUrl && !currentFilename && (
        <VizEmptyState
          libraryFiles={libraryFiles}
          onBrowse={() => setShowAudioBrowser(true)}
          libraryLoading={libraryLoading}
          libraryError={libraryError}
          onRetryLibrary={() => void refreshLibrary()}
        />
      )}
      {/* Playhead + click-to-seek over the stage (VizPlayhead). */}
      {audioUrl && (
        <VizPlayhead
          elapsed={elapsed}
          audioDuration={audioDuration}
          loopRegion={loopRegion}
          loopAnchor={loopAnchor}
          onSeek={handlePlayheadClick}
        />
      )}

      {showAudioBrowser && (
        <AudioFileBrowser
          onClose={() => setShowAudioBrowser(false)}
          onSelect={(fileRef) => void handleSelectLibraryTrack(fileRef)}
        />
      )}

      <UploadPrompt
        hasAudio={!!audioUrl}
        quiet={!audioUrl && !currentFilename}
        onFile={handleFile}
      />
      {/* Always-mounted Canvas preserves WebGL context across mode/visibility toggles */}
      <Canvas
        className="absolute inset-0"
        camera={{ position: [0, 0, 7], fov: 55 }}
        dpr={adaptiveDpr}
        frameloop="always"
        gl={createVisualizerRenderer as unknown as ComponentProps<typeof Canvas>["gl"]}
        onCreated={handleCanvasCreated}
      >
        <QualityGovernorProbe
          onLevel={(dpr, postfx) => {
            setAdaptiveDpr([1, dpr]);
            setPostfxEnabled(postfx);
          }}
        />
        <RenderStatsProbe
          enabled={visualsVisible && vizMode === "3d"}
          onStats={setRenderStats}
          getAudioDataAgeMs={() => {
            if (lastAudioDataAtRef.current === null) return null;
            const ageMs = performance.now() - lastAudioDataAtRef.current;
            // A halted feed (paused, ended, never started) leaves a frozen
            // stamp; past a second the age is staleness, not latency, so
            // report no reading instead of an ever-growing figure.
            return ageMs <= 1000 ? ageMs : null;
          }}
        />
        <color attach="background" args={[bgColor]} />
        <VisualizerScene
          analyserRef={analyserRef}
          transientRef={transientRef}
          isPlaying={isPlaying}
          isPaused={isPaused}
          demoEnabled={demoEnabled}
          demoBpm={demoBpm}
          onAudioData={(data) => {
            liveAudioDataRef.current = data;
            const now = performance.now();
            lastAudioDataAtRef.current = now;
            if (data.beat) lastBeatAtRef.current = now;
            if (now - last3DUiUpdateRef.current > 100) {
              last3DUiUpdateRef.current = now;
              setLiveAudioData({
                ...data,
                beat: data.beat || now - lastBeatAtRef.current < BEAT_LATCH_MS,
              });
            }
          }}
          visualizationStyle={visualizationStyle}
          aiPreset={loadedPreset}
          vizParams={vizParams}
          bgColor={bgColor}
          meshColor={meshColor}
          analysisData={currentAnalysisData}
          audioElapsedRef={audioElapsedRef}
          sceneFrozen={sceneFrozen}
          lyrics={lyrics}
          lrcSync={lrcSync}
          storyboard={storyboard}
          prefersReducedMotion={prefersReducedMotion}
          postfxEnabled={postfxEnabled}
          perceptualScale={perceptualScale}
          active={visualsVisible && vizMode === "3d"}
          characterVisible={characterVisible}
          sampleAudio={sampleAudio}
        />
      </Canvas>
      {visualsVisible ? (
        <>
          {vizMode === "shader" && (
            <ShaderVisualizer
              audioData={liveAudioDataRef}
              trackName={cleanTrackName(currentFilename ?? "")}
              trackFile={currentFilename ?? ""}
              isPlaying={isPlaying}
              lrcSync={lrcSync}
              lrcSyncLive={lrcSyncLiveRef}
              lyrics={lyrics}
              stems={currentStemsData}
              stemsMuted={stemsMixerState?.muted}
              stemsVolumes={stemsMixerState?.volumes}
              stemsProMeters={proMixerMeters ?? undefined}
              sampleAudio={sampleAudio}
              analysisData={currentAnalysisData}
              analyserRef={analyserRef}
              reactivity={{
                triad: reactivityTriad,
                gain: reactivityGain,
                focus: frequencyFocus,
              }}
              fxOpen={openOverlay === "fx"}
              onFxOpenChange={(open) => setOpenOverlay(open ? "fx" : null)}
              activePreset={activeShaderPreset}
              onPresetChange={setActiveShaderPreset}
              frameAccurateApiRef={shaderFrameAccurateApiRef}
              className="absolute inset-0"
            />
          )}
          {vizMode === "2d" && (
            <Canvas2DVisualizer
              audioData={liveAudioDataRef}
              analyserRef={analyserRef}
              transientRef={transientRef}
              isPlaying={isPlaying}
              mode={canvas2DMode}
              lrcSync={lrcSync}
              lrcSyncLive={lrcSyncLiveRef}
              // Plan 2.9 — virtual frames need LRC state as a function of
              // time, not the live snapshot (which describes *now*), and the
              // same sampler the playing loop uses.
              lrcSyncAt={(t) => {
                const { lyrics: liveLyrics, sectionBounds: liveBounds } = liveTimingRefs.current;
                return liveLyrics.length ? computeLrcSync(liveLyrics, t, liveBounds) : null;
              }}
              analysisData={currentAnalysisData}
              trackFile={currentFilename ?? null}
              bgColor={bgColor}
              prefersReducedMotion={prefersReducedMotion}
              frameAccurateApiRef={canvas2dFrameAccurateApiRef}
            />
          )}
          {vizMode === "3d" && !rendererReady && (
            <div className="viz-loading-overlay">
              <div className="viz-loading-spinner" />
              <span>
                Initializing{" "}
                {rendererBackend || (gpuResult.supported && isWebGPUOptIn() ? "WebGPU" : "WebGL")}
                ...
              </span>
            </div>
          )}
          {/* Renderer backend + live stats render inside the latency
              panel column below (viz-stats-stack) — keeping them here
              would collide with the latency chip at top-left. */}
          {/* Stage chrome hierarchy (T-VIZ-42): the stage keeps only
              glanceable + one-click controls — the quick preset bar
              (3D/2D; shader mode's presets live in ShaderHud), the
              latency card, status chips and the playhead. Everything
              detailed — reactivity tuning, scene params, styles,
              presets, mixer, EQ, AI — lives in the docked inspector.
              The old always-on StylePicker column and floating
              ReactivityHUD were third/fourth copies of inspector
              controls and are gone from the stage. */}
        </>
      ) : (
        <div className="viz-layer-hidden" style={{ background: bgColor }}>
          <span className="viz-layer-hidden-label">Visuals hidden</span>
        </div>
      )}
      <VizStageOverlays
        visualsVisible={visualsVisible}
        vizMode={vizMode}
        canvas2DMode={canvas2DMode}
        loadedPreset={loadedPreset}
        handleClearPreset={handleClearPreset}
        trackLookOffer={trackLookOffer}
        onApplyTrackLook={onApplyTrackLook}
        onDismissTrackLook={onDismissTrackLook}
        lyrics={lyrics}
        elapsed={elapsed}
        lyricsVisible={lyricsVisible}
        kineticPreset={kineticPreset}
        liveAudioData={liveAudioData}
        lrcSync={lrcSync}
        storyState={storyState}
        characterVisible={characterVisible}
        prefersReducedMotion={prefersReducedMotion}
        liveAudioDataRef={liveAudioDataRef}
        setVizMode={setVizMode}
        activeVisualPresetId={activeVisualPresetId}
        handleVisualPresetSelect={handleVisualPresetSelect}
        setCanvas2DMode={setCanvas2DMode}
        activeShaderPreset={activeShaderPreset}
        setActiveShaderPreset={setActiveShaderPreset}
        audioCtxRef={audioCtxRef}
        rendererReady={rendererReady}
        rendererBackend={rendererBackend}
        renderStats={renderStats}
      />
    </div>
  );
}
