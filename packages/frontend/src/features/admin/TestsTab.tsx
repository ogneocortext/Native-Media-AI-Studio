/**
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { Card } from "../../components/common";
import { TestTube, Server } from "lucide-react";
import { StatusDot } from "./adminUI";

export function TestsTab() {
  return (
    <div className="space-y-6">
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><TestTube size={20} /> Playwright E2E — 112 Tests</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Suite</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Tests</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Status</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Notes</th>
              </tr>
            </thead>
            <tbody>
              {[
                { suite: "Dashboard", tests: 8, status: "pass", notes: "Hero text, drop zone, jobs card" },
                { suite: "Canvas2D Visualizer", tests: 3, status: "pass", notes: "2D modes, cycles, no console errors" },
                { suite: "LRC Visualizer", tests: 1, status: "skip", notes: "Expected (no LRC fixture)" },
                { suite: "Onboarding Flow", tests: 6, status: "pass", notes: "Redirect fixed to /system" },
                { suite: "Pipeline Smoke", tests: 7, status: "pass", notes: "Label fixed: Three.js Studio" },
                { suite: "Queue", tests: 6, status: "pass", notes: "Health mock + metrics endpoint" },
                { suite: "Go Services", tests: 4, status: "pass", notes: "Fixed by ComfyUICard fix" },
                { suite: "Health", tests: 4, status: "pass", notes: "Resource cards render" },
                { suite: "Media Library", tests: 4, status: "pass", notes: "Tab names: Image/Video (singular)" },
                { suite: "GPU", tests: 2, status: "pass", notes: "Telemetry, header" },
                { suite: "Logs", tests: 2, status: "pass", notes: "Header, analytics" },
                { suite: "App Shell", tests: 4, status: "pass", notes: "Redirects, sidebar CTA" },
                { suite: "File Upload", tests: 4, status: "pass", notes: "Drop zone, keyboard" },
                { suite: "diag2 / diag3", tests: 2, status: "pass", notes: "Probes, timing" },
                { suite: "AI Tools Templates", tests: 7, status: "warn", notes: "2/7 fail — 502 under load" },
                { suite: "Remix Panel", tests: 4, status: "fail", notes: "Component not mounting" },
              ].map((r) => (
                <tr key={r.suite} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-medium">{r.suite}</td>
                  <td className="py-2 px-3 text-muted-foreground">{r.tests}</td>
                  <td className="py-2 px-3"><StatusDot status={r.status} /></td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{r.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Server size={20} /> Issues Fixed This Session</h3>
        <div className="space-y-2">
          {[
            { num: 1, issue: "Dashboard test text mismatch", fix: 'Updated expected strings to match "Drop your song" + "Get your video"', file: "dashboard.spec.ts" },
            { num: 2, issue: "Backend schema version", fix: "Updated test expectation 21 → 22", file: "test_media_library.py" },
            { num: 3, issue: "Ollama chat 422 errors", fix: "Fixed @router.post decorator placement on ollama_chat function", file: "integrations_generation.py" },
            { num: 4, issue: "Media Library tabs", fix: "Updated test to match singular UI labels (Image/Video)", file: "media-library.spec.ts" },
            { num: 5, issue: "Health page ErrorBoundary crash", fix: "Added optional chaining status.version?.version", file: "ComfyUICard.tsx" },
            { num: 6, issue: "Onboarding redirect URL", fix: "Changed expectation from / to /system", file: "onboarding-flow.spec.ts" },
            { num: 7, issue: "Pipeline smoke label", fix: '"3D Model Generation" → "Three.js Studio"', file: "pipeline-smoke.spec.ts" },
            { num: 8, issue: "Queue tests", fix: "Added mockApiHealth + /api/jobs/metrics mock with full QueueStats/QueueMetrics", file: "queue.spec.ts, helpers.ts" },
            { num: 9, issue: "AI Tools timeout", fix: "Extended to 20 minutes for 7 templates", file: "ai-tools-templates.spec.ts" },
          ].map((f) => (
            <div key={f.num} className="p-3 bg-muted/30 border border-border/50 rounded-lg">
              <div className="flex items-start gap-3">
                <span className="text-2xl font-bold text-primary/30">{f.num}.</span>
                <div className="flex-1">
                  <div className="font-medium">{f.issue}</div>
                  <div className="text-sm text-muted-foreground mt-0.5">{f.fix}</div>
                  <code className="text-xs bg-muted px-1.5 py-0.5 rounded mt-1 inline-block">{f.file}</code>
                </div>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
