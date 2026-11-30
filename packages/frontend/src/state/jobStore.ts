/**
 * Zustand store for job queue management.
 * Provides centralized job state with SSE real-time updates.
 */

import { create } from "zustand";
import { useMemo } from "react";
import { fetchPortConfig } from "../services/portConfig";
import type { Job, QueueStats } from "../services/api";
import {
  fetchJobs,
  fetchQueueStats,
  createJob as apiCreateJob,
  cancelJob as apiCancelJob,
  retryJob as apiRetryJob,
  deleteJob as apiDeleteJob,
  clearCompletedJobs as apiClearCompletedJobs,
  clearFailedJobs as apiClearFailedJobs,
} from "../services/api";
import { JobStatus, type JobType } from "@shared/types";
import { sseService } from "../services/sseService";
import { describeNotification } from "./notificationFormat";

const AUTO_REFRESH_INTERVAL_MS = 5000;
// Idle cadence for the SSE-disconnected fallback: when the queue has no
// active jobs, a 5s poll buys nothing, so the fallback slows to 30s.
// Active work, or a queue state never yet fetched, keeps the fast cadence.
const IDLE_REFRESH_INTERVAL_MS = 30000;
let lastAutoRefreshAt = 0;

function hasActiveJobs(state: JobState): boolean {
  return state.jobs.some(
    (j) =>
      j.status === JobStatus.PENDING ||
      j.status === JobStatus.QUEUED ||
      j.status === JobStatus.RUNNING ||
      j.status === JobStatus.RETRYING,
  );
}

// SSE subscriptions installed by connectSSE (released on disconnect).
let sseSubscriptions: {
  unsubMessage: () => void;
  unsubState: () => void;
} | null = null;

interface JobState {
  jobs: Job[];
  stats: QueueStats | null;
  currentJob: Job | null;
  isLoading: boolean;
  error: string | null;
  sseConnected: boolean;
  selectedJobId: string | null;

  // Actions
  setJobs: (jobs: Job[]) => void;
  addJob: (job: Job) => void;
  updateJob: (jobId: string, updates: Partial<Job>) => void;
  removeJob: (jobId: string) => void;
  setStats: (stats: QueueStats) => void;
  fetchJobs: () => Promise<void>;
  createJob: (
    jobType: string,
    params: Record<string, unknown>,
    maxRetries?: number,
  ) => Promise<Job>;
  cancelJob: (jobId: string) => Promise<void>;
  retryJob: (jobId: string) => Promise<void>;
  deleteJob: (jobId: string) => Promise<void>;
  clearCompleted: () => Promise<void>;
  clearFailed: () => Promise<void>;
  connectSSE: () => void;
  disconnectSSE: () => void;
  selectJob: (jobId: string | null) => void;
}

