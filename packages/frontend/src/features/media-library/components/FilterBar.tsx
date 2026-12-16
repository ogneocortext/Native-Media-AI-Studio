import type { ChangeEvent } from "react";
import { useState } from "react";
import { Search, X } from "lucide-react";
import { DS } from "../../../styles/designSystem";
import type { Tag } from "../../../services/api";

export interface FilterState {
  query: string;
  fileType: string;
  tagFilter: string | null;
  modelFilter: string | null;
  sortBy: "name" | "size" | "date";
  sortOrder: "asc" | "desc";
}

const FILE_TYPE_OPTIONS: { value: string; label: string; icon?: string }[] = [
  { value: "all", label: "All Files" },
  { value: "audio", label: "Audio", icon: "🎵" },
  { value: "video", label: "Video", icon: "🎬" },
  { value: "image", label: "Image", icon: "🖼️" },
  { value: "other", label: "Other", icon: "📁" },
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

  const [collapsedFileTypes, setCollapsedFileTypes] = useState(true);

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

        {/* File type */}
        {!hideFileTypeFilter && (
          <div className="flex flex-wrap items-center gap-1">
            {collapsedFileTypes ? (
              <>
                <button
                  onClick={() => setCollapsedFileTypes(false)}
                  className="px-2 py-1 rounded-md text-xs font-medium bg-black/40 text-muted border border-transparent hover:bg-black/50 hover:text-white"
                  title="Show file type filters"
                >
                  More
                </button>
                {filter.fileType !== "all" && (
                  <span className="px-2 py-1 rounded-md text-xs font-medium bg-primary text-white border border-primary/50 shadow-sm">
                    📁 {FILE_TYPE_OPTIONS.find((o) => o.value === filter.fileType)?.label ?? filter.fileType}
                  </span>
                )}
              </>
            ) : (
              <>
                {FILE_TYPE_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    onClick={() => onChange({ ...filter, fileType: opt.value, tagFilter: null })}
                    className={`px-2.5 py-1 rounded-md text-sm font-medium ${
                      filter.fileType === opt.value
                        ? "bg-primary text-white border border-primary/50 shadow-sm"
                        : "bg-black/40 text-muted border border-transparent hover:bg-black/50 hover:text-white"
                    }`}
                    title={opt.label}
                  >
                    {opt.icon} {opt.label}
                  </button>
                ))}
                <button
                  onClick={() => setCollapsedFileTypes(true)}
                  className="px-2 py-1 rounded-md text-xs font-medium bg-black/40 text-muted border border-transparent hover:bg-black/50 hover:text-white"
                  title="Collapse file type filters"
                >
                  Less
                </button>
              </>
            )}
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

        {/* Model — filters by the generation model stored in sidecar metadata. */}
        <label className="flex items-center gap-1.5">
          <span className="text-xs text-muted">Model</span>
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

        {/* Sort — field plus direction in words */}
        <label className="flex items-center gap-1.5">
          <span className="text-xs text-muted">Sort</span>
          <select
            value={filter.sortBy}
            onChange={(e) =>
              onChange({ ...filter, sortBy: e.target.value as FilterState["sortBy"] })
            }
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
