/**
 * Zustand store for health state management.
 * Provides real-time health updates via SSE (Server-Sent Events).
 * Also centralizes granular health polling so components don't run
 * competing intervals.
 */

import { create } from "zustand";
import { fetchPortConfig } from "../services/portConfig";
import type { AggregateHealth, AdapterHealth, SystemHealth, ServiceStatus, FFmpegBinaryStatus } from "../services/api";
import {
  healthCheck,
  getSystemHealth,
  getServiceStatus,
  getGPUSnapshot,
  getGPUProcesses,
  getFFmpegStatus,
  getLoadedModels,
  getComfyUIStatus,
  getVRAMStatus,
  startComfyUI,
  stopComfyUI,
  restartComfyUI,
  getSettings,
  updateSettings,
  type ComfyUIStatus,
  type VRAMStatus,
} from "../services/api";
import { sseService } from "../services/sseService";
import { showToast } from "../utils/toast";
import { startVisibleInterval } from "../utils/visibleInterval";

interface GranularHealthData {
  gpu: {
    snapshot: Awaited<ReturnType<typeof getGPUSnapshot>> | null;
    processes: Awaited<ReturnType<typeof getGPUProcesses>>;
    error: string | null;
  };
  ffmpeg: Awaited<ReturnType<typeof getFFmpegStatus>> | null;
  ollamaModels: Awaited<ReturnType<typeof getLoadedModels>> | null;
  comfyui: ComfyUIStatus | null;
  vram: VRAMStatus["vram"] | null;
  manager: VRAMStatus["manager"] | null;
}

interface HealthState {
  backend: "online" | "offline";
  overall: "healthy" | "degraded" | "unhealthy";
  adapters: Record<string, AdapterHealth>;
  systemHealth: SystemHealth | null;
  serviceStatus: ServiceStatus | null;
  lastUpdated: Date | null;
  isLoading: boolean;
  error: string | null;
  sseConnected: boolean;
  granular: GranularHealthData;
  comfyuiLoading: boolean;
  comfyuiAction: string | null;
  ffmpegBinary: FFmpegBinaryStatus | null;
  ffprobeBinary: FFmpegBinaryStatus | null;
  /**
   * Compact Go-sidecar summary published by GoServicesCard (T-PLT-84) so
   * the Health banner can roll sidecar state up without owning the
   * card's fetch. Null until the card's first check lands.
   */
  goServiceSummary: { inUseDown: string[]; optionalDown: number } | null;
  setGoServiceSummary: (summary: { inUseDown: string[]; optionalDown: number }) => void;

  // Actions
  setHealth: (health: AggregateHealth) => void;
  fetchHealth: () => Promise<void>;
  fetchSystemStatus: () => Promise<void>;
  refreshAll: () => Promise<void>;
  connectSSE: () => void;
  disconnectSSE: () => void;
  fetchGPUData: () => Promise<void>;
  fetchFFmpegData: () => Promise<void>;
  fetchOllamaModels: () => Promise<void>;
  fetchComfyUIStatus: () => Promise<void>;
  fetchVRAMStatus: () => Promise<Record<string, unknown> | null>;
  startComfyUI: (port?: number) => Promise<void>;
  stopComfyUI: () => Promise<void>;
  restartComfyUI: (port?: number) => Promise<void>;
}

// SSE subscriptions installed by connectSSE (released on disconnect).
let healthSubscriptions: {
  unsubMessage: () => void;
  unsubState: () => void;
} | null = null;

const EMPTY_GRANULAR: GranularHealthData = {
  gpu: { snapshot: null, processes: { processes: [], count: 0 }, error: null },
  ffmpeg: null,
  ollamaModels: null,
  comfyui: null,
  vram: null,
  manager: null,
};

/**
 * First truthy candidate, preserving `a || b || fallback` semantics
 * (empty strings and other falsy values fall through, unlike `??`).
 */
