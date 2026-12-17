/**
 * PlaybackModal — plays a media file in an overlay.
 *
 * Audio: shows extracted cover art (`cover_image`) above `<audio controls autoplay>`;
 * no cover → Music placeholder + "No embedded cover" hint.
 * Video: `<video src="..." controls autoplay>`.
 *
 * All media is served via `getOutputUrl(relative_path)`.
 */
import { useCallback, useEffect, useState } from "react";
import { X, Music, Scissors, Loader2, Download, Captions, RectangleVertical } from "lucide-react";
import { getOutputUrl } from "../../../utils/url";
import {
  analyzeEditPoints,
  getEditAnalysis,
  getVideoChapters,
  renderRoughCut,
  reframeVideo,
} from "../../../services/api/media";
import type {
  EditAnalysis,
  ReframeResponse,
  RoughCutResponse,
  VideoChaptersResponse,
} from "../../../services/api/types";

interface PlaybackModalProps {
  isOpen: boolean;
  onClose: () => void;
  file: {
    filename: string;
    file_type: string;
    cover_image: string | null;
    has_cover: boolean;
    relative_path: string;
  };
}

export function PlaybackModal({ isOpen, onClose, file }: PlaybackModalProps) {
  const [analysis, setAnalysis] = useState<EditAnalysis | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);
  const [roughCut, setRoughCut] = useState<RoughCutResponse | null>(null);
  const [cutting, setCutting] = useState(false);
  const [chapters, setChapters] = useState<VideoChaptersResponse | null>(null);
  const [chaptersLoading, setChaptersLoading] = useState(false);
  const [reframe, setReframe] = useState<ReframeResponse | null>(null);
  const [reframing, setReframing] = useState(false);
  const [aspect, setAspect] = useState("vertical");

  // Load any cached edit analysis when the modal opens on a video.
  useEffect(() => {
    if (!isOpen || file.file_type !== "video") return;
    setAnalysis(null);
    setAnalyzeError(null);
    setRoughCut(null);
    setChapters(null);
    setReframe(null);
    let cancelled = false;
    getEditAnalysis(file.relative_path)
      .then((res) => {
        if (!cancelled && res.analysis) setAnalysis(res.analysis);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [isOpen, file.file_type, file.relative_path]);

  const runAnalysis = useCallback(async () => {
    setAnalyzing(true);
    setAnalyzeError(null);
    setRoughCut(null);
    try {
      const res = await analyzeEditPoints(file.relative_path, 10, true);
      if (res.analysis) setAnalysis(res.analysis);
      else setAnalyzeError(res.error ?? "analysis failed");
    } catch (e) {
      setAnalyzeError(e instanceof Error ? e.message : "analysis failed");
    } finally {
      setAnalyzing(false);
    }
  }, [file.relative_path]);

  const runRoughCut = useCallback(async () => {
    setCutting(true);
    try {
      const res = await renderRoughCut({ path: file.relative_path });
      setRoughCut(res);
    } catch (e) {
      setRoughCut({
        success: false,
        error: e instanceof Error ? e.message : "rough cut failed",
      });
    } finally {
      setCutting(false);
    }
  }, [file.relative_path]);

  const runChapters = useCallback(async () => {
    setChaptersLoading(true);
    try {
      setChapters(await getVideoChapters(file.relative_path));
    } catch (e) {
      setChapters({
        success: false,
        error: e instanceof Error ? e.message : "chapter analysis failed",
      });
    } finally {
      setChaptersLoading(false);
    }
  }, [file.relative_path]);

  const runReframe = useCallback(async () => {
    setReframing(true);
    try {
      setReframe(await reframeVideo({ path: file.relative_path, aspect }));
    } catch (e) {
      setReframe({
        success: false,
        error: e instanceof Error ? e.message : "reframe failed",
      });
    } finally {
      setReframing(false);
    }
  }, [file.relative_path, aspect]);

  if (!isOpen) return null;

  const isAudio = file.file_type === "audio";
  const isVideo = file.file_type === "video";
  const src = getOutputUrl(file.relative_path);
  const coverUrl = file.cover_image ? getOutputUrl(file.cover_image) : null;
  const roughCutUrl =
    roughCut?.success && roughCut.relative_path
      ? getOutputUrl(roughCut.relative_path)
      : null;

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLDivElement>) => {
      if (e.key === "Escape") onClose();
    },
    [onClose],
  );

  return (
    <div
      className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4"
      onClick={onClose}
      onKeyDown={handleKeyDown}
      role="dialog"
      aria-modal="true"
      aria-label={`Playback: ${file.filename}`}
    >
      <div
        className="bg-black/90 border border-white/10 rounded-xl max-w-2xl w-full max-h-[85vh] overflow-y-auto flex flex-col items-center gap-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between w-full px-4 py-2">
          <h3 className="text-lg font-semibold text-white break-words min-w-0">{file.filename}</h3>
          <button
            onClick={onClose}
            className="text-muted hover:text-white"
            aria-label="Close playback"
          >
            <X size={18} />
          </button>
        </div>

        {/* Media cover / player area */}
        <div className="w-full max-h-[60vh] flex items-center justify-center bg-gray-900/50 rounded-lg p-2">
          {coverUrl && isAudio ? (
            <div className="relative group">
              <img
                src={coverUrl}
                alt="Cover art"
                className="max-w-[300px] max-h-[300px] object-contain rounded bg-black"
              />
              <div className="absolute inset-0 flex items-center justify-center">
                <Music size={40} className="text-violet-400" />
              </div>
            </div>
          ) : null}
          {isAudio && !coverUrl ? (
            <div className="flex flex-col items-center justify-center h-64 w-64 bg-gray-800 rounded border border-gray-700">
              <Music size={48} className="text-gray-500 mb-2" />
              <p className="text-xs text-gray-500">No embedded cover</p>
            </div>
          ) : null}
          {isVideo ? (
            <video
              src={src}
              controls
              autoPlay
              className="max-w-full max-h-[60vh] rounded bg-black"
              aria-label={`Video: ${file.filename}`}
            />
          ) : null}
          {isAudio && coverUrl ? (
            <audio
              src={src}
              controls
              autoPlay
              className="w-full max-w-md mt-4"
              aria-label={`Audio: ${file.filename}`}
            />
          ) : null}
          {isAudio && !coverUrl ? (
            <audio
              src={src}
              controls
              autoPlay
              className="w-full max-w-md mt-4"
              aria-label={`Audio: ${file.filename}`}
            />
          ) : null}
        </div>

        <div className="w-full px-4 py-2 text-xs text-muted">
          <span>{file.file_type}</span>
          {src && <span className="ml-2">· {file.relative_path}</span>}
        </div>

        {isVideo ? (
          <div className="w-full px-4 pb-2">
            <div className="border border-white/10 rounded-lg p-3 bg-gray-900/40">
              <div className="flex items-center gap-2 mb-2">
                <Scissors size={14} className="text-primary" />
                <span className="text-sm font-medium text-white">Edit tools</span>
              </div>
              {!analysis && !analyzing ? (
                <button
                  onClick={() => void runAnalysis()}
                  className="px-3 py-1.5 text-xs bg-primary/20 text-primary rounded hover:bg-primary/30"
                >
                  Analyze edit points
                </button>
              ) : null}
              {analyzing ? (
                <div className="flex items-center gap-2 text-xs text-muted">
                  <Loader2 size={12} className="animate-spin" />
                  Detecting scene cuts &amp; silences…
                </div>
              ) : null}
              {analyzeError ? (
                <p className="text-xs text-red-400">{analyzeError}</p>
              ) : null}
              {analysis ? (
                <div className="text-xs text-muted space-y-1">
                  <p>
                    {analysis.scene_count} scenes · {analysis.silences.length}{" "}
                    silences · {analysis.keep_segments.length} keep segments
                    {analysis.duration
                      ? ` · ${Math.round(analysis.duration)}s`
                      : ""}
                    {analysis.source ? ` · via ${analysis.source}` : ""}
                  </p>
                  <div className="flex items-center gap-2 pt-1">
                    <button
                      onClick={() => void runAnalysis()}
                      className="px-3 py-1 text-xs bg-white/10 text-white rounded hover:bg-white/20"
                    >
                      Re-analyze
                    </button>
                    <button
                      onClick={() => void runRoughCut()}
                      disabled={cutting}
                      className="px-3 py-1 text-xs bg-primary/20 text-primary rounded hover:bg-primary/30 disabled:opacity-50 flex items-center gap-1"
                    >
                      {cutting ? (
                        <Loader2 size={11} className="animate-spin" />
                      ) : (
                        <Download size={11} />
                      )}
                      Export rough cut
                    </button>
                  </div>
                  {roughCut ? (
                    roughCut.success && roughCutUrl ? (
                      <p className="pt-1">
                        Rough cut ready:{" "}
                        <a
                          href={roughCutUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-primary hover:underline"
                        >
                          {roughCut.relative_path}
                        </a>{" "}
                        ({roughCut.segments} segments,{" "}
                        {Math.round(roughCut.kept_seconds ?? 0)}s kept)
                      </p>
                    ) : (
                      <p className="text-red-400 pt-1">
                        {roughCut.error ?? "rough cut failed"}
                      </p>
                    )
                  ) : null}
                </div>
              ) : null}

              <div className="border-t border-white/10 mt-3 pt-3 space-y-2">
                <div className="flex items-center gap-2">
                  <Captions size={14} className="text-primary" />
                  <span className="text-xs font-medium text-white">Chapters</span>
                </div>
                <button
                  onClick={() => void runChapters()}
                  disabled={chaptersLoading}
                  className="px-3 py-1 text-xs bg-white/10 text-white rounded hover:bg-white/20 disabled:opacity-50 flex items-center gap-1"
                >
                  {chaptersLoading ? (
                    <Loader2 size={11} className="animate-spin" />
                  ) : null}
                  Generate YouTube chapters
                </button>
                {chapters ? (
                  chapters.success && chapters.chapters?.length ? (
                    <div className="text-xs text-muted space-y-0.5">
                      <p>
                        {chapters.chapters_count} chapters
                        {chapters.meets_youtube_rules
                          ? " · meets YouTube rules"
                          : " · below YouTube minimum"}
                      </p>
                      {chapters.chapters.map((c) => (
                        <p key={c.time} className="font-mono">
                          {c.line}
                        </p>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-red-400">
                      {chapters.error ?? "no chapters generated"}
                    </p>
                  )
                ) : null}
              </div>

              <div className="border-t border-white/10 mt-3 pt-3 space-y-2">
                <div className="flex items-center gap-2">
                  <RectangleVertical size={14} className="text-primary" />
                  <span className="text-xs font-medium text-white">
                    Reframe for vertical
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <select
                    value={aspect}
                    onChange={(e) => setAspect(e.target.value)}
                    className="text-xs bg-gray-900 border border-white/10 rounded px-2 py-1 text-white"
                    aria-label="Reframe aspect ratio"
                  >
                    <option value="vertical">9:16 vertical</option>
                    <option value="portrait4x5">4:5 portrait</option>
                    <option value="square">1:1 square</option>
                    <option value="widescreen">16:9</option>
                  </select>
                  <button
                    onClick={() => void runReframe()}
                    disabled={reframing}
                    className="px-3 py-1 text-xs bg-primary/20 text-primary rounded hover:bg-primary/30 disabled:opacity-50 flex items-center gap-1"
                  >
                    {reframing ? (
                      <Loader2 size={11} className="animate-spin" />
                    ) : (
                      <Download size={11} />
                    )}
                    Reframe
                  </button>
                </div>
                {reframe ? (
                  reframe.success && reframe.relative_path ? (
                    <p className="text-xs text-muted">
                      Reframe ready:{" "}
                      <a
                        href={getOutputUrl(reframe.relative_path)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-primary hover:underline"
                      >
                        {reframe.relative_path}
                      </a>{" "}
                      ({reframe.out_w}×{reframe.out_h}
                      {reframe.faces_found != null
                        ? ` · ${reframe.faces_found} face hits`
                        : ""}
                      {reframe.segments != null
                        ? ` · ${reframe.segments} segments`
                        : ""}
                      )
                    </p>
                  ) : (
                    <p className="text-xs text-red-400">
                      {reframe.error ?? "reframe failed"}
                    </p>
                  )
                ) : null}
              </div>
            </div>
          </div>
        ) : null}

        <button
          onClick={onClose}
          className="px-4 py-2 bg-primary/20 text-primary rounded hover:bg-primary/30"
        >
          Close
        </button>
      </div>
    </div>
  );
}
