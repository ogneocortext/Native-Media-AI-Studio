/**
 * useVisualPresets &mdash; preset application and AI enrichment.
 *
 * Extracted from Visualizer.tsx (T-VIZ-12). Owns everything that happens
 * when a preset is chosen or generated:
 *
 * - `handleGenrePresetSelect` — reactivity genre preset (manual only;
 *   track picks never touch reactivity, T-VIZ-69),
 * - `applyPreset` — applies a VisualPreset to vizParams/bg/mesh/style,
 *   track-aware multipliers, postfx clamping and kinetic mapping,
 *   never mutating the shared catalog,
 * - `handleVisualPresetSelect` / `handlePresetLoaded` — catalog preset
 *   selection; a manual pick on a loaded track is remembered as that
 *   track's look (trackLookMemory) and restored on later picks,
 * - `handleApplyTrackLook` — applies a track's tuned profile when the
 *   user accepts the stage offer, and remembers it for that track,
 * - `handleClearPreset` — resets to defaults,
 * - `handleEnhanceWithAI` — Ollama-backed preset generation from the
 *   current track's analysis.
 *
 * Zero behavior change.
 */
import { useCallback } from "react";
import { showToast } from "../../utils/toast";
import { cleanTrackName, clampNum } from "./visualizerHelpers";
import { getVisualizationForTrack } from "./trackConceptAnalyzer";
import type { AudioAnalysisData, VizParams } from "./types";
import { DEFAULT_VIZ_PARAMS } from "./types";
import type { ReactivityGenrePreset } from "./reactivityGenrePresets";
import type { VisualizationStyle } from "./trackConceptAnalyzer";
import {
  trackVisualProfiles,
  buildTunedPreset,
  type TrackVisualProfile,
} from "./trackVisualProfiles";
import { rememberTrackLook, forgetTrackLook } from "./trackLookMemory";
import type {
  AudioReactivityConfig,
  ColorTheme,
  LyricAnimationConfig,
  PostProcessingConfig,
  VisualPreset,
  VisualizerConfig,
} from "./aiPresetCatalog";
import { visualPresets, type VisualPreset as TrackVisualPreset } from "./visualPresets";
import { toVisualPreset } from "./visualizerHelpers";
import type { VisualizerStateSetters } from "./useVisualizerState";

export interface UseVisualPresetsOptions {
  state: {
    currentFilename: string | null;
    currentAnalysisData: AudioAnalysisData | null;
    csvContent: string;
    aiEnhancing: boolean;
  };
  setters: Pick<
    VisualizerStateSetters,
    | "setActiveGenrePresetId"
    | "setReactivityTriad"
    | "setFrequencyFocus"
    | "setReactivityGain"
    | "setActiveVisualPresetId"
    | "setVizParams"
    | "setBgColor"
    | "setMeshColor"
    | "setVisualizationStyle"
    | "setKineticPreset"
    | "setLoadedPreset"
    | "setAiEnhancing"
    | "setError"
    | "setTrackLookOffer"
  >;
  refs: {
    vizParamsRef: React.MutableRefObject<VizParams>;
  };
}

/**
 * `toVisualPreset()` only validates `name` — AI-generated and hand-loaded
 * presets may omit or mistype every nested section. This view types the
 * fields `applyPreset` actually reads as optional/partial so the runtime
 * guards stay honest instead of casting to `any`.
 */
interface LoosePresetView {
  visualizer?: Partial<VisualizerConfig> & { style?: string };
  theme?: Partial<ColorTheme>;
  postfx?: Partial<PostProcessingConfig> & { vignette?: number };
  lyrics?: Partial<LyricAnimationConfig> & { style?: string };
  audioReactivity?: AudioReactivityConfig;
  camera?: VisualPreset["camera"];
}

// Function-typed properties so destructuring can't trip unbound-method.
export interface UseVisualPresetsResult {
  handleGenrePresetSelect: (preset: ReactivityGenrePreset) => void;
  applyPreset: (preset: VisualPreset, trackAnalysis?: AudioAnalysisData | null) => void;
  handleVisualPresetSelect: (presetId: string) => void;
  handleApplyTrackLook: (profileId: string) => void;
  handlePresetLoaded: (preset: VisualPreset) => void;
  handleClearPreset: () => void;
  handleEnhanceWithAI: () => Promise<void>;
}

