import { Pause, Play, Volume2, VolumeX } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { formatTime } from "../../utils/format";

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2];

export interface AudioTransportProps {
  /**
   * Drive an existing element (renders no `<audio>` of its own). The ref is
   * polled each commit so a remounted element (`key={audioUrl}` on track
   * change) is re-attached without the caller re-keying the transport.
   */
  audioRef?: React.RefObject<HTMLAudioElement | null>;
  /**
   * Render an owned hidden element with this src. When both are given, the
   * owned element is also exposed through `audioRef` (merged ref), so pages
   * that pause their player from elsewhere keep working.
   */
  src?: string;
  crossOrigin?: "anonymous" | "use-credentials" | "";
  autoPlay?: boolean;
  /** Forwarded to an owned `<audio>`; ignored in external-element mode. */
  onPlay?: () => void;
  onPause?: () => void;
  onEnded?: () => void;
  onError?: () => void;
  onCanPlay?: () => void;
  className?: string;
  ariaLabel?: string;
  /** Hide the time readout + seek bar when the host surface already shows
   *  its own timeline (the Visualizer's stage playhead, T-VIZ-93). */
  hideProgress?: boolean;
}

/**
 * One custom transport for every `<audio controls>` in the app (plan 1.1):
 * play/pause, time, seek, volume, speed. Chrome's stock player was visually
 * unrelated to the studio's dark chrome and trippedlicate — this replaces all
 * browser-native audio controls.
 */
