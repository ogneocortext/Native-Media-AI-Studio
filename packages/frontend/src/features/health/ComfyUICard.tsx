import {
  Play,
  Square,
  RefreshCw,
  Download,
  Loader2,
  Wifi,
  WifiOff,
  CheckCircle,
  AlertTriangle,
  LoaderCircle,
  Clock,
  Copy,
} from "lucide-react";
import { Card } from "../../components/common";
import { parseVRAMStatus } from "./utils";
import type { ComfyUIStatus } from "../../services/api";

export interface ComfyUICardProps {
  status: ComfyUIStatus | null;
  loading: boolean;
  action: string | null;
  vramStatus: Record<string, unknown> | null;
  onAction: (action: "start" | "stop" | "restart" | "update") => void;
}

export function ComfyUICard({ status, loading, action, vramStatus, onAction }: ComfyUICardProps) {
  if (!status?.installed) return null;

  const isStarting = status.startup_state === "starting";
  const isReady = status.startup_state === "ready";
  const isError = status.startup_state === "error";

  return (
    <Card className="comfy-card lg:col-span-1">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <div
            className={`w-10 h-10 rounded-lg flex items-center justify-center ${
              status.running || isReady
                ? "bg-green-500/20"
                : isStarting
                  ? "bg-amber-500/20"
                  : "bg-red-500/20"
            }`}
          >
            {status.running || isReady ? (
              <Wifi size={20} className="text-green-400" />
            ) : isStarting ? (
              <LoaderCircle size={14} className="animate-spin text-amber-400" />
            ) : (
              <WifiOff size={20} className="text-red-400" />
            )}
          </div>
          <div>
            <h3 className="font-semibold text-sm">ComfyUI</h3>
            <p className="text-xs text-muted">
              {isStarting
                ? `Starting… (${Math.floor((status.startup_elapsed_seconds ?? 0) / 60)}m ${Math.floor((status.startup_elapsed_seconds ?? 0) % 60)}s)`
                : isError
                  ? "Startup failed — check logs below"
                  : status.running
                    ? `Running on port ${status.port}`
                    : "Not running — click Start below"}
              {status.version.version && ` • v${status.version.version.replace(/^v+/, "")}`}
            </p>
            {isStarting && status.startup_logs && status.startup_logs.length > 0 && (
              <div className="mt-1">
                <span className="text-[10px] text-amber-300/70 truncate w-48 block">
                  {status.startup_logs[status.startup_logs.length - 1]}
                </span>
              </div>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {!status.running && !isReady ? (
            <button
              onClick={() => onAction("start")}
              disabled={loading || isStarting}
              className="btn btn-primary btn-sm flex items-center gap-2"
            >
              {loading && action === "start" ? (
                <Loader2 size={14} className="animate-spin" />
              ) : isStarting ? (
                <Clock size={14} className="text-amber-400" />
              ) : (
                <Play size={14} />
              )}
              {isStarting ? "Starting…" : "Start"}
            </button>
          ) : (
            <>
              <button
                onClick={() => onAction("stop")}
                disabled={loading}
                className="btn btn-secondary btn-sm flex items-center gap-2"
              >
                {loading && action === "stop" ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <Square size={14} />
                )}
                Stop
              </button>
              <button
                onClick={() => onAction("restart")}
                disabled={loading}
                className="btn btn-secondary btn-sm flex items-center gap-2"
                title="Restart ComfyUI"
              >
                {loading && action === "restart" ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : (
                  <RefreshCw size={14} />
                )}
                Restart
              </button>
            </>
          )}
          <button
            onClick={() => onAction("update")}
            disabled={loading}
            className="btn btn-ghost btn-sm flex items-center gap-2"
            title="Update ComfyUI via git pull"
          >
            {loading && action === "update" ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Download size={14} />
            )}
            Update
          </button>
        </div>
      </div>

      {(
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs text-muted pt-3 border-t border-border">
          <div className="flex items-center gap-4">
            {status.version.behind_remote !== undefined && status.version.behind_remote > 0 && (
              <span className="text-yellow-400 flex items-center gap-1">
                <RefreshCw size={12} />
                {status.version.behind_remote} update{status.version.behind_remote > 1 ? "s" : ""}{" "}
                available
              </span>
            )}
            {status.version.up_to_date && (
              <span className="text-green-400 flex items-center gap-1">
                <CheckCircle size={12} />
                Up to date
              </span>
            )}
          </div>
          {status.version.up_to_date ||
          (status.version.behind_remote !== undefined &&
            status.version.behind_remote > 0) ? null : (
            <span className="text-gray-400">{status.version.version}</span>
          )}
        </div>
      )}

      {/* VRAM + uptime row */}
      {(() => {
        const vram = parseVRAMStatus(vramStatus);
        return (
          <div className="flex items-center justify-between text-xs text-muted mt-2">
            <div>
              {status.running && status.uptime_seconds && (
                <span>
                  Uptime: {Math.floor(status.uptime_seconds / 60)}m{" "}
                  {Math.floor(status.uptime_seconds % 60)}s{status.pid && ` • PID: ${status.pid}`}
                </span>
              )}
              {isStarting && (
                <span className="flex items-center gap-1 text-amber-400">
                  <Clock size={12} />
                  Starting up…{status.startup_elapsed_seconds && ` (${Math.floor(status.startup_elapsed_seconds / 60)}m ${Math.floor(status.startup_elapsed_seconds % 60)}s elapsed)`}
                </span>
              )}
              {!status.running && !isStarting && !isReady && (
                <>
                  <AlertTriangle size={12} className="text-amber-400" />
                  <span className="ml-1">
                    ComfyUI is offline — image/video generation will fail
                  </span>
                </>
              )}
              {isError && (
                <>
                  <AlertTriangle size={12} className="text-red-400" />
                  <span className="ml-1">
                    Startup failed — check the log stream below
                  </span>
                </>
              )}
            </div>
            {vram && (
              <span className="flex items-center gap-1">
                <span
                  className={`w-2 h-2 rounded-full ${
                    vram.percent > 80
                      ? "bg-red-400"
                      : vram.percent > 60
                        ? "bg-yellow-400"
                        : "bg-green-400"
                  }`}
                />
                VRAM: {vram.percent}% ({Math.round(vram.free_mb / 1024)}GB free)
              </span>
            )}
          </div>
        );
      })()}

      {/* Startup log stream */}
      {isStarting && status.startup_logs && status.startup_logs.length > 0 && (
        <div className="mt-3">
          <div className="flex justify-between items-center mb-1">
            <span className="text-xs font-medium text-muted">Startup log</span>
            <button
              onClick={() => {
                void navigator.clipboard.writeText((status.startup_logs ?? []).join("\n"));
              }}
              className="btn btn-ghost btn-xs text-muted hover:text-amber-400"
              title="Copy startup log"
            >
              <Copy size={12} />
            </button>
          </div>
          <div className="h-24 overflow-y-auto bg-black/20 rounded p-2 text-[10px] font-mono text-amber-200/90 border border-amber-500/20">
            {status.startup_logs.map((line, i) => (
              <div key={i} className="truncate mb-0.5">
                {line}
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}
