import { useRef, useState } from "react";
import { Upload } from "lucide-react";
import { FileCard } from "./FileCard";
import { EmptySection } from "../../../components/common";
import { uploadAudioFile } from "../../../services/api";
import { showToast } from "../../../utils/toast";
import type { MediaFile } from "../hooks/useMediaFiles";
import type { TrackGroupInfo } from "../trackGrouping";
import type { Collection, Tag } from "../../../services/api";

interface FileGridProps {
  files: MediaFile[];
  viewMode: "grid" | "list";
  onFileClick: (file: MediaFile) => void;
  onSelect?: (file: MediaFile) => void;
  onDelete?: (file: MediaFile) => void | Promise<void>;
  onRename?: (file: MediaFile) => void | Promise<void>;
  onSendToWizard?: (file: MediaFile) => void;
  onGenerateThumbnail?: (file: MediaFile) => void;
  selectedPaths: Set<string>;
  favoritedPaths?: Set<string>;
  itemCollections?: Map<string, Collection[]>;
  itemTags?: Map<string, Tag[]>;
  onToggleFavorite?: (file: MediaFile) => void | Promise<void>;
  /** Display names that collide elsewhere in the library, for folder disambiguation. */
  collisionNames?: Set<string>;
  /** Empty-state copy that names the active filter, supplied by the view. */
  emptyDescription?: string;
  /** Track group per file (only multi-file groups); a header renders
   * whenever the group changes between consecutive files. */
  groupInfoByPath?: Map<string, TrackGroupInfo>;
}

export function FileGrid({
  files,
  viewMode,
  onFileClick,
  onSelect,
  onDelete,
  onRename,
  onSendToWizard,
  onGenerateThumbnail,
  selectedPaths,
  favoritedPaths = new Set(),
  itemCollections = new Map(),
  itemTags = new Map(),
  collisionNames = new Set(),
  emptyDescription,
  groupInfoByPath,
  onToggleFavorite,
}: FileGridProps) {
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const [uploading, setUploading] = useState(false);

  // /api/audio/upload stores into output/audio (video uploads are converted
  // to .m4a), so the new files appear in this grid on the next
  // outputs_changed SSE refetch — no manual reload needed.
  const handleUploadFiles = async (list: FileList | null) => {
    if (!list || list.length === 0 || uploading) return;
    setUploading(true);
    let ok = 0;
    let failed = 0;
    for (const f of Array.from(list)) {
      try {
        await uploadAudioFile(f);
        ok += 1;
      } catch {
        failed += 1;
      }
    }
    setUploading(false);
    if (ok > 0) {
      showToast(`${ok} file${ok === 1 ? "" : "s"} added to the library`, "success");
    }
    if (failed > 0) {
      showToast(`${failed} upload${failed === 1 ? "" : "s"} failed`, "error");
    }
  };

  if (files.length === 0) {
    return (
      <div className="relative">
        <input
          ref={uploadInputRef}
          type="file"
          accept="audio/*,video/*"
          multiple
          className="hidden"
          aria-label="Upload media files"
          onChange={(e) => {
            void handleUploadFiles(e.target.files);
            e.target.value = "";
          }}
        />
        <EmptySection
          icon={<Upload />}
          title="No files found"
          description={
            emptyDescription ??
            "No files match the current view. Upload audio or video files to add media to the library."
          }
          action={{
            label: uploading ? "Uploading…" : "Upload files",
            icon: <Upload />,
            onClick: () => uploadInputRef.current?.click(),
          }}
        />
      </div>
    );
  }

  const renderCard = (file: MediaFile) => {
    const key = file.relative_path || file.filename;
    return (
      <FileCard
        key={key}
        file={file}
        viewMode={viewMode}
        selected={selectedPaths.has(key)}
        isFavorited={favoritedPaths.has(key)}
        tags={itemTags.get(key) ?? []}
        collections={itemCollections.get(key) ?? []}
        onSelect={onSelect ? (f) => onSelect(f) : undefined}
        onClick={onFileClick}
        onDelete={onDelete}
        onRename={onRename}
        onSendToWizard={onSendToWizard}
        onToggleFavorite={onToggleFavorite}
        onGenerateThumbnail={onGenerateThumbnail}
        collisionNames={collisionNames}
        className={undefined}
      />
    );
  };

  // With grouping on, interleave a track header whenever the group
  // changes between consecutive files (the view orders files so each
  // group's members are contiguous).
  const renderWithGroups = (inGrid: boolean) => {
    const nodes: React.ReactNode[] = [];
    let lastKey: string | null = null;
    files.forEach((file, index) => {
      const info = groupInfoByPath?.get(file.relative_path || file.filename);
      const key = info?.key ?? null;
      if (info && key !== lastKey) {
        nodes.push(
          <div
            key={`track-header-${key}-${index}`}
            className={`flex items-baseline gap-2 pt-4 pb-1 ${inGrid ? "col-span-full" : ""}`}
          >
            <span className="text-sm font-semibold text-white">{info.label}</span>
            <span className="text-xs text-muted">
              {info.count} file{info.count === 1 ? "" : "s"}
            </span>
          </div>,
        );
      }
      lastKey = key;
      nodes.push(renderCard(file));
    });
    return nodes;
  };

  if (viewMode === "list") {
    return (
      <div>
        {/* Column header matching the FileCard list-row grid (T-PLT-178):
            thumbnail + name, type, dimensions, size, date, actions. */}
        <div className="hidden lg:grid grid-cols-[56px_minmax(0,1fr)_110px_110px_90px_170px_auto] gap-x-4 px-2 py-1 text-[11px] uppercase tracking-wide text-muted">
          <span />
          <span>Name</span>
          <span>Type</span>
          <span>Dimensions</span>
          <span>Size</span>
          <span>Date</span>
          <span>Actions</span>
        </div>
        <div className="divide-y divide-white/5">
          {groupInfoByPath ? renderWithGroups(false) : files.map(renderCard)}
        </div>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-3">
      {groupInfoByPath ? renderWithGroups(true) : files.map(renderCard)}
    </div>
  );
}
