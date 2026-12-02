/**
 * VizInspectorPanels — the tabbed inspector drawer and its five panels.
 *
 * Extracted from Visualizer.tsx (T-VIZ-60 slice 2). Renders VizInspector
 * with the scene / tuning / mixer / eq / ai panel content wired to the
 * visualizer's state. All panels stay mounted while the drawer is open so
 * mixer/audio-graph state survives tab switches; the drawer unmounts when
 * closed, which also gates RemixPanel's probes.
 */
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
  return (
    <VizInspector
      open={open}
      tab={activeTab}
      onTabChange={onTabChange}
      trackLoaded={!!currentFilename}
      panels={{
        scene: (
          <>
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
          </>
        ),
        tuning: (
          <>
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
          </>
        ),
        mixer: simple
          ? undefined
          : (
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
            ),
        eq: simple
          ? undefined
          : currentFilename ? <EqualizerPanel title="Master EQ" eqRef={props.eqRef} /> : null,
        ai: simple
          ? undefined
          : (
              <div className="viz-inspector-ai">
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
            ),
      }}
    />
  );
}
