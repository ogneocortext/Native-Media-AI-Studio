import { describe, it, expect, vi } from "vitest";
import { preloadRoute, registerRouteLoader } from "./routePreloader";

describe("preloadRoute", () => {
  it("preloads an exactly registered path", async () => {
    const loader = vi.fn(async () => "exact-module");
    registerRouteLoader("/exact/page", loader);
    await expect(preloadRoute("/exact/page")).resolves.toBe("exact-module");
    expect(loader).toHaveBeenCalledTimes(1);
  });

  it("resolves a concrete path through a parameterized pattern", async () => {
    const loader = vi.fn(async () => "library-module");
    registerRouteLoader("/library/:fileType?", loader);
    await expect(preloadRoute("/library/video")).resolves.toBe("library-module");
    expect(loader).toHaveBeenCalledTimes(1);
  });

  it("matches the pattern when the optional param is absent", async () => {
    const loader = vi.fn(async () => "songs-module");
    registerRouteLoader("/songs/:genre?", loader);
    await expect(preloadRoute("/songs")).resolves.toBe("songs-module");
    expect(loader).toHaveBeenCalledTimes(1);
  });

  it("does not match a pattern when a static segment differs", () => {
    registerRouteLoader("/art/:kind?", async () => "art-module");
    expect(preloadRoute("/music/rock")).toBeNull();
  });

  it("does not match a pattern when the path has extra segments", () => {
    registerRouteLoader("/clips/:clipId?", async () => "clips-module");
    expect(preloadRoute("/clips/abc/extra")).toBeNull();
  });

  it("returns null for a path with no registration at all", () => {
    expect(preloadRoute("/nowhere/at/all")).toBeNull();
  });
});
