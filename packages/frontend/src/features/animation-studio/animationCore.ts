/**
 * animationCore — the pure pieces of the Animation Studio.
 *
 * Tracks, presets, keyframe interpolation, frame drawing, project
 * serialize/parse, and localStorage persistence live here so the page
 * component only owns state, the Theatre.js wiring, and the clock.
 * Everything in this module is deterministic and side-effect free
 * except the two storage helpers, which fail silently by design
 * (storage is a convenience, never a requirement).
 */

export interface TrackDef {
  id: string;
  label: string;
  color: string;
  min: number;
  max: number;
  default: number;
  unit?: string;
}

export interface Keyframe {
  id: string;
  trackId: string;
  time: number;
  value: number;
}

export interface Preset {
  name: string;
  icon: string;
  description: string;
  keyframes: { trackId: string; time: number; value: number }[];
}

export const TRACKS: TrackDef[] = [
  { id: "posX", label: "Position X", color: "#6366f1", min: -3, max: 3, default: 0 },
  { id: "posY", label: "Position Y", color: "#22c55e", min: -2, max: 2, default: 0.5 },
  { id: "scale", label: "Scale", color: "#f59e0b", min: 0.2, max: 3, default: 1 },
  {
    id: "rotation",
    label: "Rotation",
    color: "#ec4899",
    min: 0,
    max: 360,
    default: 0,
    unit: "deg",
  },
  { id: "opacity", label: "Opacity", color: "#06b6d4", min: 0, max: 1, default: 1 },
];

export const DURATION = 4;
export const FPS = 30;

export const PRESETS: Preset[] = [
  {
    name: "Bounce In",
    icon: "bounce",
    description:
      "Drops in from above and settles with two small bounces, scaling up and fading in. An entrance, done in under a second.",
    keyframes: [
      { trackId: "posY", time: 0, value: -1.5 },
      { trackId: "posY", time: 0.5, value: 0 },
      { trackId: "posY", time: 0.7, value: -0.5 },
      { trackId: "posY", time: 0.9, value: 0 },
      { trackId: "scale", time: 0, value: 0.3 },
      { trackId: "scale", time: 0.5, value: 1.1 },
      { trackId: "scale", time: 0.7, value: 0.95 },
      { trackId: "scale", time: 0.9, value: 1 },
      { trackId: "opacity", time: 0, value: 0 },
      { trackId: "opacity", time: 0.3, value: 1 },
    ],
  },
  {
    name: "Spin & Scale",
    icon: "spin",
    description:
      "One full rotation across the first second while the scale breathes out and back twice. A flourish for a logo or title card.",
    keyframes: [
      { trackId: "rotation", time: 0, value: 0 },
      { trackId: "rotation", time: 1, value: 360 },
      { trackId: "scale", time: 0, value: 0.5 },
      { trackId: "scale", time: 0.5, value: 1.5 },
      { trackId: "scale", time: 1, value: 0.5 },
      { trackId: "scale", time: 1.5, value: 1.5 },
      { trackId: "scale", time: 2, value: 1 },
    ],
  },
  {
    name: "Slide Across",
    icon: "slide",
    description:
      "Travels left to right with a small hop in the middle, fading in and out at the edges. A pass-through, gone by one second.",
    keyframes: [
      { trackId: "posX", time: 0, value: -2.5 },
      { trackId: "posX", time: 1, value: 2.5 },
      { trackId: "posY", time: 0, value: 0 },
      { trackId: "posY", time: 0.5, value: -0.5 },
      { trackId: "posY", time: 1, value: 0 },
      { trackId: "opacity", time: 0, value: 0 },
      { trackId: "opacity", time: 0.2, value: 1 },
      { trackId: "opacity", time: 0.8, value: 1 },
      { trackId: "opacity", time: 1, value: 0 },
    ],
  },
  {
    name: "Pulse",
    icon: "pulse",
    description:
      "Two quick scale beats inside one second, with the opacity swelling on each beat. An emphasis hit, built for accents.",
    keyframes: [
      { trackId: "scale", time: 0, value: 1 },
      { trackId: "scale", time: 0.25, value: 1.3 },
      { trackId: "scale", time: 0.5, value: 1 },
      { trackId: "scale", time: 0.75, value: 1.3 },
      { trackId: "scale", time: 1, value: 1 },
      { trackId: "opacity", time: 0, value: 0.7 },
      { trackId: "opacity", time: 0.25, value: 1 },
      { trackId: "opacity", time: 0.5, value: 0.7 },
      { trackId: "opacity", time: 0.75, value: 1 },
      { trackId: "opacity", time: 1, value: 0.7 },
    ],
  },
];

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function interpolateValue(
  keyframes: Keyframe[],
  trackId: string,
  time: number,
  defaultValue: number,
): number {
  const trackFrames = keyframes
    .filter((k) => k.trackId === trackId)
    .sort((a, b) => a.time - b.time);

  if (trackFrames.length === 0) return defaultValue;
  if (time <= trackFrames[0].time) return trackFrames[0].value;
  if (time >= trackFrames[trackFrames.length - 1].time)
    return trackFrames[trackFrames.length - 1].value;

  for (let i = 0; i < trackFrames.length - 1; i++) {
    const a = trackFrames[i];
    const b = trackFrames[i + 1];
    if (time >= a.time && time <= b.time) {
      const t = (time - a.time) / (b.time - a.time);
      const eased = t * t * (3 - 2 * t);
      return a.value + (b.value - a.value) * eased;
    }
  }
  return defaultValue;
}

