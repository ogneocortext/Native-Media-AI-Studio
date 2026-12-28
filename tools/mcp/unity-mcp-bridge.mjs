#!/usr/bin/env node
/**
 * Unity MCP Bridge for Kilo Code
 * Wraps the `unity` CLI as a local MCP server.
 */
import { StdioServerTransport } from "@modelcontextprotocol/server/stdio";
import { McpServer } from "@modelcontextprotocol/server";
import { readFileSync } from "fs";
import { dirname, join } from "path";
import { fileURLToPath } from "url";
import { z } from "zod";
import {
  BACKEND_URL,
  validateMcpToolCall,
  logRequest,
  MCPLifecycle,
  setupGracefulShutdown,
  BoundedCache,
} from "./_mcp_shared.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
// Use environment variable or derive from repo root (tools/mcp -> ../../)
const DEFAULT_PROJECT_PATH = join(__dirname, "..", "..", "unity-project-mcp");
// Handle both relative and absolute paths
let PROJECT_PATH = process.env.UNITY_PROJECT_PATH || DEFAULT_PROJECT_PATH;
// Convert relative path to absolute (relative to repo root)
if (!PROJECT_PATH.includes(":") && !PROJECT_PATH.startsWith("/")) {
  PROJECT_PATH = join(__dirname, "..", "..", PROJECT_PATH);
}

let cachedPortInfo = null;
let cacheAge = 0;
const PORT_CACHE_TTL_MS = 2000;
let cachedCommandNames = null;
let commandCacheAge = 0;
const COMMAND_CACHE_TTL_MS = 30000;

// com.unity.pipeline 1.x renamed every command to "<group> <name>" and
// params to kebab-case. config/unity-pipeline-map.json is shared with the
// backend (app/api/unity_control.py) so both clients of /api/exec translate
// identically. Tool names exposed to MCP callers stay unchanged.
const UNITY_MAP_PATH = join(__dirname, "..", "..", "config", "unity-pipeline-map.json");
let unityMap = { commandAliases: {}, paramRenames: {} };
try {
  unityMap = JSON.parse(readFileSync(UNITY_MAP_PATH, "utf-8"));
} catch {
  // Missing map degrades to pass-through; 1.x names still work.
}

function toUnityCommandName(command) {
  return unityMap.commandAliases?.[command] || command;
}

/** The last port file read that turned out to describe a dead Unity. */
let stalePortFile = null;

/** A heartbeat older than this means Unity is gone, whatever the pid says. */
const HEARTBEAT_MAX_AGE_MS = 120000;

/**
 * Is the port file describing a Unity that is actually up?
 *
 * The file is written at startup and refreshed on heartbeat, so it outlives a
 * crash or a force-quit. Two cheap checks turn a confusing "fetch failed" into
 * an actionable message: heartbeat age first (no syscall), then the pid.
 */
function isPortInfoLive(info) {
  if (!info || typeof info.port !== "number") return false;
  const hb = Date.parse(info.lastHeartbeat || "");
  if (Number.isFinite(hb) && Date.now() - hb > HEARTBEAT_MAX_AGE_MS) return false;
  if (info.pid) {
    try {
      process.kill(info.pid, 0); // signal 0 tests existence, delivers nothing
    } catch (e) {
      if (e && e.code === "ESRCH") return false;
    }
  }
  return true;
}

/** Why Unity is unreachable, stated specifically enough to act on. */
function unityUnavailableReason() {
  if (stalePortFile) {
    const hb = Date.parse(stalePortFile.lastHeartbeat || "");
    const when = Number.isFinite(hb) ? new Date(hb).toISOString() : "unknown";
    return (
      "Unity MCP server is not running: the port file is stale " +
      `(last heartbeat ${when}, pid ${stalePortFile.pid ?? "?"}). ` +
      "Open the project in Unity, or start it headless with " +
      "scripts/start-unity-headless.ps1"
    );
  }
  return "Unity MCP server not running (no port file)";
}

