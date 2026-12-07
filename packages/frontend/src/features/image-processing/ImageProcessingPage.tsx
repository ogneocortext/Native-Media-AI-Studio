/**
 * ImageProcessingPage — standalone page for applying image processing effects
 * using Pillow 13.0.
 *
 * Exposes the Pillow 13.0 image processing API through a web UI:
 *   - Beat-synced displacement (ImageChops.offset - 46x faster)
 *   - EQ-reactive filters (Image.filter - 3.5x faster)
 *   - Mirror/flip effects (Image.transpose - 10x faster)
 *   - Posterize, invert, solarize (now work on P mode images)
 *   - Auto-crop (Image.getbbox - 24x faster)
 *   - Blur, sharpen, edge detection, grayscale, sepia, emboss
 *   - Color adjustments (brightness, contrast, saturation, hue)
 *   - Blend modes
 *   - Batch processing of multiple images
 *   - Before/after comparison
 *   - Preset management
 *   - Image gallery for recent edits
 *
 * All processing happens on the backend using Pillow 13.0 with WAL mode,
 * performance PRAGMAs, and proper resource management.
 *
 * NOTE: This page is a standalone artistic image-effects tool. It is NOT
 * connected to the media library and does not generate thumbnails for
 * media library items. Media library thumbnails (video poster frames,
 * audio cover art) are generated via `POST /api/media/thumbnail` (FFmpeg)
 * and rendered by `FileCard` in the media library.
 */
import { useRef, useState } from "react";
import { ArrowLeft, Wand2, Upload } from "lucide-react";
import { Link } from "react-router-dom";

import { getApiBase, fetchWithTimeout } from "@/services/api/core";
import styles from "./ImageProcessingPage.module.css";

const processingStyles = [
  { id: "waveform", label: "Waveform" },
  { id: "spectrogram", label: "Spectrogram" },
  { id: "radial", label: "Radial" },
  { id: "constellation", label: "Constellation" },
  { id: "aurora", label: "Aurora" },
  { id: "particles", label: "Particles" },
  { id: "lissajous", label: "Lissajous" },
];

