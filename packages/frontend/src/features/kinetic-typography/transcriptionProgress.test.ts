import { describe, it, expect } from "vitest";
import {
  TRANSCRIPTION_LONG_WAIT_SECONDS,
  TRANSCRIPTION_TIMEOUT_SECONDS,
  formatElapsed,
  transcribeProgressText,
} from "./transcriptionProgress";

describe("formatElapsed", () => {
  it("formats zero and single-digit seconds", () => {
    expect(formatElapsed(0)).toBe("0:00");
    expect(formatElapsed(7)).toBe("0:07");
  });

  it("formats minutes and seconds", () => {
    expect(formatElapsed(65)).toBe("1:05");
    // The owner's observed 2026-12-10 transcription took 122.6s end to end.
    expect(formatElapsed(122)).toBe("2:02");
    expect(formatElapsed(600)).toBe("10:00");
  });

  it("floors fractional seconds and clamps negatives", () => {
    expect(formatElapsed(65.9)).toBe("1:05");
    expect(formatElapsed(-3)).toBe("0:00");
  });

  it("formats hours with padded minutes", () => {
    expect(formatElapsed(3661)).toBe("1:01:01");
  });
});

describe("transcribeProgressText", () => {
  it("shows the elapsed clock and the cold-run download note", () => {
    const text = transcribeProgressText(0);
    expect(text).toContain("0:00 elapsed");
    expect(text).toContain("downloads the model");
  });

  it("tracks the elapsed clock as time passes", () => {
    expect(transcribeProgressText(122)).toContain("2:02 elapsed");
  });

  it("switches to the long-wait wording at the threshold", () => {
    const below = transcribeProgressText(TRANSCRIPTION_LONG_WAIT_SECONDS - 1);
    expect(below).toContain("downloads the model");
    const at = transcribeProgressText(TRANSCRIPTION_LONG_WAIT_SECONDS);
    expect(at).toContain("unusually long");
    expect(at).toContain(formatElapsed(TRANSCRIPTION_TIMEOUT_SECONDS));
  });
});
