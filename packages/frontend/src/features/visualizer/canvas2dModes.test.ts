import { describe, it, expect } from "vitest";
import {
  renderBars,
  renderMirroredBars,
  renderSpectrogram,
  renderStackedFrequencyBands,
  type BarModeContext,
  type BarModeState,
} from "./canvas2dModes";
import { barCountForWidth } from "./canvas2dModes/shared";

/**
 * Regression coverage for the T-VIZ-38 bar fixes:
 *  - peak indicators must hold a high-water mark and decay (PEAK_DECAY),
 *    so after a spectral drop the white tick floats ABOVE the bar top
 *    instead of being pinned to it every frame;
 *  - reflections must hang below the bar baseline inside the canvas,
 *    not at `h + 2*dpr` offscreen.
 *
 * The ctx is a call recorder — renderBars only needs the Canvas2D method
 * surface, and the peak tick is identifiable as the thin (1.5*dpr) white
 * rgba fillRect, which no other draw call in these modes produces.
 * T-VIZ-53 added a second-stage display damp, so tests that assert on
 * rendered geometry must advance `nowMs` — a frozen clock means dt=0 and
 * the damped values never leave zero.
 */
/* eslint-disable @typescript-eslint/no-empty-function -- canvas mock stubs */

interface RecordedCall {
  kind: "roundRect" | "fillRect";
  args: number[];
  alpha: number;
  fill: unknown;
}

function makeRecorder() {
  const calls: RecordedCall[] = [];
  const alphaStack: number[] = [];
  let globalAlpha = 1;
  let fillStyle: unknown = "";
  const noop = () => {};
  const ctx = {
    get globalAlpha() {
      return globalAlpha;
    },
    set globalAlpha(v: number) {
      globalAlpha = v;
    },
    get fillStyle() {
      return fillStyle;
    },
    set fillStyle(v: unknown) {
      fillStyle = v;
    },
    get globalCompositeOperation() {
      return "source-over";
    },
    set globalCompositeOperation(_v: string) {},
    beginPath: noop,
    closePath: noop,
    moveTo: noop,
    lineTo: noop,
    arc: noop,
    ellipse: noop,
    rect: noop,
    fill: noop,
    stroke: noop,
    clearRect: noop,
    strokeRect: noop,
    save() {
      alphaStack.push(globalAlpha);
    },
    restore() {
      const prev = alphaStack.pop();
      if (prev !== undefined) globalAlpha = prev;
    },
    translate: noop,
    rotate: noop,
    scale: noop,
    setTransform: noop,
    drawImage: noop,
    fillText: noop,
    strokeText: noop,
    measureText: () => ({ width: 0 }),
    setLineDash: noop,
    createLinearGradient: () => ({}),
    createRadialGradient: () => ({}),
    createPattern: () => ({}),
    getImageData: () => ({ data: new Uint8ClampedArray(4), width: 1, height: 1 }),
    putImageData: noop,
    roundRect(x: number, y: number, w: number, h: number) {
      calls.push({ kind: "roundRect", args: [x, y, w, h], alpha: globalAlpha, fill: fillStyle });
    },
    fillRect(x: number, y: number, w: number, h: number) {
      calls.push({ kind: "fillRect", args: [x, y, w, h], alpha: globalAlpha, fill: fillStyle });
    },
  };
  return { ctx: ctx as unknown as CanvasRenderingContext2D, calls };
}

function makeModeCtx(
  ctx: CanvasRenderingContext2D,
  freq: Uint8Array,
  nowMs: () => number = () => 0,
): BarModeContext {
  return {
    ctx,
    dpr: 1,
    w: 800,
    h: 600,
    canvas: null,
    d: { bass: 0, treble: 0, beat: false, beatPhase: null },
    syncLineProgress: 0,
    sectionProgress: 0,
    colors: ["#ff0044", "#00ff88", "#4488ff"],
    perceptualScale: undefined,
    freq,
    wave: null,
    bg: "#000000",
    nowMs,
    analyser: null,
    motionScale: 1,
    phraseFlash: 0,
    energyMod: 1,
    analyzedPunch: 0,
    isDownbeat: false,
    rand: () => 0.5,
    getGradients: () => [{}, {}, {}] as unknown as CanvasGradient[],
  };
}

