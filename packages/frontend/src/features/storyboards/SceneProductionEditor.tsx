/**
 * Per-scene production editor (T-VID-65): the v2 process at scene level.
 * The still is approved before motion work counts, the scene names the
 * references it uses from the board's locked set (same files, same
 * order), and takes are recorded with verdicts so selection, not
 * stretching, fills the scene window. Keeper coverage is computed from
 * the takes at native speed.
 */

import type {
  BoardReferenceEntry,
  BoardScene,
  BoardSceneProduction,
  BoardTake,
  StillStatus,
  TakeVerdict,
} from "./boardTypes";
import { keeperStats } from "./productionLogic";

const inputCls =
  "w-full bg-gray-900/60 border border-gray-700/60 rounded px-2 py-1 text-[11px] text-gray-200 focus:outline-none focus:border-purple-500/60";
const labelCls = "block text-[9px] font-semibold text-gray-500 uppercase tracking-wider mb-0.5";

const STILL_STATUSES: StillStatus[] = ["none", "drafted", "approved"];
const VERDICTS: TakeVerdict[] = ["unreviewed", "keeper", "discard"];

export function SceneProductionEditor({
  scene,
  references,
  onChange,
}: {
  scene: BoardScene;
  references?: BoardReferenceEntry[];
  onChange: (patch: Partial<BoardScene>) => void;
}) {
  const production: BoardSceneProduction = scene.production ?? {};
  const takes = production.takes ?? [];
  const refOrder = production.ref_order ?? [];
  const stats = keeperStats(scene);

  const setProduction = (patch: Partial<BoardSceneProduction>) =>
    onChange({ production: { ...production, ...patch } });
  const setTakes = (next: BoardTake[]) => setProduction({ takes: next });

  const toggleRef = (id: string, checked: boolean) => {
    const order = (references ?? []).map((entry) => entry.id);
    const next = checked
      ? [...refOrder, id].sort((a, b) => order.indexOf(a) - order.indexOf(b))
      : refOrder.filter((entry) => entry !== id);
    setProduction({ ref_order: next });
  };

  const addTake = () => {
    setTakes([
      ...takes,
      { id: `take-${takes.length + 1}`, file: "", verdict: "unreviewed" },
    ]);
  };

  return (
    <div className="mt-2 pt-2 border-t border-gray-700/50 space-y-2">
      <p className="text-[9px] font-semibold text-gray-500 uppercase tracking-wider">
        Production (stills first, then motion, then selection)
      </p>
      <div className="grid grid-cols-2 gap-1.5">
        <label className="block">
          <span className={labelCls}>Still status</span>
          <select
            value={production.still_status ?? "none"}
            onChange={(e) => setProduction({ still_status: e.target.value as StillStatus })}
            className={inputCls}
          >
            {STILL_STATUSES.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className={labelCls}>Grade stage</span>
          <input
            type="text"
            value={production.grade_stage ?? ""}
            placeholder="e.g. 1986, hinge, 2026"
            onChange={(e) => setProduction({ grade_stage: e.target.value })}
            className={inputCls}
          />
        </label>
      </div>
      <label className="block">
        <span className={labelCls}>Approved still (file)</span>
        <input
          type="text"
          value={production.still_image ?? ""}
          placeholder="Composed still for this scene"
          onChange={(e) => setProduction({ still_image: e.target.value })}
          className={inputCls}
        />
      </label>
      {production.still_status !== "approved" && (
        <p className="text-[10px] text-amber-300/90">
          Still not approved: a flaw fixed here costs a still retake; in motion it costs ten
          times that.
        </p>
      )}
      {(!references || references.length === 0) && (
        <p className="text-[10px] text-gray-500">
          No reference set on this board yet. Add the locked set in the Production panel; scenes
          attach from it here, in board order.
        </p>
      )}
      {references && references.length > 0 && (
        <div>
          <span className={labelCls}>References used (board order is the attach order)</span>
          <div className="space-y-0.5">
            {references.map((entry) => (
              <label key={entry.id} className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={refOrder.includes(entry.id)}
                  onChange={(e) => toggleRef(entry.id, e.target.checked)}
                  className="accent-purple-500"
                />
                <span className="text-[10px] text-gray-300 truncate">
                  {entry.label || entry.id}
                  <span className="text-gray-500"> · {entry.kind} · {entry.status}</span>
                </span>
              </label>
            ))}
          </div>
          <p className="text-[10px] text-gray-500 mt-0.5">
            With references attached, the prompt carries place, action, and camera only. Never
            re-describe appearance in words.
          </p>
        </div>
      )}
      <div>
        <span className={labelCls}>Takes</span>
        <div className="space-y-1.5">
          {takes.map((take, idx) => (
            <div key={take.id} className="flex items-center gap-1.5">
              <input
                type="text"
                value={take.file}
                placeholder="take file"
                onChange={(e) =>
                  setTakes(takes.map((t, i) => (i === idx ? { ...t, file: e.target.value } : t)))
                }
                className={`${inputCls} flex-[2]`}
              />
              <input
                type="number"
                step="0.1"
                min="0"
                value={typeof take.duration === "number" ? take.duration : ""}
                placeholder="s"
                onChange={(e) => {
                  const value = parseFloat(e.target.value);
                  setTakes(
                    takes.map((t, i) =>
                      i === idx
                        ? { ...t, duration: Number.isFinite(value) ? value : undefined }
                        : t,
                    ),
                  );
                }}
                className={`${inputCls} w-16`}
              />
              <select
                value={take.verdict ?? "unreviewed"}
                onChange={(e) =>
                  setTakes(
                    takes.map((t, i) =>
                      i === idx ? { ...t, verdict: e.target.value as TakeVerdict } : t,
                    ),
                  )
                }
                className={`${inputCls} w-24`}
              >
                {VERDICTS.map((verdict) => (
                  <option key={verdict} value={verdict}>
                    {verdict}
                  </option>
                ))}
              </select>
              <label
                className="flex items-center gap-1 shrink-0 cursor-pointer"
                title="Crop-level check: small print (dash icons, badges) drifts even when the big shapes hold"
              >
                <input
                  type="checkbox"
                  checked={take.crop_checked ?? false}
                  onChange={(e) =>
                    setTakes(
                      takes.map((t, i) =>
                        i === idx ? { ...t, crop_checked: e.target.checked } : t,
                      ),
                    )
                  }
                  className="accent-purple-500"
                />
                <span className="text-[9px] text-gray-400">crop</span>
              </label>
              <button
                onClick={() => setTakes(takes.filter((_, i) => i !== idx))}
                className="px-1.5 py-1 text-[10px] text-red-300 bg-red-900/30 hover:bg-red-900/50 rounded shrink-0"
              >
                X
              </button>
            </div>
          ))}
          {takes.length === 0 && (
            <p className="text-[10px] text-gray-500">
              No takes recorded. Draft cheap and expect a high discard rate; selection is the
              job.
            </p>
          )}
          <button
            onClick={addTake}
            className="px-2 py-1 text-[10px] text-purple-300 bg-purple-900/30 hover:bg-purple-900/50 rounded"
          >
            Add take
          </button>
        </div>
        {stats.keepers > 0 && (
          <p className={`text-[10px] mt-1 ${stats.covered ? "text-emerald-300" : "text-amber-300"}`}>
            Keepers: {stats.keeperSeconds.toFixed(1)}s of {stats.windowSeconds.toFixed(1)}s window
            {stats.covered
              ? " — covered at native speed."
              : " — short. Add takes or cut between keepers; never stretch."}
            {stats.uncheckedKeepers && " A keeper still needs its crop check."}
          </p>
        )}
      </div>
    </div>
  );
}
