import { describe, it, expect, vi } from "vitest";

// The mock models the stricter anime.js 4.5 Spring surface on purpose: a
// Spring carries an `ease` function and its parameters, and it has NO
// `stretch` method. The repo runs anime.js 5 now, whose Spring does have
// stretch(), but preset code must not depend on it -- keeping the mock
// strict means the suite still catches a preset that reaches for a Spring
// method outside the ease-slot contract (the T-VIZ-75 defect class).
vi.mock("animejs", () => ({
  animate: vi.fn(() => ({ play: vi.fn(), stretch: vi.fn() })),
  spring: vi.fn((params: Record<string, unknown> = {}) => ({
    ...params,
    ease: (t: number) => t,
  })),
}));

import { animate, spring } from "animejs";
import {
  kineticPresetList,
  animateWordsOnBeat,
  animateSectionTransition,
  flattenChars,
} from "./KineticPresets";

const animateMock = vi.mocked(animate);
const springMock = vi.mocked(spring);

function stubElement(): HTMLElement {
  return {
    style: {},
    textContent: "hello world",
    innerHTML: "",
    classList: { add: vi.fn(), remove: vi.fn() },
    querySelectorAll: () => [],
  } as unknown as HTMLElement;
}

describe("KineticPresets animations", () => {
  it("every preset animation runs without throwing", () => {
    for (const preset of kineticPresetList) {
      const el = stubElement();
      expect(() => preset.enterAnimation(el), preset.id).not.toThrow();
      expect(() => preset.exitAnimation(el), preset.id).not.toThrow();
      const beat = preset.beatAnimation;
      if (beat) {
        expect(() => beat(el), preset.id).not.toThrow();
      }
    }
    expect(() =>
      animateWordsOnBeat(stubElement(), [stubElement()], 0),
    ).not.toThrow();
    expect(() => animateSectionTransition(stubElement(), "DROP")).not.toThrow();
    expect(() => animateSectionTransition(stubElement(), "VERSE")).not.toThrow();
  });

  it("character presets split the line into inline-block char spans", () => {
    for (const id of ["wavy", "raining", "explode"]) {
      const preset = kineticPresetList.find((p) => p.id === id);
      if (!preset) throw new Error(`missing preset ${id}`);
      const el = stubElement();
      preset.enterAnimation(el);
      // CSS transforms do not apply to plain inline boxes: without
      // display:inline-block the spans could never move, whatever the
      // animation engine does (the original wavy/raining defect, T-VIZ-83).
      expect(el.innerHTML, id).toContain('class="char"');
      expect(el.innerHTML, id).toContain("display:inline-block");
    }
  });

  it("character splitting escapes HTML in lyric text", () => {
    const preset = kineticPresetList.find((p) => p.id === "wavy");
    if (!preset) throw new Error("missing preset wavy");
    const el = stubElement();
    el.textContent = "a<b>&";
    preset.enterAnimation(el);
    expect(el.innerHTML).toContain("&lt;");
    expect(el.innerHTML).toContain("&gt;");
    expect(el.innerHTML).toContain("&amp;");
    expect(el.innerHTML).not.toContain("<b>");
  });

  it("beat animations never pass a bare spring as a property value", () => {
    for (const preset of kineticPresetList) {
      if (!preset.beatAnimation) continue;
      animateMock.mockClear();
      springMock.mockClear();
      preset.beatAnimation(stubElement());
      expect(animateMock, preset.id).toHaveBeenCalled();
      for (const call of animateMock.mock.calls) {
        const params = call[1] as Record<string, unknown>;
        for (const [key, value] of Object.entries(params)) {
          if (key === "ease" || key === "delay") continue;
          const asSpring = value as { ease?: unknown } | null;
          expect(
            typeof asSpring?.ease,
            `${preset.id}.${key} must not be a bare spring`,
          ).not.toBe("function");
        }
      }
      // Presets that pulse with a spring (some use plain keyframes instead)
      // create it with a perceived duration -- the value the old code passed
      // to the nonexistent Spring.stretch() -- and hand it to animate() in
      // the ease slot, which is where anime.js looks for a Spring.
      if (springMock.mock.calls.length > 0) {
        for (const call of springMock.mock.calls) {
          expect(typeof call[0]?.duration, preset.id).toBe("number");
        }
        const eases = animateMock.mock.calls.map(
          (call) =>
            (call[1] as Record<string, unknown>).ease as
              | { ease?: unknown }
              | undefined,
        );
        expect(
          eases.some((ease) => typeof ease?.ease === "function"),
          preset.id,
        ).toBe(true);
      }
    }
  });

  // T-VIZ-84: a split that is never flattened leaves the char spans and
  // their last animated transforms in the DOM for good (React never
  // re-renders the line's children), so lines that ran under a character
  // preset stayed on screen as scattered letters after rotating out.
  it("only the character presets declare splitsChars", () => {
    for (const preset of kineticPresetList) {
      const splits = ["wavy", "raining", "explode"].includes(preset.id);
      expect(Boolean(preset.splitsChars), preset.id).toBe(splits);
    }
  });

  it("flattenChars restores plain text and escapes it", () => {
    const el = stubElement();
    el.innerHTML = '<span class="char">s</span><span class="char">o</span>';
    el.textContent = "a<b&c";
    flattenChars(el);
    expect(el.innerHTML).toBe("a&lt;b&amp;c");
  });

  it("character preset exits flatten the line when they complete", () => {
    for (const id of ["wavy", "raining", "explode"]) {
      const preset = kineticPresetList.find((p) => p.id === id);
      if (!preset) throw new Error(`missing preset ${id}`);
      const el = stubElement();
      preset.enterAnimation(el);
      expect(el.innerHTML, id).toContain('class="char"');
      animateMock.mockClear();
      preset.exitAnimation(el);
      const exitCall = animateMock.mock.calls.at(-1);
      const params = exitCall?.[1] as
        | { onComplete?: () => void }
        | undefined;
      expect(typeof params?.onComplete, id).toBe("function");
      params?.onComplete?.();
      expect(el.innerHTML, id).toBe("hello world");
    }
  });
});
