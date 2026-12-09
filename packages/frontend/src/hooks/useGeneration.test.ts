import { describe, it, expect } from "vitest";
import {
  mergeGenerationHistory,
  type GenerationHistoryEntry,
} from "./useGeneration";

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
