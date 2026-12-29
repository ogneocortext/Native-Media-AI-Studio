import { useState, useEffect, useCallback, useRef } from "react";
import { CpuIcon, MemoryStick, Activity, Thermometer, RefreshCw, Settings } from "lucide-react";
import { Card } from "../../components/common";
import { useHealthStore } from "../../state/healthStore";
import { usePolling } from "../../hooks";
import { getApiBaseUrl } from "../../services/portConfig";
import type { GPUSnapshot } from "../../services/api";
import { getUsageColor, getUsageTextColor } from "./utils";
import { getVramSettings, updateVramSettings, type VramSettings } from "../../services/api/vram-settings";

const WORKLOAD_LABELS: Record<string, string> = {
  idle: "Idle",
  llm_inference: "LLM Inference",
  render_3d: "3D Render",
  image_generation: "Image Generation",
  music_generation: "Music Generation",
  audio_analysis: "Audio Analysis",
  lipsync: "Lip Sync",
};

const WORKLOAD_COLORS: Record<string, string> = {
  idle: "text-emerald-400 border-emerald-500/20",
  llm_inference: "text-violet-400 border-violet-500/20",
  render_3d: "text-blue-400 border-blue-500/20",
  image_generation: "text-pink-400 border-pink-500/20",
  music_generation: "text-orange-400 border-orange-500/20",
  audio_analysis: "text-cyan-400 border-cyan-500/20",
  lipsync: "text-rose-400 border-rose-500/20",
};

