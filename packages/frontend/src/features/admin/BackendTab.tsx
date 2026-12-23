/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { Card } from "../../components/common";
import { AlertTriangle } from "lucide-react";
import { StatusDot, Badge } from "./adminUI";

export function BackendTab() {
  const categories = [
    { name: "Core Infrastructure", badge: "core", tests: 52, passRate: 100, items: ["Database Admin (12)", "Database Connections (7)", "Doc Search Index (11)", "Error Classification (28)", "Health Endpoints (5)", "CORS Origin (8)", "Lyric Safety (14)", "Hardware Benchmark (6)", "GPU Telemetry (7)", "Resources Async (8)"] },
    { name: "DB Pool & Connections", badge: "db", tests: 19, passRate: 94.7, items: ["Connection Pool (6/7)", "Database Admin (12)", "Database Connections (7)", "Safe Vacuum", "WAL Checkpoint", "Integrity Check"] },
    { name: "Audio Processing", badge: "audio", tests: 57, passRate: 100, items: ["Essentia Bridge (17)", "Essentia Tempo Store (14)", "Mastering (15)", "Finishing Chain (10)", "Reference Match (8)", "Remix Jobs (12)", "Remix Prompt (48)", "Remix Routes (6)"] },
    { name: "Queue & Job System", badge: "queue", tests: 53, passRate: 100, items: ["Core Queue (6)", "Event-Driven (4)", "Lease System (12)", "Lifecycle Events (7)", "Stale Recovery (16)", "Queue Lease (12)", "Pipeline Integration (8)"] },
    { name: "ML & Ollama", badge: "ml", tests: 36, passRate: 97.2, items: ["Ollama Capabilities (13)", "Ollama Live (8/10)", "Music Prompts (3)", "LipSync (14)", "Generation Estimator (4)"] },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {categories.map((c) => (
          <Card key={c.name} className="col-span-1">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold flex items-center gap-2"><Badge variant={c.badge}>{c.name}</Badge></h3>
              <StatusDot status={c.passRate === 100 ? "pass" : "warn"} />
            </div>
            <div className="text-3xl font-bold mb-1">{c.tests} tests</div>
            <div className="text-sm text-muted-foreground mb-4">{c.passRate}% pass rate</div>
            <div className="space-y-1 text-xs text-muted-foreground">
              {c.items.map((i) => <div key={i} className="py-0.5 border-b border-border/30 last:border-0">{i}</div>)}
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><AlertTriangle size={20} /> Known Failures</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Test</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Category</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Issue</th>
              </tr>
            </thead>
            <tbody>
              {[
                { test: "test_close_pooled_connections_empties_the_pool", category: "DB Pool", issue: "Flaky — passes in isolation, fails in full suite (test isolation)" },
                { test: "test_ollama_live.py::test_health_check_true_against_live_server", category: "ML Live", issue: "Requires Ollama server running (environment dependency)" },
              ].map((f) => (
                <tr key={f.test} className="border-b border-border/50">
                  <td className="py-2 px-3 font-mono text-sm"><code>{f.test}</code></td>
                  <td className="py-2 px-3"><Badge variant={f.category.toLowerCase().includes("db") ? "db" : "ml"}>{f.category}</Badge></td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{f.issue}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
