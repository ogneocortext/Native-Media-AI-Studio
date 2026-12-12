import { X, Settings } from "lucide-react";
import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { useNotificationStore } from "../../state/notificationStore";
import { NotificationItem } from "./NotificationItem";

export function NotificationPanel({ onClose }: { onClose: () => void }) {
  const items = useNotificationStore((s) => s.items);
  const markAllRead = useNotificationStore((s) => s.markAllRead);
  const markRead = useNotificationStore((s) => s.markRead);
  const navigate = useNavigate();
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (panelRef.current && panelRef.current.contains(target)) return;
      // The bell lives outside the panel but inside the same wrap
      // (T-PLT-145): treating its mousedown as an outside click closed
      // the panel, and the bell's own click handler then toggled it back
      // open from the stale state — the panel could never be closed by
      // clicking the bell. The bell's toggle owns wrap clicks.
      if ((target as HTMLElement).closest?.(".notification-bell-wrap")) return;
      onClose();
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [onClose]);

  const handleNavigate = (item: (typeof items)[number]) => {
    markRead(item.id);
    onClose();
    // Explicit app notifications may carry an action target.
    const actionUrl = item.data?.action as { url?: unknown } | undefined;
    if (typeof actionUrl?.url === "string" && actionUrl.url.startsWith("/")) {
      void navigate(actionUrl.url);
      return;
    }
    switch (item.type) {
      case "job_update":
      case "job_progress":
      case "queue_update":
        void navigate("/system/queue");
        break;
      case "system.health_changed":
      case "health_update":
      case "system.resource_warning":
        void navigate("/system/health");
        break;
      case "adapter_status_changed":
        void navigate("/system/admin");
        break;
      case null:
      default:
        break;
    }
  };

  return (
    <div className="notification-panel" role="dialog" aria-label="Notifications" ref={panelRef}>
      <div className="notification-panel-header">
        <strong>Notifications</strong>
        <div className="notification-panel-actions">
          <button
            className="notification-panel-settings"
            aria-label="Notification preferences"
            title="Notification preferences"
            onClick={() => {
              onClose();
              void navigate("/settings");
            }}
          >
            <Settings size={14} />
          </button>
          <button
            className="notification-panel-close"
            aria-label="Close notifications"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        </div>
      </div>
      <div className="notification-panel-toolbar">
        <button
          className="notification-panel-mark-all"
          onClick={markAllRead}
          disabled={items.length === 0}
        >
          Mark all read
        </button>
        <span className="notification-panel-count">{items.length} items</span>
      </div>
      <div className="notification-panel-list">
        {items.length === 0 && <div className="notification-panel-empty">No notifications yet</div>}
        {items.map((item) => (
          <NotificationItem key={item.id} item={item} onRead={() => handleNavigate(item)} />
        ))}
      </div>
    </div>
  );
}
