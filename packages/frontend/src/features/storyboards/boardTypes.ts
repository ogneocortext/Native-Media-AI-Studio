/**
 * Canonical storyboard board shape, mirroring the backend store
 * (services/storyboard_boards.py) and the HyperFrames compiler's scene
 * contract (services/storyboard_hyperframes.py).
 *
 * Direction fields (camera_text, palette_text, typography, transition,
 * technique, blender) are authored data: they persist on the board and
 * ride the compile payload. The compiler currently renders only its
 * normalized subset; nothing here drops them.
 */

import type { CompileStoryboardRequest } from "../../services/api/types";

/** The camera dict the compiler honors (its explicit numbers win over
 * numbers parsed from camera_text). Written by the filming room. */
export interface BoardCameraDict {
  move?: string;
  scale_from?: number;
  scale_to?: number;
  x_to_px?: number;
  y_to_px?: number;
  noise_px?: number;
  [key: string]: unknown;
}

/** One authored movement keyframe on a scene, from the filming room
 * (Phase 2). t is seconds from the scene's start; x/z are floor meters
 * from the subject's home position; pose names a stand-in preset. */
export interface BoardMotionKeyframe {
  t: number;
  x: number;
  z: number;
  facing_deg: number;
  pose: string;
}

/** A scene's authored motion record: keyframes the figure plays back in
 * the filming room and the manifest carries as record. */
export interface BoardMotion {
  keyframes: BoardMotionKeyframe[];
}

/**
 * Production state (T-VID-65): the v2 music-video process carried on the
 * board itself, so the page runs the pipeline instead of just describing
 * shots. Stills are approved before motion, references are locked once
 * and reused in the same order on every scene, takes are selected (never
 * stretched), and one grade plan finishes the film. All fields are
 * optional and additive: boards authored before this carry none of it,
 * and the backend store round-trips the extra keys untouched.
 */
export type ReferenceStatus = "missing" | "present" | "approved";

export interface BoardReferenceEntry {
  id: string;
  label: string;
  kind: "character" | "vehicle" | "location" | "style" | "prop" | "other";
  path?: string;
  status: ReferenceStatus;
  [key: string]: unknown;
}

export interface BoardGradePlan {
  lut?: string;
  /** Hero LUT strength in percent; the process range is 50-80. */
  strength?: number;
  /** True when the grade evolves across the song instead of one fixed look. */
  evolving?: boolean;
  notes?: string;
  [key: string]: unknown;
}

export interface BoardProduction {
  /** Named song-engine preset (T-VID-64), e.g. "suno-3min". */
  preset?: string;
  references?: BoardReferenceEntry[];
  grade?: BoardGradePlan;
  [key: string]: unknown;
}

export type StillStatus = "none" | "drafted" | "approved";
export type TakeVerdict = "unreviewed" | "keeper" | "discard";

export interface BoardTake {
  id: string;
  file: string;
  duration?: number;
  verdict?: TakeVerdict;
  /** Crop-level check done (small print drifts even when big shapes hold). */
  crop_checked?: boolean;
  notes?: string;
  [key: string]: unknown;
}

export interface BoardSceneProduction {
  still_status?: StillStatus;
  still_image?: string;
  /** Era/grade marker for an evolving grade, e.g. "1986" or "2026". */
  grade_stage?: string;
  /** Reference entry ids this scene uses, in the board's canonical order. */
  ref_order?: string[];
  takes?: BoardTake[];
  [key: string]: unknown;
}

export interface BoardScene {
  id: string;
  camera?: BoardCameraDict;
  motion?: BoardMotion;
  production?: BoardSceneProduction;
  section: string;
  title?: string;
  start: number;
  end: number;
  lyric_lines: string[];
  visual: string;
  description?: string;
  camera_text?: string;
  end_state?: string;
  prompt_text?: string;
  prompt_locked?: boolean;
  palette_text?: string;
  typography?: string;
  transition?: string;
  technique?: string;
  blender?: string;
  framing?: string;
  character_ref?: string;
  accent?: string;
  state?: string;
  panel_image?: string;
  [key: string]: unknown;
}

/**
 * Board-level locks (stage 2, Item A): direction decided once for the
 * whole board and inherited by every scene. Scenes keep their own fields;
 * where both exist, the scene wins. The locks ride the compile payload at
 * board level as the authored record.
 */
export interface BoardLocks {
  aspect_ratio?: string;
  palette?: string;
  camera_policy?: string;
  lighting?: string;
  location_ref?: string;
  style_ref?: string;
  [key: string]: unknown;
}

/**
 * Character registry entry (stage 2, Item B). The core shape matches the
 * storyboard generator's character entries (name + asset, where the name
 * is the tag scenes invoke); wardrobe and acting are the registry's own
 * direction notes. Reference paths are local files on the owner's machine
 * or in private runtime storage — boards are runtime state, and seed
 * files in the repo carry names and notes only, never personal imagery.
 */
