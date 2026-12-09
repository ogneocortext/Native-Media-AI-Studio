/**
 * Production logic for the storyboard board (T-VID-65): the v2 music
 * video process as computable checks, distilled from the Outrun the Dawn
 * production and the craft research folded into the pipeline.
 *
 * - Cut rates by section: verses hold 2-6 s shots, choruses cut on
 *   downbeats at 0.5-3 s, bridges hold 4-10 s. A scene outside its
 *   section's band is flagged, never silently padded with held frames.
 * - Native speed only: a scene window is covered when its keeper takes
 *   sum to at least the window length, so the edit cuts between
 *   native-speed takes (or trims one) instead of stretching a clip
 *   across the phrase (the v1 judder failure).
 * - Pipeline gates: song map, locked references, approved stills,
 *   selected takes, planned grade. A gate reports done plus the counts
 *   behind it, so the board shows what is actually left.
 */

import type { BoardScene, StoryboardBoard } from "./boardTypes";

export type SectionKind = "verse" | "chorus" | "bridge" | "other";

export function sectionKind(section: string): SectionKind {
  const name = section.toLowerCase();
  // Aliases from the boards the owner actually writes: a drop cuts like
  // a chorus, a build holds like a verse, and intros/outros hold like a
  // bridge. Without them most real sections landed in "other" and the
  // pacing readout reported "no band" for five of six scenes.
  if (name.includes("chorus") || name.includes("drop")) return "chorus";
  if (name.includes("bridge") || name.includes("intro") || name.includes("outro")) return "bridge";
  if (name.includes("verse") || name.includes("build")) return "verse";
  return "other";
}

export interface CutRateBand {
  min: number;
  max: number;
}

export function cutRateBand(kind: SectionKind): CutRateBand | null {
  switch (kind) {
    case "verse":
      return { min: 2, max: 6 };
    case "chorus":
      return { min: 0.5, max: 3 };
    case "bridge":
      return { min: 4, max: 10 };
    case "other":
      return null;
  }
}

export type PacingStatus = "in-band" | "long" | "short" | "unbanded";

export interface ScenePacing {
  duration: number;
  band: CutRateBand | null;
  status: PacingStatus;
}

export function scenePacing(scene: BoardScene): ScenePacing {
  const duration = Math.max(0, scene.end - scene.start);
  const band = cutRateBand(sectionKind(scene.section));
  if (!band) return { duration, band, status: "unbanded" };
  if (duration > band.max) return { duration, band, status: "long" };
  if (duration < band.min) return { duration, band, status: "short" };
  return { duration, band, status: "in-band" };
}

export interface KeeperStats {
  takes: number;
  keepers: number;
  keeperSeconds: number;
  windowSeconds: number;
  /** Keeper material at native speed can fill the window. */
  covered: boolean;
  /** True when any keeper has not had its crop-level check. */
  uncheckedKeepers: boolean;
}

export function keeperStats(scene: BoardScene): KeeperStats {
  const takes = scene.production?.takes ?? [];
  const keepers = takes.filter((take) => take.verdict === "keeper");
  const keeperSeconds = keepers.reduce(
    (sum, take) => sum + (typeof take.duration === "number" ? take.duration : 0),
    0,
  );
  const windowSeconds = Math.max(0, scene.end - scene.start);
  return {
    takes: takes.length,
    keepers: keepers.length,
    keeperSeconds,
    windowSeconds,
    covered: keepers.length > 0 && keeperSeconds >= windowSeconds,
    uncheckedKeepers: keepers.some((take) => !take.crop_checked),
  };
}

export interface ProductionGate {
  id: "song-map" | "references" | "stills" | "takes" | "grade";
  label: string;
  done: boolean;
  detail: string;
}

