#!/usr/bin/env node
import { StdioServerTransport } from "@modelcontextprotocol/server/stdio";
import { McpServer as Server } from "@modelcontextprotocol/server";
import { SkillsExtension } from "@modelcontextprotocol/server/ext/skills";
import { nodeSkillFiles } from "@modelcontextprotocol/server/ext/skills/node";
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { encodeImage, residentVisionModels, resolveVisionModel, analyzeWithOllama, pickFallbackModel } from "../vision/vision-common.mjs";
import {
  BACKEND_URL,
  validateMcpToolCall,
  logRequest,
  generateRequestId,
  textResponse,
  MCPLifecycle,
  setupGracefulShutdown,
  BoundedCache,
  fetchWithTimeout,
} from "./_mcp_shared.mjs";

import { z } from "zod";
import { writeFileSync } from "node:fs";
// Startup debug log used to write unconditionally to D:/mcp-debug.log on
// every server start (outside the repo, appending forever). Now gated.
if (process.env.OLLAMA_TOOLS_DEBUG === "true") {
  writeFileSync("D:/mcp-debug.log", "[MCP-START] loaded, vision fallback = env or live-resolved\n", { flag: "a" });
}

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, "..", "..");
const CONTEXT_PATH = path.join(PROJECT_ROOT, "output", "mcp-context.json");
const PORTS_PATH = path.join(PROJECT_ROOT, "config", "ports.json");

// Load central port configuration. Falls back to env vars, then hardcoded defaults.
let ports = {};
try {
    if (existsSync(PORTS_PATH)) {
        ports = JSON.parse(readFileSync(PORTS_PATH, "utf-8"));
    }
} catch { /* ignore */ }

const BASE_URL = process.env.OLLAMA_URL || ports.ollama_url || "http://127.0.0.1:11434";
const COMFYUI_URL = process.env.COMFYUI_URL || ports.comfyui_url || "http://127.0.0.1:8188";
// BACKEND_URL is imported from _mcp_shared.mjs
const MAX_IMAGE_BASE64_BYTES = 20 * 1024 * 1024; // 20 MB safety cap
// validateMcpToolCall is imported from _mcp_shared.mjs

async function readImageBase64(imagePath) {
  const fs = await import("fs");
  const stat = fs.statSync(imagePath);
  const base64 = await encodeImage(imagePath);
  const compressedBytes = Buffer.byteLength(base64, "base64");
  if (compressedBytes > MAX_IMAGE_BASE64_BYTES) {
    throw new Error(`Image too large for Ollama: ${(compressedBytes / 1024 / 1024).toFixed(1)} MB (cap ${MAX_IMAGE_BASE64_BYTES / 1024 / 1024} MB)`);
  }
  return base64;
}

const PROMPT_TEMPLATES = {
  "3d-character": "a stylized 3D character concept, {description}, neutral A-pose, front view, studio lighting, white background, high detail, clean silhouette, game-ready",
  "3d-character-texture": "character texture sheet, {description}, albedo map, normal map details, clothing folds, skin pores, fabric materials, PBR-ready, neutral lighting",
  "3d-clothing": "clothing design, {description}, fabric texture, drape simulation reference, flat lay and worn view, material close-up, fashion tech pack style",
  "3d-skin-material": "skin material reference, {description}, subsurface scattering reference, pore detail, freckles/markings, neutral expression, studio lighting, reference plate",
  "3d-environment": "3D environment concept, {description}, wide shot, cinematic lighting, atmospheric fog, detailed props, game engine ready, matte painting style",
  "viz-ui": "UI screenshot analysis: list visible elements, text, layout issues, errors, and the highest-impact fix",
  "viz-responsive": "Responsive layout audit: viewport fit, touch targets, readability, hidden content, and one concrete fix",
  "viz-regression": "Regression review: what changed, what broke, severity, and the shortest patch path",
  "viz-compare": "Compare these two screenshots and summarize differences, improvements, and regressions",
  "viz-music-video": "Music-video frame analysis: visual elements, audio sync, style consistency, issues, and one production upgrade",
  "viz-consistency": "Visual consistency audit: color drift, typography mismatches, asset reuse needs, continuity issues, and recommendation",
};

const DEFAULT_NEGATIVE_PROMPT = "text, watermark, low quality, blurry, jpeg artifacts, cartoon, illustration, deformed, mutated, extra limbs, disfigured";

// ---------------------------------------------------------------------------
// Zod schemas for client-side tool argument validation (defense-in-depth,
// runs before the backend /api/mcp/validate-tool round trip).
// ---------------------------------------------------------------------------

