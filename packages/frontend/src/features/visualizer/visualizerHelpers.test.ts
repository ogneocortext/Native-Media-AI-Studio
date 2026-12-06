/**
 * Track-dropdown grouping (T-VIZ-70): the Visualizer dropdown shows
 * songs grouped by source and leaves working audio out. Fixtures use
 * representative names from the real library (2026-12-06 census: 135
 * files, 69 songs after grouping).
 */
import { describe, expect, it } from "vitest";
import {
  groupVisualizerTrackFiles,
  isWorkingAudioFile,
  type LibraryFile,
} from "./visualizerHelpers";

const file = (filename: string, folder = ""): LibraryFile => ({
  filename,
  folder,
  relative_path: folder ? `${folder}/${filename}` : filename,
});

describe("isWorkingAudioFile", () => {
  it("flags whole working folders", () => {
    expect(isWorkingAudioFile(file("L4.wav", "zonos3-spike"))).toBe(true);
    expect(isWorkingAudioFile(file("take.wav", "vocal-treated"))).toBe(true);
    expect(isWorkingAudioFile(file("note.wav", "voice-inbox"))).toBe(true);
    expect(isWorkingAudioFile(file("slice.wav", "chorus-slice-experiment"))).toBe(true);
  });

  it("flags working names among the songs", () => {
    expect(isWorkingAudioFile(file("voice_maya_d62088a3.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("chiptune-demo-snes.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("aba-demo-snes-fixed.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("chorus-slice-raw-for-qc.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("A_Year_in_60_Days_chorus_slice_master.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("exp-b-chain-out.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("suno-polish-proof.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("qc-cand-sq7k_mastered.mp3", "mastered"))).toBe(true);
    expect(isWorkingAudioFile(file("Roland-Test-sc55.wav"))).toBe(true);
    expect(isWorkingAudioFile(file("fm-sweep.wav"))).toBe(true);
  });

  it("sees through hash prefixes", () => {
    expect(isWorkingAudioFile(file("deadbeef_qc-hot-test_mastered.mp3", "mastered"))).toBe(true);
    expect(isWorkingAudioFile(file("deadbeef_NeoCortext - Still I Rise.mp3"))).toBe(false);
  });

  it("keeps real songs", () => {
    expect(isWorkingAudioFile(file("9c7fc990_NeoCortext - Built This From A Dream.mp3"))).toBe(false);
    expect(isWorkingAudioFile(file("night-drive.wav"))).toBe(false);
    expect(isWorkingAudioFile(file("23084bc1_SunoV6Mini-The Last-Original-V2.2.m4a", "Suno-V6-Mini"))).toBe(false);
    expect(isWorkingAudioFile(file("SunoV6Mini-Outrun-the-Dawn.m4a", "video-extracted"))).toBe(false);
    expect(
      isWorkingAudioFile(file("9fe052c0_Clever Mistakes (Vibe Shift)_mastered.mp3", "mastered")),
    ).toBe(false);
  });
});

describe("groupVisualizerTrackFiles", () => {
  it("groups in the fixed order and drops working files", () => {
    const groups = groupVisualizerTrackFiles([
      file("SunoV6Mini-Outrun-the-Dawn.m4a", "video-extracted"),
      file("voice_maya_2630b94d.wav"),
      file("23084bc1_SunoV6Mini-The Last-Original-V2.2.m4a", "Suno-V6-Mini"),
      file("9c7fc990_NeoCortext - Built This From A Dream.mp3"),
      file("9fe052c0_Clever Mistakes (Vibe Shift)_mastered.mp3", "mastered"),
      file("L4.wav", "zonos3-spike"),
    ]);
    expect(groups.map((g) => g.id)).toEqual(["songs", "suno", "mastered", "video-extracted"]);
    expect(groups.map((g) => g.files.length)).toEqual([1, 1, 1, 1]);
    expect(groups[0].label).toBe("Songs");
    expect(groups[1].label).toBe("AI Generated — Suno");
  });

  it("gives an unknown folder its own group instead of hiding it", () => {
    const groups = groupVisualizerTrackFiles([file("new-song.wav", "brand-new-folder")]);
    expect(groups).toHaveLength(1);
    expect(groups[0].label).toBe("brand-new-folder");
    expect(groups[0].files).toHaveLength(1);
  });

  it("omits empty groups", () => {
    const groups = groupVisualizerTrackFiles([file("night-drive.wav")]);
    expect(groups.map((g) => g.id)).toEqual(["songs"]);
  });
});