function firstTruthy<T>(...candidates: (T | undefined)[]): T | undefined {
  for (const candidate of candidates) {
    if (candidate) return candidate;
  }
  return undefined;
}

/**
 * Sync the `atomic_chat_enabled` setting with ComfyUI lifecycle.
 * When ComfyUI starts, Atomic Chat is disabled to free GPU VRAM.
 * When ComfyUI stops, Atomic Chat is re-enabled.
 * Best-effort: failures are silently ignored so ComfyUI lifecycle is not blocked.
 */
async function syncAtomicChat(enable: boolean): Promise<void> {
  try {
    const current = await getSettings();
    if (current.atomic_chat_enabled === enable) return; // no change needed
    await updateSettings({ atomic_chat_enabled: enable });
    showToast(
      enable
        ? "Atomic Chat re-enabled — ComfyUI stopped, GPU resources freed"
        : "Atomic Chat disabled — ComfyUI started, reserving GPU resources",
      {
        type: "info",
        duration: 6000,
        key: `atomic-chat-${enable ? "enabled" : "disabled"}`,
      },
    );
  } catch {
    // Silently fail — settings sync is best-effort
  }
}

export const useHealthStore = create<HealthState>((set, get) => ({
  backend: "offline",
  overall: "unhealthy",
  adapters: {},
  systemHealth: null,
  serviceStatus: null,
  lastUpdated: null,
  isLoading: false,
  error: null,
  sseConnected: false,
  granular: EMPTY_GRANULAR,
  comfyuiLoading: false,
  comfyuiAction: null,
  ffmpegBinary: null,
  ffprobeBinary: null,
  goServiceSummary: null,

  setGoServiceSummary: (summary) => {
    const current = get().goServiceSummary;
    if (
      current?.optionalDown === summary.optionalDown &&
      current.inUseDown.length === summary.inUseDown.length &&
      current.inUseDown.every((name, i) => name === summary.inUseDown[i])
    ) {
      return; // unchanged — don't churn subscribers every poll
    }
    set({ goServiceSummary: summary });
  },

  setHealth: (health: AggregateHealth) => {
    set({
      backend: health.backend,
      overall: health.overall,
      adapters: health.adapters,
      lastUpdated: new Date(),
      error: null,
      ...(health.ffmpeg !== undefined ? { ffmpegBinary: health.ffmpeg } : {}),
      ...(health.ffprobe !== undefined ? { ffprobeBinary: health.ffprobe } : {}),
    });
  },

  fetchHealth: async () => {
    set({ isLoading: true, error: null });

    try {
      await fetchPortConfig();
      const health = await healthCheck();
      get().setHealth(health);
    } catch (error) {
      set({
        backend: "offline",
        overall: "unhealthy",
        error: error instanceof Error ? error.message : "Health check failed",
      });
    } finally {
      set({ isLoading: false });
    }
  },

  fetchSystemStatus: async () => {
    set({ isLoading: true, error: null });

    try {
      await fetchPortConfig();

      // Use timeouts so one slow endpoint doesn't block the whole page.
      // We allow up to 30s for each health slice; a partial result is better than a frozen UI.
      const systemHealthPromise = getSystemHealth().catch((err) => {
        console.warn("System health fetch failed:", err);
        return null;
      });
      const serviceStatusPromise = getServiceStatus().catch((err) => {
        console.warn("Service status fetch failed:", err);
        return null;
      });

      const [systemHealth, serviceStatus] = await Promise.all([
        systemHealthPromise,
        serviceStatusPromise,
      ]);

      const hasPartialData = systemHealth ?? serviceStatus;
      const hasErrors = !systemHealth || !serviceStatus;

      set({
        ...(systemHealth ? { systemHealth } : {}),
        ...(serviceStatus ? { serviceStatus } : {}),
        ...(hasPartialData ? { lastUpdated: new Date() } : {}),
        error: hasErrors
          ? hasPartialData
            ? "Some health data could not be loaded"
            : "Failed to fetch health data"
          : null,
      });
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to fetch health",
      });
    } finally {
      set({ isLoading: false });
    }
  },

  refreshAll: async () => {
    await Promise.all([get().fetchHealth(), get().fetchSystemStatus()]);
  },

  connectSSE: () => {
    // Guard: prevent double-subscription if called multiple times
    if (healthSubscriptions) return;
    const unsubMessage = sseService.subscribe((message) => {
      // Handle health change events
      if (message.type === "system.health_changed" || message.event === "health_changed") {
        const healthData = (message.data ?? message) as Record<string, unknown>;

        const health: AggregateHealth = {
          backend:
            firstTruthy<"online" | "offline">(
              healthData.backend as "online" | "offline" | undefined,
              healthData.status as "online" | "offline" | undefined,
            ) ?? "offline",
          overall:
            firstTruthy<AggregateHealth["overall"]>(
              healthData.overall as AggregateHealth["overall"] | undefined,
              healthData.status as AggregateHealth["overall"] | undefined,
            ) ?? "unhealthy",
          adapters: (healthData.adapters as Record<string, AdapterHealth> | undefined) ?? {},
          timestamp: (healthData.timestamp as string | undefined) ?? new Date().toISOString(),
          ffmpeg: (healthData.ffmpeg as FFmpegBinaryStatus | undefined),
          ffprobe: (healthData.ffprobe as FFmpegBinaryStatus | undefined),
        };

        get().setHealth(health);
      }
    });
    const unsubState = sseService.onStateChange((connected) => {
      set({ sseConnected: connected });
    });

    healthSubscriptions = { unsubMessage, unsubState };
    sseService.connect();
    set({ sseConnected: sseService.connected });
  },

  disconnectSSE: () => {
    healthSubscriptions?.unsubMessage();
    healthSubscriptions?.unsubState();
    healthSubscriptions = null;
    sseService.disconnect();
    set({ sseConnected: false });
  },

  // Granular data fetchers (centralized so components don't compete;
  // coalesced so overlapping card intervals can't double-hit endpoints)
  fetchGPUData: async () => {
    if (!granularStart("gpu")) return;
    try {
      const [snapshot, processes] = await Promise.all([
        getGPUSnapshot(),
        getGPUProcesses().catch(() => ({ processes: [], count: 0 })),
      ]);
      set((s) => ({
        granular: { ...s.granular, gpu: { snapshot, processes, error: null } },
      }));
    } catch (error) {
      set((s) => ({
        granular: {
          ...s.granular,
          gpu: {
            ...s.granular.gpu,
            error: error instanceof Error ? error.message : "GPU unavailable",
          },
        },
      }));
    } finally {
      granularDone("gpu");
    }
  },

  fetchFFmpegData: async () => {
    if (!granularStart("ffmpeg")) return;
    try {
      const data = await getFFmpegStatus();
      set((s) => ({ granular: { ...s.granular, ffmpeg: data } }));
    } catch {
      set((s) => ({ granular: { ...s.granular, ffmpeg: null } }));
    } finally {
      granularDone("ffmpeg");
    }
  },

  fetchOllamaModels: async () => {
    if (!granularStart("ollama-models")) return;
    try {
      const data = await getLoadedModels();
      set((s) => ({ granular: { ...s.granular, ollamaModels: data } }));
    } catch {
      set((s) => ({
        granular: { ...s.granular, ollamaModels: { loaded: false, models: [], activity: {} } },
      }));
    } finally {
      granularDone("ollama-models");
    }
  },

  fetchComfyUIStatus: async () => {
    if (!granularStart("comfyui-status")) return;
    try {
      const data = await getComfyUIStatus();
      set((s) => ({ granular: { ...s.granular, comfyui: data } }));
    } catch {
      set((s) => ({ granular: { ...s.granular, comfyui: null } }));
    } finally {
      granularDone("comfyui-status");
    }
  },

  fetchVRAMStatus: async () => {
    // Coalesced callers get the freshest cached value instead of a new probe.
    if (!granularStart("vram")) {
      const cached = get().granular.vram;
      return cached === undefined ? null : cached;
    }
    try {
      const data = await getVRAMStatus();
      const vram = data.vram ?? null;
      const manager = data.manager ?? null;
      set((s) => ({ granular: { ...s.granular, vram, manager } }));
      return vram;
    } catch {
      set((s) => ({ granular: { ...s.granular, vram: null, manager: null } }));
      return null;
    } finally {
      granularDone("vram");
    }
  },

  // ComfyUI lifecycle management — start/stop/restart via backend API.
  startComfyUI: async (port = 8188) => {
    set({ comfyuiLoading: true, comfyuiAction: "start" });
    try {
      const result = await startComfyUI(port);
      // The backend returns immediately with startup_state "starting".
      // Poll /status until ComfyUI is actually ready (cold start takes
      // several minutes: torch import + CUDA init + custom node scans).
      const startupState = result.startup_state ?? "starting";
      if (startupState === "starting") {
        const deadline = Date.now() + 10 * 60 * 1000; // 10 minute hard cap
        while (Date.now() < deadline) {
          await get().fetchComfyUIStatus();
          const state = get().granular.comfyui?.startup_state;
          if (state === "ready") {
            break;
          }
          if (state === "error") {
            throw new Error("ComfyUI startup failed — check logs");
          }
          // Wait 3 seconds before next poll (don't block the UI thread)
          await new Promise((resolve) => setTimeout(resolve, 3000));
        }
        // One final status fetch to capture the final state
        await get().fetchComfyUIStatus();
      }
      // Disable Atomic Chat to free GPU VRAM for ComfyUI
      await syncAtomicChat(false);
      // Refresh aggregate health so the sidebar adapter status flips to
      // online immediately instead of waiting up to 60s for the SSE
      // broadcast loop's next idle tick.
      await get().fetchHealth().catch(() => void 0);
    } catch {
      // Error is surfaced via toast by the caller; status stays as-is.
    } finally {
      set({ comfyuiLoading: false, comfyuiAction: null });
    }
  },

  stopComfyUI: async () => {
    set({ comfyuiLoading: true, comfyuiAction: "stop" });
    try {
      await stopComfyUI();
      await get().fetchComfyUIStatus();
      // Re-enable Atomic Chat now that ComfyUI is stopped
      await syncAtomicChat(true);
      // Refresh aggregate health so the sidebar adapter status flips to
      // offline immediately instead of waiting for the next SSE broadcast.
      await get().fetchHealth().catch(() => void 0);
    } catch {
      // Error surfaced via toast by caller.
    } finally {
      set({ comfyuiLoading: false, comfyuiAction: null });
    }
  },

  restartComfyUI: async (port = 8188) => {
    set({ comfyuiLoading: true, comfyuiAction: "restart" });
    try {
      await restartComfyUI(port);
      await get().fetchComfyUIStatus();
      // Disable Atomic Chat to free GPU VRAM for ComfyUI
      await syncAtomicChat(false);
      // Refresh aggregate health so the sidebar adapter status reflects
      // the restarted ComfyUI instance immediately.
      await get().fetchHealth().catch(() => void 0);
    } catch {
      // Error surfaced via toast by caller.
    } finally {
      set({ comfyuiLoading: false, comfyuiAction: null });
    }
  },
}));