const TOOL_SCHEMAS = {
  analyze_image: z.object({
    image_path: z.string().min(1, "image_path is required"),
    prompt: z.string().optional(),
    model: z.string().optional(),
    think: z.boolean().optional(),
  }),
  analyze_audio: z.object({
    filename: z.string().min(1, "filename is required"),
  }),
  generate_image: z.object({
    prompt: z.string().min(1, "prompt is required"),
    negative_prompt: z.string().optional(),
    width: z.number().int().positive().optional(),
    height: z.number().int().positive().optional(),
    workflow: z.string().optional(),
  }),
  generate_video: z.object({
    prompt: z.string().min(1, "prompt is required"),
    negative_prompt: z.string().optional(),
    width: z.number().int().positive().optional(),
    height: z.number().int().positive().optional(),
    duration: z.number().int().positive().optional(),
    fps: z.number().int().positive().optional(),
  }),
  list_audio_library: z.object({}),
  create_music_video_plan: z.object({
    filename: z.string().min(1, "filename is required"),
    style: z.string().optional(),
  }),
  suggest_3d_prompt: z.object({
    idea: z.string().min(1, "idea is required"),
    category: z.string().optional(),
    style: z.string().optional(),
  }),
  generate_3d_concept: z.object({
    description: z.string().min(1, "description is required"),
    category: z.string().optional(),
    width: z.number().int().positive().optional(),
    height: z.number().int().positive().optional(),
  }),
  plan_blender_script: z.object({
    description: z.string().min(1, "description is required"),
    target: z.string().optional(),
    model: z.string().optional(),
  }),
  update_mcp_context: z.object({
    context: z.record(z.any()).optional(),
  }),
  remix_list_sources: z.object({}),
  remix_probe: z.object({
    track: z.string().min(1, "track is required"),
  }),
  remix_from_prompt: z.object({
    prompt: z.string().min(1, "prompt is required"),
    base_recipe: z.record(z.any()).optional(),
  }),
  remix_preview: z.object({
    recipe: z.record(z.any()).refine(
      (r) => r && r.name && Array.isArray(r.slots),
      { message: "recipe must have name and slots array" },
    ),
  }),
  remix_build: z.object({
    recipe: z.record(z.any()).refine(
      (r) => r && r.name && Array.isArray(r.slots),
      { message: "recipe must have name and slots array" },
    ),
    overwrite: z.boolean().optional(),
  }),
  remix_job_status: z.object({
    job_id: z.string().min(1, "job_id is required"),
  }),
  remix_enhance: z.object({
    name: z.string().min(1, "name is required"),
    target_peak_dbfs: z.number().optional(),
    master_ceiling_dbfs: z.number().optional(),
    pre_highpass_hz: z.number().optional(),
    vocal_balance_db: z.number().optional(),
    output_format: z.enum(["wav", "mp3"]).optional(),
  }),
  remix_list: z.object({}),
  remix_get_file: z.object({
    name: z.string().min(1, "name is required"),
    which: z.string().min(1, "which is required"),
  }),
};

