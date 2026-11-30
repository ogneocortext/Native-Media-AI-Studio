// ---------------------------------------------------------------------------
// GpuTrendingControls.tsx — range selector, export/clear, pattern hint
// ---------------------------------------------------------------------------
import { useCallback, useMemo } from "react";
import { Card } from "../../components/common";
import { Download, Trash2, BarChart3, History } from "lucide-react";
import type { RangeId } from "./gpuConstants";
import { RANGE_OPTIONS } from "./gpuConstants";
import type { calcStats } from "./gpuHelpers";

interface TrendingControlsProps {
  range: RangeId;
  windowHistory: { time: number; temp?: number; vram?: number; util?: number }[];
  history: { time: number; temp?: number; vram?: number; util?: number }[];
  dbSynced: boolean;
  tempStats: ReturnType<typeof calcStats>;
  vramStats: ReturnType<typeof calcStats>;
  utilStats: ReturnType<typeof calcStats>;
  onSetRange: (r: RangeId) => void;
  onExport: () => void;
  onClear: () => void;
  confirmClear: boolean;
  rangeLabel: string;
}

export function GpuTrendingControls({
  range,
  windowHistory,
  history,
  dbSynced,
  tempStats,
  vramStats,
  utilStats,
  onSetRange,
  onExport,
  onClear,
  confirmClear,
  rangeLabel,
}: TrendingControlsProps) {
  const handleExport = useCallback(() => {
    onExport();
  }, [onExport]);

  const handleClear = useCallback(() => {
    onClear();
  }, [onClear]);

  const patternHint = useMemo(() => {
    if (windowHistory.length < 6) return null;
    if (vramStats.trend === "up" && tempStats.trend === "up")
      return "Pattern: load building — VRAM and temp rising together. Consider closing a heavy app before next render.";
    if (vramStats.trend === "up" && utilStats.trend === "flat")
      return "Pattern: VRAM creeping up while GPU idle — likely a leak or cached model not released.";
    if (utilStats.trend === "up" && vramStats.trend === "flat")
      return "Pattern: compute-bound burst — GPU busy without extra VRAM (shaders / encode).";
    if (tempStats.trend === "up" && vramStats.trend === "flat")
      return "Pattern: thermal climb without VRAM growth — check fan curve / airflow.";
    if (vramStats.trend === "down")
      return "Pattern: VRAM easing — recent release or process exit freed memory.";
    return "Pattern: stable window — no strong drift in VRAM/temp/util.";
  }, [windowHistory.length, vramStats.trend, tempStats.trend, utilStats.trend]);

  return (
    <Card className="!p-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="text-xs text-muted flex items-center gap-1.5">
          <History size={12} /> Window
        </span>
        <div
          className="flex items-center gap-1 rounded-lg bg-white/5 border border-white/10 p-1"
          role="group"
          aria-label="History time window"
        >
          {RANGE_OPTIONS.map((r) => (
            <button
              key={r.id}
              onClick={() => onSetRange(r.id)}
              aria-pressed={range === r.id}
              className={`text-[11px] px-2.5 py-1 rounded-md transition ${
                range === r.id
                  ? "bg-violet-600 text-white"
                  : "text-muted hover:text-white hover:bg-white/10"
              }`}
            >
              {r.label}
            </button>
          ))}
        </div>
        <span className="text-xs font-medium text-foreground tabular-nums">
          {windowHistory.length} points in view • {history.length} stored • {rangeLabel} window
          {dbSynced ? " • DB ✓" : " • local only"}
        </span>
        <div className="ml-auto flex items-center gap-1.5">
          <button
            onClick={handleExport}
            disabled={windowHistory.length < 2}
            title={
              windowHistory.length < 2
                ? "Need at least 2 points to export"
                : `Export ${windowHistory.length} points as CSV`
            }
            className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white hover:bg-white/10 disabled:opacity-40"
          >
            <Download size={12} /> Export CSV
          </button>
          <button
            onClick={handleClear}
            disabled={history.length === 0}
            title={
              confirmClear
                ? "Click again to confirm wipe of local cache + database"
                : "Clear local cache + database history"
            }
            className={`flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg border disabled:opacity-40 transition ${
              confirmClear
                ? "bg-red-500/20 border-red-500/40 text-red-200"
                : "bg-white/5 border-white/10 text-muted hover:text-red-300"
            }`}
          >
            <Trash2 size={12} /> {confirmClear ? "Confirm wipe?" : "Clear"}
          </button>
        </div>
      </div>
      {patternHint && (
        <p className="text-[11px] text-muted/60 mt-2 flex items-center gap-1.5">
          <BarChart3 size={11} />
          {patternHint}
        </p>
      )}
    </Card>
  );
}
