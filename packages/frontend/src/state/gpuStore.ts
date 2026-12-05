/**
 * Zustand store for GPU snapshot data.
 * Shared across all components that need GPU monitoring.
 *
 * GPU data source priority: go-gpu (:3854, ~2 s fresh nvidia-smi poll)
 * first, backend /api/health/gpu (NVML-backed, DB history) as fallback.
 */

import { create } from "zustand";
import { devtools } from "zustand/middleware";
import {
  getGoGpuSnapshot,
  getGPUSnapshot,
  type GPUSnapshot,
} from "../services/api";

interface GPUState {
  gpu: GPUSnapshot | null;
  isLoading: boolean;
  error: string | null;
  lastUpdated: Date | null;

  // Actions
  fetchGPU: () => Promise<void>;
  startPolling: (intervalMs?: number) => void;
  stopPolling: () => void;
}

let pollingInterval: ReturnType<typeof setInterval> | null = null;
let pollingRefCount = 0;

export const useGPUStore = create<GPUState>()(
  devtools((set, get) => ({
    gpu: null,
    isLoading: false,
    error: null,
    lastUpdated: null,

    fetchGPU: async () => {
      set({ isLoading: true, error: null });
      try {
        // go-gpu is primary: ~2 s fresh nvidia-smi poll, no Python event-loop
        // involvement. Falls back to backend NVML snapshot if go-gpu is down.
        const gpu = await getGoGpuSnapshot().catch(async () =>
          getGPUSnapshot()
        );
        set({ gpu, isLoading: false, lastUpdated: new Date() });
      } catch (error) {
        set({
          isLoading: false,
          error: error instanceof Error ? error.message : "Failed to fetch GPU data",
        });
      }
    },

    startPolling: (intervalMs = 5000) => {
      if (pollingInterval) {
        pollingRefCount++;
        return;
      }
      pollingRefCount = 1;
      void get().fetchGPU();
      pollingInterval = setInterval(() => {
        void get().fetchGPU();
      }, intervalMs);
    },

    stopPolling: () => {
      pollingRefCount = Math.max(0, pollingRefCount - 1);
      if (pollingRefCount === 0 && pollingInterval) {
        clearInterval(pollingInterval);
        pollingInterval = null;
      }
    },
  })),
);

// Selectors
export const useGPUSnapshot = () => useGPUStore((state) => state.gpu);
export const useGPULoading = () => useGPUStore((state) => state.isLoading);
export const useGPUError = () => useGPUStore((state) => state.error);
