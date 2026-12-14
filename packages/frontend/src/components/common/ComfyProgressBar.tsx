/**
 * ComfyProgressBar — a ComfyUI job's progress as a bar, not a percentage
 * (owner preference, 2026-12-14). Determinate while the active-progress
 * poll reports a percent; an indeterminate sliding fill before that and
 * for phases without one (queued, submitting, finalizing). The text line
 * under the bar carries the phase only, never the number.
 */
import {
  comfyPhaseLabel,
  type ComfyActiveProgress,
} from "../../hooks/useComfyActiveProgress";
import styles from "./ComfyProgressBar.module.css";

export function ComfyProgressBar({ progress }: { progress: ComfyActiveProgress | null }) {
  const percent =
    progress?.status === "running" && progress.percent != null
      ? Math.min(100, Math.max(0, progress.percent))
      : null;
  return (
    <div className={styles.block}>
      <div
        className={styles.track}
        role="progressbar"
        aria-label="Progress"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent != null ? Math.round(percent) : undefined}
      >
        {percent != null ? (
          <div className={styles.fill} style={{ width: `${percent}%` }} />
        ) : (
          <div className={`${styles.fill} ${styles.indeterminate}`} />
        )}
      </div>
      <p className={styles.label}>{comfyPhaseLabel(progress)}</p>
    </div>
  );
}
