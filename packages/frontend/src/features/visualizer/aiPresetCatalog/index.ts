/**
 * Visual Preset System — unified JSON for complete track visualization.
 *
 * A single VisualPreset defines everything: colors, visualizer style,
 * camera, post-processing, lyrics animation, and audio reactivity.
 *
 * Package layout: types.ts (shapes + defaults), presets.ts
 * (PRESET_LIBRARY data), index.ts (catalog functions + re-exports).
 */
import {
  type ColorTheme,
  type VisualizerConfig,
  type CameraKeyframe,
  type PostProcessingConfig,
  type LyricAnimationConfig,
  type VisualPreset,
} from "./types";
import { PRESET_LIBRARY } from "./presets";

export * from "./types";
export { PRESET_LIBRARY } from "./presets";

// =============================================================================
// Helper Functions
// =============================================================================

export function getPresetById(id: string): VisualPreset | undefined {
  return PRESET_LIBRARY.find((p) => p.id === id);
}

export function getPresetsByTag(tag: string): VisualPreset[] {
  return PRESET_LIBRARY.filter((p) => p.tags.includes(tag));
}

export function createPresetFromCurrent(
  base: VisualPreset,
  overrides: Partial<VisualPreset>,
): VisualPreset {
  return {
    ...base,
    ...overrides,
    theme: { ...base.theme, ...overrides.theme },
    visualizer: { ...base.visualizer, ...overrides.visualizer },
    camera: { ...base.camera, ...overrides.camera },
    postfx: { ...base.postfx, ...overrides.postfx },
    lyrics: { ...base.lyrics, ...overrides.lyrics },
    audioReactivity: { ...base.audioReactivity, ...overrides.audioReactivity },
    beatMarkers: { ...base.beatMarkers, ...overrides.beatMarkers },
  };
}

export function exportPresetToString(preset: VisualPreset): string {
  return JSON.stringify(preset, null, 2);
}

export function importPresetFromString(json: string): VisualPreset | null {
  try {
    const parsed = JSON.parse(json) as unknown;
    if (!parsed || typeof parsed !== "object") return null;

    const p = parsed as Record<string, unknown>;

    // Top-level required scalar fields
    if (typeof p.id !== "string" || typeof p.name !== "string") return null;

    // Required sub-objects
    if (!isObject(p.theme)) return null;
    if (!isObject(p.visualizer)) return null;
    if (!isObject(p.camera)) return null;
    if (!isObject(p.postfx)) return null;
    if (!isObject(p.lyrics)) return null;
    if (!isObject(p.audioReactivity)) return null;

    // Camera keyframes must be a non-empty array of CameraKeyframe-shaped objects
    const keyframes = p.camera.keyframes;
    if (!Array.isArray(keyframes) || keyframes.length === 0) return null;
    for (const kf of keyframes) {
      if (!isObject(kf)) return null;
      if (typeof kf.at !== "number") return null;
      if (!isNumberTuple(kf.position)) return null;
      if (!isNumberTuple(kf.target)) return null;
    }

    return p as unknown as VisualPreset;
  } catch {
    return null;
  }
}

/** True when value is a non-null object (not an array). */
function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** True when value is a [number, number, number] tuple. */
function isNumberTuple(value: unknown): value is [number, number, number] {
  if (!Array.isArray(value) || value.length !== 3) return false;
  return value.every((v) => typeof v === "number" && Number.isFinite(v));
}

/** Apply a camera easing curve to a [0, 1] interpolation factor. */
function applyCameraEasing(easing: CameraKeyframe["easing"], t: number): number {
  const clamped = Math.min(1, Math.max(0, t));
  switch (easing) {
    case "easeIn":
      return clamped * clamped;
    case "easeOut":
      return 1 - (1 - clamped) * (1 - clamped);
    case "easeInOut":
      return clamped < 0.5 ? 2 * clamped * clamped : 1 - Math.pow(-2 * clamped + 2, 2) / 2;
    case "linear":
    case undefined: {
      throw new Error("Not implemented yet: undefined case");
    }
    default:
      return clamped;
  }
}

/**
 * Get the effective config for a given time, interpolating camera keyframes
 * and applying section overrides.
 */
export function getConfigAtTime(
  preset: VisualPreset,
  time: number,
  section?: string,
): {
  theme: ColorTheme;
  visualizer: VisualizerConfig;
  camera: { position: [number, number, number]; target: [number, number, number] };
  postfx: PostProcessingConfig;
  lyrics: LyricAnimationConfig;
} {
  // Apply section overrides
  const sectionOverrides = section && preset.sections ? preset.sections[section] : undefined;
  const theme = sectionOverrides?.theme
    ? { ...preset.theme, ...sectionOverrides.theme }
    : { ...preset.theme };
  const visualizer = sectionOverrides?.visualizer
    ? { ...preset.visualizer, ...sectionOverrides.visualizer }
    : { ...preset.visualizer };
  const postfx = sectionOverrides?.postfx
    ? { ...preset.postfx, ...sectionOverrides.postfx }
    : { ...preset.postfx };

  // Interpolate camera position (clamped + eased — the `easing` field was
  // previously ignored and times before the first keyframe interpolated
  // across the whole timeline instead of holding the first frame).
  const keyframes = preset.camera.keyframes;
  let cameraPosition: [number, number, number] = keyframes[0].position;
  let cameraTarget: [number, number, number] = keyframes[0].target;

  if (keyframes.length > 1) {
    let startKf = keyframes[0];
    let endKf = keyframes[keyframes.length - 1];

    if (time <= keyframes[0].at) {
      startKf = keyframes[0];
      endKf = keyframes[0];
    } else if (time >= keyframes[keyframes.length - 1].at) {
      startKf = keyframes[keyframes.length - 1];
      endKf = keyframes[keyframes.length - 1];
    } else {
      // Find the keyframes surrounding the current time
      for (let i = 0; i < keyframes.length - 1; i++) {
        if (time >= keyframes[i].at && time < keyframes[i + 1].at) {
          startKf = keyframes[i];
          endKf = keyframes[i + 1];
          break;
        }
      }
    }

    // Calculate interpolation factor with the segment's easing curve
    const duration = endKf.at - startKf.at;
    const rawT = duration > 0 ? (time - startKf.at) / duration : 0;
    const t = applyCameraEasing(endKf.easing ?? startKf.easing, rawT);

    cameraPosition = [
      startKf.position[0] + (endKf.position[0] - startKf.position[0]) * t,
      startKf.position[1] + (endKf.position[1] - startKf.position[1]) * t,
      startKf.position[2] + (endKf.position[2] - startKf.position[2]) * t,
    ];
    cameraTarget = [
      startKf.target[0] + (endKf.target[0] - startKf.target[0]) * t,
      startKf.target[1] + (endKf.target[1] - startKf.target[1]) * t,
      startKf.target[2] + (endKf.target[2] - startKf.target[2]) * t,
    ];
  }

  return {
    theme,
    visualizer,
    camera: { position: cameraPosition, target: cameraTarget },
    postfx,
    lyrics: preset.lyrics,
  };
}
