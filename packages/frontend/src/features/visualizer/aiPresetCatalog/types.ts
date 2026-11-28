/**
 * aiPresetCatalog/types — preset shapes and factory defaults.
 * See index.ts for the module map.
 */
import type { TimingHint } from "../../../shared/timing";

// =============================================================================
// Color Theme
// =============================================================================

export interface ColorTheme {
  primary: string;
  secondary: string;
  accent: string;
  background: string;
  text: string;
  glow: string;
}

export const DEFAULT_COLOR_THEME: ColorTheme = {
  primary: "#c084fc",
  secondary: "#60a5fa",
  accent: "#f472b6",
  background: "#0a0a0a",
  text: "#e0e0e0",
  glow: "#c084fc",
};

// =============================================================================
// Visualizer Config
// =============================================================================

export interface VisualizerConfig {
  style: "particles" | "waveform" | "pulse" | "bars" | "galaxy" | "terrain";
  colors: "neon" | "fire" | "ocean" | "forest" | "sunset" | "monochrome" | "custom";
  intensity: number;
  particleCount: number;
  speed: number;
  scale: number;
  glow: boolean;
  rotation: boolean;
}

export const DEFAULT_VISUALIZER_CONFIG: VisualizerConfig = {
  style: "particles",
  colors: "neon",
  intensity: 0.8,
  particleCount: 100,
  speed: 1.0,
  scale: 1.0,
  glow: true,
  rotation: true,
};

// =============================================================================
// Camera Keyframes
// =============================================================================

export interface CameraKeyframe {
  at: number; // time in seconds
  position: [number, number, number];
  target: [number, number, number];
  easing?: "linear" | "easeIn" | "easeOut" | "easeInOut";
}

export const DEFAULT_CAMERA_KEYFRAMES: CameraKeyframe[] = [
  { at: 0, position: [0, 2, 5], target: [0, 0, 0], easing: "easeInOut" },
];

// =============================================================================
// Post-Processing
// =============================================================================

export interface PostProcessingConfig {
  bloom: number;
  bloomRadius: number;
  bloomThreshold: number;
  chromaticAberration: number;
  filmGrain: number;
  vignetteRadius: number;
  vignetteStrength: number;
  glitch: number;
  sharpen: number;
}

export const DEFAULT_POST_PROCESSING: PostProcessingConfig = {
  bloom: 0.8,
  bloomRadius: 0.4,
  bloomThreshold: 0.85,
  chromaticAberration: 0,
  filmGrain: 0.1,
  vignetteRadius: 1.0,
  vignetteStrength: 0.4,
  glitch: 0,
  sharpen: 0,
};

// =============================================================================
// Lyric Animation
// =============================================================================

export interface LyricAnimationConfig {
  style: "kinetic" | "fade" | "typewriter" | "glitch" | "neon" | "bounce";
  glowIntensity: number;
  fontSize: number;
  fontWeight: number;
  letterSpacing: number;
  beatReact: boolean;
  enterAnimation: string;
  exitAnimation: string;
}

export const DEFAULT_LYRIC_ANIMATION: LyricAnimationConfig = {
  style: "kinetic",
  glowIntensity: 0.7,
  fontSize: 48,
  fontWeight: 700,
  letterSpacing: 0.02,
  beatReact: true,
  enterAnimation: "fadeInUp",
  exitAnimation: "fadeOut",
};

// =============================================================================
// Audio Reactivity
// =============================================================================

export interface AudioReactivityConfig {
  bass: "none" | "scale" | "glow" | "shake" | "pulse" | "zoom";
  mid: "none" | "scale" | "glow" | "shake" | "pulse" | "zoom";
  treble: "none" | "scale" | "glow" | "shake" | "pulse" | "zoom";
  beat: "none" | "pulse" | "shake" | "flash" | "zoom";
  beatDecay: number;
  smoothing: number;
}

export const DEFAULT_AUDIO_REACTIVITY: AudioReactivityConfig = {
  bass: "scale",
  mid: "glow",
  treble: "pulse",
  beat: "pulse",
  beatDecay: 0.5,
  smoothing: 0.8,
};

// =============================================================================
// Beat Marker Config
// =============================================================================

export interface BeatMarkerConfig {
  color: string;
  icon: string;
  behavior: "pulse" | "flash" | "shake" | "none";
  size: number;
}

export const DEFAULT_BEAT_MARKERS: Record<string, BeatMarkerConfig> = {
  beat: { color: "#c084fc", icon: "circle", behavior: "pulse", size: 1.0 },
  drop: { color: "#f472b6", icon: "diamond", behavior: "flash", size: 1.2 },
  break: { color: "#f59e0b", icon: "square", behavior: "shake", size: 0.8 },
  transition: { color: "#60a5fa", icon: "triangle", behavior: "flash", size: 1.0 },
};

// =============================================================================
// Complete Visual Preset
// =============================================================================

export interface VisualPreset {
  version: string;
  id: string;
  name: string;
  description: string;
  tags: string[];

  theme: ColorTheme;
  visualizer: VisualizerConfig;
  camera: {
    keyframes: CameraKeyframe[];
    mode: "orbit" | "fixed" | "flythrough" | "handheld";
    fov: number;
  };
  postfx: PostProcessingConfig;
  lyrics: LyricAnimationConfig;
  audioReactivity: AudioReactivityConfig;
  beatMarkers: Record<string, BeatMarkerConfig>;

  // Per-section overrides
  sections?: Record<
    string,
    {
      theme?: Partial<ColorTheme>;
      visualizer?: Partial<VisualizerConfig>;
      postfx?: Partial<PostProcessingConfig>;
    }
  >;

  /** AI-generated timing hints for Remotion / agent-driven animations */
  timingHints?: TimingHint[];
}

export const DEFAULT_VISUAL_PRESET: VisualPreset = {
  version: "1.0",
  id: "default",
  name: "Default Preset",
  description: "A balanced starting point for any track",
  tags: ["balanced", "clean"],

  theme: { ...DEFAULT_COLOR_THEME },
  visualizer: { ...DEFAULT_VISUALIZER_CONFIG },
  camera: {
    keyframes: [{ ...DEFAULT_CAMERA_KEYFRAMES[0] }],
    mode: "orbit",
    fov: 60,
  },
  postfx: { ...DEFAULT_POST_PROCESSING },
  lyrics: { ...DEFAULT_LYRIC_ANIMATION },
  audioReactivity: { ...DEFAULT_AUDIO_REACTIVITY },
  beatMarkers: { ...DEFAULT_BEAT_MARKERS },
};
