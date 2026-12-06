/**
 * Track look memory — the look the USER applied to a track, remembered
 * per track and restored on the next pick (T-VIZ-69).
 *
 * Track selection itself never decides a look. When the user applies
 * one — a tuned profile from the stage offer, or a catalog preset from
 * the inspector / quick bar — the choice is recorded here against the
 * track's file ref. The next time that track is picked, the recorded
 * look is restored as part of the pick: the user's own earlier
 * decision, not an auto-select. Clearing the preset forgets the look.
 *
 * Stored in localStorage under one key as a fileRef -> look map.
 */

export type TrackLook =
  | { kind: "tuned"; profileId: string }
  | { kind: "preset"; presetId: string };

const TRACK_LOOKS_KEY = "viz:trackLooks";

function readAll(): Record<string, TrackLook> {
  try {
    const raw = localStorage.getItem(TRACK_LOOKS_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const out: Record<string, TrackLook> = {};
    for (const [ref, value] of Object.entries(parsed)) {
      if (!value || typeof value !== "object") continue;
      const v = value as { kind?: unknown; profileId?: unknown; presetId?: unknown };
      if (v.kind === "tuned" && typeof v.profileId === "string") {
        out[ref] = { kind: "tuned", profileId: v.profileId };
      } else if (v.kind === "preset" && typeof v.presetId === "string") {
        out[ref] = { kind: "preset", presetId: v.presetId };
      }
    }
    return out;
  } catch {
    return {};
  }
}

function writeAll(map: Record<string, TrackLook>): void {
  try {
    localStorage.setItem(TRACK_LOOKS_KEY, JSON.stringify(map));
  } catch {
    /* storage unavailable (private mode) — looks just won't persist */
  }
}

export function readTrackLook(fileRef: string): TrackLook | null {
  return readAll()[fileRef] ?? null;
}

export function rememberTrackLook(fileRef: string, look: TrackLook): void {
  const map = readAll();
  map[fileRef] = look;
  writeAll(map);
}

export function forgetTrackLook(fileRef: string): void {
  const map = readAll();
  if (!(fileRef in map)) return;
  delete map[fileRef];
  writeAll(map);
}
