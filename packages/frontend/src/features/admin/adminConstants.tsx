/**
 * Shared constants for the AdminDashboard feature.
 * Extracted from AdminDashboard.tsx to avoid circular imports when
 * tab components live in their own files.
 */

import type { DashboardTab, AdminNavItem } from "./adminTypes";
import {
  BarChart3, TestTube, Server, Mic2, Music, Settings, Database,
  Home, Monitor, Activity, ListOrdered, Cpu, Zap, FileText, Rocket,
} from "lucide-react";

export const TABS: DashboardTab[] = [
  { id: "overview", label: "Overview", icon: <BarChart3 size={18} />, keywords: "overview summary stats" },
  { id: "tests", label: "Test Results", icon: <TestTube size={18} />, keywords: "tests playwright pytest results" },
  { id: "test-analytics", label: "Test Analytics", icon: <BarChart3 size={18} />, keywords: "test history trends version checkpoints" },
  { id: "backend", label: "Backend Tests", icon: <Server size={18} />, keywords: "backend pytest python coverage" },
  { id: "services", label: "Services", icon: <Mic2 size={18} />, keywords: "services ports architecture mcp" },
  { id: "audio", label: "Audio Pipeline", icon: <Music size={18} />, keywords: "audio stems remix enhance visualize" },
  { id: "config", label: "Config & Ports", icon: <Settings size={18} />, keywords: "config ports models environments" },
  { id: "models", label: "Model Sizes", icon: <Database size={18} />, keywords: "models lora checkpoint vae size vram" },
];

export const ADMIN_NAV: AdminNavItem[] = [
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
