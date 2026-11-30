import { useState, useEffect, useCallback } from "react";
import { Card } from "../../components/common";
import { CheckCircle, XCircle, RefreshCw } from "lucide-react";
import { getApiBase } from "../../services/api/core";
import { useHealthStore } from "../../state/healthStore";

type ServiceTier = "in-use" | "optional" | "reserved";

interface GoService {
  /** Backend sidecars-map key (go-worker, go-gateway, ...). */
  key: string;
  name: string;
  role: string;
  /** Plain-language: what this listener does inside this app. */
  detail: string;
  tier: ServiceTier;
  fallbackPort: number;
}

// Roles/tier mirror the audit in docs/plans/tasks/platform-and-workflow.md
// (T-PLT-16) and tools/go-studio/README.md — keep the three in sync.
const GO_SERVICES: GoService[] = [
  {
    key: "go-dashboard",
    name: "Go Dashboard",
    role: "SSE event mirror",
    detail:
      "Republishes backend events on its own stream for external subscribers. The app reads events from the backend directly — nothing in the UI consumes this.",
    tier: "optional",
    fallbackPort: 3847,
  },
  {
    key: "go-media",
    name: "Go Media",
    role: "FFmpeg offload runner",
    detail:
      "Runs probe, loudness, waveform and thumbnail ffmpeg jobs off the Python event loop (4-way parallel). The backend falls back to its own ffmpeg path when this is down.",
    tier: "optional",
    fallbackPort: 3848,
  },
  {
    key: "go-worker",
    name: "Go Worker",
    role: "Media sidecar writer",
    detail:
      "Writes .json metadata sidecars (prompt, seed, model) next to generated media, off the Python event loop. This is what lets the Media Library show generation details.",
    tier: "in-use",
    fallbackPort: 3849,
  },
  {
    key: "go-gateway",
    name: "Go Gateway",
    role: "MCP bridge proxy",
    detail:
      "One hop to the Unity/Blender/ComfyUI/Ollama bridges. Powers Unity Control; the other bridges are spare capacity.",
    tier: "in-use",
    fallbackPort: 3850,
  },
  {
    key: "go-ports",
    name: "Go Ports",
    role: "Port-in-use checker",
    detail:
      "Fast TCP check for 'is this port busy' at startup. The backend falls back to its own probe if this is down.",
    tier: "optional",
    fallbackPort: 3851,
  },
  {
    key: "go-watcher",
    name: "Go Watcher",
    role: "output/ dir watcher",
    detail:
      "Watches the output folder and reports settled file changes to the backend, which nudges open Media Library pages to refresh. Falls back to cache-scanning when down.",
    tier: "optional",
    fallbackPort: 3852,
  },
  {
    key: "go-mcp",
    name: "Go MCP",
    role: "Native MCP tool server",
    detail:
      "Speaks MCP directly to agent hosts (streamable HTTP, stateless): studio_status, list_media, media_probe, media_waveform, media_loudness, port_check. Point an MCP client at /mcp to use it.",
    tier: "reserved",
    fallbackPort: 3853,
  },
];

const TIER_LABEL: Record<ServiceTier, string> = {
  "in-use": "In use",
  optional: "Optional",
  reserved: "Reserved",
};

const TIER_CLASS: Record<ServiceTier, string> = {
  "in-use": "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  optional: "bg-white/5 text-muted border-white/10",
  reserved: "bg-amber-500/15 text-amber-300 border-amber-500/30",
};

interface ServiceStatus {
  name: string;
  running: boolean;
  port: number;
  url?: string;
  error?: string;
  role?: string;
  latency_ms?: number;
  detail: string;
  tier: ServiceTier;
}

