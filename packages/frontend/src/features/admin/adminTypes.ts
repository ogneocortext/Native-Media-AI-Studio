/**
 * Shared types for the AdminDashboard feature.
 * Extracted from AdminDashboard.tsx to avoid circular imports when
 * tab components live in their own files.
 */

import type React from "react";

export interface DashboardTab {
  id: string;
  label: string;
  icon: React.ReactNode;
  keywords: string;
}


// Admin navigation items for the hub
export interface AdminNavItem {
  id: string;
  label: string;
  description: string;
  path: string;
  icon: React.ReactNode;
  category: "core" | "monitoring" | "data" | "docs";
  badge?: string;
  external?: boolean;
}

