/**
 * EnergyChart — displays energy curve over time.
 *
 * Energy is a normalized intensity value from 0 (quiet/sparse) to
 * 1 (dense/intense), computed from the audio's spectral features.
 * Use it to identify high-energy moments for visual emphasis.
 */

export interface EnergyPoint {
  time: number;
  energy: number;
}

export function getEnergyColor(energy: number): string {
  if (energy < 0.3) return "#3b82f6";
  if (energy < 0.6) return "#f59e0b";
  return "#ef4444";
}

const VIEW_W = 100;
const VIEW_H = 32;

export function EnergyChart({ data }: { data: EnergyPoint[] }) {
  const hasData = data.length > 1;

  // Build an area path: x = point index across the panel, y = energy (0..1).
  let linePath = "";
  let areaPath = "";
  if (hasData) {
    const n = data.length;
    const pts = data.map((p, i) => {
      const x = (i / (n - 1)) * VIEW_W;
      const y = VIEW_H - Math.min(1, Math.max(0, p.energy)) * VIEW_H;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    });
    linePath = `M${pts.join(" L")}`;
    areaPath = `${linePath} L${VIEW_W},${VIEW_H} L0,${VIEW_H} Z`;
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-foreground">Energy Curve</h3>
        <span className="text-xs text-muted">0 (quiet) – 1 (intense)</span>
      </div>
      <p className="text-xs text-muted">
        Shows relative audio intensity over time. Higher peaks are good candidates for visual
        emphasis or beat-synced events.
      </p>
      <div className="h-32 bg-surface/50 rounded-lg overflow-hidden">
        {hasData ? (
          <svg
            viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
            preserveAspectRatio="none"
            className="w-full h-full"
            role="img"
            aria-label="Energy curve"
          >
            <path d={areaPath} fill="currentColor" className="text-accent" opacity={0.15} />
            <path
              d={linePath}
              fill="none"
              stroke="currentColor"
              className="text-accent"
              strokeWidth={0.6}
              vectorEffect="non-scaling-stroke"
            />
          </svg>
        ) : (
          <p className="text-xs text-muted p-4">Energy curve visualization</p>
        )}
      </div>
    </div>
  );
}