// ---------------------------------------------------------------------------
// GpuStrainPanel.tsx — "What's heating the card": live workload ranking +
// which workloads dominated the visible window (T-PLT-82)
// ---------------------------------------------------------------------------
import { memo, useMemo } from "react";
import { Card } from "../../components/common";
import { Flame } from "lucide-react";
import type { GPUProcessInfo } from "../../services/api";
import type { DataPoint } from "./gpuConstants";
import { workloadColor, workloadLabel } from "./gpuConstants";
import { formatMB, getTempColor } from "./gpuHelpers";

interface StrainPanelProps {
  processes: GPUProcessInfo[];
  temp: number | null;
  gpuUtil: number | null;
  windowHistory: DataPoint[];
  rangeLabel: string;
}

interface WorkloadLoad {
  key: string;
  util: number;
  memMb: number;
  topName: string;
  topUtil: number;
}

export const GpuStrainPanel = memo(function GpuStrainPanel({
  processes,
  temp,
  gpuUtil,
  windowHistory,
  rangeLabel,
}: StrainPanelProps) {
  const liveLoads = useMemo<WorkloadLoad[]>(() => {
    const map = new Map<string, WorkloadLoad>();
    for (const p of processes) {
      const key = p.workload ?? "other";
      const util = p.util_pct ?? 0;
      const entry = map.get(key) ?? {
        key,
        util: 0,
        memMb: 0,
        topName: p.name,
        topUtil: -1,
      };
      entry.util = Math.min(100, entry.util + util);
      entry.memMb += p.mem_mb || 0;
      if (util > entry.topUtil) {
        entry.topUtil = util;
        entry.topName = p.name;
      }
      map.set(key, entry);
    }
    return [...map.values()]
      .filter((w) => w.util >= 1 || w.memMb >= 256)
      .sort((a, b) => b.util - a.util || b.memMb - a.memMb)
      .slice(0, 4);
  }, [processes]);

  const hasLoadData = useMemo(
    () => processes.some((p) => p.util_pct != null),
    [processes],
  );

  const windowShares = useMemo(() => {
    const counts = new Map<string, number>();
    let attributed = 0;
    for (const p of windowHistory) {
      if (!p.workload) continue;
      attributed++;
      counts.set(p.workload, (counts.get(p.workload) ?? 0) + 1);
    }
    if (attributed === 0) return { attributed, rows: [] as { key: string; share: number }[] };
    const rows = [...counts.entries()]
      .map(([key, n]) => ({ key, share: (n / attributed) * 100 }))
      .sort((a, b) => b.share - a.share)
      .slice(0, 3);
    return { attributed, rows };
  }, [windowHistory]);

  return (
    <Card
      title="What's heating the card"
      className="!p-4"
      headerActions={
        <span className="flex items-center gap-2 text-[11px] text-muted tabular-nums">
          <Flame size={12} style={{ color: temp != null ? getTempColor(temp) : undefined }} />
          {temp != null ? `${temp.toFixed(0)}°C` : "—"}
          {gpuUtil != null && <span>• GPU {gpuUtil.toFixed(0)}%</span>}
        </span>
      }
    >
      {!hasLoadData ? (
        <p className="text-xs text-muted">
          Per-process GPU load is not in this data yet. Once the backend is running the
          attribution build (T-PLT-81), this panel names the workload pushing the card, live.
        </p>
      ) : liveLoads.length === 0 ? (
        <p className="text-xs text-muted">
          Nothing is straining the card right now. No process is above 1% GPU load or a
          quarter GB of VRAM.
        </p>
      ) : (
        <div className="space-y-2">
          {liveLoads.map((w) => (
            <div key={w.key} className="flex items-center gap-3">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ background: workloadColor(w.key) }}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-2">
                  <p className="text-sm text-white truncate">
                    {workloadLabel(w.key)}
                    <span className="text-[11px] text-muted ml-2">{w.topName}</span>
                  </p>
                  <p className="text-xs tabular-nums text-gray-300 shrink-0">
                    {w.util >= 1 ? `GPU ${w.util.toFixed(0)}%` : ""}
                    {w.memMb > 0 ? ` • ${formatMB(w.memMb)} VRAM` : ""}
                  </p>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-white/10 overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all"
                    style={{
                      width: `${Math.min(w.util, 100)}%`,
                      background: workloadColor(w.key),
                    }}
                  />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {windowShares.attributed > 0 && (
        <p className="text-[11px] text-muted/70 mt-3 tabular-nums">
          In view ({rangeLabel}):{" "}
          {windowShares.rows
            .map((r) => `${workloadLabel(r.key)} dominated ${r.share.toFixed(0)}%`)
            .join(" • ")}{" "}
          of attributed samples. The temperature chart below is shaded by the same workloads.
        </p>
      )}
    </Card>
  );
});
