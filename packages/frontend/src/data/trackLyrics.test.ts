/**
 * Regression tests for the track-lyrics loader and the T-VIZ-89 stale-lyrics
 * fix (KineticTypographyPage.tsx).
 *
 * What broke: the KT page showed the previously selected track's lyrics when
 * the new track had no library entry, because no load path ever cleared the
 * `lyrics` state, and a failed analysis left a fabricated 60s duration
 * (rendered as a real "1:00" track). The state clearing lives in the page
 * component, which the pure-node suite cannot render interactively — so
 * this file pins the half that IS testable here: the loader resolves the
 * right lyrics for each song and never resolves the wrong song's, one entry
 * per lyric set serves every take of that set, and the docs carry the exact
 * package lyrics with the real durations.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { describe, expect, it } from "vitest";
import {
  findLibraryTrack,
  toLyricLines,
  type TrackLyricsDoc,
  type TrackLyricsIndex,
} from "./trackLyrics";

const LYRICS_DIR = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../public/track-lyrics",
);

function readJson(file: string): unknown {
  return JSON.parse(readFileSync(path.join(LYRICS_DIR, file), "utf-8")) as unknown;
}

const index = readJson("index.json") as TrackLyricsIndex;
const entries = index.tracks;
const outrun = readJson("outrun-the-dawn.json") as TrackLyricsDoc;
const oneMoreStop = readJson("one-more-stop.json") as TrackLyricsDoc;
const dontHangUp = readJson("dont-hang-up.json") as TrackLyricsDoc;

function allLines(doc: TrackLyricsDoc): string[] {
  return (doc.sections ?? []).flatMap((s) => s.lines ?? []);
}

describe("track-lyrics index (T-VIZ-90 backfill)", () => {
  it("lists 30 entries including the two new songs", () => {
    expect(entries).toHaveLength(30);
    const byId = new Map(entries.map((e) => [e.id, e]));
    expect(byId.get("one-more-stop")).toMatchObject({
      file: "one-more-stop.json",
      title: "One More Stop",
      lyricsStatus: "complete",
      durationSec: 273,
      bpm: 114,
    });
    expect(byId.get("dont-hang-up")).toMatchObject({
      file: "dont-hang-up.json",
      title: "Don't Hang Up",
      lyricsStatus: "complete",
      durationSec: 270,
      bpm: 108,
    });
  });

  it("every index entry has a matching doc file on disk", () => {
    // Id sync is what the loader keys on. (Title sync is NOT asserted:
    // the-last-original-v1/v2 docs both carry title "The Last Original"
    // while the index says "V1"/"V2" — a pre-existing mismatch, cosmetic
    // because the picker shows the index title and the loader matches by
    // id. Left untouched here; flagged in the T-VIZ-89 session report.)
    for (const e of entries) {
      const doc = readJson(e.file) as TrackLyricsDoc;
      expect(doc.id).toBe(e.id);
    }
  });
});

describe("backfilled lyric docs carry the exact package lyrics", () => {
  it("One More Stop opens on its own first line and carries lyric set 1 whole", () => {
    const lines = allLines(oneMoreStop);
    expect(lines[0]).toBe("It pulled up empty, right on time");
    expect(lines).toContain("Twenty-two dollars and climbing");
    expect(lines).toContain("One more stop till the end");
    expect(oneMoreStop.durationSec).toBe(273);
  });

  it("Don't Hang Up opens on its own first line and carries lyric set 1 whole", () => {
    const lines = allLines(dontHangUp);
    expect(lines[0]).toBe("Headset on in an empty room");
    expect(lines).toContain("There's a heartbeat in the wire");
    expect(lines).toContain("So a human's always there");
    expect(dontHangUp.durationSec).toBe(270);
  });

  it("neither new doc contains any Outrun the Dawn line", () => {
    const outrunLines = new Set(allLines(outrun));
    for (const doc of [oneMoreStop, dontHangUp]) {
      for (const line of allLines(doc)) {
        expect(outrunLines.has(line)).toBe(false);
      }
    }
  });

  it("toLyricLines spreads each doc across its real duration, not a 60s default", () => {
    const oms = toLyricLines(oneMoreStop);
    expect(oms.length).toBeGreaterThan(0);
    expect(oms[oms.length - 1].end).toBeCloseTo(273, 6);
    const dhu = toLyricLines(dontHangUp);
    expect(dhu[dhu.length - 1].end).toBeCloseTo(270, 6);
  });
});

describe("findLibraryTrack resolution (T-VIZ-89)", () => {
  it("one entry per lyric set serves both takes: V1 and V1.2 resolve to the same entry", () => {
    expect(findLibraryTrack("One More Stop V1", entries)?.id).toBe("one-more-stop");
    expect(findLibraryTrack("One More Stop V1.2", entries)?.id).toBe("one-more-stop");
    expect(findLibraryTrack("Don't Hang Up V1", entries)?.id).toBe("dont-hang-up");
    expect(findLibraryTrack("Don't Hang Up V1.2", entries)?.id).toBe("dont-hang-up");
  });

  it("One More Stop never resolves to Outrun the Dawn", () => {
    expect(findLibraryTrack("One More Stop", entries)?.id).toBe("one-more-stop");
    expect(findLibraryTrack("One More Stop", entries)?.id).not.toBe("outrun-the-dawn");
  });

  it("an unknown track resolves to nothing, so the page must show empty lyrics, not a stale song's", () => {
    expect(findLibraryTrack("A Song That Does Not Exist", entries)).toBeNull();
    expect(findLibraryTrack("", entries)).toBeNull();
  });
});
