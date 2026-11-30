// ---------------------------------------------------------------------------
// GpuResidencyStrip.tsx — which Ollama models were resident, and when
// (T-PLT-96). Derived from the models field stored on each telemetry
// row: consecutive samples with the same resident set form one span.
// Samples whose row carries no residency data (written before residency
// sampling existed, or by the on-demand health log path) are unknown
// and never break a span; an explicitly empty set is a real span of an
// empty card.
// ---------------------------------------------------------------------------
import { memo, useMemo } from "react";
import { Card } from "../../components/common";
import type { DataPoint } from "./gpuConstants";

interface ResidencySpan {
  label: string;
  start: number;
  end: number;
  current: boolean;
}

function fmtTime(ms: number): string {
  return new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export const GpuResidencyStrip = memo(function GpuResidencyStrip({
  points,
  rangeLabel,
}: {
  points: DataPoint[];
  rangeLabel: string;
}) {
  const spans = useMemo<ResidencySpan[]>(() => {
    const known = points.flatMap((p) =>
      p.models !== undefined ? [{ time: p.time, models: p.models }] : [],
    );
    if (known.length === 0) return [];
    const out: ResidencySpan[] = [];
    for (const p of known) {
      const label = p.models.length > 0 ? p.models.join(" + ") : "No model resident";
      const last = out.at(-1);
      if (last?.label === label) {
        last.end = p.time;
      } else {
        out.push({ label, start: p.time, end: p.time, current: false });
      }
    }
    out[out.length - 1].current = true;
    return out.slice(-8).reverse();
  }, [points]);

  if (spans.length === 0) return null;

  return (
    <Card title={`Model Residency — ${rangeLabel}`} className="!p-4">
      <ul className="space-y-1.5">
        {spans.map((s, i) => (
          <li
            key={`${s.start}-${i}`}
            className="flex items-baseline justify-between gap-3 text-xs"
          >
            <span className={s.label === "No model resident" ? "text-muted" : undefined}>
              {s.label}
            </span>
            <span className="text-[11px] text-muted/70 tabular-nums whitespace-nowrap">
              {fmtTime(s.start)} → {s.current ? "now" : fmtTime(s.end)}
            </span>
          </li>
        ))}
      </ul>
      <p className="text-[11px] text-muted/60 mt-2">
        From the Ollama resident list sampled with each telemetry row. Span edges are
        approximate to the sample cadence.
      </p>
    </Card>
  );
});
