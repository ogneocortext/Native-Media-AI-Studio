/**
 * Frontend client for /api/integrations/config/vram-settings — VRAM thresholds
 * and headroom configuration. Changes take effect immediately without restart.
 */

import { getJson, postJson } from "./typed-fetch";

export interface VramSettings {
  VRAM_WARNING: number;
  VRAM_CRITICAL: number;
  VRAM_AVAILABLE: number;
  MIN_VRAM_FOR_3D: number;
  MIN_VRAM_FOR_MUSIC: number;
  MIN_VRAM_FOR_AUDIO: number;
  MIN_VRAM_FOR_LIPSYNC: number;
  MIN_VRAM_FOR_VOICE: number;
  MIN_SYSTEM_RAM_FOR_OFFLOAD: number;
  MAX_SYSTEM_RAM_PERCENT: number;
  VRAM_WAIT_TIMEOUT: number;
  VRAM_POLL_INTERVAL: number;
  KV_CACHE_HEADROOM_MB: number;
  COMFYUI_ADDON_HEADROOM_MB: number;
  KV_CACHE_DEFAULT_QUANT: string;
}

export interface VramSettingsUpdate {
  VRAM_WARNING?: number;
  VRAM_CRITICAL?: number;
  VRAM_AVAILABLE?: number;
  MIN_VRAM_FOR_3D?: number;
  MIN_VRAM_FOR_MUSIC?: number;
  MIN_VRAM_FOR_AUDIO?: number;
  MIN_VRAM_FOR_LIPSYNC?: number;
  MIN_VRAM_FOR_VOICE?: number;
  MIN_SYSTEM_RAM_FOR_OFFLOAD?: number;
  MAX_SYSTEM_RAM_PERCENT?: number;
  VRAM_WAIT_TIMEOUT?: number;
  VRAM_POLL_INTERVAL?: number;
  KV_CACHE_HEADROOM_MB?: number;
  COMFYUI_ADDON_HEADROOM_MB?: number;
  KV_CACHE_DEFAULT_QUANT?: string;
}

export interface VramSettingsResponse {
  vram_settings: VramSettings;
}

export interface VramSettingsUpdateResponse {
  updated: Partial<VramSettings>;
  vram_settings: VramSettings;
}

/**
 * Get current VRAM configuration values.
 */
export async function getVramSettings(): Promise<VramSettingsResponse> {
  const base = "/api/integrations/config";
  return getJson<VramSettingsResponse>(`${base}/vram-settings`, { timeout: 10000 });
}

/**
 * Update VRAM configuration values at runtime (partial update supported).
 */
export async function updateVramSettings(
  settings: VramSettingsUpdate,
): Promise<VramSettingsUpdateResponse> {
  const base = "/api/integrations/config";
  return postJson<VramSettingsUpdateResponse>(
    `${base}/vram-settings`,
    settings,
    { timeout: 10000 },
  );
}
