import { useCallback, useEffect, useRef, useState } from "react";
import type { MediaFile } from "../hooks/useMediaFiles";
import type { Collection, Tag } from "../../../services/api";
import { formatFileSize, formatDateTime } from "../../../utils/format";
import { getOutputUrl, getThumbnailUrl } from "../../../utils/url";
import { Heart, Pause, Play, Image, ImageOff, RefreshCw, Music, Clapperboard, Box, File, FileText, Trash2, Pencil, Sparkles, Volume2, VolumeX, ImagePlus, AlertTriangle } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { getMediaWaveform } from "../../../services/api/media";
import { audioEntryLabel } from "../../../state/audioNaming";
import { Inline3DPreview } from "./Inline3DPreview";

const FILE_TYPE_COLORS: Record<string, string> = {
  audio: "bg-violet-500/20 text-violet-300 border-violet-500/30",
  video: "bg-blue-500/20 text-blue-300 border-blue-500/30",
  image: "bg-green-500/20 text-green-300 border-green-500/30",
  "3d": "bg-amber-500/20 text-amber-300 border-amber-500/30",
};

// Lucide components, matching the icon set used across the app --
// these were emoji characters before, which clashed with it.
const FILE_TYPE_ICONS: Partial<Record<string, LucideIcon>> = {
  audio: Music,
  video: Clapperboard,
  image: Image,
  "3d": Box,
};

/** Subtle per-type tint behind the preview so the media kind reads even
 *  when a thumbnail is missing, still loading, or failed to decode. */
const TYPE_PREVIEW_TINT: Record<string, string> = {
  audio: "bg-violet-500/10",
  video: "bg-blue-500/10",
  image: "bg-green-500/10",
  "3d": "bg-amber-500/10",
};

const WAVEFORM_BAR_COUNT = 48;

/** Middle-truncate a filename, keeping the extension and the tail of the
 *  stem, so an original and its upscale stay distinguishable (T-PLT-178).
 *  The full name stays on the title attribute. */
export function middleTruncateFilename(name: string, max = 30): string {
  if (name.length <= max) return name;
  const dot = name.lastIndexOf(".");
  const ext = dot > 0 ? name.slice(dot) : "";
  const stem = ext ? name.slice(0, dot) : name;
  const keep = Math.max(6, max - ext.length - 1);
  const head = Math.ceil(keep / 2);
  const tail = Math.floor(keep / 2);
  return `${stem.slice(0, head)}\u2026${stem.slice(stem.length - tail)}${ext}`;
}

/** Tracks audio elements currently playing so only one track plays at a time. */
const playingAudios = new Set<HTMLAudioElement>();

/** Videos currently playing, so starting one preview pauses the
 *  others -- the audio side has always had this rule (below); the
 *  video previews could stack sound until now. */
const playingVideos = new Set<HTMLVideoElement>();

function pauseOtherVideos(current: HTMLVideoElement) {
  for (const video of playingVideos) {
    if (video !== current) video.pause();
  }
}

/**
 * Pauses every playing audio element except the one that just started.
 * Ensures only one track plays at a time (no duplicated/overlapping audio).
 */
function pauseOtherAudios(current: HTMLAudioElement) {
  for (const audio of playingAudios) {
    if (audio !== current && !audio.paused) {
      audio.pause();
      audio.currentTime = 0;
    }
  }
  playingAudios.add(current);
}

export interface FileCardProps {
  file: MediaFile;
  viewMode?: "grid" | "list";
  selected?: boolean;
  isFavorited?: boolean;
  tags?: Tag[];
  collections?: Collection[];
  onSelect?: (file: MediaFile) => void;
  onClick?: (file: MediaFile) => void;
  onDelete?: (file: MediaFile) => void | Promise<void>;
  onRename?: (file: MediaFile) => void | Promise<void>;
  onSendToWizard?: (file: MediaFile) => void;
  onToggleFavorite?: (file: MediaFile) => void | Promise<void>;
  onGenerateThumbnail?: (file: MediaFile) => Promise<void> | void;
  /** Display names that collide elsewhere in the library; when set, the
   *  parent folder is shown so same-named files in different folders stay
   *  distinguishable (files are never deduped away in a file manager). */
  collisionNames?: Set<string>;
  className?: string;
}