function validateToolArgs(toolName, args) {
  const schema = TOOL_SCHEMAS[toolName];
  if (!schema) return { ok: true, args: args || {} };
  const result = schema.safeParse(args || {});
  if (!result.success) {
    const issues = result.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`).join(", ");
    return { ok: false, error: `Invalid args for ${toolName}: ${issues}` };
  }
  return { ok: true, args: result.data };
}

function readMCPContext() {
  try {
    if (!existsSync(CONTEXT_PATH)) return null;
    const raw = readFileSync(CONTEXT_PATH, "utf-8");
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

const server = new Server(
  { name: "ollama-tools", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

// Lifecycle management
const lifecycle = new MCPLifecycle();
const contextCache = new BoundedCache(50, 300000); // 50 contexts, 5min TTL

setupGracefulShutdown(server, lifecycle);

lifecycle.onCleanup(() => {
  contextCache.clear();
  console.error("[ollama-tools] cleanup complete");
});

// Skills over MCP (SEP-2640): publish a folder of skills that clients can
// list, read, and verify before calling. Each SKILL.md maps to one or more
// of the tools defined above.
const catalog = await SkillsExtension.load(nodeSkillFiles(path.join(__dirname, "skills")));
catalog.attach(server);

// ============================================================
// TOOL DEFINITIONS
// ============================================================

server.server.setRequestHandler('tools/list', async () => ({
  tools: [
    {
      name: "analyze_image",
      description: "Analyze an image using Ollama vision model. Returns description, objects, colors, mood.",
      inputSchema: {
        type: "object",
        properties: {
          image_path: { type: "string", description: "Path or URL to the image" },
          prompt: { type: "string", description: "Question to ask about the image", default: "Describe this image in detail." },
          model: { type: "string", description: "Ollama vision model (gemma4:e2b-it-qat, detailed and reliable). Defaults to a resident vision model when one is warm; otherwise gemma4:e2b-it-qat.", default: "" },
          think: { type: "boolean", description: "Enable extended reasoning (Ollama 0.21.3+)", default: false },
        },
        required: ["image_path"],
      },
    },
    {
      name: "analyze_audio",
      description: "Analyze an audio file to extract BPM, beats, energy, sections.",
      inputSchema: {
        type: "object",
        properties: {
          filename: { type: "string", description: "Audio filename from the library" },
        },
        required: ["filename"],
      },
    },
    {
      name: "generate_image",
      description: "Generate an image via ComfyUI workflow.",
      inputSchema: {
        type: "object",
        properties: {
          prompt: { type: "string", description: "Image prompt" },
          negative_prompt: { type: "string", description: "Negative prompt", default: "" },
          width: { type: "number", description: "Width in pixels", default: 1024 },
          height: { type: "number", description: "Height in pixels", default: 1024 },
          workflow: { type: "string", description: "ComfyUI workflow name", default: "txt2img" },
        },
        required: ["prompt"],
      },
    },
    {
      name: "generate_video",
      description: "Generate a video clip via ComfyUI (Wan2.1 model).",
      inputSchema: {
        type: "object",
        properties: {
          prompt: { type: "string", description: "Video prompt" },
          negative_prompt: { type: "string", description: "Negative prompt", default: "" },
          width: { type: "number", description: "Width in pixels", default: 1024 },
          height: { type: "number", description: "Height in pixels", default: 768 },
          duration: { type: "number", description: "Duration in seconds", default: 4 },
          fps: { type: "number", description: "Frames per second", default: 24 },
        },
        required: ["prompt"],
      },
    },
    {
      name: "list_audio_library",
      description: "List all available audio tracks in the library.",
      inputSchema: { type: "object", properties: {} },
    },
    {
      name: "create_music_video_plan",
      description: "Create a music video production plan based on audio analysis and track characteristics.",
      inputSchema: {
        type: "object",
        properties: {
          filename: { type: "string", description: "Audio filename" },
          style: { type: "string", description: "Visual style preference (optional)" },
        },
        required: ["filename"],
      },
    },
    {
      name: "suggest_3d_prompt",
      description: "Enhance a raw idea into a 3D-ready prompt with skin/texture/clothing/material guidance. Returns an optimized prompt + negative prompt.",
      inputSchema: {
        type: "object",
        properties: {
          idea: { type: "string", description: "Raw character/object idea" },
          category: { type: "string", description: "One of: character, clothing, skin_material, environment", default: "character" },
          style: { type: "string", description: "Optional style hint (cyberpunk, fantasy, realistic, stylized)" },
        },
        required: ["idea"],
      },
    },
    {
      name: "generate_3d_concept",
      description: "Generate a concept image optimized for 3D conversion (Hunyuan3D-friendly). Uses prompt templates for characters, clothing, skin, or environments.",
      inputSchema: {
        type: "object",
        properties: {
          description: { type: "string", description: "Subject description" },
          category: { type: "string", description: "One of: 3d-character, 3d-character-texture, 3d-clothing, 3d-skin-material, 3d-environment", default: "3d-character" },
          width: { type: "number", description: "Width in pixels", default: 1024 },
          height: { type: "number", description: "Height in pixels", default: 1024 },
        },
        required: ["description"],
      },
    },
    {
      name: "plan_blender_script",
      description: "Generate an executable Blender Python script (bpy) from a natural-language description. Returns the script plus an instruction summary and required assets. The returned script can be executed with blender_execute_blender_code.",
      inputSchema: {
        type: "object",
        properties: {
          description: { type: "string", description: "What to build in Blender (e.g. 'low-poly knight with metal armor', 'studio lighting rig for product viz')" },
          target: { type: "string", description: "Asset type hint: mesh, material, rig, scene, lighting, cleanup, uv", default: "mesh" },
          model: { type: "string", description: "Ollama text model", default: "qwen3.5:4b" },
        },
        required: ["description"],
      },
    },
    {
      name: "update_mcp_context",
      description: "Update the shared MCP context (character, scene, audio, visualization state) so other tools/servers can use it.",
      inputSchema: {
        type: "object",
        properties: {
          context: {
            type: "object",
            description: "Partial context to merge: { character?, scene?, audio?, visualization? }",
          },
        },
        required: ["context"],
      },
    },
    // ---- Remix / mashup (remix plan B1; JSON-Schema contracts recorded in
    //      docs/knowledge-library/platform/mcp-contracts-2026.md) ----
    {
      name: "remix_list_sources",
      description: "Tracks with separated stems, per-stem availability, and cached probe data (bpm, duration, first-audible) where a probe exists. The first call of any remix job.",
      inputSchema: { type: "object", properties: {} },
    },
    {
      name: "remix_probe",
      description: "Tempo and advisory key for one source track. key_confident is advisory only: chroma flatness on this library makes the detected key untrustworthy.",
      inputSchema: {
        type: "object",
        properties: {
          track: { type: "string", description: "Source track (stem directory) name" },
        },
        required: ["track"],
      },
    },
    {
      name: "remix_from_prompt",
      description: "Draft a mashup recipe from one natural-language sentence (e.g. 'make a darker version of X using its drums and bass plus the vocals from Y'). Returns {recipe, explanation, warnings} for review — it never renders; call remix_preview then remix_build with the returned recipe. Pass base_recipe (a recipe object) to revise it with one sentence ('vocals up 2 dB'); the response then also carries changes, the human-readable diff.",
      inputSchema: {
        type: "object",
        properties: {
          prompt: { type: "string", description: "Natural-language mashup request, or a revision sentence when base_recipe is present" },
          base_recipe: { type: "object", description: "Optional recipe to revise (the exact /build request shape); when present the prompt is interpreted as deltas against it" },
        },
        required: ["prompt"],
      },
    },
    {
      name: "remix_preview",
      description: "Resolve a recipe without rendering: timeline, per-source stretch ratios, measured levels, and structured warnings (near-silent layers with a source_start_bar hint).",
      inputSchema: {
        type: "object",
        properties: {
          recipe: { type: "object", description: "The build recipe: {name, target_bpm, slots:[{layers:[{track,stem,gain_db,key_shift_semitones,source_start_bar,lowpass_hz?,brightness_db?}], bars, crossfade_bars}], beats_per_bar?}" },
        },
        required: ["recipe"],
      },
    },
    {
      name: "remix_build",
      description: "Render a recipe to output/remixes/<name>/ (vocals/drums/bass/other.wav + remix.json). Submits the job and polls to completion (builds measured 8-23 s), returning the final payload: name, stems, duration, manifest, warnings.",
      inputSchema: {
        type: "object",
        properties: {
          recipe: { type: "object", description: "The build recipe (same shape as remix_preview's). Set overwrite=true to replace an existing remix; it defaults to false so a build never clobbers silently." },
        },
        required: ["recipe"],
      },
    },
    {
      name: "remix_job_status",
      description: "Status of a build/enhance job: queued | running | done | failed, with the result payload on done and the error on failed.",
      inputSchema: {
        type: "object",
        properties: {
          job_id: { type: "string", description: "Job id returned by remix_build or remix_enhance" },
        },
        required: ["job_id"],
      },
    },
    {
      name: "remix_enhance",
      description: "Master an already-rendered remix with the Suno chain (highpass, EQ, vocal balance, limiter). Submits and polls to completion (~60 s).",
      inputSchema: {
        type: "object",
        properties: {
          name: { type: "string", description: "Remix name (the directory under output/remixes/)" },
          target_peak_dbfs: { type: "number", description: "Default -1.0" },
          master_ceiling_dbfs: { type: "number", description: "Default -1.0" },
          pre_highpass_hz: { type: "number", description: "Omit for the chain's own default" },
          vocal_balance_db: { type: "number", description: "Default 0.0" },
          output_format: { type: "string", description: "wav or mp3", default: "wav" },
        },
        required: ["name"],
      },
    },
    {
      name: "remix_list",
      description: "Rendered remixes, each with its manifest (slots, layers, gains, key shifts, source offsets) — the reopen-and-rearrange view.",
      inputSchema: { type: "object", properties: {} },
    },
    {
      name: "remix_get_file",
      description: "The playable URL for one stem (vocals/drums/bass/other) or the mastered 'master' of a rendered remix. Served by the backend, so the URL is a localhost API path.",
      inputSchema: {
        type: "object",
        properties: {
          name: { type: "string", description: "Remix name" },
          which: { type: "string", description: "vocals | drums | bass | other | master" },
        },
        required: ["name", "which"],
      },
    },
  ],
}));

// ============================================================
// TOOL HANDLERS
// ============================================================

server.server.setRequestHandler('tools/call', async (request) => {
  const { name, arguments: args } = request.params;
  const reqId = generateRequestId();
  logRequest(reqId, name, "start");

  // Client-side zod validation (fast, no network round trip).
  const argCheck = validateToolArgs(name, args);
  if (!argCheck.ok) {
    logRequest(reqId, name, `zod-error: ${argCheck.error}`);
    return textResponse(argCheck.error, true);
  }
  const effectiveArgs = argCheck.args;

  // Validate arguments against the in-repo schema registry (non-fatal:
  // unknown tools and validation failures are logged and passed through).
  // NOTE: `effectiveArgs` is const from zod, so the validated dict goes in a
  // new binding — reassigning it would throw TypeError at runtime.
  let finalArgs = effectiveArgs;
  try {
    const validated = await validateMcpToolCall(name, effectiveArgs);
    if (validated !== null) {
      request.params = { ...request.params, arguments: validated };
      finalArgs = validated;
    }
  } catch (err) {
    logRequest(reqId, name, `validation-error: ${err.message}`);
  }

  try {
    switch (name) {
      case "analyze_image":
        return await analyzeImage(reqId, finalArgs);
      case "analyze_audio":
        return await analyzeAudio(reqId, finalArgs);
      case "generate_image":
        return await generateImage(reqId, finalArgs);
      case "generate_video":
        return await generateVideo(reqId, finalArgs);
      case "list_audio_library":
        return await listAudioLibrary(reqId);
      case "create_music_video_plan":
        return await createMusicVideoPlan(reqId, finalArgs);
      case "suggest_3d_prompt":
        return await suggest3DPrompt(reqId, finalArgs);
      case "generate_3d_concept":
        return await generate3DConcept(reqId, finalArgs);
      case "plan_blender_script":
        return await planBlenderScript(reqId, finalArgs);
      case "update_mcp_context":
        return await updateMCPContext(reqId, finalArgs);
      case "remix_list_sources":
        return await remixListSources(reqId);
      case "remix_probe":
        return await remixProbe(reqId, finalArgs);
      case "remix_from_prompt":
        return await remixFromPrompt(reqId, finalArgs);
      case "remix_preview":
        return await remixPreview(reqId, finalArgs);
      case "remix_build":
        return await remixBuild(reqId, finalArgs);
      case "remix_job_status":
        return await remixJobStatus(reqId, finalArgs);
      case "remix_enhance":
        return await remixEnhance(reqId, finalArgs);
      case "remix_list":
        return await remixList(reqId);
      case "remix_get_file":
        return await remixGetFile(reqId, finalArgs);
      default:
        logRequest(reqId, name, "unknown-tool");
        return textResponse(`Unknown tool: ${name}`, true);
    }
  } catch (err) {
    logRequest(reqId, name, `error: ${err.message}`);
    return textResponse(`Error: ${err.message}`, true);
  }
});

async function analyzeImage(reqId, args) {
  if (!args.image_path) {
    return textResponse("Missing required arg: image_path", true);
  }

  let imageData;
  if (args.image_path.startsWith("http")) {
    logRequest(reqId, "analyze_image", "fetching-remote-image");
    const res = await fetchWithTimeout(args.image_path);
    const buf = Buffer.from(await res.arrayBuffer());
    imageData = buf.toString("base64");
  } else {
    const fs = await import("fs");
    const abs = path.resolve(args.image_path);
    if (!fs.existsSync(abs)) {
      return textResponse(`Image not found: ${abs}`, true);
    }
    logRequest(reqId, "analyze_image", `reading-local: ${abs}`);
    imageData = await readImageBase64(abs);
  }

  const { model: activeModel, why: modelWhy } = await resolveVisionModel(args.model);
  logRequest(reqId, "analyze_image", `calling-ollama model=${activeModel} (${modelWhy})`);

  const prompt = args.prompt || "Describe this image in detail.";
  const fallbackModel = await pickFallbackModel(activeModel);
  const attempts = [
    { model: activeModel, label: "primary" },
    { model: fallbackModel, label: "fallback" },
  ];

  let lastError;
  for (const attempt of attempts) {
    if (attempt.model === activeModel && attempt.label !== "primary") continue;
    try {
      const text = await analyzeWithOllama(imageData, prompt, attempt.model, 4096, !!args.think, attempt.label === "fallback" ? "2m" : undefined);
      logRequest(reqId, "analyze_image", `ollama-ok model=${attempt.model} (${attempt.label})`);
      return textResponse(text);
    } catch (err) {
      lastError = err.message;
      logRequest(reqId, "analyze_image", `ollama-fail model=${attempt.model} err=${err.message}`);
    }
  }
  return textResponse(`Ollama vision failed: ${lastError || "unknown error"}`, true);
}

async function analyzeAudio(reqId, args) {
  if (!args.filename) {
    return textResponse("Missing required arg: filename", true);
  }
  logRequest(reqId, "analyze_audio", `filename=${args.filename}`);
  const res = await fetchWithTimeout(`${BACKEND_URL}/api/audio/analysis/${encodeURIComponent(args.filename)}`);
  const data = await res.json();
  return textResponse(JSON.stringify(data, null, 2));
}

async function generateImage(reqId, args) {
  logRequest(reqId, "generate_image", `prompt=${args.prompt}`);
  try {
    const checkpoint = args.checkpoint || "sd_xl_base_1.0.safetensors";
    const workflow = {
      "3": {
        inputs: {
          seed: Math.floor(Math.random() * 1000000000),
          steps: 20,
          cfg: 7,
          sampler_name: "euler",
          scheduler: "normal",
          denoise: 1,
          model: ["4", 0],
          positive: ["6", 0],
          negative: ["7", 0],
          latent_image: ["5", 0],
        },
        class_type: "KSampler",
      },
      "4": {
        inputs: { ckpt_name: checkpoint },
        class_type: "CheckpointLoaderSimple",
      },
      "5": {
        inputs: {
          batch_size: 1,
          height: args.height || 1024,
          width: args.width || 1024,
        },
        class_type: "EmptyLatentImage",
      },
      "6": {
        inputs: { text: args.prompt, clip: ["4", 1] },
        class_type: "CLIPTextEncode",
      },
      "7": {
        inputs: { text: args.negative_prompt || "text, watermark, low quality, blurry", clip: ["4", 1] },
        class_type: "CLIPTextEncode",
      },
      "8": {
        inputs: { samples: ["3", 0], vae: ["4", 2] },
        class_type: "VAEDecode",
      },
      "9": {
        inputs: { filename_prefix: "ollama_tool", images: ["8", 0] },
        class_type: "SaveImage",
      },
    };

    const res = await fetchWithTimeout(`${COMFYUI_URL}/prompt`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: workflow }),
    }, 120000);
    const data = await res.json();
    if (data.prompt_id) {
      return textResponse(`✅ Image generation queued: ${data.prompt_id}\nPrompt: "${args.prompt}"\nSize: ${args.width || 1024}x${args.height || 1024}`);
    }
    logRequest(reqId, "generate_image", `comfyui-warn prompt_id-missing`);
    return textResponse(`⚠️ ComfyUI response: ${JSON.stringify(data)}`);
  } catch (err) {
    logRequest(reqId, "generate_image", `comfyui-error: ${err.message}`);
    return textResponse(`❌ ComfyUI not available: ${err.message}`, true);
  }
}

async function generateVideo(reqId, args) {
  logRequest(reqId, "generate_video", `prompt=${args.prompt}`);
  try {
    const workflow = {
      "1": {
        inputs: {
          seed: Math.floor(Math.random() * 1000000000),
          steps: 20,
          cfg: 7,
          sampler_name: "euler",
          scheduler: "normal",
          denoise: 1,
          model: ["4", 0],
          positive: ["6", 0],
          negative: ["7", 0],
          latent_image: ["5", 0],
        },
        class_type: "KSampler",
      },
      "3": {
        inputs: {
          width: Math.floor((args.width || 1024) / 8),
          height: Math.floor((args.height || 768) / 8),
          batch_size: 1,
        },
        class_type: "EmptySD3LatentImage",
      },
      "4": {
        inputs: { ckpt_name: "wan2.1_t2v_14B_fp16.safetensors" },
        class_type: "CheckpointLoaderSimple",
      },
      "5": {
        inputs: { text: args.prompt, clip: ["4", 1] },
        class_type: "CLIPTextEncode",
      },
      "6": {
        inputs: { text: args.negative_prompt || "text, watermark, low quality, blurry", clip: ["4", 1] },
        class_type: "CLIPTextEncode",
      },
      "7": {
        inputs: { samples: ["1", 0], vae: ["4", 2] },
        class_type: "VAEEncode",
      },
      "8": {
        inputs: { samples: ["7", 0], noise_mask: ["3", 0] },
        class_type: "KSampler",
      },
      "9": {
        inputs: { samples: ["8", 0] },
        class_type: "VAEDecode",
      },
      "10": {
        inputs: { images: ["9", 0], filename_prefix: "ollama_video_tool" },
        class_type: "SaveImage",
      },
    };

    const res = await fetchWithTimeout(`${COMFYUI_URL}/prompt`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: workflow }),
    });
    if (!res.ok) {
      const text = await res.text().catch(() => "");
      return textResponse(`❌ ComfyUI error (${res.status}): ${text.slice(0, 200)}`, true);
    }
    const data = await res.json();
    if (data.prompt_id) {
      return textResponse(`✅ Video generation queued: ${data.prompt_id}\nPrompt: "${args.prompt}"\nDuration: ${args.duration || 4}s\nFPS: ${args.fps || 24}`);
    }
    logRequest(reqId, "generate_video", `comfyui-warn prompt_id-missing`);
    return textResponse(`⚠️ ComfyUI response: ${JSON.stringify(data)}`);
  } catch (err) {
    logRequest(reqId, "generate_video", `comfyui-error: ${err.message}`);
    return textResponse(`❌ ComfyUI not available: ${err.message}`, true);
  }
}

async function listAudioLibrary(reqId) {
  logRequest(reqId, "list_audio_library", "fetching-backend");
  const res = await fetchWithTimeout(`${BACKEND_URL}/api/audio/files`);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return textResponse(`Backend error (${res.status}): ${text.slice(0, 200)}`, true);
  }
  const data = await res.json();
  const files = (data.files || []).map((f) => f.filename).join("\n");
  return textResponse(`Available tracks:\n${files}`);
}

async function createMusicVideoPlan(reqId, args) {
  if (!args.filename) {
    return textResponse("Missing required arg: filename", true);
  }
  logRequest(reqId, "create_music_video_plan", `filename=${args.filename}`);
  const analysisRes = await fetchWithTimeout(`${BACKEND_URL}/api/audio/analysis/${encodeURIComponent(args.filename)}`);
  if (!analysisRes.ok) {
    const text = await analysisRes.text().catch(() => "");
    return textResponse(`Backend error (${analysisRes.status}): ${text.slice(0, 200)}`, true);
  }
  const analysis = await analysisRes.json();
  
  const plan = {
    track: args.filename,
    bpm: analysis.tempo_bpm,
    duration: analysis.duration_seconds,
    energy: analysis.energy_curve,
    recommended_style: analysis.tempo_bpm > 120 ? "high-energy" : "chill",
    scenes: analysis.sections?.map((s) => ({
      start: s.start,
      end: s.end,
      type: s.type,
      energy: s.energy,
    })),
  };

  return textResponse(JSON.stringify(plan, null, 2));
}

async function suggest3DPrompt(reqId, args) {
  const idea = args?.idea;
  if (!idea || typeof idea !== "string") {
    return textResponse("Missing required arg: idea", true);
  }
  const category = (args?.category || "character").toLowerCase();
  const style = args?.style ? `, ${args.style} style` : "";
  const template = PROMPT_TEMPLATES[`3d-${category}`] || PROMPT_TEMPLATES["3d-character"];
  let positive = template.replace("{description}", idea) + style;

  // Enrich with frontend context when available
  const ctx = readMCPContext();
  if (ctx?.visualization?.style) {
    positive += `, ${ctx.visualization.style} visual style`;
  }
  if (ctx?.audio?.energy && ctx.audio.energy > 0.7) {
    positive += ", high energy pose";
  } else if (ctx?.audio?.energy && ctx.audio.energy < 0.3) {
    positive += ", calm relaxed pose";
  }
  if (ctx?.character?.notes) {
    positive += `, ${ctx.character.notes}`;
  }

  const result = {
    category,
    positive,
    negative: DEFAULT_NEGATIVE_PROMPT,
    context_used: !!ctx,
    note: "Use this prompt to generate a concept image for 3D conversion.",
  };
  logRequest(reqId, "suggest_3d_prompt", `category=${category} idea=${idea.slice(0, 40)}`);
  return textResponse(JSON.stringify(result, null, 2));
}

async function generate3DConcept(reqId, args) {
  const description = args?.description;
  if (!description || typeof description !== "string") {
    return textResponse("Missing required arg: description", true);
  }
  const category = (args?.category || "3d-character").toLowerCase();
  const template = PROMPT_TEMPLATES[category] || PROMPT_TEMPLATES["3d-character"];
  const prompt = template.replace("{description}", description);
  const negative = DEFAULT_NEGATIVE_PROMPT;
  logRequest(reqId, "generate_3d_concept", `category=${category} desc=${description.slice(0, 40)}`);
  return await generateImage(reqId, {
    prompt,
    negative_prompt: negative,
    width: args?.width || 1024,
    height: args?.height || 1024,
  });
}

async function planBlenderScript(reqId, args) {
  const description = args?.description;
  if (!description || typeof description !== "string") {
    return textResponse("Missing required arg: description", true);
  }
  const target = (args?.target || "mesh").toLowerCase();
  // qwen3.5:9b was pruned 2026-10-10; qwen3.5:4b is the resident text model.
  const model = args?.model || "qwen3.5:4b";
  logRequest(reqId, "plan_blender_script", `target=${target} desc=${description.slice(0, 40)}`);

  const systemPrompt = `You are a Blender Python (bpy) expert. Generate ONLY valid bpy scripts.

CRITICAL API RULES:
- mesh.vertices is read-only for adding vertices; use Mesh.from_pydata(verts, edges, faces) to build meshes
- object.children is read-only; parent with Object.parent = parent_obj, NOT .children.append()
- Always assign the mesh to the object: obj.data = mesh
- Use bpy.context.active_object or bpy.context.selected_objects after ops
- Never reference undefined variables (check spelling: obelisk vs obelik vs obeli)
- Return ONLY JSON, no markdown fences

NEGATIVE EXAMPLE (never do this):
{"script": "mesh = bpy.data.meshes.new('M'); mesh.vertices.add(1); ..."}
WHY WRONG: vertices.add() does not exist for adding geometry; the script would crash. Use from_pydata as above.`;

  const userPrompt = `Create a Blender Python script for: ${description}

Target type: ${target}

Return ONLY JSON, no markdown fences:
{"script":"import bpy\\n...","instructions":"step-by-step","required_assets":[]}

Rules:
- Use bpy only, metric units, meaningful names
- The script MUST be complete and runnable end-to-end (no truncation, no "... continue here" placeholders)
- Add basic materials when relevant using the CORRECT pattern above
- required_assets lists external files ONLY; empty array when self-contained
- No external files unless in required_assets`;

  // Flat JSON schema for constrained decoding (Ollama format=schema).
  // Grammar enforces shape; the prompt above enforces intent. Keep flat —
  // deep nesting degrades small-model output.
  const responseSchema = {
    type: "object",
    properties: {
      script: { type: "string" },
      instructions: { type: "string" },
      required_assets: { type: "array", items: { type: "string" } },
    },
    required: ["script", "instructions", "required_assets"],
  };

  try {
    const res = await fetchWithTimeout(`${BASE_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model,
        messages: [
          { role: "system", content: systemPrompt },
          { role: "user", content: userPrompt },
        ],
        stream: false,
        keep_alive: "60s",
        think: false,
        format: responseSchema,
        options: { num_ctx: 8192, num_predict: 8192, temperature: 0.2 },
      }),
    }, 180000);

    if (!res.ok) {
      const text = await res.text().catch(() => "");
      return textResponse(`Ollama error (${res.status}): ${text.slice(0, 200)}`, true);
    }

    const data = await res.json();
    const raw = data.message?.content || "";
    const thinking = data.message?.thinking || "";

    // Debug log to file
    try {
      const { writeFileSync } = await import("node:fs");
      writeFileSync(path.join(PROJECT_ROOT, "output", "ollama-debug.json"), JSON.stringify({
        reqId, model, done_reason: data.done_reason, contentLength: raw.length, thinkingLength: thinking.length,
        content: raw.slice(0, 500), thinking: thinking.slice(0, 500),
      }, null, 2));
    } catch {}

    // Try to extract JSON from the response - prefer top-level object with known keys
    const trimmed = raw.trim();
    let jsonMatch = trimmed.match(/\{[\s\S]*\}/);
    let parsed;
    if (jsonMatch) {
      try {
        parsed = JSON.parse(jsonMatch[0]);
      } catch {
        // fallback: try to find a JSON object with expected keys
      }
    }
    if (!parsed) {
      const scriptMatch = trimmed.match(/\{\s*"script"\s*:\s*"/);
      if (scriptMatch) {
        const start = scriptMatch.index;
        const candidate = trimmed.slice(start);
        const endMatch = candidate.match(/\}\s*$/);
        const jsonStr = endMatch ? candidate.slice(0, endMatch.index + 1) : candidate;
        try {
          parsed = JSON.parse(jsonStr);
        } catch {
          parsed = null;
        }
      }
    }
    if (!parsed) {
      return textResponse(`Ollama did not return parseable JSON for blender script.\nRaw output:\n${trimmed.slice(0, 2000)}`, true);
    }

    const script = parsed.script || "";
    if (!script.includes("bpy") && !script.includes("import bpy")) {
      return textResponse(`Generated script does not appear to use bpy.\nRaw output:\n${raw.slice(0, 2000)}`, true);
    }

    const result = {
      target,
      description,
      script,
      instructions: parsed.instructions || "",
      required_assets: Array.isArray(parsed.required_assets) ? parsed.required_assets : [],
      note: "Execute this script with blender_execute_blender_code or in Blender's Text Editor.",
    };

    logRequest(reqId, "plan_blender_script", "generated");
    return textResponse(JSON.stringify(result, null, 2));
  } catch (err) {
    logRequest(reqId, "plan_blender_script", `error=${err.message}`);
    return textResponse(`Failed to generate Blender script: ${err.message}`, true);
  }
}

