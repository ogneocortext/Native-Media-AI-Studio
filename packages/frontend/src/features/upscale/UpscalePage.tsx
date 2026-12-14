/**
 * UpscalePage — standalone page for upscaling images 2x/4x via the existing
 * /api/integrations/upscale endpoint (backend: services/upscale_service.py).
 *
 * Engine behavior (a backend decision, surfaced as-is, never hidden):
 *   - ComfyUI AI upscale (LoadImage -> UpscaleModelLoader ->
 *     ImageUpscaleWithModel -> SaveImage) when ComfyUI is reachable.
 *   - FFmpeg lanczos resize fallback otherwise. The response's `engine`
 *     field says which ran ("comfyui" | "ffmpeg"); the UI never presents a
 *     fallback result as an AI upscale.
 *
 * Outputs land in output/images/{stem}_upscaled_{scale}x.png and appear in
 * the Media Library.
 */
import { useEffect, useState } from "react";
import { ArrowLeft, Image as ImageIcon, Maximize2 } from "lucide-react";
import { Link } from "react-router-dom";

import { getApiBase, fetchWithTimeout } from "@/services/api/core";
import { type UpscaleResponse } from "@/services/api";
import { getOutputUrl } from "@/utils/url";
import {
  comfyStatusLabel,
  useComfyActiveProgress,
} from "@/hooks/useComfyActiveProgress";
import styles from "./UpscalePage.module.css";

type UpscaleModel = "4x-UltraSharp.pth" | "4x-ClearRealityV1.safetensors";

const UPSCALE_MODELS: { value: UpscaleModel; label: string }[] = [
  { value: "4x-UltraSharp.pth", label: "UltraSharp - anime" },
  { value: "4x-ClearRealityV1.safetensors", label: "ClearReality - photo" },
];

