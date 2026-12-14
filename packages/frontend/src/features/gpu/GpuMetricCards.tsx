// ---------------------------------------------------------------------------
// GpuMetricCards.tsx — 4 KPI cards: temp / VRAM / util / thermal headroom
// ---------------------------------------------------------------------------
import { Card } from "../../components/common";
import type { ReactNode } from "react";
import { Thermometer, MemoryStick, Activity, Zap } from "lucide-react";
import { getTempColor, getUsageColor, formatMB } from "./gpuHelpers";
import { THROTTLE_TEMP } from "./gpuConstants";

interface MetricCardsProps {
  snapshot: {
    temperature_c: number | null;
    memory_percent: number;
    memory_used_mb: number;
    memory_total_mb: number;
    memory_free_mb: number;
    memory_controller_utilization?: number | null;
    gpu_utilization: number | null;
    available: boolean;
    name?: string;
  };
  historyLength: number;
}

export function GpuMetricCards({ snapshot, historyLength }: MetricCardsProps) {
  const temp = snapshot.temperature_c;
  const memPct = snapshot.memory_percent;
  const util = snapshot.gpu_utilization;
  const tempColor = temp == null ? "#6b7280" : getTempColor(temp);
  const utilColor = util == null ? "#6b7280" : getUsageColor(util);

  const thermalStatus = (() => {
    if (!snapshot.available)
      return { text: "Unavailable", color: "text-[var(--color-muted)]", icon: null as ReactNode };
    if (temp == null) return { text: "Sensor unavailable", color: "text-[var(--color-muted)]", icon: null };
    if (temp >= 90) return { text: "Critical", color: "text-[var(--color-danger)]", icon: null };
    if (temp >= 80) return { text: "Hot", color: "text-[var(--color-warning)]", icon: null };
    if (temp >= 70) return { text: "Warm", color: "text-[var(--color-warning)]", icon: null };
    if (temp >= 50) return { text: "Normal", color: "text-[var(--color-success)]", icon: null };
    return { text: "Cool", color: "text-[var(--color-success)]", icon: null };
  })();

  const headroom = temp == null ? null : Math.max(0, THROTTLE_TEMP - temp);
  const zone = temp == null ? null : temp >= 85 ? "hot" : temp >= 65 ? "warm" : "cool";

  return (
    <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
      {/* Temperature */}
      <Card>
        <div className="flex items-center gap-2 mb-2">
          <Thermometer size={14} className="text-[var(--color-danger)]" />
          <span className="text-xs text-muted">Temperature</span>
          <span className="ml-auto text-[10px] px-1.5 py-0.5 rounded bg-white/5 border border-white/10 text-muted">
            {historyLength} samples
          </span>
        </div>
        <p className="text-2xl font-bold" style={{ color: tempColor }}>
          {temp == null ? "n/a" : `${temp.toFixed(0)}°C`}
        </p>
        <p className={`text-xs mt-1 flex items-center gap-1 ${thermalStatus.color}`}>
          {thermalStatus.icon}
          {thermalStatus.text}
        </p>
      </Card>

      {/* VRAM */}
      <Card>
        <div className="flex items-center gap-2 mb-2">
          <MemoryStick size={14} className="text-[var(--color-primary)]" />
          <span className="text-xs text-muted">VRAM</span>
          <span className="ml-auto text-[11px] text-muted tabular-nums">
            {formatMB(snapshot.memory_used_mb)}
          </span>
        </div>
        <div className="flex items-center gap-3">
          <p className="text-2xl font-bold" style={{ color: getUsageColor(memPct) }}>
            {memPct.toFixed(1)}%
          </p>
          {/* donut */}
          <svg width={36} height={36} viewBox="0 0 36 36" className="ml-auto shrink-0">
            <circle
              cx={18}
              cy={18}
              r={14}
              fill="none"
              stroke="rgba(255,255,255,0.08)"
              strokeWidth={4}
            />
            <circle
              cx={18}
              cy={18}
              r={14}
              fill="none"
              stroke={getUsageColor(memPct)}
              strokeWidth={4}
              strokeLinecap="round"
              strokeDasharray={`${(memPct / 100) * 87.96} 87.96`}
              transform="rotate(-90 18 18)"
              className="transition-all"
            />
          </svg>
        </div>
        <div className="mt-2 h-1.5 rounded-full bg-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] overflow-hidden relative">
          <div
            className="h-full rounded-full transition-all"
            style={{ width: `${Math.min(memPct, 100)}%`, background: getUsageColor(memPct) }}
          />
          <div
            className="absolute top-0 bottom-0 w-0.5 bg-[color-mix(in_oklch,var(--color-foreground)_30%,_transparent)]"
            style={{ left: "75%" }}
            title="75% warn"
          />
        </div>
        <p className="text-[11px] text-[var(--color-muted)] mt-1.5 flex items-center gap-1">
          <Zap size={11} className="text-[var(--color-primary)]" /> {formatMB(snapshot.memory_free_mb)} free
        </p>
      </Card>

      {/* GPU Utilization */}
      <Card>
        <div className="flex items-center gap-2 mb-2">
          <Activity size={14} className="text-[var(--color-primary)]" style={{ color: utilColor }} />
          <span className="text-xs text-muted">GPU Utilization</span>
        </div>
        <p className="text-2xl font-bold" style={{ color: utilColor }}>
          {util == null ? "n/a" : `${util.toFixed(0)}%`}
        </p>
        <div className="mt-2 h-1.5 rounded-full bg-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] overflow-hidden">
          <div
            className="h-full rounded-full transition-all"
            style={{ width: `${Math.min(util ?? 0, 100)}%`, background: utilColor }}
          />
        </div>
        <p className="text-xs text-muted mt-1.5">
          Mem ctrl:{" "}
          {snapshot.memory_controller_utilization == null
            ? "n/a"
            : `${snapshot.memory_controller_utilization}%`}
        </p>
      </Card>

      {/* Thermal headroom */}
      <Card>
        <div className="flex items-center gap-2 mb-2">
          <Activity size={14} className="text-[var(--color-warning)]" />
          <span className="text-xs text-muted">Thermal Headroom</span>
          <span className="ml-auto text-[11px] text-muted tabular-nums">
            {headroom == null ? "—" : `${headroom.toFixed(0)}°C to throttle`}
          </span>
        </div>
        <p className="text-2xl font-bold text-[var(--color-foreground)]">
          {temp == null
            ? "n/a"
            : temp >= 85
              ? "Low headroom"
              : temp >= 70
                ? "Medium headroom"
                : "High headroom"}
        </p>
        <div
          className="mt-2 flex gap-1"
          role="img"
          aria-label={
            headroom == null || zone == null
              ? "Thermal headroom unknown, sensor unavailable"
              : `Thermal headroom ${zone === "hot" ? "low" : zone === "warm" ? "medium" : "high"}, ${headroom.toFixed(0)} degrees below ${THROTTLE_TEMP} degree throttle point`
          }
        >
          <div
            className={`h-1.5 flex-1 rounded-full ${zone === "cool" ? "bg-[var(--color-success)]" : "bg-[color-mix(in_oklch,var(--color-success)_25%,_transparent)]"}`}
            title="Cool zone (<65°C)"
          />
          <div
            className={`h-1.5 flex-1 rounded-full ${zone === "hot" ? "bg-[color-mix(in_oklch,var(--color-warning)_30%,_transparent)]" : zone === "warm" ? "bg-[var(--color-warning)]" : "bg-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)]"}`}
            title="Warm zone (65–85°C)"
          />
          <div
            className={`h-1.5 flex-1 rounded-full ${zone === "hot" ? "bg-[var(--color-danger)]" : "bg-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)]"}`}
            title={`Hot zone (≥85°C, throttle at ${THROTTLE_TEMP}°C)`}
          />
        </div>
        <p className="text-xs text-muted mt-1.5">
          {temp == null
            ? "Sensor unavailable"
            : temp >= 85
              ? "Approaching throttle — reduce concurrent workloads"
              : temp >= 70
                ? "Warm — fan curve active"
                : "Cool — safe for sustained loads"}
        </p>
      </Card>
    </div>
  );
}