export function GoServicesCard() {
  const [services, setServices] = useState<ServiceStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [lastChecked, setLastChecked] = useState<number | null>(null);
  const setGoServiceSummary = useHealthStore((s) => s.setGoServiceSummary);

  // Publish the compact summary the Health banner rolls up (T-PLT-84):
  // which in-use sidecars are down, and how many optional/reserved ones.
  const publishSummary = useCallback(
    (list: ServiceStatus[]) => {
      setGoServiceSummary({
        inUseDown: list.filter((s) => !s.running && s.tier === "in-use").map((s) => s.name),
        optionalDown: list.filter((s) => !s.running && s.tier !== "in-use").length,
      });
    },
    [setGoServiceSummary],
  );

  const check = useCallback(async (signal?: AbortSignal) => {
    const base = getApiBase();
    try {
      const response = await fetch(`${base}/api/health/diagnostics/services`, {
        headers: { Accept: "application/json" },
        signal: signal ?? AbortSignal.timeout(4000),
      });
      if (!response.ok) throw new Error(`Service diagnostics returned HTTP ${response.status}`);
      interface SidecarResponse {
        status?: string;
        url?: string | null;
        port?: number;
        error?: string;
        role?: string;
        latency_ms?: number;
      }

      const payload = (await response.json()) as { sidecars?: Record<string, SidecarResponse> };
      return GO_SERVICES.map((svc) => {
        const result = payload.sidecars?.[svc.key];
        return {
          name: svc.name,
          running: result?.status === "online",
          port: result?.port ?? svc.fallbackPort,
          url: result?.url ?? undefined,
          error: result?.error,
          role: svc.role,
          latency_ms: result?.latency_ms,
          detail: svc.detail,
          tier: svc.tier,
        };
      });
    } catch (error) {
      return GO_SERVICES.map((svc) => ({
        name: svc.name,
        running: false,
        port: svc.fallbackPort,
        role: svc.role,
        error: error instanceof Error ? error.message : "Health check failed",
        detail: svc.detail,
        tier: svc.tier,
      }));
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    const run = async () => {
      const list = await check(controller.signal);
      if (!cancelled) {
        setServices(list);
        publishSummary(list);
        setLoading(false);
        setLastChecked(Date.now());
      }
    };
    void run();
    const interval = setInterval(() => {
      void run();
    }, 15000);
    return () => {
      cancelled = true;
      controller.abort();
      clearInterval(interval);
    };
  }, [check, publishSummary]);

  const online = services.filter((s) => s.running).length;
  const total = GO_SERVICES.length;
  const ago = lastChecked ? Math.max(0, Math.round((Date.now() - lastChecked) / 1000)) : null;

  const handleRefresh = async () => {
    setLoading(true);
    const list = await check();
    setServices(list);
    publishSummary(list);
    setLoading(false);
    setLastChecked(Date.now());
  };

  return (
    <Card
      title={
        loading && services.length === 0 ? "Go Sidecars" : `Go Sidecars (${online}/${total} online)`
      }
      headerActions={
        <div className="flex items-center gap-2">
          {ago != null && ago >= 2 && (
            <span className="text-[11px] text-muted/60 tabular-nums">{ago}s ago</span>
          )}
          <button
            onClick={() => {
              void handleRefresh();
            }}
            className="p-1.5 rounded-lg bg-white/5 text-muted hover:text-white"
            title="Re-check Go services now"
          >
            <RefreshCw size={12} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      }
    >
      {loading ? (
        <p className="text-xs text-muted">Checking Go services...</p>
      ) : (
        <div className="space-y-2">
          {services.map((svc) => {
            // Signal discipline (T-PLT-85): red is reserved for an in-use
            // sidecar being down. Optional/reserved sidecars offline are
            // the normal state of spare capacity, so they render quiet.
            const alarm = !svc.running && svc.tier === "in-use";
            return (
            <div
              key={svc.name}
              className={`p-3 rounded-lg border ${
                svc.running
                  ? "border-green-500/20 bg-green-500/5"
                  : alarm
                    ? "border-red-500/20 bg-red-500/5"
                    : "border-white/10 bg-white/[0.02]"
              } ${!svc.running && svc.tier === "reserved" ? "opacity-70" : ""}`}
            >
              <div className="flex items-center gap-2 flex-wrap">
                {svc.running ? (
                  <CheckCircle size={14} className="text-green-400 shrink-0" />
                ) : (
                  <XCircle
                    size={14}
                    className={`${alarm ? "text-red-400" : "text-muted/50"} shrink-0`}
                  />
                )}
                <span className="text-xs font-medium text-white">{svc.name}</span>
                <span className="text-[10px] text-muted font-mono">:{svc.port}</span>
                <span
                  className={`text-[10px] px-1.5 py-0.5 rounded border ${TIER_CLASS[svc.tier]}`}
                >
                  {TIER_LABEL[svc.tier]}
                </span>
                <span className="text-[10px] text-muted/80 ml-auto">
                  {svc.role}
                  {svc.running && svc.latency_ms != null && (
                    <span className="text-emerald-300/80"> · {svc.latency_ms} ms</span>
                  )}
                </span>
              </div>
              <p className="text-[11px] text-muted/80 mt-1.5 leading-snug">{svc.detail}</p>
              {!svc.running && (
                <p
                  className={`text-[11px] mt-1 ${alarm ? "text-red-300" : "text-muted/60"}`}
                  title={svc.error}
                >
                  {svc.error ? "Unavailable" : "Offline"}
                </p>
              )}
            </div>
            );
          })}
        </div>
      )}
      <p className="text-[11px] text-muted mt-3 leading-snug">
        All seven listeners run inside one <code className="text-muted/80">go-studio</code> process
        -- only Worker and Gateway are required for full features; the rest are accelerators or
        spare capacity, so they never degrade overall health.
      </p>
    </Card>
  );
}
