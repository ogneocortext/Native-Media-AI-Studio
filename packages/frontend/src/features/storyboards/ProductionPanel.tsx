/**
 * Production panel (T-VID-65): the v2 music-video process as the board's
 * operating checklist. Gates across the top (song map, references,
 * stills, takes, grade), a per-scene pacing readout against the
 * section cut-rate bands, the locked reference set, and the grade plan.
 * Everything here writes to board.production through the same dirty /
 * save flow as the other board editors.
 */

import type {
  BoardProduction,
  BoardReferenceEntry,
  ReferenceStatus,
  StoryboardBoard,
} from "./boardTypes";
import { boardGates, scenePacing } from "./productionLogic";

const inputCls =
  "w-full bg-gray-900/60 border border-gray-700/60 rounded px-2 py-1 text-[11px] text-gray-200 focus:outline-none focus:border-purple-500/60";
const labelCls = "block text-[9px] font-semibold text-gray-500 uppercase tracking-wider mb-0.5";

const REF_KINDS: BoardReferenceEntry["kind"][] = [
  "character",
  "vehicle",
  "location",
  "style",
  "prop",
  "other",
];
const REF_STATUSES: ReferenceStatus[] = ["missing", "present", "approved"];

const PACING_STYLE: Record<string, string> = {
  "in-band": "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  long: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  short: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  unbanded: "bg-gray-500/15 text-gray-400 border-gray-500/40",
};

