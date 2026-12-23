/**
 * imageGenerationData — static data and pure helpers for the image-generation
 * page, split out of ImageGeneration.tsx so the component stays focused on
 * UI wiring and the data can be reasoned about (and tested) in isolation.
 */
import type React from "react";
import {
  Crown,
  Gem,
  RectangleHorizontal,
  RectangleVertical,
  Sparkles,
  Square,
  Zap,
} from "lucide-react";

interface ModelInfo {
  description: string;
  type: string;
  bestFor: string;
  time: string;
}

/** Convert a human time estimate ("30-60s", "1-3 min", "10-20 min") to
 * seconds for sorting models fastest-first. Midpoint of the range is used;
 * unknown formats fall back to a mid-range value. */
export function timeToSeconds(time: string): number {
  const timeRegex = /^(\d+)(?:-(\d+))?(s|min)$/;
  const match = timeRegex.exec(time);
  if (!match) return 180; // unknown -> mid-range
  const lo = Number(match[1]);
  const hi = match[2] ? Number(match[2]) : lo;
  const mid = (lo + hi) / 2;
  return match[3] === "min" ? mid * 60 : mid;
}

export function getModelInfo(modelName: string): ModelInfo {
  const baseName = modelName.replace(/\.(safetensors|ckpt|pt|gguf)$/i, "").toLowerCase();
  if (baseName.includes("hunyuan3d") || baseName.includes("3d")) {
    return {
      description: "3D model generation",
      type: "3D Generation",
      bestFor: "3D model creation, mesh generation, assets",
      time: "2-6 min",
    };
  }
  if (baseName.includes("sd3")) {
    return {
      description: baseName.includes("turbo")
        ? "Stable Diffusion 3.5 Turbo (GGUF) — distilled 4-step model"
        : "Stable Diffusion 3.5 (GGUF) — high-quality image generation",
      type: "Image (SD3.5 GGUF)",
      bestFor:
        "High-quality images, legible text, photographic detail — GGUF dequant is very slow on 8 GB VRAM",
      time: baseName.includes("turbo") ? "30-60s" : "2-5 min",
    };
  }
  if (baseName.includes("sdxl") || baseName.includes("xl")) {
    return {
      description: "Stable Diffusion XL — high-resolution image generation",
      type: "Image (SDXL)",
      bestFor: "High-res images, detailed portraits, landscapes",
      time: "1-3 min",
    };
  }
  if (baseName.includes("sd") || baseName.includes("v1-5") || baseName.includes("v15")) {
    return {
      description: "Stable Diffusion 1.5 — versatile general-purpose image generation",
      type: "Image (SD 1.5)",
      bestFor: "General images, portraits, landscapes, concept art",
      time: "30-60s",
    };
  }
  if (baseName.includes("klein")) {
    return {
      description: "FLUX.2 Klein 4B (GGUF) — distilled 4-step model",
      type: "Image (FLUX.2 Klein GGUF)",
      bestFor:
        "Fast general images — distilled, so steps above 8 are clamped and CFG is fixed at 1",
      time: "2-4 min",
    };
  }
  if (baseName.includes("flux3")) {
    return {
      description:
        "Flux.3 Klein (UNETLoader + Qwen3-VL 4B CLIP + Flux2 VAE) — distilled 8-step model",
      type: "Image (Flux.3 Klein)",
      bestFor: "High-quality image generation — UNET-based Flux model, ~1-2 min on GTX 1070 Ti",
      time: "1-2 min",
    };
  }
  if (baseName.includes("flux")) {
    return {
      description: baseName.includes("schnell")
        ? "Flux.1 schnell (GGUF) — distilled 4-step model"
        : baseName.includes("dev")
          ? "Flux.1 dev (GGUF) — full model, needs ~20 steps"
          : "Flux (GGUF) — high-quality image generation",
      type: "Image (Flux GGUF)",
      bestFor:
        "High-quality images, creative concepts — GGUF dequant is very slow on 8 GB VRAM (~30+ min/image)",
      time: baseName.includes("schnell")
        ? "2-4 min"
        : baseName.includes("dev")
          ? "10-20 min"
          : "5-10 min",
    };
  }
  if (baseName.includes("wan")) {
    return {
      description: "Wan — video generation model",
      type: "Video",
      bestFor: "Video generation, motion synthesis",
      time: "3-8 min",
    };
  }
  // Generic fallback for any model
  return {
    description: `AI model: ${modelName}`,
    type: "Image/Video",
    bestFor: "Image and video generation",
    time: "1-5 min",
  };
}

