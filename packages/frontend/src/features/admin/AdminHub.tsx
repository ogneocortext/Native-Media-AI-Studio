/**
 * AdminHub — Admin dashboard landing page showing nav cards grouped by category.
 *
 * Extracted from AdminDashboard.tsx to reduce its size.
 */

import { useLocation } from "react-router-dom";
import { Keyboard } from "lucide-react";
import { AdminNavCard } from "./adminUI";
import { ADMIN_NAV } from "./adminConstants";

export function AdminHub() {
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
