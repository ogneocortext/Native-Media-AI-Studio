import { describe, it, expect } from "vitest";
import type { BoardScene, StoryboardBoard } from "./boardTypes";
import {
  boardGates,
  boardProductionSummary,
  cutRateBand,
  keeperStats,
  sceneImageRef,
  scenePacing,
  sectionKind,
} from "./productionLogic";

function scene(partial: Partial<BoardScene>): BoardScene {
  return {
    id: "s1",
    section: "Verse 1",
    start: 0,
    end: 4,
    lyric_lines: [],
    visual: "",
    ...partial,
  };
}

function board(partial: Partial<StoryboardBoard>): StoryboardBoard {
  return {
    slug: "test-board",
    title: "Test",
    track: "track.m4a",
    duration: 60,
    scenes: [scene({})],
    ...partial,
  };
}

describe("sectionKind and cutRateBand", () => {
  it("classifies sections by name", () => {
    expect(sectionKind("Chorus 1")).toBe("chorus");
    expect(sectionKind("Bridge")).toBe("bridge");
    expect(sectionKind("Verse 2")).toBe("verse");
    expect(sectionKind("Interlude")).toBe("other");
  });

  it("maps the section names real boards use onto the bands", () => {
    expect(sectionKind("Drop 01")).toBe("chorus");
    expect(sectionKind("Build")).toBe("verse");
    expect(sectionKind("Intro")).toBe("bridge");
    expect(sectionKind("Outro")).toBe("bridge");
  });

  it("carries the process cut-rate bands", () => {
    expect(cutRateBand("verse")).toEqual({ min: 2, max: 6 });
    expect(cutRateBand("chorus")).toEqual({ min: 0.5, max: 3 });
    expect(cutRateBand("bridge")).toEqual({ min: 4, max: 10 });
    expect(cutRateBand("other")).toBeNull();
  });
});

describe("scenePacing", () => {
  it("flags a held chorus scene as long", () => {
    const pacing = scenePacing(scene({ section: "Chorus", start: 10, end: 29.2 }));
    expect(pacing.status).toBe("long");
    expect(pacing.duration).toBeCloseTo(19.2);
  });

  it("passes a verse scene inside its band", () => {
    expect(scenePacing(scene({ section: "Verse", start: 0, end: 4 })).status).toBe("in-band");
  });

  it("leaves unbanded sections alone", () => {
    expect(scenePacing(scene({ section: "Interlude", start: 0, end: 30 })).status).toBe("unbanded");
  });

  it("bands a held intro as long against the bridge band", () => {
    expect(scenePacing(scene({ section: "Intro", start: 0, end: 30 })).status).toBe("long");
  });
});

describe("keeperStats", () => {
  it("covers the window when keepers sum past it at native speed", () => {
    const stats = keeperStats(
      scene({
        start: 0,
        end: 10,
        production: {
          takes: [
            { id: "t1", file: "a.mp4", duration: 6, verdict: "keeper", crop_checked: true },
            { id: "t2", file: "b.mp4", duration: 5, verdict: "keeper", crop_checked: true },
            { id: "t3", file: "c.mp4", duration: 9, verdict: "discard" },
          ],
        },
      }),
    );
    expect(stats.keepers).toBe(2);
    expect(stats.keeperSeconds).toBe(11);
    expect(stats.covered).toBe(true);
    expect(stats.uncheckedKeepers).toBe(false);
  });

  it("reports a short window and unchecked keepers", () => {
    const stats = keeperStats(
      scene({
        start: 0,
        end: 10,
        production: {
          takes: [{ id: "t1", file: "a.mp4", duration: 4, verdict: "keeper" }],
        },
      }),
    );
    expect(stats.covered).toBe(false);
    expect(stats.uncheckedKeepers).toBe(true);
  });

  it("treats a scene with no production record as empty", () => {
    const stats = keeperStats(scene({}));
    expect(stats.takes).toBe(0);
    expect(stats.covered).toBe(false);
  });
});