export const useJobStore = create<JobState>((set, get) => ({
  jobs: [],
  stats: null,
  currentJob: null,
  isLoading: false,
  error: null,
  sseConnected: false,
  selectedJobId: null,

  setJobs: (jobs: Job[]) => {
    // Find the currently running job
    const runningJob = jobs.find((j) => j.status === JobStatus.RUNNING) ?? null;
    set({ jobs, currentJob: runningJob, error: null });
  },

  addJob: (job: Job) => {
    set((state) => ({
      jobs: [job, ...state.jobs],
      error: null,
    }));
  },

  updateJob: (jobId: string, updates: Partial<Job>) => {
    set((state) => {
      // structuredClone gives us a deep copy so nested objects (e.g. result)
      // are never mutated by reference. November 2026 best practice.
      const updatedJobs = state.jobs.map((job) =>
        job.id === jobId ? structuredClone({ ...job, ...updates }) : job,
      );
      const updatedJob = updatedJobs.find((j) => j.id === jobId);
      const currentJob = updatedJob?.status === JobStatus.RUNNING ? updatedJob : state.currentJob;
      return { jobs: updatedJobs, currentJob, error: null };
    });
  },

  removeJob: (jobId: string) => {
    set((state) => ({
      jobs: state.jobs.filter((job) => job.id !== jobId),
      currentJob: state.currentJob?.id === jobId ? null : state.currentJob,
    }));
  },

  setStats: (stats: QueueStats) => {
    set({ stats, error: null });
  },

  fetchJobs: async () => {
    set({ isLoading: true, error: null });

    try {
      await fetchPortConfig();

      // allSettled: one failed call doesn't abort the other — we refresh what
      // we can and report the rest.
      const [jobsResult, statsResult] = await Promise.allSettled([fetchJobs(), fetchQueueStats()]);

      if (jobsResult.status === "fulfilled") {
        get().setJobs(jobsResult.value);
      } else {
        console.error("[jobStore] fetchJobs failed:", jobsResult.reason);
      }

      if (statsResult.status === "fulfilled") {
        get().setStats(statsResult.value);
      } else {
        console.error("[jobStore] fetchQueueStats failed:", statsResult.reason);
      }
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to fetch jobs",
      });
    } finally {
      set({ isLoading: false });
    }
  },

  createJob: async (jobType: string, params: Record<string, unknown>, maxRetries = 3) => {
    set({ isLoading: true, error: null });

    try {
      const job = await apiCreateJob(jobType as JobType, params, maxRetries);
      get().addJob(job);
      // Refresh stats to reflect new pending job
      const stats = await fetchQueueStats();
      get().setStats(stats);
      return job;
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to create job",
      });
      throw error;
    } finally {
      set({ isLoading: false });
    }
  },

  cancelJob: async (jobId: string) => {
    set({ isLoading: true, error: null });

    try {
      await apiCancelJob(jobId);
      // Optimistically update job status
      get().updateJob(jobId, { status: "cancelled" as JobStatus });
      // Refresh stats
      const stats = await fetchQueueStats();
      get().setStats(stats);
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to cancel job",
      });
      throw error;
    } finally {
      set({ isLoading: false });
    }
  },

  retryJob: async (jobId: string) => {
    set({ isLoading: true, error: null });

    try {
      const job = await apiRetryJob(jobId);
      // Replace the failed job with the new queued job
      get().updateJob(jobId, job);
      // Refresh stats
      const stats = await fetchQueueStats();
      get().setStats(stats);
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to retry job",
      });
      throw error;
    } finally {
      set({ isLoading: false });
    }
  },

  deleteJob: async (jobId: string) => {
    set({ isLoading: true, error: null });

    try {
      await apiDeleteJob(jobId);
      get().removeJob(jobId);
      // Refresh stats
      const stats = await fetchQueueStats();
      get().setStats(stats);
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to delete job",
      });
      throw error;
    } finally {
      set({ isLoading: false });
    }
  },

  clearCompleted: async () => {
    set({ isLoading: true, error: null });

    try {
      await apiClearCompletedJobs();
      // Refresh jobs and stats
      await get().fetchJobs();
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to clear completed jobs",
      });
      throw error;
    } finally {
      set({ isLoading: false });
    }
  },

  clearFailed: async () => {
    set({ isLoading: true, error: null });

    try {
      await apiClearFailedJobs();
      // Refresh jobs and stats
      await get().fetchJobs();
    } catch (error) {
      set({
        error: error instanceof Error ? error.message : "Failed to clear failed jobs",
      });
      throw error;
    } finally {
      set({ isLoading: false });
    }
  },

  connectSSE: () => {
    // Guard against double-connect: release any previous subscription before
    // installing a new one to prevent listener leaks when connectSSE is called
    // more than once without an intervening disconnectSSE.
    if (sseSubscriptions) {
      sseSubscriptions.unsubMessage();
      sseSubscriptions.unsubState();
      sseSubscriptions = null;
    }

    const unsubMessage = sseService.subscribe((message) => {
      handleSSEMessage(message, get, set);
    });
    const unsubState = sseService.onStateChange((connected) => {
      set({ sseConnected: connected, ...(connected ? { error: null } : {}) });
    });

    // Store the unsubscribe closures so disconnect can release them.
    sseSubscriptions = { unsubMessage, unsubState };
    sseService.connect();

    // Note: sseService.connect() opens the EventSource asynchronously, so
    // `sseService.connected` is not yet true here. The onStateChange listener
    // above sets sseConnected once the socket actually opens.
  },

  disconnectSSE: () => {
    sseSubscriptions?.unsubMessage();
    sseSubscriptions?.unsubState();
    sseSubscriptions = null;
    sseService.disconnect();
    set({ sseConnected: false });
  },

  selectJob: (jobId: string | null) => {
    set({ selectedJobId: jobId });
  },
}));

/**
 * Handle incoming SSE messages for job events.
 */
