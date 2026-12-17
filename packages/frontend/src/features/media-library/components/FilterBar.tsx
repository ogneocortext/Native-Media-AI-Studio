import type { ChangeEvent } from "react";
import { Search, X, Music, Clapperboard, Image as ImageIcon, Folder, LayoutGrid, EyeOff } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { DS } from "../../../styles/designSystem";
import type { Tag } from "../../../services/api";

export interface FilterState {
  query: string;
  fileType: string;
  tagFilter: string | null;
  excludedTagIds: string[];
  modelFilter: string | null;
  sortBy: "name" | "size" | "date";
  sortOrder: "asc" | "desc";
  groupByTrack: boolean;
}

// Category icons come from the app's Lucide set, like every other
// icon in the UI -- they were emoji characters before, which rendered
// in a different style (and a different weight) from the icon set.
const FILE_TYPE_OPTIONS: { value: string; label: string; icon: LucideIcon }[] = [
  { value: "all", label: "All Files", icon: LayoutGrid },
  { value: "audio", label: "Audio", icon: Music },
  { value: "video", label: "Video", icon: Clapperboard },
  { value: "image", label: "Image", icon: ImageIcon },
  { value: "other", label: "Other", icon: Folder },
];

/** Direction words for the active sort field — never a bare arrow. */
export function sortDirectionOptions(
  sortBy: FilterState["sortBy"],
): { value: "asc" | "desc"; label: string }[] {
  switch (sortBy) {
    case "date":
      return [
        { value: "desc", label: "Newest first" },
        { value: "asc", label: "Oldest first" },
      ];
    case "size":
      return [
        { value: "desc", label: "Largest first" },
        { value: "asc", label: "Smallest first" },
      ];
    case "name":
    default:
      return [
        { value: "asc", label: "A to Z" },
        { value: "desc", label: "Z to A" },
      ];
  }
}

interface FilterBarProps {
  filter: FilterState;
  tags: Tag[];
  onChange: (filter: FilterState) => void;
  /** Hide the file-type filter chips (used when the page is already scoped to one type). */
  hideFileTypeFilter?: boolean;
}

