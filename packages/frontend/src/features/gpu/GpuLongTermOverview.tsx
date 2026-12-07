// ---------------------------------------------------------------------------
// GpuLongTermOverview.tsx — collapsible VRAM-by-category breakdown over all stored history
// ---------------------------------------------------------------------------
import type React from "react";
import { memo, useMemo } from "react";
import { Card } from "../../components/common";
import { formatMB } from "./gpuHelpers";

interface CategoryRow {
  name: string;
  vram: number;
  trend: "up" | "down" | "flat";
  delta: number;
}

interface LongTermOverviewProps {
  history: { time: number; label: string; temp?: number; vram?: number; util?: number }[];
  categoryTrends: CategoryRow[];
  showOverview: boolean;
  onToggleOverview: () => void;
  trendIcon: (t: string) => React.ReactNode;
}

export const GpuLongTermOverview = memo(function GpuLongTermOverview({
  history,
  categoryTrends,
  showOverview,
  onToggleOverview,
  trendIcon,
}: LongTermOverviewProps) {
  const durationMin = useMemo(
    () => ((history[history.length - 1]?.time ?? 0) - (history[0]?.time ?? 0)) / 60000,
    [history],
  );

  return (
    <Card
      title="VRAM by category (all stored)"
      className="!p-4"
      headerActions={
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-muted tabular-nums">
            {history.length} points • ~{durationMin.toFixed(0)} min
          </span>
          <button
            onClick={onToggleOverview}
            aria-expanded={showOverview}
            className="text-[11px] px-2 py-1 rounded-md bg-white/5 border border-white/10 text-muted hover:text-white"
          >
            {showOverview ? "Hide" : "Show"}
          </button>
        </div>
      }
    >
      {showOverview ? (
        <>
          {/* Category breakdown with trends */}
          {categoryTrends.length > 0 && (
            <div>
              <p className="sr-only">VRAM by category</p>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
                {categoryTrends.map((cat) => {
                  const total = categoryTrends.reduce((a, c) => a + c.vram, 0);
                  const share = total > 0 ? (cat.vram / total) * 100 : 0;
                  const absDelta = Math.abs(cat.delta);
                  const deltaStr =
                    absDelta >= 1024
                      ? `${(absDelta / 1024).toFixed(1)}G`
                      : `${Math.round(absDelta)}M`;
                  const deltaSign = cat.delta > 0 ? "+" : cat.delta < 0 ? "−" : "";
                  const trendColor =
                    cat.trend === "up"
                      ? "text-red-400"
                      : cat.trend === "down"
                        ? "text-emerald-400"
                        : "text-muted";
                  return (
                    <div
                      key={cat.name}
                      className="rounded-lg bg-white/[0.02] border border-white/5 px-2.5 py-2"
                    >
                      <p className="text-[11px] text-white truncate font-medium">{cat.name}</p>
                      <p className="text-xs text-muted tabular-nums mt-0.5">
                        {formatMB(cat.vram)}{" "}
                        <span className="text-muted/60">({share.toFixed(0)}%)</span>
                      </p>
                      <div className="flex items-center gap-1 mt-1">
                        {trendIcon(cat.trend)}
                        <span className={`text-[10px] tabular-nums ${trendColor}`}>
                          {deltaSign}
                          {deltaStr}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </>
      ) : null}
    </Card>
  );
});
