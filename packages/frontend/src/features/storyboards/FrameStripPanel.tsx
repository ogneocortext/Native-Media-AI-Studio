/**
 * Frame Strip panel (T-VID-46): a scene's frames in a line, order held
 * as data. Drag frames to rearrange them, park frames in the tray, and
 * Save writes only the strip record; the frame image files are never
 * copied or merged by arranging them. The preview composite under the
 * strip is rendered server-side from the SAVED record, so what it shows
 * is exactly the order any consumer of the record will read.
 */

import { useRef, useState } from "react";
import { Film, Plus, Upload, X } from "lucide-react";
import { stripFrameUrl, stripPreviewUrl } from "../../services/api/storyboards";
import type { StripFrame } from "./boardTypes";
import { useStoryboardStrip } from "./useStoryboardStrip";

interface DragState {
  from: "frames" | "tray";
  index: number;
}

export function FrameStripPanel({
  boardSlug,
  boardTitle,
}: {
  boardSlug: string | null;
  boardTitle: string;
}) {
  const {
    summaries,
    stripId,
    setStripId,
    strip,
    dirty,
    saving,
    uploading,
    error,
    saved,
    editStrip,
    handleCreate,
    handleSave,
    handleUpload,
  } = useStoryboardStrip(boardSlug);
  const [newTitle, setNewTitle] = useState("");
  const [drag, setDrag] = useState<DragState | null>(null);
  const [dropIndex, setDropIndex] = useState<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const moveDragged = (targetIndex: number | null) => {
    if (!strip || !drag) return;
    const frames = [...strip.frames];
    const tray = [...strip.tray];
    if (drag.from === "frames") {
      const [entry] = frames.splice(drag.index, 1);
      const insertAt =
        targetIndex === null ? frames.length : targetIndex > drag.index ? targetIndex - 1 : targetIndex;
      frames.splice(insertAt, 0, entry);
      editStrip({ frames });
    } else {
      const [entry] = tray.splice(drag.index, 1);
      const insertAt = targetIndex === null ? frames.length : targetIndex;
      frames.splice(insertAt, 0, entry);
      editStrip({ frames, tray });
    }
    setDrag(null);
    setDropIndex(null);
  };

  const sendToTray = (index: number) => {
    if (!strip) return;
    const frames = [...strip.frames];
    const [entry] = frames.splice(index, 1);
    editStrip({ frames, tray: [...strip.tray, entry] });
  };

  const sendToStrip = (index: number) => {
    if (!strip) return;
    const tray = [...strip.tray];
    const [entry] = tray.splice(index, 1);
    editStrip({ tray, frames: [...strip.frames, entry] });
  };

  const patchFrame = (index: number, patch: Partial<StripFrame>) => {
    if (!strip) return;
    editStrip({
      frames: strip.frames.map((frame, i) => (i === index ? { ...frame, ...patch } : frame)),
    });
  };

  const createTitle = newTitle.trim() || `${boardTitle} frames`;

  return (
    <div className="bg-[#0d0d15] rounded-2xl border border-gray-800/60 p-6 shadow-xl shadow-black/20">
      <div className="flex items-center justify-between flex-wrap gap-3 mb-1">
        <h3 className="text-sm font-semibold text-purple-300 flex items-center gap-2">
          <Film size={14} /> Frame Strip
        </h3>
        <div className="flex items-center gap-2">
          {summaries.length > 0 && (
            <select
              value={stripId ?? ""}
              onChange={(e) => setStripId(e.target.value || null)}
              className="bg-gray-800 border border-gray-700 rounded-lg text-xs px-2 py-1.5 text-gray-200"
            >
              {summaries.map((summary) => (
                <option key={summary.id} value={summary.id}>
                  {summary.title} ({summary.frame_count} frames)
                </option>
              ))}
            </select>
          )}
          {error && (
            <span className="text-[10px] text-red-400 max-w-56 truncate" title={error}>
              {error}
            </span>
          )}
          {!error && dirty && <span className="text-[10px] text-amber-400">Unsaved changes</span>}
          {!error && !dirty && saved && (
            <span className="text-[10px] text-emerald-400">Strip saved</span>
          )}
          <button
            onClick={() => void handleSave()}
            disabled={!strip || !dirty || saving}
            className="px-3 py-1.5 bg-amber-600 hover:bg-amber-700 disabled:bg-gray-700 rounded-lg text-xs font-medium"
          >
            {saving ? "Saving..." : "Save Strip"}
          </button>
        </div>
      </div>
      <p className="text-[11px] text-gray-500 mb-4">
        Frames in a line, order held as data. Drag to rearrange; saving rewrites only the strip
        record, never the image files.
      </p>

      <div className="flex items-center gap-2 mb-4">
        <input
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          placeholder={`${boardTitle} frames`}
          className="bg-gray-800 border border-gray-700 rounded-lg text-xs px-2 py-1.5 text-gray-200 w-56"
        />
        <button
          onClick={() => void handleCreate(createTitle)}
          className="px-3 py-1.5 bg-purple-600 hover:bg-purple-700 rounded-lg text-xs font-medium flex items-center gap-1.5"
        >
          <Plus size={12} /> New strip
        </button>
        {strip && (
          <>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                if (files.length > 0) void handleUpload(files);
                e.target.value = "";
              }}
            />
            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
              className="px-3 py-1.5 bg-gray-800 hover:bg-gray-700 disabled:bg-gray-700 rounded-lg text-xs font-medium flex items-center gap-1.5"
            >
              <Upload size={12} /> {uploading ? "Uploading..." : "Add frames"}
            </button>
          </>
        )}
      </div>

      {!strip ? (
        <p className="text-xs text-gray-500">
          {summaries.length === 0
            ? "No strips yet. Create one, then add its frames."
            : "Select a strip to arrange its frames."}
        </p>
      ) : (
        <>
          <div
            className="flex gap-3 overflow-x-auto pb-3 min-h-36"
            onDragOver={(e) => {
              if (drag) {
                e.preventDefault();
                setDropIndex(null);
              }
            }}
            onDrop={(e) => {
              e.preventDefault();
              moveDragged(null);
            }}
          >
            {strip.frames.length === 0 && (
              <p className="text-xs text-gray-500 self-center">
                The strip is empty. Add frames, or pull them up from the tray.
              </p>
            )}
            {strip.frames.map((frame, index) => (
              <div
                key={frame.file}
                draggable
                onDragStart={() => setDrag({ from: "frames", index })}
                onDragEnd={() => {
                  setDrag(null);
                  setDropIndex(null);
                }}
                onDragOver={(e) => {
                  if (drag) {
                    e.preventDefault();
                    e.stopPropagation();
                    setDropIndex(index);
                  }
                }}
                onDrop={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  moveDragged(index);
                }}
                className={`shrink-0 w-44 bg-[#12121a] border rounded-lg p-2 cursor-grab ${
                  dropIndex === index && drag ? "border-purple-400" : "border-gray-800"
                } ${drag?.from === "frames" && drag.index === index ? "opacity-40" : ""}`}
              >
                <img
                  src={stripFrameUrl(strip.id, frame.file)}
                  alt={frame.label}
                  className="w-full h-24 object-cover rounded"
                  draggable={false}
                />
                <div className="flex items-center justify-between mt-2">
                  <span className="text-[10px] font-mono text-purple-400">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <button
                    onClick={() => sendToTray(index)}
                    title="Move to tray (out of the order, file kept)"
                    className="text-gray-500 hover:text-gray-200"
                  >
                    <X size={12} />
                  </button>
                </div>
                <input
                  value={frame.label}
                  onChange={(e) => patchFrame(index, { label: e.target.value })}
                  className="w-full bg-gray-800 border border-gray-700 rounded text-[11px] px-1.5 py-1 mt-1 text-gray-200"
                />
                <label className="flex items-center gap-1 mt-1 text-[10px] text-gray-500">
                  hold
                  <input
                    type="number"
                    min={0.1}
                    step={0.1}
                    value={frame.hold}
                    onChange={(e) =>
                      patchFrame(index, { hold: Math.max(0.1, Number(e.target.value) || 0.1) })
                    }
                    className="w-16 bg-gray-800 border border-gray-700 rounded text-[11px] px-1.5 py-0.5 text-gray-200"
                  />
                  s
                </label>
              </div>
            ))}
          </div>

          {strip.tray.length > 0 && (
            <div className="mt-2">
              <h4 className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-2">
                Tray: not in the order
              </h4>
              <div className="flex gap-3 overflow-x-auto pb-2">
                {strip.tray.map((frame, index) => (
                  <div
                    key={frame.file}
                    draggable
                    onDragStart={() => setDrag({ from: "tray", index })}
                    onDragEnd={() => setDrag(null)}
                    className="shrink-0 w-32 bg-[#12121a] border border-gray-800 rounded-lg p-2 opacity-80"
                  >
                    <img
                      src={stripFrameUrl(strip.id, frame.file)}
                      alt={frame.label}
                      className="w-full h-16 object-cover rounded"
                      draggable={false}
                    />
                    <div className="text-[10px] text-gray-400 truncate mt-1.5">{frame.label}</div>
                    <button
                      onClick={() => sendToStrip(index)}
                      className="mt-1 w-full px-2 py-1 bg-purple-900/30 hover:bg-purple-900/50 text-purple-300 rounded text-[10px] font-medium"
                    >
                      Add to strip
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {strip.frames.length > 0 && (
            <div className="mt-4">
              <h4 className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-2">
                Preview from the saved strip
              </h4>
              <img
                src={stripPreviewUrl(strip.id, strip.revision)}
                alt={`Preview of ${strip.title} in saved order`}
                className="max-w-full rounded border border-gray-800"
              />
              <p className="text-[10px] text-gray-500 mt-1.5">
                {dirty
                  ? "Showing the last saved order. Save the strip to re-render the preview."
                  : `Rendered from the saved record, revision ${strip.revision}. This is the order a render pipeline reads.`}
              </p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
