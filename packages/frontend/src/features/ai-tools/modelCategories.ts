/**
 * Role categories for the Ollama model list (T-MOD-16): the installed
 * list was one flat run in API order, so picking a model meant reading
 * every row's capability dots. Models group by the job they do in the
 * stack, lightest first inside each group (VRAM is the binding
 * constraint on the owner's 8 GB card).
 *
 * - cloud: hosted entries (name carries :cloud or the -cloud suffix),
 *   no local footprint.
 * - vision: vision-first models: a -vl / llava / moondream name, or
 *   vision with no chat-side capability (tools / thinking / chat).
 * - multimodal: vision plus chat-side capabilities.
 * - text: chat-side capabilities, no vision.
 * - other: anything else (embedding and task-only models).
 */

import type { OllamaModel } from "../../services/api";

export type ModelCategoryId = "multimodal" | "vision" | "text" | "cloud" | "other";

export interface ModelCategory {
  id: ModelCategoryId;
  label: string;
}

export const MODEL_CATEGORIES: ModelCategory[] = [
  { id: "multimodal", label: "Multimodal chat" },
  { id: "vision", label: "Vision specialists" },
  { id: "text", label: "Text chat" },
  { id: "cloud", label: "Cloud" },
  { id: "other", label: "Other" },
];

const VISION_FIRST_MARKERS = ["-vl", "llava", "moondream"];

/** Ollama spells hosted models two ways: glm-5.3:cloud and gpt-oss:120b-cloud. */
export function isCloudModelName(name: string): boolean {
  return name.includes(":cloud") || name.endsWith("-cloud");
}

export function modelCategoryId(model: OllamaModel): ModelCategoryId {
  if (isCloudModelName(model.name)) return "cloud";
  const caps = model.capabilities ?? [];
  const vision = caps.includes("vision") || model.supportsVision === true;
  const chatSide =
    caps.includes("tools") ||
    caps.includes("thinking") ||
    caps.includes("chat") ||
    model.supportsTools === true ||
    model.supportsThinking === true;
  if (vision) {
    const name = model.name.toLowerCase();
    const visionFirst = VISION_FIRST_MARKERS.some((marker) => name.includes(marker));
    return visionFirst || !chatSide ? "vision" : "multimodal";
  }
  return chatSide ? "text" : "other";
}

export interface ModelGroup {
  category: ModelCategory;
  models: OllamaModel[];
}

export function groupModelsByRole(models: OllamaModel[]): ModelGroup[] {
  const byId = new Map<ModelCategoryId, OllamaModel[]>();
  for (const model of models) {
    const id = modelCategoryId(model);
    byId.set(id, [...(byId.get(id) ?? []), model]);
  }
  const weight = (model: OllamaModel) => model.vram_estimate_mb ?? model.size;
  return MODEL_CATEGORIES.filter(
    (category) => (byId.get(category.id) ?? []).length > 0,
  ).map((category) => ({
    category,
    models: [...(byId.get(category.id) ?? [])].sort(
      (a, b) => weight(a) - weight(b) || a.name.localeCompare(b.name),
    ),
  }));
}