export function FilterBar({
  filter,
  tags,
  onChange,
  hideFileTypeFilter = false,
}: FilterBarProps) {
  const handleQueryChange = (e: ChangeEvent<HTMLInputElement>) => {
    onChange({ ...filter, query: e.target.value });
  };

  return (
    <div className={`${DS.card} px-3 py-2 mb-3`}>
      <div className="flex flex-wrap items-center gap-2">
        {/* Search */}
        <div className="flex items-center gap-2 flex-1 min-w-[180px]">
          <Search size={16} className="text-muted shrink-0" />
          <input
            type="text"
            placeholder="Search files…"
            value={filter.query}
            onChange={handleQueryChange}
            className={`${DS.input} flex-1 min-w-0`}
          />
          {filter.query && (
            <button
              onClick={() => onChange({ ...filter, query: "" })}
              className="text-muted hover:text-white shrink-0"
              title="Clear search"
            >
              <X size={14} />
            </button>
          )}
        </div>

        {/* File type -- the category filter (All / Audio / Video /
            Image / Other), always visible on the unscoped page. It used
            to hide behind a "More" toggle, which made filtering the
            main library by category undiscoverable; the dedicated
            sidebar pages cover the same categories one level up. */}
        {!hideFileTypeFilter && (
          <div className="flex flex-wrap items-center gap-1">
            {FILE_TYPE_OPTIONS.map((opt) => {
              const Icon = opt.icon;
              return (
                <button
                  key={opt.value}
                  onClick={() => onChange({ ...filter, fileType: opt.value, tagFilter: null })}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-sm font-medium whitespace-nowrap ${
                    filter.fileType === opt.value
                      ? "bg-primary text-white border border-primary/50 shadow-sm"
                      : "bg-black/40 text-muted border border-transparent hover:bg-black/50 hover:text-white"
                  }`}
                  title={opt.label}
                >
                  <Icon size={14} /> {opt.label}
                </button>
              );
            })}
          </div>
        )}

        {/* Tag — a select fed by the real tag list, so it works no matter
            how many tags exist (the old chip row overflowed the bar). */}
        <label className="flex items-center gap-1.5">
          <span className="text-xs text-muted">Tag</span>
          <select
            value={filter.tagFilter ?? ""}
            onChange={(e) =>
              onChange({ ...filter, tagFilter: e.target.value === "" ? null : e.target.value })
            }
            className={DS.selectSm}
          >
            <option value="">All tags</option>
            {tags.map((tag) => (
              <option key={tag.id} value={tag.id}>
                {tag.name}
              </option>
            ))}
          </select>
        </label>

        {/* Hide — pick a tag to drop every item carrying it out of the
            grid (T-PLT-218). Hidden tags sit as chips with an x to bring
            them back; the choice persists with the rest of the filter. */}
        <label className="flex items-center gap-1.5">
          <span className="text-xs text-muted">Hide</span>
          <select
            value=""
            onChange={(e) => {
              const id = e.target.value;
              if (id && !filter.excludedTagIds.includes(id)) {
                onChange({ ...filter, excludedTagIds: [...filter.excludedTagIds, id] });
              }
            }}
            className={DS.selectSm}
          >
            <option value="">Hide a tag…</option>
            {tags
              .filter((tag) => !filter.excludedTagIds.includes(tag.id))
              .map((tag) => (
                <option key={tag.id} value={tag.id}>
                  {tag.name}
                </option>
              ))}
          </select>
        </label>
        {filter.excludedTagIds.map((id) => {
          const tag = tags.find((t) => t.id === id);
          if (!tag) return null;
          return (
            <span
              key={id}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs bg-black/40 text-muted border border-white/10"
            >
              <EyeOff size={12} /> {tag.name}
              <button
                onClick={() =>
                  onChange({
                    ...filter,
                    excludedTagIds: filter.excludedTagIds.filter((x) => x !== id),
                  })
                }
                className="hover:text-white"
                title={`Show ${tag.name} again`}
              >
                <X size={12} />
              </button>
            </span>
          );
        })}

        {/* Model — filters by the generation model stored in sidecar metadata. */}
        <label className="flex items-center gap-1.5">
          <span className="text-xs text-muted">Model</span>
          <Search size={14} className="text-muted shrink-0" />
          <input
            type="text"
            placeholder="Model name…"
            value={filter.modelFilter ?? ""}
            onChange={(e) =>
              onChange({
                ...filter,
                modelFilter: e.target.value === "" ? null : e.target.value,
              })
            }
            className={DS.inputSm}
          />
          {filter.modelFilter && (
            <button
              onClick={() => onChange({ ...filter, modelFilter: null })}
              className="text-muted hover:text-white shrink-0"
              title="Clear model filter"
            >
              <X size={14} />
            </button>
          )}
        </label>

        {/* Group by track — keeps a song's takes, stems and videos together. */}
        <label className="flex items-center gap-1.5 cursor-pointer">
          <input
            type="checkbox"
            checked={filter.groupByTrack}
            onChange={(e) => onChange({ ...filter, groupByTrack: e.target.checked })}
            className="accent-purple-500"
          />
          <span className="text-xs text-muted">Group by track</span>
        </label>

        {/* Sort — field plus direction in words */}
        <label className="flex items-center gap-1.5">
          <span className="text-xs text-muted">Sort</span>
          <select
            value={filter.sortBy}
            onChange={(e) => {
              const sortBy = e.target.value as FilterState["sortBy"];
              // Reset direction to the field's natural order: keeping
              // "desc" across a field switch silently turned "Newest
              // first" into "Z to A" for Name (T-PLT-206).
              onChange({ ...filter, sortBy, sortOrder: sortBy === "name" ? "asc" : "desc" });
            }}
            className={DS.selectSm}
          >
            <option value="date">Date Added</option>
            <option value="name">Name</option>
            <option value="size">File Size</option>
          </select>
          <select
            value={filter.sortOrder}
            onChange={(e) =>
              onChange({ ...filter, sortOrder: e.target.value as FilterState["sortOrder"] })
            }
            className={DS.selectSm}
            aria-label="Sort direction"
          >
            {sortDirectionOptions(filter.sortBy).map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>
      </div>
    </div>
  );
}
