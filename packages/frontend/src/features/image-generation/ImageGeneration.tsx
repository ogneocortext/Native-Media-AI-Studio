/**
 * ImageGeneration — generate images from prompts.
 *
 * Purpose: the image-generation page. The user supplies a prompt, optional
 * negative prompt, steps, cfg, seed, and dimensions, then submits to the
 * image-generation backend and polls for the result image.
 *
 * Backend endpoint used (see services/api): image-generation endpoints. The
 * request/response shape mirrors the backend models exactly, so a field rename
 * on either side shows up as a type error rather than undefined at runtime.
 *
 * Ollama/ComfyUI note: image generation may route through the local ComfyUI
 * (port 8188) or Ollama stack. VRAM budget is 8 GB (GTX 1070 Ti, decision-log
 * D7) — only one model task at a time; do not assume a model is resident.
 */
import type React from "react";
import { useState, useCallback, useEffect } from "react";
import {
  ChevronDown,
  ChevronUp,
  Image,
  Play,
  Clock,
  Settings2,
  Sparkles,
  Download,
  RefreshCw,
  Zap,
  Square,
  Gem,
  RectangleVertical,
  RectangleHorizontal,
  Crown,
  SkipForward,
  StopCircle,
  CheckCircle,
  AlertTriangle,
} from "lucide-react";
import {
  Card,
  LoadingSpinner,
  EmptyState,
  StatusBadge,
  ErrorState,
  ServiceOfflineBanner,
} from "../../components/common";
import * as api from "../../services/api";
import { startComfyUI } from "../../services/api";
import { fetchWithTimeout } from "../../services/api/core";
import { useGeneration } from "../../hooks";
import type {
  GenerationPreviewResponse,
  GenerationResultResponse,
} from "../../services/api";
import { getGenerationProgress } from "../../services/api";
import { showToast } from "../../utils/toast";
import {
  RATING_PRESETS,
  applyRatingPreset,
  detectRatingPreset,
  type RatingPreset,
} from "../../utils/ratingPresets";

interface CheckpointModel {
  name: string;
  filename: string;
  path: string;
  size: number;
  time: string;
}

interface ComfyStatusPayload {
  running?: boolean;
  port?: number;
}

interface CheckpointsPayload {
  checkpoints?: string[];
  unet_models?: string[];
}

interface ProgressPollPayload {
  progress?: number;
  step?: number;
  total_steps?: number;
  status?: string;
}

interface ResultPollPayload extends GenerationResultResponse {
  seed?: number;
}

interface ModelInfo {
  description: string;
  type: string;
  bestFor: string;
  time: string;
}

// Convert a human time estimate ("30-60s", "1-3 min", "10-20 min") to
// seconds for sorting models fastest-first. Midpoint of the range is used;
// unknown formats fall back to a mid-range value.
function timeToSeconds(time: string): number {
  const timeRegex = /^(\d+)(?:-(\d+))?(s|min)$/;
  const match = timeRegex.exec(time);
  if (!match) return 180; // unknown -> mid-range
  const lo = Number(match[1]);
  const hi = match[2] ? Number(match[2]) : lo;
  const mid = (lo + hi) / 2;
  return match[3] === "min" ? mid * 60 : mid;
}