export function GPUCard() {
  const [gpu, setGpu] = useState<GPUSnapshot | null>(null);
  const fetchGPUData = useHealthStore((s) => s.fetchGPUData);
  const fetchVRAM = useHealthStore((s) => s.fetchVRAMStatus);
  const granular = useHealthStore((s) => s.granular);

  // VRAM settings (editable thresholds/headroom)
  const [vramSettings, setVramSettingsState] = useState<VramSettings | null>(null);
  const [vramSettingsLoading, setVramSettingsLoading] = useState(false);
  const [vramSettingsSaving, setVramSettingsSaving] = useState(false);
  const [vramSettingsError, setVramSettingsError] = useState<string | null>(null);
  const [vramSettingsSaved, setVramSettingsSaved] = useState(false);
  const [vramSettingsErrors, setVramSettingsErrors] = useState<Record<string, string>>({});

  // Shared poller: pauses when the tab is hidden/offline, backs off on
  // failure, and elects one leader tab — instead of a raw setInterval.
  usePolling(fetchGPUData, { intervalMs: 10000, leaderChannel: "health-gpu-card" });

  useEffect(() => {
    const snapshot = granular.gpu.snapshot;
    if (snapshot) setGpu(snapshot);
  }, [granular.gpu.snapshot]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setVramSettingsLoading(true);
      try {
        const data = await getVramSettings();
        if (!cancelled) setVramSettingsState(data.vram_settings);
      } catch {
        /* ignore - VRAM settings are optional enhancement */
      } finally {
        if (!cancelled) setVramSettingsLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  // Reset "saved" indicator when user makes a change, so the badge doesn't
  // linger after edits.
  useEffect(() => {
    setVramSettingsSaved(false);
    setVramSettingsError(null);
  }, [vramSettings]);

  const manager = granular.manager ?? null;
  const hasManager = manager != null && Object.keys(manager).length > 0;

  const handleOffloadOllama = useCallback(async () => {
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/integrations/vram/offload-ollama`, {
        method: "POST",
      });
      if (res.ok) await fetchVRAM();
    } catch {
      /* ignore */
    }
  }, [fetchVRAM]);

  const handleReloadOllama = useCallback(async () => {
    try {
      const res = await fetch(`${getApiBaseUrl()}/api/integrations/vram/reload-ollama`, {
        method: "POST",
      });
      if (res.ok) await fetchVRAM();
    } catch {
      /* ignore */
    }
  }, [fetchVRAM]);

  const handleSaveVramSettings = useCallback(async () => {
    if (!vramSettings) return;
    setVramSettingsSaving(true);
    setVramSettingsError(null);
    setVramSettingsSaved(false);
    setVramSettingsErrors({});

    // Cross-field validation: thresholds must be ordered
    const errors: Record<string, string> = {};
    const { VRAM_WARNING, VRAM_CRITICAL, VRAM_AVAILABLE } = vramSettings;
    if (VRAM_AVAILABLE >= VRAM_WARNING) {
      errors.VRAM_AVAILABLE = "Available threshold must be below warning threshold";
    }
    if (VRAM_WARNING >= VRAM_CRITICAL) {
      errors.VRAM_WARNING = "Warning threshold must be below critical threshold";
      errors.VRAM_CRITICAL = "Critical threshold must be above warning threshold";
    }
    if (Object.keys(errors).length > 0) {
      setVramSettingsErrors(errors);
      setVramSettingsSaving(false);
      return;
    }

    try {
      const result = await updateVramSettings(vramSettings);
      setVramSettingsSaved(true);
      setVramSettingsState(result.vram_settings);
    } catch (err: unknown) {
      setVramSettingsError(
        err instanceof Error ? err.message : "Failed to save VRAM settings",
      );
    } finally {
      setVramSettingsSaving(false);
    }
  }, [vramSettings]);

  const workload = (manager?.current_workload ?? "idle") as string;
  const hasWorkload = hasManager && manager.current_workload != null;
  const workloadLabel = WORKLOAD_LABELS[workload] ?? workload;

  // VRAM-manager section — shared by both the available and unavailable
  // branches so workload/model state still renders if NVML is missing.
  const managerSection = hasManager ? (
    <div className="space-y-3 pt-3 border-t border-white/5">
      <div className="flex justify-between text-sm">
        <span className="text-muted flex items-center gap-1">
          <CpuIcon size={12} /> Workload
        </span>
        <span
          className={`font-bold tabular-nums ${WORKLOAD_COLORS[workload] ?? WORKLOAD_COLORS.idle}`}
        >
          {hasWorkload ? workloadLabel : "—"}
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <ModelPill
          label="Ollama"
          loaded={manager.ollama_loaded === true}
          hasData
          onOffload={() => {
            void handleOffloadOllama();
          }}
          onReload={() => {
            void handleReloadOllama();
          }}
        />
        <ModelPill label="Atomic Chat" loaded={manager.atomic_chat_loaded === true} hasData />
        <ModelPill
          label="ComfyUI"
          loaded={manager.comfyui_models_loaded === true}
          busy={manager.comfyui_busy === true}
          hasData
        />
        <ModelPill label="Music Gen" loaded={manager.music_gen_running === true} hasData />
      </div>

      {/* VRAM thresholds configuration */}
      {vramSettings && (
        <div className="mt-4 pt-3 border-t border-white/5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-muted flex items-center gap-1">
              <Settings size={12} /> VRAM Thresholds
            </span>
            {vramSettingsLoading ? (
              <span className="text-[10px] text-amber-400">Loading…</span>
            ) : vramSettingsSaved ? (
              <span className="text-[10px] text-emerald-400">Saved</span>
            ) : null}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <VramSettingField
              id="vram-warning-threshold"
              label="Warning threshold (%)"
              value={vramSettings.VRAM_WARNING}
              onChange={(v) =>
                setVramSettingsState({ ...vramSettings, VRAM_WARNING: v })
              }
              error={vramSettingsErrors.VRAM_WARNING}
              min={50}
              max={99}
              step={1}
            />
            <VramSettingField
              id="vram-critical-threshold"
              label="Critical threshold (%)"
              value={vramSettings.VRAM_CRITICAL}
              onChange={(v) =>
                setVramSettingsState({ ...vramSettings, VRAM_CRITICAL: v })
              }
              error={vramSettingsErrors.VRAM_CRITICAL}
              min={60}
              max={99}
              step={1}
            />
            <VramSettingField
              id="vram-available-threshold"
              label="Available threshold (%)"
              value={vramSettings.VRAM_AVAILABLE}
              onChange={(v) =>
                setVramSettingsState({ ...vramSettings, VRAM_AVAILABLE: v })
              }
              error={vramSettingsErrors.VRAM_AVAILABLE}
              min={10}
              max={80}
              step={1}
            />
            <VramSettingField
              id="vram-comfyui-headroom"
              label="ComfyUI headroom (MB)"
              value={vramSettings.COMFYUI_ADDON_HEADROOM_MB}
              onChange={(v) =>
                setVramSettingsState({
                  ...vramSettings,
                  COMFYUI_ADDON_HEADROOM_MB: v,
                })
              }
              min={0}
              max={4096}
              step={256}
            />
            <VramSettingField
              id="vram-kv-cache-headroom"
              label="KV cache headroom (MB)"
              value={vramSettings.KV_CACHE_HEADROOM_MB}
              onChange={(v) =>
                setVramSettingsState({
                  ...vramSettings,
                  KV_CACHE_HEADROOM_MB: v,
                })
              }
              min={64}
              max={2048}
              step={64}
            />
          </div>
          <div className="flex items-center gap-3 mt-2">
            <button
              onClick={() => void handleSaveVramSettings()}
              disabled={vramSettingsSaving}
              className={
                vramSettingsSaving
                  ? "px-3 py-1 text-xs font-medium rounded border bg-gray-600 text-gray-400 cursor-not-allowed"
                  : "px-3 py-1 text-xs font-medium rounded border bg-violet-500/20 text-violet-400 border-violet-500/30 hover:bg-violet-500/30 hover:text-violet-300"
              }
            >
              {vramSettingsSaving ? "Saving…" : "Save VRAM settings"}
            </button>
            {vramSettingsError && (
              <span className="text-[10px] text-red-400">{vramSettingsError}</span>
            )}
            {vramSettingsSaved && (
              <span className="text-[10px] text-emerald-400">Changes applied live</span>
            )}
          </div>
        </div>
      )}
    </div>
  ) : null;

  // gpu is null until the first snapshot lands — show a neutral checking
  // state rather than a false "NVML missing" alarm.
  if (gpu === null) {
    return (
      <Card>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-purple-500/20 flex items-center justify-center">
              <CpuIcon size={20} className="text-purple-400" />
            </div>
            <div>
              <h3 className="font-semibold text-sm">GPU</h3>
              <p className="text-xs text-muted">Checking…</p>
            </div>
          </div>
          <button
            onClick={() => {
              void fetchGPUData();
            }}
            className="h-6 w-6 flex items-center justify-center rounded text-muted hover:text-white hover:bg-white/10"
            title="Refresh GPU data"
            aria-label="Refresh GPU data"
          >
            <RefreshCw size={14} />
          </button>
        </div>
        {managerSection}
      </Card>
    );
  }

  if (!gpu.available) {
    return (
      <Card>
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-purple-500/20 flex items-center justify-center">
              <CpuIcon size={20} className="text-purple-400" />
            </div>
            <div>
              <h3 className="font-semibold text-sm">GPU</h3>
              <p className="text-xs text-muted">Not available</p>
            </div>
          </div>
          <button
            onClick={() => {
              void fetchGPUData();
            }}
            className="h-6 w-6 flex items-center justify-center rounded text-muted hover:text-white hover:bg-white/10"
            title="Refresh GPU data"
            aria-label="Refresh GPU data"
          >
            <RefreshCw size={14} />
          </button>
        </div>
        <p className="text-xs text-muted">
          GPU monitoring requires NVIDIA drivers with NVML support
        </p>
        {managerSection}
      </Card>
    );
  }

  const memPercent = gpu.memory_percent || 0;
  const tempC = gpu.temperature_c;
  const utilPct = gpu.gpu_utilization;
  const tempColor =
    tempC == null ? "#6b7280" : tempC > 80 ? "#ef4444" : tempC > 70 ? "#f59e0b" : "#22c55e";
  const formatGB = (mb: number) =>
    mb >= 1024 ? `${(mb / 1024).toFixed(1)} GB` : `${Math.round(mb)} MB`;

  return (
    <Card>
      <div className="flex items-center justify-between gap-2 mb-4">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-lg bg-purple-500/20 flex items-center justify-center shrink-0">
            <CpuIcon size={20} className="text-purple-400" />
          </div>
          <div className="min-w-0">
            <h3 className="font-semibold text-sm truncate">{gpu.name ?? "GPU"}</h3>
            <p className="text-xs text-muted tabular-nums truncate">
              {formatGB(gpu.memory_free_mb)} free / {formatGB(gpu.memory_total_mb)} total
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span
            className="text-xs px-2 py-1 rounded-full font-medium tabular-nums"
            style={{
              background: `${getUsageColor(memPercent)}20`,
              color: getUsageTextColor(memPercent),
            }}
          >
            {memPercent.toFixed(1)}%
          </span>
          <a
            href="/gpu"
            className="text-[11px] text-violet-300 hover:text-violet-200"
            title="Open full GPU monitor"
          >
            Details →
          </a>
          <button
            onClick={() => {
              void fetchGPUData();
            }}
            className="h-6 w-6 flex items-center justify-center rounded text-muted hover:text-white hover:bg-white/10"
            title="Refresh GPU data"
            aria-label="Refresh GPU data"
          >
            <RefreshCw size={14} />
          </button>
        </div>
      </div>

      {/* VRAM Usage */}
      <div className="space-y-3">
        <div>
          <div className="flex justify-between text-sm mb-1">
            <span className="text-muted flex items-center gap-1">
              <MemoryStick size={12} /> VRAM
            </span>
            <span className="font-bold">{memPercent.toFixed(1)}%</span>
          </div>
          <div className="h-2.5 bg-background rounded-full overflow-hidden">
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{ width: `${memPercent}%`, background: getUsageColor(memPercent) }}
            />
          </div>
          <p className="text-[11px] text-muted mt-1 tabular-nums">
            {formatGB(gpu.memory_total_mb - gpu.memory_free_mb)} used
          </p>
        </div>

        {/* GPU Utilization */}
        <div>
          <div className="flex justify-between text-sm mb-1">
            <span className="text-muted flex items-center gap-1">
              <Activity size={12} /> GPU Utilization
            </span>
            <span className="font-bold">{utilPct == null ? "n/a" : `${utilPct}%`}</span>
          </div>
          <div className="h-2.5 bg-background rounded-full overflow-hidden">
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${utilPct ?? 0}%`,
                background: utilPct == null ? "#6b7280" : getUsageColor(utilPct),
              }}
            />
          </div>
          {utilPct == null && <p className="text-[11px] text-muted mt-1">sensor unavailable</p>}
        </div>

        {/* Temperature */}
        <div className="flex items-center justify-between">
          <span className="text-sm text-muted flex items-center gap-1">
            <Thermometer size={12} /> Temperature
          </span>
          <span
            className="font-bold tabular-nums"
            style={{ color: tempColor }}
            title={
              tempC == null
                ? "Sensor unavailable"
                : tempC >= 80
                  ? "Hot — approaching throttle"
                  : tempC >= 70
                    ? "Warm"
                    : "Normal"
            }
          >
            {tempC == null ? "n/a" : `${tempC}°C`}
          </span>
        </div>

        {managerSection}
        {/* Per-process detail lives on the GPU Monitor page (the card
            header links there); this card is the glanceable summary
            (T-PLT-86). */}
      </div>
    </Card>
  );
}

interface ModelPillProps {
  label: string;
  loaded: boolean;
  busy?: boolean;
  hasData: boolean;
  onOffload?: () => void;
  onReload?: () => void;
}

function ModelPill({ label, loaded, busy, hasData, onOffload, onReload }: ModelPillProps) {
  const canOffload = loaded && hasData && !!onOffload;
  const canReload = !loaded && hasData && !!onReload;

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted min-w-0 truncate">{label}</span>
        <span
          className={`text-[10px] font-bold px-1.5 py-0.5 rounded shrink-0 ${
            hasData
              ? loaded
                ? "bg-green-500/20 text-green-400"
                : "bg-red-500/20 text-red-400"
              : "bg-white/10 text-muted"
          }`}
        >
          {hasData ? (loaded ? "Loaded" : "Unloaded") : "—"}
        </span>
      </div>
      {busy && hasData && (
        <span className="text-[10px] text-amber-400 flex items-center gap-1">
          <Activity size={10} /> Busy
        </span>
      )}
      {!hasData && (
        <span className="text-[10px] text-muted/50 flex items-center gap-1">No data</span>
      )}
      {(canOffload || canReload) && (
        <div className="flex gap-1">
          {canOffload && (
            <button
              onClick={onOffload}
              className="text-[10px] px-2 py-1 rounded bg-red-500/20 text-red-400 hover:bg-red-500/40 hover:text-red-300 border border-red-500/30 disabled:opacity-50"
              title="Offload Ollama to free VRAM"
            >
              Offload
            </button>
          )}
          {canReload && (
            <button
              onClick={onReload}
              className="text-[10px] px-2 py-1 rounded bg-emerald-500/20 text-emerald-400 hover:bg-emerald-500/40 hover:text-emerald-300 border border-emerald-500/30 disabled:opacity-50"
              title="Reload Ollama to GPU"
            >
              Reload
            </button>
          )}
        </div>
      )}
    </div>
  );
}

