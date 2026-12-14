import { describe, expect, it } from "vitest";
import { middleTruncateFilename } from "./FileCard";

describe("middleTruncateFilename (T-PLT-178)", () => {
  it("leaves short names alone", () => {
    expect(middleTruncateFilename("shot.png")).toBe("shot.png");
  });

  it("keeps the extension and the tail of the stem", () => {
    const out = middleTruncateFilename("animagine-xl-detail-liefront_00002_.png", 30);
    expect(out.length).toBeLessThanOrEqual(30);
    expect(out.endsWith("0002_.png")).toBe(true);
    expect(out).toContain("\u2026");
  });

  it("distinguishes an original from its upscale", () => {
    const a = middleTruncateFilename("NativeMediaAI_00013_.png", 24);
    const b = middleTruncateFilename("NativeMediaAI_00013_upscaled_2x.png", 24);
    expect(a).not.toBe(b);
    expect(b.endsWith(".png")).toBe(true);
  });

  it("handles names with no extension", () => {
    const out = middleTruncateFilename("a-very-long-name-without-extension", 16);
    expect(out.length).toBeLessThanOrEqual(16);
    expect(out).toContain("\u2026");
  });
});
