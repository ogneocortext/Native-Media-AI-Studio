import { describe, it, expect } from "vitest";
import { calculateCutoff } from "./eta";

const NOW = 1_735_689_600_000; // 2025-01-01T00:00:00Z fixed reference

function cutoffAt(secondsFromNow: number): string {
  return new Date(NOW + secondsFromNow * 1000).toISOString();
}

describe("calculateCutoff", () => {
  it("returns nulls when no cutoff is set", () => {
    const result = calculateCutoff(null, "running", NOW);
    expect(result.secondsUntilCutoff).toBeNull();
    expect(result.remainingFormatted).toBeNull();
    expect(result.isOverdue).toBe(false);
    expect(result.deadline).toBeNull();
  });

  it("returns nulls when the job is not running", () => {
    const result = calculateCutoff(cutoffAt(600), "queued", NOW);
    expect(result.secondsUntilCutoff).toBeNull();
    expect(result.isOverdue).toBe(false);
  });

  it("computes seconds remaining for a future cutoff", () => {
    const result = calculateCutoff(cutoffAt(600), "running", NOW);
    expect(result.isOverdue).toBe(false);
    expect(result.deadline?.getTime()).toBe(NOW + 600_000);
    expect(result.secondsUntilCutoff).toBeCloseTo(600, -1);
    expect(result.remainingFormatted).toBe("10m");
  });

  it("reports a past cutoff as overdue", () => {
    const result = calculateCutoff(cutoffAt(-60), "running", NOW);
    expect(result.isOverdue).toBe(true);
    expect(result.secondsUntilCutoff).toBe(0);
    expect(result.remainingFormatted).toBeNull();
  });

  it("treats exactly-zero remaining as overdue", () => {
    const result = calculateCutoff(new Date(NOW).toISOString(), "running", NOW);
    expect(result.isOverdue).toBe(true);
  });

  it("handles an unparseable cutoff timestamp", () => {
    const result = calculateCutoff("not-a-date", "running", NOW);
    expect(result.secondsUntilCutoff).toBeNull();
    expect(result.isOverdue).toBe(false);
  });
});