function getPortInfo() {
  const now = Date.now();
  if (cachedPortInfo && now - cacheAge < PORT_CACHE_TTL_MS) {
    return cachedPortInfo;
  }
  try {
    const raw = readFileSync(
      join(PROJECT_PATH, "Library", "Pipeline", ".unity-pipeline-port"),
      "utf-8",
    );
    const parsed = JSON.parse(raw);
    cachedPortInfo = isPortInfoLive(parsed) ? parsed : null;
    if (!cachedPortInfo) stalePortFile = parsed;
    cacheAge = now;
    return cachedPortInfo;
  } catch {
    cachedPortInfo = null;
    return null;
  }
}

async function unityFetch(path, opts = {}, timeoutMs = 30000) {
  const info = getPortInfo();
  if (!info) return { error: unityUnavailableReason() };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`http://127.0.0.1:${info.port}${path}`, {
      ...opts,
      headers: {
        Authorization: `Bearer ${info.evalToken}`,
        ...(opts.headers || {}),
      },
      signal: controller.signal,
    });
    if (!res.ok) return { error: `Unity API error: ${res.status} ${res.statusText}` };
    return await res.json();
  } catch (e) {
    if (e.name === "AbortError") return { error: `Unity API request timed out (${timeoutMs}ms)` };
    // Node's "fetch failed" hides whether the port is closed, the token is
    // wrong, or Unity died mid-request. Report what we actually know.
    const cause = e && e.cause && (e.cause.code || e.cause.message);
    return {
      error:
        `Unity MCP server unreachable on port ${info.port}` +
        (cause ? ` (${cause})` : "") +
        ". " +
        unityUnavailableReason(),
    };
  } finally {
    clearTimeout(timer);
  }
}

function normalizeUnityParameters(command, parameters = {}) {
  const params = { ...parameters };

  // Per-command legacy param renames (keyed on the resolved 1.x name).
  const renames = unityMap.paramRenames?.[command] || {};
  for (const [from, to] of Object.entries(renames)) {
    if (from in params) {
      if (!(to in params)) params[to] = params[from];
      delete params[from];
    }
  }

  // Unwrap settings wrapper if model nested everything under "settings"
  if (params.settings && typeof params.settings === "object" && !params.component && !params.componentType) {
    Object.assign(params, params.settings);
    delete params.settings;
  }

  // Normalize add_component parameter schema
  if (command === "component add") {
    // Ensure target exists
    if (!params.target && params.name) {
      params.target = params.name;
    }
  }

  // 1.x params are kebab-case; convert any remaining snake_case keys.
  for (const key of Object.keys(params)) {
    if (key.includes("_")) {
      const kebab = key.replace(/_/g, "-");
      if (!(kebab in params)) params[kebab] = params[key];
      delete params[key];
    }
  }

  return params;
}

async function execUnity(command, parameters = {}) {
  const unityCommand = toUnityCommandName(command);
  if (unityCommand !== "list_pipeline_commands" && !(await isKnownCommand(unityCommand))) {
    return { error: `Unknown Unity command '${command}' (resolved to '${unityCommand}'). Use list_pipeline_commands to inspect available commands.` };
  }
  const normalized = normalizeUnityParameters(unityCommand, parameters);
  return unityFetch(`/api/exec`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ command: unityCommand, parameters: normalized }),
  });
}

async function listCommands() {
  const data = await unityFetch(`/api/commands?detail=compact`);
  // This used to `return []` on error, discarding the message unityFetch
  // built, so "Unity is not running" looked identical to "this Unity has no
  // commands". Propagate it and let the caller decide.
  if (data.error) return data;
  return data.commands || [];
}

// Create MCP server
const server = new McpServer(
  { name: "unity-mcp-bridge", version: "1.1.0" },
  { capabilities: { tools: {} } },
);

