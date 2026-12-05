import { Card } from "../../components/common";
import { Terminal, XCircle, AlertTriangle, CheckCircle } from "lucide-react";
import { useState } from "react";

export interface ActionLogEntry {
  time: string;
  message: string;
  type: string;
}

export interface ActionLogProps {
  logs: ActionLogEntry[];
  onClear: () => void;
}

const SEVERITY_CHIPS = [
  { value: "all", label: "All", icon: null },
  { value: "error", label: "Errors", icon: <XCircle size={12} className="text-red-400" /> },
  { value: "warning", label: "Warnings", icon: <AlertTriangle size={12} className="text-yellow-400" /> },
  { value: "success", label: "Success", icon: <CheckCircle size={12} className="text-green-400" /> },
] as const;

export function ActionLog({ logs, onClear }: ActionLogProps) {
  const [filter, setFilter] = useState<"all" | "error" | "warning" | "success">("all");

  const filteredLogs = filter === "all" ? logs : logs.filter((l) => l.type === filter);
  const counts = {
    all: logs.length,
    error: logs.filter((l) => l.type === "error").length,
    warning: logs.filter((l) => l.type === "warning").length,
    success: logs.filter((l) => l.type === "success").length,
  };

  return (
    <Card className="mb-6">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <Terminal size={16} className="text-indigo-400" />
          <h3 className="font-semibold text-sm">Action Log</h3>
          {logs.length > 0 && <span className="text-xs text-muted">({logs.length} entries)</span>}
        </div>
        <div className="flex items-center gap-1">
          {SEVERITY_CHIPS.map((chip) => {
            const active = filter === chip.value;
            const count = counts[chip.value];
            return (
              <button
                key={chip.value}
                onClick={() => setFilter(chip.value)}
                className={`text-xs px-2 py-1 rounded-md flex items-center gap-1.5 transition-colors ${
                  active
                    ? "bg-indigo-600 text-white"
                    : "bg-white/5 border border-white/10 text-muted hover:text-white hover:bg-white/10"
                }`}
                title={`Show ${chip.label} (${count})`}
              >
                {chip.icon && <span className="mr-0.5">{chip.icon}</span>}
                {chip.label}
                {count > 0 && chip.value !== "all" && (
                  <span className="text-[10px] opacity-70">{count}</span>
                )}
              </button>
            );
          })}
          {logs.length > 0 && (
            <button
              onClick={onClear}
              className="text-xs text-muted hover:text-white transition-colors"
            >
              Clear
            </button>
          )}
        </div>
      </div>
      <div className="bg-gray-900 rounded-lg p-3 max-h-48 overflow-y-auto font-mono text-xs">
        {filteredLogs.length > 0 ? (
          filteredLogs.map((log, i) => (
            <div
              key={i}
              className={`flex gap-2 ${
                log.type === "error"
                  ? "text-red-400"
                  : log.type === "warning"
                    ? "text-yellow-400"
                    : log.type === "success"
                      ? "text-green-400"
                      : "text-gray-400"
              }`}
            >
              <span className="text-gray-600 shrink-0">[{log.time}]</span>
              <span>{log.message}</span>
            </div>
          ))
        ) : (
          <div className="text-center py-4 text-muted text-xs">
            {filter === "all"
              ? "No events yet — health checks, stream reconnects, and service actions will appear here."
              : `No ${filter} entries — try a different filter.`}
          </div>
        )}
      </div>
    </Card>
  );
}
