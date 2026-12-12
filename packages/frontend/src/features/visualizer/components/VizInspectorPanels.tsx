/**
 * VizInspectorPanels — the tabbed inspector drawer and its five panels.
 *
 * Extracted from Visualizer.tsx (T-VIZ-60 slice 2). Renders VizInspector
 * with the scene / tuning / mixer / eq / ai panel content wired to the
 * visualizer's state. All panels stay mounted while the drawer is open so
 * mixer/audio-graph state survives tab switches; the drawer unmounts when
 * closed, which also gates RemixPanel's probes.
 */
import { useState } from "react";
import type { Dispatch, RefObject, SetStateAction } from "react";
import { VizInspector, type VizInspectorTab } from "./VizInspector";
import { StylePicker } from "./StylePicker";
import { SettingsPanel } from "./SettingsPanel";
import { AudioLatencyCard } from "../../../components/AudioLatencyCard";
import { ReactivityHUD } from "./ReactivityHUD";
import { VizMixerTab } from "./VizMixerTab";
import { EqualizerPanel } from "./EqualizerPanel";
import { PresetFileUpload } from "./PresetFileUpload";
import { AIVisualizerPrompt } from "./AIVisualizerPrompt";
import type { StemName } from "./StemMixer";
import type { EQHandle } from "../useAudioGraph";
import type { AudioAnalysisData, AudioData, VizParams } from "../types";
import type { PerceptualScale } from "../perceptualScales";
import type { VisualizationStyle } from "../trackConceptAnalyzer";
import type { ReactivityTriad } from "../audioReactivityProcessor";
import type { ReactivityGenrePreset } from "../reactivityGenrePresets";
import type { VisualPreset } from "../aiPresetCatalog";
import type { VizMode } from "../visualizerHelpers";

type Setter<T> = Dispatch<SetStateAction<T>>;

interface VizInspectorPanelsProps {
  open: boolean;
  tab: VizInspectorTab;
  onTabChange: (tab: VizInspectorTab) => void;
  currentFilename: string | null;
  currentAnalysisData: AudioAnalysisData | null;
  deriveTrackMeta: (
    analysis: AudioAnalysisData | null,
  ) => { bpm?: number; energy?: number; duration_seconds?: number } | null;
  // Scene tab
  visualizationStyle: VisualizationStyle;
  setVisualizationStyle: Setter<VisualizationStyle>;
  vizParams: VizParams;
  setVizParams: Setter<VizParams>;
  bgColor: string;
  setBgColor: Setter<string>;
  meshColor: string;
  setMeshColor: Setter<string>;
  demoEnabled: boolean;
  setDemoEnabled: Setter<boolean>;
  kineticPreset: string;
  setKineticPreset: Setter<string>;
  vizMode: VizMode;
  setVizMode: Setter<VizMode>;
  /** "simple" hides Mixer / EQ / AI panels. */
  vizComplexity: "simple" | "pro";
  setVizComplexity: Setter<"simple" | "pro">;
  activeVisualPresetId: string | null;
  handleVisualPresetSelect: (presetId: string) => void;
  perceptualScale: PerceptualScale | undefined;
  setPerceptualScale: Setter<PerceptualScale | undefined>;
  // Tuning tab
  audioCtxRef: RefObject<AudioContext | null>;
  liveAudioData: AudioData;
  isPlaying: boolean;
  reactivityGain: number;
  setReactivityGain: Setter<number>;
  frequencyFocus: "balanced" | "bass" | "mid" | "treble";
  setFrequencyFocus: Setter<"balanced" | "bass" | "mid" | "treble">;
  reactivityTriad: ReactivityTriad;
  setReactivityTriad: Setter<ReactivityTriad>;
  activeGenrePresetId: string | null;
  setActiveGenrePresetId: Setter<string | null>;
  handleGenrePresetSelect: (preset: ReactivityGenrePreset) => void;
  // Mixer tab
  useProMixer: boolean;
  setUseProMixer: Setter<boolean>;
  proMixerStems: Record<StemName, string> | null;
  setStemsMixerState: Setter<{
    muted: Record<StemName, boolean>;
    volumes: Record<StemName, number>;
  } | null>;
  audioElRef: RefObject<HTMLAudioElement | null>;
  mainGainRef: RefObject<GainNode | null>;
  eqRef: RefObject<EQHandle | null>;
  openRemixStudio: () => void;
  // AI tab
  loadedPreset: VisualPreset | null;
  handlePresetLoaded: (preset: VisualPreset) => void;
  handleClearPreset: () => void;
}

