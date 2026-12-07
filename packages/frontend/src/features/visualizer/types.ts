import type React from "react";
import type { LyricLine } from "./components/LyricOverlay";
import type { PerceptualScale } from "./perceptualScales";
export type { PerceptualScale } from "./perceptualScales";

export interface AudioData {
  bass: number;
  mid: number;
  treble: number;
  overall: number;
  beat: boolean;
  peak: number;
  energy: number;
  /** Classified drum type at the last beat event, or null when no beat / indeterminate. */
  drumType: "kick" | "snare" | "hat" | null;
  /** Predicted seconds until the next beat (0 = beat happening now / no prediction). */
  nextBeatIn: number;
  /**
   * Continuous beat phase in [0, 1): 0 = on the previous beat, →1 as the next
   * beat nears (see getBeatPhase in shared/timing). Lets motion follow the
   * musical grid fluidly instead of snapping on boolean onsets. Optional —
   * producers without an analyzed grid leave it unset and consumers fall back
   * to onset pulses.
   */
  beatPhase?: number;
  /**
   * True when the current frame is on a backend-identified downbeat.
   * Lets visualizations accent bar lines without recomputing the grid.
   */
  isDownbeat?: boolean;
  /**
   * Interpolated analyzed energy at the current elapsed time (from backend
   * `energy_curve`). 0 when no analysis is available. Lets visuals modulate
   * intensity against the analyzed track energy rather than raw frequency only.
   */
  analyzedEnergy?: number;
  /**
   * Perceptual frequency band energies (ERB, Bark, Mel, etc.)
   * Array of energy values mapped to perceptual frequency bands for more
   * accurate visualization that matches human hearing perception.
   */
  perceptualBands?: number[];
  /**
   * The perceptual scale used for the current band mapping
   */
  perceptualScale?: PerceptualScale;
  /**
   * Chroma vector — 12 pitch classes (C, C♯, D … B) folded from the spectrum,
   * each in [0, 1]. Lets visualizations react to harmony/key rather than just
   * rhythm (see Deus "How music visualizers work", Oct 2026). Null when no
   * chroma analysis is available.
   */
  chroma?: number[] | null;
  /**
   * T-VIZ-16 — decaying spectral-flux onset envelope (0..1) measured on the
   * unsmoothed transient analyser. 1 on a fresh hit, ~0.5 s release.
   * Optional — producers without a transient analyser leave it unset.
   */
  onset?: number;
}

export interface StemAnalysisData {
  vocals?: {
    file: string;
    url: string;
    duration: number;
    sample_rate: number;
    rms_mean: number;
    rms_std: number;
    centroid_mean: number;
    zcr_mean: number;
    energy_curve: number[];
    energy_curve_points: number;
  };
  drums?: StemAnalysisData["vocals"];
  bass?: StemAnalysisData["vocals"];
  other?: StemAnalysisData["vocals"];
}

export interface AudioAnalysisData {
  tempo_bpm: number;
  beat_count: number;
  beat_times: number[];
  downbeat_times?: number[];
  onset_times: number[];
  energy_curve: number[];
  amplitude_envelope: number[];
  sections: { type: string; start: number; end: number; energy: number }[];
  confidence: number;
  duration_seconds: number;
  spectral_centroid?: number[];
  spectral_rolloff?: number[];
  spectral_bandwidth?: number[];
  zero_crossing_rate?: number[];
  // Per-stem visualization data (populated when stems have been separated)
  stems?: StemAnalysisData;
  // Timing contract for Remotion + AI agents
  timing_contract?: {
    filename: string;
    duration: number;
    bpm: number;
    bpmConfidence: number;
    beats: {
      time: number;
      drumType: string | null;
      energy: number;
      isDownbeat?: boolean;
      bpm?: number;
    }[];
    sections: {
      type: string;
      start: number;
      end: number;
      energy: number;
    }[];
    energyCurve: { time: number; value: number }[];
    amplitudeEnvelope: number[];
  };
  // Suggested visualization parameters for AI/agent-driven presets
  suggested_visualization?: string;
  suggested_visualization_confidence?: number;
  suggested_visualization_candidates?: { value: string; confidence: number }[];
  suggested_kinetic_preset?: string;
  suggested_kinetic_preset_confidence?: number;
  suggested_theme_seed?: string;
  suggested_theme_seed_confidence?: number;
  /** Backend-returned metadata (backend name, computed_on, analysis parameters). */
  metadata?: {
    backend?: string;
    computed_on?: string;
    duration_samples?: number;
    hop_length?: number;
    frame_length?: number;
    [key: string]: unknown;
  };
}

