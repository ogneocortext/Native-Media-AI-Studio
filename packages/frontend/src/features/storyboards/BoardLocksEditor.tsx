/**
 * Board-level locks editor (stage 2, Item A).
 *
 * Direction decided once for the whole board: aspect, palette, camera
 * policy, lighting, location, and style reference. Every scene inherits
 * these; a scene's own fields win where both exist. The locks persist on
 * the board and ride the compile payload at board level. Editing here
 * marks the board dirty through the same save flow as scene edits.
 */

import type { BoardLocks } from "./boardTypes";

const inputCls =
  "w-full bg-gray-900/60 border border-gray-700/60 rounded px-2 py-1 text-[11px] text-gray-200 focus:outline-none focus:border-purple-500/60";
const labelCls = "block text-[9px] font-semibold text-gray-500 uppercase tracking-wider mb-0.5";

const FIELDS: { key: keyof BoardLocks; label: string; placeholder: string }[] = [
  { key: "aspect_ratio", label: "Aspect ratio", placeholder: "16:9" },
  { key: "palette", label: "Palette", placeholder: "Board color tokens" },
  { key: "camera_policy", label: "Camera policy", placeholder: "e.g. locked-off and slow pushes only" },
  { key: "lighting", label: "Lighting", placeholder: "Source, direction, quality, time of day" },
  { key: "location_ref", label: "Location", placeholder: "Set or location reference" },
  { key: "style_ref", label: "Style reference", placeholder: "Lookbook line: stock, grade, reference stills" },
];

export function BoardLocksEditor({
  locks,
  onChange,
}: {
  locks: BoardLocks | undefined;
  onChange: (patch: Partial<BoardLocks>) => void;
}) {
  return (
    <div className="px-6 py-3 border-b border-gray-800 bg-[#0c0c14]">
      <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">
        Board locks
        <span className="ml-2 normal-case font-normal text-gray-500">
          decided once, inherited by every scene; a scene's own fields win
        </span>
      </h3>
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-2">
        {FIELDS.map(({ key, label, placeholder }) => (
          <label key={key} className="block">
            <span className={labelCls}>{label}</span>
            <input
              type="text"
              value={typeof locks?.[key] === "string" ? (locks[key] as string) : ""}
              placeholder={placeholder}
              onChange={(e) => onChange({ [key]: e.target.value })}
              className={inputCls}
            />
          </label>
        ))}
      </div>
    </div>
  );
}

/** The set locks as label/value pairs, for read-only display in a scene. */
export function lockSummary(locks: BoardLocks | undefined): { label: string; value: string }[] {
  if (!locks) return [];
  return FIELDS.filter(({ key }) => typeof locks[key] === "string" && locks[key] !== "").map(
    ({ key, label }) => ({ label, value: locks[key] as string }),
  );
}
