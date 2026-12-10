/**
 * LyricsPreview — the center preview stage of Kinetic Typography.
 *
 * Purely presentational: renders the lyric lines, section labels, bass
 * visualizer bar, and word-level karaoke highlighting. The parent owns all
 * state (elapsed, current line, styling) and passes it down as props.
 * A forwarded `previewRef` lets the parent run beat animations on the stage.
 */
import { useEffect } from "react";
import type { LyricLine } from "../../visualizer/components/KineticPresets";
import styles from "../KineticTypography.module.css";

interface LyricsPreviewProps {
  lines: LyricLine[];
  currentLineIndex: number;
  currentLine: LyricLine | null;
  fontSize: number;
  glowIntensity: number;
  currentColor: string;
  showSectionLabel: boolean;
  elapsed: number;
  previewRef: React.RefObject<HTMLDivElement | null>;
  /** The active kinetic preset's containerClass (e.g. "kinetic-phonk"),
   * applied to the stage so the preset's stylesheet identity (see
   * styles/visualizer.css) reaches the preview. */
  presetClassName?: string;
}

/** Karaoke-style word highlighting within a single line. */
function WordHighlightInline({
  line,
  time,
  color,
  glowIntensity,
}: {
  line: LyricLine;
  time: number;
  color: string;
  glowIntensity: number;
}) {
  if (!line.words || line.words.length === 0) {
    return <>{line.text}</>;
  }

  return (
    <>
      {line.words.map((word: { word: string; start: number; end: number }, i: number) => {
        const isPast = time >= word.end;
        const isCurrent = time >= word.start && time < word.end;

        return (
          <span key={i}>
            <span
              className={`${styles.word} kt-word ${isCurrent ? "current" : ""} ${isPast ? "past" : ""}`}
              style={{
                color: isPast || isCurrent ? color : `${color}60`,
                textShadow:
                  isCurrent && glowIntensity > 0
                    ? `0 0 ${18 * glowIntensity}px ${color}, 0 0 ${36 * glowIntensity}px ${color}80`
                    : "none",
                transition: "color 0.12s ease, text-shadow 0.12s ease",
              }}
            >
              {word.word}
            </span>
            {i < (line.words?.length ?? 0) - 1 ? " " : ""}
          </span>
        );
      })}
    </>
  );
}

export function LyricsPreview({
  lines,
  currentLineIndex,
  currentLine,
  fontSize,
  glowIntensity,
  currentColor,
  showSectionLabel,
  elapsed,
  previewRef,
  presetClassName,
}: LyricsPreviewProps) {
  // Auto-scroll lyrics to keep current line centered.
  useEffect(() => {
    const wrapper = previewRef.current;
    if (!wrapper || currentLineIndex < 0) return;
    const scroller = wrapper.querySelector<HTMLElement>(".kt-preview-lines");
    const activeEl = wrapper.querySelector<HTMLElement>(
      `[data-line-index="${currentLineIndex}"]`,
    );
    if (!scroller || !activeEl) return;
    const targetScroll =
      activeEl.offsetTop -
      scroller.offsetTop -
      scroller.clientHeight / 2 +
      activeEl.offsetHeight / 2;
    scroller.scrollTo({ top: Math.max(0, targetScroll), behavior: "smooth" });
  }, [currentLineIndex]);

  const lineColor = (idx: number) => {
    const isPast = currentLineIndex >= 0 && idx < currentLineIndex;
    const isCurrent = idx === currentLineIndex;
    if (isCurrent) return currentColor;
    if (isPast) return `${currentColor}60`;
    // Future lines stay readable (zinc-400): the old zinc-600 at distance
    // opacity rendered the bulk of the list as illegible ghosts (T-VIZ-85).
    return "#a1a1aa";
  };

  const lineStyle = (idx: number) => {
    const distance = currentLineIndex >= 0 ? Math.abs(idx - currentLineIndex) : 99;
    // Distance fade, kept readable: context lines are meant to be read
    // along with the song, so the floor is 0.35 with no blur. The old
    // ladder (0.55 / 0.25 / 0.08 plus up to 2px blur at distance) made
    // most of the list invisible (T-VIZ-85).
    const opacity =
      distance === 0 ? 1 : distance <= 1 ? 0.75 : distance <= 2 ? 0.5 : 0.35;
    const scale = distance === 0 ? 1 : distance <= 1 ? 0.97 : 0.94;
    const isCurrent = idx === currentLineIndex;
    return {
      color: lineColor(idx),
      fontSize: `${fontSize * scale}px`,
      opacity,
      textShadow:
        isCurrent && glowIntensity > 0
          ? `0 0 ${20 * glowIntensity}px ${currentColor}, 0 0 ${40 * glowIntensity}px ${currentColor}40`
          : "none",
      // Only color is transitioned here. The kinetic presets animate
      // transform/opacity/filter on the current line via anime.js, which
      // writes them inline every frame, and a CSS transition on any of
      // them damps each frame's write into a chase that renders the
      // preset animations invisible (T-VIZ-83). Font-size is not
      // transitioned either: the distance scaling changes every line's
      // size on each advance, and transitioning it reflowed the whole
      // list on every line change (T-VIZ-85).
      transition: "color 0.35s ease",
    };
  };

  return (
    <div
      className={`${styles.previewStage} kt-preview-stage${presetClassName ? ` ${presetClassName}` : ""}`}
      ref={previewRef}
    >
      <div className={`${styles.previewLyrics} kt-preview-lyrics`}>
        <div className={`${styles.previewMeta} kt-preview-meta`}>
          {showSectionLabel && currentLine && (
            <div
              className={`${styles.previewSection} kt-preview-section`}
              style={{ color: currentColor }}
            >
              {currentLine.section}
            </div>
          )}
          <div className={`${styles.audioBass} kt-audio-bass`}>
            <div className={`${styles.bassBar} kt-bass-bar`} />
          </div>
        </div>
        <div className={`${styles.previewLines} kt-preview-lines`}>
          {lines.length === 0 && (
            <div
              className={`${styles.previewLine} ${styles["previewLine--empty"]} kt-preview-line kt-preview-line--empty`}
            >
              No lyrics for this track — transcribe or edit to add them
            </div>
          )}
          {lines.map((line, idx) => {
            const isCurrent = idx === currentLineIndex;
            const isPast = currentLineIndex >= 0 && idx < currentLineIndex;
            return (
              <div
                key={idx}
                data-line-index={idx}
                className={`${styles.previewLine} ${isCurrent ? styles["previewLine--active"] : ""} ${isPast ? styles["previewLine--past"] : ""} kt-preview-line ${isCurrent ? "kt-preview-line--active" : ""} ${isPast ? "kt-preview-line--past" : ""}`}
                style={lineStyle(idx)}
              >
                {line.words && line.words.length > 0 ? (
                  <WordHighlightInline
                    line={line}
                    time={elapsed}
                    color={lineColor(idx)}
                    glowIntensity={isCurrent ? glowIntensity : 0}
                  />
                ) : (
                  line.text
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}