import { describe, it, expect } from "vitest";
import { comfyPhaseLabel, comfyStatusLabel } from "./useComfyActiveProgress";

describe("comfyPhaseLabel", () => {
  it("drops the percentage while running (the bar carries it instead)", () => {
    expect(comfyStatusLabel({ status: "running", percent: 33 })).toBe("Running · 33%");
    expect(comfyPhaseLabel({ status: "running", percent: 33 })).toBe("Running");
  });

  it("keeps the step label when no percent is reported", () => {
    expect(comfyPhaseLabel({ status: "running", step: 3, total_steps: 28 })).toBe(
      "Running · step 3/28",
    );
  });

  it("passes other phases through unchanged", () => {
    expect(comfyPhaseLabel({ status: "pending", queue_position: 2 })).toBe("Queued #2");
    expect(comfyPhaseLabel({ status: "completed" })).toBe("Finalizing…");
    expect(comfyPhaseLabel(null)).toBe("Submitting…");
  });
});
