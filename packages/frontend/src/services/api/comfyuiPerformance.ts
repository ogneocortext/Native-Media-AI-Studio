/**
 * Frontend client for /api/integrations/comfyui/run-times — ComfyUI run
 * performance tracking and historical comparison.
 */

import { getJson, postJson } from "./typed-fetch";
import type {
  ComfyUIRunHistoryResponse,
  ComfyUIPerformanceStats,
} from "@shared/types";

const BASE = "/api/integrations/comfyui";

/**
 * Record a ComfyUI generation run's performance metrics.
 * Called by the frontend after a generation completes.
 */
export async function recordComfyuiRunTime({
  promptId,
  workflowType = "image",
  modelName = "",
  modelVariant = "",
  seed = 0,
  steps = 0,
  cfg = 0.0,
  width = 0,
  height = 0,
  numFrames = 0,
  fps = 0,
  durationSeconds = 0.0,
  comfyuiExecutionTime = 0.0,
  status = "completed",
  errorMessage = "",
}: {
  promptId: string;
  workflowType?: string;
  modelName?: string;
  modelVariant?: string;
  seed?: number;
  steps?: number;
  cfg?: number;
  width?: number;
  height?: number;
  numFrames?: number;
  fps?: number;
  durationSeconds: number;
  comfyuiExecutionTime?: number;
  status?: string;
  errorMessage?: string;
}): Promise<{ run_id: string; status: string }> {
  return postJson<{ run_id: string; status: string }>(
    `${BASE}/run-times`,
    {
      prompt_id: promptId,
      workflow_type: workflowType,
      model_name: modelName,
      model_variant: modelVariant,
      seed,
      steps,
      cfg,
      width,
      height,
      num_frames: numFrames,
      fps,
      duration_seconds: durationSeconds,
      comfyui_execution_time: comfyuiExecutionTime,
      status,
      error_message: errorMessage,
    },
    { timeout: 10000 },
  );
}

/**
 * Query historical ComfyUI run records with optional filters.
 */
export async function fetchComfyuiRunTimes({
  limit = 50,
  offset = 0,
  workflowType,
  modelName,
  startDate,
  endDate,
  status,
}: {
  limit?: number;
  offset?: number;
  workflowType?: string;
  modelName?: string;
  startDate?: string;
  endDate?: string;
  status?: string;
} = {}): Promise<ComfyUIRunHistoryResponse> {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  if (workflowType) params.set("workflow_type", workflowType);
  if (modelName) params.set("model_name", modelName);
  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);
  if (status) params.set("status", status);

  return getJson<ComfyUIRunHistoryResponse>(
    `${BASE}/run-times?${params.toString()}`,
    { timeout: 15000 },
  );
}

/**
 * Compute aggregate performance statistics for ComfyUI runs.
 */
export async function fetchComfyuiPerformanceStats({
  days = 30,
  workflowType,
  modelName,
}: {
  days?: number;
  workflowType?: string;
  modelName?: string;
} = {}): Promise<ComfyUIPerformanceStats> {
  const params = new URLSearchParams();
  params.set("days", String(days));
  if (workflowType) params.set("workflow_type", workflowType);
  if (modelName) params.set("model_name", modelName);

  return getJson<ComfyUIPerformanceStats>(
    `${BASE}/run-times/stats?${params.toString()}`,
    { timeout: 15000 },
  );
}