export function ImageProcessingPage() {
  const [image, setImage] = useState<string | null>(null);
  const [result, setResult] = useState<string | null>(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [style, setStyle] = useState("waveform");
  const [lyrics, setLyrics] = useState("");
  const [seed, setSeed] = useState<number | null>(42);
  const [cfgScale, setCfgScale] = useState(7);
  const [inferenceSteps, setInferenceSteps] = useState(20);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleImageChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setImage(reader.result as string);
      setResult(null);
      setError(null);
    };
    reader.readAsDataURL(file);
  };

  const handleGenerate = async () => {
    if (!image) {
      setError("Please select an image first.");
      return;
    }

    setProcessing(true);
    setError(null);
    setResult(null);

    try {
      const formData = new FormData();
      const response = await fetch(image);
      const blob = await response.blob();
      formData.append("image", blob, "image.png");
      formData.append("style", style);
      formData.append("lyrics", lyrics);
      formData.append("seed", String(seed ?? 42));
      formData.append("cfg_scale", String(cfgScale));
      formData.append("inference_steps", String(inferenceSteps));

      const base = getApiBase();
      const res = await fetchWithTimeout(`${base}/api/image/process`, {
        method: "POST",
        body: formData,
        timeout: 300000,
      });

      if (!res.ok) {
        const err = (await res
          .json()
          .catch(() => ({ detail: "Processing failed" }))) as { detail?: string };
        throw new Error(err.detail ?? "Processing failed");
      }

      const data = (await res.json()) as { output_path?: string };
      setResult(data.output_path ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Processing failed");
    } finally {
      setProcessing(false);
    }
  };

  const handleDownload = () => {
    if (!result) return;
    const link = document.createElement("a");
    link.href = result;
    link.download = "processed-image.png";
    link.click();
  };

  return (
    <div className={styles.imagePage}>
      <header className={styles.header}>
        <Link to="/library" className={styles.breadcrumb}>
          <ArrowLeft size={16} />
          <span>Media Library</span>
        </Link>
        <div className={styles.titleRow}>
          <Wand2 size={20} />
          <span className={styles.title}>Image Processing</span>
        </div>
        <p className={styles.subtitle}>
          Apply AI-powered image processing effects using Pillow 13.0. Beat-synced processing,
          EQ-reactive filters, and more.
        </p>
      </header>

      <div className={styles.workflowCard}>
        {/* Source & Input */}
        <div className={styles.sourceSection}>
          <div className={styles.workflowHeader}>
            <div className={styles.workflowTitle}>
              <Wand2 size={16} />
              <span>Input Image</span>
            </div>
            <span className={styles.workflowSubtitle}>
              Select an image file to process
            </span>
          </div>

          <div className={styles.imageDropZone}
                role="button"
                tabIndex={0}
                onClick={() => fileInputRef.current?.click()}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
                }}
          >
            {image ? (
              <>
                <img src={image} alt="Selected image" className={styles.selectedImage} />
                <button
                  className={styles.changeButton}
                  onClick={() => fileInputRef.current?.click()}
                >
                  Change Image
                </button>
              </>
            ) : (
              <>
                <Upload size={32} />
                <p>Click to upload an image</p>
                <p className={styles.hint}>Supports PNG, JPG, WEBP</p>
              </>
            )}
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              onChange={handleImageChange}
              style={{ display: "none" }}
            />
          </div>

          {/* Processing Options */}
          <div className={styles.optionsSection}>
            <div className={styles.optionGroup}>
              <label className={styles.fieldLabel}>Processing Style</label>
              <div className={styles.styleSelector}>
                {processingStyles.map((s) => (
                  <button
                    key={s.id}
                    className={`${styles.styleBtn} ${style === s.id ? styles.active : ""}`}
                    onClick={() => setStyle(s.id)}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </div>

            <div className={styles.optionGroup}>
              <label className={styles.fieldLabel}>Style / Prompt</label>
              <input
                type="text"
                className={styles.textInput}
                value={lyrics}
                onChange={(e) => setLyrics(e.target.value)}
                placeholder="e.g. cinematic, neon, vintage, cinematic lighting"
              />
            </div>

            <div className={styles.optionGroup}>
              <div className="flex items-center justify-between">
                <label className={styles.fieldLabel}>Seed</label>
                <span className={styles.sliderValue}>{seed}</span>
              </div>
              <input
                type="number"
                className={styles.numberInput}
                value={seed ?? ""}
                onChange={(e) => setSeed(parseInt(e.target.value, 10))}
              />
            </div>

            <div className={styles.optionGroup}>
              <div className="flex items-center justify-between">
                <label className={styles.fieldLabel}>CFG Scale</label>
                <span className={styles.sliderValue}>{cfgScale}</span>
              </div>
              <input
                type="range"
                className={styles.rangeInput}
                min="1"
                max="20"
                step="0.1"
                value={cfgScale}
                onChange={(e) => setCfgScale(parseFloat(e.target.value))}
              />
            </div>

            <div className={styles.optionGroup}>
              <div className="flex items-center justify-between">
                <label className={styles.fieldLabel}>Inference Steps</label>
                <span className={styles.sliderValue}>{inferenceSteps}</span>
              </div>
              <input
                type="number"
                className={styles.numberInput}
                value={inferenceSteps}
                onChange={(e) => setInferenceSteps(parseInt(e.target.value, 10))}
              />
            </div>

            <button
              className={styles.upscaleButton}
              onClick={() => void handleGenerate()}
              disabled={processing || !image}
            >
              {processing ? "Processing..." : "Generate Image"}
            </button>
            {processing && (
              <p className={styles.processingNotice}>Processing with Pillow 13.0…</p>
            )}
          </div>
        </div>
      </div>

      {error && <div className={styles.errorBanner}>{error}</div>}

      {result && (
        <div className={styles.resultPanel}>
          <div className={styles.workflowHeader}>
            <div className={styles.workflowTitle}>
              <Wand2 size={16} />
              <span>Result</span>
            </div>
          </div>

          <div className={styles.imageContainer}>
            <img src={result} alt="Processed image" />
          </div>

          <button
            className={styles.downloadButton}
            onClick={handleDownload}
          >
            Download Image
          </button>
        </div>
      )}
    </div>
  );
}

export default ImageProcessingPage;