function makeState(): BarModeState {
  return {
    barVelocities: null,
    barPeaks: null,
    smoothedBars: null,
    displayBars: null,
    displayBands: null,
    waveEnvelope: null,
    waveVelocities: null,
    smoothed: null,
    particles: [],
    lastMs: null,
  };
}

const BAR_COUNT = 64;
const W = 800;
const H = 600;
const BAR_W = W / BAR_COUNT;

/** Per-bar topmost white tick y and topmost solid bar y from one frame's calls. */
function barGeometry(calls: RecordedCall[]) {
  const tickY = new Map<number, number>();
  const barTop = new Map<number, number>();
  const reflections: { y: number; h: number }[] = [];
  for (const c of calls) {
    const barIdx = Math.round((c.args[0] - 1) / BAR_W);
    if (
      c.kind === "fillRect" &&
      typeof c.fill === "string" &&
      c.fill.startsWith("rgba(255,255,255,") &&
      Math.abs(c.args[3] - 1.5) < 0.01
    ) {
      const prev = tickY.get(barIdx);
      if (prev === undefined || c.args[1] < prev) tickY.set(barIdx, c.args[1]);
    } else if (c.kind === "roundRect") {
      if (c.alpha === 0.18) {
        reflections.push({ y: c.args[1], h: c.args[3] });
      } else if (c.alpha === 1) {
        const prev = barTop.get(barIdx);
        if (prev === undefined || c.args[1] < prev) barTop.set(barIdx, c.args[1]);
      }
    }
  }
  return { tickY, barTop, reflections };
}

describe("renderBars peak indicators and reflections (T-VIZ-38)", () => {
  it("holds the peak above the bar after a spectral drop, then reflections stay on-canvas", () => {
    const freq = new Uint8Array(1024);
    const state = makeState();
    // T-VIZ-53: display damp needs a moving clock — 100ms steps converge
    // the exponential in ~3 frames.
    let now = 0;
    const clock = () => now;

    // Frame 1: loud across the spectrum — bars tall, peaks = bar tops.
    // Warm up so the damped display heights reach the loud target.
    freq.fill(255);
    let rec = makeRecorder();
    for (let f = 0; f < 4; f++) {
      now += 100;
      rec = makeRecorder();
      renderBars(1, W, H, makeModeCtx(rec.ctx, freq, clock), state);
    }

    // Frames 2-4: spectrum collapses — bars shrink, peaks must decay slowly.
    freq.fill(10);
    for (let f = 0; f < 3; f++) {
      now += 100;
      rec = makeRecorder();
      renderBars(1, W, H, makeModeCtx(rec.ctx, freq, clock), state);
    }

    const { tickY, barTop, reflections } = barGeometry(rec.calls);
    expect(tickY.size).toBe(BAR_COUNT);
    expect(barTop.size).toBe(BAR_COUNT);

    // At least one bar's tick must sit clearly above its bar top — proof the
    // high-water mark is held instead of pinned to the current height.
    let floating = 0;
    for (const [i, ty] of tickY) {
      const bt = barTop.get(i);
      if (bt !== undefined && ty < bt - 3) floating++;
    }
    expect(floating).toBeGreaterThan(0);

    // Every reflection's top edge must be inside the canvas (old bug put it
    // at h + 2*dpr, fully clipped).
    expect(reflections.length).toBeGreaterThan(0);
    for (const r of reflections) {
      expect(r.y).toBeLessThan(H);
    }
  });
});

describe("renderMirroredBars peak indicators (T-VIZ-38)", () => {
  it("decays the upper peak toward the bar after a spectral drop", () => {
    const freq = new Uint8Array(1024);
    const state = makeState();

    freq.fill(255);
    let rec = makeRecorder();
    renderMirroredBars(1, W, H, makeModeCtx(rec.ctx, freq), state);

    freq.fill(10);
    for (let f = 0; f < 3; f++) {
      rec = makeRecorder();
      renderMirroredBars(1, W, H, makeModeCtx(rec.ctx, freq), state);
    }

    const { tickY, barTop } = barGeometry(rec.calls);
    expect(tickY.size).toBe(BAR_COUNT);
    expect(barTop.size).toBe(BAR_COUNT);

    let floating = 0;
    for (const [i, ty] of tickY) {
      const bt = barTop.get(i);
      if (bt !== undefined && ty < bt - 3) floating++;
    }
    expect(floating).toBeGreaterThan(0);
  });
});

