/**
 * animationCore — the pure pieces of the Animation Studio.
 *
 * Tracks, presets, keyframe interpolation, scene-aware frame drawing,
 * project serialize/parse, and localStorage persistence live here so
 * the page component only owns state, the Theatre.js wiring, and the
 * clock. Everything in this module is deterministic and side-effect
 * free except the storage helpers, which fail silently by design
 * (storage is a convenience, never a requirement).
 *
 * Scene model: one animated subject (the built-in tile, an uploaded
 * image, or a text layer) over one background (studio, an uploaded
 * image, or transparent). The five transform tracks animate the
 * subject; the background is static. A transparent background is the
 * title-card case: the exports keep their alpha so the card can be
 * composited over real footage downstream.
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

export type SubjectKind = "tile" | "image" | "text";

export interface SubjectConfig {
  kind: SubjectKind;
  /** Text-layer content (kind "text" only). */
  text: string;
  /** Text-layer size in px at the 640x360 reference frame. */
  fontSize: number;
  /** Text-layer color (any CSS color). */
  color: string;
}

export type BackgroundKind = "studio" | "image" | "transparent";

export interface SceneState {
  keyframes: Keyframe[];
  subject: SubjectConfig;
  background: BackgroundKind;
  /** Session-persisted image pixels (never written to project files). */
  subjectImageDataUrl?: string;
  backgroundImageDataUrl?: string;
  /** Soundtrack beat grid: tempo and where beat one falls, in seconds. */
  bpm: number;
  beatShift: number;
  /** Seconds into the track where the timeline window starts. */
  audioOffset: number;
  /** Whether seeks and new keyframes snap to the beat grid. */
  snapToBeat: boolean;
  audioName?: string;
  /** Session-persisted track (never written to project files). */
  audioDataUrl?: string;
}

export const DEFAULT_BPM = 120;
export const DEFAULT_BEAT_SHIFT = 0;

export const DEFAULT_SUBJECT: SubjectConfig = {
  kind: "tile",
  text: "NeoCortext",
  fontSize: 56,
  color: "#F7F1E5",
};