export function UpscalePage() {
  const [image, setImage] = useState<string | null>(null);
  const [result, setResult] = useState<UpscaleResponse | null>(null);
  const [processing, setProcessing] = useState(false);
  const jobProgress = useComfyActiveProgress("upscale", processing);
  // Progress shows as a bar, not a percentage (owner preference, 2026-12-14):
  // while the run reports a percent the bar is determinate and the text line
  // drops the number; other phases keep their plain status label.
  const progressPercent =
    jobProgress?.status === "running" && jobProgress.percent != null
      ? Math.min(100, Math.max(0, jobProgress.percent))
      : null;
  const statusLabel =
    progressPercent != null ? "Running" : comfyStatusLabel(jobProgress);
  const [error, setError] = useState<string | null>(null);

  const [model, setModel] = useState<UpscaleModel>("4x-UltraSharp.pth");
  const [scale, setScale] = useState<2 | 4>(4);

  const [libraryImages, setLibraryImages] = useState<{ value: string; label: string }[]>([]);

  // Media Library picker, fed by the same GET /api/outputs listing the
  // Media Library page uses (see features/media-library/hooks/useMediaFiles),
  // filtered to image files only.
  useEffect(() => {
    const load = async () => {
      try {
        const base = getApiBase();
        const PAGE = 500;
        const raw: Record<string, unknown>[] = [];
        let total = Infinity;
        while (raw.length < total) {
          const res = await fetchWithTimeout(
            `${base}/api/outputs?limit=${PAGE}&offset=${raw.length}`,
            { timeout: 15000 },
          );
          if (!res.ok) throw new Error(`Failed to load library: ${res.status}`);
          const data = (await res.json()) as
            { outputs?: Record<string, unknown>[]; total?: number } | Record<string, unknown>[];
          const batch = Array.isArray(data) ? data : (data.outputs ?? []);
          if (Array.isArray(data)) total = batch.length;
          else if (typeof data.total === "number") total = data.total;
          raw.push(...batch);
          if (batch.length < PAGE) break;
        }
        const seen = new Set<string>();
        const pictures = (
          raw as {
            file_type: unknown;
            filename?: string;
            relative_path?: string;
          }[]
        )
          .filter((f) => f.file_type === "image")
          .map((f) => {
            const value: string = f.relative_path ?? f.filename ?? "";
            const label: string = f.filename ?? f.relative_path ?? "image";
            return { value, label };
          })
          .filter((item) => {
            if (seen.has(item.value)) return false;
            seen.add(item.value);
            return true;
          });
        setLibraryImages(pictures);
      } catch (e) {
        console.error("Failed to load media library images:", e);
      }
    };
    void load();
  }, []);

  const previewSrc =
    image && (image.includes("/") || image.includes("\\")) ? getOutputUrl(image) : null;

  const handleLibraryPick = (value: string) => {
    if (!value) return;
    setImage(value);
    setError(null);
    setResult(null);
  };

  const handleUpscale = async () => {
    if (!image) {
      setError("Please choose an image first.");
      return;
    }

    setProcessing(true);
    setError(null);
    setResult(null);

    try {
      const base = getApiBase();
      const res = await fetchWithTimeout(`${base}/api/integrations/upscale`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image, model, scale, prefer_comfyui: true }),
        // Backend allows up to 600s for the ComfyUI upscale; give it headroom.
        timeout: 620000,
      });

      if (!res.ok) {
        const err = (await res.json().catch(() => ({ detail: "Upscale failed" }))) as {
          detail?: string;
          error?: { message?: string };
        };
        throw new Error(err.detail ?? err.error?.message ?? "Upscale failed");
      }

      const data = (await res.json()) as UpscaleResponse;
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upscale failed");
    } finally {
      setProcessing(false);
    }
  };

  const handleDownload = () => {
    if (!result?.relative_path) return;
    const link = document.createElement("a");
    link.href = getOutputUrl(result.relative_path);
    link.download = result.relative_path.split("/").pop() ?? "upscaled.png";
    link.click();
  };

  return (
    <div className={styles.upscalePage}>
      <header className={styles.header}>
        <Link to="/library" className={styles.breadcrumb}>
          <ArrowLeft size={16} />
          <span>Media Library</span>
        </Link>
        <div className={styles.titleRow}>
          <Maximize2 size={20} />
          <span className={styles.title}>Upscale</span>
        </div>
        <p className={styles.subtitle}>
          Upscale images 2x or 4x for 4K export without 4K render cost. Uses ComfyUI AI upscaling
          when reachable, otherwise an FFmpeg lanczos resize. The result panel states which engine
          ran.
        </p>
      </header>

      <div className={styles.workflowCard}>
        <div className={styles.workflowHeader}>
          <div className={styles.workflowTitle}>
            <ImageIcon size={16} />
            <span>Image Source</span>
          </div>
          <span className={styles.workflowSubtitle}>
            Select an image from your Media Library or enter a path
          </span>
        </div>

        <div className={styles.sourceSection}>
          <div className={styles.sourceControls}>
            <div className={styles.pathField}>
              <input
                type="text"
                value={image ?? ""}
                onChange={(e) => {
                  setImage(e.target.value || null);
                  setError(null);
                  setResult(null);
                }}
                placeholder="Path or bare filename, e.g. images/photo.png"
                className={styles.pathInput}
              />
            </div>

            <div className={styles.pickerSection}>
              <label className={styles.optionLabel}>Media Library</label>
              <select
                className={styles.librarySelect}
                onChange={(e) => void handleLibraryPick(e.target.value)}
                aria-label="Pick an image from the Media Library"
              >
                <option value="">Pick from Media Library</option>
                {libraryImages.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </div>

            {previewSrc ? (
              <img src={previewSrc} alt="Selected image" className={styles.previewImage} />
            ) : (
              <div className={styles.previewPlaceholder}>
                No image selected — pick one above to preview
              </div>
            )}

            {image && !previewSrc && (
              <p className={styles.hint}>
                No preview available for bare filenames; the backend resolves them against
                output/images.
              </p>
            )}
          </div>

          {/* Options */}
          <div className={styles.optionsSection}>
            <div className={styles.optionGroup}>
              <label className={styles.optionLabel}>Model</label>
              <select
                className={styles.modelSelect}
                value={model}
                onChange={(e) => setModel(e.target.value as UpscaleModel)}
                aria-label="Upscale model"
              >
                {UPSCALE_MODELS.map((m) => (
                  <option key={m.value} value={m.value}>
                    {m.label}
                  </option>
                ))}
              </select>
            </div>

            <div className={styles.optionGroup}>
              <label className={styles.optionLabel}>Scale</label>
              <div className={styles.scaleToggle}>
                <button
                  aria-pressed={scale === 2}
                  className={`${styles.scaleBtn} ${scale === 2 ? styles.active : ""}`}
                  onClick={() => setScale(2)}
                >
                  2x
                </button>
                <button
                  aria-pressed={scale === 4}
                  className={`${styles.scaleBtn} ${scale === 4 ? styles.active : ""}`}
                  onClick={() => setScale(4)}
                >
                  4x
                </button>
              </div>
            </div>

            <button
              className={styles.upscaleBtn}
              onClick={() => void handleUpscale()}
              disabled={processing || !image}
            >
              {processing ? "Upscaling…" : "Upscale Image"}
            </button>
            {processing && (
              <div className={styles.progressBlock}>
                <div
                  className={styles.progressTrack}
                  role="progressbar"
                  aria-label="Upscale progress"
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={
                    progressPercent != null ? Math.round(progressPercent) : undefined
                  }
                >
                  {progressPercent != null ? (
                    <div
                      className={styles.progressFill}
                      style={{ width: `${progressPercent}%` }}
                    />
                  ) : (
                    <div
                      className={`${styles.progressFill} ${styles.progressFillIndeterminate}`}
                    />
                  )}
                </div>
                <p className={styles.processingNotice}>{statusLabel}</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {error && <div className={styles.errorBanner}>{error}</div>}

      {result && (
        <div className={styles.resultPanel}>
          {(result.relative_path ?? result.output_path) && (
            <img
              src={getOutputUrl(result.relative_path ?? result.output_path)}
              alt="Upscaled image"
              className={styles.resultImage}
            />
          )}
          <div className={styles.resultMeta}>
            <div className={styles.metaRow}>
              <span className={styles.metaLabel}>Engine</span>
              <span className={styles.metaValue}>{result.engine}</span>
            </div>
            <div className={styles.metaRow}>
              <span className={styles.metaLabel}>Model</span>
              <span className={styles.metaValue}>{result.model}</span>
            </div>
            <div className={styles.metaRow}>
              <span className={styles.metaLabel}>Scale</span>
              <span className={styles.metaValue}>{result.scale}x</span>
            </div>
            <div className={styles.metaRow}>
              <span className={styles.metaLabel}>Elapsed</span>
              <span className={styles.metaValue}>{result.elapsed_s}s</span>
            </div>
            {result.engine === "ffmpeg" && (
              <p className={styles.engineNotice}>
                This was a lanczos resize (FFmpeg fallback), not an AI upscale.
              </p>
            )}
            {result.warnings.length > 0 && (
              <p className={styles.warnings}>{result.warnings.join(" · ")}</p>
            )}
            <div className={styles.metaRow}>
              <span className={styles.metaLabel}>Output</span>
              <span className={styles.metaValue}>{result.output_path}</span>
            </div>
            {result.relative_path && (
              <a
                className={styles.downloadBtn}
                href={getOutputUrl(result.relative_path)}
                download={result.relative_path.split("/").pop() ?? "upscaled.png"}
                onClick={handleDownload}
              >
                Download
              </a>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default UpscalePage;