function handleSSEMessage(
  message: Record<string, unknown>,
  get: () => JobState,
  _set: (state: Partial<JobState>) => void,
) {
  const eventType = message.type as string;
  const event = message.event as string;
  const data = message.data as Record<string, unknown> | undefined;
  const priority = (message.priority as string) || "medium";

  // Handle both "type" and "event" message formats
  const eventName = eventType || event;

  // Skip if no data
  if (!data) return;

  // Backend broadcasts job events as { type: "job.*", data: { job: {...} } };
  // some legacy senders use { data: { job_id, ...fields } } or a bare job object.
  const nestedJob = data.job as Record<string, unknown> | undefined;
  const jobId =
    (data.job_id as string) || (data.id as string) || (nestedJob?.id as string | undefined);
  if (!jobId) return;

  // Route to toast based on priority
  const shouldToast = priority === "urgent" || priority === "high";
  if (shouldToast) {
    const described = describeNotification({
      type: eventName === "job.progress" ? "job_progress" : "job_update",
      data,
    });
    const toastType =
      priority === "urgent" || described.tone === "error"
        ? "error"
        : described.tone === "warning"
          ? "warning"
          : described.tone === "success"
            ? "success"
            : "info";
    void import("../utils/toast").then(({ showToast }) => {
      showToast(described.title, {
        type: toastType,
        priority: priority,
        detail: described.detail ?? jobId,
        key: `job-${jobId}`,
      });
    });
  }

  switch (eventName) {
    case "job.deleted":
      // The job no longer exists server-side; drop it locally and refresh stats.
      get().removeJob(jobId);
      fetchQueueStats()
        .then((stats) => get().setStats(stats))
        .catch(console.error);
      break;

    case "job.queued":
    case "job.started":
    case "job.retrying":
    case "job.completed":
    case "job.failed":
    case "job.dead":
    case "job.cancelled":
      {
        // Prefer the full nested job object when present, otherwise the flat fields
        const updates: Partial<Job> = nestedJob ?? {
          status: data.status as JobStatus,
          progress: data.progress as number,
          message: data.message as string,
          error: data.error as string,
          started_at: data.started_at as string,
          completed_at: data.completed_at as string,
          result: data.result as Record<string, unknown>,
          output_path: data.output_path as string,
        };
        updates.id = jobId;

        // Update the job with the new data
        get().updateJob(jobId, updates);
      }

      // Refresh stats on status changes
      fetchQueueStats()
        .then((stats) => get().setStats(stats))
        .catch(console.error);
      break;

    case "job_update": {
      // Legacy shape: { type: "job_update", data: <job object> }
      get().updateJob(jobId, data);
      break;
    }

    case "job.progress":
      // Update progress only (more frequent updates)
      get().updateJob(jobId, {
        progress: data.progress as number,
        message: data.message as string,
      });
      break;

    default:
      // Unknown event, ignore
      break;
  }
}

// Auto-refresh interval ID (module-level to prevent garbage collection)
let autoRefreshInterval: ReturnType<typeof setInterval> | null = null;

// ============================================================================
// Zustand v5 Selectors — Fine-grained re-rendering
// ============================================================================

/** Subscribe to only the jobs array (prevents re-render on stats change) */
export const useJobs = () => useJobStore((state) => state.jobs);

/** Subscribe to only the current running job */
export const useCurrentJob = () => useJobStore((state) => state.currentJob);

/** Subscribe to only queue stats */
export const useQueueStats = () => useJobStore((state) => state.stats);

/** Subscribe to loading state only */
export const useJobLoading = () => useJobStore((state) => state.isLoading);

/** Subscribe to error state only */
export const useJobError = () => useJobStore((state) => state.error);

/** Subscribe to SSE connection state only */
export const useJobSseConnected = () => useJobStore((state) => state.sseConnected);

/** Subscribe to the currently selected job ID for detail view */
export const useSelectedJobId = () => useJobStore((state) => state.selectedJobId);

/** Get the selected job object from the jobs list */
export const useSelectedJob = () => {
  const jobs = useJobStore((state) => state.jobs);
  const selectedJobId = useJobStore((state) => state.selectedJobId);
  // useMemo so components re-render only when the selected job actually changes,
  // not on every store update.
  return useMemo(() => jobs.find((j) => j.id === selectedJobId) ?? null, [jobs, selectedJobId]);
};

/** Subscribe to all job actions (stable reference, doesn't re-render on state change) */
export const useJobActions = () =>
  useJobStore((state) => ({
    fetchJobs: state.fetchJobs,
    createJob: state.createJob,
    cancelJob: state.cancelJob,
    retryJob: state.retryJob,
    deleteJob: state.deleteJob,
    clearCompleted: state.clearCompleted,
    clearFailed: state.clearFailed,
    connectSSE: state.connectSSE,
    disconnectSSE: state.disconnectSSE,
    selectJob: state.selectJob,
  }));

/**
 * Start auto-refresh for jobs (called by app initialization)
 */
export function startAutoRefresh() {
  if (autoRefreshInterval) return;

  autoRefreshInterval = setInterval(() => {
    // Visibility/offline-aware: skip ticks while hidden to cut DB load
    if (typeof document !== "undefined" && document.hidden) return;
    if (typeof navigator !== "undefined" && navigator.onLine === false) return;
    const state = useJobStore.getState();
    // Only refresh if not currently loading and SSE is disconnected
    if (state.isLoading || state.sseConnected) return;
    // Idle diet: stats present means the queue state has been seen at least
    // once; with no active jobs in it, poll at the idle cadence instead.
    const queueKnownIdle = state.stats != null && !hasActiveJobs(state);
    const now = Date.now();
    if (queueKnownIdle && now - lastAutoRefreshAt < IDLE_REFRESH_INTERVAL_MS) return;
    lastAutoRefreshAt = now;
    state.fetchJobs().catch(console.error);
  }, AUTO_REFRESH_INTERVAL_MS);
}

/**
 * Stop auto-refresh
 */
export function stopAutoRefresh() {
  if (autoRefreshInterval) {
    clearInterval(autoRefreshInterval);
    autoRefreshInterval = null;
  }
}
