import { describe, expect, it } from "vitest";
import { buildBeatDensity } from "./BeatDensityChart";

const sections = [
  { type: "intro", start: 0, end: 8, energy: 0.2 },
  { type: "chorus", start: 8, end: 16, energy: 0.9 },
];

describe("buildBeatDensity", () => {
  it("buckets beats into bars of 4 beats by index, not 4-second windows", () => {
    // 8 beats at 1 s spacing -> 2 bars (0-3, 4-7), bar time = first beat ts.
    const beats = [0, 1, 2, 3, 4, 5, 6, 7];
    const out = buildBeatDensity(beats, sections);
    expect(out).toHaveLength(2);
    // Bar 0 starts at t=0 (intro 0..8); bar 1 starts at t=4 (still intro).
    expect(out[0]).toMatchObject({ bar: 0, time: 0, count: 4, section: "intro" });
    expect(out[1]).toMatchObject({ bar: 1, time: 4, count: 4, section: "intro" });
  });

  it("assigns section by the bar's first-beat time overlap", () => {
    // Bar 1 starts at t=4 -> intro (0..8); bar 2 starts at t=8 -> chorus.
    const beats = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
    const out = buildBeatDensity(beats, sections);
    expect(out[1].section).toBe("intro");
    expect(out[2].section).toBe("chorus");
  });

  it("returns empty for no beats", () => {
    expect(buildBeatDensity([], sections)).toEqual([]);
  });
});