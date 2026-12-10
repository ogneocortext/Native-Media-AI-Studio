/**
 * TransportBar — playback controls at the bottom of Kinetic Typography.
 *
 * Purely presentational: play/pause, seek scrubber, time displays,
 * volume, and job status. All interaction flows up via callbacks.
 *
 * Styled by the page's CSS module (the transport block in
 * KineticTypography.module.css). Until T-VIZ-86 this component was built
 * from global kt-* classes that no stylesheet defines, so it rendered as
 * raw browser defaults: a grey button, two default-width range inputs,
 * and plain text crammed at the left of the bar. The kt-* names remain
 * as hook classes only.
 */
import { Pause, Play } from "lucide-react";
import type { KineticVideoResponse } from "../../../services/api";
import styles from "../KineticTypography.module.css";

interface TransportBarProps {
  isPlaying: boolean;
  elapsed: number;
  duration: number;
  volume: number;
  onTogglePlay: () => void;
  onSeek: (t: number) => void;
  onVolumeChange: (v: number) => void;
  /** Re-run the failed video generation. Until T-VIZ-86 the Retry button
   * called onTogglePlay, so it toggled playback instead of retrying. */
  onRetry?: () => void;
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
  onRetry,
  videoJob,
  videoJobStatus,
  videoJobError,
}: TransportBarProps) {
  return (
    <div className={`${styles.transportContent} kt-transport`}>
      <button
        className={`${styles.playBtn} kt-play-btn`}
        onClick={onTogglePlay}
        aria-label={isPlaying ? "Pause" : "Play"}
      >
        {isPlaying ? (
          <Pause size={16} fill="currentColor" />
        ) : (
          <Play size={16} fill="currentColor" />
        )}
      </button>

      <div className={`${styles.timeDisplay} kt-time-display`}>
        {formatTime(elapsed)} / {formatTime(duration)}
      </div>

      <input
        type="range"
        min="0"
        max={Math.max(1, duration)}
        step="0.1"
        value={elapsed}
        onChange={(e) => onSeek(parseFloat(e.target.value))}
        className={`${styles.seekBar} kt-seek-bar`}
        aria-label="Seek"
      />

      <div className={`${styles.volumeLabel} kt-volume-label`}>Vol</div>
      <input
        type="range"
        min="0"
        max="1"
        step="0.05"
        value={volume}
        onChange={(e) => onVolumeChange(parseFloat(e.target.value))}
        className={`${styles.volumeBar} kt-volume-bar`}
        aria-label="Volume"
      />

      {videoJobError && (
        <span className={`${styles.jobStatus} ${styles.jobStatusError} kt-job-status`}>
          {videoJobError}
          {onRetry && (
            <button className={styles.retryBtn} onClick={() => void onRetry()}>
              Retry
            </button>
          )}
        </span>
      )}
      {videoJobStatus && (
        <span className={`${styles.jobStatus} kt-job-status`}>{videoJobStatus}</span>
      )}
      {videoJob && !videoJobError && !videoJobStatus && (
        <span className={`${styles.jobStatus} kt-job-status`}>
          {videoJob.message ?? `Queued job ${videoJob.job_id?.slice(0, 8)}`}
        </span>
      )}
    </div>
  );
}
