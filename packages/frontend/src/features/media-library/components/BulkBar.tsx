/**
 * BulkBar — appears when one or more items are selected.
 * Shows "N selected — Clear / Delete Selected" → POST /api/outputs/bulk-delete,
 * plus a bulk tag field: type a tag name and every selected item gets it
 * (POST /api/media-library/items/bulk/tags via the parent handler).
 */
import { useCallback, useState } from "react";
import { X, Trash2, Tag } from "lucide-react";

interface BulkBarProps {
  selectedCount: number;
  onClear: () => void;
  onDeleteSelected: () => void;
  isDeleting: boolean;
  onAddTag: (name: string) => void;
  isTagging: boolean;
}

export function BulkBar({
  selectedCount,
  onClear,
  onDeleteSelected,
  isDeleting,
  onAddTag,
  isTagging,
}: BulkBarProps) {
  const [tagName, setTagName] = useState("");

  const handleDelete = useCallback(() => {
    onDeleteSelected();
  }, [onDeleteSelected]);

  const handleAddTag = useCallback(() => {
    const trimmed = tagName.trim();
    if (!trimmed || isTagging) return;
    onAddTag(trimmed);
    setTagName("");
  }, [tagName, isTagging, onAddTag]);

  return (
    <div className="bg-yellow-900/30 border border-yellow-700 rounded-lg p-3 flex items-center gap-3 animate-in slide-in-from-bottom">
      <Trash2 size={16} className="text-yellow-400 shrink-0" />
      <span className="text-sm font-medium text-yellow-200">{selectedCount} selected</span>
      <div className="flex items-center gap-1">
        <input
          value={tagName}
          onChange={(e) => setTagName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleAddTag();
          }}
          placeholder="Tag name…"
          aria-label="Tag name for selected items"
          className="px-2 py-1 text-xs rounded bg-black/40 border border-yellow-700/60 text-yellow-100 placeholder:text-yellow-200/40 focus:outline-none focus:border-yellow-400 w-32"
        />
        <button
          onClick={handleAddTag}
          disabled={isTagging || !tagName.trim()}
          className="px-3 py-1 text-xs bg-yellow-600 hover:bg-yellow-500 rounded text-yellow-100 disabled:opacity-50 disabled:cursor-not-allowed inline-flex items-center gap-1"
        >
          <Tag size={12} /> {isTagging ? "Tagging…" : "Add Tag"}
        </button>
      </div>
      <button
        onClick={onClear}
        className="text-xs text-yellow-300 underline underline-offset-4 hover:text-white ml-auto"
      >
        Clear
      </button>
      <button
        onClick={handleDelete}
        disabled={isDeleting}
        className="px-3 py-1 text-xs bg-yellow-600 hover:bg-yellow-500 rounded text-yellow-100 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {isDeleting ? (
          <span className="flex items-center gap-1">
            <X size={12} className="animate-spin" />
            Deleting…
          </span>
        ) : (
          <>
            <Trash2 size={12} /> Delete Selected
          </>
        )}
      </button>
    </div>
  );
}
