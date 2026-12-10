/**
 * Kinetic Typography Presets for Track-Specific Visuals
 *
 * Each preset is designed for a specific genre/mood found in the track library:
 * - Phonk/Drift: Aggressive glitch, distortion
 * - Synthwave: Neon glow, retro aesthetics
 * - Ambient/Trance: Ethereal, slow floating
 * - West Coast G-Funk: Smooth, groovy bounce
 * - UK Grime: Sharp, angular, fast
 * - Dubstep: Heavy bass impact, screen shake
 * - Lo-Fi: Warm, gentle, nostalgic
 * - Cinematic: Dramatic, orchestral swells
 */

import { animate, spring } from "animejs";
import { includesToken, normalizeSearchText } from "../visualPresets";

export interface LyricLine {
  start: number;
  end: number;
  text: string;
  section: string;
  words?: {
    word: string;
    start: number;
    end: number;
    probability?: number;
  }[];
}

export interface KineticPreset {
  id: string;
  name: string;
  description: string;
  genres: string[];
  containerClass: string;
  wordClass: string;
  /** True when the preset's enter animation splits the line into
   * per-character spans (wavy, raining, explode). The page uses this to
   * restore plain text before a non-splitting preset takes over a line
   * that a splitting preset left behind. */
  splitsChars?: boolean;
  enterAnimation: (el: HTMLElement) => void;
  exitAnimation: (el: HTMLElement) => void;
  beatAnimation?: (el: HTMLElement) => void;
}

/**
 * Split a line element's text into per-character spans for the character
 * presets (wavy, raining, explode). The spans must be inline-block: CSS
 * transforms do not apply to plain inline boxes, so a split that omits it
 * (as wavy and raining originally did) can never move, whatever the
 * animation engine does. Characters are HTML-escaped before
 * interpolation -- lyric text is user content.
 */
function escapeHtmlChar(c: string): string {
  return c === "&" ? "&amp;" : c === "<" ? "&lt;" : c === ">" ? "&gt;" : c;
}

function splitChars(el: HTMLElement): NodeListOf<Element> {
  const chars = el.textContent.split("");
  el.innerHTML = chars
    .map(
      (c) =>
        `<span class="char" style="display:inline-block">${escapeHtmlChar(c)}</span>`,
    )
    .join("");
  return el.querySelectorAll(".char");
}

/**
 * Undo splitChars: replace the per-character spans with the line's plain
 * text. A split that is never flattened leaves the spans and their last
 * animated transforms in the DOM for good -- React never re-renders the
 * line's children because the text itself never changes -- so a line that
 * ran under a character preset stayed on screen as scattered letters
 * ("character soup") after it stopped being active. Character presets
 * call this when their exit animation completes, and the page calls it
 * when a non-splitting preset takes over a split line.
 */
export function flattenChars(el: HTMLElement): void {
  const text = el.textContent;
  el.innerHTML = text.split("").map(escapeHtmlChar).join("");
}

// ============================================================
// PRESET: PHONK — Aggressive glitch, distortion
// ============================================================
const phonkPreset: KineticPreset = {
  id: "phonk",
  name: "Phonk Drift",
  description: "Aggressive glitch with RGB split and shake",
  genres: ["phonk", "drift", "trap"],
  containerClass: "kinetic-phonk",
  wordClass: "kinetic-word-phonk",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      translateX: [-30, 0],
      scale: [1.3, 1],
      duration: 200,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      translateX: [0, 30],
      scale: [1, 0.8],
      duration: 150,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      translateX: [0, 8, 0],
      ease: spring({ bounce: 0.4, duration: 100 }),
    });
  },
};

// ============================================================
// PRESET: SYNTHWAVE — Neon glow, retro grid
// ============================================================
const synthwavePreset: KineticPreset = {
  id: "synthwave",
  name: "Synthwave",
  description: "Neon glow with retro chrome aesthetics",
  genres: ["synthwave", "retro", "neon", "80s"],
  containerClass: "kinetic-synthwave",
  wordClass: "kinetic-word-synthwave",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      translateY: [40, 0],
      duration: 600,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      translateY: [0, -20],
      duration: 400,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      textShadow: [
        "0 0 10px #ff00ff, 0 0 20px #ff00ff",
        "0 0 30px #00ffff, 0 0 60px #00ffff",
        "0 0 10px #ff00ff, 0 0 20px #ff00ff",
      ],
      duration: 300,
      ease: "linear",
    });
  },
};

