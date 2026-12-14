import { describe, it, expect } from "vitest";
import { RATING_PRESETS, applyRatingPreset, detectRatingPreset } from "./ratingPresets";

const byId = (id: string) => RATING_PRESETS.find((p) => p.id === id) ?? null;

describe("applyRatingPreset", () => {
  it("applies the explicit stack to empty fields", () => {
    const out = applyRatingPreset("", "", byId("explicit"));
    expect(out.prompt).toBe(
      "explicit, completely nude, no clothes, no shirt, no bra, nipples, pussy",
    );
    expect(out.negativePrompt).toBe("clothes, shirt, bra, panties, sheets, blanket");
  });

  it("keeps the user's own tags and leads with the rating tags", () => {
    const out = applyRatingPreset(
      "1girl, maya, on bed, masterpiece, high score",
      "lowres, bad hands",
      byId("nsfw"),
    );
    expect(out.prompt).toBe(
      "nsfw, completely nude, no clothes, no shirt, no bra, 1girl, maya, on bed, masterpiece, high score",
    );
    expect(out.negativePrompt).toBe(
      "lowres, bad hands, clothes, shirt, bra, panties, sheets, blanket",
    );
  });

  it("switching presets removes the previous preset's tags exactly", () => {
    const first = applyRatingPreset("1girl, on bed", "lowres", byId("explicit"));
    const second = applyRatingPreset(first.prompt, first.negativePrompt, byId("safe"));
    expect(second.prompt).toBe("safe, 1girl, on bed");
    expect(second.negativePrompt).toBe("lowres, nsfw, sensitive");
  });

  it("None strips every preset-owned tag and nothing else", () => {
    const first = applyRatingPreset("1girl, on bed", "lowres", byId("nsfw"));
    const cleared = applyRatingPreset(first.prompt, first.negativePrompt, null);
    expect(cleared.prompt).toBe("1girl, on bed");
    expect(cleared.negativePrompt).toBe("lowres");
  });

  it("does not duplicate a negative tag the user already wrote", () => {
    const out = applyRatingPreset("", "blurry, clothes", byId("nsfw"));
    expect(out.negativePrompt).toBe("blurry, clothes, shirt, bra, panties, sheets, blanket");
  });
});

describe("detectRatingPreset", () => {
  it("detects each preset from its signature tag", () => {
    expect(detectRatingPreset("explicit, 1girl", "")).toBe("explicit");
    expect(detectRatingPreset("nsfw, 1girl", "")).toBe("nsfw");
    expect(detectRatingPreset("sensitive, 1girl", "")).toBe("sensitive");
    expect(detectRatingPreset("safe, 1girl", "nsfw, sensitive")).toBe("safe");
  });

  it("prefers the strongest rating when several are present", () => {
    expect(detectRatingPreset("sensitive, explicit, 1girl", "")).toBe("explicit");
  });

  it("returns null for an unrated prompt", () => {
    expect(detectRatingPreset("1girl, on bed", "lowres")).toBeNull();
    expect(detectRatingPreset("", "")).toBeNull();
  });
});