/**
 * WaveformVisualizer renders a per-file waveform using server-computed
 * peak data from GET /api/media/waveform.
 *
 * Features:
 * - Real per-file waveform data (not placeholder bars)
 * - Gradient fill with peak/RMS indication
 * - Canvas-based rendering
 * - Fetches waveform from backend API (no CORS issues)
 * - Falls back to server-provided waveform data
 * - Graceful fallback to placeholder if fetch fails
 * - Static full-track waveform (always shows complete structure)
 * - Optional playhead that moves left-to-right during playback
 */
function WaveformVisualizer({
  file,
  waveform,
  audioRef,
  isPlaying = false,
  className = "",
}: {
  file: MediaFile;
  waveform?: number[] | null;
  audioRef?: React.RefObject<HTMLAudioElement | null>;
  isPlaying?: boolean;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rafRef = useRef<number | null>(null);
  const waveformDataRef = useRef<number[] | null>(null);

  const drawWaveform = useCallback((data: number[], playheadX?: number) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.scale(dpr, dpr);

    const width = canvas.width / dpr;
    const height = canvas.height / dpr;
    ctx.clearRect(0, 0, width, height);

    // Gradient fill for a professional look
    const gradient = ctx.createLinearGradient(0, 0, width, 0);
    gradient.addColorStop(0, "rgba(139, 92, 246, 0.8)");
    gradient.addColorStop(0.5, "rgba(168, 85, 247, 0.6)");
    gradient.addColorStop(1, "rgba(192, 132, 252, 0.4)");
    ctx.fillStyle = gradient;

    const sliceWidth = width / data.length;
    let x = 0;
    for (const peak of data) {
      // Server peaks are normalized floats in [-1, 1].
      const v = Math.min(1, Math.abs(peak));
      const barHeight = Math.max(2, v * (height / 2));
      const y = height / 2 - barHeight / 2;
      ctx.fillRect(x, y, Math.max(1, sliceWidth - 0.5), barHeight);
      x += sliceWidth;
    }

    // Draw playhead line when playing
    if (playheadX != null) {
      ctx.strokeStyle = "rgba(255, 255, 255, 0.9)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(playheadX, 0);
      ctx.lineTo(playheadX, height);
      ctx.stroke();

      // Playhead dot at top
      ctx.fillStyle = "rgba(255, 255, 255, 1)";
      ctx.beginPath();
      ctx.arc(playheadX, 4, 3, 0, Math.PI * 2);
      ctx.fill();
    }
  }, []);

  // Animation loop: reads currentTime directly from the audio element
  // so the playhead moves smoothly without depending on React state
  // updates. Keyed on the card's isPlaying state: the audioRef identity
  // never changes, so an effect keyed on the ref alone ran once at
  // mount (paused) and never started the loop when playback began --
  // the playhead sat still for the whole track.
  useEffect(() => {
    if (!isPlaying) {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      // Clear any stale playhead with a static redraw.
      const data = waveformDataRef.current;
      if (data && data.length > 0) drawWaveform(data);
      return;
    }

    const audio = audioRef?.current;
    const canvas = canvasRef.current;
    if (!audio || !canvas) return;

    const animate = () => {
      if (audio.paused || audio.ended) return;
      const duration = audio.duration || 0;
      const currentTime = audio.currentTime || 0;
      const rect = canvas.getBoundingClientRect();
      const playheadX = duration > 0 ? (currentTime / duration) * rect.width : 0;
      drawWaveform(getCurrentWaveform(), playheadX);
      rafRef.current = requestAnimationFrame(animate);
    };

    rafRef.current = requestAnimationFrame(animate);
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
    };
  }, [isPlaying, audioRef, drawWaveform]);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current);
      }
    };
  }, []);

  function getCurrentWaveform(): number[] {
    if (waveform && waveform.length > 0) {
      waveformDataRef.current = waveform;
      return waveform;
    }
    if (waveformDataRef.current) {
      return waveformDataRef.current;
    }
    return [];
  }

  useEffect(() => {
    // Use server-provided waveform if available
    if (waveform && waveform.length > 0) {
      drawWaveform(waveform);
      waveformDataRef.current = waveform;
      return;
    }

    // Otherwise fetch from backend API
    const filePath = file.relative_path || file.filename;
    getMediaWaveform(filePath, WAVEFORM_BAR_COUNT)
      .then((res) => {
        if (res.peaks.length > 0) {
          drawWaveform(res.peaks);
          waveformDataRef.current = res.peaks;
        } else {
          drawEmptyState();
        }
      })
      .catch(() => {
        drawEmptyState();
      });
  }, [file.relative_path, file.filename, waveform, drawWaveform]);

  // Redraw on resize so the canvas matches its box instead of
  // stretching the bitmap drawn at mount size.
  useEffect(() => {
    const onResize = () => {
      const data = waveformDataRef.current;
      if (data && data.length > 0) drawWaveform(data);
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [drawWaveform]);

  function drawEmptyState() {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.scale(dpr, dpr);

    const width = canvas.width / dpr;
    const height = canvas.height / dpr;
    ctx.clearRect(0, 0, width, height);
    // Honest empty state: a flat muted baseline, visually distinct from
    // real peaks — never fabricated bar heights.
    ctx.strokeStyle = "rgba(148, 163, 184, 0.35)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, height / 2);
    ctx.lineTo(width, height / 2);
    ctx.stroke();
  }

  // Clicking anywhere on the waveform seeks the audio to that position.
  const handleCanvasClick = useCallback(
    (e: React.MouseEvent<HTMLCanvasElement>) => {
      const audio = audioRef?.current;
      const canvas = canvasRef.current;
      if (!audio || !canvas || audio.duration === 0 || audio.duration === Infinity)
        return;
      const rect = canvas.getBoundingClientRect();
      const clickX = Math.max(0, Math.min(e.clientX - rect.left, rect.width));
      const seekTime = (clickX / rect.width) * audio.duration;
      audio.currentTime = seekTime;
      // Redraw playhead immediately so the seek feels responsive.
      const dpr = window.devicePixelRatio || 1;
      const playheadX = (seekTime / audio.duration) * (rect.width * dpr);
      drawWaveform(getCurrentWaveform(), playheadX);
    },
    [audioRef, canvasRef, drawWaveform, getCurrentWaveform]
  );

  return (
    <canvas
      ref={canvasRef}
      className={`w-full h-full ${className || ""}`}
      style={{ display: "block" }}
      onClick={handleCanvasClick}
    />
  );
}

export function FileCard({
  file,
  viewMode = "grid",
  selected = false,
  isFavorited = false,
  tags = [],
  collections = [],
  onSelect,
  onClick,
  onDelete,
  onRename,
  onSendToWizard,
  onToggleFavorite,
  onGenerateThumbnail,
  collisionNames,
  className,
}: FileCardProps) {
  const isAudio = file.file_type === "audio";
  const isVideo = file.file_type === "video";
  const coverUrl = file.cover_image ? getOutputUrl(file.cover_image) : null;
  const coverThumbUrl = file.cover_image
    ? getThumbnailUrl(file.cover_image)
    : null;
  const mediaUrl = getOutputUrl(file.relative_path);
  const [generatingThumbnail, setGeneratingThumbnail] = useState(false);
  const [thumbnailError, setThumbnailError] = useState<string | null>(null);
  // Which preview URL failed to load, if any. Keyed by URL so a card
  // reused for a different file never inherits the failure (T-PLT-177).
  const [failedPreviewUrl, setFailedPreviewUrl] = useState<string | null>(null);
  const [thumbFailedUrl, setThumbFailedUrl] = useState<string | null>(null);
  const [coverThumbFailedUrl, setCoverThumbFailedUrl] = useState<string | null>(
    null,
  );
  // Image previews load a downscaled thumbnail, not the full original:
  // decoding multi-megabyte PNGs per card is what made grid scrolling
  // janky. A failed thumbnail falls back to the original file.
  const thumbUrl = getThumbnailUrl(file.relative_path);
  const imagePreviewUrl = thumbFailedUrl === thumbUrl ? mediaUrl : thumbUrl;
  const [isVideoPlaying, setIsVideoPlaying] = useState(false);
  // Inline previews start muted (a grid of videos must never blast
  // sound unasked); the card's volume cluster unmutes on demand.
  const [isVideoMuted, setIsVideoMuted] = useState(true);
  const [videoVolume, setVideoVolume] = useState(0.8);
  const [isAudioPlaying, setIsAudioPlaying] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const sizeLabel = formatFileSize(file.size_bytes);
  const typeColor = FILE_TYPE_COLORS[file.file_type] || "bg-gray-500/20";
  const TypeIcon = FILE_TYPE_ICONS[file.file_type] ?? File;
  // audioEntryLabel handles unnamed files (bare hash/uuid names) by rendering
  // "Unnamed track <n>" instead of raw hex. The raw filename stays on `title`
  // and is used for rename so the real file is untouched.
  const displayName = isAudio ? audioEntryLabel(file.filename) : file.filename;
  // Parent folder, used to disambiguate same-named files in different folders.
  const folder = file.relative_path ? file.relative_path.split("/").slice(0, -1).join("/") : "";
  const durationLabel = file.duration != null ? file.duration.toFixed(0) + "s" : "";
  const dimensionsLabel =
    file.width && file.height ? `${file.width}\u00d7${file.height}` : "";
  // Generation model from the sidecar metadata — the same field the
  // library's Model filter matches on. Shown on image cards so the model
  // that made a picture is visible without opening it (T-PLT-206).
  const modelLabel =
    file.file_type === "image" && typeof file.metadata.model === "string"
      ? file.metadata.model
      : "";

  // Top-level directory under output/ — the "source" of the file
  // (renders, video, images, generated_3d, ...). Used as a chip on the
  // card so Blender renders are visually distinct from other images.
  const sourceLabel =
    file.relative_path ? file.relative_path.split("/").slice(0, 1)[0] : "";

  // Render-specific metadata from the sidecar (engine, samples, stage,
  // frame range). Only shown for images that came from the renders dir.
  const isRender = sourceLabel === "renders";
  const renderEngine =
    isRender && typeof file.metadata.engine === "string" ? file.metadata.engine : "";
  const renderSamples =
    isRender && typeof file.metadata.samples === "number" ? file.metadata.samples : "";
  const renderStage =
    isRender && typeof file.metadata.stage === "string" ? file.metadata.stage : "";
  // Text-shaped files (lyrics, subtitles, notes) get a text glyph on the
  // placeholder tile instead of the generic file mark (T-PLT-206).
  const TileIcon =
    file.file_type === "other" && /\.(lrc|srt|txt|md)$/i.test(file.filename)
      ? FileText
      : TypeIcon;
  // The full name renders: grid cards wrap it over two lines instead
  // of cutting the middle out at 30 characters (owner report: long
  // names like the Suno takes were unreadable). List rows are wide
  // enough to carry it on one line; CSS truncation is the backstop.
  const shownName = displayName;

  const handleCardClick = () => {
    if (onSelect) onSelect(file);
    else if (onClick) onClick(file);
  };

  // Double-click opens the detail modal; single click toggles selection.
  const handleCardDoubleClick = () => {
    onClick?.(file);
  };

  // Pause audio when component unmounts
  useEffect(() => {
    return () => {
      const audio = audioRef.current;
      if (audio) {
        playingAudios.delete(audio);
        if (!audio.paused) {
          audio.pause();
          audio.currentTime = 0;
        }
      }
    };
  }, []);

  const handleGenerateThumbnail = async () => {
    if (!onGenerateThumbnail) return;
    setGeneratingThumbnail(true);
    setThumbnailError(null);
    try {
      await onGenerateThumbnail(file);
    } catch (e) {
      setThumbnailError(
        e instanceof Error ? e.message : "Thumbnail generation failed",
      );
    } finally {
      setGeneratingThumbnail(false);
    }
  };

  return (
    <div
      className={`
        relative ${className ?? ""} h-full flex flex-col p-2 transition-all rounded-lg cursor-pointer group
        ${selected ? "ring-2 ring-violet-500 bg-black/60" : "bg-black/40 border border-white/10 hover:bg-black/50 hover:border-white/25 hover:shadow-[0_10px_28px_rgba(0,0,0,0.5)]"}
      `}
      onClick={handleCardClick}
      onDoubleClick={handleCardDoubleClick}
    >
      {/* Selection checkbox */}
      {onSelect && (
        <div
          className="absolute top-1 left-1 z-20 rounded bg-black/70 p-0.5"
          onClick={(e) => e.stopPropagation()}
          onDoubleClick={(e) => e.stopPropagation()}
        >
          <input
            type="checkbox"
            checked={selected}
            onChange={(e) => {
              e.stopPropagation();
              onSelect(file);
            }}
            className="rounded border-gray-600 bg-black checked:bg-violet-600 checked:border-violet-500 checked:ring-1"
            aria-label={`Select ${file.filename}`}
          />
        </div>
      )}

      {/* Favorite heart */}
      {onToggleFavorite && (
        <button
          onClick={(e) => {
            e.stopPropagation();
            void onToggleFavorite(file);
          }}
          className={`absolute top-1 left-8 z-20 p-1 rounded ${
            isFavorited
              ? "text-violet-400 bg-violet-900/30"
              : "text-gray-300 bg-black/50 hover:text-white hover:bg-black/80"
          }`}
          aria-label={isFavorited ? "Unfavorite" : "Favorite"}
          title={isFavorited ? "Unfavorite" : "Favorite"}
        >
          <Heart size={16} fill={isFavorited ? "currentColor" : "none"} />
        </button>
      )}

      {/* Duration badge (top-right)} */}
      {durationLabel && (
        <div className="absolute top-1 right-1 z-10">
          <span className="text-[10px] bg-black/60 text-violet-300 px-1 py-0.5 rounded border border-violet-500/30">
            {durationLabel}
          </span>
        </div>
      )}

      <div className={viewMode === "list" ? "flex flex-row items-center gap-3" : "flex flex-col gap-1.5 flex-1"}>
        {/* Media area */}
        <div
          className={`relative aspect-square overflow-hidden ${TYPE_PREVIEW_TINT[file.file_type] || "bg-black/40"} ${
            viewMode === "list" ? "w-14 h-14 flex-shrink-0" : "w-full"
          }`}
        >
          {/* Audio: hidden audio element + play/pause button + static waveform with playhead */}
          {isAudio ? (
            <div className="relative w-full h-full flex flex-col p-1.5 gap-1">
              <audio
                ref={audioRef}
                src={mediaUrl}
                preload="metadata"
                onPlay={() => {
                  const audio = audioRef.current;
                  if (audio) pauseOtherAudios(audio);
                  setIsAudioPlaying(true);
                }}
                onPause={() => {
                  const audio = audioRef.current;
                  if (audio) playingAudios.delete(audio);
                  setIsAudioPlaying(false);
                }}
                onEnded={() => {
                  const audio = audioRef.current;
                  if (audio) playingAudios.delete(audio);
                  setIsAudioPlaying(false);
                }}
              />
              <div className="flex-1 min-h-0 w-full">
                <WaveformVisualizer
                  file={file}
                  waveform={file.waveform}
                  audioRef={audioRef}
                  isPlaying={isAudioPlaying}
                />
              </div>
              <div className="flex items-center justify-between shrink-0">
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    const audio = audioRef.current;
                    if (!audio) return;
                    if (audio.paused) {
                      audio.play().catch(() => {
                        void 0;
                      });
                    } else {
                      audio.pause();
                    }
                  }}
                  className="p-1.5 bg-violet-600/30 hover:bg-violet-600/50 rounded text-violet-300"
                  aria-label={isAudioPlaying ? "Pause audio" : "Play audio"}
                  title={isAudioPlaying ? "Pause audio" : "Play audio"}
                >
                  {isAudioPlaying ? (
                    <Pause size={16} className="text-white" />
                  ) : (
                    <Play size={16} className="text-white" />
                  )}
                </button>
              </div>
            </div>
          ) : isVideo ? (
            <div className="relative w-full h-full">
              {/* Video with inline preview (playsInline only - no autoplay/loop) */}
              <video
                ref={videoRef}
                src={mediaUrl}
                className="w-full h-full object-cover"
                playsInline
                muted={isVideoMuted}
                poster={coverThumbUrl ?? coverUrl ?? undefined}
                onPlay={() => {
                  setIsVideoPlaying(true);
                  const v = videoRef.current;
                  if (v) {
                    pauseOtherVideos(v);
                    playingVideos.add(v);
                  }
                }}
                onPause={() => {
                  setIsVideoPlaying(false);
                  if (videoRef.current) playingVideos.delete(videoRef.current);
                }}
                onEnded={() => {
                  setIsVideoPlaying(false);
                  if (videoRef.current) playingVideos.delete(videoRef.current);
                }}
                onError={() => setIsVideoPlaying(false)}
              />
              {/* No cover: a quiet type mark so a black first frame
                  reads as a placeholder, not a broken thumbnail. */}
              {!coverUrl && !isVideoPlaying && (
                <span className="absolute inset-0 flex items-center justify-center pointer-events-none">
                  <TypeIcon size={40} className="text-white/20" />
                </span>
              )}
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  const video = videoRef.current;
                  if (!video) return;
                  if (video.paused) {
                    video.play().catch(() => {
                      void 0;
                    });
                    setIsVideoPlaying(true);
                  } else {
                    video.pause();
                    setIsVideoPlaying(false);
                  }
                }}
                className="absolute inset-0 bg-black/25 hover:bg-black/40 flex items-center justify-center opacity-60 group-hover:opacity-100 focus-within:opacity-100 transition-opacity"
                aria-label={isVideoPlaying ? "Pause video" : "Play video"}
              >
                <span className="flex items-center justify-center w-11 h-11 rounded-full bg-black/70 border border-white/45 shadow-[0_2px_14px_rgba(0,0,0,0.65)]">
                  {isVideoPlaying ? (
                    <Pause size={20} className="text-white" />
                  ) : (
                    <Play size={20} className="text-white ml-0.5" />
                  )}
                </span>
              </button>
              {/* Volume cluster (grid cards): mute/unmute + level,
                  straight from the preview. Clicks stay local. */}
              {viewMode === "grid" && (
                <div
                  className="absolute bottom-2 right-2 z-10 flex items-center gap-1.5 bg-black/70 border border-white/10 rounded-full px-2 py-1 backdrop-blur"
                  onClick={(e) => e.stopPropagation()}
                  onDoubleClick={(e) => e.stopPropagation()}
                >
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      const video = videoRef.current;
                      const next = !isVideoMuted;
                      setIsVideoMuted(next);
                      if (video) {
                        video.muted = next;
                        if (!next) video.volume = videoVolume;
                      }
                    }}
                    className="text-white/85 hover:text-white"
                    aria-label={isVideoMuted ? "Unmute video" : "Mute video"}
                    title={isVideoMuted ? "Unmute" : "Mute"}
                  >
                    {isVideoMuted || videoVolume === 0 ? (
                      <VolumeX size={14} />
                    ) : (
                      <Volume2 size={14} />
                    )}
                  </button>
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step={0.05}
                    value={isVideoMuted ? 0 : videoVolume}
                    onChange={(e) => {
                      const v = Number(e.target.value);
                      setVideoVolume(v);
                      const video = videoRef.current;
                      if (video) {
                        video.volume = v;
                        if (v > 0 && isVideoMuted) {
                          setIsVideoMuted(false);
                          video.muted = false;
                        }
                      }
                    }}
                    onClick={(e) => e.stopPropagation()}
                    className="w-16 accent-violet-500"
                    aria-label="Video volume"
                  />
                </div>
              )}
              {/* Generate / regenerate thumbnail for ALL video files */}
              {onGenerateThumbnail && (
                <div className="absolute bottom-2 left-2 flex gap-1 bg-black/80 border border-white/10 rounded-lg px-2 py-1 backdrop-blur">
                  {generatingThumbnail ? (
                    <RefreshCw size={14} className="animate-spin text-violet-400" />
                  ) : thumbnailError ? (
                    <div className="inline-flex items-center gap-1 text-xs text-red-400" title={thumbnailError}>
                      <AlertTriangle size={12} />
                      <span>{thumbnailError}</span>
                    </div>
                  ) : (
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleGenerateThumbnail();
                      }}
                      className="inline-flex items-center gap-1 text-xs text-violet-400 hover:text-violet-300"
                      title={coverUrl ? "Regenerate thumbnail" : "Generate thumbnail"}
                    >
                      <ImagePlus size={12} />
                      {coverUrl ? "Regenerate thumb" : "Gen thumb"}
                    </button>
                  )}
                </div>
              )}
            </div>
          ) : file.file_type === "image" ? (
            <div className="relative w-full h-full">
              {failedPreviewUrl === mediaUrl ? (
                <div className="w-full h-full flex flex-col items-center justify-center gap-1 px-2 text-center">
                  <ImageOff size={24} className="text-green-300/70" />
                  <span className="text-[11px] text-green-200/80">Preview failed</span>
                  <span className="text-[10px] text-muted break-all line-clamp-2">
                    {file.filename}
                  </span>
                </div>
              ) : (
                <img
                  src={imagePreviewUrl}
                  alt={file.filename}
                  className="w-full h-full object-cover"
                  loading="lazy"
                  onError={() => {
                    if (imagePreviewUrl !== mediaUrl) setThumbFailedUrl(thumbUrl);
                    else setFailedPreviewUrl(mediaUrl);
                  }}
                />
              )}
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onClick?.(file);
                }}
                className="absolute inset-0 bg-black/25 hover:bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                aria-label="Open image"
              >
                <Image size={24} className="text-white" />
              </button>
            </div>
          ) : coverUrl ? (
            <div className="relative w-full h-full">
              {failedPreviewUrl === coverUrl ? (
                <div className="w-full h-full flex flex-col items-center justify-center gap-1 px-2 text-center">
                  <ImageOff size={24} className="text-muted" />
                  <span className="text-[11px] text-muted">Preview failed</span>
                  <span className="text-[10px] text-muted break-all line-clamp-2">
                    {file.filename}
                  </span>
                </div>
              ) : (
                <img
                  src={
                    coverThumbUrl && coverThumbFailedUrl !== coverThumbUrl
                      ? coverThumbUrl
                      : coverUrl
                  }
                  alt={file.filename}
                  className="w-full h-full object-cover"
                  loading="lazy"
                  onError={() => {
                    if (coverThumbUrl && coverThumbFailedUrl !== coverThumbUrl)
                      setCoverThumbFailedUrl(coverThumbUrl);
                    else setFailedPreviewUrl(coverUrl);
                  }}
                />
              )}
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onClick?.(file);
                }}
                className="absolute inset-0 bg-black/25 hover:bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                aria-label="Open"
              >
                <Image size={24} className="text-white" />
              </button>
            </div>
          ) : file.file_type === "3d" ? (
            <div className="relative w-full h-full">
              <Inline3DPreview url={getOutputUrl(file.relative_path)} />
            </div>
          ) : (
            <div
              className={`w-full h-full ${TYPE_PREVIEW_TINT[file.file_type] || "bg-black/40"} flex items-center justify-center border border-white/5 group`}
            >
              <TileIcon size={28} className="text-white/70" />
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onClick?.(file);
                }}
                className="absolute inset-0 bg-black/25 hover:bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                aria-label="Open"
              >
                {file.file_type === "image" ? (
                  <Play size={28} className="text-white ml-1" />
                ) : (
                  <Image size={24} className="text-white" />
                )}
              </button>
            </div>
          )}
        </div>

        <div
          className={
            viewMode === "list"
              ? "grid flex-1 min-w-0 items-center gap-x-4 gap-y-1 grid-cols-[minmax(0,1fr)_auto_auto_auto] lg:grid-cols-[minmax(0,1fr)_110px_110px_90px_170px]"
              : "flex flex-col gap-1 flex-1"
          }
        >
          <div
            className={`text-base font-semibold text-white leading-tight min-w-0 ${
              viewMode === "list" ? "truncate" : "line-clamp-2 break-words"
            }`}
            title={file.filename}
          >
            {shownName}
          </div>
          <div className="flex items-center gap-3 text-xs text-muted truncate">
            <span className={`inline-flex items-center gap-1 px-1.5 py-0 rounded ${typeColor}`}>
              <TypeIcon size={12} className="shrink-0" /> {file.file_type}
            </span>
            {isRender && (
              <span className="inline-flex items-center gap-1 px-1.5 py-0 rounded bg-slate-600 text-slate-300 text-[9px]">
                <FileText size={10} className="shrink-0" /> renders
              </span>
            )}
            {viewMode !== "list" && dimensionsLabel && <span>{dimensionsLabel}</span>}
            {viewMode !== "list" && <span>{sizeLabel}</span>}
            {viewMode !== "list" && modelLabel && (
              <span className="truncate text-violet-300/80" title={modelLabel}>
                {modelLabel}
              </span>
            )}
            {isRender && renderEngine && (
              <span className="truncate text-cyan-300/80" title="Render engine">
                {renderEngine}
              </span>
            )}
            {isRender && renderSamples && (
              <span className="truncate text-cyan-300/80" title="Render samples">
                {renderSamples} samples
              </span>
            )}
            {isRender && renderStage && (
              <span className="truncate text-cyan-300/80" title="Render stage">
                {renderStage}
              </span>
            )}
          </div>
          {viewMode === "list" && (
            <span className="text-xs text-muted">{dimensionsLabel || "\u2014"}</span>
          )}
          {viewMode === "list" && <span className="text-xs text-muted">{sizeLabel}</span>}
          <div className="flex items-center gap-1 text-xs text-muted truncate">
            <time
              title={formatDateTime(file.modified_at ?? file.modified_time ?? "")}
            >
              {formatDateTime(file.modified_at ?? file.modified_time ?? "")}
            </time>
          </div>
          {isAudio && folder && collisionNames?.has(displayName) && (
            <div className="flex items-center gap-1 text-[10px] text-muted truncate" title={folder}>
              <span className="mr-0.5 opacity-50">in</span>
              {folder}
            </div>
          )}

          {/* Tag chips */}
          {tags.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {tags.map((tag) => (
                <span
                  key={tag.id}
                  className={`text-[10px] px-1.5 py-0.5 rounded ${
                    tag.color ? `bg-${hexToTailwind(tag.color)}` : "bg-gray-600"
                  } text-white`}
                  title={tag.name}
                >
                  {tag.name}
                </span>
              ))}
            </div>
          )}

          {/* Collection badges */}
          {collections.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {collections.map((c) => (
                <span
                  key={c.id}
                  className="text-[10px] px-1.5 py-0.5 rounded bg-blue-900/40 text-blue-300 border border-blue-700/50"
                  title={`Collection: ${c.name}`}
                >
                  {c.name}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Actions: hover-revealed in grid, always visible in list rows */}
        {(
          <div
            className={`flex gap-1 mt-auto transition-opacity ${
              viewMode === "list" ? "opacity-100 flex-shrink-0" : "opacity-60 group-hover:opacity-100 focus-within:opacity-100"
            }`}
          >
            {onDelete && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  void onDelete(file);
                }}
                className="inline-flex items-center gap-1 text-xs text-red-500 hover:text-red-300 p-1"
                title="Move to trash"
              >
                <Trash2 size={12} /> Delete
              </button>
            )}
            {onRename && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  void onRename(file);
                }}
                className="inline-flex items-center gap-1 text-xs text-violet-500 hover:text-violet-300 p-1"
                title="Rename"
              >
                <Pencil size={12} /> Rename
              </button>
            )}
            {onSendToWizard && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  onSendToWizard(file);
                }}
                className="inline-flex items-center gap-1 text-xs text-blue-500 hover:text-blue-300 p-1"
                title="Send to Music Video Wizard"
              >
                <Sparkles size={12} /> Wizard
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function hexToTailwind(hex: string): string {
  const map: Record<string, string> = {
    "#8b5cf6": "violet-600",
    "#3b82f6": "blue-600",
    "#22c55e": "green-600",
    "#f59e0b": "amber-600",
    "#ef4444": "red-600",
    "#ec4899": "pink-600",
    "#06b6d4": "cyan-600",
    "#a855f7": "purple-600",
  };
  return map[hex] || "gray-600";
}