server.registerTool(
  "list_pipeline_commands",
  {
    description: "List all commands exposed by the connected Unity Pipeline server.",
    inputSchema: z.object({}),
  },
  async () => {
    const commands = await listCommands();
      // A JSON blob that merely contains an `error` key is what made this
      // opaque; report the failure as readable text instead.
      if (!Array.isArray(commands)) {
        return {
          content: [{ type: "text", text: commands.error || "Unity unavailable" }],
          isError: true,
        };
      }
      return {
        content: [{ type: "text", text: JSON.stringify(commands, null, 2) }],
        isError: commands.length === 0,
    };
  },
);

// Register a generic "unity_command" tool that proxies any Unity command
async function isKnownCommand(command) {
  const now = Date.now();
  if (cachedCommandNames && now - commandCacheAge < COMMAND_CACHE_TTL_MS) {
    return cachedCommandNames.has(command);
  }
  const commands = await listCommands();
  // listCommands returns the error object on failure, so test the shape rather
    // than the length.
    if (!Array.isArray(commands)) return true; // offline / legacy server
    if (commands.length === 0) return true; // Preserve offline/legacy-server compatibility.
  cachedCommandNames = new Set(commands.map((entry) => typeof entry === "string" ? entry : entry?.name).filter(Boolean));
  commandCacheAge = now;
  return cachedCommandNames.has(command);
}

server.registerTool(
  "unity_command",
  {
    description:
      "Execute a Unity Editor command. Use this to create GameObjects, add components, control animation, capture screenshots, build, and more.",
    inputSchema: z.object({
      command: z
            .string()
            .describe(
              "Unity command name — 1.x grouped form (e.g., 'gameobject create', 'capture scene_view') or a legacy flat name (create_gameobject) which is auto-translated",
            ),
          parameters: z
            .record(z.any())
            .describe("Command parameters as key-value pairs"),
        }),
  },
  async ({ command, parameters }) => {
    // Validated params are the ones that run: validateMcpToolCall is
    // non-fatal (null when the backend is down), so fall back to raw params.
    const validated = await validateMcpToolCall(command, parameters || {});
    const effectiveParams = validated !== null ? validated : parameters || {};
    const result = await execUnity(command, effectiveParams);
    return {
      content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
    };
  },
);

// Register specific commonly-used tools
const commonTools = [
  {
    name: "create_gameobject",
    desc: "Create a GameObject or primitive (cube/sphere/capsule/cylinder/plane/quad)",
    params: {
      name: z.string().optional(),
      primitive: z
        .enum(["cube", "sphere", "capsule", "cylinder", "plane", "quad"])
        .optional(),
    },
  },
  {
    name: "add_component",
    desc: "Add a component to a GameObject",
    params: { target: z.string(), type: z.string() },
  },
  {
    name: "capture_scene_view",
    desc: "Capture the Scene View to a PNG file",
    params: {
      save_path: z.string(),
      width: z.number().optional(),
      height: z.number().optional(),
    },
  },
  {
    name: "editor_status",
    desc: "Get Unity Editor status (compiling, play mode, etc.)",
    params: {},
  },
  {
    name: "create_scene",
    desc: "Create a new scene",
    params: { path: z.string() },
  },
  {
    name: "create_animation_clip",
    desc: "Create an AnimationClip asset",
    params: {
      path: z.string(),
      frameRate: z.number().optional(),
      loop: z.boolean().optional(),
    },
  },
];

for (const tool of commonTools) {
  server.registerTool(
    tool.name,
    { description: tool.desc, inputSchema: tool.params },
    async (params) => {
      const result = await execUnity(tool.name, params);
      return {
        content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
      };
    },
  );
}

// Start

/**
 * Read beat_data.json generated by analyze_and_sync.py.
 *
 * Canonical location: <repo>/output/beat_data/beat_data.json, written via
 * output_dir("beat_data") in tools/lib/paths.py. The bridge used to read
 * tools/output/beat_data.json, which nothing writes, so get_beat_data and
 * create_beat_animation always reported "not found".
 */
