import type React from "react";
import { AlertCircle } from "lucide-react";

interface StatusBadgeProps {
  status: string;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const getStatusStyle = (s: string) => {
    switch (s) {
      case "completed":
      case "healthy":
      case "connected":
      case "online":
      case "available":
        return { dot: "bg-[var(--color-success)]", text: "text-[var(--color-success)]", bg: "bg-[color-mix(in_oklch,var(--color-success)_12%,transparent)]" };
      case "running":
      case "retrying":
      case "degraded":
      case "warning":
      case "busy":
        return { dot: "bg-[var(--color-warning)]", text: "text-[var(--color-warning)]", bg: "bg-[color-mix(in_oklch,var(--color-warning)_12%,transparent)]" };
      case "failed":
      case "dead":
      case "offline":
      case "error":
      case "cancelled":
        return { dot: "bg-[var(--color-danger)]", text: "text-[var(--color-danger)]", bg: "bg-[color-mix(in_oklch,var(--color-danger)_12%,transparent)]" };
      case "pending":
      case "queued":
        return { dot: "bg-[var(--color-muted)]", text: "text-[var(--color-muted)]", bg: "bg-[color-mix(in_oklch,var(--color-muted)_12%,transparent)]" };
      case "processing":
        return { dot: "bg-[var(--color-primary)]", text: "text-[var(--color-primary)]", bg: "bg-[color-mix(in_oklch,var(--color-primary)_12%,transparent)]" };
      default:
        return { dot: "bg-[var(--color-muted)]", text: "text-[var(--color-muted)]", bg: "bg-[color-mix(in_oklch,var(--color-muted)_12%,transparent)]" };
    }
  };

  const style = getStatusStyle(status);

  return (
    <span
      className={`viz-badge inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${style.text} ${style.bg}`}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${style.dot}`} />
      {status.replace("_", " ")}
    </span>
  );
}

interface ProgressBarProps {
  progress: number;
  showPercentage?: boolean;
  size?: "sm" | "md" | "lg";
}

export function ProgressBar({ progress, showPercentage = false, size = "md" }: ProgressBarProps) {
  const heightClass = size === "sm" ? "h-1.5" : size === "lg" ? "h-3" : "h-2";
  return (
    <div className="flex items-center gap-3">
      <div className={`progress-bar ${heightClass} flex-1 bg-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] rounded-full overflow-hidden`}>
        <div className="progress-fill bg-[var(--color-primary)] rounded-full" style={{ width: `${Math.min(progress * 100, 100)}%` }} />
      </div>
      {showPercentage && (
        <span className="text-xs text-[var(--color-muted)] font-medium min-w-[36px] text-right">
          {Math.round(progress * 100)}%
        </span>
      )}
    </div>
  );
}

interface CardProps {
  title?: string;
  children: React.ReactNode;
  className?: string;
  headerActions?: React.ReactNode;
  icon?: React.ReactNode;
  style?: React.CSSProperties;
  glow?: boolean;
  onClick?: () => void;
}

export function Card({
  title,
  children,
  className = "",
  headerActions,
  icon,
  style,
  glow = false,
  onClick,
}: CardProps) {
  return (
    <div
      className={`viz-glass ${glow ? "viz-glow-accent" : ""} rounded-xl p-4 ${onClick ? "viz-interactive cursor-pointer" : ""} ${className}`}
      style={style}
      onClick={onClick}
    >
      {title && (
        <div className="flex items-center justify-between mb-5">
          <div className="flex items-center gap-3">
            {icon && <span className="text-[var(--color-primary)]">{icon}</span>}
            <h3 className="card-title text-lg font-bold text-[var(--color-foreground)]">{title}</h3>
          </div>
          {headerActions && <div className="flex items-center gap-2">{headerActions}</div>}
        </div>
      )}
      {children}
    </div>
  );
}

interface LoadingSpinnerProps {
  size?: "sm" | "md" | "lg";
}

export function LoadingSpinner({ size = "md" }: LoadingSpinnerProps) {
  const sizeClasses = { sm: "w-4 h-4", md: "w-8 h-8", lg: "w-12 h-12" };
  return (
    <div
      className={`${sizeClasses[size]} rounded-full border-2 border-[color-mix(in_oklch,var(--color-primary)_30%,_transparent)] border-t-[var(--color-primary)] animate-spin-slow`}
    />
  );
}

interface PageLoaderProps {
  label?: string;
}

export function PageLoader({ label = "Loading…" }: PageLoaderProps) {
  return (
    <div
      className="flex flex-col items-center justify-center gap-4 py-24 animate-fade-in"
      role="status"
      aria-label={label}
    >
      <LoadingSpinner size="lg" />
      <p className="text-sm text-muted">{label}</p>
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description?: string;
  icon?: React.ReactNode;
  action?: {
    label: string;
    onClick: () => void;
    icon?: React.ReactNode;
  };
  children?: React.ReactNode;
}

export function EmptyState({ title, description, icon, action, children }: EmptyStateProps) {
  return (
    <div className="text-center py-12 animate-fade-in">
      {icon && <div className="mx-auto mb-4 text-[var(--color-muted)]/30 animate-float">{icon}</div>}
      <p className="text-[var(--color-muted)] text-base font-medium">{title}</p>
      {description && <p className="text-[var(--color-muted)]/70 text-sm mt-2 max-w-md mx-auto">{description}</p>}
      {action && (
        <button onClick={action.onClick} className="viz-interactive viz-glass-accent btn-sm mt-6 text-[var(--color-text-inverse)]">
          {action.icon}
          {action.label}
        </button>
      )}
      {children && <div className="mt-6">{children}</div>}
    </div>
  );
}

interface ErrorStateProps {
  title: string;
  description?: string;
  icon?: React.ReactNode;
  retry?: {
    label: string;
    onClick: () => void;
  };
}

export function ErrorState({ title, description, icon, retry }: ErrorStateProps) {
  return (
    <div className="text-center py-12 animate-fade-in" role="alert">
      <div className="mx-auto mb-4 w-14 h-14 rounded-2xl viz-glass-accent-2 flex items-center justify-center text-[var(--color-danger)]">
        {icon ?? <AlertCircle size={28} />}
      </div>
      <p className="text-[var(--color-foreground)] text-base font-medium">{title}</p>
      {description && <p className="text-[var(--color-muted)]/70 text-sm mt-2 max-w-md mx-auto">{description}</p>}
      {retry && (
        <button onClick={retry.onClick} className="viz-interactive viz-glass-accent btn-sm mt-6 text-[var(--color-text-inverse)]">
          {retry.label}
        </button>
      )}
    </div>
  );
}

// Re-export shared components
export { FileUploadZone } from "./FileUploadZone";
export { ResourceBar, ResourceGroup } from "./ResourceBar";
export { ErrorBoundary } from "./ErrorBoundary";
export { EmptySection } from "./EmptySection";
export { ConfirmDialog } from "./ConfirmDialog";
export { ToggleSwitch } from "./ToggleSwitch";
export { ServiceOfflineBanner } from "./ServiceOfflineBanner";
export { ComfyProgressBar } from "./ComfyProgressBar";
