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
import { interruptComfyUI, cancelComfyUI } from "@/services/api/integrations";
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

function extractPrompt(input: Record<string, unknown>): string {
  return typeof input.prompt === "string"
    ? input.prompt
    : typeof input.prompt_text === "string"
      ? input.prompt_text
      : "";
}

/** Consecutive error polls required before a generation is declared failed.
 * A single "error" status is not proof: callers use it for transient poll
 * failures too (the video page returns it when a progress fetch blips). A
 * real execution error is stored server-side and repeats on every poll. */
export const PROGRESS_ERROR_STRIKE_LIMIT = 3;

export type PollOutcome =
  | { kind: "progress"; step: number | null; totalSteps: number | null }
  | { kind: "completed" }
  | { kind: "failed"; error: string }
  | { kind: "waiting" };

/**
 * Decide what one progress poll means for the generation lifecycle.
 * Before T-PLT-161 the hook never read `status` at all, so an async
 * generation could never leave "running": the page's own result poll
 * completed and rendered the image while the hook sat on "Generating..."
 * forever, kept the Generate button disabled, and never wrote a history
 * entry.
 */
export function interpretProgressPoll(
  data: GenerationProgressResponse,
  consecutiveErrors: number,
): { outcome: PollOutcome; consecutiveErrors: number } {
  if (data.status === "completed") {
    return { outcome: { kind: "completed" }, consecutiveErrors: 0 };
  }
  if (data.status === "error") {
    const strikes = consecutiveErrors + 1;
    if (strikes >= PROGRESS_ERROR_STRIKE_LIMIT) {
      return {
        outcome: { kind: "failed", error: data.error ?? "Generation failed" },
        consecutiveErrors: strikes,
      };
    }
    return { outcome: { kind: "waiting" }, consecutiveErrors: strikes };
  }
  return {
    outcome: {
      kind: "progress",
      step: data.step ?? null,
      totalSteps: data.total_steps ?? null,
    },
    consecutiveErrors: 0,
  };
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
  // Live mirrors for the poll chain: the chain runs inside timers, where
  // render-closure state is stale by the time it is consulted.
  const statusRef = useRef<GenerationStatus>("idle");
  const promptRef = useRef("");
  const errorStrikesRef = useRef(0);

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
        if (cancelledRef.current) return;
        const { outcome, consecutiveErrors } = interpretProgressPoll(
          data,
          errorStrikesRef.current,
        );
        errorStrikesRef.current = consecutiveErrors;
        const elapsedSeconds = startTimeRef.current
          ? (Date.now() - startTimeRef.current) / 1000
          : null;

        if (outcome.kind === "completed") {
          statusRef.current = "completed";
          setState((prev) => ({
            ...prev,
            status: "completed",
            progress: 1,
            etaSeconds: 0,
            elapsedSeconds: elapsedSeconds ?? prev.elapsedSeconds,
            isCancellable: false,
          }));
          addToHistory({
            type,
            prompt: promptRef.current,
            model: modelName,
            status: "completed",
            createdAt: Date.now(),
            durationSeconds: elapsedSeconds ?? undefined,
          });
          return;
        }

        if (outcome.kind === "failed") {
          statusRef.current = "failed";
          setState((prev) => ({
            ...prev,
            status: "failed",
            error: outcome.error,
            elapsedSeconds: elapsedSeconds ?? prev.elapsedSeconds,
            isCancellable: false,
          }));
          addToHistory({
            type,
            prompt: promptRef.current,
            model: modelName,
            status: "failed",
            error: outcome.error,
            createdAt: Date.now(),
            durationSeconds: elapsedSeconds ?? undefined,
          });
          return;
        }

        if (outcome.kind === "waiting") {
          // Non-terminal poll error: keep the clock honest, keep polling.
          setState((prev) => ({
            ...prev,
            elapsedSeconds: elapsedSeconds ?? prev.elapsedSeconds,
          }));
          return;
        }

        const currentStep = outcome.step;
        const totalSteps = outcome.totalSteps;
        const percent =
          currentStep != null && totalSteps ? currentStep / totalSteps : null;

        let etaSeconds: number | null = null;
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
    [progressFn, modelName, type, addToHistory],
  );

  const schedulePoll = useCallback(
    (promptId: string, delayMs: number) => {
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
      pollTimerRef.current = setTimeout(() => {
        void pollProgress(promptId).then(() => {
          // Continue only while the generation is still live. The status
          // ref is read after the poll resolves; the previous version
          // consulted the render-closure state in the same tick, which
          // went stale and could stop the chain mid-run.
          if (statusRef.current === "running" || statusRef.current === "queued") {
            schedulePoll(promptId, 2000);
          }
        });
      }, delayMs);
    },
    [pollProgress],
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
      statusRef.current = "queued";
      promptRef.current = extractPrompt(input);
      errorStrikesRef.current = 0;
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

        statusRef.current = data.output_path ? "completed" : "running";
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
            prompt: extractPrompt(input),
            model: modelName,
            status: "completed",
            outputPath: data.output_path,
            createdAt: Date.now(),
            durationSeconds: (Date.now() - startTimeRef.current) / 1000,
          });
        }
      } catch (e) {
        const message = e instanceof Error ? e.message : "Generation failed";
        statusRef.current = "failed";
        setState((prev) => ({
          ...prev,
          status: "failed",
          error: message,
          isCancellable: false,
        }));
        addToHistory({
          type,
          prompt: extractPrompt(input),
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
    statusRef.current = "cancelled";
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }

    // Ask ComfyUI to interrupt the specific prompt first (queued prompts via
    // queue delete, running prompts via interrupt). Falls back to the generic
    // interrupt if the per-prompt endpoint is unavailable.
    const promptId = promptRef.current || state.promptId;
    let cancelled = false;
    if (promptId) {
      try {
        const result = await cancelComfyUI(promptId);
        cancelled = result.cancelled;
      } catch {
        // Per-prompt endpoint may not exist on older backends; fall back.
      }
    }
    if (!cancelled) {
      try {
        await interruptComfyUI();
      } catch {
        // Interrupt may fail if ComfyUI is already gone; that's fine.
      }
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