// ============================================================
// REMIX TOOL HANDLERS (remix plan B1)
// All of them are thin bridges to the backend's /api/audio/remix/*
// surface — the DSP, job registry and validation live there, so an MCP
// client and the studio UI share one implementation.
// ============================================================

const REMIX_POLL_TIMEOUT_MS = 240000; // build measured 8-23 s, enhance ~60 s

async function pollRemixJob(jobId, timeoutMs = REMIX_POLL_TIMEOUT_MS) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    const res = await fetchWithTimeout(
      `${BACKEND_URL}/api/audio/remix/jobs/${encodeURIComponent(jobId)}`,
      {},
      15000,
    );
    if (!res.ok) {
      const text = await res.text().catch(() => "");
      throw new Error(`Remix job status error (${res.status}): ${text.slice(0, 200)}`);
    }
    last = await res.json();
    if (last && (last.state === "done" || last.state === "failed")) return last;
    await new Promise((r) => setTimeout(r, 1500));
  }
  return last
    ? { ...last, note: `still ${last.state} after ${Math.round(timeoutMs / 1000)}s — poll remix_job_status later` }
    : null;
}

async function remixListSources(reqId) {
  logRequest(reqId, "remix_list_sources", "fetching-backend");
  const res = await fetchWithTimeout(`${BACKEND_URL}/api/audio/remix/sources`);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return textResponse(`Backend error (${res.status}): ${text.slice(0, 200)}`, true);
  }
  const data = await res.json();
  return textResponse(JSON.stringify(data, null, 2));
}

