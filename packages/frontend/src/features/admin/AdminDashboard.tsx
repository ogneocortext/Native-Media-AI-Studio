import { useState, useMemo, useEffect, useCallback } from "react";
import {
  TestTube,
  Server,
  Mic2,
  Music,
  Settings,
  Database,
  BarChart3,
  Zap,
  Cpu,
  Network,
  AlertTriangle,
  Filter,
  FileText,
  Monitor,
  Home,
  Activity,
  ListOrdered,
  ChevronRight,
  ChevronLeft,
  Rocket,
  Keyboard,
  TrendingUp,
  GitBranch,
  Clock,
  RefreshCw,
  Loader2,
} from "lucide-react";
import { Card } from "../../components/common";
import { NavLink, useLocation, useSearchParams } from "react-router-dom";
import { fetchPortConfig, type PortConfig } from "../../services/portConfig";
import {
  fetchLocalModels,
  fetchLocalModelSummary,
  scanLocalModels,
  type LocalModel,
  type LocalModelSummaryResponse,
} from "../../services/api/localModels";
import {
  getRetrievalStatus,
} from "../../services/api/retrieval";
import type { RetrievalStatus } from "../../services/api/types";

interface DashboardTab {
  id: string;
  label: string;
  icon: React.ReactNode;
  keywords: string;
}

const TABS: DashboardTab[] = [
  { id: "overview", label: "Overview", icon: <BarChart3 size={18} />, keywords: "overview summary stats" },
  { id: "tests", label: "Test Results", icon: <TestTube size={18} />, keywords: "tests playwright pytest results" },
  { id: "test-analytics", label: "Test Analytics", icon: <BarChart3 size={18} />, keywords: "test history trends version checkpoints" },
  { id: "backend", label: "Backend Tests", icon: <Server size={18} />, keywords: "backend pytest python coverage" },
  { id: "services", label: "Services", icon: <Mic2 size={18} />, keywords: "services ports architecture mcp" },
  { id: "audio", label: "Audio Pipeline", icon: <Music size={18} />, keywords: "audio stems remix enhance visualize" },
  { id: "config", label: "Config & Ports", icon: <Settings size={18} />, keywords: "config ports models environments" },
  { id: "models", label: "Model Sizes", icon: <Database size={18} />, keywords: "models lora checkpoint vae size vram" },
];

// Admin navigation items for the hub
interface AdminNavItem {
  id: string;
  label: string;
  description: string;
  path: string;
  icon: React.ReactNode;
  category: "core" | "monitoring" | "data" | "docs";
  badge?: string;
  external?: boolean;
}

const ADMIN_NAV: AdminNavItem[] = [
  // Core admin pages
  { id: "dashboard", label: "Dashboard", description: "System overview, active jobs, quick actions", path: "/system", icon: <Home size={20} />, category: "core", badge: "Hub" },
  { id: "admin-dashboard", label: "Admin Dashboard", description: "Deep-dive: tests, services, audio, config", path: "/system/admin", icon: <Monitor size={20} />, category: "core", badge: "Deep" },
  { id: "settings", label: "Settings", description: "App configuration, preferences, integrations", path: "/system/settings", icon: <Settings size={20} />, category: "core" },
  
  // Monitoring
  { id: "health", label: "Health", description: "System health, adapters, resource cards, diagnostics", path: "/system/health", icon: <Activity size={20} />, category: "monitoring" },
  { id: "queue", label: "Queue", description: "Job queue, stats, SSE live indicator, job cards", path: "/system/queue", icon: <ListOrdered size={20} />, category: "monitoring" },
  { id: "gpu", label: "GPU Monitor", description: "VRAM, temperature, CUDA processes, telemetry", path: "/system/gpu", icon: <Cpu size={20} />, category: "monitoring" },
  { id: "log-analytics", label: "Log Analytics", description: "Log counts, analytics, live request traffic", path: "/system/log-analytics", icon: <BarChart3 size={20} />, category: "monitoring" },
  { id: "notifications", label: "Notifications", description: "System alerts, notification history", path: "/system/notifications", icon: <Zap size={20} />, category: "monitoring" },
  
  // Data
  { id: "data-management", label: "Data Management", description: "Saved prompts, visuals, history, exports", path: "/system/data-management", icon: <FileText size={20} />, category: "data" },
  { id: "database", label: "Database", description: "SQLite schema, tables, vacuum, integrity", path: "/system/database", icon: <Database size={20} />, category: "data" },
  
  // Docs & Help
  { id: "docs", label: "Documentation", description: "API docs, guides, architecture decisions", path: "/system/docs", icon: <FileText size={20} />, category: "docs" },
  { id: "onboarding", label: "Quick Start", description: "5-minute guided path to first video", path: "/system/onboarding", icon: <Rocket size={20} />, category: "docs" },
];

const STATUS_COLORS = {
  pass: "text-[var(--color-success)]",
  fail: "text-[var(--color-danger)]",
  warn: "text-[var(--color-warning)]",
  skip: "text-[var(--color-warning)]",
  running: "text-[var(--color-success)]",
  stopped: "text-[var(--color-danger)]",
  optional: "text-[var(--color-warning)]",
  active: "text-[var(--color-success)]",
  experimental: "text-[var(--color-warning)]",
  stable: "text-[var(--color-success)]",
  deprecated: "text-[var(--color-danger)]",
  config: "text-[var(--color-primary)]",
};

