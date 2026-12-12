/**
 * useGeneration — shared lifecycle hook for ComfyUI-based image/video generation.
 *
 * Handles the full generation flow for browser-agent-friendly UX:
 *  - Start generation (POST to backend, capture prompt_id)
 *  - Poll progress (with ETA estimation from step-based progress)
 *  - Cancel/interrupt in-flight generation (POST /api/services/comfyui/interrupt)
 *  - Track recent generation history (localStorage-backed, last 25 entries)
 *  - Surface actionable errors with clear recovery paths
 *
 * Callers pass a `startFn` that performs the actual POST and returns a
 * { prompt_id, output_path? } payload, plus an optional `progressFn` for
 * step-based progress tracking.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { interruptComfyUI } from "@/services/api/integrations";
import type { GenerationProgressResponse } from "@/services/api/types";

export type GenerationStatus =
  | "idle"
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export interface GenerationHistoryEntry {
  id: string;
  type: "image" | "video" | "music";
  prompt: string;
  model: string;
  status: GenerationStatus;
  outputPath?: string;
  createdAt: number;
  durationSeconds?: number;
  error?: string;
}

export interface GenerationState {
  status: GenerationStatus;
  promptId: string | null;
  progress: number; // 0-1
  currentStep: number | null;
  totalSteps: number | null;
  etaSeconds: number | null;
  elapsedSeconds: number | null;
  error: string | null;
  outputPath: string | null;
  isCancellable: boolean;
}

const STORAGE_KEY = "nma:generation_history";
const MAX_HISTORY = 25;

// ---- Standalone history persistence ---------------------------------------
// Pages that hand-roll their generation flow (MusicGenPage: synchronous
// POST + progress polling) can record into the same localStorage history
// without adopting the hook's job lifecycle. All helpers fail soft to
// session-only behavior when localStorage is unavailable.

export function readGenerationHistory(): GenerationHistoryEntry[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as GenerationHistoryEntry[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeGenerationHistory(entries: GenerationHistoryEntry[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(entries.slice(0, MAX_HISTORY)));
  } catch {
    // localStorage unavailable — history is session-only
  }
}

export function appendGenerationHistory(
  entry: Omit<GenerationHistoryEntry, "id" | "createdAt"> & { createdAt?: number },
): GenerationHistoryEntry[] {
  const full: GenerationHistoryEntry = {
    ...entry,
    id: `${entry.type}-${Date.now()}`,
    createdAt: entry.createdAt ?? Date.now(),
  };
  const next = [full, ...readGenerationHistory()].slice(0, MAX_HISTORY);
  writeGenerationHistory(next);
  return next;
}

/**
 * Merge server-side history (durable, primary) with browser-local entries
 * (fallback/cache) without duplicates. A local entry is dropped when a
 * server entry matches on status + outputPath, or status + prompt for
 * failures without an output. Result is newest-first, capped.
 */
export function mergeGenerationHistory(
  server: GenerationHistoryEntry[],
  local: GenerationHistoryEntry[],
): GenerationHistoryEntry[] {
  const serverKeys = new Set(
    server.map((e) => `${e.status}|${e.outputPath ?? ""}|${e.prompt}`),
  );
  const serverOutputKeys = new Set(
    server.filter((e) => e.outputPath).map((e) => `${e.status}|${e.outputPath}`),
  );
  const merged = [
    ...server,
    ...local.filter(
      (e) =>
        !serverKeys.has(`${e.status}|${e.outputPath ?? ""}|${e.prompt}`) &&
        !(e.outputPath && serverOutputKeys.has(`${e.status}|${e.outputPath}`)),
    ),
  ];
  return merged.sort((a, b) => b.createdAt - a.createdAt).slice(0, MAX_HISTORY);
}

/** Remove only one type's entries (other pages' history survives). */
export function clearGenerationHistoryForType(
  type: GenerationHistoryEntry["type"],
): GenerationHistoryEntry[] {
  const next = readGenerationHistory().filter((e) => e.type !== type);
  writeGenerationHistory(next);
  return next;
}

