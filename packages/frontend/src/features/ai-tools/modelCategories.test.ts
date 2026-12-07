import { describe, it, expect } from "vitest";
import type { OllamaModel } from "../../services/api";
import { groupModelsByRole, modelCategoryId } from "./modelCategories";

function model(partial: Partial<OllamaModel>): OllamaModel {
  return { name: "model", size: 0, ...partial };
}

// The owner's installed library on 2026-12-07, with the capabilities and
// VRAM estimates the page itself displays.
const LIBRARY: OllamaModel[] = [
  model({ name: "qwen3.5:4b", capabilities: ["vision", "thinking", "tools"], vram_estimate_mb: 4755 }),
  model({ name: "llama3.1:8b", capabilities: ["tools"], vram_estimate_mb: 7039 }),
  model({ name: "gemma4:e2b-it-qat", capabilities: ["vision", "thinking", "tools"], vram_estimate_mb: 6203 }),
  model({ name: "bonsai-2:4b", capabilities: ["vision", "thinking", "tools"], vram_estimate_mb: 2259 }),
  model({ name: "bonsai-2:9b", capabilities: ["vision", "thinking", "tools"], vram_estimate_mb: 4550 }),
  model({ name: "llama3.2:3b", capabilities: ["tools"], vram_estimate_mb: 2889 }),
  model({ name: "glm-5.3:cloud", capabilities: ["thinking", "tools"] }),
  model({
    name: "hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0",
    capabilities: ["vision", "thinking", "tools"],
    vram_estimate_mb: 6773,
  }),
  model({ name: "qwen3-vl:4b-instruct", capabilities: ["vision", "tools"], vram_estimate_mb: 4774 }),
  model({ name: "moondream:latest", capabilities: ["vision"], vram_estimate_mb: 2487 }),
];

describe("modelCategoryId", () => {
  it("classifies the installed library by role", () => {
    expect(modelCategoryId(LIBRARY[0])).toBe("multimodal");
    expect(modelCategoryId(LIBRARY[1])).toBe("text");
    expect(modelCategoryId(LIBRARY[6])).toBe("cloud");
    expect(modelCategoryId(LIBRARY[8])).toBe("vision");
    expect(modelCategoryId(LIBRARY[9])).toBe("vision");
  });

  it("sends capability-less task models to other", () => {
    expect(modelCategoryId(model({ name: "nomic-embed-text", capabilities: ["embedding"] }))).toBe(
      "other",
    );
  });

  it("lets the cloud marker win over capabilities", () => {
    expect(
      modelCategoryId(model({ name: "gpt-oss:120b-cloud", capabilities: ["vision", "tools"] })),
    ).toBe("cloud");
  });
});

describe("groupModelsByRole", () => {
  it("groups the whole library, lightest first inside each group", () => {
    const groups = groupModelsByRole(LIBRARY);
    expect(groups.map((g) => g.category.id)).toEqual(["multimodal", "vision", "text", "cloud"]);
    expect(groups[0].models.map((m) => m.name)).toEqual([
      "bonsai-2:4b",
      "bonsai-2:9b",
      "qwen3.5:4b",
      "gemma4:e2b-it-qat",
      "hf.co/lmstudio-community/Bonsai-27B-GGUF:Q1_0",
    ]);
    expect(groups[1].models.map((m) => m.name)).toEqual(["moondream:latest", "qwen3-vl:4b-instruct"]);
    expect(groups[2].models.map((m) => m.name)).toEqual(["llama3.2:3b", "llama3.1:8b"]);
    expect(groups[3].models.map((m) => m.name)).toEqual(["glm-5.3:cloud"]);
  });

  it("omits empty groups", () => {
    const groups = groupModelsByRole([LIBRARY[1]]);
    expect(groups).toHaveLength(1);
    expect(groups[0].category.id).toBe("text");
  });
});