export interface GenerationOptions {
  prompt: string;
  negativePrompt: string;
  steps: number;
  cfgScale: number;
  width: number;
  height: number;
  seed: number;
  sampler: string;
  scheduler: string;
  clipSkip: number;
  model: string;
  loraName: string;
  loraStrength: number;
  enrichPrompt: boolean;
  hiresFix: boolean;
  hiresUpscale: number;
  hiresDenoise: number;
  hiresSteps: number;
}

export const defaultOptions: GenerationOptions = {
  prompt: "",
  negativePrompt: "",
  steps: 30,
  cfgScale: 6.0,
  width: 768,
  height: 512,
  seed: -1,
  sampler: "DPM++ 2M Karras",
  scheduler: "karras",
  clipSkip: 1,
  model: "",
  loraName: "",
  loraStrength: 1.0,
  enrichPrompt: false,
  hiresFix: false,
  hiresUpscale: 1.5,
  hiresDenoise: 0.45,
  hiresSteps: 15,
};

/** Every strength the LoRA control can set (0 to 2 in 0.05 steps). The
 * select renders exactly this list, so the displayed value always exists
 * as an option (the T-PLT-152 rule). */
export const LORA_STRENGTHS: number[] = Array.from({ length: 41 }, (_, i) => (i * 5) / 100);

export interface GenerationPreset {
  id: string;
  name: string;
  description: string;
  icon: React.ReactNode;
  settings: Pick<
    GenerationOptions,
    "steps" | "cfgScale" | "width" | "height" | "sampler" | "scheduler"
  > & { clipSkip?: number };
  color: string;
}

export const presets: GenerationPreset[] = [
  {
    id: "quick",
    name: "Quick Preview",
    description: "Fast iteration, low quality",
    icon: <Zap size={16} />,
    settings: {
      steps: 10,
      cfgScale: 5,
      width: 512,
      height: 512,
      sampler: "Euler a",
      scheduler: "normal",
    },
    color: "amber",
  },
  {
    id: "standard",
    name: "Standard",
    description: "Balanced speed and quality",
    icon: <Square size={16} />,
    settings: {
      steps: 30,
      cfgScale: 6,
      width: 768,
      height: 512,
      sampler: "DPM++ 2M Karras",
      scheduler: "karras",
    },
    color: "blue",
  },
  {
    id: "quality",
    name: "High Quality",
    description: "Detailed, slower generation",
    icon: <Gem size={16} />,
    settings: {
      steps: 40,
      cfgScale: 6,
      width: 768,
      height: 512,
      sampler: "DPM++ 2M Karras",
      scheduler: "karras",
    },
    color: "purple",
  },
  {
    id: "portrait",
    name: "Portrait",
    description: "512 x 768 — vertical images",
    icon: <RectangleVertical size={16} />,
    settings: {
      steps: 25,
      cfgScale: 7,
      width: 512,
      height: 768,
      sampler: "Euler a",
      scheduler: "normal",
    },
    color: "pink",
  },
  {
    id: "illustrious",
    name: "Illustrious XL",
    description: "Tuned for Illustrious XL — lower CFG, portrait",
    icon: <Sparkles size={16} />,
    settings: {
      steps: 30,
      cfgScale: 4.5,
      width: 832,
      height: 1216,
      sampler: "Euler a",
      scheduler: "normal",
    },
    color: "violet",
  },
  {
    id: "animagine",
    name: "Animagine XL",
    description: "Tuned for Animagine XL 4.0 — SDXL anime primary lane",
    icon: <Sparkles size={16} />,
    settings: {
      steps: 28,
      cfgScale: 5.0,
      width: 832,
      height: 1216,
      sampler: "Euler a",
      scheduler: "normal",
    },
    color: "orange",
  },
  {
    id: "flux-dev",
    name: "FLUX.1 Dev",
    description: "Tuned for FLUX.1 dev GGUF — CFG ignored, guidance via FluxGuidance",
    icon: <Zap size={16} />,
    settings: {
      steps: 20,
      cfgScale: 1.0,
      width: 1024,
      height: 1024,
      sampler: "Euler",
      scheduler: "simple",
    },
    color: "blue",
  },
  {
    id: "flux-schnell",
    name: "FLUX.1 Schnell",
    description: "Tuned for FLUX.1 schnell GGUF — distilled, 4 steps",
    icon: <Zap size={16} />,
    settings: {
      steps: 4,
      cfgScale: 1.0,
      width: 1024,
      height: 1024,
      sampler: "Euler",
      scheduler: "simple",
    },
    color: "green",
  },
  {
    id: "sd35-turbo",
    name: "SD3.5 Turbo",
    description: "Tuned for SD3.5 Large Turbo GGUF — distilled, CFG 1.2, 4 steps",
    icon: <Zap size={16} />,
    settings: {
      steps: 4,
      cfgScale: 1.2,
      width: 1024,
      height: 1024,
      sampler: "Euler",
      scheduler: "sgm_uniform",
    },
    color: "red",
  },
  {
    id: "flux2-klein",
    name: "FLUX.2 Klein",
    description: "Tuned for FLUX.2 Klein 4B GGUF — distilled draft lane",
    icon: <Zap size={16} />,
    settings: {
      steps: 4,
      cfgScale: 1.0,
      width: 1024,
      height: 1024,
      sampler: "Euler",
      scheduler: "Flux2Scheduler",
    },
    color: "indigo",
  },
  {
    id: "flux3-klein",
    name: "FLUX 3 Klein",
    description: "Tuned for FLUX 3 Image Klein int8 — editor/multi-ref, 768px",
    icon: <Zap size={16} />,
    settings: {
      steps: 16,
      cfgScale: 1.0,
      width: 768,
      height: 768,
      sampler: "Euler",
      scheduler: "simple",
    },
    color: "cyan",
  },
  {
    id: "pony",
    name: "Pony Diffusion V6 XL",
    description: "Tuned for Pony Diffusion V6 XL — CLIP Skip 2, Danbooru tags",
    icon: <Zap size={16} />,
    settings: {
      steps: 35,
      cfgScale: 7.5,
      width: 832,
      height: 1216,
      sampler: "DPM++ 2M Karras",
      scheduler: "karras",
      clipSkip: 2,
    },
    color: "purple",
  },
  {
    id: "landscape",
    name: "Landscape",
    description: "768 x 512 — wide images",
    icon: <RectangleHorizontal size={16} />,
    settings: {
      steps: 25,
      cfgScale: 7,
      width: 768,
      height: 512,
      sampler: "Euler a",
      scheduler: "normal",
    },
    color: "emerald",
  },
  {
    id: "maximum",
    name: "Maximum",
    description: "Best quality, very slow",
    icon: <Crown size={16} />,
    settings: {
      steps: 50,
      cfgScale: 7,
      width: 1024,
      height: 1024,
      sampler: "DPM++ 2M",
      scheduler: "karras",
    },
    color: "red",
  },
];