// ============================================================
// PRESET: AMBIENT — Ethereal, slow floating
// ============================================================
const ambientPreset: KineticPreset = {
  id: "ambient",
  name: "Ambient Flow",
  description: "Ethereal floating text with soft glow",
  genres: ["ambient", "trance", "progressive", "ethereal"],
  containerClass: "kinetic-ambient",
  wordClass: "kinetic-word-ambient",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      translateY: [20, 0],
      filter: ["blur(8px)", "blur(0px)"],
      duration: 1200,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      translateY: [0, -15],
      filter: ["blur(0px)", "blur(6px)"],
      duration: 800,
      ease: "inExpo",
    });
  },
};

// ============================================================
// PRESET: G-FUNK — Smooth, groovy bounce
// ============================================================
const gfunkPreset: KineticPreset = {
  id: "gfunk",
  name: "West Coast G-Funk",
  description: "Smooth groovy bounce with warm colors",
  genres: ["g-funk", "funk", "west coast", "smooth"],
  containerClass: "kinetic-gfunk",
  wordClass: "kinetic-word-gfunk",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      translateY: [30, 0],
      rotateZ: [-5, 0],
      duration: 500,
      ease: "outBounce",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      translateY: [0, -20],
      duration: 300,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      translateY: [0, 8, 0],
      ease: spring({ bounce: 0.4, duration: 200 }),
    });
  },
};

// ============================================================
// PRESET: GRIME — Sharp, angular, fast
// ============================================================
const grimePreset: KineticPreset = {
  id: "grime",
  name: "UK Grime",
  description: "Sharp angular entrance with fast cuts",
  genres: ["grime", "uk", "fast", "aggressive"],
  containerClass: "kinetic-grime",
  wordClass: "kinetic-word-grime",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      translateX: [-50, 0],
      skewX: [-10, 0],
      duration: 150,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      translateX: [0, 50],
      duration: 100,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      scale: [1, 1.15, 1],
      ease: spring({ bounce: 0.4, duration: 80 }),
    });
  },
};

// ============================================================
// PRESET: DUBSTEP — Heavy bass impact
// ============================================================
const dubstepPreset: KineticPreset = {
  id: "dubstep",
  name: "Dubstep Impact",
  description: "Heavy bass-reactive screen shake",
  genres: ["dubstep", "brostep", "bass", "heavy"],
  containerClass: "kinetic-dubstep",
  wordClass: "kinetic-word-dubstep",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      scale: [2, 1],
      duration: 250,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      scale: [1, 0.5],
      duration: 200,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      scale: [1, 1.25, 1],
      ease: spring({ bounce: 0.4, duration: 150 }),
    });
    animate(el, {
      translateX: [0, 6, 0],
      ease: spring({ bounce: 0.3, duration: 150 }),
    });
  },
};

// ============================================================
// PRESET: LO-FI — Warm, gentle, nostalgic
// ============================================================
const lofiPreset: KineticPreset = {
  id: "lofi",
  name: "Lo-Fi Warmth",
  description: "Warm gentle fade with nostalgic feel",
  genres: ["lo-fi", "lofi", "chill", "warm", "nostalgic"],
  containerClass: "kinetic-lofi",
  wordClass: "kinetic-word-lofi",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      duration: 800,
      ease: "outQuad",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      duration: 600,
      ease: "inQuad",
    });
  },
};

// ============================================================
// PRESET: CINEMATIC — Dramatic, orchestral
// ============================================================
const cinematicPreset: KineticPreset = {
  id: "cinematic",
  name: "Cinematic",
  description: "Dramatic orchestral swells with wide letters",
  genres: ["cinematic", "orchestral", "dramatic", "epic"],
  containerClass: "kinetic-cinematic",
  wordClass: "kinetic-word-cinematic",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      letterSpacing: ["20px", "8px"],
      duration: 1000,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      letterSpacing: ["8px", "30px"],
      duration: 600,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      letterSpacing: ["8px", "12px", "8px"],
      duration: 200,
      ease: "outQuad",
    });
  },
};

