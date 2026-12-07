/**
 * TransportBar — playback controls at the bottom of Kinetic Typography.
 *
 * Purely presentational: play/pause, seek scrubber, time displays,
 * volume, mute, and job status. All interaction flows up via callbacks.
 */
import type { KineticVideoResponse } from "../../../services/api";

interface TransportBarProps {
  isPlaying: boolean;
  elapsed: number;
  duration: number;
  volume: number;
  onTogglePlay: () => void;
  onSeek: (t: number) => void;
  onVolumeChange: (v: number) => void;
  videoJob: KineticVideoResponse | null;
  videoJobStatus: string | null;
  videoJobError: string | null;
}

function formatTime(seconds: number): string {
  if (!Number.isFinite(seconds)) return "0:00";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export function TransportBar({
  isPlaying,
  elapsed,
  duration,
  volume,
  onTogglePlay,
  onSeek,
  onVolumeChange,
  videoJob,
  videoJobStatus,
  videoJobError,
}: TransportBarProps) {
  return (
    <div className="kt-transport">
      <div className="kt-transport-content">
        <button
          className="kt-play-btn"
          onClick={onTogglePlay}
          aria-label={isPlaying ? "Pause" : "Play"}
        >
          {isPlaying ? "⏸" : "▶"}
        </button>

        <div className="kt-time-display">
          {formatTime(elapsed)} / {formatTime(duration)}
        </div>

        <input
          type="range"
          min="0"
          max={Math.max(1, duration)}
          step="0.1"
          value={elapsed}
          onChange={(e) => onSeek(parseFloat(e.target.value))}
          className="kt-seek-bar"
        />

        <div className="kt-volume-label">Vol</div>
        <input
          type="range"
          min="0"
          max="1"
          step="0.05"
          value={volume}
          onChange={(e) => onVolumeChange(parseFloat(e.target.value))}
          className="kt-seek-bar"
        />

        {videoJobError && (
          <span className="kt-job-status text-red-400">
            {videoJobError}{" "}
            <button
              className="underline hover:text-red-300 text-xs ml-2"
              onClick={() => void onTogglePlay()}
            >
              Retry
            </button>
          </span>
        )}
        {videoJobStatus && (
          <span className="kt-job-status">{videoJobStatus}</span>
        )}
        {videoJob && !videoJobError && !videoJobStatus && (
          <span className="kt-job-status">
            {videoJob.message ?? `Queued job ${videoJob.job_id?.slice(0, 8)}`}
          </span>
        )}
      </div>
    </div>
  );
}