/** The Quick Preset tuned for a model, by filename — the same keyword
 * families getModelInfo classifies by. Selecting a model applies its
 * tuned preset (T-PLT-221): before this, a model click changed only the
 * model name, so the page could sit on SD3.5 Turbo (4 steps, CFG 1.2 by
 * its own preset) while the settings still showed Standard's 30 / 6 and
 * nothing said which values would actually run. Models with no tuned
 * preset return null and leave the settings alone. */
export function presetIdForModel(modelName: string): string | null {
  const base = modelName.replace(/\.(safetensors|ckpt|pt|gguf)$/i, "").toLowerCase();
  if (base.includes("sd3") && base.includes("turbo")) return "sd35-turbo";
  if (base.includes("illustrious")) return "illustrious";
  if (base.includes("animagine")) return "animagine";
  if (base.includes("pony")) return "pony";
  if (base.includes("flux3")) return "flux3-klein";
  if (base.includes("flux") && base.includes("klein")) return "flux2-klein";
  if (base.includes("flux") && base.includes("schnell")) return "flux-schnell";
  if (base.includes("flux") && base.includes("dev")) return "flux-dev";
  return null;
}

export interface PresetColors {
  bg: string;
  border: string;
  text: string;
  ring: string;
}

export const DEFAULT_PRESET_COLORS: PresetColors = {
  bg: "bg-blue-500/10",
  border: "border-blue-500/30",
  text: "text-blue-400",
  ring: "ring-blue-500/20",
};

