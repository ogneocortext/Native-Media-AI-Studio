/**
 * Frontend client for /api/logs — log access and analytics.
 */

import { getJson, postJson } from "./typed-fetch";
import type {
  LogInfo,
  LogContent,
  LogAnalyticsSummary,
  LogAnalyticsTrendPoint,
  LogAnalyticsPatterns,
  LogAnalyticsErrors,
  LogAnalyticsEvent,
  LogTrafficEntry,
  PresenceRoster,
  PresenceJournalEntry,
} from "./types";

const BASE = "/api/logs";

/**
 * Get log directory info and file listing.
 */
export async function getLogInfo(): Promise<LogInfo> {
  return getJson<LogInfo>(BASE, { timeout: 30000 });
}

/**
 * Get log content (last N lines).
 */
export async function getLogContent(logName: string, lines = 100): Promise<LogContent> {
  return getJson<LogContent>(`${BASE}/${logName}?lines=${lines}`, { timeout: 30000 });
}

/**
 * Clear all log files.
 */
export async function clearLogs(): Promise<unknown> {
  return postJson<unknown>(`${BASE}/clear`, {}, { timeout: 30000 });
}

/**
 * Get live request traffic (every HTTP request, incremental via `since`).
 * Powers the Admin "Live Traffic" panel.
 */
export async function getLogTraffic(
  since = 0,
  limit = 200,
): Promise<{ entries: LogTrafficEntry[]; latest_seq: number }> {
  return getJson<{ entries: LogTrafficEntry[]; latest_seq: number }>(
    `${BASE}/traffic?since=${since}&limit=${limit}`,
    { timeout: 15000 },
  );
}

/**
 * Get the presence roster (one entry per configured person, config order).
 * Powers the app-shell avatar chips.
 */
export async function getLogPresence(): Promise<PresenceRoster> {
  return getJson<PresenceRoster>(`${BASE}/presence`, { timeout: 15000 });
}

/**
 * Get the visits journal (newest entries first) for traffic-source people.
 */
export async function getPresenceJournal(
  limit = 5,
): Promise<{ entries: PresenceJournalEntry[] }> {
  return getJson<{ entries: PresenceJournalEntry[] }>(
    `${BASE}/presence/journal?limit=${limit}`,
    { timeout: 15000 },
  );
}

/**
 * Get log analytics summary (levels, top loggers, messages, sources).
 */
export async function getLogAnalyticsSummary(): Promise<LogAnalyticsSummary> {
  return getJson<LogAnalyticsSummary>(`${BASE}/analytics/summary`, { timeout: 30000 });
}

/**
 * Get log analytics errors (top error patterns).
 */
export async function getLogAnalyticsErrors(limit = 20, windowDays = 7): Promise<LogAnalyticsErrors> {
  return getJson<LogAnalyticsErrors>(
    `${BASE}/analytics/errors?limit=${limit}&window_days=${windowDays}`,
    { timeout: 30000 },
  );
}

/**
 * Get log analytics events (filtered by level/source).
 */
export async function getLogAnalyticsEvents(params: {
  level?: string;
  source?: string;
  limit?: number;
} = {}): Promise<{ count: number; events: LogAnalyticsEvent[] }> {
  const qs = new URLSearchParams();
  if (params.level) qs.set("level", params.level);
  if (params.source) qs.set("source", params.source);
  qs.set("limit", String(params.limit ?? 200));
  return getJson<{ count: number; events: LogAnalyticsEvent[] }>(
    `${BASE}/analytics/events?${qs.toString()}`,
    { timeout: 30000 },
  );
}

/**
 * Get log analytics trends (time-series data).
 */
export async function getLogAnalyticsTrends(
  sinceMs?: number,
  limit = 5000,
): Promise<{ count: number; points: LogAnalyticsTrendPoint[] }> {
  const params = new URLSearchParams();
  if (sinceMs !== undefined) params.set("since_ms", String(sinceMs));
  params.set("limit", String(limit));
  return getJson<{ count: number; points: LogAnalyticsTrendPoint[] }>(
    `${BASE}/analytics/trends?${params.toString()}`,
    { timeout: 30000 },
  );
}

/**
 * Get log analytics patterns (levels, loggers, messages).
 */
export async function getLogAnalyticsPatterns(limit = 20): Promise<LogAnalyticsPatterns> {
  return getJson<LogAnalyticsPatterns>(`${BASE}/analytics/patterns?limit=${limit}`, { timeout: 30000 });
}

/**
 * Ingest logs for analytics (parse and store in SQLite).
 */
export async function ingestLogsForAnalytics(params: {
  source?: string;
  log_name?: string;
  limit?: number;
}): Promise<{ inserted: number; source: string; path: string }> {
  // The backend reads these as query params — a JSON body is ignored and the
  // endpoint would silently ingest the default app.log every time.
  const qs = new URLSearchParams();
  qs.set("source", params.source ?? "app");
  qs.set("log_name", params.log_name ?? "app");
  qs.set("limit", String(params.limit ?? 20000));
  return postJson<{ inserted: number; source: string; path: string }>(
    `${BASE}/analytics/ingest?${qs.toString()}`,
    {},
    { timeout: 120000 },
  );
}

/**
 * Cleanup old log analytics data.
 *
 * When `level` is provided (e.g. "ERROR" or "CRITICAL"), ALL events at
 * that level are deleted regardless of age and `keepDays` is ignored,
 * allowing targeted cleanup of error rows without touching the rest of
 * the store.
 */
export async function cleanupLogAnalytics(
  keepDays = 30,
  level?: string,
): Promise<{ deleted: number; keep_days: number; level?: string }> {
  const url = new URL(`${BASE}/analytics/cleanup?keep_days=${keepDays}`);
  if (level) url.searchParams.set("level", level);
  return postJson<{ deleted: number; keep_days: number; level?: string }>(
    url.toString(),
    {},
    { timeout: 30000 },
  );
}

export type * from "./types";
