/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { Card } from "../../components/common";
import { TestTube, Zap, AlertTriangle } from "lucide-react";
import { StatusDot } from "./adminUI";

export function OverviewTab() {
  const stats = [
    { label: "Playwright Tests", value: "112", status: "pass", detail: "98 passing · 14 failing" },
    { label: "Backend Tests", value: "220", status: "pass", detail: "218 passing · 2 failing" },
    { label: "Core Services", value: "8", status: "running", detail: "3 Go sidecars + 3 optional" },
    { label: "API Operations", value: "286", status: "active", detail: "9 routers registered" },
    { label: "Pipeline Stages", value: "6", status: "stable", detail: "Analysis → Stems → Remix → Enhance → Visualize → Output" },
    { label: "Ollama Models", value: "5", status: "active", detail: "2 embed · 1 rerank · 2 chat" },
    { label: "Python Envs", value: "4", status: "config", detail: "nma-studio-cuda default" },
    { label: "Config Files", value: "3", status: "config", detail: "ports.json · settings.json · tracks.json" },
  ];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {stats.map((s) => (
          <Card key={s.label} className="text-center p-6">
            <div className="text-4xl font-bold mb-2" style={{ color: `var(--color-${s.status === "pass" || s.status === "running" || s.status === "active" ? "success" : s.status === "fail" || s.status === "stopped" ? "error" : s.status === "warn" || s.status === "optional" ? "warning" : "primary"})` }}>
              {s.value}
            </div>
            <div className="text-sm font-medium text-muted-foreground mb-1">{s.label}</div>
            <div className="flex items-center justify-center gap-1.5">
              <StatusDot status={s.status} />
              <span className="text-xs text-muted-foreground">{s.detail}</span>
            </div>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <h3 className="font-semibold mb-4 flex items-center gap-2"><TestTube size={20} /> Recently Verified Passing Suites</h3>
          <div className="space-y-2">
            {[
              { suite: "Dashboard", tests: 8, status: "pass" },
              { suite: "Canvas2D Visualizer", tests: 3, status: "pass" },
              { suite: "LRC Visualizer", tests: 1, status: "skip", detail: "expected" },
              { suite: "Onboarding Flow", tests: 6, status: "pass" },
              { suite: "Pipeline Smoke", tests: 7, status: "pass" },
              { suite: "Queue", tests: 6, status: "pass" },
              { suite: "Go Services", tests: 4, status: "pass" },
              { suite: "Health", tests: 4, status: "pass" },
              { suite: "Media Library", tests: 4, status: "pass" },
              { suite: "GPU", tests: 2, status: "pass" },
              { suite: "Logs", tests: 2, status: "pass" },
              { suite: "App Shell", tests: 4, status: "pass" },
              { suite: "File Upload", tests: 4, status: "pass" },
              { suite: "diag2 / diag3", tests: 2, status: "pass" },
            ].map((s) => (
              <div key={s.suite} className="flex items-center justify-between py-2 border-b border-border/50 last:border-0">
                <span className="font-medium">{s.suite}</span>
                <div className="flex items-center gap-2">
                  <StatusDot status={s.status} />
                  <span className="text-sm text-muted-foreground">{s.tests} tests{s.detail ? ` · ${s.detail}` : ""}</span>
                </div>
              </div>
            ))}
          </div>
        </Card>

        <Card>
          <h3 className="font-semibold mb-4 flex items-center gap-2"><AlertTriangle size={20} /> Known Remaining Issues</h3>
          <div className="space-y-3">
            {[
              { area: "AI Tools Templates", failing: "2/7 templates", cause: "Backend 502 under load (infrastructure)" },
              { area: "Remix Panel", failing: "4 tests", cause: "Component not mounting in test env" },
              { area: "Backend DB Pool", failing: "1 test", cause: "Flaky — isolation issue (passes solo)" },
              { area: "Ollama Live", failing: "1 test", cause: "Requires local Ollama server" },
            ].map((i) => (
              <div key={i.area} className="p-3 bg-destructive/10 border border-destructive/20 rounded-lg">
                <div className="flex items-start gap-3">
                  <AlertTriangle className="text-destructive mt-0.5" size={16} />
                  <div>
                    <div className="font-medium">{i.area}</div>
                    <div className="text-sm text-muted-foreground">{i.failing} failing</div>
                    <div className="text-xs text-muted-foreground/80 mt-0.5">{i.cause}</div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Zap size={20} /> Key Fix: Health/Go Services/Queue Cascade</h3>
        <div className="p-4 bg-primary/10 border border-primary/20 rounded-lg">
          <p className="text-sm">A single missing optional chaining in <code className="bg-muted px-1.5 py-0.5 rounded">ComfyUICard.tsx:50</code> (<code>status.version.version</code> → <code>status.version?.version</code>) caused an ErrorBoundary catch that prevented HealthPage from rendering its children — which included the resource cards, ServiceChecksCard, and GoServicesCard. This one-line fix unblocked 3 entire test suites simultaneously.</p>
        </div>
      </Card>
    </div>
  );
}
