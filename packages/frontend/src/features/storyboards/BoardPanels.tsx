/**
 * BoardPanels (T-VID-68): the storyboard itself. One panel per scene,
 * in board order, image first: the scene's approved still (or its
 * generated panel image) fills the frame, and the only text on a panel
 * is its number, section, time window, a two-line caption, and the
 * lyric line when the scene carries one. Everything else about a
 * scene (direction fields, production state, takes) lives in the
 * inspector that opens when a panel is selected, not on the board's
 * face. A scene with no image yet renders an empty frame, the way a
 * paper board looks before the art lands.
 */

import { useState } from "react";
import { ImageOff, Plus } from "lucide-react";
import type { StoryboardBoard } from "./boardTypes";
import { formatBoardTimecode } from "./boardTypes";
import { sceneImageRef } from "./productionLogic";
import { boardMediaUrl } from "../../services/api/storyboards";

/** "16:9" / "4x3" style lock values -> a CSS aspect-ratio string. */
function boardAspectRatio(board: StoryboardBoard): string {
  const raw = board.locks?.aspect_ratio ?? "";
  const match = /(\d+(?:\.\d+)?)\s*[:x/]\s*(\d+(?:\.\d+)?)/.exec(raw);
  if (match) return `${match[1]} / ${match[2]}`;
  return "16 / 9";
}

export function BoardPanels({
  board,
  activeScene,
  onSelectScene,
  onAddScene,
}: {
  board: StoryboardBoard;
  activeScene: number | null;
  onSelectScene: (idx: number | null) => void;
  onAddScene?: () => void;
}) {
  const aspectRatio = boardAspectRatio(board);
  // Image refs that failed to load, keyed by scene id + ref: the panel
  // falls back to its empty frame instead of showing a broken image.
  const [failed, setFailed] = useState<ReadonlySet<string>>(new Set());

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {board.scenes.map((scene, idx) => {
        const ref = sceneImageRef(scene);
        const failKey = `${scene.id}:${ref ?? ""}`;
        const showImage = ref !== null && !failed.has(failKey);
        const caption =
          scene.visual.length > 0 ? scene.visual : (scene.description ?? "");
        const lyric = scene.lyric_lines.find((line) => line.trim() !== "");
        const selected = activeScene === idx;
        return (
          <div
            key={scene.id}
            role="button"
            tabIndex={0}
            aria-pressed={selected}
            onClick={() => onSelectScene(selected ? null : idx)}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onSelectScene(selected ? null : idx);
              }
            }}
            className={`text-left bg-[#12121a] border rounded-xl p-2.5 cursor-pointer transition-colors ${
              selected
                ? "border-purple-500/70 ring-1 ring-purple-500/40"
                : "border-gray-800 hover:border-gray-600"
            }`}
          >
            <div
              className="relative w-full overflow-hidden rounded-lg bg-black/50"
              style={{ aspectRatio }}
            >
              {showImage ? (
                <img
                  src={boardMediaUrl(board.slug, ref)}
                  alt={scene.title ?? scene.section}
                  loading="lazy"
                  className="absolute inset-0 h-full w-full object-cover"
                  onError={() =>
                    setFailed((prev) => new Set(prev).add(failKey))
                  }
                />
              ) : (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-1.5 text-gray-600">
                  <ImageOff size={18} />
                  <span className="text-[10px] uppercase tracking-wider">
                    No still yet
                  </span>
                </div>
              )}
              <span className="absolute left-2 top-2 px-1.5 py-0.5 rounded bg-black/60 text-[10px] font-mono text-gray-200">
                {String(idx + 1).padStart(2, "0")}
              </span>
            </div>
            <div className="px-1 pt-2">
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-xs font-medium text-gray-100 truncate">
                  {scene.title ?? scene.section}
                </span>
                <span className="text-[10px] font-mono text-gray-500 shrink-0">
                  {formatBoardTimecode(scene.start)}–{formatBoardTimecode(scene.end)}
                </span>
              </div>
              {caption && (
                <p className="text-[11px] leading-snug text-gray-400 line-clamp-2 mt-1">
                  {caption}
                </p>
              )}
              {lyric && (
                <p className="text-[11px] italic text-gray-500 truncate mt-1">
                  &ldquo;{lyric}&rdquo;
                </p>
              )}
            </div>
          </div>
        );
      })}
      {onAddScene && (
        <button
          onClick={onAddScene}
          className="text-left bg-transparent border border-dashed border-gray-700/70 hover:border-purple-500/50 rounded-xl p-2.5 transition-colors group"
        >
          <div
            className="w-full rounded-lg flex flex-col items-center justify-center gap-1.5 text-gray-500 group-hover:text-purple-300"
            style={{ aspectRatio }}
          >
            <Plus size={18} />
            <span className="text-[10px] uppercase tracking-wider">Add scene</span>
          </div>
          <div className="px-1 pt-2">
            <span className="text-xs text-gray-500 group-hover:text-gray-300">
              New panel at the end of the board
            </span>
          </div>
        </button>
      )}
    </div>
  );
}
