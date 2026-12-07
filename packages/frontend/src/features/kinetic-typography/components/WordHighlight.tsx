/**
 * WordHighlight — karaoke-style word highlighting within a single lyric line.
 *
 * Each word gets its own span so the current word can be highlighted while
 * past words fade. Purely presentational.
 */
import type { LyricLine } from "../../visualizer/components/KineticPresets";

interface WordHighlightProps {
  line: LyricLine;
  time: number;
  color: string;
  glowIntensity: number;
}

export function WordHighlight({
  line,
  time,
  color,
  glowIntensity,
}: WordHighlightProps) {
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
              className={`kt-word ${isCurrent ? "current" : ""} ${isPast ? "past" : ""}`}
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