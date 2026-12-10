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

function renderPreview(presetClassName?: string): string {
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
      ...(presetClassName ? { presetClassName } : {}),
    }),
  );
}

/** Class tokens of the first element carrying the given hook class. */
function classTokens(html: string, hook: string): string[] {
  const match = new RegExp(`class="([^"]*\\b${hook}\\b[^"]*)"`).exec(html);
  if (!match) throw new Error(`no element with hook class ${hook}`);
  return match[1].split(/\s+/).filter(Boolean);
}

describe("LyricsPreview style wiring", () => {
  it("the CSS module exports every class the component composes", () => {
    for (const key of [
      "previewStage",
      "previewMeta",
      "audioBass",
      "bassBar",
      "previewLyrics",
      "previewSection",
      "previewLines",
      "previewLine",
      "previewLine--active",
      "previewLine--past",
      "previewLine--empty",
      "word",
    ] as const) {
      expect(styles[key], `module class ${key}`).toBeTruthy();
    }
  });

  it("the stage renders no empty preview box, and the bass meter sits in the meta row (T-VIZ-85)", () => {
    const html = renderPreview();
    // Until T-VIZ-85 the stage opened with a 320px .previewBg box (grid
    // overlay + bass pill) that nothing could ever render into.
    expect(html).not.toContain("kt-preview-bg");
    expect(html).not.toContain("kt-preview-grid");
    expect(html).toContain("kt-preview-meta");
    expect(html).toContain("kt-audio-bass");
    expect(html).toContain("kt-bass-bar");
  });

  it("far lines stay readable: opacity floor 0.35 and no distance blur (T-VIZ-85)", () => {
    const many: LyricLine[] = Array.from({ length: 6 }, (_, i) => ({
      start: i * 4,
      end: i * 4 + 4,
      text: `Line number ${i}`,
      section: "Verse",
    }));
    const html = renderToStaticMarkup(
      createElement(LyricsPreview, {
        lines: many,
        currentLineIndex: 0,
        currentLine: many[0],
        fontSize: 40,
        glowIntensity: 0.5,
        currentColor: "#a78bfa",
        showSectionLabel: true,
        elapsed: 1,
        previewRef: { current: null },
      }),
    );
    const farTag = /<div[^>]*data-line-index="5"[^>]*>/.exec(html);
    if (!farTag) throw new Error("no far line rendered");
    const style = /style="([^"]*)"/.exec(farTag[0])?.[1] ?? "";
    expect(style).toContain("opacity:0.35");
    expect(html).not.toContain("blur(");
    expect(style).not.toMatch(/transition:[^;]*font-size/);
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

  it("the current line carries the module active class, not only the kt hook (T-VIZ-83)", () => {
    const html = renderPreview();
    const tokens = classTokens(html, "kt-preview-line--active");
    // The module's .previewLine--active rules (background, border, glow
    // shadow) sat dead until the component composed the hashed class;
    // the bare kt-* hook has no stylesheet anywhere.
    expect(tokens).toContain(styles["previewLine--active"]);
  });

  it("the current line's inline transition leaves transform and opacity to the preset animations (T-VIZ-83)", () => {
    const html = renderPreview();
    const tag = /<div[^>]*kt-preview-line--active[^>]*>/.exec(html);
    if (!tag) throw new Error("no active line rendered");
    const style = /style="([^"]*)"/.exec(tag[0])?.[1] ?? "";
    expect(style).toContain("transition:");
    // anime.js writes transform/opacity inline every frame; a CSS
    // transition on either damps the writes into invisibility.
    expect(style).not.toMatch(/transition:[^;]*transform/);
    expect(style).not.toMatch(/transition:[^;]*opacity/);
  });

  it("the stage carries the active preset's container class when one is passed (T-VIZ-83)", () => {
    const html = renderPreview("kinetic-phonk");
    expect(classTokens(html, "kt-preview-stage")).toContain("kinetic-phonk");
  });
});