// ============================================================================
// Granular fetch coalescing — several health cards run their own intervals
// against the same endpoints. Without this, N mounted cards produce N
// requests per interval; with it, overlapping callers share one in-flight
// request and repeats inside GRANULAR_MIN_MS are skipped entirely.
// ============================================================================
const GRANULAR_MIN_MS = 8000;
const granularLastRun = new Map<string, number>();
const granularInflight = new Set<string>();

/** Returns true and marks the key in-flight when a fetch may start. */
function granularStart(key: string): boolean {
  if (granularInflight.has(key)) return false;
  if (Date.now() - (granularLastRun.get(key) ?? 0) < GRANULAR_MIN_MS) {
    return false;
  }
  granularInflight.add(key);
  return true;
}

function granularDone(key: string): void {
  granularLastRun.set(key, Date.now());
  granularInflight.delete(key);
}

// ============================================================================
// VRAM status polling — keeps the manager state fresh so any component
// (GPUCard, HealthPage, etc.) can read it without competing intervals.
// Skips ticks while the tab is hidden and while the backend is offline
// (those requests can only fail; fetchHealth/SSE restore freshness).
// ============================================================================
let vramPollInterval: (() => void) | null = null;

export function startVRAMPolling(intervalMs = 15000) {
  if (vramPollInterval) vramPollInterval();
  vramPollInterval = startVisibleInterval(() => {
    if (useHealthStore.getState().backend === "offline") return;
    useHealthStore
      .getState()
      .fetchVRAMStatus()
      .catch(() => {
        void 0;
      });
  }, intervalMs);
}