// ============================================================
// PRESET: WAVY TEXT — Sine wave character animation
// ============================================================
const wavyPreset: KineticPreset = {
  id: "wavy",
  name: "Wavy Text",
  description: "Sine wave character animation with strength control",
  genres: ["electronic", "dreamy", "soft", "flow"],
  containerClass: "kinetic-wavy",
  wordClass: "kinetic-word-wavy",
  splitsChars: true,
  enterAnimation: (el) => {
    // Split text into characters for wave effect
    const charElements = splitChars(el);
    animate(charElements, {
      y: ["-50%", "50%"],
      duration: 500,
      loop: true,
      alternate: true,
      ease: "inOut(2)",
      delay: (_el, i) => (i ?? 0) * 50,
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      scale: [1, 0.8],
      duration: 400,
      ease: "inExpo",
      onComplete: () => flattenChars(el),
    });
  },
  beatAnimation: (el) => {
    const charElements = el.querySelectorAll(".char");
    animate(charElements, {
      scale: [1, 1.2, 1],
      ease: spring({ bounce: 0.4, duration: 150 }),
      delay: (_el, i) => (i ?? 0) * 20,
    });
  },
};

// ============================================================
// PRESET: RAINING LETTERS — Letters fall into place
// ============================================================
const rainingPreset: KineticPreset = {
  id: "raining",
  name: "Raining Letters",
  description: "Letters fall into place from above",
  genres: ["hip-hop", "trap", "heavy", "impact"],
  containerClass: "kinetic-raining",
  wordClass: "kinetic-word-raining",
  splitsChars: true,
  enterAnimation: (el) => {
    const charElements = splitChars(el);
    animate(charElements, {
      y: ["100%", "0%"],
      opacity: [0, 1],
      duration: 600,
      delay: (_el, i) => (i ?? 0) * 40,
      ease: "outBounce",
    });
  },
  exitAnimation: (el) => {
    const charElements = el.querySelectorAll(".char");
    animate(charElements, {
      y: ["0%", "100%"],
      opacity: [1, 0],
      duration: 400,
      delay: (_el, i) => (i ?? 0) * 30,
      ease: "inQuad",
      onComplete: () => flattenChars(el),
    });
  },
  beatAnimation: (el) => {
    const charElements = el.querySelectorAll(".char");
    animate(charElements, {
      translateY: [0, 6, 0],
      ease: spring({ bounce: 0.4, duration: 200 }),
      delay: (_el, i) => (i ?? 0) * 15,
    });
  },
};

// ============================================================
// PRESET: 3D FLIP — 3D rotating word effect
// ============================================================
const flip3dPreset: KineticPreset = {
  id: "flip3d",
  name: "3D Flip",
  description: "3D rotating word effect with depth",
  genres: ["electronic", "future", "techno", "modern"],
  containerClass: "kinetic-flip3d",
  wordClass: "kinetic-word-flip3d",
  enterAnimation: (el) => {
    el.style.transformStyle = "preserve-3d";
    el.style.perspective = "1000px";

    animate(el, {
      rotateX: [-90, 0],
      opacity: [0, 1],
      duration: 600,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      rotateX: [0, 90],
      opacity: [1, 0],
      duration: 400,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      rotateY: [0, 18, 0],
      ease: spring({ bounce: 0.4, duration: 200 }),
    });
    animate(el, {
      scale: [1, 1.12, 1],
      ease: spring({ bounce: 0.3, duration: 200 }),
    });
  },
};