function getBeatData() {
  try {
    const beatDataPath = join(
      __dirname,
      "..",
      "..",
      "output",
      "beat_data",
      "beat_data.json"
    );
    return JSON.parse(readFileSync(beatDataPath, "utf-8"));
  } catch {
    return null;
  }
}

// Music-video-specific tools

server.registerTool(
  "get_beat_data",
  {
    description:
      "Read beat_data.json generated by analyze_and_sync.py. Returns tempo (BPM), beat_times, and 24fps keyframes for music-synchronized animation.",
    inputSchema: z.object({}),
  },
  async () => {
    const data = getBeatData();
    if (!data) {
      return {
        content: [
          {
            type: "text",
            text: JSON.stringify(
              {
                error:
                  "beat_data.json not found. Run: python tools/audio/analyze_and_sync.py <audio_file>",
              },
              null,
              2,
            ),
          },
        ],
      };
    }
    return { content: [{ type: "text", text: JSON.stringify(data, null, 2) }] };
  },
);

server.registerTool(
  "create_beat_animation",
  {
    description:
      "Create an AnimationClip with keyframes at each beat interval. Uses beat_data.json for timing. Animates the target object's localScale for a pulsing effect synced to the music beat.",
    inputSchema: z.object({
          object_name: z.string().describe("Name of the GameObject to animate"),
          clip_path: z
            .string()
            .describe(
              "Asset path for the AnimationClip (e.g., Assets/Animations/beat_anim.anim)",
            ),
          pulse_scale: z
            .number()
            .default(1.5)
            .describe("Max scale multiplier on each beat"),
          frame_rate: z.number().default(24).describe("Animation frame rate"),
          max_beats: z.number().optional().describe("Limit to first N beats"),
        }),
  },
  async ({
    object_name,
    clip_path,
    pulse_scale = 1.5,
    frame_rate = 24,
    max_beats,
  }) => {
    const beatData = getBeatData();
    if (!beatData) {
      return {
        content: [
          {
            type: "text",
            text: "beat_data.json not found. Run: python tools/audio/analyze_and_sync.py <audio_file>",
          },
        ],
      };
    }
    const keyframes = max_beats
      ? beatData.keyframes.slice(0, max_beats)
      : beatData.keyframes;
    return {
      content: [
        {
          type: "text",
          text: JSON.stringify(
            {
              instructions: `Apply beat-scaled keyframes to '${object_name}' at '${clip_path}'`,
              tempo: beatData.tempo,
              keyframe_count: keyframes.length,
              keyframes,
              params: { pulse_scale, frame_rate },
            },
            null,
            2,
          ),
        },
      ],
    };
  },
);

server.registerTool(
  "capture_frame_sequence",
  {
    description:
      "Generate capture commands for rendering an animation sequence. Defaults to 240 frames at 24fps (10 seconds).",
    inputSchema: z.object({
          fps: z.number().default(24).describe("Frames per second"),
          duration_seconds: z.number().default(10).describe("Duration in seconds"),
          output_dir: z
            .string()
            .describe(
              "Directory to save frames (e.g., Assets/Textures/auto_frame)",
            ),
          width: z.number().default(1280).describe("Output width"),
          height: z.number().default(720).describe("Output height"),
        }),
  },
  async ({
    fps = 24,
    duration_seconds = 10,
    output_dir,
    width = 1280,
    height = 720,
  }) => {
    const total = fps * duration_seconds;
    return {
      content: [
        {
          type: "text",
          text: JSON.stringify(
            {
              total_frames: total,
              fps,
              duration_seconds,
              output_dir,
              resolution: { width, height },
              note: `Add AutoCapture.cs to a GameObject and start Play mode, or use capture_scene_view for individual frames.`,
            },
            null,
            2,
          ),
        },
      ],
    };
  },
);

server.registerTool(
  "set_object_visibility",
  {
    description: "Show or hide a GameObject in the scene. Use this to add/remove characters from view without deleting them.",
    inputSchema: z.object({
      object_name: z.string().describe("Name of the GameObject"),
      visible: z.boolean().describe("true = show, false = hide"),
    }),
  },
  async ({ object_name, visible }) => {
    const result = await execUnity("set_object_visibility", { object_name, visible });
    return {
      content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
    };
  },
);