async function remixProbe(reqId, args) {
  if (!args.track) return textResponse("Missing required arg: track", true);
  logRequest(reqId, "remix_probe", `track=${args.track}`);
  const res = await fetchWithTimeout(`${BACKEND_URL}/api/audio/remix/probe/${encodeURIComponent(args.track)}`);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return textResponse(`Backend error (${res.status}): ${text.slice(0, 200)}`, true);
  }
  const data = await res.json();
  return textResponse(JSON.stringify(data, null, 2));
}

async function remixFromPrompt(reqId, args) {
  if (!args.prompt) return textResponse("Missing required arg: prompt", true);
  logRequest(reqId, "remix_from_prompt", `prompt=${String(args.prompt).slice(0, 80)}${args.base_recipe ? " (revision)" : ""}`);
  const res = await fetchWithTimeout(
    `${BACKEND_URL}/api/audio/remix/from-prompt`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: args.prompt, ...(args.base_recipe ? { base_recipe: args.base_recipe } : {}) }),
    },
    180000, // the local model drafts; the deterministic fallback is fast, the model is not
  );
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return textResponse(`Backend error (${res.status}): ${text.slice(0, 200)}`, true);
  }
  const data = await res.json();
  // The warnings carry the guards an agent must respect (excluded fixtures,
  // substituted tracks, missing stems). Surface them in the text, not only
  // in the JSON, so a client that shows only text still sees them.
  const warnings = Array.isArray(data.warnings) && data.warnings.length
    ? `\n\nWarnings:\n- ${data.warnings.join("\n- ")}`
    : "";
  return textResponse(`${data.explanation}\n\nRecipe (draft — review, then remix_preview / remix_build):\n${JSON.stringify(data.recipe, null, 2)}${warnings}`);
}