// Rough per-step durations (seconds) by model family, used for ETA when
// the backend doesn't report step timing.
function estimateStepSeconds(modelName: string): number {
  const lower = modelName.toLowerCase();
  if (lower.includes("flux")) return 4.5;
  if (lower.includes("sdxl")) return 1.2;
  if (lower.includes("stable")) return 1.0;
  if (lower.includes("wan")) return 3.0;
  if (lower.includes("ltx")) return 2.5;
  return 2.0;
}

export function useGeneration({
  type = "image",
  startFn,
  progressFn,
  modelName = "",
}: {
  type?: "image" | "video" | "music";
  startFn: (input: Record<string, unknown>) => Promise<{
    prompt_id?: string;
    output_path?: string | null;
  }>;
  progressFn?: (promptId: string) => Promise<GenerationProgressResponse>;
  modelName?: string;
}) {
  const [state, setState] = useState<GenerationState>({
    status: "idle",
    promptId: null,
    progress: 0,
    currentStep: null,
    totalSteps: null,
    etaSeconds: null,
    elapsedSeconds: null,
    error: null,
    outputPath: null,
    isCancellable: false,
  });

  const startTimeRef = useRef<number | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancelledRef = useRef(false);
  const historyRef = useRef<GenerationHistoryEntry[] | null>(null);

  // ---- History persistence -------------------------------------------------

  const loadHistory = (): GenerationHistoryEntry[] => readGenerationHistory();

  const saveHistory = useCallback((entries: GenerationHistoryEntry[]) => {
    writeGenerationHistory(entries);
  }, []);

  // Lazy-init history ref on first render
  useEffect(() => {
    historyRef.current ??= loadHistory();
  }, []);

  const history = historyRef.current ?? [];

  const addToHistory = useCallback(
    (entry: Omit<GenerationHistoryEntry, "id" | "createdAt"> & { createdAt?: number }) => {
      const full: GenerationHistoryEntry = {
        ...entry,
        id: `${type}-${Date.now()}`,
        createdAt: entry.createdAt ?? Date.now(),
      };
      historyRef.current = [full, ...(historyRef.current ?? [])].slice(0, MAX_HISTORY);
      saveHistory(historyRef.current);
    },
    [type, saveHistory],
  );

  const clearHistory = useCallback(() => {
    // Clear only this page type's entries so e.g. the image page cannot
    // wipe video/music history sharing the same storage key.
    historyRef.current = clearGenerationHistoryForType(type);
    saveHistory(historyRef.current);
  }, [type, saveHistory]);

  // ---- Progress polling ----------------------------------------------------

  const pollProgress = useCallback(
    async (promptId: string) => {
      if (!progressFn) return;
      try {
        const data = await progressFn(promptId);
        const currentStep = data.step ?? null;
        const totalSteps = data.total_steps ?? null;
        const percent =
          currentStep != null && totalSteps ? currentStep / totalSteps : null;

        let etaSeconds: number | null = null;
        let elapsedSeconds: number | null = null;

        if (startTimeRef.current) {
          elapsedSeconds = (Date.now() - startTimeRef.current) / 1000;
        }

        if (currentStep != null && totalSteps && percent != null && percent > 0 && percent < 1) {
          if (startTimeRef.current && currentStep > 0) {
            const elapsed = (Date.now() - startTimeRef.current) / 1000;
            const avgStepTime = elapsed / currentStep;
            const remainingSteps = totalSteps - currentStep;
            etaSeconds = avgStepTime * remainingSteps;
          } else {
            const stepSeconds = estimateStepSeconds(modelName);
            etaSeconds = stepSeconds * (totalSteps - (currentStep || 0));
          }
        }

        setState((prev) => ({
          ...prev,
          progress: percent ?? prev.progress,
          currentStep,
          totalSteps,
          etaSeconds,
          elapsedSeconds,
        }));
      } catch {
        // Progress poll failures are non-fatal; keep polling.
      }
    },
    [progressFn, modelName],
  );

  const schedulePoll = useCallback(
    (promptId: string, delayMs: number) => {
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
      pollTimerRef.current = setTimeout(() => {
        void pollProgress(promptId);
        // Continue polling while running or queued
        const st = state;
        if (st.status === "running" || st.status === "queued") {
          void schedulePoll(promptId, 2000);
        }
      }, delayMs);
    },
    [pollProgress, state.status],
  );

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
      cancelledRef.current = true;
    };
  }, []);

  // ---- Start generation ----------------------------------------------------

  const start = useCallback(
    async (input: Record<string, unknown>): Promise<void> => {
      cancelledRef.current = false;
      setState({
        status: "queued",
        promptId: null,
        progress: 0,
        currentStep: null,
        totalSteps: null,
        etaSeconds: null,
        elapsedSeconds: null,
        error: null,
        outputPath: null,
        isCancellable: false,
      });
      startTimeRef.current = Date.now();

      try {
        const data = await startFn(input);
        const promptId = data.prompt_id ?? null;

        // eslint-disable-next-line @typescript-eslint/no-unnecessary-condition
        if (cancelledRef.current) return;

        setState((prev) => ({
          ...prev,
          status: data.output_path ? "completed" : "running",
          promptId,
          outputPath: data.output_path ?? null,
          isCancellable: !!promptId && !data.output_path,
        }));

        if (promptId && !data.output_path) {
          void schedulePoll(promptId, 1000);
        } else if (data.output_path) {
          // Completed synchronously
          setState((prev) => ({ ...prev, status: "completed", progress: 1 }));
          addToHistory({
            type,
            prompt: String(
              typeof input.prompt === "string"
                ? input.prompt
                : typeof input.prompt_text === "string"
                  ? input.prompt_text
                  : "",
            ),
            model: modelName,
            status: "completed",
            outputPath: data.output_path,
            createdAt: Date.now(),
            durationSeconds: (Date.now() - startTimeRef.current) / 1000,
          });
        }
      } catch (e) {
        const message = e instanceof Error ? e.message : "Generation failed";
        setState((prev) => ({
          ...prev,
          status: "failed",
          error: message,
          isCancellable: false,
        }));
        addToHistory({
          type,
          prompt: String(
              typeof input.prompt === "string"
                ? input.prompt
                : typeof input.prompt_text === "string"
                  ? input.prompt_text
                  : "",
            ),
          model: modelName,
          status: "failed",
          error: message,
          createdAt: Date.now(),
          durationSeconds: startTimeRef.current
            ? (Date.now() - startTimeRef.current) / 1000
            : undefined,
        });
      }
    },
    [startFn, type, modelName, addToHistory, schedulePoll],
  );

  // ---- Cancel --------------------------------------------------------------

  const cancel = useCallback(async (): Promise<void> => {
    cancelledRef.current = true;
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }

    // Ask ComfyUI to interrupt the current prompt
    try {
      await interruptComfyUI();
    } catch {
      // Interrupt may fail if ComfyUI is already gone; that's fine.
    }

    setState((prev) => ({
      ...prev,
      status: "cancelled",
      isCancellable: false,
    }));

    if (state.promptId) {
      addToHistory({
        type,
        prompt: String(state.promptId),
        model: modelName,
        status: "cancelled",
        createdAt: Date.now(),
        durationSeconds: startTimeRef.current
          ? (Date.now() - startTimeRef.current) / 1000
          : undefined,
      });
    }
  }, [type, modelName, state.promptId, addToHistory]);

  // ---- Retry last failed generation ----------------------------------------

  const retryLast = useCallback(() => {
    const lastFailed = [...history].reverse().find((h) => h.status === "failed");
    return lastFailed;
  }, [history]);

  return {
    // State
    ...state,
    history,
    isGenerating: state.status === "running" || state.status === "queued",
    isComplete: state.status === "completed",
    isFailed: state.status === "failed",
    isCancelled: state.status === "cancelled",

    // Actions
    start,
    cancel,
    clearHistory,
    retryLast,

    // Helpers
    formatETA: (): string => {
      if (!state.etaSeconds) return "—";
      const m = Math.floor(state.etaSeconds / 60);
      const s = Math.floor(state.etaSeconds % 60);
      return m > 0 ? `${m}m ${s}s` : `${s}s`;
    },
    formatElapsed: (): string => {
      if (!state.elapsedSeconds) return "—";
      const m = Math.floor(state.elapsedSeconds / 60);
      const s = Math.floor(state.elapsedSeconds % 60);
      return m > 0 ? `${m}m ${s}s` : `${s}s`;
    },
  };
}
