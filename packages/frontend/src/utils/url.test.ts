import { describe, it, expect, vi, beforeEach } from "vitest";
import { getOutputUrl, getThumbnailUrl } from "./url";

vi.mock("../services/portConfig", () => ({
  getCachedConfig: vi.fn(),
}));

import { getCachedConfig } from "../services/portConfig";

const mockGetCachedConfig = vi.mocked(getCachedConfig);

describe("getOutputUrl", () => {
  beforeEach(() => {
    mockGetCachedConfig.mockReset();
  });

  it("returns empty string for empty path", () => {
    expect(getOutputUrl("")).toBe("");
  });

  it("passes through absolute http URLs", () => {
    expect(getOutputUrl("https://example.com/file.mp4")).toBe("https://example.com/file.mp4");
  });

  it("passes through absolute https URLs", () => {
    expect(getOutputUrl("http://localhost:8000/output/audio/track.mp3")).toBe(
      "http://localhost:8000/output/audio/track.mp3",
    );
  });

  it("builds comfyui URL same-origin even when a backend config is cached", () => {
    mockGetCachedConfig.mockReturnValue({ backend_url: "http://backend:8000" } as never);
    expect(getOutputUrl("comfyui/outputs/image.png")).toBe(
      "/api/outputs/comfyui/outputs/image.png",
    );
  });

  it("builds comfyui URL with relative fallback when no cached config", () => {
    mockGetCachedConfig.mockReturnValue(null);
    expect(getOutputUrl("comfyui/outputs/image.png")).toBe(
      "/api/outputs/comfyui/outputs/image.png",
    );
  });

  it("builds output URL same-origin even when a backend config is cached", () => {
    mockGetCachedConfig.mockReturnValue({ backend_url: "http://backend:8000" } as never);
    expect(getOutputUrl("audio/track.mp3")).toBe("/output/audio/track.mp3");
  });

  it("builds output URL with relative fallback when no cached config", () => {
    mockGetCachedConfig.mockReturnValue(null);
    expect(getOutputUrl("audio/track.mp3")).toBe("/output/audio/track.mp3");
  });

  it("percent-encodes spaces and unicode in filenames, keeping slashes", () => {
    expect(
      getOutputUrl("images/audio-covers/03c5fbfd_NeoCortext - I Won\u2019t Ride.jpg"),
    ).toBe(
      "/output/images/audio-covers/03c5fbfd_NeoCortext%20-%20I%20Won%E2%80%99t%20Ride.jpg",
    );
  });

  it("percent-encodes # ? and : so they cannot truncate the URL", () => {
    expect(getOutputUrl("images/take #2?.png")).toBe("/output/images/take%20%232%3F.png");
    expect(getOutputUrl("audio/norm_preview_1.4dB:0.png")).toBe(
      "/output/audio/norm_preview_1.4dB%3A0.png",
    );
  });

  it("treats backslashes as separators, not filename characters", () => {
    expect(getOutputUrl("images\\my file.png")).toBe("/output/images/my%20file.png");
  });

  it("percent-encodes comfyui file parts the same way", () => {
    expect(getOutputUrl("comfyui/3d/my cube #1.glb")).toBe(
      "/api/outputs/comfyui/3d/my%20cube%20%231.glb",
    );
  });
});

describe("getThumbnailUrl", () => {
  it("builds the thumbnail endpoint URL with encoded segments", () => {
    expect(getThumbnailUrl("images/my pic #1.png")).toBe(
      "/api/media-library/thumbnail/images/my%20pic%20%231.png?width=480",
    );
  });

  it("returns empty string for empty path", () => {
    expect(getThumbnailUrl("")).toBe("");
  });
});
