import { describe, it, expect } from "vitest";
import { shouldShowMusicEmptyState } from "./musicGenEmptyState";

const idle = { audioUrl: "", busy: false, error: "", historyCount: 0 };

describe("shouldShowMusicEmptyState", () => {
  it("shows the first-run prompt when nothing exists yet", () => {
    expect(shouldShowMusicEmptyState(idle)).toBe(true);
  });

  it("hides the prompt when history is loaded, even with no new generation", () => {
    // Regression: the prompt used to key only on session state, so it
    // rendered directly above a populated Recent Generations list.
    expect(shouldShowMusicEmptyState({ ...idle, historyCount: 2 })).toBe(false);
  });

  it("hides the prompt once a result exists this session", () => {
    expect(shouldShowMusicEmptyState({ ...idle, audioUrl: "blob:track" })).toBe(false);
  });

  it("hides the prompt while a generation is busy", () => {
    expect(shouldShowMusicEmptyState({ ...idle, busy: true })).toBe(false);
  });

  it("hides the prompt while an error is showing", () => {
    expect(shouldShowMusicEmptyState({ ...idle, error: "service offline" })).toBe(false);
  });
});