export function boardGates(board: StoryboardBoard): ProductionGate[] {
  const scenes = board.scenes;
  const timed = scenes.length > 0 && scenes.every((scene) => scene.end > scene.start);
  const songMapDone =
    typeof board.bpm === "number" && (board.beat_times?.length ?? 0) > 0 && timed;

  const references = board.production?.references ?? [];
  const approvedRefs = references.filter((entry) => entry.status === "approved").length;
  const referencesDone = references.length > 0 && approvedRefs === references.length;

  const approvedStills = scenes.filter(
    (scene) => scene.production?.still_status === "approved",
  ).length;
  const stillsDone = scenes.length > 0 && approvedStills === scenes.length;

  const scenesWithKeepers = scenes.filter((scene) => keeperStats(scene).keepers > 0).length;
  const takesDone = scenes.length > 0 && scenesWithKeepers === scenes.length;

  const lut = board.production?.grade?.lut ?? "";
  const gradeDone = lut.trim() !== "";

  return [
    {
      id: "song-map",
      label: "Song map",
      done: songMapDone,
      detail:
        typeof board.bpm === "number"
          ? `${Math.round(board.bpm)} BPM, ${board.beat_times?.length ?? 0} beats, ${scenes.length} scenes`
          : "BPM and beat grid not on the board yet",
    },
    {
      id: "references",
      label: "References locked",
      done: referencesDone,
      detail:
        references.length === 0
          ? "No reference set yet"
          : `${approvedRefs}/${references.length} approved`,
    },
    {
      id: "stills",
      label: "Stills approved",
      done: stillsDone,
      detail: `${approvedStills}/${scenes.length} scenes`,
    },
    {
      id: "takes",
      label: "Takes selected",
      done: takesDone,
      detail: `${scenesWithKeepers}/${scenes.length} scenes have a keeper`,
    },
    {
      id: "grade",
      label: "Grade planned",
      done: gradeDone,
      detail: gradeDone
        ? board.production?.grade?.evolving
          ? "Evolving grade, LUT set"
          : "Single LUT set"
        : "No hero LUT named yet",
    },
  ];
}

/**
 * The image a scene's storyboard panel shows (T-VID-68): the approved
 * production still wins over the generated panel image, because the
 * still is the frame the owner signed off on. Null when the scene has
 * no image yet; the panel then renders its empty frame.
 */
export function sceneImageRef(scene: BoardScene): string | null {
  const still = scene.production?.still_image?.trim();
  if (still) return still;
  const panel = scene.panel_image?.trim();
  if (panel) return panel;
  return null;
}

/** One scene's slice of the board list card's pacing strip (T-VID-67):
 * the segment's width is its window length, its color its section
 * kind, so two boards stop looking identical on the list. */
export interface BoardStripSegment {
  id: string;
  section: string;
  kind: SectionKind;
  seconds: number;
  stillApproved: boolean;
  hasKeeper: boolean;
}

export interface BoardProductionSummary {
  gatesDone: number;
  gatesTotal: number;
  scenes: number;
  stillsApproved: number;
  scenesWithKeepers: number;
  /** Sum of the board's scene windows, in seconds. */
  totalSeconds: number;
  /** Label of the first open gate, or null when every gate is closed. */
  nextGate: string | null;
  /** The first scene's description (or visual): the card's one-line hook. */
  logline: string | null;
  /** Per-scene segments for the card's pacing strip. */
  strip: BoardStripSegment[];
  /** The first scene image on the board (still or panel), the card's cover (T-VID-68). */
  coverImage: string | null;
}

/**
 * The board list card's production state (T-VID-66, visual layer
 * T-VID-67): how far this board actually is through the pipeline,
 * computed from the same gates and scene records the detail view
 * shows, plus the strip and logline the card renders so the list
 * reads as a storyboard library instead of a data table.
 */
export function boardProductionSummary(board: StoryboardBoard): BoardProductionSummary {
  const gates = boardGates(board);
  const loglineText =
    board.scenes.length === 0
      ? ""
      : (board.scenes[0].description ?? board.scenes[0].visual).trim();
  return {
    gatesDone: gates.filter((gate) => gate.done).length,
    gatesTotal: gates.length,
    scenes: board.scenes.length,
    stillsApproved: board.scenes.filter(
      (scene) => scene.production?.still_status === "approved",
    ).length,
    scenesWithKeepers: board.scenes.filter((scene) => keeperStats(scene).keepers > 0).length,
    totalSeconds: board.scenes.reduce(
      (sum, scene) => sum + Math.max(0, scene.end - scene.start),
      0,
    ),
    nextGate: gates.find((gate) => !gate.done)?.label ?? null,
    logline: loglineText === "" ? null : loglineText,
    coverImage: board.scenes.map(sceneImageRef).find((ref) => ref !== null) ?? null,
    strip: board.scenes.map((scene) => ({
      id: scene.id,
      section: scene.section,
      kind: sectionKind(scene.section),
      seconds: Math.max(0, scene.end - scene.start),
      stillApproved: scene.production?.still_status === "approved",
      hasKeeper: keeperStats(scene).keepers > 0,
    })),
  };
}