server.registerTool(
  "list_animations",
  {
    description: "List AnimationClips on a GameObject or its children.",
    inputSchema: z.object({
      object_name: z.string().describe("Root GameObject name"),
    }),
  },
  async ({ object_name }) => {
    const result = await execUnity("list_animations", { object_name });
    return {
      content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
    };
  },
);

server.registerTool(
  "play_animation",
  {
    description: "Play an AnimationClip on a GameObject with wrap mode, speed, and optional fade.",
    inputSchema: z.object({
      object_name: z.string().describe("Target GameObject name"),
      clip_name: z.string().describe("AnimationClip name"),
      speed: z.number().default(1).describe("Playback speed multiplier"),
      wrap_mode: z.string().default("once").describe("Unity WrapMode: once, loop, pingpong, clamp"),
      fade_time: z.number().optional().describe("Cross-fade duration in seconds"),
    }),
  },
  async (params) => {
    const result = await execUnity("play_animation", params);
    return {
      content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
    };
  },
);

server.registerTool(
  "stop_animation",
  {
    description: "Stop animation on a GameObject and optionally return to a pose or bind pose.",
    inputSchema: z.object({
      object_name: z.string().describe("Target GameObject name"),
      return_to_bind_pose: z.boolean().default(true).describe("Return to bind pose after stop"),
    }),
  },
  async ({ object_name, return_to_bind_pose }) => {
    const result = await execUnity("stop_animation", { object_name, return_to_bind_pose });
    return {
      content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
    };
  },
);

server.registerTool(
  "blend_animation",
  {
    description: "Cross-fade from one AnimationClip to another on a GameObject over a duration.",
    inputSchema: z.object({
      object_name: z.string().describe("Target GameObject name"),
      from_clip: z.string().describe("Current AnimationClip name"),
      to_clip: z.string().describe("Target AnimationClip name"),
      fade_time: z.number().default(0.5).describe("Blend duration in seconds"),
    }),
  },
  async (params) => {
    const result = await execUnity("blend_animation", params);
    return {
      content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
    };
  },
);

// NOTE: `list_pipeline_commands` is registered once, above (near the top of the
// file). It used to be registered here a second time, which made this bridge
// throw `Error: Tool list_pipeline_commands is already registered` on startup,
// so the whole server - and therefore every Unity tool here - was unreachable.
// The duplicate is removed rather than renamed: both copies returned the same
// listCommands() payload, and the surviving registration is the earlier one,
// which also flags an empty command list via `isError`.

