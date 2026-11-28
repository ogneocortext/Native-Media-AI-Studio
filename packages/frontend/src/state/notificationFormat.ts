/**
 * Shared formatting/routing helpers for the notification center.
 *
 * The backend emits a small set of real SSE event types (`job_update`,
 * `job_progress`, `queue_update`, `system.health_changed`,
 * `system.resource_warning`, `adapter_status_changed`, `notification`,
 * `health_update`), and `job_update` arrives in TWO payload shapes:
 *
 *   - flat JobEventData: { job_id, job_type, status, progress, message, ... }
 *     (event_bus.emit_job_update / emit_job_completed / emit_job_failed)
 *   - wrapped job row: { job: { id, job_type, status, ... } }
 *     (event_bus.send_job_update, fired on every queue_manager.update_job)
 *
 * Everything in this module copes with both shapes so the panel, the page,
 * and the toast layer never have to re-derive "what happened".
 */

import type { NotificationItem, NotificationPreferences } from "../services/api/notifications";

export type NotificationTone = "success" | "error" | "warning" | "info";

export interface DescribedNotification {
  title: string;
  detail?: string;
  tone: NotificationTone;
}

export interface NormalizedJobEvent {
  jobId: string | null;
  jobType: string | null;
  status: string | null;
  progress: number | null;
  message: string | null;
  error: string | null;
  outputPath: string | null;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function asString(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

/** "video_generation" -> "Video generation" */
export function humanizeJobType(jobType: string | null): string {
  if (!jobType) return "Job";
  const words = jobType.replace(/[_-]+/g, " ").trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Basename of an output path, for toast/panel detail lines. */
function baseName(path: string | null): string | null {
  if (!path) return null;
  const parts = path.split(/[\\/]/);
  return parts[parts.length - 1] || null;
}

/**
 * Normalize a job event payload into one shape regardless of which producer
 * emitted it. Returns null for non-job events.
 */
export function normalizeJobEvent(
  type: string | null,
  data: Record<string, unknown> | null,
): NormalizedJobEvent | null {
  if (type !== "job_update" && type !== "job_progress") return null;
  if (!data) return null;

  const nested = asRecord(data.job);
  const src = nested ?? data;

  const jobId = asString(src.job_id) ?? asString(src.id) ?? asString(nested?.id) ?? null;
  const jobType = asString(src.job_type) ?? asString(nested?.job_type) ?? null;
  const status = asString(src.status) ?? asString(src.stage) ?? null;
  const progress =
    typeof src.progress === "number"
      ? src.progress
      : typeof data.progress === "number"
        ? data.progress
        : null;
  const message = asString(src.message) ?? asString(data.message);
  const error = asString(src.error) ?? asString(data.error);
  const outputPath =
    asString(src.output_path) ?? asString(src.outputPath) ?? asString(data.output_path);

  return { jobId, jobType, status, progress, message, error, outputPath };
}

/**
 * Produce the human-readable title/detail/tone for any notification item.
 * Used by the bell panel, the notifications page, and toast surfacing so all
 * three tell the same story.
 */
export function describeNotification(item: {
  type: string | null;
  data: Record<string, unknown> | null;
}): DescribedNotification {
  const { type, data } = item;
  if (!type) return { title: "Notification", tone: "info" };

  const job = normalizeJobEvent(type, data);
  if (job) {
    const label = humanizeJobType(job.jobType);
    switch (job.status ?? "") {
      case "completed":
        return {
          title: `${label} completed`,
          detail: baseName(job.outputPath) ?? job.message ?? undefined,
          tone: "success",
        };
      case "failed":
      case "dead":
        return {
          title: `${label} failed`,
          detail: job.error ?? job.message ?? undefined,
          tone: "error",
        };
      case "cancelled":
        return { title: `${label} cancelled`, detail: job.message ?? undefined, tone: "warning" };
      case "retrying":
        return {
          title: `${label} retrying`,
          detail: job.message ?? undefined,
          tone: "warning",
        };
      case "running":
        return { title: `${label} running`, detail: job.message ?? undefined, tone: "info" };
      default:
        // queued / progress ticks / unknown — show the stage message.
        return {
          title: job.message ?? `${label} update`,
          detail: job.progress != null ? `${Math.round(job.progress * 100)}%` : undefined,
          tone: "info",
        };
    }
  }

  switch (type) {
    case "system.health_changed":
    case "health_update": {
      const status = asString(data?.status) ?? asString(data?.overall) ?? "changed";
      const tone: NotificationTone =
        status === "unhealthy" ? "error" : status === "degraded" ? "warning" : "info";
      return { title: `System health: ${status}`, tone };
    }
    case "system.resource_warning": {
      const level = asString(data?.level) ?? "warning";
      const resource = asString(data?.resource_type) ?? "resource";
      const message = asString(data?.message);
      return {
        title: message ?? `${resource} ${level}`,
        detail: data?.unit ? `${resource}: ${level}` : undefined,
        tone: level === "critical" ? "error" : "warning",
      };
    }
    case "adapter_status_changed": {
      const name = asString(data?.name) ?? "Adapter";
      const status = asString(data?.status) ?? "changed";
      const tone: NotificationTone =
        status === "error" || status === "disconnected" ? "warning" : "info";
      return {
        title: `${name} ${status}`,
        detail: asString(data?.error) ?? undefined,
        tone,
      };
    }
    case "queue_update": {
      const running = typeof data?.running === "number" ? data.running : null;
      const queued = typeof data?.queued === "number" ? data.queued : null;
      return {
        title: "Queue update",
        detail:
          running != null || queued != null
            ? `${running ?? 0} running · ${queued ?? 0} queued`
            : undefined,
        tone: "info",
      };
    }
    case "notification": {
      const level = asString(data?.level) ?? "info";
      const tone: NotificationTone =
        level === "error"
          ? "error"
          : level === "warning"
            ? "warning"
            : level === "success"
              ? "success"
              : "info";
      return {
        title: asString(data?.title) ?? asString(data?.message) ?? "Notification",
        detail: asString(data?.title) ? (asString(data?.message) ?? undefined) : undefined,
        tone,
      };
    }
    default:
      return {
        title: type.replace(/[._]/g, " ").replace(/^./, (c) => c.toUpperCase()),
        tone: "info",
      };
  }
}

/**
 * Collapse key: events sharing a key replace each other in the list instead
 * of stacking. Job lifecycle + progress collapse per job; health per status;
 * adapters per name; queue stats into one row.
 */
export function notificationGroupKey(
  type: string | null,
  data: Record<string, unknown> | null,
): string {
  if (!type) return "unknown";
  const job = normalizeJobEvent(type, data);
  if (job?.jobId) return `job:${job.jobId}`;
  switch (type) {
    case "system.health_changed":
    case "health_update":
      return `health:${asString(data?.status) ?? asString(data?.overall) ?? "unknown"}`;
    case "adapter_status_changed":
      return `adapter:${asString(data?.name) ?? "unknown"}`;
    case "system.resource_warning":
      return `resource:${asString(data?.resource_type) ?? "unknown"}:${asString(data?.level) ?? "warning"}`;
    case "queue_update":
      return "queue";
    case "notification":
      return `notification:${asString(data?.title) ?? asString(data?.message) ?? ""}`;
    default:
      return type;
  }
}

/** Map an event onto the user's preference buckets. */
export function matchesNotificationPreferences(
  type: string | null,
  data: Record<string, unknown> | null,
  prefs: NotificationPreferences,
): boolean {
  if (!type) return true;
  if (type === "job_update" || type === "job_progress") {
    const job = normalizeJobEvent(type, data);
    const status = job?.status ?? null;
    if (status === "failed" || status === "dead") return prefs.failed;
    if (status === "completed") return prefs.completed;
    if (status === "cancelled") return prefs.cancelled;
    // queued / running / retrying / progress ticks
    return prefs.progress;
  }
  if (type.startsWith("system.") || type === "health_update" || type === "queue_update") {
    return prefs.system;
  }
  if (type === "adapter_status_changed") return prefs.system;
  // Explicit app notifications are deliberate — never silently dropped.
  return true;
}

function parseHHMM(value: string): number | null {
  const m = /^(\d{1,2}):(\d{2})/.exec(value);
  if (!m) return null;
  return Number(m[1]) * 60 + Number(m[2]);
}

/** True when `now` falls inside the configured quiet-hours window (handles overnight wrap). */
export function isQuietHours(prefs: NotificationPreferences, now: Date = new Date()): boolean {
  const q = prefs.quietHours;
  if (!q.enabled) return false;
  const start = parseHHMM(q.start);
  const end = parseHHMM(q.end);
  if (start == null || end == null) return false;
  const minutes = now.getHours() * 60 + now.getMinutes();
  if (start === end) return true;
  return start < end ? minutes >= start && minutes < end : minutes >= start || minutes < end;
}

export interface ToastDirective {
  toastType: "success" | "info" | "warning" | "error";
  message: string;
  detail?: string;
  /** 0 = stay until dismissed (urgent/persistent events). */
  duration?: number;
}

/**
 * Decide whether an event deserves an interruptive toast, and how to phrase
 * it. Job lifecycle toasts are owned by jobStore (it already surfaces
 * high/urgent job events) — this covers everything else: adapter drops,
 * resource warnings, health transitions, and explicit `notification` events.
 * Quiet hours suppress everything below error/urgent severity.
 */
export function toastForEvent(
  item: Pick<NotificationItem, "type" | "data" | "priority">,
  prefs: NotificationPreferences,
  now: Date = new Date(),
): ToastDirective | null {
  const { type, data, priority } = item;
  if (!type) return null;
  // jobStore owns job toasts; queue stats are ambient noise.
  if (type === "job_update" || type === "job_progress" || type === "queue_update") return null;

  let directive: ToastDirective | null = null;

  if (type === "notification") {
    const described = describeNotification(item);
    const persistent = data?.persistent === true || priority === "urgent";
    directive = {
      toastType: described.tone === "info" ? "info" : described.tone,
      message: described.title,
      detail: described.detail,
      duration: persistent ? 0 : undefined,
    };
  } else if (type === "adapter_status_changed") {
    const status = asString(data?.status) ?? "";
    if (status === "disconnected" || status === "error") {
      directive = {
        toastType: "warning",
        message: describeNotification(item).title,
        detail: asString(data?.error) ?? undefined,
      };
    }
  } else if (type === "system.resource_warning") {
    const level = asString(data?.level) ?? "warning";
    directive = {
      toastType: level === "critical" ? "error" : "warning",
      message: describeNotification(item).title,
      detail: describeNotification(item).detail,
    };
  } else if (type === "system.health_changed" || type === "health_update") {
    const status = asString(data?.status) ?? asString(data?.overall) ?? "";
    if (status === "degraded" || status === "unhealthy") {
      directive = {
        toastType: status === "unhealthy" ? "error" : "warning",
        message: `System health: ${status}`,
        detail: asString(data?.backend) ? `Backend ${asString(data?.backend)}` : undefined,
      };
    }
  }

  if (!directive) return null;
  // Quiet hours: only urgent-priority or error toasts break through.
  if (isQuietHours(prefs, now) && priority !== "urgent" && directive.toastType !== "error") {
    return null;
  }
  return directive;
}
