/**
 * VizTestPanel — the __VIZ_TEST__ debug panel.
 *
 * Extracted from Visualizer.tsx (T-VIZ-60 slice 4). Track/mode pickers plus
 * a JSON dump of the live visualizer state, toggled by the test harness.
 * Holds no state of its own.
 */
import type { MutableRefObject } from "react";
import {
  CANVAS_2D_MODES,
  CANVAS_2D_MODE_LABELS,
  audioRefForFile,
  optionLabelForFile,
  type Canvas2DMode,
  type LibraryFile,
  type VizMode,
} from "../visualizerHelpers";
import type { useVisualizerState } from "../useVisualizerState";
import type { AudioData } from "../types";

type VizState = ReturnType<typeof useVisualizerState>;

interface VizTestPanelProps {
  showTestPanel: boolean;
  currentFilename: VizState["currentFilename"];
  libraryFiles: LibraryFile[];
  trackMetadata: VizState["trackMetadata"];
  analysisData: VizState["analysisData"];
  vizMode: VizMode;
  setVizMode: VizState["setVizMode"];
  userPickedVizModeRef: MutableRefObject<boolean>;
  canvas2DMode: Canvas2DMode;
  setCanvas2DMode: VizState["setCanvas2DMode"];
  setShowTestPanel: VizState["setShowTestPanel"];
  isPlaying: VizState["isPlaying"];
  liveAudioData: AudioData;
  visualizationStyle: VizState["visualizationStyle"];
  kineticPreset: VizState["kineticPreset"];
  loadedPreset: VizState["loadedPreset"];
  handleSelectLibraryTrack: (fileRef: string) => Promise<void>;
}

export function VizTestPanel({
  showTestPanel,
  currentFilename,
  libraryFiles,
  trackMetadata,
  analysisData,
  vizMode,
  setVizMode,
  userPickedVizModeRef,
  canvas2DMode,
  setCanvas2DMode,
  setShowTestPanel,
  isPlaying,
  liveAudioData,
  visualizationStyle,
  kineticPreset,
  loadedPreset,
  handleSelectLibraryTrack,
}: VizTestPanelProps) {
  if (!showTestPanel) return null;
  return (
    <div className="viz-test-panel">
      <div className="viz-test-panel-row">
        <label>
          Track
          <select
            aria-label="Select track"
            onChange={(e) => {
              void handleSelectLibraryTrack(e.target.value);
            }}
            value={currentFilename ?? ""}
          >
            <option value="" disabled>
              Select a track...
            </option>
            {libraryFiles.map((f) => {
              const ref = audioRefForFile(f);
              // Record lookups can really miss — annotate so the
              // conditional badges below stay meaningful.
              const meta = trackMetadata[ref] as { bpm?: number } | undefined;
              const hasAnalysis = (analysisData[ref] as unknown) != null;
              return (
                <option key={ref} value={ref}>
                  {optionLabelForFile(f)}
                  {meta?.bpm ? ` (${meta.bpm} BPM)` : ""}
                  {hasAnalysis ? " ✓" : ""}
                </option>
              );
            })}
          </select>
        </label>
        <label>
          Mode
          <select
            aria-label="Visualization mode"
            value={vizMode}
            onChange={(e) => {
              userPickedVizModeRef.current = true;
              setVizMode(e.target.value as VizMode);
            }}
          >
            <option value="shader">FX</option>
            <option value="2d">2D</option>
            <option value="3d">3D</option>
          </select>
        </label>
        {vizMode === "2d" && (
          <label>
            2D Mode
            <select
              aria-label="2D canvas mode"
              value={canvas2DMode}
              onChange={(e) => setCanvas2DMode(e.target.value as Canvas2DMode)}
            >
              {CANVAS_2D_MODES.map((m) => (
                <option key={m} value={m}>
                  {CANVAS_2D_MODE_LABELS[m]}
                </option>
              ))}
            </select>
          </label>
        )}
        <button onClick={() => setShowTestPanel(false)}>Close</button>
      </div>
      <pre className="viz-test-state">
        {JSON.stringify(
          {
            vizMode,
            canvas2DMode,
            currentFilename,
            isPlaying,
            liveAudioData,
            visualizationStyle,
            kineticPreset,
            loadedPreset: loadedPreset?.name ?? null,
          },
          null,
          2,
        )}
      </pre>
    </div>
  );
}