export const DEFAULT_BACKGROUND: BackgroundKind = "studio";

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
  {
    name: "Title Rise",
    icon: "title",
    description:
      "The title-card move: fades in while rising a short distance, then holds. Built for a text layer over footage or a still.",
    keyframes: [
      { trackId: "opacity", time: 0, value: 0 },
      { trackId: "opacity", time: 0.6, value: 1 },
      { trackId: "posY", time: 0, value: 0.9 },
      { trackId: "posY", time: 0.6, value: 0.5 },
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

/** Seconds per beat at `bpm`. */
export function beatInterval(bpm: number): number {
  return 60 / bpm;
}

/**
 * Beat positions inside the timeline window. `shift` is where the
 * beat phase sits: the first beat lands at shift modulo one interval,
 * so a shift of any size wraps into the window cleanly.
 */
export function beatTimes(bpm: number, shift: number, duration: number): number[] {
  const interval = beatInterval(bpm);
  if (!Number.isFinite(interval) || interval <= 0) return [];
  const start = ((shift % interval) + interval) % interval;
  const out: number[] = [];
  // Millisecond rounding keeps float dust (0.30000000000000004) out of
  // beat positions and any keyframe times snapped from them.
  for (let t = start; t <= duration + 1e-9; t += interval) {
    out.push(Math.round(t * 1000) / 1000);
  }
  return out;
}

/** The beat nearest to `time` on the grid, clamped to the window. */
export function nearestBeat(
  time: number,
  bpm: number,
  shift: number,
  duration: number,
): number {
  const interval = beatInterval(bpm);
  if (!Number.isFinite(interval) || interval <= 0) return time;
  const start = ((shift % interval) + interval) % interval;
  const k = Math.round((time - start) / interval);
  return Math.round(clamp(start + k * interval, 0, duration) * 1000) / 1000;
}

/**
 * Peak amplitudes (0..1) per bucket across the given channels: the
 * max absolute sample in each bucket, merged across channels. Pure
 * math over decoded audio data, so it is testable without a browser.
 */
export function computePeaks(channels: ArrayLike<number>[], buckets: number): number[] {
  const out = new Array<number>(buckets).fill(0);
  if (channels.length === 0 || buckets <= 0) return out;
  const length = channels[0].length;
  if (length === 0) return out;
  for (let b = 0; b < buckets; b++) {
    const from = Math.floor((b / buckets) * length);
    const to = Math.max(from + 1, Math.floor(((b + 1) / buckets) * length));
    let peak = 0;
    for (const channel of channels) {
      for (let i = from; i < to && i < channel.length; i++) {
        const v = Math.abs(channel[i]);
        if (v > peak) peak = v;
      }
    }
    out[b] = Math.min(1, peak);
  }
  return out;
}

export interface DrawOptions {
  subject?: SubjectConfig;
  background?: BackgroundKind;
  subjectImage?: HTMLImageElement | null;
  backgroundImage?: HTMLImageElement | null;
  /** Draw the faint studio grid (preview only; exports pass false). */
  chrome?: boolean;
}

function drawCover(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  w: number,
  h: number,
): void {
  const scale = Math.max(w / img.naturalWidth, h / img.naturalHeight);
  const dw = img.naturalWidth * scale;
  const dh = img.naturalHeight * scale;
  ctx.drawImage(img, (w - dw) / 2, (h - dh) / 2, dw, dh);
}

/**
 * Draw one frame onto any 2D context: background first, then the
 * subject under the frame's transform. The preview canvas and the
 * video exporter both render through here, so what exports is what
 * the preview showed. With no options this draws the original look
 * (studio background, gradient tile, grid on).
 */
export function drawFrame(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  values: Record<string, number>,
  opts: DrawOptions = {},
): void {
  const subject = opts.subject ?? DEFAULT_SUBJECT;
  const background = opts.background ?? DEFAULT_BACKGROUND;

  ctx.clearRect(0, 0, w, h);

  if (background === "image" && opts.backgroundImage) {
    drawCover(ctx, opts.backgroundImage, w, h);
  }

  ctx.save();
  ctx.translate(w / 2 + values.posX * 50, h / 2 + values.posY * 50);
  ctx.rotate((values.rotation * Math.PI) / 180);
  ctx.scale(values.scale, values.scale);
  ctx.globalAlpha = values.opacity;

  if (subject.kind === "image") {
    const img = opts.subjectImage;
    if (img) {
      const baseH = 170;
      const baseW = baseH * (img.naturalWidth / img.naturalHeight || 1);
      ctx.drawImage(img, -baseW / 2, -baseH / 2, baseW, baseH);
    } else {
      ctx.strokeStyle = "rgba(255,255,255,0.5)";
      ctx.lineWidth = 2;
      ctx.setLineDash([8, 6]);
      ctx.strokeRect(-90, -60, 180, 120);
      ctx.setLineDash([]);
      ctx.fillStyle = "rgba(255,255,255,0.6)";
      ctx.font = "14px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Choose an image", 0, 0);
    }
  } else if (subject.kind === "text") {
    ctx.fillStyle = subject.color;
    ctx.font = `700 ${subject.fontSize}px Inter, "Helvetica Neue", Arial, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(subject.text || " ", 0, 0, w * 0.92);
  } else {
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
  }

  ctx.restore();

  if (opts.chrome !== false && background === "studio") {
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
}

/**
 * The project JSON shape (v3): what Export writes and Import reads
 * back. Image and audio pixels are never embedded; a project
 * describes the scene (including its beat grid), and image subjects
 * and the soundtrack are re-picked after import.
 */
export function serializeProject(
  keyframes: Keyframe[],
  subject: SubjectConfig = DEFAULT_SUBJECT,
  background: BackgroundKind = DEFAULT_BACKGROUND,
  audio: { bpm: number; beatShift: number } = {
    bpm: DEFAULT_BPM,
    beatShift: DEFAULT_BEAT_SHIFT,
  },
): unknown {
  return {
    version: 3,
    audio: { bpm: audio.bpm, beatShift: audio.beatShift },
    duration: DURATION,
    fps: FPS,
    subject: {
      kind: subject.kind,
      text: subject.text,
      fontSize: subject.fontSize,
      color: subject.color,
    },
    background,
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

function parseSubject(raw: unknown): SubjectConfig {
  if (!raw || typeof raw !== "object") return { ...DEFAULT_SUBJECT };
  const s = raw as { kind?: unknown; text?: unknown; fontSize?: unknown; color?: unknown };
  const kind: SubjectKind =
    s.kind === "image" || s.kind === "text" || s.kind === "tile" ? s.kind : "tile";
  return {
    kind,
    text: typeof s.text === "string" ? s.text.slice(0, 120) : DEFAULT_SUBJECT.text,
    fontSize: isFiniteNumber(s.fontSize)
      ? clamp(Math.round(s.fontSize), 12, 160)
      : DEFAULT_SUBJECT.fontSize,
    color: typeof s.color === "string" ? s.color.slice(0, 32) : DEFAULT_SUBJECT.color,
  };
}

function parseBackground(raw: unknown): BackgroundKind {
  return raw === "image" || raw === "transparent" ? raw : "studio";
}

function parseKeyframeList(
  tracksRaw: unknown,
  makeId: () => string,
): Keyframe[] | null {
  if (!Array.isArray(tracksRaw)) return null;
  const out: Keyframe[] = [];
  for (const entry of tracksRaw) {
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

export interface ParsedProject {
  keyframes: Keyframe[];
  subject: SubjectConfig;
  background: BackgroundKind;
  bpm: number;
  beatShift: number;
}

function parseAudioGrid(raw: unknown): { bpm: number; beatShift: number } {
  if (!raw || typeof raw !== "object") {
    return { bpm: DEFAULT_BPM, beatShift: DEFAULT_BEAT_SHIFT };
  }
  const a = raw as { bpm?: unknown; beatShift?: unknown };
  return {
    bpm: isFiniteNumber(a.bpm) ? clamp(Math.round(a.bpm), 40, 240) : DEFAULT_BPM,
    beatShift: isFiniteNumber(a.beatShift) ? clamp(a.beatShift, 0, 2) : DEFAULT_BEAT_SHIFT,
  };
}

/**
 * Parse a project JSON value (v1 or v2) back into a scene. Returns
 * null when the value is not an Animation Studio project at all; a
 * valid project with no keyframes parses to an empty list. Unknown
 * tracks are skipped and every time/value is clamped into range, so
 * a hand-edited or older file can never put the timeline into an
 * impossible state. v1 files (no subject/background) load as the
 * default tile over the studio background. Ids are always re-minted
 * through `makeId` (they are internal only).
 */
export function parseProject(data: unknown, makeId: () => string): ParsedProject | null {
  if (!data || typeof data !== "object") return null;
  const keyframes = parseKeyframeList((data as { tracks?: unknown }).tracks, makeId);
  if (!keyframes) return null;
  const grid = parseAudioGrid((data as { audio?: unknown }).audio);
  return {
    keyframes,
    subject: parseSubject((data as { subject?: unknown }).subject),
    background: parseBackground((data as { background?: unknown }).background),
    bpm: grid.bpm,
    beatShift: grid.beatShift,
  };
}

const SCENE_STORAGE_KEY = "animation-studio.scene.v1";
const LEGACY_KEYFRAMES_KEY = "animation-studio.keyframes.v1";
/** Data URLs larger than this stay session-only (localStorage quota). */
const MAX_STORED_DATA_URL = 2_000_000;

function storableDataUrl(url: string | undefined): string | undefined {
  return url && url.length <= MAX_STORED_DATA_URL ? url : undefined;
}

/** Persist the whole working scene so a refresh restores it as-is. */
export function storeScene(scene: SceneState): void {
  try {
    localStorage.setItem(
      SCENE_STORAGE_KEY,
      JSON.stringify({
        keyframes: scene.keyframes,
        subject: scene.subject,
        background: scene.background,
        subjectImageDataUrl: storableDataUrl(scene.subjectImageDataUrl),
        backgroundImageDataUrl: storableDataUrl(scene.backgroundImageDataUrl),
        bpm: scene.bpm,
        beatShift: scene.beatShift,
        audioOffset: scene.audioOffset,
        snapToBeat: scene.snapToBeat,
        audioName: scene.audioName,
        audioDataUrl: storableDataUrl(scene.audioDataUrl),
      }),
    );
  } catch {
    // Storage unavailable (private mode, quota): persistence is a
    // convenience, so failing silently is the correct behavior.
  }
}

function validateStoredKeyframes(parsed: unknown, makeId: () => string): Keyframe[] {
  if (!Array.isArray(parsed)) return [];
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
}

function storedDataUrl(v: unknown): string | undefined {
  return typeof v === "string" && v.startsWith("data:image/") ? v : undefined;
}

function storedAudioDataUrl(v: unknown): string | undefined {
  return typeof v === "string" && v.startsWith("data:audio/") ? v : undefined;
}

function storedGridNumber(v: unknown, min: number, max: number, fallback: number): number {
  return isFiniteNumber(v) ? clamp(v, min, max) : fallback;
}

/**
 * Load the persisted scene, validated and clamped the same way
 * project imports are. Falls back to the pre-scene keyframes-only
 * key so boards saved by the previous version survive the upgrade.
 * Returns null when nothing usable is stored.
 */
export function loadScene(makeId: () => string): SceneState | null {
  try {
    const raw = localStorage.getItem(SCENE_STORAGE_KEY);
    if (raw) {
      const parsed: unknown = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return null;
      const s = parsed as {
        keyframes?: unknown;
        subject?: unknown;
        background?: unknown;
        subjectImageDataUrl?: unknown;
        backgroundImageDataUrl?: unknown;
        bpm?: unknown;
        beatShift?: unknown;
        audioOffset?: unknown;
        snapToBeat?: unknown;
        audioName?: unknown;
        audioDataUrl?: unknown;
      };
      return {
        keyframes: validateStoredKeyframes(s.keyframes, makeId),
        subject: parseSubject(s.subject),
        background: parseBackground(s.background),
        subjectImageDataUrl: storedDataUrl(s.subjectImageDataUrl),
        backgroundImageDataUrl: storedDataUrl(s.backgroundImageDataUrl),
        bpm: storedGridNumber(s.bpm, 40, 240, DEFAULT_BPM),
        beatShift: storedGridNumber(s.beatShift, 0, 2, DEFAULT_BEAT_SHIFT),
        audioOffset: storedGridNumber(s.audioOffset, 0, 3600, 0),
        snapToBeat: s.snapToBeat === true,
        audioName: typeof s.audioName === "string" ? s.audioName.slice(0, 120) : undefined,
        audioDataUrl: storedAudioDataUrl(s.audioDataUrl),
      };
    }
    const legacy = localStorage.getItem(LEGACY_KEYFRAMES_KEY);
    if (!legacy) return null;
    return {
      keyframes: validateStoredKeyframes(JSON.parse(legacy) as unknown, makeId),
      subject: { ...DEFAULT_SUBJECT },
      background: DEFAULT_BACKGROUND,
      bpm: DEFAULT_BPM,
      beatShift: DEFAULT_BEAT_SHIFT,
      audioOffset: 0,
      snapToBeat: false,
    };
  } catch {
    return null;
  }
}