/** Interpolate every track at `time` into a values record. */
export function frameValuesAt(
  keyframes: Keyframe[],
  time: number,
): Record<string, number> {
  const frame: Record<string, number> = {};
  for (const track of TRACKS) {
    frame[track.id] = interpolateValue(keyframes, track.id, time, track.default);
  }
  return frame;
}

/**
 * Draw one frame of the animation subject (the built-in gradient tile)
 * onto any 2D context. The preview canvas and the video exporter both
 * render through here, so what exports is what the preview showed.
 */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  values: Record<string, number>,
): void {
  ctx.clearRect(0, 0, w, h);

  ctx.save();
  ctx.translate(w / 2 + values.posX * 50, h / 2 + values.posY * 50);
  ctx.rotate((values.rotation * Math.PI) / 180);
  ctx.scale(values.scale, values.scale);
  ctx.globalAlpha = values.opacity;

  const gradient = ctx.createLinearGradient(-40, -40, 40, 40);
  gradient.addColorStop(0, "#6366f1");
  gradient.addColorStop(1, "#ec4899");
  ctx.fillStyle = gradient;
  ctx.beginPath();
  ctx.roundRect(-40, -40, 80, 80, 12);
  ctx.fill();

  ctx.fillStyle = "rgba(255,255,255,0.15)";
  ctx.beginPath();
  ctx.roundRect(-30, -30, 60, 20, 6);
  ctx.fill();

  ctx.restore();

  ctx.strokeStyle = "rgba(255,255,255,0.05)";
  ctx.lineWidth = 1;
  for (let x = 0; x < w; x += 40) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, h);
    ctx.stroke();
  }
  for (let y = 0; y < h; y += 40) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(w, y);
    ctx.stroke();
  }
}

/** The project JSON shape: what Export writes and Import reads back. */
export function serializeProject(keyframes: Keyframe[]): unknown {
  return {
    duration: DURATION,
    fps: FPS,
    tracks: TRACKS.map((t) => ({
      id: t.id,
      label: t.label,
      min: t.min,
      max: t.max,
      keyframes: keyframes
        .filter((k) => k.trackId === t.id)
        .sort((a, b) => a.time - b.time)
        .map((k) => ({ time: k.time, value: k.value })),
    })),
  };
}

function isFiniteNumber(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

/**
 * Parse a project JSON value back into keyframes. Returns null when the
 * value is not an Animation Studio project at all; a valid project with
 * no keyframes parses to an empty list. Unknown tracks are skipped and
 * every time/value is clamped into the track's range, so a hand-edited
 * or older file can never put the timeline into an impossible state.
 * Ids are always re-minted through `makeId` (they are internal only).
 */
export function parseProject(data: unknown, makeId: () => string): Keyframe[] | null {
  if (!data || typeof data !== "object") return null;
  const tracks = (data as { tracks?: unknown }).tracks;
  if (!Array.isArray(tracks)) return null;
  const out: Keyframe[] = [];
  for (const entry of tracks) {
    if (!entry || typeof entry !== "object") continue;
    const track = TRACKS.find((t) => t.id === (entry as { id?: unknown }).id);
    if (!track) continue;
    const frames = (entry as { keyframes?: unknown }).keyframes;
    if (!Array.isArray(frames)) continue;
    for (const kf of frames) {
      if (!kf || typeof kf !== "object") continue;
      const time = (kf as { time?: unknown }).time;
      const value = (kf as { value?: unknown }).value;
      if (!isFiniteNumber(time) || !isFiniteNumber(value)) continue;
      out.push({
        id: makeId(),
        trackId: track.id,
        time: clamp(time, 0, DURATION),
        value: clamp(value, track.min, track.max),
      });
    }
  }
  return out;
}

const STORAGE_KEY = "animation-studio.keyframes.v1";

/** Persist the working keyframes so a refresh does not lose the board. */
export function storeKeyframes(keyframes: Keyframe[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(keyframes));
  } catch {
    // Storage unavailable (private mode, quota): persistence is a
    // convenience, so failing silently is the correct behavior.
  }
}

/**
 * Load persisted keyframes, validated and clamped the same way project
 * imports are. Returns null when nothing usable is stored.
 */
export function loadStoredKeyframes(makeId: () => string): Keyframe[] | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return null;
    const out: Keyframe[] = [];
    for (const kf of parsed) {
      if (!kf || typeof kf !== "object") continue;
      const track = TRACKS.find((t) => t.id === (kf as { trackId?: unknown }).trackId);
      if (!track) continue;
      const time = (kf as { time?: unknown }).time;
      const value = (kf as { value?: unknown }).value;
      if (!isFiniteNumber(time) || !isFiniteNumber(value)) continue;
      out.push({
        id: makeId(),
        trackId: track.id,
        time: clamp(time, 0, DURATION),
        value: clamp(value, track.min, track.max),
      });
    }
    return out;
  } catch {
    return null;
  }
}