interface VramSettingFieldProps {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min: number;
  max: number;
  step: number;
  id: string;
  error?: string;
}

function VramSettingField({
  label,
  value,
  onChange,
  min,
  max,
  step,
  id,
  error,
}: VramSettingFieldProps) {
  const debounceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Clear pending debounce on unmount so we don't call setState on unmounted
  useEffect(() => {
    return () => {
      if (debounceTimer.current) clearTimeout(debounceTimer.current);
    };
  }, []);

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-[10px] text-muted">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          type="number"
          value={value}
          onChange={(e) => {
            const v = parseFloat(e.target.value);
            if (!isNaN(v) && v >= min && v <= max) {
              if (debounceTimer.current) clearTimeout(debounceTimer.current);
              debounceTimer.current = setTimeout(() => onChange(v), 300);
            }
          }}
          onBlur={() => {
            // Commit immediately on blur so the final value is always saved
            const v = parseFloat(
              (document.getElementById(id) as HTMLInputElement | null)?.value ?? "",
            );
            if (!isNaN(v) && v >= min && v <= max) {
              if (debounceTimer.current) clearTimeout(debounceTimer.current);
              onChange(v);
            }
          }}
          min={min}
          max={max}
          step={step}
          className={
            "w-full px-2 py-1 text-xs bg-gray-900 rounded focus:border-violet-500 focus:outline-none " +
            (error
              ? "text-red-400 border-red-500/50"
              : "text-gray-300 border-gray-700")
          }
        />
        {error && (
          <span className="text-[10px] text-red-400 mt-0.5">{error}</span>
        )}
      </div>
    </div>
  );
}
