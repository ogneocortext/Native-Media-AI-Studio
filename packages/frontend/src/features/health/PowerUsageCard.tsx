import { useState, useEffect, useRef, useCallback } from "react";
import { Zap, PlugZap, RotateCcw, RefreshCw } from "lucide-react";
import { Card } from "../../components/common";
import { useHealthStore } from "../../state/healthStore";

const RATE_KEY = "nmas-gpu-power-rate-kwh";
const HOUR_PRESETS = [0.5, 1, 4, 8, 24];

interface Accumulator {
  wh: number;
  lastTs: number;
  lastW: number | null;
  peakW: number;
  sumW: number;
  nW: number;
}

const freshAccumulator = (): Accumulator => ({
  wh: 0,
  lastTs: 0,
  lastW: null,
  peakW: 0,
  sumW: 0,
  nW: 0,
});

function formatEnergy(wh: number): string {
  if (wh >= 1000) return `${(wh / 1000).toFixed(2)} kWh`;
  return `${wh.toFixed(1)} Wh`;
}

function formatCost(usd: number): string {
  if (usd >= 1) return `$${usd.toFixed(2)}`;
  if (usd >= 0.01) return `$${usd.toFixed(3)}`;
  return `$${usd.toFixed(4)}`;
}

export function PowerUsageCard() {
  const snapshot = useHealthStore((s) => s.granular.gpu.snapshot);
  const fetchGPUData = useHealthStore((s) => s.fetchGPUData);
  const [acc, setAcc] = useState<Accumulator>(freshAccumulator);
  const accRef = useRef(acc);
  accRef.current = acc;
  const [rate, setRate] = useState<number>(() => {
    const saved = Number(localStorage.getItem(RATE_KEY));
    return Number.isFinite(saved) && saved > 0 ? saved : 0.16;
  });
  const [hours, setHours] = useState(1);

  useEffect(() => {
    void fetchGPUData();
  }, [fetchGPUData]);

  const watts = snapshot?.power_draw_w ?? null;

  useEffect(() => {
    if (watts == null) return;
    const now = Date.now();
    setAcc((prev) => {
      const next = { ...prev };
      if (prev.lastTs > 0 && prev.lastW != null) {
        const dtH = (now - prev.lastTs) / 3_600_000;
        next.wh += ((prev.lastW + watts) / 2) * dtH;
      }
      next.lastTs = now;
      next.lastW = watts;
      next.peakW = Math.max(prev.peakW, watts);
      next.sumW += watts;
      next.nW += 1;
      return next;
    });
  }, [watts, snapshot]);

  const avgW = acc.nW > 0 ? acc.sumW / acc.nW : null;
  const cost = (acc.wh / 1000) * rate;
  const projWatts = watts ?? snapshot?.power_limit_w ?? null;
  const projKwh = projWatts != null ? (projWatts * hours) / 1000 : null;
  const projCost = projKwh != null ? projKwh * rate : null;

  const handleRate = useCallback((value: string) => {
    const parsed = Number(value);
    if (!Number.isFinite(parsed) || parsed < 0) return;
    setRate(parsed);
    localStorage.setItem(RATE_KEY, String(parsed));
  }, []);

  const handleReset = useCallback(() => {
    setAcc(freshAccumulator());
  }, []);

  return (
    <Card>
      <div className="flex items-center justify-between gap-2 mb-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-lg bg-amber-500/20 flex items-center justify-center shrink-0">
            <PlugZap size={20} className="text-amber-400" />
          </div>
          <div className="min-w-0">
            <h3 className="font-semibold text-sm truncate">Power &amp; Energy</h3>
            <p className="text-xs text-muted tabular-nums truncate">
              {watts != null ? `${watts} W draw` : "sensor unavailable"}
              {snapshot?.power_limit_w != null ? ` / ${snapshot.power_limit_w} W limit` : ""}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            onClick={handleReset}
            className="h-6 w-6 flex items-center justify-center rounded text-muted hover:text-white hover:bg-white/10"
            title="Reset energy counter"
            aria-label="Reset energy counter"
          >
            <RotateCcw size={14} />
          </button>
          <button
            onClick={() => {
              void fetchGPUData();
            }}
            className="h-6 w-6 flex items-center justify-center rounded text-muted hover:text-white hover:bg-white/10"
            title="Refresh GPU data"
            aria-label="Refresh GPU data"
          >
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      {watts == null ? (
        <p className="text-xs text-muted">
          GPU power telemetry requires NVML on a supported card. Energy estimates appear once a
          power reading is available.
        </p>
      ) : (
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-2">
            <Stat label="Session energy" value={formatEnergy(acc.wh)} />
            <Stat label="Est. cost" value={formatCost(cost)} />
            <Stat label="Avg power" value={avgW != null ? `${avgW.toFixed(0)} W` : "—"} />
            <Stat label="Peak power" value={`${acc.peakW.toFixed(0)} W`} />
          </div>

          <div className="pt-3 border-t border-white/5 space-y-2">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted flex items-center gap-1">
                <Zap size={12} /> Sustained load
              </span>
              <div className="flex items-center gap-1">
                {HOUR_PRESETS.map((h) => (
                  <button
                    key={h}
                    onClick={() => setHours(h)}
                    className={`text-[10px] px-1.5 py-0.5 rounded tabular-nums ${
                      hours === h
                        ? "bg-amber-500/30 text-amber-300"
                        : "bg-white/5 text-muted hover:text-white"
                    }`}
                  >
                    {h}h
                  </button>
                ))}
                <input
                  type="number"
                  min={0}
                  step={0.5}
                  value={hours}
                  onChange={(e) => setHours(Math.max(0, Number(e.target.value) || 0))}
                  className="w-14 text-[10px] px-1.5 py-0.5 rounded bg-white/5 text-white tabular-nums"
                  aria-label="Hours"
                />
              </div>
            </div>
            <p className="text-xs text-muted tabular-nums">
              {projWatts != null && projKwh != null ? (
                <>
                  {projWatts} W for {hours} h ≈ {formatEnergy(projKwh * 1000)}
                  {projCost != null ? ` ≈ ${formatCost(projCost)}` : ""}
                </>
              ) : (
                "—"
              )}
            </p>
          </div>

          <div className="flex items-center justify-between text-xs pt-1">
            <label className="text-muted" htmlFor="gpu-power-rate">
              Electricity rate
            </label>
            <div className="flex items-center gap-1">
              <span className="text-muted">$</span>
              <input
                id="gpu-power-rate"
                type="number"
                min={0}
                step={0.01}
                value={rate}
                onChange={(e) => handleRate(e.target.value)}
                className="w-16 text-xs px-1.5 py-0.5 rounded bg-white/5 text-white tabular-nums"
              />
              <span className="text-muted">/kWh</span>
            </div>
          </div>

          <p className="text-[11px] text-muted/60">
            Default rate is the APS Surprise, AZ all-in average (~16¢/kWh). On time-of-use plans,
            4–7 pm weekday GPU loads can cost ~2× that; overnight runs are cheaper. Board power only
            — excludes CPU, PSU losses, and display. Session counter starts when this page opens and
            resets on reload.
          </p>
        </div>
      )}
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-white/5 px-2.5 py-2">
      <p className="text-[10px] text-muted uppercase tracking-wide">{label}</p>
      <p className="text-sm font-bold tabular-nums">{value}</p>
    </div>
  );
}