export interface BoardCharacter {
  name: string;
  asset?: string;
  refs?: string[];
  wardrobe?: string;
  acting?: string;
  identity_checklist?: string[];
  off_axis?: boolean;
  [key: string]: unknown;
}

export interface StoryboardBoard {
  slug: string;
  title: string;
  track: string;
  duration: number;
  locks?: BoardLocks;
  characters?: BoardCharacter[];
  production?: BoardProduction;
  fps?: number | null;
  bpm?: number | null;
  beat_times?: number[];
  key?: string | null;
  transitions?: unknown[];
  scenes: BoardScene[];
  source_format?: string;
  updated_at?: string;
  [key: string]: unknown;
}

export interface StoryboardBoardSummary {
  slug: string;
  title: string;
  track: string;
  scene_count: number;
  duration: number | null;
  source: "saved" | "seed";
  updated_at?: string | null;
}

/** Seconds -> "M:SS" (one decimal place when the value is fractional). */
export function formatBoardTimecode(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds - minutes * 60;
  const rendered =
    Math.abs(seconds - Math.round(seconds)) < 0.001
      ? String(Math.round(seconds)).padStart(2, "0")
      : seconds.toFixed(1).padStart(4, "0");
  return `${minutes}:${rendered}`;
}

export function formatBoardDuration(start: number, end: number): string {
  const dur = Math.max(0, end - start);
  return `${Number.isInteger(dur) ? dur : dur.toFixed(1)}s`;
}

/**
 * The compile payload for a canonical board: every scene field the
 * compiler accepts rides along, instead of the title/description/timing
 * subset the Markdown path used to send.
 */
export function buildBoardCompilePayload(
  board: StoryboardBoard,
): CompileStoryboardRequest["storyboard"] {
  const scenes = board.scenes.map((scene) => {
    const out: CompileStoryboardRequest["storyboard"]["scenes"][number] = {
      id: scene.id,
      title: scene.title ?? scene.section,
      section: scene.section,
      description: scene.visual.length > 0 ? scene.visual : (scene.description ?? ""),
      start: scene.start,
      end: scene.end,
      lyric_lines: scene.lyric_lines,
    };
    for (const field of [
      "camera_text",
      "end_state",
      "prompt_text",
      "palette_text",
      "typography",
      "transition",
      "technique",
      "blender",
      "framing",
      "character_ref",
      "accent",
      "state",
      "panel_image",
    ] as const) {
      if (scene[field] !== undefined && scene[field] !== "") {
        (out as Record<string, unknown>)[field] = scene[field];
      }
    }
    if (scene.prompt_locked) {
      (out as Record<string, unknown>).prompt_locked = true;
    }
    if (scene.camera && typeof scene.camera === "object") {
      (out as Record<string, unknown>).camera = scene.camera;
    }
    if (scene.motion && Array.isArray(scene.motion.keyframes) && scene.motion.keyframes.length > 0) {
      (out as Record<string, unknown>).motion = scene.motion;
    }
    return out;
  });
  const payload: CompileStoryboardRequest["storyboard"] = {
    track: board.track || board.title,
    title: board.title,
    duration:
      board.duration || board.scenes.reduce((max, scene) => Math.max(max, scene.end), 0),
    scenes,
  };
  if (typeof board.bpm === "number") payload.bpm = board.bpm;
  if (board.characters && board.characters.length > 0) {
    payload.characters = board.characters.filter(
      (entry) => typeof entry.name === "string" && entry.name !== "",
    );
  }
  if (board.locks) {
    const locks: BoardLocks = {};
    for (const field of [
      "aspect_ratio",
      "palette",
      "camera_policy",
      "lighting",
      "location_ref",
      "style_ref",
    ] as const) {
      const value = board.locks[field];
      if (typeof value === "string" && value !== "") locks[field] = value;
    }
    if (Object.keys(locks).length > 0) payload.locks = locks;
  }
  return payload;
}

/**
 * Frame strip shapes, mirroring the backend strip store
 * (services/storyboard_strips.py). A strip is one saved record: an
 * ordered list of frame references plus a tray of frames that exist but
 * are not in the order. The image files live server-side in the strip's
 * own frames directory and are never copied or merged by arranging
 * them; consumers read the record's order at run time.
 */
export interface StripFrame {
  file: string;
  label: string;
  hold: number;
}

export interface StoryboardStrip {
  id: string;
  title: string;
  board_slug: string | null;
  frames: StripFrame[];
  tray: StripFrame[];
  revision: number;
  updated_at: string | null;
}

export interface StoryboardStripSummary {
  id: string;
  title: string;
  board_slug: string | null;
  frame_count: number;
  tray_count: number;
  revision: number;
  updated_at: string | null;
}
