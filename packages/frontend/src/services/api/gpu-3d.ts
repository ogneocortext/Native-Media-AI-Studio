/**
 * Frontend client for /api/health/gpu and /api/3d — GPU monitoring and 3D generation.
 */

import { getApiBase } from "./core";
import { getJson, postJson, postForm, fetchJson } from "./typed-fetch";
import { fetchWithTimeout } from "../fetchWithTimeout";
import { getGoGpuUrl } from "../portConfig";
import type {
  GPUSnapshot,
  GPUProcessInfo,
  GPUHistoryPoint,
  GPUStats,
  Generate3DRequest,
  Generate3DResponse,
  CharacterBuildRequest,
  CharacterBuildResponse,
} from "./types";

const BASE = "/api/health/gpu";
const BASE_3D = "/api/3d";

/**
 * Raw go-gpu /api/gpu/latest sample (port 3854, served inside go-studio).
 * Field names mirror gpu.go's gpuSample struct.
 */
interface GoGpuSample {
  ts_ms: number;
  name: string;
  temp_c?: number | null;
  gpu_util?: number | null;
  mem_ctrl_util?: number | null;
  mem_used_mb?: number | null;
  mem_total_mb?: number | null;
  power_draw_w?: number | null;
  power_limit_w?: number | null;
  sm_clock_mhz?: number | null;
  mem_clock_mhz?: number | null;
  fan_util?: number | null;
  processes?: { pid: number; used_mb: number }[];
}

/**
 * Map a go-gpu sample to the app's GPUSnapshot shape.
 *
 * go-gpu polls nvidia-smi every ~2 s and keeps a ring buffer, giving a
 * ~2 s-fresh view of util/memory/temperature/power without touching NVML
 * or the Python event loop. Derived fields (memory_free_mb, memory_percent)
 * are computed from the raw used/total values. Per-process data from
 * nvidia-smi only carries pid + used_memory, so process names are
 * placeholder "unknown" until the backend attribution layer is wired.
 */
function mapGoGpuSample(sample: GoGpuSample): GPUSnapshot {
  const used = sample.mem_used_mb ?? 0;
  const total = sample.mem_total_mb ?? 0;
  return {
    available: true,
    name: sample.name,
    memory_used_mb: used,
    memory_free_mb: Math.max(0, total - used),
    memory_total_mb: total,
    memory_percent: total > 0 ? (used / total) * 100 : 0,
    gpu_utilization: sample.gpu_util ?? null,
    memory_controller_utilization: sample.mem_ctrl_util ?? null,
    temperature_c: sample.temp_c ?? null,
    temperature: sample.temp_c ?? undefined,
    gpu_utilization_pct: sample.gpu_util ?? undefined,
    power_draw_w: sample.power_draw_w ?? null,
    power_limit_w: sample.power_limit_w ?? null,
    processes: sample.processes?.map((p) => ({
      pid: p.pid,
      name: "unknown",
      used_mb: p.used_mb,
      kind: "compute",
    })) ?? [],
  };
}

/**
 * Get current GPU snapshot from go-gpu (:3854).
 * Falls back to the backend /api/health/gpu if go-gpu is unreachable.
 */
export async function getGoGpuSnapshot(): Promise<GPUSnapshot> {
  const url = `${getGoGpuUrl()}/api/gpu/latest`;
  const response = await fetchWithTimeout(url, { timeout: 10000 });
  if (!response.ok) {
    throw new Error(`go-gpu snapshot failed: ${response.status}`);
  }
  const sample = (await response.json()) as GoGpuSample;
  return mapGoGpuSample(sample);
}

/**
 * Get current GPU snapshot (memory, utilization, temperature, processes).
 */
export async function getGPUSnapshot(): Promise<GPUSnapshot> {
  return getJson<GPUSnapshot>(BASE, { timeout: 30000 });
}

/**
 * Get GPU processes (PID, name, memory).
 */
export async function getGPUProcesses(): Promise<{ processes: GPUProcessInfo[]; count: number }> {
  return getJson<{ processes: GPUProcessInfo[]; count: number }>(`${BASE}/processes`, { timeout: 30000 });
}