// ============================================================
// PRESET: EXPLODE — Characters scatter outward (Codrops-inspired)
// ============================================================
const explodePreset: KineticPreset = {
  id: "explode",
  name: "Explode",
  description: "Characters scatter outward from center",
  genres: ["electronic", "glitch", "experimental"],
  containerClass: "kinetic-explode",
  wordClass: "kinetic-word-explode",
  splitsChars: true,
  enterAnimation: (el) => {
    const charEls = splitChars(el);
    animate(charEls, {
      opacity: [0, 1],
      scale: [0, 1],
      duration: 500,
      delay: (_el, i) => (i ?? 0) * 30,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    const charEls = el.querySelectorAll(".char");
    animate(charEls, {
      opacity: [1, 0],
      scale: [1, 0],
      duration: 300,
      delay: (_el, i) => (i ?? 0) * 20,
      ease: "inExpo",
      onComplete: () => flattenChars(el),
    });
  },
  beatAnimation: (el) => {
    const charEls = el.querySelectorAll(".char");
    animate(charEls, {
      translateX: [0, 5, 0],
      ease: spring({ bounce: 0.4, duration: 150 }),
    });
    animate(charEls, {
      translateY: [0, -5, 0],
      ease: spring({ bounce: 0.4, duration: 150 }),
    });
    animate(charEls, {
      scale: [1, 1.15, 1],
      ease: spring({ bounce: 0.3, duration: 150 }),
    });
  },
};

// ============================================================
// PRESET: BLUR REVEAL — Blur in/out with stagger (Codrops-inspired)
// ============================================================
const blurRevealPreset: KineticPreset = {
  id: "blurReveal",
  name: "Blur Reveal",
  description: "Blur in with staggered delay",
  genres: ["ambient", "dreamy", "cinematic"],
  containerClass: "kinetic-blur-reveal",
  wordClass: "kinetic-word-blur-reveal",
  enterAnimation: (el) => {
    animate(el, {
      opacity: [0, 1],
      filter: ["blur(12px)", "blur(0px)"],
      duration: 800,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      opacity: [1, 0],
      filter: ["blur(0px)", "blur(10px)"],
      duration: 600,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      filter: ["blur(0px)", "blur(2px)", "blur(0px)"],
      duration: 200,
      ease: "outQuad",
    });
  },
};

// ============================================================
// PRESET: CLIP UP — Slide up from hidden clip (Codrops fx-style)
// ============================================================
const clipUpPreset: KineticPreset = {
  id: "clipUp",
  name: "Clip Up",
  description: "Slide up from overflow-hidden clip",
  genres: ["pop", "indie", "folk"],
  containerClass: "kinetic-clip-up",
  wordClass: "kinetic-word-clip-up",
  enterAnimation: (el) => {
    el.style.overflow = "hidden";
    animate(el, {
      translateY: ["100%", "0%"],
      opacity: [0, 1],
      duration: 600,
      ease: "outExpo",
    });
  },
  exitAnimation: (el) => {
    animate(el, {
      translateY: ["0%", "-100%"],
      opacity: [1, 0],
      duration: 400,
      ease: "inExpo",
    });
  },
  beatAnimation: (el) => {
    animate(el, {
      translateY: [0, -8, 0],
      ease: spring({ bounce: 0.4, duration: 200 }),
    });
  },
};

// ============================================================
// ENHANCED PRESETS WITH LRC TIMING SUPPORT
// ============================================================

/** Word-level animation - highlights individual words on beat */
export function animateWordsOnBeat(_el: HTMLElement, words: HTMLElement[], currentWordIdx: number) {
  words.forEach((wordEl, idx) => {
    if (idx === currentWordIdx) {
      animate(wordEl, {
        scale: [1, 1.3, 1],
        textShadow: [
          "0 0 8px currentColor",
          "0 0 24px currentColor, 0 0 48px currentColor",
          "0 0 8px currentColor",
        ],
        ease: spring({ bounce: 0.4, duration: 200 }),
      });
      wordEl.classList.add("active");
    } else {
      wordEl.classList.remove("active");
    }
  });
}

/** Section transition animation - dramatic effect on section change */
export function animateSectionTransition(el: HTMLElement, toSection: string) {
  if (toSection === "DROP" || toSection === "FINAL DROP") {
    // Explosive entrance for drops
    animate(el, {
      scale: [2.5, 1],
      opacity: [0, 1],
      rotateZ: [-5, 0],
      duration: 300,
      ease: "outExpo",
    });
  } else if (toSection === "CHORUS" || toSection === "FINAL CHORUS") {
    // Swelling entrance for chorus
    animate(el, {
      scale: [0.8, 1.1, 1],
      opacity: [0, 1],
      letterSpacing: ["15px", "8px"],
      duration: 500,
      ease: "outExpo",
    });
  } else if (toSection === "BUILD-UP") {
    // Tension building
    animate(el, {
      scale: [1, 1.05],
      opacity: [0.8, 1],
      duration: 400,
      ease: "inOutQuad",
    });
  } else {
    // Standard smooth transition
    animate(el, {
      opacity: [0, 1],
      translateY: [20, 0],
      duration: 300,
      ease: "outExpo",
    });
  }
}

/** Estimate word-level timing from line timing — syllable/char-weighted, not even split (2026 fix) */
export function estimateWordTiming(
  text: string,
  lineStart: number,
  lineEnd: number,
): { word: string; start: number; end: number }[] {
  const words = text.split(/\s+/).filter((w) => w.length > 0);
  if (words.length === 0) return [];
  const duration = Math.max(0.6, lineEnd - lineStart);
  // Weight by visible length + syllable heuristic (longer words & those with more vowels take longer)
  const weights = words.map((w) => {
    const clean = w.replace(/[^a-zA-Z0-9']/g, "");
    const syllables = Math.max(1, (clean.match(/[aeiouy]{1,2}/gi) ?? []).length);
    return Math.max(1.5, clean.length * 0.6 + syllables * 0.9);
  });
  const totalWeight = weights.reduce((a, b) => a + b, 0);
  let cursor = lineStart;
  return words.map((word, idx) => {
    const wDur = (weights[idx] / totalWeight) * duration;
    // Add tiny gap (40ms) between words except last, for readability
    const gap = idx < words.length - 1 ? 0.04 : 0;
    const start = cursor;
    const end = Math.min(lineEnd, cursor + wDur - gap);
    cursor += wDur;
    return { word, start, end: Math.max(start + 0.18, end) };
  });
}

/** Find current word index based on elapsed time */
export function findCurrentWord(words: { start: number; end: number }[], elapsed: number): number {
  for (let i = 0; i < words.length; i++) {
    if (elapsed >= words[i].start && elapsed < words[i].end) {
      return i;
    }
  }
  return -1;
}
export const kineticPresets: Record<string, KineticPreset> = {
  phonk: phonkPreset,
  synthwave: synthwavePreset,
  ambient: ambientPreset,
  gfunk: gfunkPreset,
  grime: grimePreset,
  dubstep: dubstepPreset,
  lofi: lofiPreset,
  cinematic: cinematicPreset,
  wavy: wavyPreset,
  raining: rainingPreset,
  flip3d: flip3dPreset,
  explode: explodePreset,
  blurReveal: blurRevealPreset,
  clipUp: clipUpPreset,
};

export const kineticPresetList = Object.values(kineticPresets);

function includesKineticToken(haystack: string, token: string): boolean {
  return includesToken(haystack, normalizeSearchText(token));
}

/**
 * Auto-select preset based on track characteristics. NOTE: callers pass the
 * track *name* (not just genre), so matching is token-based with word
 * boundaries — plain `includes()` misrouted "trap metal"→phonk (via "trap"),
 * "grape soda"→gfunk (via "rap"), and any "…uk…" word → grime (via "uk").
 * Catalog genres match longest-first; newer visual-preset genres map to the
 * closest kinetic preset (mirrors visualPresets.ts kineticPreset choices).
 */
export function selectPresetForTrack(genre: string, energy: number): string {
  const haystack = normalizeSearchText(genre);
  const has = (...tokens: string[]) => tokens.some((t) => includesKineticToken(haystack, t));

  // Specific multi-word genres first (longest-match wins over single words).
  if (has("trap metal", "rap metal", "nu metal")) return "dubstep";
  if (has("west coast", "g funk")) return "gfunk";
  if (has("uk garage", "grime")) return "grime";
  if (has("dance pop", "electropop", "k pop", "j pop")) return "synthwave";
  if (has("r&b", "rnb", "soul", "slow jam", "neo soul")) return "cinematic";
  if (has("indie rock", "indie folk")) return "ambient";
  if (has("drum and bass", "brostep", "dubstep")) return "dubstep";
  if (has("hip hop", "hiphop")) return "raining";
  if (has("indie", "alternative", "folk", "pop")) return "wavy";
  if (has("glitch", "experimental")) return "explode";
  if (has("dreamy")) return "blurReveal";

  // Generic catalog match, longest genre phrase first.
  const candidates: { id: string; phrase: string }[] = [];
  for (const preset of Object.values(kineticPresets)) {
    for (const genreTag of preset.genres) {
      const phrase = normalizeSearchText(genreTag);
      if (phrase) candidates.push({ id: preset.id, phrase });
    }
  }
  candidates.sort((a, b) => b.phrase.length - a.phrase.length);
  for (const c of candidates) {
    if (c.phrase === "trap") continue; // claimed by both phonk + raining; resolved explicitly above
    if (includesKineticToken(haystack, c.phrase)) return c.id;
  }
  if (has("trap", "phonk", "drift")) return "phonk";
  if (has("electronic", "dreamy", "soft", "flow")) return "wavy";
  if (has("heavy", "impact")) return "raining";
  if (has("future", "techno", "modern")) return "flip3d";
  if (energy > 0.7) return "dubstep";
  if (energy < 0.3) return "ambient";
  return "cinematic";
}