const BADGE_VARIANTS: Record<string, string> = {
  core: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-primary)]",
  db: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-success)]",
  audio: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[var(--color-accent)]",
  queue: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  ml: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  infra: "viz-badge text-xs px-2 py-0.5 rounded-full text-[var(--color-muted)]",
  service: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-primary)]",
  api: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  worker: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  ui: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  ai: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-warning)]",
  ext: "viz-badge text-xs px-2 py-0.5 rounded-full text-[var(--color-muted)]",
  port: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-primary)]",
  model: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  embed: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  rerank: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  chat: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-warning)]",
  analysis: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-primary)]",
  stems: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  remix: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  enhance: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  visual: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-warning)]",
  output: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-success)]",
  monitoring: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-warning)]",
  docs: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  // Phase variants for version checkpoints - higher opacity for visibility
  planning: "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[color-mix(in_oklch,var(--color-accent)_70%,_transparent)]",
  development: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-primary)]",
  testing: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-warning)]",
  release: "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-success)]",
  maintenance: "viz-badge text-xs px-2 py-0.5 rounded-full text-[var(--color-muted)]",
};

function StatusDot({ status }: { status: string }) {
  const colorClass = STATUS_COLORS[status as keyof typeof STATUS_COLORS] || "text-[var(--color-muted)]";
  const bgClass = STATUS_BG[status] || "bg-[color-mix(in_oklch,var(--color-muted)_20%,_transparent)]";
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium ${colorClass} ${bgClass} border border-current/20`}>
      <span className="w-1.5 h-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}

const STATUS_BG: Record<string, string> = {
  pass: "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]",
  fail: "bg-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]",
  warn: "bg-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]",
  skip: "bg-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]",
  running: "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]",
  stopped: "bg-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]",
  optional: "bg-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]",
  active: "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]",
  experimental: "bg-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]",
  stable: "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]",
  deprecated: "bg-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]",
  config: "bg-[color-mix(in_oklch,var(--color-primary)_20%,_transparent)]",
};

function Badge({ variant, children }: { variant: string; children: React.ReactNode }) {
  const className = BADGE_VARIANTS[variant] || "viz-badge text-xs px-2 py-0.5 rounded-full text-[var(--color-muted)]";
  return <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${className}`}>{children}</span>;
}

