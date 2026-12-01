/**
 * AudioDurationCard — displays a track's duration as MM:SS.
 *
 * `durationSeconds` is the raw length in seconds (from the backend analysis
 * pipeline or client probe). `formattedLabel` is an optional override shown
 * verbatim beneath the value (e.g. "3:42 total" or a source note); when
 * omitted the card shows a beat/segment-agnostic hint instead.
 */
import { Clock } from "lucide-react";
import { DS } from "../../../styles/designSystem";

export interface AudioDurationCardProps {
  durationSeconds: number;
  formattedLabel?: string;
}

/** Format seconds as MM:SS (zero-padded minutes and seconds). */
function formatMMSS(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "00:00";
  const total = Math.floor(seconds);
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function AudioDurationCard({
  durationSeconds,
  formattedLabel,
}: AudioDurationCardProps) {
  return (
    <div className={DS.card}>
      <div className="flex items-center gap-2 mb-2">
        <Clock size={16} className="text-accent" />
        <span className="text-xs text-muted">Duration</span>
      </div>
      <p className="text-xl font-bold text-foreground">
        {formatMMSS(durationSeconds)}
      </p>
      <p className="text-xs text-muted">
        {formattedLabel ?? "total length"}
      </p>
    </div>
  );
}