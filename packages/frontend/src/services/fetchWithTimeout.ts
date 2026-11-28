/**
 * Fetch with timeout utility.
 * Prevents indefinite hangs when the backend is slow or unresponsive.
 */

import { recordApiTiming } from "../utils/metrics";

export interface FetchWithTimeoutOptions extends RequestInit {
  timeout?: number;
}

/**
 * The metrics key for a backend API call: the path without the /api
 * prefix, at most three segments deep, dots replaced so the key
 * survives the display card's dot-splitting. Returns null for
 * non-API URLs, which are not API performance.
 */
export function apiMetricEndpoint(url: string): string | null {
  try {
    const parsed = new URL(url, window.location.origin);
    if (!parsed.pathname.startsWith("/api/")) return null;
    const parts = parsed.pathname.slice("/api/".length).split("/").filter(Boolean);
    if (parts.length === 0) return null;
    return parts.slice(0, 3).join("/").replace(/\./g, "_");
  } catch {
    return null;
  }
}

export async function fetchWithTimeout(
  url: string,
  options: FetchWithTimeoutOptions = {},
): Promise<Response> {
  const { timeout = 8000, signal, ...fetchOptions } = options;

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeout);

  // Merge external abort signal with our timeout controller
  if (signal) {
    if (signal.aborted) {
      clearTimeout(timeoutId);
      throw new Error("Request aborted");
    }
    signal.addEventListener("abort", () => controller.abort(), { once: true });
  }

  const endpoint = apiMetricEndpoint(url);
  const startedAt = performance.now();
  try {
    const response = await fetch(url, {
      ...fetchOptions,
      signal: controller.signal,
    });
    if (endpoint) recordApiTiming(endpoint, performance.now() - startedAt, response.ok);
    return response;
  } catch (error) {
    if (endpoint) recordApiTiming(endpoint, performance.now() - startedAt, false);
    if (error instanceof Error && error.name === "AbortError") {
      throw new Error(`Request timed out after ${timeout}ms: ${url}`, { cause: error });
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }
}
