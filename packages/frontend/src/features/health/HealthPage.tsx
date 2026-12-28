/**
 * HealthPage — service health dashboard.
 *
 * Purpose: show the health of every service in the studio — backend, ComfyUI,
 * Ollama, and the Go sidecars (go-dashboard :3847, go-gateway :3850,
 * go-worker :3849, go-media :3848, go-ports :3851, go-watcher :3852,
 * go-mcp :3853).
 * Surface GPU/VRAM status,
 * recent logs, and service uptime so an operator can tell at a glance whether
 * a render failure is a backend issue, a GPU issue, or a downstream adapter
 * issue.
 *
 * Ports note (decision-log D6): service ports are fixed (3847-3853) while the
 * backend/frontend resolve dynamically via config/ports.json. Do not hardcode
 * ports here.
 *
 * ComfyUI debugging: a deep ComfyUI queue plus a 300s timeout looks like
 * "ComfyUI is broken" but usually is not. Check ComfyUI's /history durations
 * (tools/comfyui/comfyui-queue-report.py) before concluding ComfyUI is wedged.
 */
import { useState, useEffect, useCallback, useRef } from "react";
import { Card, StatusBadge, LoadingSpinner } from "../../components/common";
import {
  XCircle,
  CheckCircle,
  AlertTriangle,
  Monitor,
  Wifi,
  WifiOff,
  Server,
  Play,
  Square,
  Cpu,
  HardDrive,
  Database,
  RefreshCw,
  Loader2,
  Clock3,
  Accessibility,
} from "lucide-react";
import { useHealth } from "../../hooks";
import { useHealthStore } from "../../state/healthStore";
import { useNetworkMetrics } from "../../hooks/useNetworkMetrics";
import { sseService } from "../../services/sseService";
import {
  startComfyUI,
  stopComfyUI,
  restartComfyUI,
  updateComfyUI,
  cleanupSystemMemory,
  startPocketTTS,
  stopPocketTTS,
  getPocketTTSStatus,
  startZonosTTS,
  stopZonosTTS,
  getZonosTTSStatus,
  type ComfyUIStatus,
  type PocketTTSStatus,
  type ZonosTTSStatus,
} from "../../services/api";
import {
  FFmpegStatus,
  ComfyUICard,
  ResourceCard,
  GPUCard,
  PowerUsageCard,
  ActionLog,
  PerformanceHistoryCard,
  ServiceChecksCard,
  OllamaModelsCard,
  LogsViewer,
  GoServicesCard,
} from "./components";
import { ApiPerformanceCard } from "../../components/ApiPerformanceCard";
import { NavPerformanceCard } from "../../components/NavPerformanceCard";
import { MemoryMetricsCard } from "../../components/MemoryMetricsCard";
import { NetworkMetricsCard } from "../../components/NetworkMetricsCard";
import { showToast } from "../../utils/toast";
import { isHealthyAdapterStatus, isWarningAdapterStatus, isOptionalAdapter } from "./utils";

/**
 * Section divider for the page's card groups (T-PLT-86): the step
 * between the page title and the card titles, so a group of cards reads
 * as one section instead of more of the same list.
 */
function SectionHeader({ children }: { children: string }) {
  return (
    <div className="flex items-center gap-3 mb-4">
      <h2 className="text-[13px] font-semibold uppercase tracking-wider text-[var(--color-muted)]">{children}</h2>
      <div className="flex-1 h-px bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)]" />
    </div>
  );
}