export function stopVRAMPolling() {
  if (vramPollInterval) {
    vramPollInterval();
    vramPollInterval = null;
  }
}

// Start polling immediately
startVRAMPolling();

// ============================================================================
// ComfyUI status polling — keeps comfyui state fresh so any component
// (ComfyUICard, ImageGeneration page, etc.) can read it without competing
// intervals. Polls every 30s — long enough not to spam the backend, short
// enough to notice when ComfyUI comes or goes.
// ============================================================================
let comfyuiPollInterval: (() => void) | null = null;

export function startComfyUIPolling(intervalMs = 30000) {
  if (comfyuiPollInterval) comfyuiPollInterval();
  comfyuiPollInterval = startVisibleInterval(() => {
    if (useHealthStore.getState().backend === "offline") return;
    useHealthStore
      .getState()
      .fetchComfyUIStatus()
      .catch(() => {
        void 0;
      });
  }, intervalMs);
}

export function stopComfyUIPolling() {
  if (comfyuiPollInterval) {
    comfyuiPollInterval();
    comfyuiPollInterval = null;
  }
}

// Start polling immediately
startComfyUIPolling();

// ============================================================================
// Zustand v5 Selectors — Fine-grained re-rendering
// ============================================================================

/** Subscribe to overall health status only */
export const useOverallHealth = () => useHealthStore((state) => state.overall);

