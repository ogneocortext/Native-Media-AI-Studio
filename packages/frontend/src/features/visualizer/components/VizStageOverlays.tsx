/**
 * VizStageOverlays — the glanceable chrome layered over the visual stage.
 *
 * Extracted from VisualizerStage.tsx (T-VIZ-60 slice 3b). Owns the overlays
 * that sit on top of the canvas: AI preset chip, kinetic lyric overlay,
 * cinematic letterbox bars, BuilderFigure silhouette, quick preset bar and
 * the latency/stats panel. Holds no state of its own.
 */
import type { MutableRefObject } from "react";
import { Wand2, X } from "lucide-react";
import { KineticLyricOverlay } from "./KineticLyricOverlay";
import { BuilderFigure } from "./BuilderFigure";
import { QuickPresetBar } from "./QuickPresetBar";
import { AudioLatencyCard } from "../../../components/AudioLatencyCard";
import { RenderStatsBadge } from "./RenderStats";
import type { getStoryState } from "../storyboard";
import type { AudioData } from "../types";
import type { LrcSyncData } from "../useLrcSync";
import type { useVisualizerState } from "../useVisualizerState";
import type { useAudioGraph } from "../useAudioGraph";
import type { Canvas2DMode, VizMode } from "../visualizerHelpers";
import type { LyricLine } from "./LyricOverlay";

type VizState = ReturnType<typeof useVisualizerState>;
type VizGraph = ReturnType<typeof useAudioGraph>;

export interface VizStageOverlaysProps {
  visualsVisible: VizState["visualsVisible"];
  vizMode: VizMode;
  canvas2DMode: Canvas2DMode;
  // AI preset chip
  loadedPreset: VizState["loadedPreset"];
  handleClearPreset: () => void;
  // Tuned-look offer (T-VIZ-69)
  trackLookOffer: VizState["trackLookOffer"];
  onApplyTrackLook: (profileId: string) => void;
  onDismissTrackLook: () => void;
  // Kinetic lyrics + letterbox + builder
  lyrics: LyricLine[];
  elapsed: VizState["elapsed"];
  lyricsVisible: VizState["lyricsVisible"];
  kineticPreset: VizState["kineticPreset"];
  liveAudioData: AudioData;
  lrcSync: LrcSyncData;
  storyState: ReturnType<typeof getStoryState>;
  characterVisible: VizState["characterVisible"];
  prefersReducedMotion: VizState["prefersReducedMotion"];
  liveAudioDataRef: MutableRefObject<AudioData>;
  // Quick preset bar
  setVizMode: VizState["setVizMode"];
  activeVisualPresetId: VizState["activeVisualPresetId"];
  handleVisualPresetSelect: (presetId: string) => void;
  setCanvas2DMode: VizState["setCanvas2DMode"];
  activeShaderPreset: VizState["activeShaderPreset"];
  setActiveShaderPreset: VizState["setActiveShaderPreset"];
  // Latency / stats panel
  audioCtxRef: VizGraph["audioCtxRef"];
  rendererReady: VizState["rendererReady"];
  rendererBackend: VizState["rendererBackend"];
  renderStats: VizState["renderStats"];
}