describe("renderStackedFrequencyBands layer sampling", () => {
  it("samples distinct spectrum slices per layer instead of clamping to the top bin", () => {
    // Energy only in the lowest FFT bins. With the old index-space bug every
    // layer sampled the same clamped top bin, so all three segments drew the
    // same (tiny) height. The fix must make the low layer tall and the high
    // layer short.
    const freq = new Uint8Array(1024);
    freq.fill(10);
    freq.fill(255, 0, 60);
    const rec = makeRecorder();
    // T-VIZ-53: run enough advancing-clock frames for the display damp to
    // converge, then read the LAST frame's heights per layer.
    let now = 0;
    const ctx = makeModeCtx(rec.ctx, freq, () => now);
    const state = makeState();
    for (let f = 0; f < 6; f++) {
      now += 100;
      renderStackedFrequencyBands(1, W, H, ctx, state);
    }

    // layer.color is the palette string, so heights are attributable per band.
    const heights = new Map<string, number[]>(); // color -> segment heights
    for (const c of rec.calls) {
      if (c.kind !== "roundRect" || c.alpha !== 1 || typeof c.fill !== "string") continue;
      const barIdx = Math.round((c.args[0] - 1) / (W / 48));
      if (barIdx !== 10) continue; // one representative column
      const arr = heights.get(c.fill) ?? [];
      arr.push(c.args[3]);
      heights.set(c.fill, arr);
    }
    const low = heights.get("#ff0044")?.at(-1);
    const high = heights.get("#4488ff")?.at(-1);
    expect(low).toBeDefined();
    expect(high).toBeDefined();
    if (low === undefined || high === undefined) return;
    expect(low).toBeGreaterThan(high + 5);
  });
});

describe("barCountForWidth (T-VIZ-99)", () => {
  it("reproduces the legacy fixed counts on an 800 CSS px stage", () => {
    expect(barCountForWidth(800, 1, "standard")).toBe(64);
    expect(barCountForWidth(800, 1, "banded")).toBe(48);
  });

  it("scales with CSS width, not device pixels", () => {
    expect(barCountForWidth(1600, 1, "standard")).toBe(128);
    // Same CSS width at dpr 2 -> same count.
    expect(barCountForWidth(3000, 2, "standard")).toBe(120);
    expect(barCountForWidth(1600, 2, "banded")).toBe(48);
  });

  it("clamps at both ends so embeds stay legible and wide stages stay in budget", () => {
    expect(barCountForWidth(300, 1, "standard")).toBe(36);
    expect(barCountForWidth(4000, 1, "standard")).toBe(144);
    expect(barCountForWidth(300, 1, "banded")).toBe(28);
    expect(barCountForWidth(4000, 1, "banded")).toBe(96);
  });
});

describe("renderSpectrogram axes (T-VIZ-99)", () => {
  it("reserves a gutter + time band and draws low frequencies at the bottom", () => {
    // Energy only in the lowest bins: after the orientation fix the new
    // slice must paint at the BOTTOM of the plot, not the top.
    const freq = new Uint8Array(1024);
    freq.fill(255, 0, 40);
    const rec = makeRecorder();
    renderSpectrogram(1, W, H, makeModeCtx(rec.ctx, freq), makeState());

    const gutterW = 48; // 48 * dpr at dpr 1
    const bandH = 16;
    const plotH = H - bandH;
    const rects = rec.calls.filter((c) => c.kind === "fillRect").map((c) => c.args);
    // Axis backings: gutter (full plot height) and time band (full width).
    expect(rects).toContainEqual([0, 0, gutterW, plotH]);
    expect(rects).toContainEqual([0, plotH, W, bandH]);
    // New-slice strip clear at the right edge of the plot.
    expect(rects).toContainEqual([W - 2, 0, 2, plotH]);
    // Slice rows for low-bin energy land in the bottom rows only (the
    // log mapping spreads the lowest 40 bins over the bottom ~half of
    // the plot; nothing may paint in the top rows).
    const sliceRows = rects.filter((a) => a[0] === W - 2 && a[3] === 1).map((a) => a[1]);
    expect(sliceRows.length).toBeGreaterThan(0);
    expect(Math.min(...sliceRows)).toBeGreaterThan(200);
  });
});
