/**
 * Regression test for the Kinetic Typography transport bar (T-VIZ-86).
 *
 * TransportBar was built from global kt-* classes that no stylesheet
 * defines, so it rendered as raw browser defaults, used emoji glyphs as
 * its play/pause icons, and its Retry button called onTogglePlay (it
 * toggled playback instead of retrying the failed job). The component
 * now composes the page CSS module's transport classes, uses Lucide
 * icons, and calls the dedicated onRetry callback.
 *
 * Pure-node suite: renders through react-dom/server and inspects the
 * emitted markup, matching the LyricsPreview test pattern.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { TransportBar } from "./TransportBar";
import styles from "../KineticTypography.module.css";

function renderTransport(extra: Record<string, unknown> = {}): string {
  return renderToStaticMarkup(
    createElement(TransportBar, {
      isPlaying: false,
      elapsed: 12,
      duration: 209,
      volume: 0.8,
      onTogglePlay: vi.fn(),
      onSeek: vi.fn(),
      onVolumeChange: vi.fn(),
      videoJob: null,
      videoJobStatus: null,
      videoJobError: null,
      ...extra,
    }),
  );
}

describe("TransportBar styling and actions", () => {
  it("composes the CSS module transport classes, not only kt hooks", () => {
    const html = renderTransport();
    expect(html).toContain(styles.transportContent);
    expect(html).toContain(styles.playBtn);
    expect(html).toContain(styles.seekBar);
    expect(html).toContain(styles.volumeBar);
    expect(html).toContain(styles.timeDisplay);
  });

  it("uses icon glyphs from Lucide, not emoji text", () => {
    const html = renderTransport();
    expect(html).not.toContain("▶");
    expect(html).not.toContain("⏸");
    expect(html).toContain("<svg");
  });

  it("shows Retry only with an error and an onRetry handler", () => {
    const withRetry = renderTransport({
      videoJobError: "render failed",
      onRetry: vi.fn(),
    });
    expect(withRetry).toContain("render failed");
    expect(withRetry).toContain("Retry");
    expect(withRetry).toContain(styles.jobStatusError);

    const withoutHandler = renderTransport({ videoJobError: "render failed" });
    expect(withoutHandler).not.toContain("Retry");
  });
});