export function ProductionPanel({
  board,
  onChange,
}: {
  board: StoryboardBoard;
  onChange: (patch: Partial<BoardProduction>) => void;
}) {
  const production = board.production ?? {};
  const references = production.references ?? [];
  const grade = production.grade ?? {};
  const gates = boardGates(board);

  const setReferences = (next: BoardReferenceEntry[]) => onChange({ references: next });
  const setGrade = (patch: Partial<NonNullable<BoardProduction["grade"]>>) =>
    onChange({ grade: { ...grade, ...patch } });

  const addReference = () => {
    const id = `ref-${references.length + 1}-${references.length}`;
    setReferences([
      ...references,
      { id, label: "", kind: "other", status: "missing" },
    ]);
  };

  return (
    <div className="px-6 py-3 border-b border-gray-800 bg-[#0c0c14]">
      <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">
        Production pipeline
        <span className="ml-2 normal-case font-normal text-gray-500">
          song map, locked references, approved stills, selected takes, one grade
        </span>
      </h3>

      <div className="flex flex-wrap gap-1.5 mb-3">
        {gates.map((gate) => (
          <span
            key={gate.id}
            title={gate.detail}
            className={`px-2 py-1 rounded border text-[10px] font-medium ${
              gate.done
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
                : "bg-gray-800/60 text-gray-400 border-gray-700/60"
            }`}
          >
            {gate.done ? "Done" : "Open"} · {gate.label}
            <span className="ml-1 font-normal opacity-75">{gate.detail}</span>
          </span>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div>
          <p className={labelCls}>Pacing by section (cut-rate bands)</p>
          <div className="space-y-1 max-h-44 overflow-y-auto pr-1">
            {board.scenes.map((scene) => {
              const pacing = scenePacing(scene);
              return (
                <div key={scene.id} className="flex items-center gap-2 text-[11px]">
                  <span className="text-gray-500 font-mono w-14 shrink-0 truncate">{scene.id}</span>
                  <span className="text-gray-300 w-24 shrink-0 truncate">{scene.section}</span>
                  <span className="text-gray-500 w-12 shrink-0">
                    {pacing.duration.toFixed(1)}s
                  </span>
                  <span
                    className={`px-1.5 py-0.5 rounded border text-[9px] font-medium ${PACING_STYLE[pacing.status]}`}
                  >
                    {pacing.band
                      ? `${pacing.status} (${pacing.band.min}-${pacing.band.max}s)`
                      : "no band"}
                  </span>
                </div>
              );
            })}
          </div>
          <p className="text-[10px] text-gray-500 mt-1.5">
            Verses hold 2-6s (builds count as verses), choruses cut 0.5-3s (drops count as
            choruses), bridges hold 4-10s (intros and outros count as bridges). A long scene is
            covered by cutting between native-speed takes, never by stretching one.
          </p>
        </div>

        <div>
          <p className={labelCls}>Grade plan (post order: edit, upscale, correct, one LUT, grain last)</p>
          <div className="grid grid-cols-2 gap-2">
            <label className="block">
              <span className={labelCls}>Hero LUT</span>
              <input
                type="text"
                value={grade.lut ?? ""}
                placeholder="e.g. outrun-hero.cube"
                onChange={(e) => setGrade({ lut: e.target.value })}
                className={inputCls}
              />
            </label>
            <label className="block">
              <span className={labelCls}>LUT strength % (50-80)</span>
              <input
                type="number"
                min={0}
                max={100}
                value={typeof grade.strength === "number" ? grade.strength : ""}
                onChange={(e) => {
                  const value = parseFloat(e.target.value);
                  setGrade({ strength: Number.isFinite(value) ? value : undefined });
                }}
                className={inputCls}
              />
            </label>
          </div>
          <label className="flex items-start gap-2 cursor-pointer mt-2">
            <input
              type="checkbox"
              checked={grade.evolving ?? false}
              onChange={(e) => setGrade({ evolving: e.target.checked })}
              className="mt-0.5 accent-purple-500"
            />
            <span className="text-[10px] text-gray-400">
              Evolving grade
              <span className="block text-gray-500">
                The look travels across the song (per-scene grade stage in the scene editor)
                instead of one fixed LUT.
              </span>
            </span>
          </label>
          <label className="block mt-1">
            <span className={labelCls}>Preset</span>
            <input
              type="text"
              value={production.preset ?? ""}
              placeholder="suno-3min"
              onChange={(e) => onChange({ preset: e.target.value })}
              className={inputCls}
            />
          </label>
        </div>
      </div>

      <div className="mt-3">
        <p className={labelCls}>
          Reference set (locked once, same files in the same order on every scene)
        </p>
        <div className="space-y-1.5">
          {references.map((entry, idx) => (
            <div key={entry.id} className="flex items-center gap-1.5">
              <input
                type="text"
                value={entry.label}
                placeholder="Label, e.g. Car bible - front 3/4"
                onChange={(e) =>
                  setReferences(
                    references.map((r, i) => (i === idx ? { ...r, label: e.target.value } : r)),
                  )
                }
                className={`${inputCls} flex-[2]`}
              />
              <select
                value={entry.kind}
                onChange={(e) =>
                  setReferences(
                    references.map((r, i) =>
                      i === idx
                        ? { ...r, kind: e.target.value as BoardReferenceEntry["kind"] }
                        : r,
                    ),
                  )
                }
                className={`${inputCls} flex-1`}
              >
                {REF_KINDS.map((kind) => (
                  <option key={kind} value={kind}>
                    {kind}
                  </option>
                ))}
              </select>
              <input
                type="text"
                value={entry.path ?? ""}
                placeholder="Reference file path"
                onChange={(e) =>
                  setReferences(
                    references.map((r, i) => (i === idx ? { ...r, path: e.target.value } : r)),
                  )
                }
                className={`${inputCls} flex-[2]`}
              />
              <select
                value={entry.status}
                onChange={(e) =>
                  setReferences(
                    references.map((r, i) =>
                      i === idx ? { ...r, status: e.target.value as ReferenceStatus } : r,
                    ),
                  )
                }
                className={`${inputCls} flex-1`}
              >
                {REF_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
              <button
                onClick={() => setReferences(references.filter((_, i) => i !== idx))}
                className="px-2 py-1 text-[10px] text-red-300 bg-red-900/30 hover:bg-red-900/50 rounded shrink-0"
              >
                Remove
              </button>
            </div>
          ))}
          {references.length === 0 && (
            <p className="text-[10px] text-gray-500">
              No references yet. The set the process expects: one sheet per person, a vehicle
              bible (front 3/4, side, rear 3/4, cabin wide), one plate per location, one style
              reference.
            </p>
          )}
          <button
            onClick={addReference}
            className="px-2 py-1 text-[10px] text-purple-300 bg-purple-900/30 hover:bg-purple-900/50 rounded"
          >
            Add reference
          </button>
        </div>
      </div>
    </div>
  );
}