server.registerTool(
  "plan_unity_scene",
  {
    description:
      "Generate a structured sequence of Unity Editor commands from a natural-language scene description. Returns executable command objects for unity_command or specific tools.",
    inputSchema: z.object({
       description: z.string().describe("Scene/object description (e.g. 'a neon-lit cyberpunk alley with a pulsing hologram')"),
       target: z.string().optional().describe("Hint: character, environment, lighting, animation"),
       model: z.string().optional().describe("Ollama text model").default("llama3.2:3b"),
     }),
  },
  async ({ description, target, model }) => {
    const knownCommands = [
      "create_gameobject",
      "add_component",
      "capture_scene_view",
      "create_scene",
      "create_animation_clip",
      "set_object_visibility",
      "list_animations",
      "play_animation",
      "stop_animation",
      "blend_animation",
      "capture_frame_sequence",
      "get_beat_data",
      "create_beat_animation",
      "list_pipeline_commands",
      "unity_command",
    ];

    const systemPrompt = `You are a Unity Editor workflow planner. Return ONLY valid JSON, no markdown fences, no commentary.

RULES:
- "command" MUST be exactly one of the Valid commands list. Never invent a command name.
- "parameters" MUST be an object (possibly empty {}). Never use arrays or strings for parameters.
- Prefer specific tools (create_gameobject, set_object_visibility) over the generic unity_command fallback.
- Keep the plan short: 1-6 commands that directly build what was asked.

FEW-SHOT EXAMPLE (copy structure, change content):
User: "a red cube on a plane, hidden trex"
{"summary":"Red cube scene with hidden trex","commands":[{"command":"create_gameobject","parameters":{"name":"RedCube","primitive":"cube"}},{"command":"set_object_visibility","parameters":{"object_name":"Trex","visible":false}}],"notes":[]}`;

    const userPrompt = `Generate Unity Editor commands for: ${description}
Target: ${target || "general"}
Valid commands: ${knownCommands.join(", ")}

Return JSON only:
{"summary":"...","commands":[{"command":"create_gameobject","parameters":{}}],"notes":[]}`;

    // Flat schema for constrained decoding (Ollama format=schema).
    // Grammar enforces shape; the prompt enforces command vocabulary.
    const responseSchema = {
      type: "object",
      properties: {
        summary: { type: "string" },
        commands: {
          type: "array",
          items: {
            type: "object",
            properties: {
              command: { type: "string" },
              parameters: { type: "object" },
            },
            required: ["command", "parameters"],
          },
        },
        notes: { type: "array", items: { type: "string" } },
      },
      required: ["summary", "commands", "notes"],
    };

    try {
      const res = await fetch(`${BACKEND_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: model || "llama3.2:3b",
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
      });

      // Manual timeout wrapper for broader compatibility
      const timeoutPromise = new Promise((_, reject) =>
        setTimeout(() => reject(new Error("Ollama request timed out")), 180000),
      );

      const data = await Promise.race([
        (async () => {
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          return res.json();
        })(),
        timeoutPromise,
      ]);
      const raw = data.message?.content || "";

      // Debug log to file
      try {
        const { writeFileSync } = await import("node:fs");
        const { join } = await import("path");
        const __dirname = dirname(fileURLToPath(import.meta.url));
        const PROJECT_ROOT = join(__dirname, "..", "..");
        writeFileSync(join(PROJECT_ROOT, "output", "unity-debug.json"), JSON.stringify({
          reqId: Math.random().toString(36).slice(2, 8),
          model: model || "llama3.2:3b",
          done_reason: data.done_reason,
          contentLength: raw.length,
          thinkingLength: (data.message?.thinking || "").length,
          content: raw.slice(0, 500),
          thinking: (data.message?.thinking || "").slice(0, 500),
        }, null, 2));
      } catch {}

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
        const summaryMatch = trimmed.match(/\{\s*"summary"\s*:\s*"/);
        if (summaryMatch) {
          const start = summaryMatch.index;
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
        return {
          content: [
            {
              type: "text",
              text: `Ollama did not return parseable JSON for Unity scene plan.\nRaw output:\n${trimmed.slice(0, 2000)}`,
              isError: true,
            },
          ],
        };
      }

      const commands = Array.isArray(parsed.commands) ? parsed.commands : [];
      const unknown = commands
        .map((c) => c?.command)
        .filter((cmd) => !knownCommands.includes(cmd));

      const result = {
        summary: parsed.summary || "",
        commands,
        notes: Array.isArray(parsed.notes) ? parsed.notes : [],
        unknown_commands: unknown,
        next_step: unknown.length
          ? `Replace unknown commands: ${unknown.join(", ")}`
          : "Execute commands sequentially with unity_command.",
      };

      return {
        content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
      };
    } catch (err) {
      return {
        content: [
          {
            type: "text",
            text: `Failed to generate Unity scene plan: ${err.message}`,
            isError: true,
          },
        ],
      };
    }
  },
);

const transport = new StdioServerTransport();
await server.connect(transport);

// Lifecycle management
const lifecycle = new MCPLifecycle();
setupGracefulShutdown(server, lifecycle);
lifecycle.markReady();
console.error("Unity MCP Bridge running");
console.error("  Lifecycle: " + lifecycle.state);
