/**
 * Character registry editor (stage 2, Item B).
 *
 * The board's cast, invoked by name: each entry carries the name scenes
 * use, a primary reference asset (a local file path), any further
 * reference paths, wardrobe notes, and an acting note (how this character
 * moves, gestures, holds still). The entry shape matches the storyboard
 * generator's character entries, so generated and hand-authored boards
 * share one registry format.
 *
 * Privacy discipline: reference paths point at the owner's local files or
 * private runtime storage. Boards are runtime state under storage/; seed
 * files in the repo carry names and notes only, never personal imagery.
 */

import type { BoardCharacter } from "./boardTypes";

const inputCls =
  "w-full bg-gray-900/60 border border-gray-700/60 rounded px-2 py-1 text-[11px] text-gray-200 focus:outline-none focus:border-purple-500/60";
const labelCls = "block text-[9px] font-semibold text-gray-500 uppercase tracking-wider mb-0.5";

export function BoardCharactersEditor({
  characters,
  onChange,
}: {
  characters: BoardCharacter[] | undefined;
  onChange: (characters: BoardCharacter[]) => void;
}) {
  const list = characters ?? [];
  const patch = (idx: number, next: Partial<BoardCharacter>) =>
    onChange(list.map((entry, i) => (i === idx ? { ...entry, ...next } : entry)));
  const remove = (idx: number) => onChange(list.filter((_, i) => i !== idx));
  const add = () => onChange([...list, { name: "" }]);

  return (
    <div className="px-6 py-3 border-b border-gray-800 bg-[#0c0c14]">
      <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">
        Characters
        <span className="ml-2 normal-case font-normal text-gray-500">
          the registry scenes invoke by name
        </span>
      </h3>
      {list.length === 0 && (
        <p className="text-[11px] text-gray-500 mb-2">No characters registered on this board yet.</p>
      )}
      <div className="space-y-2">
        {list.map((entry, idx) => (
          <div key={idx} className="rounded border border-gray-700/40 bg-gray-900/30 p-2 space-y-1.5">
            <div className="grid grid-cols-2 gap-1.5">
              <label className="block">
                <span className={labelCls}>Name (the tag scenes use)</span>
                <input
                  type="text"
                  value={entry.name}
                  onChange={(e) => patch(idx, { name: e.target.value })}
                  className={inputCls}
                />
              </label>
              <label className="block">
                <span className={labelCls}>Reference asset (local path)</span>
                <input
                  type="text"
                  value={entry.asset ?? ""}
                  onChange={(e) => patch(idx, { asset: e.target.value })}
                  className={inputCls}
                />
              </label>
              <label className="block">
                <span className={labelCls}>Wardrobe</span>
                <input
                  type="text"
                  value={entry.wardrobe ?? ""}
                  onChange={(e) => patch(idx, { wardrobe: e.target.value })}
                  className={inputCls}
                />
              </label>
              <label className="block">
                <span className={labelCls}>Acting note</span>
                <input
                  type="text"
                  value={entry.acting ?? ""}
                  onChange={(e) => patch(idx, { acting: e.target.value })}
                  className={inputCls}
                />
              </label>
            </div>
            <label className="block">
              <span className={labelCls}>More reference paths (one per line)</span>
              <textarea
                rows={Math.min(3, Math.max(1, (entry.refs ?? []).length))}
                value={(entry.refs ?? []).join("\n")}
                onChange={(e) =>
                  patch(idx, {
                    refs: e.target.value.split("\n").filter((line) => line.length > 0),
                  })
                }
                className={inputCls}
              />
            </label>
            <button
              type="button"
              onClick={() => remove(idx)}
              className="text-[10px] text-red-400 hover:text-red-300"
            >
              Remove character
            </button>
          </div>
        ))}
      </div>
      <button
        type="button"
        onClick={add}
        className="mt-2 px-2 py-1 bg-purple-900/30 hover:bg-purple-900/50 text-purple-300 rounded text-[10px] font-medium"
      >
        Add character
      </button>
    </div>
  );
}