/** Subscribe to backend online/offline status only */
export const useBackendStatus = () => useHealthStore((state) => state.backend);

/** Subscribe to adapter health map only */
export const useAdapterHealth = () => useHealthStore((state) => state.adapters);

/** Subscribe to health loading state only */
export const useHealthLoading = () => useHealthStore((state) => state.isLoading);

/** Subscribe to health error only */
export const useHealthError = () => useHealthStore((state) => state.error);

/** Subscribe to SSE connection state only */
export const useHealthSseConnected = () => useHealthStore((state) => state.sseConnected);

/** Subscribe to health actions (stable reference) */
export const useHealthActions = () =>
  useHealthStore((state) => ({
    fetchHealth: state.fetchHealth,
    refreshAll: state.refreshAll,
    connectSSE: state.connectSSE,
    disconnectSSE: state.disconnectSSE,
  }));

/** Subscribe to extended system-health (CPU/memory/disk) data only */
export function useSystemHealth() {
  return useHealthStore((state) => state.systemHealth);
}

/** Subscribe to adapter service status only */
export function useServiceStatus() {
  return useHealthStore((state) => state.serviceStatus);
}

/** Subscribe to ComfyUI loading/action state only */
export function useComfyUILoading() {
  return useHealthStore((state) => ({
    loading: state.comfyuiLoading,
    action: state.comfyuiAction,
  }));
}