async function remixPreview(reqId, args) {
  if (!args.recipe) return textResponse("Missing required arg: recipe", true);
  logRequest(reqId, "remix_preview", `name=${args.recipe?.name ?? "?"}`);
  const res = await fetchWithTimeout(
    `${BACKEND_URL}/api/audio/remix/preview`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(args.recipe),
    },
    120000,
  );
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return textResponse(`Backend error (${res.status}): ${text.slice(0, 200)}`, true);
  }
  const data = await res.json();
  return textResponse(JSON.stringify(data, null, 2));
}

async function remixBuild(reqId, args) {
  if (!args.recipe) return textResponse("Missing required arg: recipe", true);
  const name = args.recipe?.name ?? "?";
  logRequest(reqId, "remix_build", `name=${name}`);
  const res = await fetchWithTimeout(
    `${BACKEND_URL}/api/audio/remix/build`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(args.recipe),
    },
    60000,
  );
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    return textResponse(`Build rejected (${res.status}): ${body.slice(0, 300)}`, true);
  }
  const accepted = await res.json();
  logRequest(reqId, "remix_build", `job=${accepted.job_id} polling`);
  const final = await pollRemixJob(accepted.job_id);
  return textResponse(JSON.stringify(final, null, 2));
}

async function remixJobStatus(reqId, args) {
  if (!args.job_id) return textResponse("Missing required arg: job_id", true);
  logRequest(reqId, "remix_job_status", `job=${args.job_id}`);
  const res = await fetchWithTimeout(`${BACKEND_URL}/api/audio/remix/jobs/${encodeURIComponent(args.job_id)}`);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return textResponse(`Backend error (${res.status}): ${text.slice(0, 200)}`, true);
  }
  const data = await res.json();
  return textResponse(JSON.stringify(data, null, 2));
}

