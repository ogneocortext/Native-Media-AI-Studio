import { Clock, AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import type { NotificationItem } from "../../state/notificationStore";
import { describeNotification, type NotificationTone } from "../../state/notificationFormat";

const ICONS: Record<NotificationTone, typeof Info> = {
  error: XCircle,
  success: CheckCircle2,
  warning: AlertTriangle,
  info: Info,
};

function priorityClass(priority: NotificationItem["priority"]) {
  return `notification-item--${priority}`;
}

function formatTime(iso: string | null) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function NotificationItem({
  item,
  onRead,
}: {
  item: NotificationItem;
  onRead?: () => void;
}) {
  const described = describeNotification({ type: item.type, data: item.data });
  const Icon = ICONS[described.tone];

  return (
    <div
      className={`notification-item ${priorityClass(item.priority)}`}
      onClick={onRead}
      role="button"
      tabIndex={0}
    >
      <span className="notification-item-icon">
        <Icon size={16} />
      </span>
      <span className="notification-item-body">
        <span className="notification-item-message">{described.title}</span>
        {described.detail && <span className="notification-item-detail">{described.detail}</span>}
        <span className="notification-item-meta">
          <Clock size={10} />
          {formatTime(item.timestamp)}
        </span>
      </span>
    </div>
  );
}