export function VizStageOverlays({
  visualsVisible,
  vizMode,
  canvas2DMode,
  loadedPreset,
  handleClearPreset,
  trackLookOffer,
  onApplyTrackLook,
  onDismissTrackLook,
  lyrics,
  elapsed,
  lyricsVisible,
  kineticPreset,
  liveAudioData,
  lrcSync,
  storyState,
  characterVisible,
  prefersReducedMotion,
  liveAudioDataRef,
  setVizMode,
  activeVisualPresetId,
  handleVisualPresetSelect,
  setCanvas2DMode,
  activeShaderPreset,
  setActiveShaderPreset,
  audioCtxRef,
  rendererReady,
  rendererBackend,
  renderStats,
}: VizStageOverlaysProps) {
  return (
    <>
      {/* Show AI preset as a custom button when loaded - visible in both modes */}
      {loadedPreset?.name && (
        <div className="viz-ai-preset-row">
          <button
            className="viz-style-btn viz-ai-preset-btn active"
            title={`AI Preset: ${loadedPreset.name}\nClick to remove`}
            onClick={handleClearPreset}
          >
            <Wand2 size={10} />
            <span className="viz-style-name">{loadedPreset.name}</span>
          </button>
        </div>
      )}
      {/* Tuned-look offer: a tuned profile exists for this track. It is
          an offer, never an auto-apply (T-VIZ-69) — Apply is the only
          way the profile's look reaches the stage. */}
      {trackLookOffer && (
        <div className="viz-look-offer-row">
          <span className="viz-look-offer-label">
            Tuned visuals for "{trackLookOffer.title}"
          </span>
          <button
            className="viz-style-btn viz-look-offer-apply"
            onClick={() => onApplyTrackLook(trackLookOffer.profileId)}
          >
            Apply
          </button>
          <button
            className="viz-style-btn viz-look-offer-dismiss"
            aria-label="Dismiss tuned visuals offer"
            onClick={onDismissTrackLook}
          >
            <X size={10} />
          </button>
        </div>
      )}
      <KineticLyricOverlay
        lyrics={lyrics}
        elapsed={elapsed}
        visible={lyricsVisible && lyrics.length > 0}
        presetId={kineticPreset}
        beat={liveAudioData.beat}
        lrcSync={lrcSync}
        audioAmplitude={liveAudioData.energy}
        lyricConfig={
          loadedPreset
            ? {
                ...loadedPreset.lyrics,
                textColor: loadedPreset.theme.text,
                glowColor: loadedPreset.theme.glow,
              }
            : undefined
        }
      />
      {/* Storyboard grammar: letterbox bars on cinematic beats.
              Act title cards are storyboard-building UI, not visualization —
              they never render here (see StoryActCard, used by storyboard
              tooling). Letterbox bars are non-text visuals and stay. */}
      {visualsVisible && (
        <div className={`viz-letterbox top ${storyState.beat?.cinematic ? "on" : ""}`} />
      )}
      {visualsVisible && (
        <div className={`viz-letterbox bottom ${storyState.beat?.cinematic ? "on" : ""}`} />
      )}
      {/* Builder silhouette — 2D/FX lanes only; in 3D mode the rigged
          hero_dj inside VisualizerScene is the character layer.
          stacked-frequency-bands is excluded: the figure's bottom-left
          staging occludes that mode's left spectrum data (T-VIZ-52/53
          re-score finding). */}
      {vizMode !== "3d" && !(vizMode === "2d" && canvas2DMode === "stacked-frequency-bands") && (
        <BuilderFigure
          audioData={liveAudioDataRef}
          storyBeat={storyState.beat}
          visible={characterVisible}
          calm={prefersReducedMotion}
        />
      )}

      {/* 1-Click Interactive Quick Preset & Vibe Bar — hidden in
          shader mode: ShaderHud already carries the full preset
          list plus FX and warp, so the bar was a duplicate surface
          that also collided with the HUD on narrow stages. */}
      {vizMode !== "shader" && (
        <div className="absolute top-3 left-1/2 -translate-x-1/2 z-40 pointer-events-auto">
          <QuickPresetBar
            vizMode={vizMode}
            onVizModeChange={setVizMode}
            active3DPresetId={activeVisualPresetId}
            onSelect3DPreset={(id) => handleVisualPresetSelect(id)}
            canvas2DMode={canvas2DMode}
            onSelect2DMode={(m) => setCanvas2DMode(m)}
            activeShaderPreset={activeShaderPreset}
            onSelectShaderPreset={(sp) => setActiveShaderPreset(sp)}
            showModeSwitch={false}
          />
        </div>
      )}

      {/* Audio latency chip + renderer stats — the R3F probe only runs
          in 3D mode, so FPS telemetry lives in the canvas stats stack
          (RenderStatsBadge). The full five-row latency card moved to
          the inspector's Tuning tab: on stage it grew to ~385px and
          overlapped the BuilderFigure (T-VIZ-47).
          Top-left: top-right is owned by mode chrome (ShaderHud in FX
          mode) — passive telemetry belongs on the free corner.
          pointer-events-none, so it can never swallow a control. */}
      <div className="absolute top-3 left-3 z-40 pointer-events-none max-w-xs viz-latency-panel">
        <AudioLatencyCard audioCtxRef={audioCtxRef} variant="chip" />
        {vizMode === "3d" && rendererReady && (
          <div className="viz-stats-stack">
            <div className="viz-backend-badge">{rendererBackend}</div>
            {renderStats && <RenderStatsBadge stats={renderStats} />}
          </div>
        )}
      </div>
    </>
  );
}
