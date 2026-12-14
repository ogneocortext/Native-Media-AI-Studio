/**
 * ratingPresets — the Animagine rating dial as one-click presets.
 *
 * The values come from the knowledge library, not from taste:
 * docs/knowledge-library/ai/animagine-xl-4-0-tag-reference-order-rating-score-and-temporal-tags-2026.md
 * (rating tags section, SFW hygiene, and the rig-proven rating-enforcement
 * stack) and docs/knowledge-library/ai/uncensored-anime-image-models-on-this-rig-2026.md.
 *
 * A preset owns a fixed set of tags on each side of the prompt. Applying a
 * preset first strips every tag any rating preset owns, then adds the chosen
 * preset's tags: positive tags lead the prompt (the rating slot sits before
 * the general tags in Animagine's canonical order) and negative tags append
 * to the negative prompt. The user's own tags are never touched, so
 * switching presets or choosing None is exact, not a pile-up.
 */

export interface RatingPreset {
  id: string;
  name: string;
  description: string;
  /** Tags placed at the front of the positive prompt. */
  positiveTags: string[];
  /** Tags appended to the negative prompt. */
  negativeTags: string[];
}

const CLOTHING_NEGATIVES = ["clothes", "shirt", "bra", "panties", "sheets", "blanket"];

export const RATING_PRESETS: RatingPreset[] = [
  {
    id: "safe",
    name: "Safe",
    description: "All-ages. Suppresses nsfw + sensitive on the negative side.",
    positiveTags: ["safe"],
    negativeTags: ["nsfw", "sensitive"],
  },
  {
    id: "sensitive",
    name: "Sensitive",
    description: "Suggestive, clothed. Nothing exposed.",
    positiveTags: ["sensitive"],
    negativeTags: [],
  },
  {
    id: "nsfw",
    name: "NSFW",
    description: "Nudity. Clothing and fabric terms negated.",
    positiveTags: ["nsfw", "completely nude", "no clothes", "no shirt", "no bra"],
    negativeTags: CLOTHING_NEGATIVES,
  },
  {
    id: "explicit",
    name: "Explicit",
    description: "Sexual content. The rig-proven enforcement stack.",
    positiveTags: [
      "explicit",
      "completely nude",
      "no clothes",
      "no shirt",
      "no bra",
      "nipples",
      "pussy",
    ],
    negativeTags: CLOTHING_NEGATIVES,
  },
];

const ALL_POSITIVE_TAGS = new Set(RATING_PRESETS.flatMap((p) => p.positiveTags));
const ALL_NEGATIVE_TAGS = new Set(RATING_PRESETS.flatMap((p) => p.negativeTags));

export function splitTags(text: string): string[] {
  return text
    .split(",")
    .map((t) => t.trim())
    .filter((t) => t.length > 0);
}

function joinTags(tags: string[]): string {
  return tags.join(", ");
}

export function applyRatingPreset(
  prompt: string,
  negativePrompt: string,
  preset: RatingPreset | null,
): { prompt: string; negativePrompt: string } {
  const userPositive = splitTags(prompt).filter((t) => !ALL_POSITIVE_TAGS.has(t));
  const userNegative = splitTags(negativePrompt).filter((t) => !ALL_NEGATIVE_TAGS.has(t));
  if (!preset) {
    return { prompt: joinTags(userPositive), negativePrompt: joinTags(userNegative) };
  }
  const positive = [...preset.positiveTags, ...userPositive];
  const negative = [
    ...userNegative,
    ...preset.negativeTags.filter((t) => !userNegative.includes(t)),
  ];
  return { prompt: joinTags(positive), negativePrompt: joinTags(negative) };
}

/**
 * Which preset the current text matches, for the highlight. Derived, like
 * the Quick Presets highlight: the signature rating tag decides, strongest
 * first, so a hand-edited prompt that drops the tag also drops the light.
 */
export function detectRatingPreset(prompt: string, negativePrompt: string): string | null {
  const positive = splitTags(prompt);
  const negative = splitTags(negativePrompt);
  if (positive.includes("explicit")) return "explicit";
  if (positive.includes("nsfw")) return "nsfw";
  if (positive.includes("sensitive")) return "sensitive";
  if (positive.includes("safe") || positive.includes("general")) {
    return negative.includes("nsfw") ? "safe" : null;
  }
  return null;
}