/**
 * Get GPU history (time-series data).
 */
export async function getGPUHistory(
  range?: string,
  limit = 2000,
  includeProcesses = false,
  includeModels = false,
): Promise<{ points: GPUHistoryPoint[]; count: number }> {
  const params = new URLSearchParams();
  if (range) params.set("range", range);
  params.set("limit", String(limit));
  if (includeProcesses) params.set("include_processes", "true");
  if (includeModels) params.set("include_models", "true");
  return getJson<{ points: GPUHistoryPoint[]; count: number }>(
    `${BASE}/history?${params.toString()}`,
    { timeout: 30000 },
  );
}

/**
 * Get GPU statistics (aggregated).
 */
export async function getGPUStats(range?: string): Promise<GPUStats> {
  const params = new URLSearchParams();
  if (range) params.set("range", range);
  return getJson<GPUStats>(`${BASE}/stats?${params.toString()}`, { timeout: 30000 });
}

/**
 * Clear GPU history (optionally keep N days).
 */
export async function clearGPUHistory(keepDays = 0): Promise<{ deleted: number }> {
  return fetchJson<{ deleted: number }>(`${BASE}/history?keep_days=${keepDays}`, {
    method: "DELETE",
    timeout: 30000,
  });
}

/**
 * Get 3D service status.
 */
export async function get3DStatus(): Promise<Record<string, unknown>> {
  const base = getApiBase();
  return getJson<Record<string, unknown>>(`${base}${BASE_3D}/status`, { timeout: 30000 });
}

/**
 * Generate 3D model from text prompt.
 * Long-running (up to 10 minutes).
 */
export async function generate3D(request: Generate3DRequest): Promise<Generate3DResponse> {
  const base = getApiBase();
  return postJson<Generate3DResponse>(`${base}${BASE_3D}/generate`, request, { timeout: 600000 });
}

/**
 * Generate 3D model from image file.
 * Long-running (up to 10 minutes).
 */
export async function generate3DFromImage(
  file: File,
  opts?: { steps?: number; output_name?: string; model?: string; seed?: number },
): Promise<Generate3DResponse> {
  const base = getApiBase();
  const form = new FormData();
  form.append("file", file, file.name);
  const params = new URLSearchParams();
  if (opts?.steps) params.set("steps", String(opts.steps));
  if (opts?.output_name) params.set("output_name", opts.output_name);
  if (opts?.model) params.set("model", opts.model);
  if (opts?.seed !== undefined) params.set("seed", String(opts.seed));
  return postForm<Generate3DResponse>(`${base}${BASE_3D}/generate-image?${params.toString()}`, form, {
    timeout: 600000,
  });
}

/**
 * Generate 3D model from image via the local CLI pipeline.
 * Long-running (up to 30 minutes); uses Hunyuan3D -> optimize -> decimate.
 */
export async function generate3DFromImagePipeline(
  file: File,
  opts?: { steps?: number; output_name?: string; model?: string; seed?: number },
): Promise<Generate3DResponse> {
  const base = getApiBase();
  const form = new FormData();
  form.append("file", file, file.name);
  const params = new URLSearchParams();
  if (opts?.steps) params.set("steps", String(opts.steps));
  if (opts?.output_name) params.set("output_name", opts.output_name);
  if (opts?.model) params.set("model", opts.model);
  if (opts?.seed !== undefined) params.set("seed", String(opts.seed));
  return postForm<Generate3DResponse>(
    `${base}${BASE_3D}/generate-image-pipeline?${params.toString()}`,
    form,
    { timeout: 1800000 },
  );
}

/**
 * Generate a 3D character from parameters via Blender.
 * Long-running (up to 10 minutes).
 */
export async function generate3DCharacter(
  opts: CharacterBuildRequest,
): Promise<CharacterBuildResponse> {
  const base = getApiBase();
  return postJson<CharacterBuildResponse>(`${base}${BASE_3D}/generate-character`, opts, {
    timeout: 600000,
  });
}

export type * from "./types";
