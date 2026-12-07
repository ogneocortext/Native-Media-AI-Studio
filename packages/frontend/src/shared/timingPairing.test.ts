import { describe, it, expect } from "vitest";
import { pairLyricsToBeats, type PairableLine } from "./timingPairing";

interface Line extends PairableLine {
  text: string;
  words?: { word: string; start: number; end: number }[];
}

const line = (start: number, end: number, text: string, section = "VERSE"): Line => ({
  start,
  end,
  text,
  section,
});

describe("pairLyricsToBeats", () => {
  it("returns an empty array for no lines", () => {
    expect(pairLyricsToBeats([], [1, 2, 3], [])).toEqual([]);
  });

  it("marks the first line as a phrase start", () => {
    const out = pairLyricsToBeats([line(0, 2, "a")], [], []);
    expect(out[0]?.phraseStart).toBe(true);
  });

  it("does not mutate the input lines", () => {
    const input = [line(1.04, 2, "a")];
    const copy = input.map((l) => ({ ...l }));
    pairLyricsToBeats(input, [1.0], []);
    expect(input).toEqual(copy);
  });

  it("snaps a line start to a nearby beat within tolerance", () => {
    const out = pairLyricsToBeats([line(1.04, 2, "a")], [1.0], []);
    expect(out[0]?.start).toBe(1.0);
    expect(out[0]?.snapped).toBe(true);
  });

  it("leaves a line start alone when the nearest beat is outside tolerance", () => {
    const out = pairLyricsToBeats([line(1.5, 2, "a")], [1.0], []);
    expect(out[0]?.start).toBe(1.5);
    expect(out[0]?.snapped).toBe(false);
  });

  it("honours a custom tolerance", () => {
    const out = pairLyricsToBeats([line(1.5, 2, "a")], [1.0], [], {
      beatSnapToleranceSec: 0.6,
    });
    expect(out[0]?.start).toBe(1.0);
    expect(out[0]?.snapped).toBe(true);
  });

  it("snaps to a section boundary when one is closer than any beat", () => {
    const out = pairLyricsToBeats([line(4.03, 6, "a")], [1.0], [
      { start: 4.0, end: 8.0 },
    ]);
    expect(out[0]?.start).toBe(4.0);
    expect(out[0]?.snapped).toBe(true);
  });

  it("does not snap to sections when alignToSections is false", () => {
    const out = pairLyricsToBeats([line(4.03, 6, "a")], [1.0], [
      { start: 4.0, end: 8.0 },
    ], { alignToSections: false });
    expect(out[0]?.start).toBe(4.03);
    expect(out[0]?.snapped).toBe(false);
  });

  it("starts a new phrase after a long gap", () => {
    const out = pairLyricsToBeats(
      [line(0, 2, "a"), line(5, 7, "b")],
      [],
      [],
    );
    expect(out[0]?.phraseStart).toBe(true);
    expect(out[1]?.phraseStart).toBe(true);
  });

  it("does not start a new phrase when lines are contiguous", () => {
    const out = pairLyricsToBeats(
      [line(0, 2, "a"), line(2.2, 4, "b")],
      [],
      [],
    );
    expect(out[1]?.phraseStart).toBe(false);
  });

  it("starts a new phrase on a section change even with no gap", () => {
    const out = pairLyricsToBeats(
      [line(0, 2, "a", "VERSE"), line(2.1, 4, "b", "CHORUS")],
      [],
      [],
    );
    expect(out[1]?.phraseStart).toBe(true);
  });

  it("preserves text, end, section and word data through pairing", () => {
    const input: Line[] = [
      { start: 1.04, end: 2, text: "hi", section: "VERSE", words: [{ word: "hi", start: 1.04, end: 1.5 }] },
    ];
    const out = pairLyricsToBeats(input, [1.0], []);
    expect(out[0]?.text).toBe("hi");
    expect(out[0]?.end).toBe(2);
    expect(out[0]?.section).toBe("VERSE");
    expect(out[0]?.words).toEqual(input[0]?.words);
  });
});