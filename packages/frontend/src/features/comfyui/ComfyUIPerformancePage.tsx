/**
 * ComfyUI Performance Comparison Page
 *
 * Shows historical generation run durations, per-model stats, and p95
 * percentiles so users can compare ComfyUI performance across models,
 * workflows, and settings over time.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { Card } from "../../components/common";
import {
  fetchComfyuiPerformanceStats,
  fetchComfyuiRunTimes,
  type ComfyUIRunRecord,
  type ComfyUIPerformanceStats,
} from "../../services/api";

function StatCard({ label, value, description }: { label: string; value: string; description?: string }) {
  return (
    <Card className="p-4">
      <p className="text-xs text-muted">{label}</p>
      <p className="text-2xl font-mono font-semibold">{value}</p>
      {description && <p className="text-xs text-muted">{description}</p>}
    </Card>
  );
}

export default function ComfyUIPerformancePage() {
  const [stats, setStats] = useState<ComfyUIPerformanceStats | null>(null);
  const [runs, setRuns] = useState<ComfyUIRunRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [workflowFilter, setWorkflowFilter] = useState<string | null>(null);
  const [modelFilter, setModelFilter] = useState<string | null>(null);
  const [days, setDays] = useState(30);

  const loadStats = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchComfyuiPerformanceStats({
        days,
        workflowType: workflowFilter ?? undefined,
        modelName: modelFilter ?? undefined,
      });
      setStats(data);
    } catch (err) {
      console.error("[ComfyUI Perf] Failed to load stats:", err);
    } finally {
      setLoading(false);
    }
  }, [days, workflowFilter, modelFilter]);

  const loadRuns = useCallback(async () => {
    try {
      const data = await fetchComfyuiRunTimes({
        limit: 100,
        workflowType: workflowFilter ?? undefined,
        modelName: modelFilter ?? undefined,
      });
      setRuns(data.runs);
    } catch (err) {
      console.error("[ComfyUI Perf] Failed to load runs:", err);
    }
  }, [workflowFilter, modelFilter]);

  useEffect(() => {
    void loadStats();
    void loadRuns();
  }, [loadStats, loadRuns]);

  const workflowTypes = useMemo(
    () => [...new Set(runs.map((r) => r.workflow_type))],
    [runs],
  );

  const modelNames = useMemo(
    () => [...new Set(runs.map((r) => r.model_name).filter(Boolean))],
    [runs],
  );

  if (loading && !stats && !runs.length) {
    return (
      <div className="flex flex-col items-center justify-center h-64">
        <p className="text-muted">Loading ComfyUI performance data…</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">ComfyUI Performance</h1>
          <p className="text-muted">
            Historical generation run durations for ComfyUI workflows across
            models and settings.
          </p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <select
            value={days}
            onChange={(e) => setDays(parseInt(e.target.value, 10))}
            className="border border-input bg-background px-3 py-2 text-sm rounded-md"
          >
            <option value={7}>7 days</option>
            <option value={30}>30 days</option>
            <option value={90}>90 days</option>
          </select>
          <select
            value={workflowFilter ?? ""}
            onChange={(e) => setWorkflowFilter(e.target.value || null)}
            className="border border-input bg-background px-3 py-2 text-sm rounded-md"
          >
            <option value="">All workflow types</option>
            {workflowTypes.map((wt) => (
              <option key={wt} value={wt}>
                {wt}
              </option>
            ))}
          </select>
          <select
            value={modelFilter ?? ""}
            onChange={(e) => setModelFilter(e.target.value || null)}
            className="border border-input bg-background px-3 py-2 text-sm rounded-md"
          >
            <option value="">All models</option>
            {modelNames.map((mn) => (
              <option key={mn} value={mn}>
                {mn}
              </option>
            ))}
          </select>
        </div>
      </div>

      {stats && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            label="Total runs"
            value={stats.total_count.toString()}
            description={`Last ${stats.days} days`}
          />
          <StatCard label="Avg duration" value={`${stats.avg_duration_seconds}s`} />
          <StatCard label="Min duration" value={`${stats.min_duration_seconds}s`} />
          <StatCard label="Max duration" value={`${stats.max_duration_seconds}s`} />
          <StatCard label="P95 duration" value={`${stats.p95_duration_seconds}s`} />
        </div>
      )}

      {stats?.per_model.length && (
        <Card>
          <div className="px-4 py-3 border-b border-border">
            <h2 className="font-semibold">Per-model performance</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-border">
                <tr>
                  <th className="text-left text-xs text-muted px-4 py-3">Model</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Runs</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Avg</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Min</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Max</th>
                </tr>
              </thead>
              <tbody>
                {stats.per_model.map((m) => (
                  <tr key={m.model_name} className="border-b border-border/50">
                    <td className="px-4 py-3 text-sm">{m.model_name}</td>
                    <td className="text-right px-4 py-3 text-sm">{m.count}</td>
                    <td className="text-right px-4 py-3 text-sm font-mono">
                      {m.avg_duration_seconds}s
                    </td>
                    <td className="text-right px-4 py-3 text-sm font-mono">
                      {m.min_duration_seconds}s
                    </td>
                    <td className="text-right px-4 py-3 text-sm font-mono">
                      {m.max_duration_seconds}s
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {stats?.per_workflow_type.length && (
        <Card className="mt-4">
          <div className="px-4 py-3 border-b border-border">
            <h2 className="font-semibold">Per-workflow-type performance</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-border">
                <tr>
                  <th className="text-left text-xs text-muted px-4 py-3">Workflow</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Runs</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Avg duration</th>
                </tr>
              </thead>
              <tbody>
                {stats.per_workflow_type.map((t) => (
                  <tr key={t.workflow_type} className="border-b border-border/50">
                    <td className="px-4 py-3 text-sm">{t.workflow_type}</td>
                    <td className="text-right px-4 py-3 text-sm">{t.count}</td>
                    <td className="text-right px-4 py-3 text-sm font-mono">
                      {t.avg_duration_seconds}s
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {runs.length > 0 && (
        <Card className="mt-4">
          <div className="px-4 py-3 border-b border-border">
            <h2 className="font-semibold">Recent runs</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-border">
                <tr>
                  <th className="text-left text-xs text-muted px-4 py-3">Time</th>
                  <th className="text-left text-xs text-muted px-4 py-3">Type</th>
                  <th className="text-left text-xs text-muted px-4 py-3">Model</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Steps</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Size</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Duration</th>
                  <th className="text-right text-xs text-muted px-4 py-3">ComfyUI</th>
                  <th className="text-right text-xs text-muted px-4 py-3">Queue</th>
                  <th className="text-left text-xs text-muted px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id} className="border-b border-border/50">
                    <td className="px-4 py-3 text-xs">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <StatusPill status={r.workflow_type} />
                    </td>
                    <td className="px-4 py-3 text-xs truncate" style={{ maxWidth: "120px" }}>
                      {r.model_name || "—"}
                    </td>
                    <td className="text-right px-4 py-3 text-xs">{r.steps}</td>
                    <td className="text-right px-4 py-3 text-xs">
                      {r.width > 0 ? `${r.width}×${r.height}` : "—"}
                    </td>
                    <td className="text-right px-4 py-3 text-xs font-mono">
                      {r.duration_seconds.toFixed(1)}s
                    </td>
                    <td className="text-right px-4 py-3 text-xs font-mono">
                      {r.comfyui_execution_time > 0
                        ? r.comfyui_execution_time.toFixed(1) + "s"
                        : "—"}
                    </td>
                    <td className="text-right px-4 py-3 text-xs font-mono">
                      {r.queue_time_seconds > 0
                        ? r.queue_time_seconds.toFixed(1) + "s"
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <StatusPill status={r.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {!stats?.total_count && !loading && (
        <Card>
          <div className="p-8 text-center">
            <p className="text-muted">No ComfyUI run data yet.</p>
            <p className="text-sm text-muted">
              Generate an image or video through ComfyUI and performance data
              will appear here automatically.
            </p>
          </div>
        </Card>
      )}
    </div>
  );
}

function StatusPill({ status }: { status: string }) {
  const color =
    status === "completed"
      ? "text-emerald-400 bg-emerald-500/10 border-emerald-500/20"
      : status === "failed"
        ? "text-red-400 bg-red-500/10 border-red-500/20"
        : "text-sky-400 bg-sky-500/10 border-sky-500/20";
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${color}`}
    >
      {status.replace("_", " ")}
    </span>
  );
}
