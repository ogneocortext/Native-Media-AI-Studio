// Progress feedback for an in-flight transcription (T-VIZ-80).
//
// The transcribe endpoint is a single blocking request: the server loads
// the Whisper model (downloading ~1.6 GB on a cold first run), transcribes,
// and only then responds. The client cannot observe real server progress,
// so the honest feedback is a live elapsed clock plus a plain statement of
// what the wait consists of and when the server gives up. The give-up
// point mirrors the backend: TRANSCRIPTION_TIMEOUT_S in
// packages/backend/app/services/transcription.py defaults to 300s.

export const TRANSCRIPTION_TIMEOUT_SECONDS = 300;

// Elapsed values at or beyond this point get the "unusually long" wording.
export const TRANSCRIPTION_LONG_WAIT_SECONDS = 240;

/** Format a duration in seconds as m:ss (or h:mm:ss past an hour). */
export function formatElapsed(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const hours = Math.floor(s / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  const seconds = s % 60;
  const ss = String(seconds).padStart(2, "0");
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${ss}`;
  }
  return `${minutes}:${ss}`;
}

/** Status line shown while a transcription is in flight. */
export function transcribeProgressText(elapsedSeconds: number): string {
  const elapsed = formatElapsed(elapsedSeconds);
  if (elapsedSeconds >= TRANSCRIPTION_LONG_WAIT_SECONDS) {
    return (
      `Transcribing with Whisper... ${elapsed} elapsed. ` +
      `This is taking unusually long; the server gives up at ` +
      `${formatElapsed(TRANSCRIPTION_TIMEOUT_SECONDS)} and reports an error.`
    );
  }
  return (
    `Transcribing with Whisper... ${elapsed} elapsed. ` +
    `A cold first run also downloads the model (~1.6 GB), ` +
    `so a wait of a minute or two is normal.`
  );
}