export function AudioTransport({
  audioRef,
  src,
  crossOrigin,
  autoPlay,
  onPlay,
  onPause,
  onEnded,
  onError,
  onCanPlay,
  className = "",
  ariaLabel = "Audio transport",
  hideProgress = false,
}: AudioTransportProps) {
  const ownedRef = useRef<HTMLAudioElement | null>(null);
  const [el, setEl] = useState<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [rate, setRate] = useState(1);
  const scrubbingRef = useRef(false);

  const resolveTarget = useCallback(
    () => (src ? ownedRef.current : (audioRef?.current ?? null)),
    [src, audioRef],
  );

  // Resolve the element to drive. Owned elements are picked up through the
  // ref after commit; external refs are re-read every commit so a remounted
  // element (track change) re-attaches without a transport re-key.
  useEffect(() => {
    const next = resolveTarget();
    setEl((prev) => (prev === next ? prev : next));
  });

  // Commit-driven resolution misses swaps that happen while the page is
  // quiet (T-VIZ-92): on a track change the cached element can outlive its
  // replacement -- the readout kept the previous track's duration and Play
  // silently targeted the dead element (its blob src already revoked). A
  // cheap reconciler re-checks the ref so the transport always drives the
  // live element; the state setter bails out when nothing changed.
  useEffect(() => {
    const id = setInterval(() => {
      const next = resolveTarget();
      setEl((prev) => (prev === next ? prev : next));
    }, 400);
    return () => clearInterval(id);
  }, [resolveTarget]);

  useEffect(() => {
    if (!el) return;
    const syncTime = () => {
      if (!scrubbingRef.current) setCurrent(el.currentTime);
    };
    const syncMeta = () => setDuration(Number.isFinite(el.duration) ? el.duration : 0);
    const syncPlay = () => setPlaying(!el.paused);
    const syncVol = () => {
      setVolume(el.volume);
      setMuted(el.muted);
    };
    const syncRate = () => setRate(el.playbackRate);
    syncTime();
    syncMeta();
    syncPlay();
    syncVol();
    syncRate();
    el.addEventListener("timeupdate", syncTime);
    el.addEventListener("seeked", syncTime);
    el.addEventListener("loadedmetadata", syncMeta);
    el.addEventListener("durationchange", syncMeta);
    el.addEventListener("play", syncPlay);
    el.addEventListener("pause", syncPlay);
    el.addEventListener("ended", syncPlay);
    el.addEventListener("volumechange", syncVol);
    el.addEventListener("ratechange", syncRate);
    return () => {
      el.removeEventListener("timeupdate", syncTime);
      el.removeEventListener("seeked", syncTime);
      el.removeEventListener("loadedmetadata", syncMeta);
      el.removeEventListener("durationchange", syncMeta);
      el.removeEventListener("play", syncPlay);
      el.removeEventListener("pause", syncPlay);
      el.removeEventListener("ended", syncPlay);
      el.removeEventListener("volumechange", syncVol);
      el.removeEventListener("ratechange", syncRate);
    };
  }, [el]);

  // Handlers resolve the element fresh at interaction time (T-VIZ-92):
  // a click must never land on a detached element the state has not
  // caught up with yet.
  const liveEl = () => resolveTarget() ?? el;

  const toggle = () => {
    const target = liveEl();
    if (!target) return;
    if (target.paused) void target.play().catch(() => undefined);
    else target.pause();
  };

  const seek = (value: number) => {
    const target = liveEl();
    if (!target) return;
    target.currentTime = value;
    setCurrent(value);
  };

  const setVol = (value: number) => {
    const target = liveEl();
    if (!target) return;
    target.volume = value;
    target.muted = value === 0 ? target.muted : false;
    setVolume(value);
    setMuted(target.muted);
  };

  const toggleMute = () => {
    const target = liveEl();
    if (!target) return;
    target.muted = !target.muted;
    setMuted(target.muted);
  };

  const changeRate = (value: number) => {
    const target = liveEl();
    if (!target) return;
    target.playbackRate = value;
    setRate(value);
  };

  const max = duration > 0 ? duration : 0;

  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={`viz-transport flex items-center gap-4 min-w-0 flex-1 ${className}`}
    >
      {src && (
        <audio
          ref={(node) => {
            ownedRef.current = node;
            if (audioRef) audioRef.current = node;
          }}
          src={src}
          crossOrigin={crossOrigin}
          autoPlay={autoPlay}
          preload="metadata"
          className="hidden viz-audio"
          onPlay={onPlay}
          onPause={onPause}
          onEnded={onEnded}
          onError={onError}
          onCanPlay={onCanPlay}
        />
      )}

      <button
        type="button"
        onClick={toggle}
        disabled={!el}
        aria-label={playing ? "Pause" : "Play"}
        title={playing ? "Pause" : "Play"}
        className={`viz-transport-btn viz-transport-btn--play shrink-0 disabled:opacity-40`}
      >
        {playing ? <Pause size={17} /> : <Play size={17} className="ml-0.5" />}
      </button>

      {!hideProgress && (
        <div className="viz-progress-wrap flex-1 min-w-0">
          <span className="viz-time-readout text-xs">
            {formatTime(current)} / {formatTime(duration)}
          </span>
          <div
            className="viz-progress-bar relative"
            onPointerDown={() => {
              scrubbingRef.current = true;
            }}
            onPointerUp={() => {
              scrubbingRef.current = false;
            }}
          >
            <input
              type="range"
              min={0}
              max={max}
              step={0.01}
              value={Math.min(current, max)}
              disabled={!el || max === 0}
              aria-label="Seek"
              onChange={(e) => seek(Number(e.target.value))}
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
            />
            <div
              className="viz-progress-fill absolute left-0 top-0 h-full origin-left"
              style={{ transform: `scaleX(${max > 0 ? current / max : 0})` }}
            />
          </div>
        </div>
      )}

      <div className="shrink-0 flex items-center gap-2">
        <button
          type="button"
          onClick={toggleMute}
          disabled={!el}
          aria-label={muted ? "Unmute" : "Mute"}
          aria-pressed={muted}
          title={muted ? "Unmute" : "Mute"}
          className="viz-transport-btn shrink-0 disabled:opacity-40"
        >
          {muted || volume === 0 ? <VolumeX size={16} /> : <Volume2 size={16} />}
        </button>
        <input
          type="range"
          min={0}
          max={1}
          step={0.01}
          value={muted ? 0 : volume}
          disabled={!el}
          aria-label="Volume"
          onChange={(e) => setVol(Number(e.target.value))}
          className="w-24 h-1.5 cursor-pointer disabled:opacity-40 viz-scrollbar"
        />
      </div>

      <label className="shrink-0 flex items-center gap-2 text-xs text-[var(--text-tertiary)]">
        <span className="shrink-0">×</span>
        <select
          value={rate}
          disabled={!el}
          aria-label="Playback speed"
          title="Playback speed"
          onChange={(e) => changeRate(Number(e.target.value))}
          className="viz-track-select text-xs bg-transparent border-transparent py-0 disabled:opacity-40"
        >
          {SPEEDS.map((s) => (
            <option key={s} value={s}>
              {s}×
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
