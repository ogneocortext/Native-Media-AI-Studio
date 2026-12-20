/**
 * Frontend client for /api/integrations — ComfyUI, Atomic Chat, VRAM, models, upscale.
 */

import { getJson, postJson } from "./typed-fetch";
import type {
  ComfyUIStatus,
  ComfyUIStartResponse,
  ComfyUIStopResponse,
  ComfyUIUpdateResponse,
  PocketTTSStatus,
  PocketTTSStartResponse,
  PocketTTSStopResponse,
  ZonosTTSStatus,
  ZonosTTSStartResponse,
  ZonosTTSStopResponse,
  IntegrationStatus,
  AtomicChatStatus,
  VRAMStatus,
  UpscaleResponse,
} from "./types";

const BASE = "/api/integrations";
const SERVICES_BASE = "/api/services";

/**
 * Get ComfyUI status.
 */
export async function getComfyUIStatus(): Promise<ComfyUIStatus> {
  return getJson<ComfyUIStatus>(`${SERVICES_BASE}/comfyui/status`, { timeout: 30000 });
}

/**
 * Start ComfyUI server.
 * Long-running (up to 2 minutes).
 */
export async function startComfyUI(port = 8188): Promise<ComfyUIStartResponse> {
  return postJson<ComfyUIStartResponse>(`${SERVICES_BASE}/comfyui/start?port=${port}`, {}, { timeout: 120000 });
}

/**
 * Stop ComfyUI server.
 */
export async function stopComfyUI(): Promise<ComfyUIStopResponse> {
  return postJson<ComfyUIStopResponse>(`${SERVICES_BASE}/comfyui/stop`, {}, { timeout: 30000 });
}

/**
 * Restart ComfyUI server.
 * Long-running (up to 2 minutes).
 */
export async function restartComfyUI(port = 8188): Promise<unknown> {
  return postJson<unknown>(`${SERVICES_BASE}/comfyui/restart?port=${port}`, {}, { timeout: 120000 });
}

/**
 * Update ComfyUI (git pull + dependencies).
 * Long-running.
 */
export async function updateComfyUI(): Promise<ComfyUIUpdateResponse> {
  return postJson<ComfyUIUpdateResponse>(`${SERVICES_BASE}/comfyui/update`, {}, { timeout: 30000 });
}

/**
 * Interrupt/cancel the currently running ComfyUI prompt.
 * Returns whether the interrupt was accepted.
 */
export async function interruptComfyUI(): Promise<{ interrupted: boolean }> {
  return postJson<{ interrupted: boolean }>(
    `${SERVICES_BASE}/comfyui/interrupt`,
    {},
    { timeout: 15000 },
  );
}

/**
 * Cancel a specific ComfyUI prompt by prompt_id.
 * Tries queue delete first (queued prompts), then interrupt (running prompts).
 * Returns whether the cancel was accepted and the method used.
 */
export async function cancelComfyUI(promptId: string): Promise<{
  cancelled: boolean;
  prompt_id: string;
  method: string;
}> {
  return postJson<{
    cancelled: boolean;
    prompt_id: string;
    method: string;
  }>(`${SERVICES_BASE}/comfyui/cancel/${promptId}`, {}, { timeout: 15000 });
}

/**
 * Get Pocket TTS status.
 */
export async function getPocketTTSStatus(): Promise<PocketTTSStatus> {
  return getJson<PocketTTSStatus>(`${SERVICES_BASE}/pocket/status`, { timeout: 10000 });
}

/**
 * Start Pocket TTS server.
 * Long-running (up to 30 seconds while waiting for Pocket to become reachable).
 */
export async function startPocketTTS(): Promise<PocketTTSStartResponse> {
  return postJson<PocketTTSStartResponse>(`${SERVICES_BASE}/pocket/start`, {}, { timeout: 60000 });
}

/**
 * Stop Pocket TTS server.
 */
export async function stopPocketTTS(): Promise<PocketTTSStopResponse> {
  return postJson<PocketTTSStopResponse>(`${SERVICES_BASE}/pocket/stop`, {}, { timeout: 60000 });
}

/**
 * Get ZONOS3 TTS status.
 */
export async function getZonosTTSStatus(): Promise<ZonosTTSStatus> {
  return getJson<ZonosTTSStatus>(`${SERVICES_BASE}/zonos/status`, { timeout: 10000 });
}

/**
 * Start ZONOS3 TTS sidecar.
 * Long-running: manage-servers waits on port readiness, and the sidecar's
 * engine keeps loading weights after /health first answers.
 */
export async function startZonosTTS(): Promise<ZonosTTSStartResponse> {
  return postJson<ZonosTTSStartResponse>(`${SERVICES_BASE}/zonos/start`, {}, { timeout: 180000 });
}

/**
 * Stop ZONOS3 TTS sidecar.
 */
export async function stopZonosTTS(): Promise<ZonosTTSStopResponse> {
  return postJson<ZonosTTSStopResponse>(`${SERVICES_BASE}/zonos/stop`, {}, { timeout: 120000 });
}

/**
 * Get integration status by service name.
 */
export async function getIntegrationStatus(serviceName: string): Promise<IntegrationStatus> {
  return getJson<IntegrationStatus>(`${BASE}/${serviceName}`, { timeout: 30000 });
}

/**
 * Get Atomic Chat status.
 */
export async function getAtomicChatStatus(): Promise<AtomicChatStatus> {
  return getJson<AtomicChatStatus>(`${BASE}/atomic-chat/status`, { timeout: 30000 });
}

/**
 * Get VRAM status.
 */
export async function getVRAMStatus(): Promise<VRAMStatus> {
  return getJson<VRAMStatus>(`${BASE}/vram/status`, { timeout: 30000 });
}

/**
 * Get models status.
 */
export async function getModelsStatus(): Promise<Record<string, unknown>> {
  return getJson<Record<string, unknown>>(`${BASE}/models/status`, { timeout: 30000 });
}

/**
 * Get music video styles.
 */
export async function getMusicVideoStyles(): Promise<Record<string, unknown>> {
  return getJson<Record<string, unknown>>(`${BASE}/music-video/styles`, { timeout: 30000 });
}

/**
 * Get workflow templates.
 */
export async function getWorkflowTemplates(): Promise<Record<string, unknown>> {
  return getJson<Record<string, unknown>>(`${BASE}/music-video/templates`, { timeout: 30000 });
}

/**
 * Upscale an image.
 * Long-running (up to 10 minutes).
 */
export async function upscaleImage(params: {
  image: string;
  model?: string;
  scale?: 2 | 4;
  prefer_comfyui?: boolean;
}): Promise<UpscaleResponse> {
  return postJson<UpscaleResponse>(`${BASE}/upscale`, params, { timeout: 600000 });
}

export type * from "./types";
