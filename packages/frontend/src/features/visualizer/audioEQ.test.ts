/**
 * audioEQ tests (T-PLT-146):
 *  - live band updates go through setTargetAtTime smoothing (no zipper noise)
 *  - out-of-range frequency/Q clamp at sanitize time
 *  - auto-preamp compensates worst-case cumulative boost (stacked bands
 *    cannot clip), and stays unity for cuts-only settings
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  createEQ,
  createPendingEQHandle,
  EQ_SMOOTH_TIME_CONSTANT,
  snapGainToCenter,
  type EQBand,
} from "./audioEQ";

class FakeParam {
  value: number;
  targetCalls: [number, number, number][] = [];
  constructor(initial = 0) {
    this.value = initial;
  }
  setTargetAtTime(v: number, t: number, tc: number) {
    this.targetCalls.push([v, t, tc]);
    this.value = v;
  }
}

class FakeBiquad {
  type: string;
  frequency = new FakeParam(1000);
  Q = new FakeParam(1);
  gain = new FakeParam(0);
  connect = vi.fn();
  disconnect = vi.fn();
  constructor(_ctx: unknown, opts: { type: string; frequency: number; Q: number; gain: number }) {
    this.type = opts.type;
    this.frequency.value = opts.frequency;
    this.Q.value = opts.Q;
    this.gain.value = opts.gain;
  }
  getFrequencyResponse(freqs: Float32Array, mags: Float32Array, _phases: Float32Array) {
    // Flat magnitude at the band's gain — worst-case model: every
    // frequency sees the full boost, so combined peak = product.
    const lin = Math.pow(10, this.gain.value / 20);
    for (let i = 0; i < freqs.length; i++) mags[i] = lin;
  }
}

class FakeGain {
  gain = new FakeParam(1);
  connect = vi.fn();
  disconnect = vi.fn();
}

function fakeCtx() {
  return {
    currentTime: 12.5,
    sampleRate: 48000,
    createGain: () => new FakeGain(),
  } as unknown as AudioContext;
}

const band = (over: Partial<EQBand> = {}): EQBand => ({
  id: "mid",
  type: "peaking",
  frequency: 1000,
  Q: 1,
  gain: 0,
  ...over,
});

beforeEach(() => {
  vi.stubGlobal("BiquadFilterNode", FakeBiquad);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("parameter smoothing", () => {
  it("reused filters update via setTargetAtTime, never direct assignment", () => {
    const ctx = fakeCtx();
    const eq = createEQ(ctx, [band({ gain: 6 })]);
    const filter = eq.filters[0] as unknown as FakeBiquad;
    expect(filter.gain.value).toBe(6);

    eq.setBands([band({ gain: 3, frequency: 2000, Q: 2 })]);

    expect(filter.gain.targetCalls).toEqual([[3, 12.5, EQ_SMOOTH_TIME_CONSTANT]]);
    expect(filter.frequency.targetCalls).toEqual([[2000, 12.5, EQ_SMOOTH_TIME_CONSTANT]]);
    expect(filter.Q.targetCalls).toEqual([[2, 12.5, EQ_SMOOTH_TIME_CONSTANT]]);
  });
});

describe("sanitization", () => {
  it("clamps gain, frequency, and Q into range", () => {
    const eq = createEQ(fakeCtx(), [
      band({ id: "a", gain: 99, frequency: 999999, Q: 999 }),
      band({ id: "b", gain: -99, frequency: 0, Q: 0 }),
    ]);
    expect(eq.filters[0].gain.value).toBe(12);
    expect(eq.filters[0].frequency.value).toBe(20000);
    expect(eq.filters[0].Q.value).toBe(40);
    expect(eq.filters[1].gain.value).toBe(-12);
    expect(eq.filters[1].frequency.value).toBe(10);
    expect(eq.filters[1].Q.value).toBe(0.0001);
  });

  it("non-finite values fall back instead of poisoning params", () => {
    const eq = createEQ(fakeCtx(), [band({ gain: Number.NaN, frequency: Number.NaN })]);
    expect(eq.filters[0].gain.value).toBe(0);
    expect(eq.filters[0].frequency.value).toBe(1000);
  });
});

describe("auto-preamp headroom", () => {
  it("compensates stacked boosts by the worst-case combined peak", () => {
    const ctx = fakeCtx();
    const eq = createEQ(ctx, [
      band({ id: "a", gain: 6 }),
      band({ id: "b", frequency: 2000, gain: 6 }),
    ]);
    const inputGain = (eq.input as unknown as FakeGain).gain;
    const last = inputGain.targetCalls.at(-1);
    // Two flat +6dB bands -> combined peak 10^(12/20); preamp inverts it.
    const expected = 1 / Math.pow(10, 12 / 20);
    expect(last?.[0]).toBeCloseTo(expected, 6);
  });

  it("stays at unity for cuts-only settings", () => {
    const ctx = fakeCtx();
    const eq = createEQ(ctx, [band({ gain: -6 }), band({ id: "b", frequency: 2000, gain: -3 })]);
    const inputGain = (eq.input as unknown as FakeGain).gain;
    expect(inputGain.targetCalls.at(-1)?.[0]).toBe(1);
  });

  it("returns to unity when flattened", () => {
    const ctx = fakeCtx();
    const eq = createEQ(ctx, [band({ gain: 12 })]);
    eq.applyPreset("flat");
    const inputGain = (eq.input as unknown as FakeGain).gain;
    expect(eq.filters).toHaveLength(0);
    expect(inputGain.targetCalls.at(-1)?.[0]).toBe(1);
  });
});

describe("presets", () => {
  it("applies a named preset and ignores unknown names", () => {
    const eq = createEQ(fakeCtx(), []);
    eq.applyPreset("warm");
    expect(eq.filters).toHaveLength(3);
    eq.applyPreset("does-not-exist");
    expect(eq.filters).toHaveLength(3);
  });
});

describe("getPreampDb (panel readout, T-PLT-149)", () => {
  it("reports the compensated dB for stacked boosts", () => {
    const eq = createEQ(fakeCtx(), [
      band({ gain: 6 }),
      band({ id: "b", frequency: 2000, gain: 6 }),
    ]);
    // Two flat +6dB bands -> combined peak +12dB -> preamp -12dB.
    expect(eq.getPreampDb()).toBeCloseTo(-12, 5);
  });

  it("reports 0 for cuts-only and flat settings", () => {
    const cuts = createEQ(fakeCtx(), [band({ gain: -6 })]);
    expect(cuts.getPreampDb()).toBe(0);
    const flat = createEQ(fakeCtx(), []);
    expect(flat.getPreampDb()).toBe(0);
  });

  it("tracks band changes", () => {
    const eq = createEQ(fakeCtx(), [band({ gain: 6 })]);
    expect(eq.getPreampDb()).toBeCloseTo(-6, 5);
    eq.setBands([]);
    expect(eq.getPreampDb()).toBe(0);
  });
});

describe("snapGainToCenter", () => {
  it("snaps near-zero gains to exact 0 only", () => {
    expect(snapGainToCenter(0.3)).toBe(0);
    expect(snapGainToCenter(-0.4)).toBe(0);
    expect(snapGainToCenter(0.5)).toBe(0.5);
    expect(snapGainToCenter(6)).toBe(6);
    expect(snapGainToCenter(-6)).toBe(-6);
  });
});

describe("createPendingEQHandle (pre-play band queue, T-PLT-151)", () => {
  it("queues bands set before an instance exists and seeds creation with them", () => {
    const handle = createPendingEQHandle();
    handle.applyPreset("bassBoost");
    expect(handle.pendingBands()).toHaveLength(3);
    expect(handle.getPreampDb()).toBe(0);
    const eq = createEQ(fakeCtx(), handle.pendingBands());
    handle.attach(eq);
    expect(eq.filters).toHaveLength(3);
    expect(handle.getPreampDb()).toBeLessThan(0);
  });

  it("forwards later changes to the attached instance and keeps the queue in sync", () => {
    const handle = createPendingEQHandle();
    const eq = createEQ(fakeCtx(), handle.pendingBands());
    handle.attach(eq);
    handle.setBands([band({ gain: 6 })]);
    expect(eq.filters).toHaveLength(1);
    expect(handle.pendingBands()[0].gain).toBe(6);
    handle.applyPreset("flat");
    expect(eq.filters).toHaveLength(0);
    expect(handle.pendingBands()).toEqual([]);
  });

  it("keeps queued bands across detach so a rebuilt graph reseeds them", () => {
    const handle = createPendingEQHandle();
    handle.setBands([band({ gain: 3 })]);
    handle.attach(createEQ(fakeCtx(), handle.pendingBands()));
    handle.attach(null);
    handle.setBands([band({ gain: -3 })]);
    expect(handle.pendingBands()[0].gain).toBe(-3);
    handle.applyPreset("does-not-exist");
    expect(handle.pendingBands()[0].gain).toBe(-3);
  });
});
