/**
 * StageHero — P1: the stage leads the dashboard.
 * Shows the latest rendered video (muted ambient loop) or, when the library
 * is empty, the signature blue→pink sweep as an invitation.
 */
import { useEffect, useRef, useState } from "react";
import { Clapperboard, Maximize, Minimize, Pause, Volume2, VolumeX, Zap, Play } from "lucide-react";
import type { OutputFile } from "@shared/types";
import { getOutputUrl, formatFileSize } from "../../state/outputStore";

interface StageHeroProps {
  video: OutputFile | null;
  videos: OutputFile[];
  featuredPath: string | null;
  onFeaturedChange: (relativePath: string | null) => void;
  hasOutputs: boolean;
  onOpenStage: () => void;
}

function fmtClock(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const r = Math.floor(sec % 60);
  return `${m}:${r.toString().padStart(2, "0")}`;
}

export function StageHero({
  video,
  videos,
  featuredPath,
  onFeaturedChange,
  hasOutputs,
  onOpenStage,
}: StageHeroProps) {
  const isAuto = !featuredPath || !videos.some((v) => v.relative_path === featuredPath);
  const selectValue = isAuto ? "" : featuredPath;
  // Live playback clock for the stage readout + progress hairline
  // (T-PLT-205): real numbers from the playing element, nothing simulated.
  const [playT, setPlayT] = useState({ t: 0, d: 0 });
  useEffect(() => {
    setPlayT({ t: 0, d: 0 });
  }, [video?.relative_path]);
  const playPct = playT.d > 0 ? Math.min(100, (playT.t / playT.d) * 100) : 0;
  // Sound stays opt-in: autoplay must start muted or browsers block it,
  // so the stage opens silent and this cluster is the way in (same
  // pattern as the Media Library card volume control, T-PLT-194).
  const videoRef = useRef<HTMLVideoElement>(null);
  const [isMuted, setIsMuted] = useState(true);
  const [videoVolume, setVideoVolume] = useState(0.8);
  const [isPlaying, setIsPlaying] = useState(true);
  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      void v.play().catch(() => null);
    } else {
      v.pause();
    }
  };
  const toggleMute = () => {
    const next = !isMuted;
    setIsMuted(next);
    const v = videoRef.current;
    if (v) {
      v.muted = next;
      if (!next) v.volume = videoVolume;
    }
  };
  const onVolumeChange = (raw: string) => {
    const vol = Number(raw);
    setVideoVolume(vol);
    const v = videoRef.current;
    if (v) {
      v.volume = vol;
      if (vol > 0 && isMuted) {
        setIsMuted(false);
        v.muted = false;
      }
    }
  };
  // Clicking the picture fullscreen the stage itself -- the old caption
  // link opened the raw file in a new tab, which is not what "watch it
  // bigger" means on a dashboard (T-PLT-214).
  const sectionRef = useRef<HTMLElement>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);
  useEffect(() => {
    const onFsChange = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", onFsChange);
    return () => document.removeEventListener("fullscreenchange", onFsChange);
  }, []);
  const toggleFullscreen = () => {
    const el = sectionRef.current;
    if (!el) return;
    if (document.fullscreenElement) {
      void document.exitFullscreen().catch(() => null);
    } else {
      void el.requestFullscreen().catch(() => null);
    }
  };
  return (
    <section
      ref={sectionRef}
      aria-label="Stage"
      className={`stage-alive relative overflow-hidden border border-white/10 bg-black/30 mb-6 ${isFullscreen ? "rounded-none" : "rounded-2xl"}`}
    >
      {video ? (
        <>
          <div className="block">
            <video
              ref={videoRef}
              src={getOutputUrl(video.relative_path)}
              className="w-full aspect-video object-cover cursor-pointer"
              title="Click for fullscreen"
              onClick={toggleFullscreen}
              autoPlay
              muted={isMuted}
              loop
              playsInline
              onLoadedMetadata={(e) =>
                setPlayT({ t: 0, d: e.currentTarget.duration || 0 })
              }
              onTimeUpdate={(e) =>
                setPlayT({
                  t: e.currentTarget.currentTime,
                  d: e.currentTarget.duration || 0,
                })
              }
              onPlay={() => setIsPlaying(true)}
              onPause={() => setIsPlaying(false)}
            />
          </div>
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent" />
          <div className="pointer-events-none absolute top-3 left-3 z-10 flex items-center gap-1.5 rounded-full bg-black/55 backdrop-blur-sm px-2.5 py-1 border border-white/15">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            <span className="text-[10px] font-mono uppercase tracking-[0.18em] text-white/85">
              Playing
            </span>
          </div>
          <div className="absolute top-3 right-3 z-10 flex items-center gap-1.5 rounded-full bg-black/55 backdrop-blur-sm px-2.5 py-1 border border-white/15">
            <button
              onClick={togglePlay}
              className="text-white/85 hover:text-white"
              aria-label={isPlaying ? "Pause stage video" : "Play stage video"}
              title={isPlaying ? "Pause" : "Play"}
            >
              {isPlaying ? <Pause size={14} /> : <Play size={14} />}
            </button>
            <button
              onClick={toggleFullscreen}
              className="text-white/85 hover:text-white"
              aria-label={isFullscreen ? "Exit fullscreen" : "Fullscreen stage"}
              title={isFullscreen ? "Exit fullscreen" : "Fullscreen"}
            >
              {isFullscreen ? <Minimize size={14} /> : <Maximize size={14} />}
            </button>
            <button
              onClick={toggleMute}
              className="text-white/85 hover:text-white"
              aria-label={isMuted ? "Unmute stage audio" : "Mute stage audio"}
              title={isMuted ? "Unmute" : "Mute"}
            >
              {isMuted || videoVolume === 0 ? (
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
              value={isMuted ? 0 : videoVolume}
              onChange={(e) => onVolumeChange(e.target.value)}
              className="w-16 accent-violet-500"
              aria-label="Stage volume"
            />
          </div>
          <div className="absolute bottom-0 inset-x-0 p-4 flex items-end justify-between gap-3 pointer-events-none">
            <div className="min-w-0">
              <p className="text-[11px] uppercase tracking-widest text-white/80 font-semibold">
                {isAuto ? "Latest render" : "Featured"}
              </p>
              <p className="text-sm font-semibold text-white break-words leading-snug" title={video.filename}>
                {video.filename}
              </p>
              <p className="text-[11px] text-white/70">
                {formatFileSize(video.size_bytes)}
                {playT.d > 0 && (
                  <span className="font-mono tabular-nums text-white/60">
                    {"  "}·{"  "}
                    {fmtClock(playT.t)} / {fmtClock(playT.d)}
                  </span>
                )}
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0 pointer-events-auto">
              {videos.length > 1 && (
                <label className="flex items-center gap-1.5">
                  <Clapperboard size={14} className="text-white/60" />
                  <select
                    aria-label="Choose featured video"
                    value={selectValue}
                    onChange={(e) => onFeaturedChange(e.target.value || null)}
                    className="bg-black/60 text-white text-xs rounded-md border border-white/20 px-2 py-1.5 max-w-[280px] truncate"
                  >
                    <option value="">Auto — latest</option>
                    {videos.map((v) => (
                      <option key={v.relative_path} value={v.relative_path}>
                        {v.filename}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <button
                onClick={onOpenStage}
                className="btn btn-primary btn-sm shrink-0"
              >
                <Zap size={14} /> Open stage
              </button>
            </div>
          </div>
          <div className="pointer-events-none absolute bottom-0 inset-x-0 h-[3px] bg-white/10 z-10">
            <div
              className="h-full"
              style={{
                width: `${playPct}%`,
                background:
                  "linear-gradient(90deg, oklch(72% 0.13 290), oklch(72% 0.13 330))",
                transition: "width 0.3s linear",
              }}
            />
          </div>
        </>
      ) : (
        <button
          onClick={onOpenStage}
          className="stage-hero-sweep w-full aspect-[21/9] flex flex-col items-center justify-center gap-3 text-center px-6"
          aria-label="Open the visualizer stage"
        >
          <span className="w-12 h-12 rounded-2xl bg-white/10 border border-white/20 backdrop-blur-sm flex items-center justify-center">
            <Play size={20} className="text-white" />
          </span>
          <span>
            <span className="block text-lg font-bold text-white">The stage is dark.</span>
            <span className="block text-sm text-white/70 mt-1">
              {hasOutputs
                ? "Open the visualizer and play something."
                : "Drop a track below to light it up."}
            </span>
          </span>
        </button>
      )}
    </section>
  );
}
