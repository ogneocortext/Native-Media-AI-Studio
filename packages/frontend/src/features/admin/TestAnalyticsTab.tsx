/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { useState, useMemo, useEffect, useCallback } from "react";
import { BarChart3, TrendingUp, GitBranch, Clock } from "lucide-react";
import { Card } from "../../components/common";
import { StatusDot, Badge } from "./adminUI";

interface GateSummary {
  avg_success_rate: number;
  run_count: number;
  total_tests: number;
  total_passed: number;
  total_failed: number;
  avg_duration_ms: number;
}

interface TrendPoint {
  day: string;
  avg_success_rate: number;
}

interface VersionCheckpoint {
  id: string;
  version: string;
  phase?: string | null;
  milestone?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  duration_days?: number | null;
  is_active?: number | boolean;
}

interface PhaseDuration {
  phase: string;
  checkpoint_count: number;
  avg_duration_days?: number | null;
  min_duration_days?: number | null;
  max_duration_days?: number | null;
  total_duration_days?: number | null;
}

export function TestAnalyticsTab() {
  const [summary, setSummary] = useState<Record<string, GateSummary> | null>(null);
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [checkpoints, setCheckpoints] = useState<VersionCheckpoint[]>([]);
  const [phaseDurations, setPhaseDurations] = useState<PhaseDuration[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedGate, setSelectedGate] = useState<string>("pytest");
  const [days, setDays] = useState(30);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [summaryRes, trendsRes, checkpointsRes, phasesRes] = await Promise.all([
        fetch(`/api/test-analytics/summary?days=${days}`).then(async (r): Promise<Record<string, GateSummary>> => {
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          return (await r.json()) as Record<string, GateSummary>;
        }),
        fetch(`/api/test-analytics/trends/${selectedGate}?days=${days}`).then(async (r): Promise<TrendPoint[]> => {
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          return (await r.json()) as TrendPoint[];
        }),
        fetch(`/api/test-analytics/version-checkpoints?limit=20`).then(async (r): Promise<{ checkpoints?: VersionCheckpoint[] }> => {
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          return (await r.json()) as { checkpoints?: VersionCheckpoint[] };
        }),
        fetch(`/api/test-analytics/phase-durations`).then(async (r): Promise<PhaseDuration[]> => {
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          return (await r.json()) as PhaseDuration[];
        }),
      ]);
      setSummary(summaryRes);
      setTrends(trendsRes);
      setCheckpoints(checkpointsRes.checkpoints ?? []);
      setPhaseDurations(phasesRes);
    } catch (e) {
      console.error("Failed to fetch test analytics:", e);
      setError(e instanceof Error ? e.message : "Failed to load data");
    } finally {
      setLoading(false);
    }
  }, [days, selectedGate]);

  useEffect(() => {
    void fetchData();
  }, [fetchData]);

  // Only gates that actually record runs appear in the summary — deriving
  // the list from data keeps the dropdown honest instead of promising
  // gates that can never have rows.
  const gates = useMemo(() => {
    const recorded = summary ? Object.keys(summary).sort() : [];
    return recorded.length > 0 ? recorded : ["pytest", "unit", "tools-pytest"];
  }, [summary]);

  // Keep the selection valid when the recorded-gate set changes.
  useEffect(() => {
    if (summary && gates.length > 0 && !gates.includes(selectedGate)) {
      setSelectedGate(gates[0]);
    }
  }, [summary, gates, selectedGate]);

  const formatDuration = (days: number | null | undefined) => {
    if (days === null || days === undefined || days < 0) return "—";
    if (days < 1) return `${(days * 24).toFixed(1)}h`;
    return `${days.toFixed(2)}d`;
  };

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Controls */}
      <Card>
        <div className="flex flex-col sm:flex-row flex-wrap items-start sm:items-center gap-3 sm:gap-4 mb-4">
          <h3 className="font-semibold flex items-center gap-2"><BarChart3 size={20} /> Test Analytics</h3>
          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-2 w-full sm:w-auto">
            <label className="text-sm text-muted-foreground whitespace-nowrap">Gate:</label>
            <select
              value={selectedGate}
              onChange={(e) => setSelectedGate(e.target.value)}
              className="px-3 py-1.5 bg-muted border border-border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary w-full sm:w-auto"
            >
              {gates.map(g => <option key={g} value={g}>{g}</option>)}
            </select>
          </div>
          <div className="flex flex-col sm:flex-row items-start sm:items-center gap-2 w-full sm:w-auto">
            <label className="text-sm text-muted-foreground whitespace-nowrap">Days:</label>
            <select
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="px-3 py-1.5 bg-muted border border-border rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary w-full sm:w-auto"
            >
              <option value={7}>7</option>
              <option value={30}>30</option>
              <option value={90}>90</option>
            </select>
          </div>
          <button onClick={() => { void fetchData(); }} disabled={loading} className="px-3 py-1.5 bg-primary text-primary-foreground rounded-lg text-sm hover:bg-primary/90 disabled:opacity-50 w-full sm:w-auto">
            {loading ? "Loading..." : "Refresh"}
          </button>
        </div>
        {error && (
          <div className="text-sm text-destructive bg-destructive/10 p-3 rounded-lg border border-destructive/20">
            {error}
          </div>
        )}
      </Card>

      {/* Summary Cards */}
      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-3 sm:gap-4">
          {Object.entries(summary).map(([gate, data]) => (
            <Card key={gate} className={`p-4 ${gate === selectedGate ? "border-primary/50 bg-primary/5" : ""}`}>
              <div className="flex items-center justify-between mb-2">
                <span className="font-medium text-sm">{gate}</span>
                <StatusDot status={data.avg_success_rate >= 90 ? "pass" : data.avg_success_rate >= 50 ? "warn" : "fail"} />
              </div>
              <div className="text-2xl font-bold">{data.avg_success_rate.toFixed(1)}%</div>
              <div className="text-xs text-muted-foreground space-y-1">
                <div>Runs: {data.run_count}</div>
                <div>Tests: {data.total_tests} ({data.total_passed} passed, {data.total_failed} failed)</div>
                <div>Avg Duration: {(data.avg_duration_ms / 1000).toFixed(1)}s</div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Trends Chart */}
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><TrendingUp size={20} /> {selectedGate} Trend (Last {days} Days)</h3>
        {loading ? (
          <div className="text-center py-8 text-muted-foreground">Loading trends...</div>
        ) : trends.length > 0 ? (
          <div className="space-y-2">
            {/* Simple bar chart using divs */}
            <div className="overflow-x-auto pb-4">
              <div className="flex items-end gap-2 sm:gap-3 h-[200px] sm:h-[256px] min-w-max" style={{ alignItems: 'flex-end', minWidth: `${Math.max(trends.length * 56, 700)}px` }}>
                {trends.map((t, i: number) => {
                  const maxRate = Math.max(...trends.map((x) => x.avg_success_rate || 0), 100);
                  const height = Math.max((t.avg_success_rate / maxRate) * 100, 2);
                  const dateStr = new Date(t.day).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
                  return (
                    <div key={i} className="w-[44px] sm:w-[50px] flex-shrink-0 flex flex-col items-center relative" title={`${t.day}: ${t.avg_success_rate.toFixed(1)}%`}>
                      <div
                        className={`w-full rounded-t transition-all duration-300 ${t.avg_success_rate >= 90 ? "bg-[var(--color-success)]" : t.avg_success_rate >= 50 ? "bg-[var(--color-warning)]" : "bg-[var(--color-danger)]"}`}
                        style={{ height: `${height}%`, minHeight: '4px' }}
                      />
                      <span className="absolute bottom-0 left-1/2 -translate-x-1/2 translate-y-full text-xs text-foreground/80 whitespace-nowrap rotate-45 origin-bottom-center transform-gpu">
                        {dateStr}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
            {/* Legend */}
            <div className="flex items-center gap-4 text-xs text-foreground/70">
              <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-[var(--color-success)]" /> ≥90%</span>
              <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-[var(--color-warning)]" /> 50-89%</span>
              <span className="flex items-center gap-1"><span className="w-3 h-3 rounded-full bg-[var(--color-danger)]" /> {"<50%"}</span>
            </div>
          </div>
        ) : (
          <div className="text-center py-8 text-foreground/60">No trend data available for {selectedGate}</div>
        )}
      </Card>

      {/* Version Checkpoints */}
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><GitBranch size={20} /> Version Checkpoints</h3>
        {checkpoints.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
<th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Version</th>
                      <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Phase</th>
                      <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Milestone</th>
                      <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Started</th>
                      <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Completed</th>
                      <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Duration</th>
                      <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Status</th>
                </tr>
              </thead>
              <tbody>
                {checkpoints.map((c) => (
                  <tr key={c.id} className="border-b border-border/50 hover:bg-muted/50">
                    <td className="py-2 px-3 font-mono text-sm">{c.version}</td>
                    <td className="py-2 px-3"><Badge variant={(c.phase ?? "") || "unknown"}>{c.phase}</Badge></td>
                    <td className="py-2 px-3 text-sm text-muted-foreground">{(c.milestone ?? "") || "—"}</td>
                    <td className="py-2 px-3 text-sm text-muted-foreground">{c.started_at ? new Date(c.started_at).toLocaleDateString() : "—"}</td>
                    <td className="py-2 px-3 text-sm text-muted-foreground">{c.completed_at ? new Date(c.completed_at).toLocaleDateString() : "—"}</td>
                    <td className="py-2 px-3 text-sm text-muted-foreground">{formatDuration(c.duration_days)}</td>
                    <td className="py-2 px-3"><StatusDot status={c.is_active ? "running" : "pass"} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-center py-8 text-muted-foreground">No version checkpoints recorded</div>
        )}
      </Card>

      {/* Phase Durations */}
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Clock size={20} /> Phase Duration Statistics</h3>
        {phaseDurations.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Phase</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Checkpoints</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Avg Duration (days)</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Min (days)</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Max (days)</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground whitespace-nowrap">Total (days)</th>
                </tr>
              </thead>
              <tbody>
                {phaseDurations.map((p) => (
                  <tr key={p.phase} className="border-b border-border/50">
                    <td className="py-2 px-3 font-medium">{p.phase}</td>
                    <td className="py-2 px-3 text-muted-foreground">{p.checkpoint_count}</td>
                    <td className="py-2 px-3 text-muted-foreground">{formatDuration(p.avg_duration_days)}</td>
                    <td className="py-2 px-3 text-muted-foreground">{formatDuration(p.min_duration_days)}</td>
                    <td className="py-2 px-3 text-muted-foreground">{formatDuration(p.max_duration_days)}</td>
                    <td className="py-2 px-3 text-muted-foreground">{formatDuration(p.total_duration_days)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-center py-8 text-muted-foreground">No completed phases yet</div>
        )}
      </Card>
    </div>
  );
}
