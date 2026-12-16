import { describe, expect, it } from "vitest";
import { groupFilesByTrack, trackTokens } from "./trackGrouping";
import type { MediaFile } from "./hooks/useMediaFiles";

function file(filename: string, fileType: string, modified: string): MediaFile {
  return {
    filename,
    path: `output/${filename}`,
    relative_path: filename,
    file_type: fileType,
    size_bytes: 1,
    created_at: modified,
    modified_at: modified,
    cover_image: null,
    has_cover: false,
    metadata: {},
    job_id: null,
  };
}

const WROD_AUDIO = file("what-real-ones-do-v3.wav", "audio", "2026-12-15T10:00:00Z");
const WROD_STEM = file("what-real-ones-do-vocals.wav", "audio", "2026-12-15T11:00:00Z");
const WROD_SKY = file("what-real-ones-do-lyrics-sky-full-2026-12-16.mp4", "video", "2026-12-16T03:00:00Z");
const WROD_IFACE = file("what-real-ones-do-godot-interface-clampfix-2026-12-16.mp4", "video", "2026-12-16T05:00:00Z");
const OUTRUN = file("outrun-the-dawn-rough-cut-v4-1.mp4", "video", "2026-12-10T00:00:00Z");
const LOOSE = file("field-recording-rain.mp3", "audio", "2026-12-12T00:00:00Z");

describe("trackTokens", () => {
  it("drops versions, dates, and processing tokens", () => {
    expect(trackTokens("What-Real-Ones-Do-V3.2-dereverb-HQ.wav")).toEqual([
      "what",
      "real",
      "ones",
      "do",
    ]);
  });
});

describe("groupFilesByTrack", () => {
  it("groups a track's videos with its audio", () => {
    const { ordered, byPath } = groupFilesByTrack([WROD_SKY, OUTRUN, WROD_AUDIO, WROD_IFACE, WROD_STEM]);
    const wrod = [WROD_AUDIO, WROD_STEM, WROD_SKY, WROD_IFACE].map((f) => f.filename);
    for (const name of wrod) {
      expect(byPath.get(name)?.label).toBe("What Real Ones Do");
      expect(byPath.get(name)?.count).toBe(4);
    }
    // The group's members are contiguous in the ordered list.
    const positions = wrod.map((name) => ordered.findIndex((f) => f.filename === name));
    expect(Math.max(...positions) - Math.min(...positions)).toBe(3);
  });

  it("leaves singletons ungrouped", () => {
    const { byPath } = groupFilesByTrack([WROD_AUDIO, OUTRUN, LOOSE]);
    expect(byPath.has(OUTRUN.filename)).toBe(false);
    expect(byPath.has(LOOSE.filename)).toBe(false);
  });

  it("orders groups by their newest member", () => {
    const older = file("alpha-song-v1.wav", "audio", "2026-12-01T00:00:00Z");
    const olderVid = file("alpha-song-video.mp4", "video", "2026-12-02T00:00:00Z");
    const { ordered } = groupFilesByTrack([older, WROD_AUDIO, olderVid, WROD_STEM]);
    expect(ordered[0].filename).toBe(WROD_AUDIO.filename);
  });
});
