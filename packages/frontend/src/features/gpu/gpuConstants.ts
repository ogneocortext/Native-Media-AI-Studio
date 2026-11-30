// ---------------------------------------------------------------------------
// gpuConstants.ts — shared constants + types for the GPU Monitor page
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Process → app-function mapping (best-effort, user-facing labels)
// ---------------------------------------------------------------------------
export const PROCESS_LABELS: Record<string, string> = {
  "Unity.exe": "Unity Editor — 3D scene / animation",
  "Unity Hub.exe": "Unity Hub — project manager",
  "Blender.exe": "Blender — 3D rendering / scene build",
  "ollama.exe": "Ollama — model server",
  "llama-server.exe": "Ollama — active model inference",
  "python.exe": "Python — backend / audio analysis",
  "node.exe": "Node.js — MCP servers / frontend",
  "chrome.exe": "Chrome — UI / BrowserOS",
  "msedge.exe": "Edge — UI / BrowserOS",
  "ComfyUI.exe": "ComfyUI — image / video generation",
  "main.py": "ComfyUI — diffusion worker",
  "uvicorn.exe": "FastAPI — backend server",
  "Remotion.exe": "Remotion — video render",
  "DaVinci Resolve.exe": "DaVinci Resolve — video editing",
} as const;

export const THROTTLE_TEMP = 83;

export const MAX_HISTORY = 17280; // 24h at 5s poll (~500KB JSON)
export const HISTORY_KEY = "gpu:history:v2";
export const POLL_OPTIONS = [5, 10, 30] as const;

export const RANGE_OPTIONS = [
  { id: "5m", label: "5m", ms: 5 * 60 * 1000 },
  { id: "15m", label: "15m", ms: 15 * 60 * 1000 },
  { id: "1h", label: "1h", ms: 60 * 60 * 1000 },
  { id: "6h", label: "6h", ms: 6 * 60 * 60 * 1000 },
  { id: "12h", label: "12h", ms: 12 * 60 * 60 * 1000 },
  { id: "24h", label: "24h", ms: 24 * 60 * 60 * 1000 },
] as const;
export type RangeId = (typeof RANGE_OPTIONS)[number]["id"];

export interface DataPoint {
  time: number;
  label: string;
  temp?: number;
  vram?: number;
  util?: number;
  /** Board power draw in watts (NVML), when the sensor reports it. */
  power?: number;
  /** Dominant workload key for this sample (T-PLT-82), when attributed. */
  workload?: string;
  /** Resident Ollama model names at this sample (T-PLT-96), when the DB
   * row carries them. Undefined means the row predates residency
   * sampling (unknown), distinct from an empty list (sampled, none). */
  models?: string[];
}

// ---------------------------------------------------------------------------
// Workload keys (backend classifier, T-PLT-81) → display label + chart color
// ---------------------------------------------------------------------------
export const WORKLOAD_LABELS: Record<string, string> = {
  ollama: "Ollama",
  "atomic-chat": "Atomic Chat",
  comfyui: "ComfyUI",
  devin: "Devin",
  kilo: "Kilo",
  vscode: "VS Code",
  "studio-backend": "Studio backend",
  unity: "Unity",
  blender: "Blender",
  ffmpeg: "FFmpeg",
  system: "Windows / desktop",
  browser: "Browser",
  python: "Python",
  node: "Node.js",
  other: "Other",
};

export const WORKLOAD_COLORS: Record<string, string> = {
  ollama: "#34d399",
  "atomic-chat": "#2dd4bf",
  comfyui: "#a78bfa",
  devin: "#f472b6",
  kilo: "#fb923c",
  vscode: "#60a5fa",
  "studio-backend": "#38bdf8",
  unity: "#facc15",
  blender: "#e879f9",
  ffmpeg: "#a3e635",
  system: "#6b7280",
  browser: "#818cf8",
  python: "#22d3ee",
  node: "#84cc16",
  other: "#4b5563",
};

export function workloadLabel(key?: string): string {
  if (!key) return "Unattributed";
  return WORKLOAD_LABELS[key] ?? "Other";
}

export function workloadColor(key?: string): string {
  if (!key) return "transparent";
  return WORKLOAD_COLORS[key] ?? WORKLOAD_COLORS.other;
}

// ---------------------------------------------------------------------------
// Chart readability helpers (constants only)
// ---------------------------------------------------------------------------
export const AXIS_TICK = { fontSize: 11, fill: "#a8b0bd" } as const;
export const TOOLTIP_STYLE = {
  background: "rgba(13,14,19,0.97)",
  border: "1px solid rgba(255,255,255,0.12)",
  borderRadius: 10,
  fontSize: 12,
  padding: "8px 10px",
  boxShadow: "0 8px 24px rgba(0,0,0,0.5)",
} as const;
