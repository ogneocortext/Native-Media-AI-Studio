import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { smoothBeatPhase, createAudioClock } from "./audioTiming";

describe("smoothBeatPhase", () => {
  it("tracks target phase with no wrap", () => {
    let smoothed = 0;
    smoothed = smoothBeatPhase(0.2, smoothed);
    expect(smoothed).toBeCloseTo(0.06); // 0 + (0.2 - 0) * 0.3
  });

  it("handles wrap-around 0.97 -> 0.03 without spinning backward", () => {
    let smoothed = 0.97;
    smoothed = smoothBeatPhase(0.03, smoothed);
    // phaseDelta = 0.03 - 0.97 = -0.94 → +1 = 0.06 → smoothed += 0.06 * 0.3 = 0.988
    expect(smoothed).toBeCloseTo(0.988, 2);
    // Normalized to [0, 1): 0.988
    expect(smoothed).toBeGreaterThan(0.9);
    expect(smoothed).toBeLessThan(1);
  });

  it("handles wrap-around 0.03 -> 0.97 without spinning forward", () => {
    let smoothed = 0.03;
    smoothed = smoothBeatPhase(0.97, smoothed);
    // phaseDelta = 0.97 - 0.03 = 0.94 → -1 = -0.06 → smoothed += -0.06 * 0.3 = 0.012
    expect(smoothed).toBeCloseTo(0.012, 2);
  });

  it("converges toward target over multiple calls", () => {
    let smoothed = 0;
    for (let i = 0; i < 10; i++) {
      smoothed = smoothBeatPhase(0.5, smoothed);
    }
    // After 10 iterations of 0.3 smoothing toward 0.5: 0.5 * (1 - 0.7^10)
    expect(smoothed).toBeCloseTo(0.5, 1);
  });

  it("returns value in [0, 1)", () => {
    let smoothed = 0.5;
    for (let i = 0; i < 20; i++) {
      smoothed = smoothBeatPhase(Math.random(), smoothed);
      expect(smoothed).toBeGreaterThanOrEqual(0);
      expect(smoothed).toBeLessThan(1);
    }
  });
});

describe("createAudioClock", () => {
  let mockEl: HTMLMediaElement;

  beforeEach(() => {
    mockEl = {
      currentTime: 0,
      playbackRate: 1,
    } as unknown as HTMLMediaElement;
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("returns 0 when no element is provided", () => {
    const clock = createAudioClock();
    expect(clock.sample(null, 0)).toBe(0);
  });

  it("returns currentTime when element has no playback", () => {
    const clock = createAudioClock();
    mockEl.currentTime = 2.5;
    vi.advanceTimersByTime(1000); // 1 second
    const result = clock.sample(mockEl, 0);
    expect(result).toBeCloseTo(2.5, 1);
  });

  it("interpolates between currentTime ticks", () => {
    const clock = createAudioClock();
    mockEl.currentTime = 1.0;
    clock.sample(mockEl, 0); // sync
    vi.advanceTimersByTime(500); // 0.5 seconds pass
    mockEl.currentTime = 1.5; // new tick
    const result = clock.sample(mockEl, 0);
    expect(result).toBeCloseTo(1.5, 1);
  });

  it("subtracts output latency", () => {
    const clock = createAudioClock();
    mockEl.currentTime = 5.0;
    clock.sample(mockEl, 0); // sync at t=0
    vi.advanceTimersByTime(0); // no real time passes
    const result = clock.sample(mockEl, 0.5); // 500ms latency
    expect(result).toBeCloseTo(4.5, 1);
  });

  it("clamps to no more than 0.5s past last tick", () => {
    const clock = createAudioClock();
    mockEl.currentTime = 1.0;
    clock.sample(mockEl, 0);
    vi.advanceTimersByTime(10000); // 10 seconds — way past clamp
    const result = clock.sample(mockEl, 0);
    expect(result).toBeCloseTo(1.5, 1); // clamped to lastT + 0.5
  });

  it("handles playbackRate != 1", () => {
    const clock = createAudioClock();
    mockEl.playbackRate = 2;
    mockEl.currentTime = 1.0;
    clock.sample(mockEl, 0); // sync
    vi.advanceTimersByTime(1000); // 1 second real time passes
    mockEl.currentTime = 3.0; // audio advanced 2s at 2x rate
    const result = clock.sample(mockEl, 0);
    expect(result).toBeCloseTo(3.0, 1); // re-synced to currentTime
  });

  it("reset clears clock state", () => {
    const clock = createAudioClock();
    mockEl.currentTime = 5.0;
    clock.sample(mockEl, 0);
    clock.reset();
    mockEl.currentTime = 2.0;
    const result = clock.sample(mockEl, 0);
    expect(result).toBeCloseTo(2.0, 1);
  });

  it("clamps negative result to 0", () => {
    const clock = createAudioClock();
    mockEl.currentTime = 0.1;
    clock.sample(mockEl, 0);
    vi.advanceTimersByTime(100);
    const result = clock.sample(mockEl, 1.0); // 1s latency > currentTime
    expect(result).toBe(0);
  });
});
