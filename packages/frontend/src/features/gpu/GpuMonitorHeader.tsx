// ---------------------------------------------------------------------------
// GpuMonitorHeader.tsx — title bar, subtitle, polling controls, action buttons
// ---------------------------------------------------------------------------
import { Cpu as CpuIcon, Clock3, Loader2, Pause, Play, RefreshCw, Database } from "lucide-react";
import { POLL_OPTIONS } from "./gpuConstants";

interface HeaderProps {
  refreshing: boolean;
  paused: boolean;
  tabHidden: boolean;
  intervalSec: number;
  inferenceEngine: string | null;
  lastUpdated: number | null;
  lastUpdatedAgo: number | null;
  snapshotName: string | undefined;
  onSetIntervalSec: (s: number) => void;
  onTogglePaused: () => void;
  onRefresh: () => void;
  onSyncDB: () => void;
  syncDisabled: boolean;
}

export function GpuMonitorHeader({
  refreshing,
  paused,
  tabHidden,
  intervalSec,
  inferenceEngine,
  lastUpdated,
  lastUpdatedAgo,
  snapshotName,
  onSetIntervalSec,
  onTogglePaused,
  onRefresh,
  onSyncDB,
  syncDisabled,
}: HeaderProps) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-[var(--color-foreground)] flex items-center gap-2">
          <CpuIcon size={22} className="text-[var(--color-primary)]" />
          GPU Monitor
          {refreshing && (
            <Loader2 size={14} className="animate-spin text-[var(--color-primary)]" aria-label="Refreshing" />
          )}
          {paused && (
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-[color-mix(in_oklch,var(--color-warning)_15%,_transparent)] text-[var(--color-warning)] border border-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]">
              Paused
            </span>
          )}
          {inferenceEngine === "none" ? (
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] text-[var(--color-muted)] border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)]">
              No inference engine running
            </span>
          ) : inferenceEngine ? (
            <span className="text-[10px] px-2 py-0.5 rounded-full bg-[color-mix(in_oklch,var(--color-success)_15%,_transparent)] text-[var(--color-success)] border border-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]">
              Inference: {inferenceEngine}
            </span>
          ) : null}
        </h1>
        <p className="text-xs text-muted mt-1">
          Real-time telemetry for {snapshotName ?? "your GPU"} — temperature, VRAM, utilization, and
          per-process attribution.
        </p>
        {lastUpdated && (
          <p className="text-[11px] text-muted/60 mt-1 flex items-center gap-1.5">
            <Clock3 size={11} />
            {lastUpdatedAgo != null && lastUpdatedAgo >= 2 ? (
              <>
                Updated {lastUpdatedAgo}s ago • every {intervalSec}s
                {paused ? " (paused)" : tabHidden ? " (tab hidden — polling paused)" : ""}
              </>
            ) : (
              <>
                Last updated {new Date(lastUpdated).toLocaleTimeString()} • every {intervalSec}s
                {paused ? " (paused)" : tabHidden ? " (tab hidden)" : ""}
              </>
            )}
          </p>
        )}
      </div>
      <div className="flex items-center gap-2 flex-wrap">
        <div className="flex items-center gap-1 rounded-lg bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] p-1">
          {POLL_OPTIONS.map((s) => (
            <button
              key={s}
              onClick={() => onSetIntervalSec(s)}
              className={`text-[11px] px-2 py-1 rounded-md transition ${
                intervalSec === s
                  ? "viz-interactive viz-glass-accent text-[var(--color-text-inverse)]"
                  : "viz-interactive viz-glass text-[var(--color-muted)] hover:text-[var(--color-foreground)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)]"
              }`}
            >
              {s}s
            </button>
          ))}
        </div>
        <button
          onClick={onTogglePaused}
          className="viz-interactive viz-glass flex items-center gap-1.5 text-xs px-3 py-2 rounded-lg"
          title={paused ? "Resume polling" : "Pause polling"}
        >
          {paused ? <Play size={14} /> : <Pause size={14} />}
          {paused ? "Resume" : "Pause"}
        </button>
        <button
          onClick={onRefresh}
          disabled={refreshing}
          className="viz-interactive viz-glass-accent flex items-center gap-2 text-xs px-3 py-2 rounded-lg disabled:opacity-50"
        >
          {refreshing ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh
        </button>
        <button
          onClick={onSyncDB}
          disabled={syncDisabled}
          className="viz-interactive viz-glass flex items-center gap-2 text-xs px-3 py-2 rounded-lg disabled:opacity-50"
          title="Reload history from the backend database"
        >
          <Database size={14} />
          Sync DB
        </button>
      </div>
    </div>
  );
}