function OverviewTab() {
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

function TestsTab() {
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

function BackendTab() {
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

function ServicesTab({ portConfig }: { portConfig: PortConfig | null }) {
  const coreServices = [
    { name: "FastAPI Backend", port: portConfig?.backend_port ?? 8000, type: "REST + SSE", status: "running", health: "GET /api/health", badge: "service" },
    { name: "Vite + React Frontend", port: portConfig?.frontend_port ?? 5173, type: "SPA + HMR", status: "running", health: "GET /", badge: "ui" },
    { name: "Queue Worker", port: "—", type: "Background", status: "running", health: "Internal", badge: "worker" },
    { name: "Ollama LLM Server", port: portConfig?.ollama_port ?? 11434, type: "Local Inference", status: "running", health: "GET /api/tags", badge: "ai" },
    { name: "Atomic Chat (Qwen GGUF)", port: portConfig?.atomic_chat_port ?? 1337, type: "Chat Fallback", status: "running", health: "GET /health", badge: "ai" },
    { name: "ComfyUI", port: portConfig?.comfyui_port ?? 8188, type: "Optional", status: "optional", health: "GET /system_stats", badge: "ext" },
    { name: "Blender", port: "—", type: "MCP Bridge", status: "optional", health: "MCP stdio", badge: "ext" },
    { name: "Unity Visualizer", port: "—", type: "MCP Bridge", status: "optional", health: "MCP stdio", badge: "ext" },
  ];

  const goSidecars = [
    { name: "Go Dashboard", port: portConfig?.go_dashboard_port ?? 3847, purpose: "SSE + service health", endpoints: ["/metrics", "/health"] },
    { name: "Go Media", port: portConfig?.go_media_port ?? 3848, purpose: "FFmpeg media processing", endpoints: ["/api/media/*", "/health"] },
    { name: "Go Worker", port: portConfig?.go_worker_port ?? 3849, purpose: "Async job + sidecar I/O", endpoints: ["/api/worker/*", "/health"] },
  ];

  const apiRouters = [
    { name: "Audio", prefix: "/api/audio", ops: "~40", endpoints: "upload, list, stems, enhance, remix, files", badge: "api" },
    { name: "Queue", prefix: "/api/jobs", ops: "~25", endpoints: "create, list, stats, cancel, retry, SSE", badge: "api" },
    { name: "Health", prefix: "/api/health", ops: "~15", endpoints: "system, GPU, services, diagnostics", badge: "api" },
    { name: "Remix", prefix: "/api/audio/remix", ops: "~12", endpoints: "sources, probe, preview, build, enhance", badge: "api" },
    { name: "Integrations", prefix: "/api/integrations", ops: "~30", endpoints: "ollama, atomic-chat, ComfyUI, VRAM", badge: "api" },
    { name: "Retrieval", prefix: "/api/retrieval", ops: "3", endpoints: "index, search, status", badge: "api" },
    { name: "Media Library", prefix: "/api/library", ops: "~10", endpoints: "files, collections, tags, favorites", badge: "api" },
    { name: "3D Generation", prefix: "/api/generate-3d", ops: "~8", endpoints: "models, scenes, assets", badge: "api" },
    { name: "Video", prefix: "/api/video", ops: "~12", endpoints: "generation, lipsync, status", badge: "api" },
  ];

  const mcpBridges = [
    { name: "ComfyUI", type: `Port ${portConfig?.comfyui_port ?? 8188} (REST)`, detail: "Workflows: txt2img, wan2.1, LTX, AnimateDiff, LatentSync (lip-sync)", badge: "ext" },
    { name: "Blender", type: "MCP stdio bridge", detail: "bpy scripts: mesh, material, rig, scene", badge: "ext" },
    { name: "Unity", type: "MCP stdio bridge", detail: "Scene creation, GameObject, animation", badge: "ext" },
    { name: "Remotion", type: "MCP stdio bridge", detail: "Composition, render, preview", badge: "ext" },
    { name: "Context Store", type: "Library (not server)", detail: "4 functions: get/set/del/list", badge: "ext" },
  ];

  return (
    <div className="space-y-6">
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Server size={20} /> Core Services (Managed by manage-servers.ps1)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Service</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Port</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Type</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Status</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Health Endpoint</th>
              </tr>
            </thead>
            <tbody>
              {coreServices.map((s) => (
                <tr key={s.name} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant={s.badge}>{s.name}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{s.port}</td>
                  <td className="py-2 px-3 text-muted-foreground">{s.type}</td>
                  <td className="py-2 px-3"><StatusDot status={s.status} /></td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{s.health}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Cpu size={20} /> Go Sidecars (ports from config)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Service</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Port</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Purpose</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Endpoints</th>
              </tr>
            </thead>
            <tbody>
              {goSidecars.map((s) => (
                <tr key={s.name} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant="worker">{s.name}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{s.port}</td>
                  <td className="py-2 px-3 text-muted-foreground">{s.purpose}</td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{s.endpoints.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Network size={20} /> API Surface — 286 Operations</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Router</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Prefix</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Ops</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Key Endpoints</th>
              </tr>
            </thead>
            <tbody>
              {apiRouters.map((r) => (
                <tr key={r.name} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant={r.badge}>{r.name}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{r.prefix}</td>
                  <td className="py-2 px-3 text-muted-foreground">{r.ops}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{r.endpoints}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Zap size={20} /> MCP Bridges (stdio/REST)</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {mcpBridges.map((m) => (
            <Card key={m.name} className="p-4">
              <div className="flex items-center gap-2 mb-2"><Badge variant={m.badge}>{m.name}</Badge></div>
              <div className="text-sm text-muted-foreground mb-1">{m.type}</div>
              <div className="text-xs text-muted-foreground/80">{m.detail}</div>
            </Card>
          ))}
        </div>
      </Card>
    </div>
  );
}

function AudioTab() {
  const stages = [
    { num: 1, badge: "analysis", title: "Analysis", detail: "Essentia (WSL) extracts BPM, beats, sections, loudness. Results cached in SQLite (output/audio/{id}/analysis.json). Tempo probed from drums stem when available." },
    { num: 2, badge: "stems", title: "Stems (Demucs)", detail: "4 stems: vocals, drums, bass, other. HTDemucs 6s model. Output: output/audio/{id}/stems/{stem}.wav. Partial stem sets supported." },
    { num: 3, badge: "remix", title: "Remix / Mashup", detail: "Layer stems from DIFFERENT tracks with per-layer: gain (dB), key shift (semitones), source start bar, lowpass, brightness. Time-stretches to target BPM (drums-probed). Output: output/remixes/{name}/" },
    { num: 4, badge: "enhance", title: "Enhance (Suno Chain)", detail: "Highpass → EQ → Vocal balance → Limiter. POST /api/audio/remix/{name}/enhance (NOT /api/audio/enhance-stems). Target peak -1 dBFS, ceiling -1 dBFS." },
    { num: 5, badge: "visual", title: "Visualize", detail: "Unity MCP / Three.js Studio / LRC Visualizer. Section-aware storyboard from beats. AutoCapture: 360 frames @ 24fps = 15s." },
    { num: 6, badge: "output", title: "Output (Remotion)", detail: "Frame sequence + mastered audio → MP4. output/video/{id}.mp4. GPU encoding optional (NVENC)." },
  ];

  const modules = [
    { name: "audio.py (Core)", badge: "analysis", endpoints: ["POST /api/audio/upload", "GET /api/audio/library", "GET /api/audio/files", "GET /api/audio/analyze/{id}", "GET /api/audio/file/{path}", "GET /api/audio/analysis/{id}"], detail: "Upload, listing, file serving, analysis cache, JSON index" },
    { name: "audio_stems.py (Separation)", badge: "stems", endpoints: ["POST /api/audio/stems/separate", "GET /api/audio/stems/status/{job_id}", "GET /api/audio/stems/download/{job_id}/{stem}"], detail: "Demucs separation job management" },
    { name: "audio_edit.py (Edit/Serve)", badge: "stems", endpoints: ["POST /api/audio/extract", "POST /api/audio/rename", "POST /api/audio/trim", "GET /api/audio/stem-file/{id}/{stem}"], detail: "Extract/rename/trim, stem file serving" },
    { name: "audio_remix.py (Remix)", badge: "remix", endpoints: ["GET /api/audio/remix/sources", "GET /api/audio/remix/probe/{track}", "POST /api/audio/remix/preview", "POST /api/audio/remix/build", "POST /api/audio/remix/{name}/enhance", "GET /api/audio/remix/{name}/file/{which}", "GET /api/audio/remix/list"], detail: "Sources, probe, preview, build, enhance, file serving, listing" },
    { name: "audio_analysis.py (No Routes)", badge: "analysis", endpoints: ["build_analysis_result()", "suggest_remix_layers()", "label_sections()"], detail: "Result builder, suggestions, section labeling — used by other modules" },
  ];

  const behaviors = [
    { behavior: "Tempo detection", detail: "Probed from drums stem when present (not vocals)", implementation: "_pick_analysis_stem() in remix_prompt.py" },
    { behavior: "Key detection", detail: "Chroma flatness 0.978-0.998 → unreliable, must use explicit key_shift_semitones", implementation: "Advisory only in /api/audio/remix/probe" },
    { behavior: "Silent intro handling", detail: "Ad-Nauseam vocals silent 7.06s → preview_recipe warns < −50 dBFS", implementation: "Layer source_start_bar hint in warnings" },
    { behavior: "Remix enhance", detail: "Use POST /api/audio/remix/{name}/enhance — /api/audio/enhance-stems 404s on remixes", implementation: "Different path resolution" },
    { behavior: "Probe caching", detail: "Tempo probes cached in output/remixes/.probes/ (not beside stems)", implementation: "Survives stem regeneration" },
    { behavior: "Stem serving", detail: "GET /api/audio/remix/{name}/file/{which} where which = vocals|drums|bass|other|master", implementation: "Only route serving output/remixes/" },
  ];

  return (
    <div className="space-y-6">
      <div className="space-y-4">
        {stages.map((s) => (
          <Card key={s.num} className="p-4">
            <div className="flex items-start gap-4">
              <div className="w-10 h-10 rounded-full bg-primary/20 flex items-center justify-center text-primary font-bold text-lg flex-shrink-0">{s.num}</div>
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1"><Badge variant={s.badge}>{s.title}</Badge></div>
                <p className="text-sm text-muted-foreground">{s.detail}</p>
              </div>
            </div>
          </Card>
        ))}
      </div>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Settings size={20} /> Audio API Endpoints (4 Modules)</h3>
        <div className="space-y-4">
          {modules.map((m) => (
            <div key={m.name} className="p-4 bg-muted/30 border border-border/50 rounded-lg">
              <div className="flex items-center gap-2 mb-2"><Badge variant={m.badge}>{m.name}</Badge></div>
              <div className="flex flex-wrap gap-1.5 mb-2">
                {m.endpoints.map((e) => <code key={e} className="px-2 py-0.5 bg-muted border border-border rounded text-xs font-mono">{e}</code>)}
              </div>
              <p className="text-xs text-muted-foreground">{m.detail}</p>
            </div>
          ))}
        </div>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Zap size={20} /> Critical Pipeline Behaviors</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Behavior</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Detail</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Implementation</th>
              </tr>
            </thead>
            <tbody>
              {behaviors.map((b) => (
                <tr key={b.behavior} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-medium">{b.behavior}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{b.detail}</td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{b.implementation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

function ModelsTab() {
  const [summary, setSummary] = useState<LocalModelSummaryResponse | null>(null);
  const [models, setModels] = useState<LocalModel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCategory, setSelectedCategory] = useState<string | undefined>(undefined);

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB", "TB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
  };

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, modelsRes] = await Promise.all([
        fetchLocalModelSummary(),
        fetchLocalModels(selectedCategory),
      ]);
      setSummary(sumRes);
      setModels(modelsRes);
    } catch (e) {
      console.error("Failed to load model inventory:", e);
      setError(e instanceof Error ? e.message : "Failed to load model inventory");
    } finally {
      setLoading(false);
    }
  }, [selectedCategory]);

  const categories = useMemo(() => {
    const cats = [...new Set(models.map((m) => m.category))].sort();
    return ["all", ...cats];
  }, [models]);

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold">Local Model Inventory</h2>
          <p className="text-sm text-muted-foreground">
            ComfyUI model files tracked on disk — checkpoints, LoRAs, VAEs,
            embeddings, and other model assets.
          </p>
        </div>
        <div className="flex gap-2">
        <button
          onClick={() => {
            setLoading(true);
            scanLocalModels()
              .then(async () => await fetchData())
              .catch((e) => {
                console.error("Failed to scan models:", e);
                setError(e instanceof Error ? e.message : "Failed to scan models");
              })
              .finally(() => setLoading(false));
          }}
            disabled={loading}
            className="flex items-center gap-2 px-3 py-2 bg-primary text-primary-foreground rounded-md disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium"
          >
            <RefreshCw size={16} />
            <span className="hidden sm:inline">Scan Models</span>
          </button>
          <button
            onClick={() => setSelectedCategory(undefined)}
            className={`px-3 py-2 rounded-md text-sm font-medium border border-transparent ${
              selectedCategory === undefined
                ? "bg-primary text-primary-foreground"
                : "bg-muted text-muted-foreground hover:bg-muted/50"
            }`}
          >
            All Categories
          </button>
          {categories.slice(1).map((cat: string) => (
            <button
              key={cat}
              onClick={() => setSelectedCategory(cat)}
              className={`px-3 py-2 rounded-md text-sm font-medium border border-transparent ${
                selectedCategory === cat
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground hover:bg-muted/50"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {loading && (
        <div className="flex items-center justify-center py-8">
          <Loader2 className="w-6 h-6 animate-spin text-primary" />
          <span className="ml-2 text-sm text-muted-foreground">Scanning model directories…</span>
        </div>
      )}

      {!loading && error && (
        <div className="p-4 viz-glass-accent-2 border border-[color-mix(in_oklch,var(--color-danger)_30%,_transparent)] rounded-lg text-sm text-[var(--color-danger)]">
          {error}
        </div>
      )}

      {!loading && summary && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {summary.categories.map((cat) => (
            <div key={cat.category} className="p-4 bg-muted/50 border border-border/50 rounded-lg">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-sm font-medium">{cat.category}</div>
                  <div className="text-xs text-muted-foreground">{cat.count} model{cat.count === 1 ? "" : "s"}</div>
                </div>
                <div className="text-right">
                  <div className="font-mono text-sm font-bold">{formatBytes(cat.size_bytes)}</div>
                  <div className="text-xs text-muted-foreground">{cat.size_mb} MB</div>
                </div>
              </div>
            </div>
          ))}
          <div className="p-4 bg-primary/10 border border-primary/30 rounded-lg">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-sm font-medium">Total</div>
                <div className="text-xs text-muted-foreground">{summary.categories.reduce((a: number, b: { count: number }) => a + b.count, 0)} models</div>
              </div>
              <div className="text-right">
                <div className="font-mono text-sm font-bold">{formatBytes(summary.total_bytes)}</div>
                <div className="text-xs text-muted-foreground">{summary.total_mb} MB ({summary.total_gb} GB)</div>
              </div>
            </div>
          </div>
        </div>
      )}

      {!loading && summary && models.length > 0 && (
        <div className="mt-6">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border">
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Category</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Name</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Filename</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">LoRA Type</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Trigger Cat.</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Purpose</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Tags</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Trigger Words</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Size</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Format</th>
                  <th className="text-left py-2 px-3 font-medium text-muted-foreground">Base Model</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id} className="border-b border-border/50 hover:bg-muted/50 group">
                    <td className="py-2 px-3 text-sm text-muted-foreground">{m.category}</td>
                    <td className="py-2 px-3 text-sm font-medium">{m.name}</td>
                    <td className="py-2 px-3 text-xs font-mono text-muted-foreground truncate max-w-[200px]">{m.filename}</td>
                    <td className="py-2 px-3 text-xs font-mono text-muted-foreground">{m.lora_type}</td>
                    <td className="py-2 px-3 text-xs font-mono text-muted-foreground">{m.trigger_category}</td>
                    <td className="py-2 px-3 text-sm">{m.purpose}</td>
                    <td className="py-2 px-3">
                      {m.tags.map((tag: string) => (
                        <span key={tag} className="px-2 py-0.5 rounded text-xs font-mono text-muted-foreground bg-muted/40 border border-muted/30">
                          {tag}
                        </span>
                      ))}
                    </td>
                    <td className="py-2 px-3 text-sm">
                      {m.trigger_words.map((tw: string) => (
                        <span key={tw} className="px-2 py-0.5 rounded text-xs font-mono bg-[color-mix(in_oklch,var(--color-primary)_40%,_transparent)] border border-[color-mix(in_oklch,var(--color-primary)_30%,_transparent)] text-[var(--color-primary)]">
                          {tw}
                        </span>
                      ))}
                    </td>
                    <td className="py-2 px-3 text-sm font-mono">{formatBytes(m.size_bytes)}</td>
                    <td className="py-2 px-3 text-xs text-muted-foreground">{m.format}</td>
                    <td className="py-2 px-3 text-xs text-muted-foreground">{m.base_model}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {models.length === 0 && (
            <div className="p-4 bg-muted/30 border border-border/50 rounded-lg text-center">
              <p className="text-sm text-muted-foreground">No models found. Click "Scan Models" to populate the inventory.</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ConfigTab({ portConfig }: { portConfig: PortConfig | null }) {
  const ports = [
    { service: "FastAPI Backend", port: portConfig?.backend_port ?? 8000, key: "backend_port", protocol: "HTTP + SSE", notes: "Primary API, dynamic via manage-servers.ps1", badge: "port" },
    { service: "Vite Frontend", port: portConfig?.frontend_port ?? 5173, key: "frontend_port", protocol: "HTTP + HMR", notes: "Dev server, proxies /api to backend", badge: "port" },
    { service: "WebSocket Events", port: portConfig?.ws_port ?? portConfig?.backend_port ?? 8000, key: "ws_port", protocol: "WS", notes: "Same as backend (SSE fallback)", badge: "port" },
    { service: "Dashboard Events", port: portConfig?.dashboard_port ?? 3847, key: "dashboard_port", protocol: "HTTP + SSE", notes: "events_url, sse_url", badge: "port" },
    { service: "Atomic Chat", port: portConfig?.atomic_chat_port ?? 1337, key: "atomic_chat_port", protocol: "HTTP", notes: "atomic_chat_url, GGUF fallback", badge: "port" },
    { service: "Ollama", port: portConfig?.ollama_port ?? 11434, key: "ollama_port", protocol: "HTTP", notes: "Local inference, embeddings", badge: "port" },
    { service: "ComfyUI", port: portConfig?.comfyui_port ?? 8188, key: "comfyui_port", protocol: "HTTP", notes: "Optional, workflow execution", badge: "port" },
    { service: "Go Dashboard", port: portConfig?.go_dashboard_port ?? 3847, key: "go_dashboard_port", protocol: "HTTP", notes: "Metrics UI", badge: "port" },
    { service: "Go Media", port: portConfig?.go_media_port ?? 3848, key: "go_media_port", protocol: "HTTP", notes: "Media processing", badge: "port" },
    { service: "Go Worker", port: portConfig?.go_worker_port ?? 3849, key: "go_worker_port", protocol: "HTTP", notes: "Job execution", badge: "port" },
    { service: "Go Gateway", port: portConfig?.go_gateway_port ?? 3850, key: "go_gateway_port", protocol: "HTTP", notes: "API gateway", badge: "port" },
    { service: "Go Ports", port: portConfig?.go_ports_port ?? 3851, key: "go_ports_port", protocol: "HTTP", notes: "Port management", badge: "port" },
  ];

  const models = [
    { model: "nomic-embed-text:v1.5", role: "Primary Embedding", size: "~270 MB", dim: 768, status: "active", useCase: "Retrieval indexing, vector search (always resident)", badge: "embed" },
    { model: "embeddinggemma-2:270m", role: "Fallback Embedding", size: "~290 MB", dim: "768 (MRL)", status: "active", useCase: "Auto-fallback if nomic fails, truncatable", badge: "embed" },
    { model: "BAAI/bge-reranker-v2-m3", role: "Cross-Encoder Rerank", size: "568 MB", dim: "—", status: "lazy", useCase: "HF Transformers, cached at huggingface_cache/", badge: "rerank" },
    { model: "gemma4:e2b-it-qat", role: "Vision + Chat", size: "~4 GB", dim: "—", status: "active", useCase: "Vision analysis, tool calling, chat fallback", badge: "chat" },
    { model: "qwen3.5:4b", role: "Atomic Chat (Qwen)", size: "~2.5 GB", dim: "—", status: "active", useCase: `Atomic Chat on port ${portConfig?.atomic_chat_port ?? 1337}, GGUF Q4_K_M`, badge: "chat" },
  ];

  const pythonEnvs = [
    { env: "nma-studio-cuda", path: "D:\\py-envs\\nma-studio-cuda\\", python: "3.11.9", useCase: "Backend, audio, ML, CUDA (DEFAULT)", status: "active" },
    { env: "comfyui-cuda", path: "D:\\py-envs\\comfyui-cuda\\", python: "3.11.9", useCase: "ComfyUI service ONLY", status: "optional" },
    { env: "repo venv", path: "venv\\", python: "3.11.x", useCase: "Fallback / CPU-only", status: "optional" },
    { env: "music-gen", path: "tools/music-gen/.venv\\", python: "3.11.x", useCase: "Music generation (preferred)", status: "optional" },
  ];

  const configFiles = [
    { file: "config/ports.json", purpose: "Dynamic port assignments", loadedBy: "portConfig.ts, manage-servers.ps1" },
    { file: "config/settings.json", purpose: "Service URLs, model IDs, paths", loadedBy: "Backend config.py, Frontend portConfig.ts" },
    { file: "config/tracks.json", purpose: "Track metadata registry", loadedBy: "Audio library, remix sources" },
    { file: ".kilo/kilo.jsonc", purpose: "Kilo agent config (gitignored)", loadedBy: "Kilo Desktop" },
    { file: "opencode.json", purpose: "OpenCode MCP servers", loadedBy: "OpenCode" },
    { file: "~/.cline/mcp.json", purpose: "Cline MCP servers", loadedBy: "Cline (outside repo)" },
  ];

  const [retrievalStatus, setRetrievalStatus] = useState<RetrievalStatus | null>(null);
  const [retrievalLoading, setRetrievalLoading] = useState(true);
  const [retrievalError, setRetrievalError] = useState<string | null>(null);

  const fetchRetrievalStatus = useCallback(async () => {
    setRetrievalLoading(true);
    setRetrievalError(null);
    try {
      const status = await getRetrievalStatus();
      setRetrievalStatus(status);
    } catch (e) {
      console.error("Failed to load retrieval status:", e);
      setRetrievalError(e instanceof Error ? e.message : "Failed to load retrieval status");
    } finally {
      setRetrievalLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchRetrievalStatus();
  }, [fetchRetrievalStatus]);

  return (
    <div className="space-y-6">
      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Settings size={20} /> Port Configuration (config/ports.json)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Service</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Port</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Key</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Protocol</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Notes</th>
              </tr>
            </thead>
            <tbody>
              {ports.map((p) => (
                <tr key={p.service} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3"><Badge variant={p.badge}>{p.service}</Badge></td>
                  <td className="py-2 px-3 font-mono text-sm">{p.port}</td>
                  <td className="py-2 px-3 font-mono text-xs text-muted-foreground">{p.key}</td>
                  <td className="py-2 px-3 text-muted-foreground">{p.protocol}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{p.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground mt-3">Ports assigned dynamically by <code className="bg-muted px-1.5 py-0.5 rounded">scripts/start-services.ps1</code> → written to <code className="bg-muted px-1.5 py-0.5 rounded">config/ports.json</code>. Frontend reads via <code className="bg-muted px-1.5 py-0.5 rounded">portConfig.ts</code>.</p>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Mic2 size={20} /> Ollama Model Registry</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Model</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Role</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Size</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Dim</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Status</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Use Case</th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => (
                <tr key={m.model} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-mono text-sm">{m.model}</td>
                  <td className="py-2 px-3"><Badge variant={m.badge}>{m.role}</Badge></td>
                  <td className="py-2 px-3 text-muted-foreground">{m.size}</td>
                  <td className="py-2 px-3 text-muted-foreground">{m.dim}</td>
                  <td className="py-2 px-3"><StatusDot status={m.status} /></td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{m.useCase}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold flex items-center gap-2"><Database size={20} /> Retrieval / Embedding Subsystem</h3>
          <button
            onClick={() => void fetchRetrievalStatus()}
            disabled={retrievalLoading}
            className="flex items-center gap-1 px-2 py-1.5 text-xs font-medium border rounded-md hover:bg-muted/50 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {retrievalLoading ? <Loader2 size={14} className="animate-spin mr-1" /> : <RefreshCw size={14} />}
            {retrievalLoading ? "Loading…" : "Refresh"}
          </button>
        </div>
        {retrievalLoading && (
          <div className="flex flex-col items-center justify-center py-8 text-muted-foreground">
            <Loader2 size={20} className="animate-spin mb-2" />
            <span className="text-sm">Loading retrieval status…</span>
          </div>
        )}
        {retrievalError && (
          <div className="p-3 viz-glass-accent-2 border border-[color-mix(in_oklch,var(--color-danger)_30%,_transparent)] rounded-lg text-sm text-[var(--color-danger)]">
            Failed to load retrieval status: {retrievalError}
          </div>
        )}
        {retrievalStatus && (
          <div className="space-y-3">
            {/* Health summary badge */}
            <div className={`
              p-3 rounded-lg border
              ${retrievalStatus.built && retrievalStatus.embedding_model_available
                ? "bg-[color-mix(in_oklch,var(--color-success)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-success)_50%,_transparent)]"
                : retrievalStatus.built
                  ? "bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-warning)_50%,_transparent)]"
                  : "bg-[color-mix(in_oklch,var(--color-danger)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-danger)_50%,_transparent)]"}
            `}>
              <div className="flex items-center gap-2">
                <StatusDot status={
                  retrievalStatus.built && retrievalStatus.embedding_model_available ? "active"
                    : retrievalStatus.built ? "warn"
                    : "stopped"
                } />
                <span className="text-xs font-semibold">
                  {retrievalStatus.built && retrievalStatus.embedding_model_available ? "Healthy"
                    : retrievalStatus.built ? "Degraded (BM25-only)"
                    : "Not indexed"}
                </span>
                <span className="ml-auto text-xs text-muted-foreground font-mono">
                  Updated {new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                </span>
              </div>
              {retrievalStatus.built && !retrievalStatus.embedding_model_available && (
                <p className="text-[10px] text-[var(--color-warning)] mt-1">
                  Vector search unavailable — install `{retrievalStatus.embedding_model}` via Ollama for semantic results.
                </p>
              )}
              {!retrievalStatus.built && (
                <p className="text-[10px] text-[var(--color-danger)] mt-1">
                  Index not built. Run <code className="bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)] px-1">POST /api/retrieval/index</code> to index the docs corpus.
                </p>
              )}
            </div>

            {/* System health status dots */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Index built</div>
                <div className="flex items-center gap-1.5 mt-1"><StatusDot status={retrievalStatus.built ? "active" : "stopped"} /><span className="text-xs font-mono">{retrievalStatus.built ? "Yes" : "No"}</span></div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Embedding model available</div>
                <div className="flex items-center gap-1.5 mt-1"><StatusDot status={retrievalStatus.embedding_model_available ? "active" : "stopped"} /><span className="text-xs font-mono">{retrievalStatus.embedding_model_available ? "Yes" : "No"}</span></div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Reranker loaded</div>
                <div className="flex items-center gap-1.5 mt-1"><StatusDot status={retrievalStatus.reranker_loaded ? "active" : "stopped"} /><span className="text-xs font-mono">{retrievalStatus.reranker_loaded ? "Yes" : "No"}</span></div>
              </div>
            </div>

            {/* Index details */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Chunks indexed</div>
                <div className="text-lg font-mono font-bold mt-1">{retrievalStatus.chunk_count}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Documents</div>
                <div className="text-lg font-mono font-bold mt-1">{retrievalStatus.doc_count}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground">Ollama models</div>
                <div className="text-lg font-mono font-bold mt-1">{retrievalStatus.models_available.length}</div>
              </div>
            </div>

            {/* Model details */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground mb-1">Embedding model</div>
                <div className="text-xs text-muted-foreground font-mono break-all">{retrievalStatus.embedding_model}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground mb-1">Available embedding models</div>
                <div className="text-xs text-muted-foreground font-mono break-all">{retrievalStatus.embedding_models_available.join(", ") || "none"}</div>
              </div>
              <div className="p-3 bg-muted/30 border border-border/50 rounded-lg">
                <div className="text-xs font-medium text-muted-foreground mb-1">Rerank model</div>
                <div className="text-xs text-muted-foreground font-mono break-all">{retrievalStatus.rerank_model}</div>
              </div>
            </div>
          </div>
        )}
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><Cpu size={20} /> Python Environments</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Environment</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Path</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Python</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Use Case</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Status</th>
              </tr>
            </thead>
            <tbody>
              {pythonEnvs.map((e) => (
                <tr key={e.env} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-medium">{e.env}</td>
                  <td className="py-2 px-3 font-mono text-xs">{e.path}</td>
                  <td className="py-2 px-3 text-muted-foreground">{e.python}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{e.useCase}</td>
                  <td className="py-2 px-3"><StatusDot status={e.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted-foreground mt-3">Selection verified by <code className="bg-muted px-1.5 py-0.5 rounded">tools/run-gates.py</code> probing with real <code className="bg-muted px-1.5 py-0.5 rounded">ruff</code> + <code className="bg-muted px-1.5 py-0.5 rounded">pytest tmp_path</code> runs. Cached in <code className="bg-muted px-1.5 py-0.5 rounded">%TEMP%\\nma-studio-python-choice.json</code> (TTL 15min).</p>
      </Card>

      <Card>
        <h3 className="font-semibold mb-4 flex items-center gap-2"><FileText size={20} /> Key Config Files</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">File</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Purpose</th>
                <th className="text-left py-2 px-3 font-medium text-muted-foreground">Loaded By</th>
              </tr>
            </thead>
            <tbody>
              {configFiles.map((c) => (
                <tr key={c.file} className="border-b border-border/50 hover:bg-muted/50">
                  <td className="py-2 px-3 font-mono text-sm">{c.file}</td>
                  <td className="py-2 px-3 text-muted-foreground">{c.purpose}</td>
                  <td className="py-2 px-3 text-sm text-muted-foreground">{c.loadedBy}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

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

function TestAnalyticsTab() {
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

function AdminNavCard({ item, isActive }: { item: AdminNavItem; isActive?: boolean }) {
  const categoryColors: Record<string, string> = {
    core: "border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] bg-[color-mix(in_oklch,var(--color-primary)_10%,_transparent)]",
    monitoring: "border-[color-mix(in_oklch,var(--color-warning)_45%,_transparent)] bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)]",
    data: "border-[color-mix(in_oklch,var(--color-success)_45%,_transparent)] bg-[color-mix(in_oklch,var(--color-success)_10%,_transparent)]",
    docs: "border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] bg-[color-mix(in_oklch,var(--color-primary)_10%,_transparent)]",
  };
  
  const borderColor = categoryColors[item.category] || "border-border";
  
  return (
    <NavLink
      to={item.path}
      className={`flex items-stretch gap-4 p-4 rounded-xl border transition-all hover:shadow-lg ${
        isActive 
          ? "border-primary/50 bg-primary/5 ring-2 ring-primary/20" 
          : borderColor
      }`}
      aria-current={isActive ? "page" : undefined}
    >
      <div className={`flex-shrink-0 self-start w-12 h-12 rounded-xl flex items-center justify-center ${isActive ? "bg-primary/20 text-primary" : "bg-muted/50 text-muted-foreground"}`}>
        {item.icon}
      </div>
      <div className="flex-1 min-w-0 flex flex-col">
        <div className="flex items-center gap-2 mb-1">
          <span className="font-semibold text-base">{item.label}</span>
          {item.badge && (
            <Badge variant={item.category}>{item.badge}</Badge>
          )}
        </div>
        <p className="text-sm text-muted-foreground line-clamp-2">{item.description}</p>
        <div className="flex items-center gap-2 mt-auto pt-2 text-xs text-muted-foreground/70">
          <span className="font-mono bg-muted px-1.5 py-0.5 rounded">{item.path}</span>
          <ChevronRight size={12} className="text-muted-foreground/50" />
        </div>
      </div>
      <ChevronRight size={20} className="text-muted-foreground/50 flex-shrink-0" />
    </NavLink>
  );
}

function AdminHub() {
  const location = useLocation();
  
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-6 pb-4 border-b border-border">
        <div>
          <h1 className="text-2xl font-bold">Admin Dashboard</h1>
          <p className="text-muted-foreground text-sm">Central hub for system administration, monitoring, data, and documentation</p>
        </div>
        <Keyboard
          className="text-muted-foreground hover:text-foreground cursor-pointer p-2 rounded-lg hover:bg-muted transition-colors"
          size={18}
          onClick={() => window.dispatchEvent(new CustomEvent("cmd-palette-open"))}
          aria-label="Open Command Palette"
        />
      </div>

      {/* Category Legend */}
      <div className="flex flex-wrap gap-2 text-xs text-[var(--color-muted)]">
        <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[color-mix(in_oklch,var(--color-primary)_10%,_transparent)] text-[var(--color-primary)] border border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]">
          <span className="w-2 h-2 rounded-full bg-[var(--color-primary)]"></span> Core
        </span>
        <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)] text-[var(--color-warning)] border border-[color-mix(in_oklch,var(--color-warning)_45%,_transparent)]">
          <span className="w-2 h-2 rounded-full bg-[var(--color-warning)]"></span> Monitoring
        </span>
        <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[color-mix(in_oklch,var(--color-success)_10%,_transparent)] text-[var(--color-success)] border border-[color-mix(in_oklch,var(--color-success)_45%,_transparent)]">
          <span className="w-2 h-2 rounded-full bg-[var(--color-success)]"></span> Data
        </span>
        <span className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[color-mix(in_oklch,var(--color-primary)_10%,_transparent)] text-[var(--color-primary)] border border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)]">
          <span className="w-2 h-2 rounded-full bg-[var(--color-primary)]"></span> Docs
        </span>
      </div>

      {/* Admin Navigation Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {ADMIN_NAV.map((item) => (
          <AdminNavCard key={item.id} item={item} isActive={location.pathname === item.path || (item.path !== "/system" && location.pathname.startsWith(item.path))} />
        ))}
      </div>


    </div>
  );
}

export function AdminDashboard() {
  const [activeTab, setActiveTab] = useState("overview");
  const [filter, setFilter] = useState("");
  const [searchParams, setSearchParams] = useSearchParams();
  const [portConfig, setPortConfig] = useState<PortConfig | null>(null);

  // Load the resolved ports from config/ports.json (via the backend) so the
  // Services and Config tabs never show stale hardcoded values.
  useEffect(() => {
    let cancelled = false;
    fetchPortConfig()
      .then((cfg) => { if (!cancelled) setPortConfig(cfg); })
      .catch(() => { /* keep null; tabs fall back to static defaults */ });
    return () => { cancelled = true; };
  }, []);

  // Sync activeTab with query param
  useEffect(() => {
    const tab = searchParams.get("tab");
    if (tab && TABS.some(t => t.id === tab)) {
      setActiveTab(tab);
    }
  }, [searchParams]);

  const handleTabChange = (tabId: string) => {
    setActiveTab(tabId);
    setSearchParams({ tab: tabId });
  };

  const filteredTabs = useMemo(() => {
    if (!filter) return TABS;
    const terms = filter.toLowerCase().split(/\s+/).filter(Boolean);
    return TABS.filter((t) => terms.every((term) => t.label.toLowerCase().includes(term) || t.keywords.toLowerCase().includes(term)));
  }, [filter]);

  const isHubView = !searchParams.has("tab");

  return (
    <div className="h-full flex flex-col min-w-0">
      {/* Header (tab view only; the hub view carries its own header) */}
      {!isHubView && (
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6 pb-4 border-b border-border min-w-0">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold truncate">Admin Dashboard</h1>
          <p className="text-muted-foreground text-sm">System health, test results, service architecture, audio pipeline, and configuration</p>
        </div>
        <div className="flex items-center gap-3 flex-wrap w-full sm:w-auto">
          <div className="relative flex-1 min-w-[200px]">
            <Filter className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" size={16} />
            <input
              type="text"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter tabs…"
              className="pl-10 pr-4 py-2 bg-muted border border-border rounded-lg text-sm w-full focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>
        </div>
      </div>
      )}

      {/* Hub View - Show when no tab selected */}
      {isHubView && <AdminHub />}

      {/* Tab Navigation - Show when tab selected */}
      {!isHubView && (
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4 pb-1 border-b border-border min-w-0">
          <NavLink to="/system/admin" className="flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors whitespace-nowrap flex-shrink-0">
            <ChevronLeft size={16} />
            <span className="hidden sm:inline">Back to Hub</span>
          </NavLink>
          <div className="flex items-center gap-3 w-full min-w-0">
            <div className="flex gap-1 overflow-x-auto pb-1 mx-0 px-0 whitespace-nowrap flex-wrap sm:flex-nowrap">
              {filteredTabs.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => handleTabChange(tab.id)}
                  className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-t-lg text-xs font-medium transition-colors whitespace-nowrap flex-shrink-0 ${
                    activeTab === tab.id
                      ? "bg-primary text-primary-foreground border-b-2 border-primary -mb-px"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                  }`}
                >
                  {tab.icon}
                  <span className="hidden xs:inline">{tab.label}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto">
        {isHubView ? null : (
          <>
            {activeTab === "overview" && <OverviewTab />}
            {activeTab === "tests" && <TestsTab />}
            {activeTab === "test-analytics" && <TestAnalyticsTab />}
            {activeTab === "backend" && <BackendTab />}
            {activeTab === "services" && <ServicesTab portConfig={portConfig} />}
            {activeTab === "audio" && <AudioTab />}
            {activeTab === "config" && <ConfigTab portConfig={portConfig} />}
            {activeTab === "models" && <ModelsTab />}
          </>
        )}
      </div>
    </div>
  );
}