async function remixEnhance(reqId, args) {
  if (!args.name) return textResponse("Missing required arg: name", true);
  logRequest(reqId, "remix_enhance", `name=${args.name}`);
  const { name, ...overrides } = args;
  const res = await fetchWithTimeout(
    `${BACKEND_URL}/api/audio/remix/${encodeURIComponent(name)}/enhance`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(overrides),
    },
    60000,
  );
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    return textResponse(`Enhance rejected (${res.status}): ${body.slice(0, 300)}`, true);
  }
  const accepted = await res.json();
  logRequest(reqId, "remix_enhance", `job=${accepted.job_id} polling`);
  const final = await pollRemixJob(accepted.job_id);
  return textResponse(JSON.stringify(final, null, 2));
}

async function remixList(reqId) {
  logRequest(reqId, "remix_list", "fetching-backend");
  const res = await fetchWithTimeout(`${BACKEND_URL}/api/audio/remix/list`);
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    return textResponse(`Backend error (${res.status}): ${text.slice(0, 200)}`, true);
  }
  const data = await res.json();
  return textResponse(JSON.stringify(data, null, 2));
}

async function remixGetFile(reqId, args) {
  if (!args.name || !args.which) return textResponse("Missing required args: name, which", true);
  logRequest(reqId, "remix_get_file", `${args.name}/${args.which}`);
  const url = `${BACKEND_URL}/api/audio/remix/${encodeURIComponent(args.name)}/file/${encodeURIComponent(args.which)}`;
  // HEAD-ish check via a ranged GET is wasteful; instead report the URL and
  // let the backend 404 if the remix or stem is missing. The agent asked for
  // a locator, not the bytes.
  return textResponse(JSON.stringify({ url, name: args.name, which: args.which }, null, 2));
}