export function VizInspectorPanels(props: VizInspectorPanelsProps) {
  const {
    open,
    tab,
    onTabChange,
    currentFilename,
    currentAnalysisData,
    deriveTrackMeta,
    vizComplexity,
  } = props;
  // Simple mode keeps only Scene + Tuning; hide Mixer / EQ / AI.
  const simple = vizComplexity === "simple";
  const availableTabs: VizInspectorTab[] = simple
    ? ["scene", "tuning"]
    : ["scene", "tuning", "mixer", "eq", "ai"];
  // If the user's current tab is hidden in simple mode, fall back to Scene.
  const activeTab = simple && !availableTabs.includes(tab) ? "scene" : tab;

  // Collapsed state per panel key
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({
    scene: false,
    tuning: false,
    mixer: false,
    eq: false,
    ai: false,
  });
  const togglePanel = (key: string) => {
    setCollapsed((c) => ({ ...c, [key]: !c[key] }));
  };
  const isCollapsed = (key: string) => collapsed[key] ?? false;

  return (
    <VizInspector
      open={open}
      tab={activeTab}
      onTabChange={onTabChange}
      trackLoaded={!!currentFilename}
      panels={{
        scene: (
          <div className="viz-panel-group">
            <div className="viz-panel">
              <div
                className="viz-panel-header"
                onClick={() => togglePanel("scene")}
              >
                <span className="viz-panel-header-label">Scene</span>
              </div>
              <div
                className={`viz-panel-content ${isCollapsed("scene") ? "viz-panel-collapsed" : ""}`}
              >
                <StylePicker active={props.visualizationStyle} onChange={props.setVisualizationStyle} />
                <SettingsPanel
                  params={props.vizParams}
                  onChange={props.setVizParams}
                  bgColor={props.bgColor}
                  meshColor={props.meshColor}
                  onBgChange={props.setBgColor}
                  onMeshChange={props.setMeshColor}
                  demoEnabled={props.demoEnabled}
                  onDemoToggle={props.setDemoEnabled}
                  kineticPreset={props.kineticPreset}
                  onKineticPresetChange={props.setKineticPreset}
                  visualizationStyle={props.visualizationStyle}
                  onVisualizationStyleChange={props.setVisualizationStyle}
                  vizMode={props.vizMode}
                  onVizModeChange={props.setVizMode}
                  activeVisualPresetId={props.activeVisualPresetId}
                  onVisualPresetSelect={props.handleVisualPresetSelect}
                  perceptualScale={props.perceptualScale}
                  onPerceptualScaleChange={props.setPerceptualScale}
                />
              </div>
            </div>
          </div>
        ),
        tuning: (
          <div className="viz-panel-group">
            <div className="viz-panel viz-panel--active">
              <div
                className="viz-panel-header"
                onClick={() => togglePanel("tuning")}
              >
                <span className="viz-panel-header-label">Reactivity Tuning</span>
              </div>
              <div
                className={`viz-panel-content ${isCollapsed("tuning") ? "viz-panel-collapsed" : ""}`}
              >
                <AudioLatencyCard audioCtxRef={props.audioCtxRef} />
                <ReactivityHUD
                  audioData={props.liveAudioData}
                  isPlaying={props.isPlaying}
                  gain={props.reactivityGain}
                  onGainChange={props.setReactivityGain}
                  frequencyFocus={props.frequencyFocus}
                  onFrequencyFocusChange={props.setFrequencyFocus}
                  triad={props.reactivityTriad}
                  onTriadChange={props.setReactivityTriad}
                  activeGenrePresetId={props.activeGenrePresetId}
                  onGenrePresetSelect={props.handleGenrePresetSelect}
                  vizMode={props.vizMode}
                />
              </div>
            </div>
          </div>
        ),
        mixer: simple
          ? undefined
          : (
              <div className="viz-panel-group">
                <div className="viz-panel">
                  <div
                    className="viz-panel-header"
                    onClick={() => togglePanel("mixer")}
                  >
                    <span className="viz-panel-header-label">Stem Mixer</span>
                  </div>
                  <div
                    className={`viz-panel-content ${isCollapsed("mixer") ? "viz-panel-collapsed" : ""}`}
                  >
                    <VizMixerTab
                      useProMixer={props.useProMixer}
                      onToggleProMixer={() => props.setUseProMixer((v) => !v)}
                      proMixerStems={props.proMixerStems}
                      currentFilename={currentFilename}
                      audioCtx={props.audioCtxRef.current}
                      onMixerStateChange={props.setStemsMixerState}
                      audioElRef={props.audioElRef}
                      mainGainRef={props.mainGainRef}
                      onOpenRemixStudio={props.openRemixStudio}
                    />
                  </div>
                </div>
              </div>
            ),
        eq: simple
          ? undefined
          : currentFilename ? (
              <div className="viz-panel-group">
                <div className="viz-panel">
                  <div
                    className="viz-panel-header"
                    onClick={() => togglePanel("eq")}
                  >
                    <span className="viz-panel-header-label">Master EQ</span>
                  </div>
                  <div
                    className={`viz-panel-content ${isCollapsed("eq") ? "viz-panel-collapsed" : ""}`}
                  >
                    <EqualizerPanel
                      key={props.currentFilename}
                      title="Master EQ"
                      eqRef={props.eqRef}
                    />
                  </div>
                </div>
              </div>
            ) : null,
        ai: simple
          ? undefined
          : (
              <div className="viz-panel-group">
                <div className="viz-panel viz-glass-accent-2">
                  <div
                    className="viz-panel-header"
                    onClick={() => togglePanel("ai")}
                  >
                    <span className="viz-panel-header-label">AI Presets</span>
                  </div>
                  <div
                    className={`viz-panel-content ${isCollapsed("ai") ? "viz-panel-collapsed" : ""}`}
                  >
                    <PresetFileUpload
                      onPresetLoaded={props.handlePresetLoaded}
                      loadedPresetName={props.loadedPreset?.name ?? null}
                      onClearPreset={props.handleClearPreset}
                    />
                    <AIVisualizerPrompt
                      onApplyPreset={props.handlePresetLoaded}
                      trackMeta={deriveTrackMeta(currentAnalysisData)}
                      trackName={currentFilename ?? undefined}
                    />
                  </div>
                </div>
              </div>
            ),
      }}
    />
  );
}
