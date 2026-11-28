/**
 * Frontend client for /api/integrations/config/settings — application settings.
 */

import { getJson, postJson } from "./typed-fetch";
import type { AppConfig } from "./types";

// Re-export AppConfig as AppSettings for backwards compatibility
export type AppSettings = AppConfig;

/**
 * Get current application settings.
 */
export async function getSettings(): Promise<AppSettings> {
  const base = "/api/integrations/config";
  return getJson<AppSettings>(`${base}/settings`, { timeout: 30000 });
}

/**
 * Update application settings (partial update supported).
 */
export async function updateSettings(settings: Partial<AppSettings>): Promise<AppSettings> {
  const base = "/api/integrations/config";
  return postJson<AppSettings>(`${base}/settings`, settings, { timeout: 30000 });
}

export interface TestConnectionResult {
  service: string;
  url: string;
  reachable: boolean;
  status_code: number | null;
}

/**
 * Probe a user-entered service URL directly (pre-save). Unlike
 * getIntegrationStatus — which reports the configured adapter — this tests
 * the URL typed into the field.
 */
export async function testServiceConnection(
  service: "comfyui" | "ollama" | "atomic_chat",
  url: string,
): Promise<TestConnectionResult> {
  const base = "/api/integrations/config";
  return postJson<TestConnectionResult>(
    `${base}/test-connection`,
    { service, url },
    { timeout: 15000 },
  );
}

export type * from "./types";
