import { describe, it, expect } from "vitest";
import {
  interpretProgressPoll,
  mergeGenerationHistory,
  PROGRESS_ERROR_STRIKE_LIMIT,
  type GenerationHistoryEntry,
} from "./useGeneration";
import type { GenerationProgressResponse } from "@/services/api/types";

function poll(partial: Partial<GenerationProgressResponse>): GenerationProgressResponse {
  return { status: "running", prompt_id: "p-1", ...partial };
}

function entry(
  partial: Partial<GenerationHistoryEntry> & Pick<GenerationHistoryEntry, "id" | "prompt">,
): GenerationHistoryEntry {
  return {
    type: "music",
    model: "acestep-v15-sft",
    status: "completed",
    createdAt: 1000,
    ...partial,
  };
}

describe("mergeGenerationHistory", () => {
  it("drops a local entry duplicated by a server entry with the same output", () => {
    const server = [entry({ id: "server-1", prompt: "calm synthwave", outputPath: "track-a", createdAt: 2000 })];
    const local = [entry({ id: "music-1", prompt: "calm synthwave", outputPath: "track-a", createdAt: 1900 })];
    const merged = mergeGenerationHistory(server, local);
    expect(merged.map((e) => e.id)).toEqual(["server-1"]);
  });

  it("keeps local-only entries (server write failed) newest-first", () => {
    const server = [entry({ id: "server-1", prompt: "old", outputPath: "old-track", createdAt: 1000 })];
    const local = [entry({ id: "music-2", prompt: "newer local", outputPath: "new-track", createdAt: 3000 })];
    const merged = mergeGenerationHistory(server, local);
    expect(merged.map((e) => e.id)).toEqual(["music-2", "server-1"]);
  });

  it("dedupes failed entries by status + prompt when there is no output", () => {
    const server = [entry({ id: "server-9", prompt: "boom", status: "failed", createdAt: 5000 })];
    const local = [entry({ id: "music-9", prompt: "boom", status: "failed", createdAt: 4900 })];
    const merged = mergeGenerationHistory(server, local);
    expect(merged).toHaveLength(1);
    expect(merged[0].id).toBe("server-9");
  });

  it("does not dedupe a local completed entry against a failed server entry for the same track", () => {
    const server = [entry({ id: "server-3", prompt: "x", status: "failed", outputPath: "t", createdAt: 100 })];
    const local = [entry({ id: "music-3", prompt: "x", status: "completed", outputPath: "t", createdAt: 200 })];
    const merged = mergeGenerationHistory(server, local);
    expect(merged.map((e) => e.id)).toEqual(["music-3", "server-3"]);
  });
});

describe("interpretProgressPoll", () => {
  it("completes on a completed status and resets strikes", () => {
    const { outcome, consecutiveErrors } = interpretProgressPoll(
      poll({ status: "completed" }),
      2,
    );
    expect(outcome.kind).toBe("completed");
    expect(consecutiveErrors).toBe(0);
  });

  it("carries step data on a running status", () => {
    const { outcome } = interpretProgressPoll(poll({ status: "running", step: 4, total_steps: 25 }), 0);
    expect(outcome).toEqual({ kind: "progress", step: 4, totalSteps: 25 });
  });

  it("treats a pending status as progress with no steps yet", () => {
    const { outcome } = interpretProgressPoll(poll({ status: "pending" }), 0);
    expect(outcome).toEqual({ kind: "progress", step: null, totalSteps: null });
  });

  it("waits out the first error polls instead of failing", () => {
    let strikes = 0;
    for (let i = 0; i < PROGRESS_ERROR_STRIKE_LIMIT - 1; i++) {
      const res = interpretProgressPoll(
        poll({ status: "error", error: "Progress unavailable — generation may still be running" }),
        strikes,
      );
      strikes = res.consecutiveErrors;
      expect(res.outcome.kind).toBe("waiting");
    }
    expect(strikes).toBe(PROGRESS_ERROR_STRIKE_LIMIT - 1);
  });

  it("fails after the strike limit with the server's error text", () => {
    const { outcome } = interpretProgressPoll(
      poll({ status: "error", error: "CUDA out of memory" }),
      PROGRESS_ERROR_STRIKE_LIMIT - 1,
    );
    expect(outcome).toEqual({ kind: "failed", error: "CUDA out of memory" });
  });

  it("falls back to a generic message when the error poll has none", () => {
    const { outcome } = interpretProgressPoll(
      poll({ status: "error" }),
      PROGRESS_ERROR_STRIKE_LIMIT - 1,
    );
    expect(outcome).toEqual({ kind: "failed", error: "Generation failed" });
  });

  it("resets strikes when a healthy poll follows an error", () => {
    const { consecutiveErrors } = interpretProgressPoll(poll({ status: "running", step: 1, total_steps: 9 }), 2);
    expect(consecutiveErrors).toBe(0);
  });
});