async function updateMCPContext(reqId, args) {
  const patch = args?.context || args;
  if (!patch || typeof patch !== "object") {
    return textResponse("Missing required arg: context (partial context object)", true);
  }
  try {
    const { writeFileSync, existsSync, mkdirSync } = await import("node:fs");
    const ctxPath = path.join(PROJECT_ROOT, "output", "mcp-context.json");
    const dir = path.dirname(ctxPath);
    if (!existsSync(dir)) mkdirSync(dir, { recursive: true });
    const prev = readMCPContext() || {};
    const next = { ...prev, ...patch, updatedAt: Date.now() };
    writeFileSync(ctxPath, JSON.stringify(next, null, 2));
    logRequest(reqId, "update_mcp_context", `keys=${Object.keys(patch).join(",")}`);
    return textResponse(JSON.stringify({ ok: true, context: next }, null, 2));
  } catch (e) {
    logRequest(reqId, "update_mcp_context", `error=${e.message}`);
    return textResponse(`Failed to update context: ${e.message}`, true);
  }
}

// ============================================================
// START SERVER
// ============================================================

const transport = new StdioServerTransport();
await server.connect(transport);
lifecycle.markReady();
console.error("Ollama Tools MCP server running on stdio");
console.error("  Lifecycle: " + lifecycle.state);