export function useVisualPresets({
  state,
  setters,
  refs,
}: UseVisualPresetsOptions): UseVisualPresetsResult {
  const { currentFilename, currentAnalysisData, csvContent, aiEnhancing } = state;
  const {
    setActiveGenrePresetId,
    setReactivityTriad,
    setFrequencyFocus,
    setReactivityGain,
    setActiveVisualPresetId,
    setVizParams,
    setBgColor,
    setMeshColor,
    setVisualizationStyle,
    setKineticPreset,
    setLoadedPreset,
    setAiEnhancing,
    setError,
    setTrackLookOffer,
  } = setters;
  const { vizParamsRef } = refs;

  // Plan 2.3 — genre reactivity presets: manual selection only. Track
  // picks used to auto-apply these from the track name; that whole
  // auto-apply chain was removed in T-VIZ-69.
  const handleGenrePresetSelect = useCallback((preset: ReactivityGenrePreset) => {
    setReactivityTriad(preset.triad);
    setFrequencyFocus(preset.focus);
    setReactivityGain(preset.gain);
    setActiveGenrePresetId(preset.id);
  }, []);

  // Apply preset callback - defined early because handlePresetLoaded depends on it.
  // Never mutates the input preset: shared catalog entries (visualPresets) and
  // state-held objects must not absorb per-track alignment data.
  const applyPreset = useCallback(
    (preset: VisualPreset, trackAnalysis?: AudioAnalysisData | null) => {
      const incoming = toVisualPreset(preset);
      if (!incoming) {
        showToast("Ignoring malformed preset (missing name)", "warning");
        return;
      }

      // VisualPreset is assignable to the looser view — no cast needed.
      const loose: LoosePresetView = incoming;

      // Map visualizer style → VisualizationStyle (expanded mapping)
      const styleMap: Record<string, VisualizationStyle> = {
        particles: "particles",
        waveform: "waveform",
        pulse: "pulse",
        bars: "synthwave",
        galaxy: "cosmic",
        terrain: "ocean",
        fire: "inferno",
        glitch: "storm",
        neon: "synthwave",
        spiral: "geometric",
        vortex: "geometric",
        fractal: "fractal",
        rings: "pulse",
        terrain3d: "waveform",
        embers: "inferno",
        shockwave: "storm",
      };
      const vizStyle = loose.visualizer?.style;
      // Record lookups can really miss — widen the expression itself so
      // the existence check below isn't narrowed away by the initializer.
      const mappedStyle = vizStyle
        ? (styleMap[vizStyle] as VisualizationStyle | undefined)
        : undefined;
      if (mappedStyle) {
        setVisualizationStyle(mappedStyle);
      }

      // Apply theme colors
      const theme = loose.theme;
      if (theme?.background) setBgColor(theme.background);
      if (theme?.primary) setMeshColor(theme.primary);

      // Compute track-aware multipliers
      const bpm = trackAnalysis?.tempo_bpm ?? 120;
      const energyAvg = trackAnalysis?.energy_curve.length
        ? trackAnalysis.energy_curve.reduce((a, b) => a + b, 0) / trackAnalysis.energy_curve.length
        : 0.5;
      const duration = trackAnalysis?.duration_seconds ?? 240;
      const bpmFactor = bpm / 120;
      const energyFactor = 0.5 + energyAvg;

      // Apply postfx simulation via fog and light intensity
      const postfx = loose.postfx ?? {};
      const bloomIntensity = clampNum(postfx.bloom, 0, 1, 0);
      // Accept both `vignette` (built-in catalog) and `vignetteStrength` (AI-generated presets)
      const vignetteStrength = clampNum(postfx.vignette ?? postfx.vignetteStrength, 0, 1, 0);
      const glitchAmount = clampNum(postfx.glitch, 0, 1, 0);

      // Apply visualizer params with track alignment + postfx (all numerics clamped —
      // AI-generated presets are unvalidated backend output and previously could yield
      // NaN particle counts or scene-killing extremes).
      setVizParams((prev) => ({
        ...prev,
        particleCount: Math.round(
          clampNum(
            loose.visualizer?.particleCount ?? prev.particleCount,
            50,
            2000,
            prev.particleCount,
          ) * clampNum(energyFactor, 0.5, 1.5, 1),
        ),
        scale: clampNum(loose.visualizer?.scale ?? prev.scale, 0.1, 5, prev.scale),
        glowIntensity: loose.visualizer?.glow
          ? Math.min(1.0, 0.8 * energyFactor + bloomIntensity * 0.2)
          : 0.2,
        rotationSpeed: clampNum((loose.visualizer?.rotation ? 1.0 : 0.0) * bpmFactor, -5, 5, 0),
        colorShift: clampNum(
          loose.visualizer?.intensity ?? prev.colorShift,
          0,
          3,
          prev.colorShift,
        ),
        lerpSpeed: clampNum(0.35 / bpmFactor, 0.05, 2, prev.lerpSpeed),
        matchTrack: !!trackAnalysis,
        lightIntensity: clampNum(
          0.8 + bloomIntensity * 0.4 - vignetteStrength * 0.2,
          0.2,
          3,
          prev.lightIntensity,
        ),
        fogDensity: clampNum(vignetteStrength * 0.02, 0, 0.1, prev.fogDensity),
        fogEnabled: vignetteStrength > 0.3,
        // T-VIZ-73 — theme.secondary drives scene ambient light; text/accent/glow
        // ride on loadedPreset.theme for DOM overlays (KineticLyricOverlay).
        ambientColor: theme?.secondary ?? prev.ambientColor,
        postfx: {
          bloom: bloomIntensity,
          vignette: vignetteStrength,
          glitch: glitchAmount,
          // T-VIZ-73 — the rest of the generated postfx block now reaches
          // the render chain instead of being dropped.
          bloomRadius: clampNum(postfx.bloomRadius, 0, 1, 0.55),
          bloomThreshold: clampNum(postfx.bloomThreshold, 0, 1, 0.85),
          chromaticAberration: clampNum(postfx.chromaticAberration, 0, 0.02, 0),
          filmGrain: clampNum(postfx.filmGrain, 0, 1, 0.05),
          vignetteRadius: clampNum(postfx.vignetteRadius, 0, 3, 1),
          sharpen: clampNum(postfx.sharpen, 0, 1, 0),
        },
      }));

      // Map lyric animation style → kinetic preset
      const kineticMap: Record<string, string> = {
        glitch: "phonk",
        neon: "synthwave",
        fade: "ambient",
        bounce: "dubstep",
        typewriter: "grime",
        kinetic: "cinematic",
        shake: "phonk",
        disappear: "ambient",
      };
      const lyricStyle = loose.lyrics?.style;
      const kineticId = lyricStyle
        ? (kineticMap[lyricStyle] as string | undefined)
        : undefined;
      if (kineticId) {
        setKineticPreset(kineticId);
      }

      // Store a COPY with alignment attached — the input object is left untouched.
      setLoadedPreset({
        ...incoming,
        _trackAlignment: {
          bpm,
          energyAvg,
          duration,
          beatTimes: trackAnalysis?.beat_times,
          onsetTimes: trackAnalysis?.onset_times,
          sections: trackAnalysis?.sections,
          postfx: loose.postfx,
          audioReactivity: loose.audioReactivity,
          camera: loose.camera,
        },
      } as VisualPreset);
    },
    [],
  );

  const handleVisualPresetSelect = useCallback(
    (presetId: string) => {
      // Catalog lookup can really miss — widen so the guard stays live.
      // visualPresets.ts defines its own VisualPreset (vizParams/bgColor/…),
      // distinct from the aiPresetCatalog VisualPreset imported above.
      const preset = visualPresets[presetId] as TrackVisualPreset | undefined;
      if (!preset) return;
      setActiveVisualPresetId(presetId);
      // Batch all visual updates together so the 3D scene sees a single
      // consistent transition instead of 5 intermediate renders.
      // Note: intentionally does NOT touch kineticPreset — visual and lyric
      // presets are independent. Previously this also set kineticPreset, which
      // made the Lyric Animation list light up a *different* name (e.g.
      // visual "Trap Metal" -> lyric "Dubstep Impact") and looked like
      // "multiple presets selected automatically".
      // Also does NOT touch vizMode: applying a look never moves the
      // user's mode (T-VIZ-69 — the old forced switch to "3d" was the
      // same auto-decide behavior as the track-pick mode snap).
      setVizParams({ ...DEFAULT_VIZ_PARAMS, ...preset.vizParams });
      setBgColor(preset.bgColor);
      setMeshColor(preset.meshColor);
      setVisualizationStyle(preset.visualizationStyle);
      // Remember the pick as this track's look: the next time the
      // track is selected, the look is restored as part of the pick.
      if (currentFilename) {
        rememberTrackLook(currentFilename, { kind: "preset", presetId });
      }
    },
    [currentFilename],
  );

  // Accept the stage's tuned-profile offer (T-VIZ-69): apply the tuned
  // bundle in one batch, remember it as this track's look, and clear
  // the offer. This is the ONLY path that applies a tuned profile —
  // track selection itself never does.
  const handleApplyTrackLook = useCallback(
    (profileId: string) => {
      const profile = trackVisualProfiles[profileId] as TrackVisualProfile | undefined;
      const base = profile
        ? (visualPresets[profile.basePresetId] as TrackVisualPreset | undefined)
        : undefined;
      setTrackLookOffer(null);
      if (!profile || !base) return;
      const preset = buildTunedPreset(profile);
      setKineticPreset(preset.kineticPreset);
      setVizParams({ ...DEFAULT_VIZ_PARAMS, ...preset.vizParams });
      setBgColor(preset.bgColor);
      setMeshColor(preset.meshColor);
      setVisualizationStyle(preset.visualizationStyle);
      setActiveVisualPresetId(profile.basePresetId);
      if (currentFilename) {
        rememberTrackLook(currentFilename, { kind: "tuned", profileId });
      }
      showToast(`Applied tuned visuals for "${profile.title}"`, "success");
    },
    [currentFilename],
  );

  const handlePresetLoaded = useCallback(
    (preset: VisualPreset) => {
      // Pass current track analysis so preset aligns to loaded track
      applyPreset(preset, currentAnalysisData);
    },
    [applyPreset, currentAnalysisData],
  );

  const handleClearPreset = useCallback(() => {
    setLoadedPreset(null);
    setVizParams(DEFAULT_VIZ_PARAMS);
    setBgColor("#050505");
    setMeshColor("#6366f1");
    setKineticPreset("cinematic");
    // Clearing is also a decision about this track: forget its
    // remembered look so the next pick doesn't resurrect it.
    if (currentFilename) forgetTrackLook(currentFilename);
  }, [currentFilename]);

  const handleEnhanceWithAI = useCallback(async () => {
    if (!currentAnalysisData || aiEnhancing) return;
    setAiEnhancing(true);
    setError(null);
    try {
      const cleanName = cleanTrackName(currentFilename ?? "") || "track";
      const concept = csvContent ? getVisualizationForTrack(cleanName, csvContent) : null;
      // TrackConcept has no `visualConcept` field — the old `as any` chain
      // could never reach it, so `prompt ?? cleanName` is the same result.
      const desc = concept?.prompt ?? cleanName;
      const genre = concept?.genre.join(", ") ?? "";
      const energy = currentAnalysisData.energy_curve.length
        ? currentAnalysisData.energy_curve.reduce((a, b) => a + b, 0) /
          currentAnalysisData.energy_curve.length
        : 0.5;
      // Dynamic import keeps Ollama out of the critical module graph.
      const { generateVisualizerPreset } = await import("../../services/api");
      const res = await generateVisualizerPreset(
        `${desc} — ${genre} — mood: ${concept?.mood.join(", ") ?? "auto"}`.trim(),
        undefined,
        0.7,
        {
          bpm: currentAnalysisData.tempo_bpm
            ? Math.round(currentAnalysisData.tempo_bpm)
            : undefined,
          energy,
          duration_seconds: currentAnalysisData.duration_seconds,
          genre,
        },
      );
      const preset = toVisualPreset(res.preset);
      if (preset) {
        const beforeCount = vizParamsRef.current.particleCount;
        applyPreset(preset, currentAnalysisData);
        showToast(
          `AI applied: "${preset.name}" (was ${beforeCount} particles → ${
            (preset.visualizer as Partial<VisualizerConfig> | undefined)?.particleCount ?? "?"
          })`,
          "success",
        );
      } else {
        setError("AI returned an unusable preset — try again");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "AI enrichment failed — check Ollama is running");
    } finally {
      setAiEnhancing(false);
    }
  }, [currentAnalysisData, currentFilename, csvContent, aiEnhancing]);

  return {
    handleGenrePresetSelect,
    applyPreset,
    handleVisualPresetSelect,
    handleApplyTrackLook,
    handlePresetLoaded,
    handleClearPreset,
    handleEnhanceWithAI,
  };
}
