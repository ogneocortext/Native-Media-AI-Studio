import { useEffect } from "react";
import { BellOff, CheckCheck, Clock, Trash2 } from "lucide-react";
import { useNotificationStore } from "../../state/notificationStore";
import type { NotificationItem } from "../../state/notificationStore";
import { describeNotification, normalizeJobEvent } from "../../state/notificationFormat";

/** Nicely-named details worth surfacing besides the title. Job events are
 * normalized first so both payload shapes ({job:{...}} and flat) render the
 * same fields. */
const DETAIL_KEYS = [
  "job_id",
  "job_type",
  "status",
  "progress",
  "level",
  "response_time_ms",
  "output_path",
  "error",
];

function asString(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function summaryDetails(item: NotificationItem): string[] {
  const data = item.data;
  if (!data) return [];
  const out: string[] = [];

  const job = normalizeJobEvent(item.type, data);
  if (job) {
    if (job.jobType) out.push(`type: ${job.jobType}`);
    if (job.status) out.push(`status: ${job.status}`);
    if (job.progress != null) out.push(`progress: ${Math.round(job.progress * 100)}%`);
    if (job.outputPath) out.push(`output: ${job.outputPath}`);
    if (job.error) out.push(`error: ${job.error}`);
    return out;
  }

  // Health events: the title already states the overall status, so repeating
  // "status: healthy" is noise. Surface the actionable part instead — any
  // adapter that is not online/healthy (e.g. "comfyui: offline").
  if (item.type === "system.health_changed" || item.type === "health_update") {
    const adapters = data.adapters;
    if (adapters && typeof adapters === "object" && !Array.isArray(adapters)) {
      for (const [name, value] of Object.entries(adapters as Record<string, unknown>)) {
        const status =
          value && typeof value === "object"
            ? asString((value as Record<string, unknown>).status)
            : asString(value);
        if (status && status !== "online" && status !== "healthy") {
          out.push(`${name}: ${status}`);
        }
      }
    }
    return out;
  }

  for (const key of DETAIL_KEYS) {
    const value = data[key];
    if (value === undefined || value === null || value === "") continue;
    const rendered =
      typeof value === "object"
        ? JSON.stringify(value)
        : typeof value === "string" ||
            typeof value === "number" ||
            typeof value === "boolean" ||
            typeof value === "bigint"
          ? String(value)
          : "";
    out.push(`${key}: ${rendered}`);
  }
  return out;
}

function priorityClass(item: NotificationItem): NotificationItem["priority"] {
  // Emit the real priority so the CSS variant applies. layout.css defines
  // --urgent/--high/--medium/--low; the old "normal" mapped to no class.
  return item.priority;
}

/** Compact "time since" for the list; falls back to an absolute date for
 * anything older than a week or unparseable. */
function formatRelative(iso: string): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return iso;
  const seconds = Math.round((Date.now() - then) / 1000);
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(iso).toLocaleDateString();
}

export function NotificationsPage() {
  const items = useNotificationStore((s) => s.items);
  const unreadCount = useNotificationStore((s) => s.unreadCount);
  const markAllRead = useNotificationStore((s) => s.markAllRead);
  const clearAll = useNotificationStore((s) => s.clearAll);
  const loadHistory = useNotificationStore((s) => s.loadHistory);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <div className="notifications-page">
      <div className="notifications-page-header">
        <div>
          <h1>Notifications</h1>
          <p className="text-muted text-sm">
            {items.length === 0
              ? "Job and system events appear here."
              : `${items.length} event${items.length === 1 ? "" : "s"}${unreadCount > 0 ? ` · ${unreadCount} unread` : ""}`}
          </p>
        </div>
        <div className="notifications-page-actions">
          <button
            className="btn btn-secondary"
            onClick={markAllRead}
            disabled={unreadCount === 0}
            title="Mark every notification as read"
          >
            <CheckCheck size={14} />
            Mark all read
          </button>
          <button
            className="btn btn-secondary"
            onClick={() => {
              if (window.confirm("Clear all notifications from this list? This cannot be undone.")) {
                clearAll();
              }
            }}
            disabled={items.length === 0}
            title="Remove all notifications from this list"
          >
            <Trash2 size={14} />
            Clear all
          </button>
        </div>
      </div>
      <div className="notifications-page-list">
        {items.length === 0 && (
          <div className="notifications-page-empty">
            <BellOff size={32} aria-hidden />
            <p>No notifications yet</p>
            <p className="text-muted text-sm">
              Job progress, adapter changes, and system alerts will show up here automatically.
            </p>
          </div>
        )}
        {items.map((item) => {
          const priority = priorityClass(item);
          const described = describeNotification({ type: item.type, data: item.data });
          const summary = summaryDetails(item);
          return (
            <div
              key={item.id}
              className={`notification-item notification-item--full notification-item--${priority}`}
            >
              <div className="notification-item-full-body">
                <div className="notification-item-full-head">
                  <span className="notification-item-type-chip">{item.type ?? "event"}</span>
                  {item.timestamp && (
                    <span
                      className="notification-item-meta"
                      title={new Date(item.timestamp).toLocaleString()}
                    >
                      <Clock size={11} aria-hidden /> {formatRelative(item.timestamp)}
                    </span>
                  )}
                </div>
                <div className="notification-item-message">{described.title}</div>
                {described.detail && (
                  <div className="notification-item-summary">{described.detail}</div>
                )}
                {summary.length > 0 && (
                  <div className="notification-item-summary">{summary.join(" · ")}</div>
                )}
                {item.data && (
                  <details className="notification-item-details">
                    <summary>Raw event data</summary>
                    <pre className="notification-item-data">
                      {JSON.stringify(item.data, null, 2)}
                    </pre>
                  </details>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