describe("boardGates", () => {
  it("reports every gate open on an untouched board", () => {
    const gates = boardGates(board({}));
    expect(gates.every((gate) => !gate.done)).toBe(true);
  });

  it("closes the takes gate only when every scene has a keeper", () => {
    const withKeeper = scene({
      production: { takes: [{ id: "t1", file: "a.mp4", duration: 5, verdict: "keeper" }] },
    });
    const gates = boardGates(board({ scenes: [withKeeper, scene({ id: "s2" })] }));
    expect(gates.find((gate) => gate.id === "takes")?.done).toBe(false);
    const all = boardGates(board({ scenes: [withKeeper] }));
    expect(all.find((gate) => gate.id === "takes")?.done).toBe(true);
  });

  it("summarizes production state for the board list card", () => {
    const summary = boardProductionSummary(
      board({
        scenes: [
          scene({
            production: {
              still_status: "approved",
              takes: [{ id: "t1", file: "a.mp4", duration: 5, verdict: "keeper" }],
            },
          }),
          scene({ id: "s2" }),
        ],
      }),
    );
    expect(summary.scenes).toBe(2);
    expect(summary.stillsApproved).toBe(1);
    expect(summary.scenesWithKeepers).toBe(1);
    expect(summary.gatesTotal).toBe(5);
    expect(summary.gatesDone).toBe(0);
    expect(summary.totalSeconds).toBe(8);
    expect(summary.nextGate).toBe("Song map");
    expect(summary.logline).toBeNull();
    expect(summary.strip).toHaveLength(2);
    expect(summary.strip[0]).toMatchObject({ stillApproved: true, hasKeeper: true });
    expect(summary.strip[1]).toMatchObject({ stillApproved: false, hasKeeper: false });
  });

  it("carries the card's logline and pacing strip from the scenes", () => {
    const summary = boardProductionSummary(
      board({
        scenes: [
          scene({
            id: "a",
            section: "Chorus 1",
            start: 0,
            end: 3,
            description: "  Neon alley, rain. ",
          }),
          scene({ id: "b", section: "Verse 1", start: 3, end: 9, visual: "Fallback visual" }),
        ],
      }),
    );
    expect(summary.logline).toBe("Neon alley, rain.");
    expect(summary.totalSeconds).toBe(9);
    expect(summary.strip.map((segment) => segment.kind)).toEqual(["chorus", "verse"]);
    expect(summary.strip.map((segment) => segment.seconds)).toEqual([3, 6]);
  });

  it("prefers the approved still over the panel image for a scene's frame", () => {
    expect(
      sceneImageRef(
        scene({
          panel_image: "panels/generated.png",
          production: { still_image: "stills/approved.png" },
        }),
      ),
    ).toBe("stills/approved.png");
    expect(sceneImageRef(scene({ panel_image: "panels/generated.png" }))).toBe(
      "panels/generated.png",
    );
    expect(
      sceneImageRef(scene({ panel_image: "  ", production: { still_image: "" } })),
    ).toBeNull();
    expect(sceneImageRef(scene({}))).toBeNull();
  });

  it("carries the first scene image on the board as the card cover", () => {
    const summary = boardProductionSummary(
      board({
        scenes: [
          scene({ id: "a" }),
          scene({ id: "b", panel_image: "panels/second.png" }),
          scene({ id: "c", production: { still_image: "stills/third.png" } }),
        ],
      }),
    );
    expect(summary.coverImage).toBe("panels/second.png");
    expect(boardProductionSummary(board({})).coverImage).toBeNull();
  });

  it("closes references and grade from the production record", () => {
    const gates = boardGates(
      board({
        production: {
          references: [{ id: "car", label: "Car bible", kind: "vehicle", status: "approved" }],
          grade: { lut: "hero.cube", evolving: true },
        },
      }),
    );
    expect(gates.find((gate) => gate.id === "references")?.done).toBe(true);
    expect(gates.find((gate) => gate.id === "grade")?.done).toBe(true);
  });
});
