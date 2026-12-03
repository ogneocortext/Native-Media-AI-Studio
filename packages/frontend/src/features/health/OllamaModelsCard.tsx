import { useState, useEffect } from "react";
import { Cpu, Loader2 } from "lucide-react";
import { Card } from "../../components/common";
import { useHealthStore } from "../../state/healthStore";
import { usePolling } from "../../hooks";
import { formatElapsed } from "../../utils/format";
import type { DiagnosticsModelsResponse } from "../../services/api";

type ModelActivity = NonNullable<DiagnosticsModelsResponse["activity"]>[string];

export function OllamaModelsCard() {
  const [now, setNow] = useState(Date.now());
  const fetchOllamaModels = useHealthStore((s) => s.fetchOllamaModels);
  const granular = useHealthStore((s) => s.granular);

  usePolling(fetchOllamaModels, {
    intervalMs: 15000,
    leaderChannel: "health-ollama-models",
  });
  useEffect(() => {
    const clock = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(clock);
  }, []);

  const data = granular.ollamaModels ?? { loaded: false, models: [], activity: {} };
  const models = data.models;
  const activity = data.activity ?? {};

  return (
    <Card
      className="ollama-card mb-6"
      title="Ollama Models (Loaded in VRAM)"
      icon={<Cpu size={16} className="text-violet-400" />}
    >
      {models.length === 0 ? (
        <div className="flex items-center gap-2.5 text-sm text-muted">
          <Cpu size={14} className="text-violet-400/60 shrink-0" />
          <span>
            No model currently loaded in VRAM. A model loads on first request and may persist for
            a while.
          </span>
        </div>
      ) : (
        <div className="space-y-2">
          {models.map((m) => {
            const active = activity[m.name] as ModelActivity | undefined;
            const elapsed = active?.started_at ? Math.floor(now / 1000 - active.started_at) : null;
            return (
              <div
                key={m.name}
                className={`p-3 rounded-lg border ${
                  active ? "border-yellow-500/30 bg-yellow-500/5" : "border-white/5 bg-white/[0.02]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <div
                      className={`w-2.5 h-2.5 rounded-full ${
                        active ? "bg-yellow-400 animate-pulse" : "bg-emerald-400"
                      }`}
                    />
                    <span className="text-sm font-medium">{m.name}</span>
                  </div>
                  <span className="text-xs text-muted">{m.vram_mb}MB VRAM</span>
                </div>
                {active && (
                  <div className="mt-2 pl-4 flex items-center gap-2">
                    <Loader2 size={12} className="animate-spin text-yellow-400" />
                    <span className="text-xs text-yellow-300 capitalize">{active.task}</span>
                    {active.description && (
                      <span className="text-xs text-muted truncate flex-1">
                        — {active.description}
                      </span>
                    )}
                    {elapsed != null && (
                      <span className="text-xs text-yellow-400/70 font-mono">
                        {formatElapsed(elapsed)}
                      </span>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
