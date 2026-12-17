import { useState, useEffect, useCallback, useRef } from "react";
import { fetchWithTimeout } from "../../../services/fetchWithTimeout";
import { sseService } from "../../../services/sseService";

export interface MediaFile {
  filename: string;
  path: string;
  relative_path: string;
  file_type: string; // "audio" | "video" | "image" | "3d" | ...
  size_bytes: number;
  created_at: string;
  modified_at: string | null;
  cover_image: string | null;
  has_cover: boolean;
  metadata: Record<string, unknown>;
  job_id: string | null;
  size?: number; // backward-compat alias for size_bytes
  modified_time?: string; // backward-compat alias for modified_at
  duration?: number;
  duration_seconds?: number;
  loudness?: number;
  loudness_lufs?: number;
  waveform?: number[];
  width?: number | null;
  height?: number | null;
  analysis?: Record<string, unknown>;
  thumbnail?: string;
  recording?: boolean;
}

/**
 * Which list endpoint the library reads.
 * - "all": every general library surface (NSFW-flagged items excluded by the server)
 * - "nsfw": the dedicated /nsfw section (empty while show_nsfw is off)
 */
export type MediaScope = "all" | "nsfw";

export interface FilterState {
  query: string;
  fileType: string;
  tagFilter: string | null;
  excludedTagIds: string[];
  modelFilter: string | null;
  sortBy: "name" | "size" | "date";
  sortOrder: "asc" | "desc";
  groupByTrack: boolean;
}

export function useMediaFiles(
  scope: MediaScope = "all",
  modelFilter: string | null = null,
) {
  const [files, setFiles] = useState<MediaFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Only the first load may block the grid with skeletons. Refetches
  // (delete/rename handlers, the debounced outputs_changed SSE) refresh
  // silently -- flipping `loading` on each one swapped the whole grid
  // for skeletons several times per delete, which read as flashing.
  const hasLoadedRef = useRef(false);
  // Signature of the last listing handed to state (T-PLT-206): a refetch
  // that returns the same listing must not re-render the whole grid.
  const lastSigRef = useRef<string | null>(null);

  const loadFiles = useCallback(async () => {
    if (!hasLoadedRef.current) setLoading(true);
    setError(null);
    try {
      // The API caps pages at 500; the library must show ALL generated
      // media, so page through until the reported total is reached.
      // "nsfw" reads the dedicated section instead: while show_nsfw is off
      // the server answers that endpoint with an empty list, so this hook
      // needs no gate logic of its own.
      const PAGE = 500;
      const listPath = scope === "nsfw" ? "/api/outputs/nsfw" : "/api/outputs";
      const modelParam = modelFilter ? `&model=${encodeURIComponent(modelFilter)}` : "";
      const allRaw: Record<string, unknown>[] = [];
      let total = Infinity;
      while (allRaw.length < total) {
        const res = await fetchWithTimeout(
          `${listPath}?limit=${PAGE}&offset=${allRaw.length}${modelParam}`,
          { timeout: 15000 },
        );
        if (!res.ok) throw new Error(`Failed to load files: ${res.status}`);
        const data = (await res.json()) as
          { outputs?: Record<string, unknown>[]; total?: number } | Record<string, unknown>[];
        // /nsfw answers with a bare list; /api/outputs with a paged envelope.
        const batch = Array.isArray(data) ? data : (data.outputs ?? []);
        if (Array.isArray(data)) {
          total = batch.length;
        } else if (typeof data.total === "number") {
          total = data.total;
        }
        allRaw.push(...batch);
        if (batch.length < PAGE) break;
      }
      const outputFiles: MediaFile[] = allRaw as unknown as MediaFile[];
      const mediaFiles: MediaFile[] = outputFiles.map((f) => ({
        filename: f.filename || f.relative_path || "unknown",
        path: f.path || "",
        relative_path: f.relative_path || "",
        file_type: f.file_type || "unknown",
        size_bytes: (f.size_bytes as number | undefined) ?? f.size ?? 0,
        created_at: f.created_at || new Date().toISOString(),
        modified_at: f.modified_at ?? f.modified_time ?? null,
        cover_image: f.cover_image ?? null,
        has_cover: (f.has_cover as boolean | undefined) ?? false,
        metadata: (f.metadata as Record<string, unknown> | undefined) ?? {},
        job_id: f.job_id ?? null,
        size: (f.size_bytes as number | undefined) ?? f.size ?? 0,
        modified_time: f.modified_at ?? f.modified_time ?? undefined,
        duration: f.duration_seconds ?? f.duration,
        loudness: f.loudness_lufs ?? f.loudness,
        waveform: f.waveform,
        width: f.width ?? null,
        height: f.height ?? null,
        analysis: f.analysis,
        thumbnail: f.thumbnail,
        recording: f.recording ?? false,
      }));
      const sig = mediaFiles
        .map(
          (f) =>
            `${f.relative_path}|${f.size_bytes}|${f.modified_at ?? ""}|${typeof f.metadata.model === "string" ? f.metadata.model : ""}`,
        )
        .join("\n");
      if (sig !== lastSigRef.current) {
        lastSigRef.current = sig;
        setFiles(mediaFiles);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load files");
      console.error("Error loading files:", e);
    } finally {
      hasLoadedRef.current = true;
      setLoading(false);
    }
  }, [scope, modelFilter]);

  useEffect(() => {
    void loadFiles();
    // scope selects the endpoint, so a change of scope must refetch.
  }, [loadFiles]);

  // The go-watcher sidecar reports settled output/ changes; the backend
  // rebroadcasts them as "outputs_changed" SSE events. Debounce bursts
  // (a render finishing touches several files) into one refetch.
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    const unsubscribe = sseService.subscribe((message) => {
      if (message.type !== "outputs_changed") return;
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => {
        timer = null;
        void loadFiles();
      }, 2000);
    });
    return () => {
      unsubscribe();
      if (timer) clearTimeout(timer);
    };
  }, [loadFiles]);

  // Optimistic removal for deletes: the caller drops the card from
  // the grid at click time and the refetch after the server call
  // reconciles (a failed delete brings the file back, with the error
  // surfaced by the caller). Without this, a delete visibly waits on
  // the full library listing, which takes a second or more to return.
  const removeFiles = useCallback((relativePaths: string[]) => {
    const drop = new Set(relativePaths);
    // Invalidate the signature: the reconciling refetch after a delete
    // must reach state even when it returns the pre-delete listing (a
    // failed delete brings the file back).
    lastSigRef.current = null;
    setFiles((prev) => prev.filter((f) => !drop.has(f.relative_path)));
  }, []);

  return {
    files,
    loading,
    error,
    refetch: loadFiles,
    removeFiles,
  };
}
