/**
 * Shared UI components for the AdminDashboard feature.
 * Extracted from AdminDashboard.tsx to allow tab components to live in
 * their own files without circular imports.
 */

import type React from "react";

import { NavLink } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import type { AdminNavItem } from "./adminTypes";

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

export function StatusDot({ status }: { status: string }) {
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

export function Badge({ variant, children }: { variant: string; children: React.ReactNode }) {
  const className = BADGE_VARIANTS[variant] || "viz-badge text-xs px-2 py-0.5 rounded-full text-[var(--color-muted)]";
  return <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${className}`}>{children}</span>;
}

export function AdminNavCard({ item, isActive }: { item: AdminNavItem; isActive?: boolean }) {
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
