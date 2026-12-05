/**
 * BeatDensityChart — displays beat density per bar.
 *
 * Beat density shows how many beats occur in each bar (measure). Higher bars
 * mean more rhythmic activity; lower bars mean sparser sections. Each bar
 * represents one measure (4 beats by default).
 */

import { getEnergyColor } from "./EnergyChart";

export interface BeatDensityPoint {
  bar: number;
  time: number;
  count: number;
  section: string;
  energy: number;
}

const BEATS_PER_BAR = 4;

export function buildBeatDensity(
  beats: number[],
  sections: { type: string; start: number; end: number; energy: number }[],
): BeatDensityPoint[] {
  // A bar is 4 BEATS, not a 4-second window: derive the bar from the beat's
  // INDEX and the bar's time from that bar's first beat timestamp.
  const barMap = new Map<number, { count: number; time: number; section: string; energy: number }>();

  beats.forEach((time, index) => {
    const bar = Math.floor(index / BEATS_PER_BAR);
    const existing = barMap.get(bar);
    if (existing) {
      existing.count += 1;
    } else {
      barMap.set(bar, { count: 1, time, section: "", energy: 0 });
    }
  });

  // Assign each bar the section whose time span overlaps the bar's start.
  for (const data of barMap.values()) {
    const section = sections.find((s) => data.time >= s.start && data.time < s.end);
    if (section) {
      data.section = section.type;
      data.energy = section.energy;
    }
  }

  return Array.from(barMap.entries())
    .map(([bar, data]) => ({
      bar,
      time: data.time,
      count: data.count,
      section: data.section,
      energy: data.energy,
    }))
    .sort((a, b) => a.bar - b.bar);
}

export { getEnergyColor };

export function BeatDensityChart({ data }: { data: BeatDensityPoint[] }) {
  const hasData = data.length > 0;
  const maxCount = hasData ? Math.max(...data.map((d) => d.count), 1) : 1;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-foreground">Beat Density per Bar</h3>
        <span className="text-xs text-muted">4 beats per bar</span>
      </div>
      <p className="text-xs text-muted">
        Shows how many beats fall in each measure. Taller bars = more rhythmic activity; shorter
        bars = sparser sections. Colored by song section.
      </p>
      <div className="h-32 bg-surface/50 rounded-lg overflow-hidden">
        {hasData ? (
          <svg
            viewBox="0 0 100 32"
            preserveAspectRatio="none"
            className="w-full h-full"
            role="img"
            aria-label="Beat density per bar"
          >
            {data.map((d, i) => {
              const barWidth = 100 / data.length;
              const height = (d.count / maxCount) * 30;
              return (
                <rect
                  key={d.bar}
                  x={i * barWidth}
                  y={32 - height}
                  width={Math.max(barWidth - 0.2, 0.1)}
                  height={height}
                  fill={getEnergyColor(d.energy)}
                />
              );
            })}
          </svg>
        ) : (
          <p className="text-xs text-muted p-4">Beat density visualization</p>
        )}
      </div>
    </div>
  );
}