// Scheduler choices mirror the backend's VALID_SCHEDULERS
// (app/adapters/comfyui_models.py) — anything else falls back to "normal"
// server-side, so the select only offers names that will actually apply.
export const SCHEDULER_OPTIONS: { value: string; label: string }[] = [
  { value: "normal", label: "Normal" },
  { value: "karras", label: "Karras" },
  { value: "exponential", label: "Exponential" },
  { value: "sgm_uniform", label: "SGM Uniform" },
  { value: "simple", label: "Simple" },
  { value: "ddim_uniform", label: "DDIM Uniform" },
];

// Fine-Tune choices (T-PLT-183). The lists must include the knowledge
// library's training-aligned values, not only generic round sizes: the
// Animagine recipe runs 832x1216 at 32 steps (model-card band 25-28), and
// before this the selects offered none of 32, 832, or 1216, so the page
// could not reproduce a single known-good generation on this rig. The
// dimension list is symmetric so every training-aligned size in the KB
// resolution table (640/768/832/896/1024/1152/1216/1344/1536, portrait and
// landscape) is reachable on both axes; the smaller generic sizes stay for
// the non-SDXL models.
// Every preset's steps and CFG values must exist in STEP_OPTIONS /
// CFG_OPTIONS below, or the select displays a different value than the
// state actually holds (T-PLT-202: the pony preset's 35 steps and CFG
// 7.5 were missing, so applying it appeared to land on Steps 10 / CFG 5).
export const STEP_OPTIONS: { value: number; label: string }[] = [
  { value: 4, label: "4 (distilled)" },
  { value: 10, label: "10 (fast)" },
  { value: 16, label: "16" },
  { value: 20, label: "20 (balanced)" },
  { value: 25, label: "25 (fine)" },
  { value: 28, label: "28 (Animagine band)" },
  { value: 30, label: "30 (quality)" },
  { value: 32, label: "32 (house recipe)" },
  { value: 35, label: "35 (Pony recipe)" },
  { value: 40, label: "40 (detailed)" },
  { value: 50, label: "50 (max)" },
];

/** Every CFG value a preset or the default can hold (the T-PLT-152 rule,
 * same as STEP_OPTIONS): the select renders exactly this list, so the
 * displayed value always matches state. Covers the distilled lanes
 * (1, 1.2), Illustrious (4.5) and the Pony recipe (7.5, T-PLT-202). */
export const CFG_OPTIONS: { value: number; label: string }[] = [
  { value: 1, label: "1 (distilled)" },
  { value: 1.2, label: "1.2 (turbo)" },
  { value: 4.5, label: "4.5 (Illustrious)" },
  { value: 5, label: "5 (creative)" },
  { value: 6, label: "6 (standard)" },
  { value: 7, label: "7 (balanced)" },
  { value: 7.5, label: "7.5 (Pony recipe)" },
  { value: 10, label: "10 (precise)" },
  { value: 15, label: "15 (strict)" },
];

/** CLIP skip values the Fine-Tune select offers. 1 = no skip (the
 * backend inserts no node); Pony Diffusion V6 XL requires 2 (T-PLT-202). */
export const CLIP_SKIP_OPTIONS: { value: number; label: string }[] = [
  { value: 1, label: "1 (off)" },
  { value: 2, label: "2 (Pony)" },
  { value: 3, label: "3" },
  { value: 4, label: "4" },
];

export const WIDTH_OPTIONS: number[] = [
  432, 512, 576, 640, 768, 832, 896, 1024, 1152, 1216, 1344, 1536,
];

export const HEIGHT_OPTIONS: number[] = [
  328, 432, 512, 576, 640, 768, 832, 896, 1024, 1152, 1216, 1344, 1536,
];

export const colorMap: Partial<Record<string, PresetColors>> = {
  amber: {
    bg: "bg-amber-500/10",
    border: "border-amber-500/30",
    text: "text-amber-400",
    ring: "ring-amber-500/20",
  },
  blue: DEFAULT_PRESET_COLORS,
  purple: {
    bg: "bg-purple-500/10",
    border: "border-purple-500/30",
    text: "text-purple-400",
    ring: "ring-purple-500/20",
  },
  pink: {
    bg: "bg-pink-500/10",
    border: "border-pink-500/30",
    text: "text-pink-400",
    ring: "ring-pink-500/20",
  },
  emerald: {
    bg: "bg-emerald-500/10",
    border: "border-emerald-500/30",
    text: "text-emerald-400",
    ring: "ring-emerald-500/20",
  },
  red: {
    bg: "bg-red-500/10",
    border: "border-red-500/30",
    text: "text-red-400",
    ring: "ring-red-500/20",
  },
};
