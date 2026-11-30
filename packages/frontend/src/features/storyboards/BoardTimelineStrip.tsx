/**
 * Timeline strip (stage 2, Item C): the whole song at once while
 * directing one scene.
 *
 * Scenes render as blocks sized by their duration against the board's
 * total length; consecutive scenes sharing a section group under one
 * section label. Clicking a block selects its scene (clicking the active
 * block deselects, matching the scene list). The strip renders only what
 * the board already knows — scene start/end/section — and runs no
 * analysis of its own.
 */

import { formatBoardTimecode, type StoryboardBoard } from "./boardTypes";

export function BoardTimelineStrip({
  board,
  activeScene,
  onSelectScene,
}: {
  board: StoryboardBoard;
  activeScene: number | null;
  onSelectScene: (idx: number | null) => void;
}) {
  const scenes = board.scenes;
  const total = Math.max(board.duration || 0, ...scenes.map((scene) => scene.end), 0);
  if (scenes.length === 0 || total <= 0) return null;

  const runs: { label: string; start: number; end: number }[] = [];
  for (const scene of scenes) {
    const label = scene.section || scene.id;
    const last = runs[runs.length - 1];
    if (last && last.label === label) {
      last.end = scene.end;
    } else {
      runs.push({ label, start: scene.start, end: scene.end });
    }
  }

  return (
    <div className="px-6 py-3 border-b border-gray-800 bg-[#0a0a12]">
      <div className="flex items-baseline justify-between mb-1">
        <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">Timeline</h3>
        <span className="text-[10px] text-gray-500 font-mono">
          0:00 – {formatBoardTimecode(total)}
        </span>
      </div>
      <div className="relative h-4 mb-0.5" aria-hidden>
        {runs.map((run, i) => (
          <span
            key={i}
            className="absolute top-0 text-[9px] font-semibold uppercase tracking-wider text-gray-500 truncate pl-0.5"
            style={{
              left: `${(run.start / total) * 100}%`,
              width: `${Math.max(0, ((run.end - run.start) / total) * 100)}%`,
            }}
          >
            {run.label}
          </span>
        ))}
      </div>
      <div className="flex gap-px h-9">
        {scenes.map((scene, idx) => {
          const dur = Math.max(0, scene.end - scene.start);
          const active = activeScene === idx;
          return (
            <button
              key={scene.id || idx}
              type="button"
              onClick={() => onSelectScene(active ? null : idx)}
              title={`${scene.id} · ${scene.section || "scene"} · ${formatBoardTimecode(scene.start)} – ${formatBoardTimecode(scene.end)}`}
              className={`relative overflow-hidden rounded-sm px-1 text-left transition-colors ${
                active
                  ? "bg-purple-600/70 text-white"
                  : "bg-gray-800/80 text-gray-400 hover:bg-gray-700/80"
              }`}
              style={{ flexGrow: Math.max(dur, 0.5), flexBasis: 0 }}
            >
              <span className="block text-[9px] font-mono truncate">{scene.id}</span>
              <span className="block text-[9px] truncate opacity-75">
                {dur % 1 === 0 ? `${dur}s` : `${dur.toFixed(1)}s`}
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
