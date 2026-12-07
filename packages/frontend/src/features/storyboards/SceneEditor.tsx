/**
 * Per-scene direction editor for a canonical storyboard board.
 *
 * Every field here is authored direction that persists on the board and
 * rides the compile payload. Timing edits are absolute seconds; the
 * backend store validates them against the compiler's rules (end after
 * start, no overlaps) when the board is saved.
 */

import { useId } from "react";
import type { BoardCharacter, BoardLocks, BoardReferenceEntry, BoardScene } from "./boardTypes";
import { lockSummary } from "./BoardLocksEditor";
import { SceneProductionEditor } from "./SceneProductionEditor";

const inputCls =
  "w-full bg-gray-900/60 border border-gray-700/60 rounded px-2 py-1 text-[11px] text-gray-200 focus:outline-none focus:border-purple-500/60";
const labelCls = "block text-[9px] font-semibold text-gray-500 uppercase tracking-wider mb-0.5";

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className={labelCls}>{label}</span>
      {children}
    </label>
  );
}

export function SceneEditor({
  scene,
  locks,
  characters,
  references,
  onChange,
}: {
  scene: BoardScene;
  locks?: BoardLocks;
  characters?: BoardCharacter[];
  references?: BoardReferenceEntry[];
  onChange: (patch: Partial<BoardScene>) => void;
}) {
  const characterListId = useId();
  const matchedCharacter = (characters ?? []).find(
    (entry) => entry.name !== "" && entry.name === scene.character_ref,
  );
  const setNum = (field: "start" | "end") => (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = parseFloat(e.target.value);
    onChange({ [field]: Number.isFinite(value) ? value : 0 });
  };
  const setText =
    (field: keyof BoardScene) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      onChange({ [field]: e.target.value });
    };
  const invalidTiming = !(scene.end > scene.start);
  const inherited = lockSummary(locks);

  return (
    <div className="mt-2 pt-2 border-t border-gray-700/50 space-y-2" onClick={(e) => e.stopPropagation()}>
      {inherited.length > 0 && (
        <div className="rounded bg-gray-900/40 border border-gray-700/40 px-2 py-1.5">
          <p className="text-[9px] font-semibold text-gray-500 uppercase tracking-wider mb-1">
            Board locks (inherited)
          </p>
          <ul className="space-y-0.5">
            {inherited.map(({ label, value }) => (
              <li key={label} className="text-[10px] text-gray-400 truncate" title={value}>
                <span className="text-gray-500">{label}:</span> {value}
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="grid grid-cols-3 gap-1.5">
        <Field label="Start (s)">
          <input type="number" step="0.1" min="0" value={scene.start} onChange={setNum("start")} className={inputCls} />
        </Field>
        <Field label="End (s)">
          <input type="number" step="0.1" min="0" value={scene.end} onChange={setNum("end")} className={inputCls} />
        </Field>
        <Field label="Section">
          <input type="text" value={scene.section} onChange={setText("section")} className={inputCls} />
        </Field>
      </div>
      {invalidTiming && (
        <p className="text-[10px] text-red-400">End must be after start, or the board will not save.</p>
      )}
      <Field label="Lyric lines (one per line)">
        <textarea
          rows={Math.min(6, Math.max(1, scene.lyric_lines.length))}
          value={scene.lyric_lines.join("\n")}
          onChange={(e) =>
            onChange({ lyric_lines: e.target.value.split("\n").filter((line) => line.length > 0) })
          }
          className={inputCls}
        />
      </Field>
      <Field label="Visual (what is on screen)">
        <textarea rows={3} value={scene.visual} onChange={setText("visual")} className={inputCls} />
      </Field>
      <Field label="Camera direction">
        <textarea rows={2} value={scene.camera_text ?? ""} onChange={setText("camera_text")} className={inputCls} />
      </Field>
      <Field label="End state (what the final frame must show)">
        <textarea rows={2} value={scene.end_state ?? ""} onChange={setText("end_state")} className={inputCls} />
      </Field>
      <Field label="Character (registry name, or free text)">
        <input
          type="text"
          list={characterListId}
          value={scene.character_ref ?? ""}
          onChange={setText("character_ref")}
          className={inputCls}
        />
        <datalist id={characterListId}>
          {(characters ?? [])
            .filter((entry) => entry.name !== "")
            .map((entry) => (
              <option key={entry.name} value={entry.name} />
            ))}
        </datalist>
      </Field>
      {matchedCharacter?.acting && (
        <p className="text-[10px] text-gray-500 -mt-1">
          Acting ({matchedCharacter.name}): {matchedCharacter.acting}
        </p>
      )}
      <Field label="Prompt (draft cheap, approve, then lock)">
        <textarea
          rows={2}
          value={scene.prompt_text ?? ""}
          onChange={setText("prompt_text")}
          className={inputCls}
        />
      </Field>
      <label className="flex items-start gap-2 cursor-pointer">
        <input
          type="checkbox"
          checked={scene.prompt_locked ?? false}
          onChange={(e) => onChange({ prompt_locked: e.target.checked })}
          className="mt-0.5 accent-purple-500"
        />
        <span className="text-[10px] text-gray-400">
          Prompt locked
          <span className="block text-gray-500">
            The Preview rule: the prompt is drafted cheap, approved, then locked on the scene
            before any full render. The lock is your decision recorded on the board, not a
            gate. Nothing generates from this page.
          </span>
        </span>
      </label>
      <div className="grid grid-cols-2 gap-1.5">
        <Field label="Palette">
          <input type="text" value={scene.palette_text ?? ""} onChange={setText("palette_text")} className={inputCls} />
        </Field>
        <Field label="Transition">
          <input type="text" value={scene.transition ?? ""} onChange={setText("transition")} className={inputCls} />
        </Field>
        <Field label="Typography">
          <input type="text" value={scene.typography ?? ""} onChange={setText("typography")} className={inputCls} />
        </Field>
        <Field label="Technique">
          <input type="text" value={scene.technique ?? ""} onChange={setText("technique")} className={inputCls} />
        </Field>
      </div>
      <Field label="Blender / 3D note">
        <input type="text" value={scene.blender ?? ""} onChange={setText("blender")} className={inputCls} />
      </Field>
      <SceneProductionEditor scene={scene} references={references} onChange={onChange} />
    </div>
  );
}