function getModelInfo(modelName: string): ModelInfo {
  const baseName = modelName
    .replace(/\.(safetensors|ckpt|pt|gguf)$/i, "")
    .toLowerCase();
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
      bestFor: "High-quality images, legible text, photographic detail — GGUF dequant is very slow on 8 GB VRAM",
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
      bestFor: "Fast general images — distilled, so steps above 8 are clamped and CFG is fixed at 1",
      time: "2-4 min",
    };
  }
  if (baseName.includes("flux3")) {
    return {
      description: "Flux.3 Klein (UNETLoader + Qwen3-VL 4B CLIP + Flux2 VAE) — distilled 8-step model",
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
      bestFor: "High-quality images, creative concepts — GGUF dequant is very slow on 8 GB VRAM (~30+ min/image)",
      time: baseName.includes("schnell") ? "2-4 min" : baseName.includes("dev") ? "10-20 min" : "5-10 min",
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

interface GenerationOptions {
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

const defaultOptions: GenerationOptions = {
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
const LORA_STRENGTHS: number[] = Array.from({ length: 41 }, (_, i) => (i * 5) / 100);

interface GenerationPreset {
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

const presets: GenerationPreset[] = [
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
function presetIdForModel(modelName: string): string | null {
  const base = modelName
    .replace(/\.(safetensors|ckpt|pt|gguf)$/i, "")
    .toLowerCase();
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

interface PresetColors {
  bg: string;
  border: string;
  text: string;
  ring: string;
}

const DEFAULT_PRESET_COLORS: PresetColors = {
  bg: "bg-blue-500/10",
  border: "border-blue-500/30",
  text: "text-blue-400",
  ring: "ring-blue-500/20",
};

// Scheduler choices mirror the backend's VALID_SCHEDULERS
// (app/adapters/comfyui_models.py) — anything else falls back to "normal"
// server-side, so the select only offers names that will actually apply.
const SCHEDULER_OPTIONS: { value: string; label: string }[] = [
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
const STEP_OPTIONS: { value: number; label: string }[] = [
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
const CFG_OPTIONS: { value: number; label: string }[] = [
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
const CLIP_SKIP_OPTIONS: { value: number; label: string }[] = [
  { value: 1, label: "1 (off)" },
  { value: 2, label: "2 (Pony)" },
  { value: 3, label: "3" },
  { value: 4, label: "4" },
];

const WIDTH_OPTIONS: number[] = [
  432, 512, 576, 640, 768, 832, 896, 1024, 1152, 1216, 1344, 1536,
];

const HEIGHT_OPTIONS: number[] = [
  328, 432, 512, 576, 640, 768, 832, 896, 1024, 1152, 1216, 1344, 1536,
];

const colorMap: Partial<Record<string, PresetColors>> = {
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

export function ImageGeneration() {
  const [options, setOptions] = useState<GenerationOptions>(defaultOptions);
  const [models, setModels] = useState<CheckpointModel[]>([]);
  const [loadingModels, setLoadingModels] = useState(true);
  const [loras, setLoras] = useState<string[]>([]);
  const [loraDownloadInput, setLoraDownloadInput] = useState("");
  const [loraDownloadStatus, setLoraDownloadStatus] = useState<
    "idle" | "downloading" | "success" | "error"
  >("idle");
  const [loraDownloadMessage, setLoraDownloadMessage] = useState("");
  const [comfyUiStatus, setComfyUiStatus] = useState<{ running: boolean; port?: number } | null>(
    null,
  );
  const [startingComfy, setStartingComfy] = useState(false);
  const [result, setResult] = useState<{ output_path: string; seed: number } | null>(null);
  const [livePreviewUrl, setLivePreviewUrl] = useState<string | null>(null);
  const [progressError, setProgressError] = useState<string | null>(null);
  const [queueing, setQueueing] = useState(false);
  const [fineTuneCollapsed, setFineTuneCollapsed] = useState(false);

  // Shared generation lifecycle: start, cancel, progress, ETA, history.
  const generation = useGeneration({
    type: "image",
    modelName: options.model,
    startFn: async (_input: Record<string, unknown>) => {
      setProgressError(null);
      const submitRes = await fetchWithTimeout(`/api/integrations/comfyui/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: options.prompt,
          negative_prompt: options.negativePrompt,
          steps: options.steps,
          cfg_scale: options.cfgScale,
          width: options.width,
          height: options.height,
          seed: options.seed,
          sampler: options.sampler,
          scheduler: options.scheduler,
          clip_skip: options.clipSkip,
          ckpt_name: options.model || undefined,
          lora_name: options.loraName || undefined,
          lora_strength: options.loraStrength,
          enrich_prompt: options.enrichPrompt,
          hires_fix: options.hiresFix,
          hires_upscale: options.hiresUpscale,
          hires_denoise: options.hiresDenoise,
          hires_steps: options.hiresSteps,
        }),
        // The submit request can sit in the backend's VRAM preflight for
        // minutes before the prompt is submitted (wait budget alone is
        // 120s when free VRAM is under the 4 GB threshold), so this
        // timeout must cover that budget, not a bare round-trip.
        timeout: 300000,
      });
      if (!submitRes.ok) {
        // Backend returns errors through a uniform envelope:
        // { "error": { "code": "...", "message": "..." } }
        // Read err.error.message, not err.detail.
        const err = (await submitRes
          .json()
          .catch(() => ({ error: { message: "Failed to submit prompt" } }))) as {
          error?: { message?: string };
        };
        throw new Error(
          err.error?.message ?? `Failed to submit prompt (${submitRes.status})`,
        );
      }
      return (await submitRes.json()) as { prompt_id?: string; output_path?: string | null };
    },
    progressFn: async (promptId: string) => {
      try {
        const progress = await getGenerationProgress(promptId);
        setProgressError(null);
        return progress;
      } catch {
        // Surface polling failure instead of silently freezing the progress bar
        return {
          status: "error",
          prompt_id: promptId,
          error: "Progress unavailable — generation may still be running",
        };
      }
    },
  });

  // Fetch ComfyUI status so we can show a Start button inline when it's offline.
  const fetchComfyStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/services/comfyui/status", {
        signal: AbortSignal.timeout(5000),
      });
      if (res.ok) {
        const data = (await res.json()) as ComfyStatusPayload;
        setComfyUiStatus({ running: data.running ?? false, port: data.port });
      } else {
        setComfyUiStatus({ running: false });
      }
    } catch {
      setComfyUiStatus({ running: false });
    }
  }, []);

  useEffect(() => {
    void fetchComfyStatus();
    const id = setInterval(() => {
      void fetchComfyStatus();
    }, 30000);
    return () => clearInterval(id);
  }, [fetchComfyStatus]);

  // Fetch available checkpoint models (filtered to image models only)
  useEffect(() => {
    fetch("/api/integrations/comfyui/checkpoints")
      .then(async (r) => (r.ok ? ((await r.json()) as CheckpointsPayload | null) : null))
      .then((data) => {
        if (data?.checkpoints?.length) {
          const imageModels = data.checkpoints.filter((name: string) => {
            const baseName = name.toLowerCase();
            return (
              !baseName.includes("wan") &&
              !baseName.includes("animate") &&
              !baseName.includes("motion") &&
              !baseName.includes("hunyuan") &&
              !baseName.includes("3d") &&
              !baseName.includes("kandinsky") &&
              !baseName.includes("triposr") &&
              !baseName.includes("v1-5")
            );
          });
          const unetModels = (data.unet_models ?? []).filter((name: string) => {
            const n = name.toLowerCase();
            return (
              !n.includes("wan") &&
              !n.includes("animate") &&
              !n.includes("motion") &&
              !n.includes("hunyuan") &&
              !n.includes("3d") &&
              !n.includes("ltx") &&
              !n.includes("kandinsky") &&
              !n.includes("triposr")
            );
          });
          const finalModels =
            imageModels.length + unetModels.length > 0
              ? [...imageModels, ...unetModels]
              : data.checkpoints;
          setModels(
            finalModels
              .map((name: string) => {
                const info = getModelInfo(name);
                return {
                  name,
                  filename: name,
                  path: "",
                  size: 0,
                  time: info.time,
                };
              })
              .sort((a, b) => timeToSeconds(a.time) - timeToSeconds(b.time)),
          );
        }
      })
      .catch(() => {
        void 0;
      })
      .finally(() => setLoadingModels(false));
  }, []);

  // Fetch available LoRAs for the optional LoRA picker (T-PLT-153)
  useEffect(() => {
    fetch("/api/integrations/comfyui/loras")
      .then(async (r) => (r.ok ? ((await r.json()) as { loras?: string[] } | null) : null))
      .then((data) => {
        if (data?.loras?.length) setLoras(data.loras);
      })
      .catch(() => {
        void 0;
      });
  }, []);

  // Download a LoRA from Civitai into ComfyUI's loras folder
  const downloadLora = async () => {
    const input = loraDownloadInput.trim();
    if (!input) return;

    setLoraDownloadStatus("downloading");
    setLoraDownloadMessage("");

    // Detect if input is a bare model version ID (digits only) or a full URL
    const isVersionId = /^\d+$/.test(input);
    const body = isVersionId
      ? { model_version_id: parseInt(input, 10) }
      : { url: input };

    try {
      const res = await fetch("/api/integrations/comfyui/loras/download", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });

      if (!res.ok) {
        const err = (await res.json().catch(() => ({}))) as {
          detail?: string;
        };
        throw new Error(err.detail ?? `HTTP ${res.status}`);
      }

      const result = (await res.json()) as {
        filename: string;
        size_mb: number;
        path: string;
        url: string;
      };
      setLoraDownloadStatus("success");
      setLoraDownloadMessage(
        `Downloaded "${result.filename}" (${result.size_mb} MB). Refreshing list…`,
      );

      // Refresh the LoRA list so the new one appears in the picker
      const listRes = await fetch("/api/integrations/comfyui/loras");
      if (listRes.ok) {
        const listData = (await listRes.json()) as { loras?: string[] };
        if (listData.loras?.length) setLoras(listData.loras);
      }

      // Auto-select the downloaded LoRA
      setOptions((prev) => ({ ...prev, loraName: result.filename }));
    } catch (err) {
      setLoraDownloadStatus("error");
      setLoraDownloadMessage(
        err instanceof Error ? err.message : "Download failed",
      );
    }
  };

  // Selecting a model applies its tuned Quick Preset in the same state
  // update (T-PLT-221), so model, preset highlight and fine-tune values
  // can never disagree. The derived preset highlight lights up on its own
  // once the values match. `announce` toasts the applied preset on a
  // deliberate click; the initial auto-select stays quiet.
  const handleSelectModel = useCallback((modelName: string, announce: boolean) => {
    const presetId = presetIdForModel(modelName);
    const preset = presetId ? presets.find((p) => p.id === presetId) : undefined;
    setOptions((prev) => ({
      ...prev,
      model: modelName,
      ...(preset
        ? { ...preset.settings, clipSkip: preset.settings.clipSkip ?? 1 }
        : {}),
    }));
    if (announce && preset) {
      showToast(`${preset.name} settings applied for this model`, "success");
    }
  }, []);

  useEffect(() => {
    if (models.length > 0 && !options.model) {
      const firstName = typeof models[0] === "string" ? models[0] : models[0]?.name;
      if (firstName) handleSelectModel(firstName, false);
    }
  }, [models, options.model, handleSelectModel]);

  // Live preview + final result polling (page-specific; runs alongside hook progress polling)
  useEffect(() => {
    if (!generation.promptId || !generation.isGenerating) return;

    let cancelled = false;
    let lastPreviewFilename: string | null = null;

    const poll = async () => {
      try {
        const res = await fetch(`/api/integrations/comfyui/progress/${generation.promptId}`);
        if (res.ok && !cancelled) {
          setProgressError(null);
          const data = (await res.json()) as ProgressPollPayload;

          if (data.status === "completed") {
            try {
              const resultRes = await fetch(
                `/api/integrations/comfyui/result/${generation.promptId}`,
              );
              if (resultRes.ok) {
                const resultData = (await resultRes.json()) as ResultPollPayload;
                if (resultData.status === "completed" && resultData.output_path) {
                  setResult({
                    output_path: resultData.output_path,
                    seed: resultData.seed ?? 0,
                  });
                  setLivePreviewUrl(null);
                } else {
                  const backendErr = (resultData as { error?: string }).error;
                  setProgressError(
                    backendErr
                      ? `Generation failed: ${backendErr}`
                      : `Generation did not complete (status: ${resultData.status})`,
                  );
                }
              }
            } catch {
              // Result fetch failed; hook will surface error
            }
          } else {
            try {
              const previewRes = await fetch(
                `/api/integrations/comfyui/preview/${generation.promptId}`,
              );
              if (previewRes.ok) {
                const previewData = (await previewRes.json()) as GenerationPreviewResponse;
                if (previewData.live && previewData.seq != null) {
                  // Live decode frame (T-PLT-160): the bytes live in the
                  // backend's preview-stream cache, not on disk, so the
                  // frame endpoint serves them, keyed by sequence number.
                  const liveKey = `live|${previewData.seq}`;
                  if (liveKey !== lastPreviewFilename) {
                    lastPreviewFilename = liveKey;
                    setLivePreviewUrl(
                      `/api/integrations/comfyui/frame/${encodeURIComponent(generation.promptId ?? "")}?seq=${previewData.seq}`,
                    );
                  }
                } else if (previewData.filename) {
                  // Key on filename+subfolder+type: the same filename can
                  // recur under different subfolders or media types.
                  const previewKey = `${previewData.filename}|${previewData.subfolder ?? ""}|${previewData.type ?? "output"}`;
                  if (previewKey !== lastPreviewFilename) {
                    lastPreviewFilename = previewKey;
                    const previewParams = new URLSearchParams({
                      t: String(Date.now()),
                      subfolder: previewData.subfolder ?? "",
                      type: previewData.type ?? "output",
                    });
                    setLivePreviewUrl(
                      `/api/integrations/comfyui/view/${encodeURIComponent(generation.promptId ?? "")}/${encodeURIComponent(previewData.filename)}?${previewParams}`,
                    );
                  }
                }
              }
            } catch {
              // Preview not available yet
            }
            setTimeout(() => void poll(), 1500);
          }
        } else if (!cancelled) {
          setTimeout(() => void poll(), 1500);
        }
      } catch {
        if (!cancelled) {
          setProgressError("Progress unavailable — generation may still be running");
          setTimeout(() => void poll(), 1500);
        }
      }
    };

    const timeout = setTimeout(() => void poll(), 1000);
    const safetyTimeout = setTimeout(() => {
      cancelled = true;
    }, 900000);

    return () => {
      cancelled = true;
      clearTimeout(timeout);
      clearTimeout(safetyTimeout);
    };
  }, [generation.promptId, generation.isGenerating]);

  // The highlighted preset is derived, not stored: it stays lit only while
  // the preset-controlled settings still match it exactly, so any
  // manual tweak clears the highlight instead of leaving a stale one.
  const activePresetId = presets.find(
    (p) =>
      p.settings.steps === options.steps &&
      p.settings.cfgScale === options.cfgScale &&
      p.settings.width === options.width &&
      p.settings.height === options.height &&
      p.settings.sampler === options.sampler &&
      p.settings.scheduler === options.scheduler &&
      (p.settings.clipSkip ?? 1) === options.clipSkip,
  )?.id;

  // The most recent finished generation, so the Preview panel can show it
  // after a reload (when `result` is empty) instead of falling back to the
  // empty state while Recent Generations below holds the actual pictures.
  const latestCompleted = generation.history.find(
    (e) => e.type === "image" && e.status === "completed" && e.outputPath,
  );

  const handleReset = useCallback(() => {
    setOptions(defaultOptions);
    setResult(null);
    setLivePreviewUrl(null);
  }, []);

  const handleApplyPreset = useCallback((preset: GenerationPreset) => {
    setOptions((prev) => ({
      ...prev,
      ...preset.settings,
      // A preset without a clip skip resets it: leaving a previous
      // preset's skip in place would silently alter this one's renders.
      clipSkip: preset.settings.clipSkip ?? 1,
    }));
  }, []);

  // Rating presets (T-PLT-182): the Animagine rating dial from the KB tag
  // reference, applied to the prompt text itself. The highlight is derived
  // from the text, like the Quick Presets highlight, so hand edits move it.
  const activeRatingId = detectRatingPreset(options.prompt, options.negativePrompt);

  const handleApplyRating = useCallback(
    (preset: RatingPreset | null) => {
      setOptions((prev) => {
        const next = applyRatingPreset(prev.prompt, prev.negativePrompt, preset);
        return { ...prev, prompt: next.prompt, negativePrompt: next.negativePrompt };
      });
    },
    [],
  );

  return (
    <div className="p-6 animate-fade-in">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Sparkles className="text-accent" size={24} />
            Image Generation
          </h1>
          <p className="text-muted mt-1">Create images with AI via ComfyUI</p>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={handleReset} title="Reset all settings" disabled={generation.isGenerating}>
          <RefreshCw size={14} />
          Reset
        </button>
      </div>

      {/* ComfyUI status banner — inline start when offline */}
      {comfyUiStatus !== null && !comfyUiStatus.running && (
        <ServiceOfflineBanner
          service="ComfyUI"
          detail="Image generation requires ComfyUI to be running."
          hint={`Expected on port ${comfyUiStatus.port ?? 8188}.`}
          onStart={() => {
            void (async () => {
              setStartingComfy(true);
              try {
                await startComfyUI(comfyUiStatus.port ?? 8188);
              } catch (err) {
                showToast(
                  `Failed to start ComfyUI: ${err instanceof Error ? err.message : String(err)}`,
                  "error",
                );
                void fetchComfyStatus();
              } finally {
                setStartingComfy(false);
              }
            })();
          }}
          starting={startingComfy}
          startVariant="ghost"
          onRetry={() => void fetchComfyStatus()}
        />
      )}

      <div className="grid grid-1 md:grid-cols-2 gap-6">
        {/* Generation Options */}
        <div className="space-y-4">
          <Card glow={!!options.prompt.trim()}>
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-primary/20 text-primary text-xs flex items-center justify-center font-bold">
                1
              </span>
              Prompt
            </h3>
            <textarea
              className="input h-32 resize-none"
              placeholder="Describe the image you want to generate..."
              value={options.prompt}
              onChange={(e) => setOptions({ ...options, prompt: e.target.value })}
            />
            <div className="mt-2 text-xs text-muted">{options.prompt.length} characters</div>
          </Card>

          <Card>
            <h3 className="text-lg font-semibold mb-4 flex items-center gap-2">
            <span className="w-6 h-6 rounded-full bg-destructive/20 text-destructive text-xs flex items-center justify-center font-bold">
              2
            </span>
              Negative Prompt
            </h3>
            <textarea
              className="input h-24 resize-none"
              placeholder="Describe what to avoid in the image..."
              value={options.negativePrompt}
              onChange={(e) => setOptions({ ...options, negativePrompt: e.target.value })}
            />
          </Card>

          <Card title="Quick Presets" icon={<Sparkles size={18} />}>
            <p className="text-xs text-muted mb-3">
              Choose a starting point. You can still tweak individual settings below.
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              {presets.map((preset) => {
                const colors = colorMap[preset.color] ?? DEFAULT_PRESET_COLORS;
                const isActive = activePresetId === preset.id;
                return (
                  <button
                    key={preset.id}
                    className={`relative p-3 rounded-lg border text-left transition-all duration-200 ${
                      isActive
                        ? `${colors.bg} ${colors.border} ring-2 ${colors.ring} shadow-sm`
                        : "border-border/50 bg-background hover:border-border hover:bg-white/10"
                    }`}
                    onClick={() => handleApplyPreset(preset)}
                  >
                    <div
                      className={`flex items-center gap-1.5 mb-1 ${isActive ? colors.text : "text-foreground/90"}`}
                    >
                      {preset.icon}
                      <span className="text-xs font-semibold">{preset.name}</span>
                    </div>
                    <p className={`text-[10px] ${isActive ? "text-foreground/90" : "text-muted/80"} leading-tight`}>{preset.description}</p>
                    <div className="mt-1.5 flex items-center gap-1 text-[9px] text-muted/80">
                      <span>{preset.settings.steps} steps</span>
                      <span>·</span>
                      <span>
                        {preset.settings.width}×{preset.settings.height}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </Card>

          <Card title="Rating Presets" icon={<Sparkles size={18} />}>
            <p className="text-xs text-muted mb-3">
              The Animagine rating dial, from the knowledge library's tag reference. A preset
              rewrites only the tags it owns in your prompt and negative prompt; your own tags
              stay where they are. Built for Danbooru-dialect models (Animagine XL, Illustrious XL).
            </p>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              <button
                className={`relative p-3 rounded-lg border text-left transition-all duration-200 ${
                  activeRatingId === null
                    ? "bg-blue-500/10 border-blue-500/30 ring-2 ring-blue-500/50 shadow-sm"
                    : "border-border bg-background hover:border-border/80 hover:bg-white/5"
                }`}
                onClick={() => handleApplyRating(null)}
              >
                <div
                  className={`flex items-center gap-1.5 mb-1 ${
                    activeRatingId === null ? "text-blue-400" : "text-foreground"
                  }`}
                >
                  <span className="text-xs font-semibold">None</span>
                </div>
                <p className="text-[10px] text-muted leading-tight">
                  No rating tags. Your prompt, exactly as written.
                </p>
              </button>
              {RATING_PRESETS.map((preset) => {
                const isActive = activeRatingId === preset.id;
                return (
                  <button
                    key={preset.id}
                    className={`relative p-3 rounded-lg border text-left transition-all duration-200 ${
                      isActive
                        ? "bg-purple-500/10 border-purple-500/30 ring-2 ring-purple-500/50 shadow-sm"
                        : "border-border bg-background hover:border-border/80 hover:bg-white/5"
                    }`}
                    onClick={() => handleApplyRating(preset)}
                  >
                    <div
                      className={`flex items-center gap-1.5 mb-1 ${
                        isActive ? "text-purple-400" : "text-foreground"
                      }`}
                    >
                      <span className="text-xs font-semibold">{preset.name}</span>
                    </div>
                    <p className="text-[10px] text-muted leading-tight">{preset.description}</p>
                  </button>
                );
              })}
            </div>
          </Card>

          <Card
            title="Fine-Tune Settings"
            icon={<Settings2 size={18} />}
            headerActions={
              <button
                onClick={() => setFineTuneCollapsed((prev) => !prev)}
                className="viz-interactive viz-glass p-1 hover:bg-white/5 rounded"
                title={fineTuneCollapsed ? "Expand settings" : "Collapse settings"}
              >
                {fineTuneCollapsed ? (
                  <ChevronDown size={14} />
                ) : (
                  <ChevronUp size={14} />
                )}
              </button>
            }
          >
            {!fineTuneCollapsed && (
              <div className="grid grid-2 gap-4">
              <div>
                <label className="label">Steps</label>
                <select
                  className="select"
                  value={options.steps}
                  onChange={(e) => setOptions({ ...options, steps: Number(e.target.value) })}
                >
                  {STEP_OPTIONS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">CFG Scale</label>
                <select
                  className="select"
                  value={options.cfgScale}
                  onChange={(e) => setOptions({ ...options, cfgScale: Number(e.target.value) })}
                >
                  {CFG_OPTIONS.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">CLIP Skip</label>
                <select
                  className="select"
                  value={options.clipSkip}
                  onChange={(e) => setOptions({ ...options, clipSkip: Number(e.target.value) })}
                >
                  {CLIP_SKIP_OPTIONS.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">Width</label>
                <select
                  className="select"
                  value={options.width}
                  onChange={(e) => setOptions({ ...options, width: Number(e.target.value) })}
                >
                  {WIDTH_OPTIONS.map((w) => (
                    <option key={w} value={w}>
                      {w}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">Height</label>
                <select
                  className="select"
                  value={options.height}
                  onChange={(e) => setOptions({ ...options, height: Number(e.target.value) })}
                >
                  {HEIGHT_OPTIONS.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">Sampler</label>
                <select
                  className="select"
                  value={options.sampler}
                  onChange={(e) => setOptions({ ...options, sampler: e.target.value })}
                >
                  <option value="Euler a">Euler a</option>
                  <option value="Euler">Euler</option>
                  <option value="DPM++ 2M Karras">DPM++ 2M Karras</option>
                  <option value="DPM++ 2M">DPM++ 2M</option>
                  <option value="DPM++ SDE">DPM++ SDE</option>
                </select>
              </div>

              <div>
                <label className="label">Scheduler</label>
                <select
                  className="select"
                  value={options.scheduler}
                  onChange={(e) => setOptions({ ...options, scheduler: e.target.value })}
                >
                  {SCHEDULER_OPTIONS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="label">Seed (-1 for random)</label>
                <input
                  type="number"
                  className="input"
                  value={options.seed}
                  onChange={(e) => setOptions({ ...options, seed: Number(e.target.value) })}
                />
              </div>

              {/* Enrich prompt toggle */}
              <div className="flex items-center gap-2 pt-2 border-t border-border">
                <input
                  type="checkbox"
                  checked={options.enrichPrompt}
                  onChange={(e) => setOptions({ ...options, enrichPrompt: e.target.checked })}
                  className="rounded border-gray-600 bg-gray-700 text-violet-500 focus:ring-violet-500"
                />
                <label className="text-sm text-foreground">LLM prompt enrichment</label>
                <span className="text-xs text-muted ml-2">
                  Uses Ollama to expand your prompt before generation
                </span>
              </div>

              {/* Hires fix toggle */}
              <div className="flex items-center gap-2 pt-2 border-t border-border">
                <input
                  type="checkbox"
                  checked={options.hiresFix}
                  onChange={(e) => setOptions({ ...options, hiresFix: e.target.checked })}
                  className="rounded border-gray-600 bg-gray-700 text-violet-500 focus:ring-violet-500"
                />
                <label className="text-sm text-foreground">Hires fix (upscale + refine)</label>
                <span className="text-xs text-muted ml-2">
                  Upscales 1.5× then refines — adds detail beyond SDXL's native limit
                </span>
              </div>

              {/* Hires fix settings */}
              {options.hiresFix && (
                <div className="grid grid-cols-3 gap-2 pt-2 border-t border-border">
                  <div className="flex flex-col gap-1">
                    <label className="text-xs text-muted">Upscale</label>
                    <input
                      type="number"
                      min="1.2"
                      max="2.0"
                      step="0.1"
                      value={options.hiresUpscale}
                      onChange={(e) =>
                        setOptions({ ...options, hiresUpscale: Number(e.target.value) })
                      }
                      className="input input-xs"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className="text-xs text-muted">Denoise</label>
                    <input
                      type="number"
                      min="0.2"
                      max="0.8"
                      step="0.05"
                      value={options.hiresDenoise}
                      onChange={(e) =>
                        setOptions({ ...options, hiresDenoise: Number(e.target.value) })
                      }
                      className="input input-xs"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className="text-xs text-muted">Steps</label>
                    <input
                      type="number"
                      min="8"
                      max="30"
                      step="1"
                      value={options.hiresSteps}
                      onChange={(e) =>
                        setOptions({ ...options, hiresSteps: Number(e.target.value) })
                      }
                      className="input input-xs"
                    />
                  </div>
                </div>
              )}
            </div>
            )}
          </Card>

          {/* Aspect Ratio Quick Select */}
          <Card title="Aspect Ratio" icon={<RectangleHorizontal size={18} />}>
            <p className="text-xs text-muted mb-3">
              Quick-select common aspect ratios. Width and height stay divisible by 8.
            </p>
            <div className="grid grid-cols-4 gap-2">
              {[
                { label: "1:1", w: 768, h: 768 },
                { label: "16:9", w: 768, h: 432 },
                { label: "4:3", w: 768, h: 576 },
                { label: "3:2", w: 768, h: 512 },
                { label: "9:16", w: 432, h: 768 },
                { label: "3:4", w: 576, h: 768 },
                { label: "2:3", w: 512, h: 768 },
                { label: "21:9", w: 768, h: 328 },
              ].map((ratio) => (
                <button
                  key={ratio.label}
                  onClick={() => setOptions({ ...options, width: ratio.w, height: ratio.h })}
                  className={`p-2 rounded-lg border text-center transition-all duration-200 text-xs font-medium ${
                    options.width === ratio.w && options.height === ratio.h
                      ? "border-accent bg-accent/20 text-accent shadow-sm"
                      : "border-border bg-background hover:border-border/80 hover:bg-white/5"
                  }`}
                >
                  {ratio.label}
                  <span className="block text-[10px] text-muted/60 mt-1">
                    {ratio.w}×{ratio.h}
                  </span>
                </button>
              ))}
            </div>
          </Card>

          {/* Progress */}
          {generation.isGenerating && (
            <Card>
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium">
                  {generation.status === "completed" ? "Complete!" : "Generating..."}
                </span>
                <span className="text-sm text-muted">{Math.round(generation.progress * 100)}%</span>
                {generation.isCancellable && (
                  <button
                    onClick={() => void generation.cancel()}
                    className="text-xs text-destructive hover:text-red-400 underline flex items-center gap-1"
                    title="Cancel generation"
                  >
                    <StopCircle size={12} />
                    Cancel
                  </button>
                )}
              </div>
              <div className="progress-bar h-2 mb-2">
                <div
                  className="progress-fill progress-stripe"
                  style={{ width: `${generation.progress * 100}%` }}
                />
              </div>
              <div className="flex items-center justify-between text-xs text-muted">
                <span>
                  Step {generation.currentStep ?? 0} / {generation.totalSteps ?? options.steps}
                </span>
                <span className="font-mono">
                  {generation.formatElapsed()} · ETA {generation.formatETA()}
                </span>
              </div>
              {(generation.error ?? progressError) && (
                <div className="mt-2 text-xs text-destructive">{generation.error ?? progressError}</div>
              )}
            </Card>
          )}

          {/* Model Selector */}
          <Card>
            <h3 className="text-lg font-semibold mb-3 flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-accent/20 text-accent text-xs flex items-center justify-center font-bold">
                3
              </span>
              Model
            </h3>
            {loadingModels ? (
              <div className="flex items-center gap-2 text-sm text-muted py-2">
                <LoadingSpinner size="sm" />
                Loading models...
              </div>
            ) : models.length === 0 ? (
              <div className="text-sm text-muted py-2">No models found in checkpoints folder</div>
            ) : (
              <div className="space-y-2">
                {models.map((m) => {
                  const info = getModelInfo(m.name);
                  const selected = options.model === m.name;
                  return (
                    <button
                      key={m.name}
                      className={`w-full text-left p-3 rounded-lg border transition-all duration-200 ${selected ? "border-accent bg-accent/10 shadow-sm" : "border-border bg-background hover:border-border/80 hover:bg-white/5"}`}
                      onClick={() => handleSelectModel(m.name, true)}
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-sm font-medium truncate mr-2">{m.name}</span>
                        {selected && <span className="text-xs text-accent shrink-0">Selected</span>}
                      </div>
                      <div className="mt-1.5 space-y-1">
                        <p className="text-xs text-muted">{info.description}</p>
                        <div className="flex flex-wrap items-center gap-2 text-[10px]">
                          <span className="px-1.5 py-0.5 rounded bg-blue-500/20 text-blue-400">
                            {info.type}
                          </span>
                          <span className="px-1.5 py-0.5 rounded bg-gray-700/50 text-gray-400">
                            ⏱ {m.time}
                          </span>
                          <span className="text-muted">Best for: {info.bestFor}</span>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </Card>

          {/* LoRA (optional, T-PLT-153) */}
          <Card title="LoRA (optional)" icon={<Sparkles size={18} />}>
            <p className="text-xs text-muted mb-3">
              One LoRA on top of the selected model. LoRAs are family-specific: an SDXL LoRA
              belongs on an SDXL checkpoint, and on GGUF models it may error or do nothing.
            </p>
            <div className="grid grid-2 gap-4">
              <div>
                <label className="label">LoRA</label>
                <select
                  className="select"
                  value={options.loraName}
                  onChange={(e) => setOptions({ ...options, loraName: e.target.value })}
                >
                  <option value="">None</option>
                  {loras.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label">Strength</label>
                <select
                  className="select"
                  value={options.loraStrength}
                  disabled={!options.loraName}
                  onChange={(e) =>
                    setOptions({ ...options, loraStrength: Number(e.target.value) })
                  }
                >
                  {LORA_STRENGTHS.map((s) => (
                    <option key={s} value={s}>
                      {s.toFixed(2)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            {loras.length === 0 && (
              <div className="text-sm text-muted py-2">No LoRAs found in the loras folder</div>
            )}
          </Card>

          {/* LoRA download from Civitai */}
          <Card title="Download LoRA from Civitai" icon={<Download size={18} />}>
            <p className="text-xs text-muted mb-3">
              Paste a Civitai model version ID (digits only) or a full download URL.
              LoRAs are saved to ComfyUI's loras folder and appear in the picker above.
              Some creators require login — those will return a 401.
            </p>
            <div className="space-y-3">
              <div className="grid grid-2 gap-3">
                <input
                  className="input"
                  value={loraDownloadInput}
                  onChange={(e) => setLoraDownloadInput(e.target.value)}
                  placeholder="e.g. 750428 or https://civitai.com/api/download/models/750428"
                />
                <button
                  className="btn btn-primary"
                  disabled={loraDownloadStatus === "downloading" || !loraDownloadInput.trim()}
                  onClick={() => {
                    void downloadLora();
                  }}
                >
                  {loraDownloadStatus === "downloading" ? (
                    <>
                      <LoadingSpinner size="sm" /> Downloading…
                    </>
                  ) : (
                    "Download"
                  )}
                </button>
              </div>
              {loraDownloadStatus === "success" && (
                <div className="flex items-center gap-2 text-xs text-success">
                  <CheckCircle size={14} /> {loraDownloadMessage}
                </div>
              )}
              {loraDownloadStatus === "error" && (
                <div className="flex items-center gap-2 text-xs text-destructive">
                  <AlertTriangle size={14} /> {loraDownloadMessage}
                </div>
              )}
              {loraDownloadStatus === "idle" && loraDownloadInput.trim() && (
                <div className="text-xs text-muted">
                  Civitai model version IDs are digits only. Full download URLs also work.
                </div>
              )}
            </div>
          </Card>

          {/* Error — offers a next action, never a dead end */}
          {generation.error && !generation.isGenerating && (
            <ErrorState
              title="Generation failed"
              description={generation.error}
              retry={{
                label: "Try again",
                onClick: () => {
                  void generation.start(options as unknown as Record<string, unknown>);
                },
              }}
            />
          )}

          {/* Actions */}
          <div className="flex flex-col sm:flex-row gap-3 pt-4 border-t border-border">
            <button
              className="btn btn-primary w-full sm:w-auto flex items-center justify-center gap-2 px-6 py-3 text-lg"
              onClick={() => {
                void generation.start(options as unknown as Record<string, unknown>);
              }}
              disabled={generation.isGenerating || !comfyUiStatus?.running || !options.prompt.trim()}
            >
              {generation.isGenerating ? (
                <>
                  <LoadingSpinner size="sm" />
                  {generation.status === "queued" ? "Queued…" : "Generating…"}
                </>
              ) : (
                <>
                  <Play size={18} />
                  Generate
                </>
              )}
            </button>

            <button
              className="btn btn-secondary w-full sm:w-auto flex items-center justify-center gap-2 px-4 py-3 text-lg"
              onClick={() => {
                // Queue submits to the backend job queue (/job), not the
                // synchronous ComfyUI prompt flow useGeneration drives, so
                // it cannot share that lifecycle. Surface the outcome
                // directly and guard against double submits instead.
                if (queueing) return;
                setQueueing(true);
                void api
                  .queueImageJob(options.prompt, {
                    negative_prompt: options.negativePrompt,
                    steps: options.steps,
                    cfg_scale: options.cfgScale,
                    width: options.width,
                    height: options.height,
                    seed: options.seed,
                    sampler: options.sampler,
                    scheduler: options.scheduler,
                    ckpt_name: options.model || undefined,
                    lora_name: options.loraName || undefined,
                    lora_strength: options.loraStrength,
                    hires_fix: options.hiresFix,
                    hires_upscale: options.hiresUpscale,
                    hires_denoise: options.hiresDenoise,
                    hires_steps: options.hiresSteps,
                  })
                  .then((res) => {
                    showToast(`Image job queued (${res.job_id})`, "success");
                  })
                  .catch((e: unknown) => {
                    showToast(
                      `Failed to queue image job: ${e instanceof Error ? e.message : String(e)}`,
                      "error",
                    );
                  })
                  .finally(() => setQueueing(false));
              }}
              disabled={
                queueing || generation.isGenerating || !comfyUiStatus?.running || !options.prompt.trim()
              }
            >
              <Clock size={16} />
              {queueing ? "Queueing…" : "Queue"}
            </button>
          </div>
        </div>

        {/* Preview — sticky at natural height: as a plain grid child the
            card stretched to the full form height (h-full), which buried
            its content at the top of a multi-screen panel and read as an
            empty void (T-PLT-219). */}
        <div className="self-start md:sticky md:top-6">
          <Card
            title={generation.isGenerating ? "Live Preview" : "Preview"}
            className="min-h-[300px] sm:min-h-[500px]"
            glow={!!result || generation.isGenerating}
          >
            {generation.isGenerating && livePreviewUrl ? (
              <div className="space-y-4 animate-fade-in">
                <div className="relative aspect-square bg-background rounded-lg overflow-hidden border border-border">
                  <img
                    src={livePreviewUrl}
                    alt="Generating preview"
                    className="w-full h-full object-contain"
                  />
                  <div className="absolute top-2 right-2 flex items-center gap-1.5 px-2 py-1 bg-black/70 rounded-full text-[10px] text-white font-medium">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                    LIVE
                  </div>
                </div>
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span>
                      Step {generation.currentStep ?? 0} / {generation.totalSteps ?? options.steps}
                    </span>
                    <span>{generation.status}</span>
                  </div>
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span>{generation.formatElapsed()} · ETA {generation.formatETA()}</span>
                  </div>
                  <div className="progress-bar h-2">
                    <div
                      className="progress-fill progress-stripe"
                      style={{ width: `${Math.max(generation.progress * 100, 5)}%` }}
                    />
                  </div>
                </div>
              </div>
            ) : result ? (
              <div className="space-y-4 animate-scale-in">
                <div className="aspect-square bg-background rounded-lg overflow-hidden border border-border">
                  <img
                    src={`/output/images/${result.output_path.split(/[/\\]/).pop()}`}
                    alt="Generated"
                    className="w-full h-full object-contain"
                    onError={(e) => {
                      (e.target as HTMLImageElement).src = result.output_path;
                    }}
                  />
                </div>
                <div className="flex items-center justify-between text-sm">
                  <span className="text-muted">Seed: {result.seed}</span>
                  <StatusBadge status="completed" />
                </div>
                <div className="flex gap-2">
                  <a
                    href={`/output/images/${result.output_path.split(/[/\\]/).pop()}`}
                    download
                    className="btn btn-sm btn-secondary flex-1 flex items-center justify-center gap-1"
                  >
                    <Download size={14} />
                    Download
                  </a>
                  <button
                    className="btn btn-sm btn-accent flex-1 flex items-center justify-center gap-1"
                    onClick={() => {
                      // Store image path in localStorage for the video page to pick up
                      try {
                        localStorage.setItem(
                          "nma:i2v:image",
                          result.output_path.split(/[/\\]/).pop() ?? "",
                        );
                      } catch {
                        // localStorage unavailable — proceed without cross-page handoff
                      }
                      // Navigate to video page
                      window.location.href = "/create/video";
                    }}
                  >
                    <SkipForward size={14} />
                    Send to Video
                  </button>
                  <button
                    className="btn btn-sm btn-ghost flex items-center justify-center gap-1"
                    onClick={() => {
                      void generation.start(options as unknown as Record<string, unknown>);
                    }}
                  >
                    <RefreshCw size={14} />
                    Regenerate
                  </button>
                </div>
              </div>
            ) : latestCompleted?.outputPath ? (
              <div className="space-y-4 animate-fade-in">
                <div className="aspect-square bg-background rounded-lg overflow-hidden border border-border">
                  <img
                    src={`/output/images/${latestCompleted.outputPath.split(/[/\\]/).pop()}`}
                    alt="Latest generation"
                    className="w-full h-full object-contain"
                    onError={(e) => {
                      (e.target as HTMLImageElement).src = latestCompleted.outputPath ?? "";
                    }}
                  />
                </div>
                <p className="text-sm text-muted truncate" title={latestCompleted.prompt}>
                  {latestCompleted.prompt}
                </p>
                <div className="flex items-center justify-between text-sm">
                  <span className="text-muted">
                    {latestCompleted.model.split(".")[0]} ·{" "}
                    {new Date(latestCompleted.createdAt).toLocaleString()}
                  </span>
                  <StatusBadge status="completed" />
                </div>
                <div className="flex gap-2">
                  <a
                    href={`/output/images/${latestCompleted.outputPath.split(/[/\\]/).pop()}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-sm btn-secondary flex-1 flex items-center justify-center gap-1"
                  >
                    <Download size={14} />
                    Open
                  </a>
                  <button
                    className="btn btn-sm btn-ghost flex-1 flex items-center justify-center gap-1"
                    onClick={() => {
                      setOptions((prev) => ({
                        ...prev,
                        prompt: latestCompleted.prompt,
                        model: latestCompleted.model,
                      }));
                    }}
                  >
                    <RefreshCw size={14} />
                    Re-run
                  </button>
                </div>
              </div>
            ) : (
              <EmptyState
                title="No image generated"
                description="Enter a prompt and click Generate to create your first image"
                icon={<Image size={48} />}
                action={
                  options.prompt.trim() && !generation.isGenerating
                    ? {
                        label: "Generate",
                        onClick: () => {
                          void generation.start(options as unknown as Record<string, unknown>);
                        },
                        icon: <Play size={14} />,
                      }
                    : undefined
                }
              />
            )}
          </Card>
        </div>
      </div>

      {/* Generation History */}
      {generation.history.filter((e) => e.type === "image").length > 0 && (
        <div className="mt-8">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-foreground flex items-center gap-2">
              <Clock size={14} />
              Recent Generations
            </h3>
            <button
              onClick={() => generation.clearHistory()}
              className="text-xs text-muted hover:text-destructive underline"
            >
              Clear history
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {generation.history.filter((e) => e.type === "image").map((entry) => (
              <div
                key={entry.id}
                className="rounded-lg border border-border bg-surface p-3"
              >
                {entry.outputPath && (
                  <a
                    href={`/output/images/${entry.outputPath.split(/[/\\]/).pop()}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="block mb-2"
                    title="Open full image"
                  >
                    <img
                      src={`/output/images/${entry.outputPath.split(/[/\\]/).pop()}`}
                      alt={entry.prompt}
                      loading="lazy"
                      className="w-full h-40 object-cover rounded-md border border-border bg-background"
                      onError={(e) => {
                        (e.target as HTMLImageElement).src = entry.outputPath ?? "";
                      }}
                    />
                  </a>
                )}
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-medium truncate max-w-[60%]">{entry.prompt}</span>
                  <StatusBadge status={entry.status} />
                </div>
                <div className="flex items-center gap-2 text-xs text-muted mb-2">
                  <span>{entry.model.split(".")[0]}</span>
                  <span>·</span>
                  <span>{entry.type}</span>
                  {entry.durationSeconds !== undefined && (
                    <>
                      <span>·</span>
                      <span>{entry.durationSeconds.toFixed(0)}s</span>
                    </>
                  )}
                  <span>·</span>
                  <span>{new Date(entry.createdAt).toLocaleString()}</span>
                </div>
                {entry.outputPath && (
                  <div className="flex gap-2">
                    <a
                      href={`/output/images/${entry.outputPath.split(/[/\\]/).pop()}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="btn btn-xs btn-secondary flex-1 flex items-center justify-center gap-1"
                    >
                      <Download size={12} />
                      Open
                    </a>
                    <button
                      onClick={() => {
                        setOptions((prev) => ({
                          ...prev,
                          prompt: entry.prompt,
                          model: entry.model,
                        }));
                      }}
                      className="btn btn-xs btn-ghost flex-1 flex items-center justify-center gap-1"
                      title="Re-run with same settings"
                    >
                      <RefreshCw size={12} />
                      Re-run
                    </button>
                  </div>
                )}
                {entry.error && (
                  <div className="mt-1 text-xs text-destructive">{entry.error}</div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
