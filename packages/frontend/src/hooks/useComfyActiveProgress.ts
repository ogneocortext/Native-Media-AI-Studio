import { useEffect, useState } from "react";

import { getApiBase, fetchWithTimeout } from "@/services/api/core";

export interface ComfyActiveProgress {
  status: "idle" | "pending" | "running" | "completed" | "error" | "unknown";
  kind?: string;
  prompt_id?: string;
  step?: number;
  total_steps?: number;
  percent?: number;
  queue_position?: number;
  error?: string;
  started_at?: number;
}

export function comfyStatusLabel(p: ComfyActiveProgress | null): string {
  if (!p) return "Submitting…";
  switch (p.status) {
    case "pending":
      return p.queue_position ? `Queued #${p.queue_position}` : "Queued";
    case "running":
      if (p.percent != null) return `Running · ${p.percent}%`;
      return p.total_steps
        ? `Running · step ${p.step ?? 0}/${p.total_steps}`
        : "Running on ComfyUI";
    case "completed":
      return "Finalizing…";
    case "error":
      return "ComfyUI error";
    case "idle":
    case "unknown":
      return "Submitting…";
  }
}

/**
 * Polls /api/integrations/comfyui/active-progress for Studio endpoints that
 * block on a single POST (3D generation, upscale) and therefore cannot hand
 * the frontend a prompt_id up front. `kind` matches the backend registry key
 * ("gen3d", "upscale"). Polls every 2.5s while `active`; returns null when
 * idle so callers can fall back to elapsed-time estimates.
 */
/** The status label without the percentage, for surfaces that render
 *  the percent as a progress bar instead (owner preference, 2026-12-14). */
export function comfyPhaseLabel(p: ComfyActiveProgress | null): string {
  if (p?.status === "running" && p.percent != null) return "Running";
  return comfyStatusLabel(p);
}

export function useComfyActiveProgress(
  kind: string | null,
  active: boolean,
): ComfyActiveProgress | null {
  const [progress, setProgress] = useState<ComfyActiveProgress | null>(null);

  useEffect(() => {
    if (!active || !kind) {
      setProgress(null);
      return;
    }
    let cancelled = false;
    const tick = async () => {
      try {
        const base = getApiBase();
        const res = await fetchWithTimeout(
          `${base}/api/integrations/comfyui/active-progress?kind=${encodeURIComponent(kind)}`,
          { timeout: 8000 },
        );
        if (res.ok && !cancelled) {
          setProgress((await res.json()) as ComfyActiveProgress);
        }
      } catch {
        // Backend/ComfyUI briefly unreachable — keep the last known status.
      }
    };
    void tick();
    const iv = setInterval(() => void tick(), 2500);
    return () => {
      cancelled = true;
      clearInterval(iv);
    };
  }, [kind, active]);

  return progress;
}
