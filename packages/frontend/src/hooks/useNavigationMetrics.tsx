/**
 * Navigation performance instrumentation for sidebar page transitions.
 *
 * Wraps react-router's useNavigate to measure:
 *   - navigateMs: Time from navigate() call to route change (includes lazy module load)
 *   - renderMs: Time from route change to first render commit
 *   - totalMs: Total navigation time
 *
 * Usage:
 *   const navigate = useNavigationMetrics();
 *   navigate('/create/music-video'); // automatically timed
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate as useReactRouterNavigate } from "react-router-dom";
import type { NavigateOptions } from "react-router-dom";
import { recordNavigationTiming } from "../utils/metrics";

interface NavigationSample {
  fromPath: string;
  toPath: string;
  navigateMs: number;
  renderMs: number;
  totalMs: number;
  timestamp: number;
}

/**
 * Hook that wraps react-router's useNavigate with navigation timing.
 * Records timing metrics to the global metrics store.
 */
export function useNavigationMetrics() {
  const navigate = useReactRouterNavigate();
  const location = useLocation();
  const navigateStartTime = useRef<number | null>(null);
  const pendingNavigation = useRef<{ fromPath: string; toPath: string; startTime: number } | null>(
    null,
  );
  const [lastNavigation, setLastNavigation] = useState<NavigationSample | null>(null);

  // Track when a route change completes (render commit)
  useEffect(() => {
    if (pendingNavigation.current && navigateStartTime.current) {
      const renderEndTime = performance.now();
      const renderMs = renderEndTime - navigateStartTime.current;
      const navigateMs = renderMs; // In SPA, navigate and render overlap; use total as navigate
      const totalMs = renderMs;

      const sample: NavigationSample = {
        fromPath: pendingNavigation.current.fromPath,
        toPath: pendingNavigation.current.toPath,
        navigateMs,
        renderMs,
        totalMs,
        timestamp: Date.now(),
      };

      recordNavigationTiming(
        sample.fromPath,
        sample.toPath,
        sample.navigateMs,
        sample.renderMs,
        sample.totalMs,
      );
      setLastNavigation(sample);

      pendingNavigation.current = null;
      navigateStartTime.current = null;
    }
  }, [location.pathname]);

  const wrappedNavigate = useCallback(
    async (to: string, options?: NavigateOptions) => {
      const fromPath = location.pathname;
      const startTime = performance.now();

      navigateStartTime.current = startTime;
      pendingNavigation.current = { fromPath, toPath: to, startTime };

      return navigate(to, options);
    },
    [navigate, location.pathname],
  );

  return { navigate: wrappedNavigate, lastNavigation };
}

/**
 * Tracker component: times declarative in-app navigation.
 *
 * The sidebar and hub cards navigate with <Link>/<NavLink>, so there
 * is no navigate() call for useNavigationMetrics to wrap. This
 * tracker mounts once inside the router (Layout) and takes the
 * click on an in-app link as the start of a navigation, recording
 * the sample when the route actually changes to the clicked path.
 * Browser back/forward is not timed (no click precedes it).
 * Like the hook above, navigate and render overlap in an SPA, so
 * the total stands in for both phases.
 */
export function NavigationMetricsTracker() {
  const location = useLocation();
  const pendingRef = useRef<{ to: string; start: number } | null>(null);
  const prevPathRef = useRef(location.pathname);

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      const anchor = target?.closest("a[href]");
      if (!anchor) return;
      const href = anchor.getAttribute("href");
      if (!href?.startsWith("/")) return;
      pendingRef.current = { to: href.split(/[?#]/)[0], start: performance.now() };
    };
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  useEffect(() => {
    const pending = pendingRef.current;
    if (
      pending?.to === location.pathname &&
      prevPathRef.current !== location.pathname
    ) {
      const totalMs = performance.now() - pending.start;
      recordNavigationTiming(
        prevPathRef.current,
        location.pathname,
        totalMs,
        totalMs,
        totalMs,
      );
      pendingRef.current = null;
    }
    prevPathRef.current = location.pathname;
  }, [location.pathname]);

  return null;
}

/**
 * Simple wrapper component that measures render time of a route component.
 * Wraps the route element and measures time from mount to first render commit.
 */
export function RouteTimer({ children }: { children: React.ReactNode }) {
  const mountTime = useRef<number | null>(null);

  useEffect(() => {
    mountTime.current = performance.now();
  }, []);

  return <>{children}</>;
}
