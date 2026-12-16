import type React from "react";
import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { CommandPalette } from "./CommandPalette";
import { ShortcutsCheatsheet } from "./ShortcutsCheatsheet";
import { useGlobalShortcuts } from "../../hooks/useKeyboardShortcuts";
import { startAutoRefresh, stopAutoRefresh } from "../../state/jobStore";
import { useUIStore } from "../../state/uiStore";
import { useNsfwStore } from "../../state/nsfwStore";
import { useHealthStore } from "../../state/healthStore";
import { useJobStore } from "../../state/jobStore";
import { connectNotificationSSE, disconnectNotificationSSE } from "../../state/notificationStore";
import { NotificationBell } from "../notifications/NotificationBell";
import { ConnectionStatusDot } from "../notifications/ConnectionStatusDot";
import { Presence } from "../../features/presence/Presence";
import { NavigationMetricsTracker } from "../../hooks/useNavigationMetrics";
import pkg from "../../../package.json";

interface LayoutProps {
  children: React.ReactNode;
}

// Single source of truth: package.json version (bumped per release).
const APP_VERSION = pkg.version;
const COPYRIGHT = "Diamond Star Enterprises LLC";

// Expose stores on window for test harnesses / debug tooling.
import { sseService } from "../../services/sseService";

declare global {
  interface Window {
    __healthStore?: typeof useHealthStore;
    __jobStore?: typeof useJobStore;
    __sseService?: SSEServiceLike;
  }
}

interface SSEServiceLike {
  feedMessage: (message: Record<string, unknown>) => void;
}

export function Layout({ children }: LayoutProps) {
  const navigate = useNavigate();
  const [cmdPaletteOpen, setCmdPaletteOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);

  // Global keyboard shortcuts (Ctrl+Shift+K command palette, Ctrl+D dashboard, etc.)
  // owned by the shell so they work from every route — previously only the
  // Admin Dashboard registered them.
  useGlobalShortcuts((path) => {
    void navigate(path);
  });

  useEffect(() => {
    // Expose stores + SSE service for test harnesses that read state /
    // dispatch events without React rendering.
    (window as Window).__healthStore = useHealthStore;
    (window as Window).__jobStore = useJobStore;
    (window as Window).__sseService = sseService;

    startAutoRefresh();
    // Visibility gate for NSFW-flagged media. Loaded once at the shell so the
    // nav entry and the /nsfw route agree without each fetching settings.
    void useNsfwStore.getState().load();
    // Centralize SSE: connect once here so the EventSource is not
    // opened/closed by every mount/unmount of Sidebar/Queue/etc.
    useHealthStore.getState().connectSSE();
    useJobStore.getState().connectSSE();
    connectNotificationSSE();

    // Command palette toggle (Ctrl+Shift+K dispatches this event).
    const handler = (e: CustomEvent) => {
      if (e.type === "cmd-palette-open") {
        setCmdPaletteOpen(true);
      }
      if (e.type === "cmd-shortcuts-open") {
        setShortcutsOpen(true);
      }
    };
    window.addEventListener("cmd-palette-open", handler as EventListener);
    return () => {
      stopAutoRefresh();
      useHealthStore.getState().disconnectSSE();
      useJobStore.getState().disconnectSSE();
      disconnectNotificationSSE();
      window.removeEventListener("cmd-palette-open", handler as EventListener);
    };
  }, [navigate]);
  const { focusMode } = useUIStore();
  const { pathname } = useLocation();
  const roomRoute = pathname === "/room" || pathname.startsWith("/room/");

  return (
    <div className={`layout-root${focusMode ? " layout-focus-mode" : ""}${roomRoute ? " room-route" : ""}`}>
      <NavigationMetricsTracker />
      <Sidebar />
      <div className="layout-content">
        <div className="layout-topbar viz-glass-raised">
          <div className="flex items-center gap-1 rounded-lg border border-border/50 bg-card/30 px-2 py-1">
            <ConnectionStatusDot />
            <NotificationBell />
          </div>
          <Presence />
        </div>
        <main className="layout-main">{children}</main>
        <footer className="layout-footer">
          <span className="layout-footer-version">V{APP_VERSION}</span>
          <Link to="/about" className="layout-footer-copyright hover:text-foreground transition-colors">
            © 2025–2027 {COPYRIGHT}
          </Link>
        </footer>
      </div>
      <CommandPalette isOpen={cmdPaletteOpen} onClose={() => setCmdPaletteOpen(false)} />
      <ShortcutsCheatsheet isOpen={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
    </div>
  );
}