export function HealthPage() {
  const { health, serviceStatus, loading, error } = useHealth();
  const [comfyui, setComfyui] = useState<ComfyUIStatus | null>(null);
  const [comfyuiLoading, setComfyuiLoading] = useState(false);
  const [comfyuiAction, setComfyuiAction] = useState<string | null>(null);
    const [pocketTTS, setPocketTTS] = useState<PocketTTSStatus | null>(null);
  const [pocketTTSLoading, setPocketTTSLoading] = useState(false);
  const [pocketTTSAction, setPocketTTSAction] = useState<string | null>(null);
  const [zonosTTS, setZonosTTS] = useState<ZonosTTSStatus | null>(null);
  const [zonosTTSLoading, setZonosTTSLoading] = useState(false);
  const [zonosTTSAction, setZonosTTSAction] = useState<string | null>(null);
  const [vramStatus, setVramStatus] = useState<Record<string, unknown> | null>(null);
  const [actionLog, setActionLog] = useState<{ time: string; message: string; type: string }[]>([]);
  const [pendingHighVram, setPendingHighVram] = useState<number | null>(null);
  const [refreshingAll, setRefreshingAll] = useState(false);
  const [nowTick, setNowTick] = useState(() => Date.now());
  const {
    metrics: networkMetricsData,
    connect: nmConnect,
    disconnect: nmDisconnect,
    recordReconnection: nmRecordReconnection,
    recordBytes: nmRecordBytes,
    recordMessageDrop: nmRecordMessageDrop,
    recordMessage: nmRecordMessage,
    updateUptime: nmUpdateUptime,
  } = useNetworkMetrics();

  const fetchComfyUI = useHealthStore((s) => s.fetchComfyUIStatus);
  const fetchVRAM = useHealthStore((s) => s.fetchVRAMStatus);
  const granular = useHealthStore((s) => s.granular);
  const lastUpdated = useHealthStore((s) => s.lastUpdated);
  const refreshAll = useHealthStore((s) => s.refreshAll);
  const ffmpegBinary = useHealthStore((s) => s.ffmpegBinary);
  const ffprobeBinary = useHealthStore((s) => s.ffprobeBinary);
  const goServiceSummary = useHealthStore((s) => s.goServiceSummary);

  // Add a log message
  const addLog = useCallback((message: string, type = "info") => {
    const time = new Date().toLocaleTimeString();
    setActionLog((prev) => [...prev.slice(-49), { time, message, type }]);
  }, []);

  // Clear logs
  const clearLogs = useCallback(() => setActionLog([]), []);

  // Log overall health transitions so the Action Log shows live status
  // changes, not just button clicks. Mirrors the banner's adapter rules:
  // optional adapters never degrade the signature.
  const prevHealthSig = useRef<string | null>(null);
  useEffect(() => {
    if (!health || !serviceStatus) return;
    const critical = Object.entries(serviceStatus.adapters).filter(
      ([name]) => !isOptionalAdapter(name),
    );
    const issues = critical
      .filter(([, s]) => !isHealthyAdapterStatus(s) && !isWarningAdapterStatus(s))
      .concat(critical.filter(([, s]) => isWarningAdapterStatus(s)))
      .map(([name]) => name.replace(/_/g, " "));
    const sig = `${health.status}|${issues.slice().sort().join(",")}`;
    if (prevHealthSig.current === sig) return;
    const prev = prevHealthSig.current;
    prevHealthSig.current = sig;
    if (prev === null) {
      addLog(
        issues.length > 0
          ? `Health check complete — ${issues.join(", ")} need attention`
          : "Health check complete — all systems operational",
        issues.length > 0 ? "warning" : "success",
      );
    } else if (issues.length === 0) {
      addLog("Health recovered — all systems operational", "success");
    } else if (prev.split("|")[1] === "") {
      addLog(`Health degraded — ${issues.join(", ")}`, "warning");
    } else {
      addLog(`Health status changed — ${issues.join(", ") || health.status}`, "info");
    }
  }, [health, serviceStatus, addLog]);

  // ticking clock for "updated Xs ago"
  useEffect(() => {
    const id = setInterval(() => setNowTick(Date.now()), 5000);
    return () => clearInterval(id);
  }, []);

  // Wire the Network Metrics card to the real SSE connection. The hook's
  // recorders were previously never called, so the card showed a permanent
  // "Disconnected / 0 B" even while events flowed.
  useEffect(() => {
    let everConnected = false;
    let lastSeq: number | null = null;
    // Establish our own SSE connection — don't free-ride on other stores
    // (healthStore, notificationStore, jobStore) that may unmount first,
    // which would leave this card permanently "Disconnected / 0 B".
    sseService.connect();
    const unsubState = sseService.onStateChange((connected) => {
      if (connected) {
        // A true→false→true cycle is a reconnect; the initial connect is not.
        if (everConnected) {
          nmRecordReconnection();
          addLog("Live update stream reconnected", "success");
        }
        everConnected = true;
        nmConnect();
      } else {
        nmDisconnect();
        addLog("Live update stream disconnected — retrying", "warning");
      }
    });
    const unsubMessage = sseService.subscribe((message) => {
      if ((message as { __offline?: boolean }).__offline) return;
      nmRecordMessage();
      nmRecordBytes(JSON.stringify(message).length * 2, 0);
      // __sseId is the numeric SSE sequence; a gap means the replay buffer
      // dropped events between this client and the backend.
      const seq = Number((message as { __sseId?: string | number }).__sseId);
      if (Number.isFinite(seq) && seq > 0) {
        if (lastSeq != null && seq > lastSeq + 1) {
          for (let i = lastSeq + 1; i < seq; i += 1) nmRecordMessageDrop();
        }
        lastSeq = seq;
      }
    });
    const uptimeTimer = setInterval(nmUpdateUptime, 1000);
    return () => {
      unsubState();
      unsubMessage();
      clearInterval(uptimeTimer);
      sseService.disconnect();
    };
  }, [
    nmConnect,
    nmDisconnect,
    nmRecordReconnection,
    nmRecordBytes,
    nmRecordMessageDrop,
    nmRecordMessage,
    nmUpdateUptime,
    addLog,
  ]);

  const handleRefreshAll = async () => {
    setRefreshingAll(true);
    try {
      await refreshAll();
      addLog("Refreshed all health data", "success");
    } catch (e) {
      addLog(`Refresh failed: ${e instanceof Error ? e.message : String(e)}`, "error");
    } finally {
      setRefreshingAll(false);
      setNowTick(Date.now());
    }
  };

  // Sync ComfyUI status from granular store
  useEffect(() => {
    if (granular.comfyui) setComfyui(granular.comfyui);
  }, [granular.comfyui]);

  // Fetch ComfyUI status on mount so the card renders when data is available
  useEffect(() => {
    fetchComfyUI().catch(() => {
      void 0;
    });
  }, [fetchComfyUI]);

  // Fetch Pocket TTS status on mount so Maya can start it from her VM
  useEffect(() => {
    getPocketTTSStatus().then(setPocketTTS).catch(() => {
      void 0;
    });
  }, [getPocketTTSStatus, setPocketTTS]);

  // Fetch ZONOS3 TTS status on mount (T-PLT-225: startable from here too)
  useEffect(() => {
    getZonosTTSStatus().then(setZonosTTS).catch(() => {
      void 0;
    });
  }, [getZonosTTSStatus, setZonosTTS]);

  // Sync Pocket TTS status
  useEffect(() => {
    // Pocket TTS status comes from direct API fetch (not granular store)
  }, []);

  // Sync VRAM status from granular store
  useEffect(() => {
    if (granular.vram) setVramStatus(granular.vram);
  }, [granular.vram]);

  const handleComfyUIAction = async (action: "start" | "stop" | "restart" | "update") => {
    setComfyuiLoading(true);
    setComfyuiAction(action);
    addLog(`Starting ${action}...`, "info");
    try {
      let result: {
        success?: boolean;
        message?: string;
        suggestion?: string;
        output?: string;
        was_running?: boolean;
        restarted?: { success?: boolean; message?: string };
        errors?: string[];
        hint?: string;
      };
      switch (action) {
        case "start":
          addLog("Checking VRAM availability...", "info");
          {
            const vramData = await fetchVRAM();
            const _vram = (vramData as unknown as { vram?: { percent: number } }).vram;
            if (_vram && _vram.percent > 80 && pendingHighVram !== _vram.percent) {
              // Non-blocking two-step confirm: arm the inline banner, let the user decide.
              setPendingHighVram(_vram.percent);
              addLog(
                `Warning: VRAM is at ${_vram.percent}% — confirm Start below to proceed`,
                "warning",
              );
              setComfyuiLoading(false);
              setComfyuiAction(null);
              return;
            }
            setPendingHighVram(null);
          }
          addLog("Starting ComfyUI...", "info");
          result = await startComfyUI();
          if (result.success) {
            addLog(`ComfyUI started: ${result.message}`, "success");
          } else {
            addLog(`Failed: ${result.message}`, "error");
            if (result.suggestion) {
              addLog(`Suggestion: ${result.suggestion}`, "warning");
            }
          }
          break;
        case "stop":
          addLog("Stopping ComfyUI...", "info");
          result = await stopComfyUI();
          if (result.success) {
            addLog(`ComfyUI stopped: ${result.message}`, "success");
          } else {
            addLog(`Failed: ${result.message}`, "error");
          }
          break;
        case "restart":
          addLog("Restarting ComfyUI...", "info");
          result = (await restartComfyUI()) as {
            success?: boolean;
            message?: string;
          };
          if (result.success) {
            addLog(`ComfyUI restarted: ${result.message}`, "success");
          } else {
            addLog(`Failed: ${result.message}`, "error");
          }
          break;
        case "update":
          addLog("Starting ComfyUI update...", "info");
          addLog("Running git pull...", "info");
          result = await updateComfyUI();
          if (result.success) {
            addLog(`Update successful: ${result.message}`, "success");
            if (result.output) {
              addLog(`Git output: ${result.output}`, "info");
            }
            if (result.was_running) {
              addLog("Restarting ComfyUI...", "info");
              if (result.restarted?.success) {
                addLog("ComfyUI restarted successfully", "success");
              } else {
                addLog(`Restart failed: ${result.restarted?.message}`, "error");
              }
            }
          } else {
            addLog(`Update failed: ${result.message}`, "error");
            if (result.errors) {
              addLog(`Errors: ${result.errors.join(",")}`, "error");
            }
            if (result.hint) {
              addLog(`Hint: ${result.hint}`, "warning");
            }
          }
          break;
      }
      // Refresh status after action
      void fetchComfyUI();
      void fetchVRAM();
    } catch (err) {
      addLog(`Error: ${err instanceof Error ? err.message : String(err)}`, "error");
      console.error(`ComfyUI ${action} failed:`, err);
    } finally {
      setComfyuiLoading(false);
      setComfyuiAction(null);
    }
  };

  const handlePocketTTSAction = async (action: "start" | "stop") => {
    setPocketTTSLoading(true);
    setPocketTTSAction(action);
    addLog(`Starting ${action}...`, "info");
    try {
      if (action === "start") {
        addLog("Starting Pocket TTS...", "info");
        const result = await startPocketTTS();
        if (result.success) {
          addLog(`Pocket TTS started: ${result.message}`, "success");
        } else {
          addLog(`Failed: ${result.message}`, "error");
          if (result.hint) {
            addLog(`Hint: ${result.hint}`, "warning");
          }
        }
      } else {
        addLog("Stopping Pocket TTS...", "info");
        const result = await stopPocketTTS();
        if (result.success) {
          addLog(`Pocket TTS stopped: ${result.message}`, "success");
        } else {
          addLog(`Failed: ${result.message}`, "error");
        }
      }
      // Refresh status after action
      getPocketTTSStatus().then(setPocketTTS).catch(() => {
        void 0;
      });
    } catch (err) {
      addLog(`Error: ${err instanceof Error ? err.message : String(err)}`, "error");
      console.error(`Pocket TTS ${action} failed:`, err);
    } finally {
      setPocketTTSLoading(false);
      setPocketTTSAction(null);
    }
  };

  const handleZonosTTSAction = async (action: "start" | "stop") => {
    setZonosTTSLoading(true);
    setZonosTTSAction(action);
    try {
      if (action === "start") {
        addLog("Starting ZONOS3 TTS...", "info");
        const result = await startZonosTTS();
        if (result.success) {
          addLog(`ZONOS3 TTS started: ${result.message}`, "success");
        } else {
          addLog(`Failed: ${result.message}`, "error");
          if (result.hint) {
            addLog(`Hint: ${result.hint}`, "warning");
          }
        }
      } else {
        addLog("Stopping ZONOS3 TTS...", "info");
        const result = await stopZonosTTS();
        if (result.success) {
          addLog(`ZONOS3 TTS stopped: ${result.message}`, "success");
        } else {
          addLog(`Failed: ${result.message}`, "error");
        }
      }
      // Refresh status after action
      getZonosTTSStatus().then(setZonosTTS).catch(() => {
        void 0;
      });
    } catch (err) {
      addLog(`Error: ${err instanceof Error ? err.message : String(err)}`, "error");
      console.error(`ZONOS3 TTS ${action} failed:`, err);
    } finally {
      setZonosTTSLoading(false);
      setZonosTTSAction(null);
    }
  };

  // Show a compact top-level spinner only while the first health slice is loading.
  // Once any data arrives we render the page immediately and let individual cards
  // show their own loading state instead of freezing the whole UI.
  const showTopSpinner = loading && !health && !serviceStatus;
  const hasPartialData = !!health || !!serviceStatus;

  if (showTopSpinner) {
    return (
      <div className="p-6">
        <h1 className="text-2xl font-bold mb-6">System Health</h1>
        <Card>
          <div className="flex justify-center py-12">
            <LoadingSpinner />
          </div>
        </Card>
      </div>
    );
  }

  if (error && !hasPartialData) {
    return (
      <div className="p-6">
        <h1 className="text-2xl font-bold mb-6">System Health</h1>
        <Card>
          <div className="flex items-center gap-3 p-4 bg-error/10 border border-error/20 rounded-lg">
            <XCircle size={20} className="text-error-text" />
            <span className="text-error-text font-medium">{error}</span>
          </div>
        </Card>
      </div>
    );
  }

  const cpuUsage = health?.cpu.usage_percent ?? 0;
  const memUsage = health?.memory.percent ?? 0;
  const diskUsage = health?.disk.percent ?? 0;

  // Banner reflects BOTH host resources and adapter services — previously it only
  // read health.status (host), so it said "Healthy" while ComfyUI was offline.
  // Adapter statuses use the backend AdapterStatus vocabulary (available/busy/
  // degraded/...), so healthy/warning checks come from the shared predicates —
  // a literal "connected|online|healthy" list wrongly flagged "available".
  const adapterEntries = Object.entries(serviceStatus?.adapters ?? {});
  // Optional adapters (ComfyUI) are reported but never degrade the banner —
  // same rule as the backend's aggregate /api/health.
  const criticalEntries = adapterEntries.filter(([name]) => !isOptionalAdapter(name));
  const unreachableAdapters = criticalEntries
    .filter(([, s]) => !isHealthyAdapterStatus(s) && !isWarningAdapterStatus(s))
    .map(([name]) => name.replace(/_/g, " "));
  const degradedAdapters = criticalEntries
    .filter(([, s]) => isWarningAdapterStatus(s))
    .map(([name]) => name.replace(/_/g, " "));
  const optionalOffline = adapterEntries
    .filter(
      ([name, s]) =>
        isOptionalAdapter(name) && !isHealthyAdapterStatus(s) && !isWarningAdapterStatus(s),
    )
    .map(([name]) => name.replace(/_/g, " "));
  const hostStatus = health?.status ?? "unknown";
  // The banner rolls up everything the page shows (T-PLT-84), not just
  // the adapters. A missing FFmpeg binary disables probe, loudness and
  // mastering; an in-use Go sidecar down removes a feature the sidecar
  // card itself calls required; memory/disk at the resource cards' own
  // "High" cutoff (>= 75%, getUsageLabel) are capacity cautions.
  // Optional adapters and optional/reserved sidecars never degrade it.
  const ffmpegChecked = ffmpegBinary !== null || ffprobeBinary !== null;
  const ffmpegMissing =
    ffmpegChecked && !(ffmpegBinary?.found ?? false) && !(ffprobeBinary?.found ?? false);
  const hardDown = [
    ...unreachableAdapters,
    ...(ffmpegMissing ? ["FFmpeg"] : []),
    ...(goServiceSummary?.inUseDown ?? []),
  ];
  const cautions = [
    ...degradedAdapters.map((name) => `${name} degraded`),
    ...(memUsage >= 75 ? [`Memory high at ${memUsage.toFixed(0)}%`] : []),
    ...(diskUsage >= 75 ? [`Disk high at ${diskUsage.toFixed(0)}%`] : []),
  ];
  const overallHealth =
    hardDown.length > 0 || cautions.length > 0
      ? hostStatus === "critical"
        ? hostStatus
        : "degraded"
      : hostStatus;
  const optionalNotes = [
    ...(optionalOffline.length > 0 ? [`${optionalOffline.join(", ")} offline (optional)`] : []),
    ...(goServiceSummary && goServiceSummary.optionalDown > 0
      ? [`${goServiceSummary.optionalDown} optional Go sidecars offline`]
      : []),
  ];
  const overallDetail =
    hardDown.length > 0
      ? `${hardDown.join(", ")} ${hardDown.length === 1 ? "is" : "are"} down${cautions.length > 0 ? ` — also: ${cautions.join(", ")}` : ""}`
      : cautions.length > 0
        ? cautions.join(", ")
        : hostStatus === "healthy"
          ? optionalNotes.length > 0
            ? `All systems operational — ${optionalNotes.join("; ")}`
            : "All systems operational"
          : hostStatus === "degraded"
            ? "Some services experiencing issues"
            : hostStatus === "unknown"
              ? "Waiting for health data…"
              : "Critical issues detected";

  // Actionable fix buttons for down services shown directly on the banner.
  // Only critical adapters that have a frontend-startable path get buttons;
  // FFmpeg/Go sidecars need backend restart, not a frontend button.
  const fixableDown = hardDown.filter((name) => {
    const key = name.toLowerCase().replace(/\s/g, "_");
    return key === "comfyui" || key === "pocket_tts";
  });

  // Backend sends platform="Windows" + platform_version="Windows 11 ..." — dedupe the prefix.
  const platformLabel = (() => {
    const p = (health?.platform ?? "").trim();
    const v = (health?.platform_version ?? "").trim();
    if (!p) return v || "Unknown platform";
    if (!v) return p;
    return v.toLowerCase().startsWith(p.toLowerCase()) ? v : `${p} ${v}`;
  })();

  const updatedAgoSec =
    lastUpdated != null ? Math.max(0, Math.round((nowTick - lastUpdated.getTime()) / 1000)) : null;

  return (
    <div className="p-6 max-w-[1440px] mx-auto pb-24">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">System Health</h1>
          <p className="text-muted mt-1">System health and service status</p>
          {updatedAgoSec != null && (
            <p className="text-[11px] text-muted/60 mt-1 flex items-center gap-1.5">
              <Clock3 size={11} />
              {updatedAgoSec >= 2 ? `Updated ${updatedAgoSec}s ago` : "Updated just now"}
            </p>
          )}
        </div>
        <button
          onClick={() => {
            void handleRefreshAll();
          }}
          disabled={refreshingAll || loading}
          className="viz-interactive viz-glass-accent px-3 py-2 rounded-lg text-xs text-[var(--color-text-inverse)] disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {refreshingAll ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh all
        </button>
      </div>

      {/* Overall Status Banner */}
      <Card className="mb-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <div
              className={`w-12 h-12 rounded-xl flex items-center justify-center ${
                overallHealth === "healthy"
                  ? "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]"
                  : overallHealth === "degraded"
                    ? "bg-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]"
                    : "bg-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]"
              }`}
            >
              {overallHealth === "healthy" ? (
                <CheckCircle size={24} className="text-[var(--color-success)]" />
              ) : overallHealth === "degraded" ? (
                <AlertTriangle size={24} className="text-[var(--color-warning)]" />
              ) : (
                <XCircle size={24} className="text-[var(--color-danger)]" />
              )}
            </div>
            <div>
              <h3 className="font-semibold text-lg capitalize">{overallHealth}</h3>
              <p className="text-sm text-muted">{overallDetail}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Monitor size={16} className="text-muted" />
            <span className="text-sm text-muted">{platformLabel}</span>
          </div>
          {/* Actionable fix buttons for down services */}
          {fixableDown.length > 0 && (
            <div className="flex items-center gap-2">
              {fixableDown.map((name) => {
                const key = name.toLowerCase().replace(/\s/g, "_");
                const isComfyUI = key === "comfyui";
                const isPocketTTS = key === "pocket_tts";
                const isDisabled = comfyuiLoading || pocketTTSLoading;
                return (
                  <button
                    key={name}
                    onClick={() => {
                      if (isComfyUI) void handleComfyUIAction("start");
                      if (isPocketTTS) void handlePocketTTSAction("start");
                    }}
                    disabled={isDisabled}
                    title={`Start ${name}`}
                    className="viz-interactive viz-glass-accent text-[11px] px-2.5 py-1.5 rounded-md text-[var(--color-text-inverse)] disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {isDisabled ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <>
                        <Play size={12} />
                        <span className="ml-1">{name}</span>
                      </>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </Card>

      {/* High-VRAM start confirmation (non-blocking — replaces window.confirm) */}
      {pendingHighVram != null && (
        <div
          className="rounded-lg bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-warning)_25%,_transparent)] px-3 py-2.5 mb-6 flex flex-wrap items-center gap-2"
          role="alert"
        >
          <AlertTriangle size={14} className="text-[var(--color-warning)]" />
          <span className="text-xs text-[var(--color-warning)] flex-1 min-w-[220px]">
            VRAM is at {pendingHighVram}%. Starting ComfyUI may cause performance issues — close a
            heavy app first, or confirm below.
          </span>
          <button
            onClick={() => {
              void handleComfyUIAction("start");
            }}
            disabled={comfyuiLoading}
            className="viz-interactive viz-glass-accent text-[11px] px-2.5 py-1.5 rounded-md text-[var(--color-text-inverse)] disabled:opacity-50 disabled:cursor-not-allowed"
          >
            Start anyway
          </button>
          <button
            onClick={() => {
              setPendingHighVram(null);
              addLog("Start cancelled by user", "warning");
            }}
            className="viz-interactive viz-glass text-[11px] px-2.5 py-1.5 rounded-md text-[var(--viz-glass-text-2)] border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] hover:text-[var(--color-foreground)] hover:border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] disabled:opacity-50"
          >
            Cancel
          </button>
        </div>
      )}

      {/* Section jump nav — the page is long; give one-click access to each area */}
      <nav className="mb-6 flex flex-wrap gap-2" aria-label="Health sections">
        {(
          [
            ["resources", "Resources"],
            ["checks", "Checks"],
            ["metrics", "Metrics"],
            ["services", "Services"],
            ["go-sidecars", "Go Sidecars"],
            ["logs", "Logs"],
          ] as const
        ).map(([id, label]) => (
          <a
            key={id}
            href={`#${id}`}
            className="viz-interactive viz-glass text-xs px-2.5 py-1.5 rounded-md text-[var(--color-muted)] hover:text-[var(--color-foreground)] hover:border-[var(--color-primary)]/30 disabled:opacity-50"
          >
            {label}
          </a>
        ))}
      </nav>

      {/* FFmpeg Status */}
      <FFmpegStatus />

      {/* ComfyUI + Resources - 2 column layout */}
      <div id="resources" className="mb-6 scroll-mt-6">
        <SectionHeader>Resources</SectionHeader>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* ComfyUI Management - sidebar */}
        <ComfyUICard
          status={comfyui}
          loading={comfyuiLoading}
          action={comfyuiAction}
          vramStatus={vramStatus}
          onAction={(action) => {
            void handleComfyUIAction(action);
          }}
        />

        {/* Pocket TTS Management - Maya call service */}
        <Card className="lg:col-span-1">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-3">
              <div
                className={`w-10 h-10 rounded-lg flex items-center justify-center ${
                  pocketTTS?.running
                    ? "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]"
                    : "bg-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]"
                }`}
              >
                {pocketTTS?.running ? (
                  <Server size={20} className="text-[var(--color-success)]" />
                ) : (
                  <Server size={20} className="text-[var(--color-danger)]" />
                )}
              </div>
              <div>
                <h3 className="font-semibold text-sm">Pocket TTS</h3>
                <p className="text-xs text-muted">
                  {pocketTTS?.running
                    ? `Maya can call from her VM — ${pocketTTS.host}:${pocketTTS.port}`
                    : "Not running — voice calls will fail"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              {!pocketTTS?.running ? (
                <button
                  onClick={() => void handlePocketTTSAction("start")}
                  disabled={pocketTTSLoading}
                  className="btn btn-primary btn-sm flex items-center gap-2"
                >
                  {pocketTTSLoading && pocketTTSAction === "start" ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : (
                    <Play size={14} />
                  )}
                  Start
                </button>
              ) : (
                <button
                  onClick={() => void handlePocketTTSAction("stop")}
                  disabled={pocketTTSLoading}
                  className="btn btn-secondary btn-sm flex items-center gap-2"
                >
                  {pocketTTSLoading && pocketTTSAction === "stop" ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : (
                    <Square size={14} />
                  )}
                  Stop
                </button>
              )}
            </div>
          </div>
          {!pocketTTS?.installed && (
            <p className="text-xs text-[var(--color-danger)] mt-2">
              Pocket TTS not installed at D:\\Tools\\streaming-tts\\pocket
            </p>
          )}
          {pocketTTS?.running && pocketTTS.health && (
            <p className="text-xs text-[var(--color-success)] mt-2 flex items-center gap-1">
              <CheckCircle size={12} className="text-[var(--color-success)]" />
              Pocket TTS healthy — Maya can call from her VM
            </p>
          )}
          {!pocketTTS?.running && pocketTTS?.installed && (
            <p className="text-xs text-[var(--color-warning)] mt-2">
              Pocket TTS offline — voice calls will fail
            </p>
          )}
        </Card>

        {/* ZONOS3 TTS Management - T-PLT-225: same start/stop surface as Pocket */}
        <Card className="lg:col-span-1">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-3">
              <div
                className={`w-10 h-10 rounded-lg flex items-center justify-center ${
                  zonosTTS?.running
                    ? "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]"
                    : "bg-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]"
                }`}
              >
                {zonosTTS?.running ? (
                  <Server size={20} className="text-[var(--color-success)]" />
                ) : (
                  <Server size={20} className="text-[var(--color-danger)]" />
                )}
              </div>
              <div>
                <h3 className="font-semibold text-sm">ZONOS3 TTS</h3>
                <p className="text-xs text-muted">
                  {zonosTTS?.running
                    ? `ZONOS voice up — ${zonosTTS.host}:${zonosTTS.port}`
                    : "Not running — the ZONOS voice will fail"}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              {!zonosTTS?.running ? (
                <button
                  onClick={() => void handleZonosTTSAction("start")}
                  disabled={zonosTTSLoading}
                  className="btn btn-primary btn-sm flex items-center gap-2"
                >
                  {zonosTTSLoading && zonosTTSAction === "start" ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : (
                    <Play size={14} />
                  )}
                  Start
                </button>
              ) : (
                <button
                  onClick={() => void handleZonosTTSAction("stop")}
                  disabled={zonosTTSLoading}
                  className="btn btn-secondary btn-sm flex items-center gap-2"
                >
                  {zonosTTSLoading && zonosTTSAction === "stop" ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : (
                    <Square size={14} />
                  )}
                  Stop
                </button>
              )}
            </div>
          </div>
          {!zonosTTS?.installed && (
            <p className="text-xs text-[var(--color-danger)] mt-2">
              ZONOS3 not installed at D:\Tools\zonos3-mini
            </p>
          )}
          {zonosTTS?.running && zonosTTS.health && (
            <p className="text-xs text-[var(--color-success)] mt-2 flex items-center gap-1">
              <CheckCircle size={12} className="text-[var(--color-success)]" />
              ZONOS3 healthy
              {typeof zonosTTS.health.engine === "string" ? ` — engine ${zonosTTS.health.engine}` : ""}
            </p>
          )}
          {!zonosTTS?.running && zonosTTS?.installed && (
            <p className="text-xs text-[var(--color-warning)] mt-2">
              ZONOS3 offline — start it here when you want the ZONOS voice
            </p>
          )}
        </Card>

        {/* Resource Usage - main area */}
        <div className={`${comfyui?.installed ? "lg:col-span-2" : "lg:col-span-3"}`}>
          <div className="grid grid-cols-2 gap-4">
            <ResourceCard
              icon={Cpu}
              iconColor="blue"
              label="CPU"
              cores={health?.cpu.count}
              usage={cpuUsage}
            />
            <div>
              <ResourceCard
                icon={HardDrive}
                iconColor="purple"
                label="Memory"
                cores={undefined}
                usage={memUsage}
                subtext={`${health?.memory.used_gb.toFixed(1)}GB / ${health?.memory.total_gb.toFixed(1)}GB`}
              />
              {memUsage >= 80 && (
                <div className="mt-2 flex justify-end">
                  <button
                    onClick={() => {
                      void (async () => {
                        addLog("Cleaning system memory...", "info");
                        try {
                          const res = await cleanupSystemMemory();
                          addLog(
                            `Cleaned: ${res.actions.join(", ") || "no actions"} — ${res.before_percent}% → ${res.after_percent}% (freed ${res.freed_percent}%)`,
                            "success",
                          );
                        } catch (e: unknown) {
                          const msg = e instanceof Error ? e.message : String(e);
                          addLog(`Cleanup failed: ${msg}`, "error");
                        }
                      })();
                    }}
                    className="viz-interactive viz-glass-accent text-xs px-2.5 py-1 rounded-full text-[var(--color-text-inverse)] shadow disabled:opacity-50"
                    title="Free RAM: GC + torch cache + old files + Ollama offload if needed"
                  >
                    Clean RAM
                  </button>
                </div>
              )}
            </div>
            <ResourceCard
              icon={Database}
              iconColor="amber"
              label="Disk"
              cores={undefined}
              usage={diskUsage}
              subtext={`${health?.disk.free_gb?.toFixed(1)}GB free`}
            />
            <GPUCard />
            <PowerUsageCard />
          </div>
        </div>
        </div>
      </div>

      {/* Action Log */}
      <ActionLog logs={actionLog} onClear={clearLogs} />

      {/* Performance History & Service Checks */}
      <div id="checks" className="mb-6 scroll-mt-6">
        <SectionHeader>Checks</SectionHeader>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <PerformanceHistoryCard />
          <ServiceChecksCard />
        </div>
      </div>

      {/* Frontend & Network Metrics */}
      <div id="metrics" className="mb-6 scroll-mt-6">
        <SectionHeader>Metrics</SectionHeader>
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        <ApiPerformanceCard />
        <NavPerformanceCard />
        <MemoryMetricsCard />
        <NetworkMetricsCard
          uptime={networkMetricsData.uptime}
          reconnectionCount={networkMetricsData.reconnectionCount}
          averageLatency={networkMetricsData.averageLatency}
          bytesReceived={networkMetricsData.bytesReceived}
          bytesSent={networkMetricsData.bytesSent}
          messageDropRate={networkMetricsData.messageDropRate}
          connected={networkMetricsData.connected}
        />
        </div>
      </div>

      {/* Services Status */}
      <div id="services" className="scroll-mt-6">
        <SectionHeader>Services</SectionHeader>
        <Card>
          {serviceStatus?.adapters && Object.keys(serviceStatus.adapters).length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {Object.entries(serviceStatus.adapters).map(([name, status]) => {
                const adapter = serviceStatus.adapter_details?.[name];
                const error = adapter?.error;
                const url = adapter?.url;
                const isHealthy = isHealthyAdapterStatus(status);
                const isWarning = isWarningAdapterStatus(status);

                return (
                  <div
                    key={name}
                    className={`p-4 rounded-lg border ${
                      isHealthy
                        ? "border-[color-mix(in_oklch,var(--color-success)_20%,_transparent)] bg-[color-mix(in_oklch,var(--color-success)_5%,_transparent)]"
                        : isWarning
                          ? "border-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)] bg-[color-mix(in_oklch,var(--color-warning)_5%,_transparent)]"
                          : "border-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)] bg-[color-mix(in_oklch,var(--color-danger)_5%,_transparent)]"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-3">
                      <div className="flex items-center gap-3">
                        <div
                          className={`w-8 h-8 rounded-lg flex items-center justify-center ${
                            isHealthy
                              ? "bg-[color-mix(in_oklch,var(--color-success)_20%,_transparent)]"
                              : isWarning
                                ? "bg-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]"
                    : "bg-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]"
                          }`}
                        >
                          {isHealthy ? (
                            <Wifi size={16} className="text-[var(--color-success)]" />
                          ) : isWarning ? (
                            <AlertTriangle size={16} className="text-[var(--color-warning)]" />
                          ) : (
                            <WifiOff size={16} className="text-[var(--color-danger)]" />
                          )}
                        </div>
                        <div>
                          <p className="font-medium text-sm capitalize">
                            {name.replace(/_/g, " ")}
                            {isOptionalAdapter(name) && (
                              <span className="ml-1.5 text-[10px] font-normal text-[var(--color-muted)]/60 normal-case">
                                (optional)
                              </span>
                            )}
                          </p>
                        </div>
                      </div>
                      <StatusBadge status={status} />
                    </div>

                    {/* Service URL */}
                    {url && <p className="text-xs text-[var(--color-muted)] mb-2 font-mono">{url}</p>}

                    {/* Error Message */}
                    {error && (
                      <div className="mt-2 p-2 bg-[color-mix(in_oklch,var(--color-danger)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)] rounded text-xs text-[var(--color-error-text)]">
                        {error}
                      </div>
                    )}

                    {/* Helpful Actions */}
                    {!isHealthy && name === "comfyui" && (
                      <div className="mt-3 space-y-2">
                        <p className="text-xs text-[var(--color-muted)]">To fix:</p>
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => void handleComfyUIAction("start")}
                            disabled={comfyuiLoading}
                            className="viz-interactive viz-glass-accent text-xs px-2 py-1 rounded text-[var(--color-text-inverse)] disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            {comfyuiLoading ? <Loader2 size={12} className="animate-spin" /> : "Start"}
                          </button>
                          <button
                            onClick={() => void handleComfyUIAction("restart")}
                            disabled={comfyuiLoading}
                            className="viz-interactive viz-glass-accent-2 text-xs px-2 py-1 rounded text-[var(--color-text-inverse)] disabled:opacity-50 disabled:cursor-not-allowed"
                          >
                            {comfyuiLoading ? <Loader2 size={12} className="animate-spin" /> : "Restart"}
                          </button>
                        </div>
                        <ol className="text-xs text-[var(--color-muted)] list-decimal list-inside space-y-1">
                          <li>
                            Or run <code className="bg-[var(--bg-primary)] px-1 rounded">scripts\start-services.ps1 -ComfyUI</code>
                          </li>
                          <li>Or update URL in Settings if using a different port</li>
                        </ol>
                      </div>
                    )}
                    {!isHealthy && name === "atomic_chat" && (
                      <div className="mt-3 space-y-2">
                        <p className="text-xs text-muted">To fix:</p>
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => void handleRefreshAll()}
                            disabled={refreshingAll || loading}
                            className="viz-interactive viz-glass-accent px-2 py-1 rounded-lg text-xs font-semibold text-[var(--color-text-inverse)] shadow disabled:opacity-50"
                          >
                            {refreshingAll ? <Loader2 size={12} className="animate-spin" /> : "Refresh"}
                          </button>
                        </div>
                        <ol className="text-xs text-muted list-decimal list-inside space-y-1">
                          <li>Restart the backend server to reload Atomic Chat</li>
                          <li>Check <code className="bg-background px-1 rounded">config/settings.json</code> for `atomic_chat_enabled`</li>
                        </ol>
                      </div>
                    )}
                    {!isHealthy && name !== "comfyui" && name !== "atomic_chat" && (
                      <div className="mt-2">
                        <p className="text-xs text-muted">To fix: configure integration in Settings</p>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="text-center py-8">
              <Server size={32} className="mx-auto text-muted/50 mb-3" />
              <p className="text-muted">No services configured</p>
              <p className="text-xs text-muted mt-1">Configure integrations in Settings</p>
            </div>
          )}
        </Card>
      </div>

      {/* Go Sidecars */}
      <div id="go-sidecars" className="scroll-mt-6">
        <GoServicesCard />
      </div>

      {/* Ollama Models */}
      <OllamaModelsCard />

      {/* Accessibility Audit */}
      <AccessibilityAuditCard />

      {/* Logs Viewer */}
      <div id="logs" className="scroll-mt-6">
        <LogsViewer />
      </div>
    </div>
  );
}

interface AxeViolation {
  id: string;
  impact: "minor" | "moderate" | "serious" | "critical";
  description: string;
  help: string;
  helpUrl: string;
  nodes: { target: string; html: string }[];
}

interface AxeResult {
  violations: AxeViolation[];
  passes: number;
  incomplete: number;
}

function AccessibilityAuditCard() {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<AxeResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runAudit = useCallback(async () => {
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      const axe = await import("axe-core");
      const results = await axe.default.run(document, {
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
      });
      setResult({
        violations: results.violations.map((v) => ({
          id: v.id,
          impact: v.impact ?? "moderate",
          description: v.description,
          help: v.help,
          helpUrl: v.helpUrl,
          nodes: v.nodes.slice(0, 3).map((n) => ({
            target: n.target.join(" "),
            html: n.html.slice(0, 120),
          })),
        })),
        passes: results.passes.length,
        incomplete: results.incomplete.length,
      });
      showToast(
        results.violations.length === 0
          ? "No accessibility violations found"
          : `Found ${results.violations.length} accessibility issue${results.violations.length === 1 ? "" : "s"}`,
        results.violations.length === 0 ? "success" : "warning",
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Accessibility audit failed");
      showToast("Accessibility audit failed", "error");
    } finally {
      setRunning(false);
    }
  }, []);

  const impactColor = (impact: string) => {
    switch (impact) {
      case "critical":
        return "text-[var(--color-danger)] bg-[color-mix(in_oklch,var(--color-danger)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-danger)_20%,_transparent)]";
      case "serious":
        return "text-orange-400 bg-orange-500/10 border-orange-500/20";
      case "moderate":
        return "text-[var(--color-warning)] bg-[color-mix(in_oklch,var(--color-warning)_10%,_transparent)] border border-[color-mix(in_oklch,var(--color-warning)_20%,_transparent)]";
      default:
        return "text-yellow-400 bg-yellow-500/10 border-yellow-500/20";
    }
  };

  return (
    <Card title="Accessibility Audit" icon={<Accessibility size={18} />}>
      <div className="space-y-4">
        <p className="text-sm text-muted">
          Run WCAG 2.1 AA checks against the current page using axe-core.
        </p>
        <button
          onClick={() => {
            void runAudit();
          }}
          disabled={running}
          className="btn btn-primary"
        >
          {running ? (
            <>
              <Loader2 size={16} className="animate-spin" /> Running...
            </>
          ) : (
            <>
              <Accessibility size={16} /> Run Audit
            </>
          )}
        </button>

        {error && (
          <div className="p-3 viz-glass-accent-2 border border-[color-mix(in_oklch,var(--color-danger)_30%,_transparent)] rounded-lg text-[var(--color-danger)] text-sm">
            {error}
          </div>
        )}

        {result && (
          <div className="space-y-3">
            <div className="flex items-center gap-4 text-sm">
              <span className="text-[var(--color-success)]">{result.passes} passed</span>
              <span className="text-[var(--color-warning)]">{result.incomplete} incomplete</span>
              <span className={result.violations.length > 0 ? "text-[var(--color-danger)]" : "text-[var(--color-success)]"}>
                {result.violations.length} violations
              </span>
            </div>

            {result.violations.length > 0 && (
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {result.violations.map((v) => (
                  <div key={v.id} className={`p-3 rounded-lg border ${impactColor(v.impact)}`}>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold uppercase">{v.impact}</span>
                      <span className="text-sm font-medium">{v.id}</span>
                    </div>
                    <p className="text-xs mt-1 opacity-80">{v.help}</p>
                    {v.nodes.length > 0 && (
                      <div className="mt-2 space-y-1">
                        {v.nodes.map((n, i) => (
                          <code key={i} className="text-[10px] block opacity-60 truncate">
                            {n.target}
                          </code>
                        ))}
                      </div>
                    )}
                    <a
                      href={v.helpUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-xs underline opacity-60 hover:opacity-100 mt-1 inline-block"
                    >
                      Learn more
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