export interface VizParams {
  scale: number;
  scaleBoost: number;
  rotationSpeed: number;
  colorShift: number;
  glowIntensity: number;
  lerpSpeed: number;
  materialType: "standard" | "metallic" | "glass" | "neon" | "matte" | "chrome" | "holographic";
  wireframe: boolean;
  opacity: number;
  shadowEnabled: boolean;
  reflectionEnabled: boolean;
  particleCount: number;
  particleSize: number;
  lightIntensity: number;
  ambientColor: string;
  fogEnabled: boolean;
  fogDensity: number;
  showGround: boolean;
  showFloatingShapes: boolean;
  showLightRays: boolean;
  matchTrack: boolean;
  /** Post-processing effects from AI preset */
  postfx?: {
    bloom: number;
    vignette: number;
    glitch: number;
    /** T-VIZ-24 — kaleidoscope mirror pass: fold count + base intensity (0 = off) */
    kaleido?: { fold?: number; intensity?: number };
    /** AI-preset postfx fields (T-VIZ-73) — all optional, clamped at apply time */
    bloomRadius?: number;
    bloomThreshold?: number;
    chromaticAberration?: number;
    filmGrain?: number;
    vignetteRadius?: number;
    sharpen?: number;
  };
  /** Mesh color for LRC-driven section changes */
  meshColor?: string;
}

export const DEFAULT_VIZ_PARAMS: VizParams = {
  scale: 1.2,
  scaleBoost: 1.5,
  rotationSpeed: 1.0,
  colorShift: 1.0,
  glowIntensity: 0.5,
  lerpSpeed: 0.35,
  materialType: "standard",
  wireframe: false,
  opacity: 1.0,
  shadowEnabled: false,
  reflectionEnabled: false,
  particleCount: 250,
  particleSize: 0.04,
  lightIntensity: 1.2,
  ambientColor: "#1a1a2e",
  fogEnabled: false,
  fogDensity: 0.02,
  showGround: true,
  showFloatingShapes: true,
  showLightRays: false,
  matchTrack: false,
};

export interface VisualizerSceneProps {
  analyserRef: React.MutableRefObject<AnalyserNode | null>;
  /** T-VIZ-16 — unsmoothed analyser twin for the onset/transient path. */
  transientRef?: React.MutableRefObject<AnalyserNode | null>;
  isPlaying: boolean;
  isPaused: boolean;
  demoEnabled: boolean;
  demoBpm: number;
  onAudioData?: (data: AudioData) => void;
  visualizationStyle: string;
  vizParams: VizParams;
  bgColor?: string;
  meshColor?: string;
  analysisData?: AudioAnalysisData | null;
  audioElapsedRef?: React.MutableRefObject<number>;
  sceneFrozen?: boolean;
  /** LRC lyric data for phrase-synchronized visuals */
  lyrics?: LyricLine[];
  /** Current LRC sync state — full data for 3D reactivity */
  lrcSync?: {
    currentSection: string;
    sectionProgress: number;
    isPhraseStart: boolean;
    lineProgress: number;
    currentLine: LyricLine | null;
    nextLine: LyricLine | null;
    timeToNextPhrase: number;
    currentIndex: number;
    totalLines: number;
  } | null;
  /** Respect OS/user reduced-motion preference — reduces auto-rotation and bloom intensity. */
  prefersReducedMotion?: boolean;
  /** Perceptual frequency scale for audio analysis */
  perceptualScale?: PerceptualScale;
  /**
   * Per-stem visualization data (from backend /api/audio/stems-analysis/{file}).
   * When provided, visuals can map stems to independent visual channels.
   */
  stems?: StemAnalysisData;
  /**
   * Latency-compensated audio clock sampler (see audioTiming.ts).
   * When provided, frame-critical consumers use this instead of `audioElapsedRef`
   * to avoid stale reads from the parent rAF loop.
   */
  sampleAudio?: () => number;
}
