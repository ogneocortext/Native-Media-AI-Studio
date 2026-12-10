/**
 * Regression test for the Kinetic Typography preview stage (T-VIZ-76).
 *
 * LyricsPreview rendered with global `kt-preview-*` class names that no
 * stylesheet defines, while its intended styles sat unused in
 * KineticTypography.module.css under the parallel `.preview-*` names.
 * The stage box, lyric column layout, and word styling never reached the
 * component: the preview rendered unstyled and the active line spilled
 * outside the stage. The component now composes the CSS-module classes
 * alongside the `kt-*` hook classes (the hooks stay because the parent
 * page queries them for its beat/line animations).
 *
 * The frontend suite is pure-node by design, so this renders through
 * react-dom/server and inspects the emitted class attributes.
 */
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { LyricLine } from "../../visualizer/components/KineticPresets";
import { LyricsPreview } from "./LyricsPreview";
import styles from "../KineticTypography.module.css";

const LINES: LyricLine[] = [
  { start: 0, end: 4, text: "First line of the song", section: "Verse" },
  { start: 4, end: 8, text: "Second line follows it", section: "Verse" },
];

function renderPreview(): string {
  return renderToStaticMarkup(
    createElement(LyricsPreview, {
      lines: LINES,
      currentLineIndex: 0,
      currentLine: LINES[0],
      fontSize: 40,
      glowIntensity: 0.5,
      currentColor: "#a78bfa",
      showSectionLabel: true,
      elapsed: 1,
      previewRef: { current: null },
    }),
  );
}

/** Class tokens of the first element carrying the given hook class. */
function classTokens(html: string, hook: string): string[] {
  const match = html.match(new RegExp(`class="([^"]*\\b${hook}\\b[^"]*)"`));
  if (!match) throw new Error(`no element with hook class ${hook}`);
  return match[1].split(/\s+/).filter(Boolean);
}

describe("LyricsPreview style wiring", () => {
  it("the CSS module exports every class the component composes", () => {
    for (const key of [
      "previewStage",
      "previewBg",
      "previewGrid",
      "audioBass",
      "bassBar",
      "previewLyrics",
      "previewSection",
      "previewLines",
      "previewLine",
      "word",
    ] as const) {
      expect(styles[key], `module class ${key}`).toBeTruthy();
    }
  });

  it("stage, lines window, and lines carry module classes next to the kt hooks", () => {
    const html = renderPreview();
    for (const hook of ["kt-preview-stage", "kt-preview-lines"]) {
      const tokens = classTokens(html, hook);
      expect(tokens.length, `${hook} should carry a module class too`).toBeGreaterThan(1);
      expect(tokens).not.toContain("undefined");
    }
    const lineTokens = classTokens(html, "kt-preview-line--active");
    expect(lineTokens.length).toBeGreaterThan(2);
    expect(lineTokens).not.toContain("undefined");
  });
});
