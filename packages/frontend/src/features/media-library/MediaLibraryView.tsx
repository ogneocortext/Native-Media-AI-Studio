/**
 * MediaLibraryView — parameterized media library view.
 *
 * Accepts a `defaultFileType` ("all" | "audio" | "video") so dedicated
 * video/audio pages can reuse the full library UI (grid/list, filters,
 * favorites, collections, tags, trash, playback, duplicates) while being
 * pre-filtered to a single media type.
 *
 * When `defaultFileType` is not "all", the file type filter chips are hidden
 * (the page is already scoped) and the page title/icon reflect the type.
 */
import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import {
  Square,
  Music,
  Video,
  Upload,
  RefreshCw,
  Heart,
  Trash2,
  Tag,
  Copy,
  List,
  LayoutGrid,
  EyeOff,
  Image as ImageIcon,
  FolderOpen,
  SquareCheck,
  X,
} from "lucide-react";
import { useFileOperations } from "./hooks/useFileOperations";
import { useMediaFiles, type MediaFile, type MediaScope } from "./hooks/useMediaFiles";
import { useFileFilters } from "./hooks/useFileFilters";
import { useMediaLibrary } from "./hooks/useMediaLibrary";
import { FilterBar } from "./components/FilterBar";
import { FileGrid } from "./components/FileGrid";
import { groupFilesByTrack } from "./trackGrouping";
import { Pagination } from "./components/Pagination";
import { BulkBar } from "./components/BulkBar";
import { PlaybackModal } from "./components/PlaybackModal";
import { DuplicatesPanel } from "./components/DuplicatesPanel";
import { TrashPanel } from "./components/TrashPanel";
import { extractThumbnailAtTime, regenerateAudioCover } from "../../services/api/media";
import { getOutputUrl } from "../../utils/url";
import { listCollectionItems, setNsfwFlag } from "../../services/api";
import { uploadAudioFile } from "../../services/api/audio";
import type { MediaProbeResponse } from "../../services/api/media";
import { EmptySection } from "../../components/common";
import { ConfirmDialog } from "../../components/common/ConfirmDialog";
import { UpscalePanel } from "./UpscalePanel";
import { formatFileSize, formatDateTime } from "../../utils/format";
import { showToast } from "../../utils/toast";
import { audioEntryLabel } from "../../state/audioNaming";
import { DS } from "../../styles/designSystem";

// three.js/R3F is heavy — keep it out of the library chunk and only fetch
// it when a 3D file's detail dialog actually opens.
const ModelPreview = lazy(async () => {
  const m = await import("../generate3d/ModelPreview");
  return { default: m.ModelPreview };
});

const PAGE_SIZE = 50;

type View = "library" | "favorites" | "collections" | "trash";

type MediaFileType = "all" | "audio" | "video" | "image";

export interface MediaLibraryViewProps {
  /** Pre-filter to this file type. When not "all", type filter chips are hidden. */
  defaultFileType: MediaFileType;
  /**
   * Which server list to read. "nsfw" scopes the whole view to the dedicated
   * NSFW section (/nsfw); "all" is every general library surface.
   */
  scope?: MediaScope;
}

interface StoredUi {
  filter?: {
    query?: string;
    fileType?: string;
    tagFilter?: string | null;
    excludedTagIds?: string[];
    modelFilter?: string | null;
    sortBy?: "name" | "size" | "date";
    sortOrder?: "asc" | "desc";
    groupByTrack?: boolean;
  };
  pageSize?: number;
  viewMode?: "grid" | "list";
}

function loadStoredUi(key: string): StoredUi {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as StoredUi | null;
    if (!parsed) return {};
    if (parsed.pageSize !== undefined && ![25, 50, 100].includes(parsed.pageSize)) {
      delete parsed.pageSize;
    }
    return parsed;
  } catch {
    return {};
  }
}

export function MediaLibraryView({ defaultFileType, scope = "all" }: MediaLibraryViewProps) {
  const {
    handleBulkDelete,
    handleRename,
    handleProbe,
    isOperating,
    operationError,
    setOperationError,
  } = useFileOperations();
  const {
    favorites,
    collections,
    trash,
    itemCollections,
    itemTags,
    loading: orgLoading,
    error: orgError,
    refetch: refetchOrg,
    toggleFavorite,
    tags,
    deleteCollection,
    addItemToCollection,
    removeItemFromCollection,
    loadItemCollections,
    createTag,
    addTagToItem,
    bulkAddTagToItems,
    removeTagFromItem,
    loadItemTags,
    moveToTrash,
    restoreTrashItem,
    purgeTrashItem,
    emptyTrash,
  } = useMediaLibrary();

  // Filter, page size, and view mode persist across reloads (T-PLT-180):
  // the audit found every reload reset them, which read as the page
  // forgetting the owner's place. Stored per page scope so the library,
  // audio, video, and NSFW sections each keep their own state.
  const uiStorageKey = `media-library-ui:${scope}:${defaultFileType}`;
  const [initialUi] = useState(() => loadStoredUi(uiStorageKey));
  const [filter, setFilter] = useState<{
    query: string;
    fileType: string;
    tagFilter: string | null;
    excludedTagIds: string[];
    modelFilter: string | null;
    sortBy: "name" | "size" | "date";
    sortOrder: "asc" | "desc";
    groupByTrack: boolean;
  }>({
    query: initialUi.filter?.query ?? "",
    fileType: defaultFileType !== "all" ? defaultFileType : (initialUi.filter?.fileType ?? "all"),
    tagFilter: initialUi.filter?.tagFilter ?? null,
    excludedTagIds: initialUi.filter?.excludedTagIds ?? [],
    modelFilter: initialUi.filter?.modelFilter ?? null,
    sortBy: initialUi.filter?.sortBy ?? "date",
    sortOrder: initialUi.filter?.sortOrder ?? "desc",
    groupByTrack: initialUi.filter?.groupByTrack ?? false,
  });
  const { files: allFiles, loading: filesLoading, error, refetch: refetchFiles, removeFiles: removeLocalFiles } =
    useMediaFiles(scope, filter.modelFilter);
  const [currentPage, setCurrentPage] = useState(1);
  const [view, setView] = useState<View>("library");
  const [viewMode, setViewMode] = useState<"grid" | "list">(initialUi.viewMode ?? "grid");
  const [pageSize, setPageSize] = useState<number>(initialUi.pageSize ?? PAGE_SIZE);
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set());

  const collectionItemCounts = new Map<string, number>();
  itemCollections.forEach((colls) => {
    colls.forEach((c) => {
      collectionItemCounts.set(c.id, (collectionItemCounts.get(c.id) ?? 0) + 1);
    });
  });
  const [playingFile, setPlayingFile] = useState<{
    filename: string;
    file_type: string;
    cover_image: string | null;
    has_cover: boolean;
    relative_path: string;
  } | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<MediaFile | null>(null);
  const [lightboxFile, setLightboxFile] = useState<MediaFile | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [expandedCollection, setExpandedCollection] = useState<string | null>(null);
  const [collectionItems, setCollectionItems] = useState<string[]>([]);
  const [collectionHiddenCount, setCollectionHiddenCount] = useState(0);
  const [duplicatesOpen, setDuplicatesOpen] = useState(false);
  const [nsfwSaving, setNsfwSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [bulkDeleteConfirm, setBulkDeleteConfirm] = useState(false);
  const [deleteConfirmTarget, setDeleteConfirmTarget] = useState<MediaFile | null>(null);
  const [deleteCollectionTarget, setDeleteCollectionTarget] = useState<{
    id: string;
    name: string;
  } | null>(null);
  const [probeResult, setProbeResult] = useState<MediaProbeResponse | null>(null);
  const [probeError, setProbeError] = useState<string | null>(null);

  const filteredFiles = useFileFilters(allFiles, filter, itemTags);

  // Display names that collide elsewhere in the library. Files are never
  // deduped away in a file manager — each is a distinct file you may want to
  // rename or delete individually — so colliding names are disambiguated by
  // showing the parent folder on the card instead (e.g. "bass" in 13 remix
  // folders shows 13 rows, each labelled with its folder).
  const displayNameCounts = new Map<string, number>();
  for (const f of allFiles) {
    const d = audioEntryLabel(f.filename);
    displayNameCounts.set(d, (displayNameCounts.get(d) ?? 0) + 1);
  }
  const collisionNames = new Set(
    [...displayNameCounts.entries()].filter(([, c]) => c > 1).map(([n]) => n),
  );

  const filesForView =
    view === "favorites"
      ? filteredFiles.filter((f) => favorites.has(f.relative_path || f.filename))
      : filteredFiles;

  // Group by track (owner, 2026-12-16): a song's takes, stems and videos
  // sit together under one header instead of scattering by date. Grouping
  // orders the whole view before pagination slices it, so a group is only
  // ever split by a page boundary, never interleaved with other tracks.
  const trackGrouping = filter.groupByTrack ? groupFilesByTrack(filesForView) : null;
  const orderedForView = trackGrouping ? trackGrouping.ordered : filesForView;

  const totalPages = Math.ceil(orderedForView.length / pageSize) || 1;
  const startIndex = (currentPage - 1) * pageSize;
  const paginatedFiles = orderedForView.slice(startIndex, startIndex + pageSize);

  useEffect(() => {
    if (!lightboxFile) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setLightboxFile(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [lightboxFile]);

  const relativeKey = (f: MediaFile) => f.relative_path || f.filename;

  const toggleSelect = useCallback((file: MediaFile) => {
    const key = relativeKey(file);
    setSelectedPaths((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }, []);

  const clearSelection = useCallback(() => setSelectedPaths(new Set()), []);

  const toggleSelectAll = useCallback(() => {
    const allKeys = filesForView.map(relativeKey);
    const allSelected =
      allKeys.length > 0 && allKeys.every((k) => selectedPaths.has(k));
    if (allSelected) {
      clearSelection();
    } else {
      setSelectedPaths(new Set(allKeys));
    }
  }, [filesForView, selectedPaths, clearSelection, relativeKey]);

  const handleFileClick = (file: MediaFile) => {
    setSelectedFile(file);
    setRenameValue(file.filename);
    setOperationError(null);
    setDetailOpen(true);
    // The inspector reads tags/collections from these maps; without loading
    // them here the NSFW toggle and tag list read as empty for every file
    // that was never edited this session (T-PLT-179).
    void loadItemTags(file.relative_path).catch(() => undefined);
    void loadItemCollections(file.relative_path).catch(() => undefined);
  };

  const handleSaveRename = async () => {
    if (!selectedFile) return;
    const newName = renameValue.trim();
    if (!newName || newName === selectedFile.filename) return;
    if (await handleRenameFile(selectedFile, newName)) {
      setDetailOpen(false);
      setSelectedFile(null);
    }
  };

  const handleToggleCollection = async (collectionId: string) => {
    if (expandedCollection === collectionId) {
      setExpandedCollection(null);
      return;
    }
    setExpandedCollection(collectionId);
    try {
      const result = await listCollectionItems(collectionId);
      setCollectionItems(result.items);
      setCollectionHiddenCount(result.hidden_count);
    } catch {
      setCollectionItems([]);
      setCollectionHiddenCount(0);
    }
  };

  const handleRemoveCollectionItem = async (
    collectionId: string,
    collectionName: string,
    path: string,
  ) => {
    try {
      await removeItemFromCollection(collectionId, path);
      const result = await listCollectionItems(collectionId);
      setCollectionItems(result.items);
      setCollectionHiddenCount(result.hidden_count);
      void refetchOrg();
      showToast(
        `Removed ${path.split("/").pop() ?? path} from ${collectionName}`,
        "success",
      );
    } catch (err) {
      showToast(
        `Could not remove item: ${err instanceof Error ? err.message : String(err)}`,
        "error",
      );
    }
  };

  const handlePlay = (file: MediaFile) => {
    setPlayingFile({
      filename: file.filename,
      file_type: file.file_type,
      cover_image: file.cover_image,
      has_cover: file.has_cover,
      relative_path: file.relative_path,
    });
  };

  // DuplicatesPanel runs its own scan when opened; the button just opens it.
  const handleFindDuplicates = () => setDuplicatesOpen(true);

  const handleBulkDeleteSelected = () => {
    setBulkDeleteConfirm(true);
  };

  const handleBulkDeleteConfirmed = async () => {
    const paths = Array.from(selectedPaths);
    removeLocalFiles(paths);
    const result = await handleBulkDelete(paths);
    if (result.deleted > 0) {
      clearSelection();
      void refetchFiles();
      void refetchOrg();
      setCurrentPage(1);
      showToast(
        `Moved ${result.deleted} file${result.deleted === 1 ? "" : "s"} to trash`,
        "success",
      );
    }
    if (result.failed > 0) {
      showToast(
        `${result.failed} file${result.failed === 1 ? "" : "s"} could not be moved to trash`,
        "warning",
      );
    }
    setBulkDeleteConfirm(false);
  };

  const handleDeleteFile = (file: MediaFile) => {
    setDeleteConfirmTarget(file);
  };

  const handleDeleteConfirmed = async () => {
    const file = deleteConfirmTarget;
    if (!file) return;
    // Optimistic: the card leaves at click time instead of waiting on
    // the trash call plus the full listing refetch (measured live at a
    // second or more -- the reported delete lag). The refetch in
    // finally reconciles; a failed trash restores the card.
    removeLocalFiles([file.relative_path]);
    try {
      await moveToTrash(file.relative_path);
      showToast(`Moved ${file.filename} to trash`, "success");
    } catch (e) {
      setOperationError(e instanceof Error ? e.message : "Failed to move to trash");
    } finally {
      clearSelection();
      void refetchFiles();
      void refetchOrg();
      setDeleteConfirmTarget(null);
    }
  };

  const handleRestoreTrashItem = async (relativePath: string) => {
    const name = relativePath.split("/").pop() ?? relativePath;
    try {
      await restoreTrashItem(relativePath);
      showToast(`Restored ${name}`, "success");
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Restore failed", "error");
    }
  };

  const handlePurgeTrashItem = async (relativePath: string) => {
    const name = relativePath.split("/").pop() ?? relativePath;
    try {
      await purgeTrashItem(relativePath);
      showToast(`Permanently deleted ${name}`, "success");
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Purge failed", "error");
    }
  };

  const handleEmptyTrash = async () => {
    try {
      await emptyTrash();
      showToast("Trash emptied", "success");
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Empty trash failed", "error");
    }
  };

  const handleRenameFile = async (file: MediaFile, newName: string) => {
    const ok = await handleRename(file.filename, file.relative_path, newName);
    if (ok) {
      clearSelection();
      void refetchFiles();
      void refetchOrg();
      return true;
    }
    return false;
  };


  const handleToggleFavorite = useCallback(
    async (file: MediaFile) => {
      await toggleFavorite(file.relative_path);
      void refetchOrg();
    },
    [toggleFavorite, refetchOrg],
  );

  const [bulkTagging, setBulkTagging] = useState(false);

  const handleBulkAddTag = useCallback(
    async (name: string) => {
      const trimmed = name.trim();
      if (!trimmed || selectedPaths.size === 0) return;
      setBulkTagging(true);
      try {
        let tag = tags.find((t) => t.name === trimmed);
        tag ??= await createTag(trimmed);
        const result = await bulkAddTagToItems(tag.id, Array.from(selectedPaths));
        void refetchOrg();
        if (result.added_count > 0) {
          showToast(
            `Tagged ${result.added_count} item${result.added_count === 1 ? "" : "s"} as "${tag.name}"`,
            "success",
          );
        } else {
          showToast(`Every selected item already has the "${tag.name}" tag`, "warning");
        }
      } catch (e) {
        showToast(e instanceof Error ? e.message : "Bulk tagging failed", "error");
      } finally {
        setBulkTagging(false);
      }
    },
    [tags, createTag, bulkAddTagToItems, selectedPaths, refetchOrg],
  );

  const handleAddTagByName = useCallback(
    async (file: MediaFile, name: string) => {
      const trimmed = name.trim();
      if (!trimmed) return;
      let tag = tags.find((t) => t.name === trimmed);
      tag ??= await createTag(trimmed);
      await addTagToItem(file.relative_path, tag.id);
      await loadItemTags(file.relative_path);
    },
    [tags, createTag, addTagToItem, loadItemTags],
  );

  const handleRemoveTag = useCallback(
    async (file: MediaFile, tagId: string) => {
      await removeTagFromItem(file.relative_path, tagId);
      await loadItemTags(file.relative_path);
    },
    [removeTagFromItem, loadItemTags],
  );

  /**
   * Per-item NSFW flag. The flag is the `nsfw` tag, written by the server;
   * this only flips it. Refetching matters: with the gate off, flagging an
   * item makes it vanish from this very list (that is the point), and
   * unflagging one in /nsfw makes it leave that section.
   */
  const handleToggleNsfw = useCallback(
    async (file: MediaFile, value: boolean) => {
      setNsfwSaving(true);
      try {
        await setNsfwFlag(file.relative_path || file.filename, value);
        await refetchFiles();
        await refetchOrg();
      } catch (e) {
        setOperationError(e instanceof Error ? e.message : "Failed to update NSFW flag");
      } finally {
        setNsfwSaving(false);
      }
    },
    [refetchFiles, refetchOrg, setOperationError],
  );

  /** Whether an item currently carries the NSFW flag. */
  const isNsfw = useCallback(
    (file: MediaFile) =>
      (itemTags.get(file.relative_path || file.filename) ?? []).some(
        (tag) => tag.name.toLowerCase() === "nsfw",
      ),
    [itemTags],
  );

  const handleAddToCollection = useCallback(
    async (file: MediaFile, collectionId: string) => {
      await addItemToCollection(collectionId, file.relative_path);
      await loadItemCollections(file.relative_path);
    },
    [addItemToCollection, loadItemCollections],
  );

  const handleRemoveFromCollection = useCallback(
    async (file: MediaFile, collectionId: string) => {
      await removeItemFromCollection(collectionId, file.relative_path);
      await loadItemCollections(file.relative_path);
    },
    [removeItemFromCollection, loadItemCollections],
  );

  const handleGenerateThumbnail = useCallback(
    async (file: MediaFile) => {
      if (file.file_type === "video") {
        try {
          await extractThumbnailAtTime({
            path: file.relative_path || file.filename,
            time_sec: 1,
            width: 480,
          });
          showToast(`Thumbnail generated for ${file.filename}`, "success");
        } catch (e) {
          showToast(
            `Thumbnail failed for ${file.filename}: ${e instanceof Error ? e.message : "unknown error"}`,
            "error",
          );
        } finally {
          void refetchFiles();
        }
      } else if (file.file_type === "audio") {
        try {
          await regenerateAudioCover(file.relative_path || file.filename);
          showToast(`Cover regenerated for ${file.filename}`, "success");
        } catch (e) {
          showToast(
            `Cover regen failed for ${file.filename}: ${e instanceof Error ? e.message : "unknown error"}`,
            "error",
          );
        } finally {
          void refetchFiles();
        }
      }
    },
    [extractThumbnailAtTime, regenerateAudioCover, refetchFiles],
  );

  useEffect(() => {
    setCurrentPage(1);
  }, [
    filter.query,
    filter.fileType,
    filter.tagFilter,
    filter.modelFilter,
    filter.sortBy,
    filter.sortOrder,
    view,
    pageSize,
  ]);

  useEffect(() => {
    try {
      window.localStorage.setItem(uiStorageKey, JSON.stringify({ filter, pageSize, viewMode }));
    } catch {
      // Storage full or unavailable: persistence is a convenience, not a requirement.
    }
  }, [uiStorageKey, filter, pageSize, viewMode]);

  // A persisted tag filter can outlive the tag itself; clear it instead of
  // leaving an invisible filter that empties the grid.
  useEffect(() => {
    if (filter.tagFilter && tags.length > 0 && !tags.some((t) => t.id === filter.tagFilter)) {
      setFilter((f) => ({ ...f, tagFilter: null }));
    }
  }, [filter.tagFilter, tags]);

  // Clear the previous file's probe result when the detail modal switches files.
  useEffect(() => {
    setProbeResult(null);
    setProbeError(null);
  }, [selectedFile]);

  const loading = filesLoading || orgLoading;
  const combinedError = error ?? orgError;

  const isTypeScoped = defaultFileType !== "all";

  const isNsfwScope = scope === "nsfw";

  // ---------- Probe result helpers ----------

  /** Format seconds as m:ss. */
  const formatDuration = (seconds: number | string | undefined | null): string => {
    const s = typeof seconds === "string" ? parseFloat(seconds) : seconds ?? 0;
    if (!Number.isFinite(s) || s < 0) return "—";
    const total = Math.floor(s);
    const m = Math.floor(total / 60);
    const sec = total % 60;
    return `${m}:${sec.toString().padStart(2, "0")}`;
  };

  /** Format bitrate bps -> kbps string, or "—". */
  const formatBitrate = (bps: number | string | undefined | null): string => {
    const b = typeof bps === "string" ? parseFloat(bps) : bps ?? 0;
    if (!Number.isFinite(b) || b <= 0) return "—";
    return `${Math.round(b / 1000)} kbps`;
  };

  /** Channels count -> plain label with count. */
  const channelsLabel = (ch: number | string | undefined | null): string => {
    const c = typeof ch === "string" ? parseInt(ch, 10) : ch ?? 0;
    if (!Number.isFinite(c) || c <= 0) return "—";
    return c === 1 ? "Mono (1 ch)" : c === 2 ? "Stereo (2 ch)" : `${c} ch`;
  };

  const pageTitle = isNsfwScope
    ? "NSFW"
    : defaultFileType === "video"
      ? "Video Library"
      : defaultFileType === "audio"
        ? "Audio Library"
        : defaultFileType === "image"
          ? "Image Library"
          : "Media Library";
  const pageIcon = isNsfwScope ? (
    <EyeOff size={22} />
  ) : defaultFileType === "video" ? (
    <Video size={22} />
  ) : defaultFileType === "image" ? (
    <ImageIcon size={22} />
  ) : (
    <Music size={22} />
  );
  const pageSubtitle = isNsfwScope
    ? "Items you flagged NSFW. They stay out of the home feed and the library; this is the only place they appear."
    : defaultFileType === "video"
      ? "Browse and manage video files in output/."
      : defaultFileType === "audio"
        ? "Browse and manage audio files in output/."
        : defaultFileType === "image"
          ? "Browse and manage image files in output/."
          : "Browse and manage files in output/.";

  const activeFilterParts: string[] = [];
  if (filter.query) activeFilterParts.push(`search "${filter.query}"`);
  if (filter.modelFilter) activeFilterParts.push(`model "${filter.modelFilter}"`);
  if (filter.tagFilter) {
    const tagName = tags.find((t) => t.id === filter.tagFilter)?.name;
    activeFilterParts.push(tagName ? `tag "${tagName}"` : "a tag filter");
  }
  if (!isTypeScoped && filter.fileType !== "all") {
    activeFilterParts.push(`type "${filter.fileType}"`);
  }
  const emptyDescription =
    view === "favorites" && favorites.size === 0 && activeFilterParts.length === 0
      ? "No favorites yet. Star a file and it will show up here."
      : activeFilterParts.length > 0
        ? `No files match the active filter (${activeFilterParts.join(", ")}). Clear a filter to see more of the library.`
        : undefined;

  /** Upload one or more audio files into the library via /api/audio/upload. */
  const uploadAudioFiles = useCallback(
    async (files: FileList | null) => {
      if (!files || files.length === 0) return;
      setUploading(true);
      let ok = 0;
      let failed = 0;
      for (const f of Array.from(files)) {
        try {
          await uploadAudioFile(f);
          ok += 1;
        } catch {
          failed += 1;
        }
      }
      setUploading(false);
      if (ok > 0) {
        showToast(`${ok} file${ok === 1 ? "" : "s"} added to library`, "success");
        await refetchFiles();
        await refetchOrg();
      }
      if (failed > 0) {
        showToast(`${failed} upload${failed === 1 ? "" : "s"} failed`, "error");
      }
    },
    [refetchFiles, refetchOrg],
  );

  return (
    <main className={DS.pageFull}>
      <h1 className={DS.pageTitle}>
        {pageIcon}
        {pageTitle}
      </h1>
      <p className={DS.pageSubtitle}>{pageSubtitle}</p>

      {defaultFileType === "audio" && (
        <div className="mb-4">
          <label className={`flex items-center gap-2 px-4 py-2 viz-glass rounded-lg border border-white/10 cursor-pointer hover:bg-white/5 transition-colors ${uploading ? "opacity-70 cursor-not-allowed" : ""}`} tabIndex={0} role="button" aria-label="Upload audio files" aria-busy={uploading}>
            <Upload size={20} className="text-primary" />
            <span className="text-sm font-medium text-foreground">
              {uploading ? "Uploading…" : "Upload Audio"}
            </span>
            <input
              type="file"
              accept=".wav,.mp3,.flac,.ogg,.m4a"
              multiple
              className="hidden"
              onChange={(e) => {
                void uploadAudioFiles(e.target.files);
                e.target.value = "";
              }}
            />
          </label>
        </div>
      )}

      {combinedError && (
        <div className="mb-4 viz-interactive viz-glass-accent border border-[color-mix(in_oklch,var(--color-danger)_30%,_transparent)] p-4 flex items-center gap-3">
          <span className="text-[var(--color-error-text)]">Error loading files</span>
          <button
            onClick={() => {
              void refetchFiles();
              void refetchOrg();
            }}
            className="text-xs underline text-[var(--color-danger)] hover:text-[var(--color-danger)]/80 ml-auto"
          >
            Refresh
          </button>
        </div>
      )}

      <div className="mb-3 flex flex-wrap gap-1">
        <button
          onClick={() => setView("library")}
          className={`viz-interactive viz-glass inline-flex items-center px-3 py-1 text-xs rounded-md ${
            view === "library"
              ? "viz-interactive viz-glass-accent border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] text-[var(--color-text-inverse)] shadow-sm"
              : "text-[var(--color-muted)] hover:text-[var(--color-foreground)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] border-transparent"
          }`}
        >
          <FolderOpen size={14} className="mr-1" /> Library
        </button>
        <button
          onClick={() => setView("favorites")}
          className={`viz-interactive viz-glass inline-flex items-center px-3 py-1 text-xs rounded-md ${
            view === "favorites"
              ? "viz-interactive viz-glass-accent border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] text-[var(--color-text-inverse)] shadow-sm"
              : "text-[var(--color-muted)] hover:text-[var(--color-foreground)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] border-transparent"
          }`}
        >
          <Heart size={14} className="mr-1" /> Favorites
          {favorites.size > 0 && (
            <span className="ml-1 text-[10px] viz-badge--accent rounded-full px-1.5">
              {favorites.size}
            </span>
          )}
        </button>
        <button
          onClick={() => setView("collections")}
          className={`viz-interactive viz-glass inline-flex items-center px-3 py-1 text-xs rounded-md ${
            view === "collections"
              ? "viz-interactive viz-glass-accent border-[color-mix(in_oklch,var(--color-primary)_45%,_transparent)] text-[var(--color-text-inverse)] shadow-sm"
              : "text-[var(--color-muted)] hover:text-[var(--color-foreground)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] border-transparent"
          }`}
        >
          <Tag size={14} className="mr-1" /> Collections
          {collections.length > 0 && (
            <span className="ml-1 text-[10px] viz-badge--accent rounded-full px-1.5">
              {collections.length}
            </span>
          )}
        </button>
        <button
          onClick={() => setView("trash")}
          className={`viz-interactive viz-glass inline-flex items-center px-3 py-1 text-xs rounded-md ${
            view === "trash"
              ? "viz-interactive viz-glass-accent-2 border-[color-mix(in_oklch,var(--color-accent)_45%,_transparent)] text-[var(--color-text-inverse)] shadow-sm"
              : "text-[var(--color-muted)] hover:text-[var(--color-foreground)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] border-transparent"
          }`}
        >
          <Trash2 size={14} className="mr-1" /> Trash
          {trash.length > 0 && (
            <span className="ml-1 text-[10px] viz-badge--accent-2 rounded-full px-1.5">
              {trash.length}
            </span>
          )}
        </button>
      </div>

      {view === "library" || view === "favorites" ? (
        <div className="mb-4 flex flex-col sm:flex-row flex-wrap items-start sm:items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1">
            <button
              onClick={() => setViewMode("grid")}
              title="View files as a grid of thumbnails"
              className={`inline-flex items-center whitespace-nowrap px-2 py-1 text-xs rounded-md transition-colors ${
                viewMode === "grid"
                  ? "bg-primary/20 text-primary border border-primary/30 shadow-sm"
                  : "viz-glass text-[var(--color-muted)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] border border-transparent"
              }`}
            >
              <LayoutGrid size={14} className="mr-1" /> Grid view
            </button>
            <button
              onClick={() => setViewMode("list")}
              title="View files as a list with details"
              className={`inline-flex items-center whitespace-nowrap px-2 py-1 text-xs rounded-md transition-colors ${
                viewMode === "list"
                  ? "bg-primary/20 text-primary border border-primary/30 shadow-sm"
                  : "viz-glass text-[var(--color-muted)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] border border-transparent"
              }`}
            >
              <List size={14} className="mr-1" /> List view
            </button>
          </div>
          {filesForView.length > 0 && (
            <button
              onClick={toggleSelectAll}
              className={`inline-flex items-center whitespace-nowrap px-3 py-1 text-xs rounded-md transition-colors ${
                selectedPaths.size > 0
                  ? "bg-primary/20 text-primary border border-primary/30 shadow-sm"
                  : "viz-glass text-[var(--color-muted)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] border border-transparent"
              }`}
            >
              <SquareCheck size={14} className="mr-1" />
              {selectedPaths.size === filesForView.length
                ? "Select none"
                : `Select all ${filesForView.length} (all pages)`}
            </button>
          )}

          {selectedPaths.size > 0 ? (
            <BulkBar
              selectedCount={selectedPaths.size}
              onClear={clearSelection}
              onDeleteSelected={() => {
                void handleBulkDeleteSelected();
              }}
              isDeleting={isOperating}
              onAddTag={(name) => {
                void handleBulkAddTag(name);
              }}
              isTagging={bulkTagging}
            />
          ) : (
            <>
              <button
                onClick={handleFindDuplicates}
                className="inline-flex items-center gap-1 whitespace-nowrap px-3 py-1 text-xs viz-interactive viz-glass-accent"
              >
                <Copy size={14} /> Find Duplicates
              </button>
            </>
          )}

          <button
            onClick={() => {
              void refetchFiles();
              void refetchOrg();
            }}
            className="inline-flex items-center whitespace-nowrap px-3 py-1 text-sm text-[var(--color-muted)] hover:text-[var(--color-foreground)] border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] rounded"
            title="Refresh file list"
          >
            <RefreshCw size={16} className="mr-1" /> Refresh
          </button>
        </div>
      ) : null}

      {view === "library" || view === "favorites" ? (
        <>
          <FilterBar
            filter={filter}
            tags={tags}
            hideFileTypeFilter={isTypeScoped}
            onChange={(next) =>
              setFilter({
                ...next,
                fileType: isTypeScoped ? defaultFileType : next.fileType,
              })
            }
          />
          {loading ? (
            viewMode === "list" ? (
              <div className="space-y-2" aria-label="Loading files">
                {Array.from({ length: 8 }).map((_, i) => (
                  <div
                    key={i}
                    className="h-14 rounded-lg bg-[color-mix(in_oklch,var(--color-foreground)_6%,_transparent)] animate-pulse"
                  />
                ))}
              </div>
            ) : (
              <div
                className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-3"
                aria-label="Loading files"
              >
                {Array.from({ length: 8 }).map((_, i) => (
                  <div
                    key={i}
                    className="aspect-square rounded-lg bg-[color-mix(in_oklch,var(--color-foreground)_6%,_transparent)] animate-pulse"
                  />
                ))}
              </div>
            )
          ) : combinedError && allFiles.length === 0 ? (
            <div className="text-center py-12">
              <p className="text-[var(--color-muted)] mb-3">
                The library could not be loaded. Use Refresh to try again.
              </p>
              <button
                onClick={() => {
                  void refetchFiles();
                  void refetchOrg();
                }}
                className="px-3 py-1 text-sm text-[var(--color-foreground)] border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] rounded"
              >
                <RefreshCw size={16} className="mr-1" /> Refresh
              </button>
            </div>
          ) : isNsfwScope && filesForView.length === 0 ? (
            <EmptySection
              icon={<EyeOff />}
              title="Nothing flagged NSFW"
              description="Flag an item from its detail view in the library and it will show up here."
            />
          ) : (
            <>
              {totalPages > 1 && (
                <Pagination
                  currentPage={currentPage}
                  totalPages={totalPages}
                  onPageChange={setCurrentPage}
                  pageSize={pageSize}
                  totalCount={filesForView.length}
                  onPageSizeChange={setPageSize}
                />
              )}
              <FileGrid
                files={paginatedFiles}
                viewMode={viewMode}
                onFileClick={handleFileClick}
                onSelect={toggleSelect}
                onDelete={handleDeleteFile}
                onRename={(file) => {
                  // Rename lives in the detail modal now (no window.prompt).
                  handleFileClick(file);
                }}
                onSendToWizard={(file) => {
                  window.dispatchEvent(new CustomEvent("send-to-wizard", { detail: { file } }));
                }}
                selectedPaths={selectedPaths}
                favoritedPaths={favorites}
                itemCollections={itemCollections}
                itemTags={itemTags}
                onToggleFavorite={handleToggleFavorite}
                onGenerateThumbnail={(file) => {
                  void handleGenerateThumbnail(file);
                }}
                collisionNames={collisionNames}
                groupInfoByPath={trackGrouping?.byPath}
                emptyDescription={emptyDescription}
              />
              <Pagination
                currentPage={currentPage}
                totalPages={totalPages}
                onPageChange={setCurrentPage}
                pageSize={pageSize}
                totalCount={filesForView.length}
                onPageSizeChange={setPageSize}
              />
            </>
          )}
        </>
      ) : loading ? (
        <div className="text-center py-12 text-[var(--color-muted)]">Loading…</div>
      ) : view === "collections" ? (
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-[var(--color-foreground)]">Collections</h3>
          {collections.length === 0 ? (
            <div className="text-center py-12 text-[var(--color-muted)]">
              No collections yet. Create one to group media items.
            </div>
          ) : (
            <div className="divide-y divide-white/5">
              {collections.map((collection) => {
                const isOpen = expandedCollection === collection.id;
                return (
                  <div key={collection.id} className="viz-glass border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] rounded-lg">
                    <div
                      className="p-3 flex items-center justify-between group hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)] cursor-pointer"
                      onClick={() => void handleToggleCollection(collection.id)}
                    >
                      <div className="flex items-center gap-3">
                        <div className="w-8 h-8 rounded bg-[color-mix(in_oklch,var(--color-primary)_20%,_transparent)] flex items-center justify-center text-[var(--color-primary)]">
                          <Tag size={16} />
                        </div>
                        <div>
                          <div className="text-sm font-medium text-[var(--color-foreground)] truncate">
                            {collection.name}
                          </div>
                          <div className="text-xs text-[var(--color-muted)]">
                            {collectionItemCounts.get(collection.id) ?? 0} items
                            {isOpen ? " · click to collapse" : " · click to view"}
                          </div>
                        </div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          setDeleteCollectionTarget({
                            id: collection.id,
                            name: collection.name,
                          });
                        }}
                        className="text-xs text-[var(--color-danger)] hover:text-[color-mix(in_oklch,var(--color-danger)_80%,_transparent)]"
                        title="Delete collection"
                      >
                        Delete
                      </button>
                    </div>
                    {isOpen && (
                      <div className="px-3 pb-3 pt-1 border-t border-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)]">
                        {collectionItems.length === 0 && collectionHiddenCount === 0 ? (
                          <div className="text-xs text-[var(--color-muted)] py-2">No items in this collection.</div>
                        ) : (
                          <>
                            {collectionItems.length > 0 && (
                              <ul className="space-y-1 max-h-48 overflow-y-auto">
                                {collectionItems.map((path) => (
                                  <li
                                    key={path}
                                    className="flex items-center gap-2 text-xs text-[var(--color-muted)] font-mono"
                                  >
                                    <span className="truncate" title={path}>
                                      {path}
                                    </span>
                                    <button
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        void handleRemoveCollectionItem(collection.id, collection.name, path);
                                      }}
                                      className="shrink-0 text-[var(--color-muted)] hover:text-[var(--color-danger)]"
                                      title="Remove from collection"
                                    >
                                      ×
                                    </button>
                                  </li>
                                ))}
                              </ul>
                            )}
                            {collectionHiddenCount > 0 && (
                              <div className="text-xs text-[var(--color-muted)] py-2">
                                {collectionHiddenCount}{" "}
                                {collectionHiddenCount === 1 ? "item is" : "items are"}{" "}
                                flagged NSFW and hidden from this list.{" "}
                                {collectionHiddenCount === 1 ? "It lives" : "They live"}{" "}
                                in the NSFW section.
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : null}

      {view === "trash" && (
        <TrashPanel
          isOpen
          onClose={() => setView("library")}
          trash={trash}
          restoreTrashItem={handleRestoreTrashItem}
          purgeTrashItem={handlePurgeTrashItem}
          emptyTrash={handleEmptyTrash}
          // Restores/purges change the file listing too, not just org state.
          refetchOrg={() => {
            void refetchOrg();
            void refetchFiles();
          }}
        />
      )}

      {playingFile && (
        <PlaybackModal
          isOpen={!!playingFile}
          onClose={() => setPlayingFile(null)}
          file={playingFile}
        />
      )}

      {detailOpen && selectedFile && (
        <div
          className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4"
          onClick={() => {
            setDetailOpen(false);
            setSelectedFile(null);
          }}
          role="dialog"
          aria-modal="true"
        >
          <div
            className="bg-[var(--color-card)] border border-[color-mix(in_oklch,var(--color-foreground)_15%,_transparent)] rounded-xl max-w-5xl w-full max-h-[90vh] flex flex-col p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between mb-4 shrink-0">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-lg viz-interactive viz-glass-accent flex items-center justify-center shrink-0">
                  {selectedFile.file_type === "audio" ? (
                    <Music size={16} className="text-[var(--color-foreground)]" />
                  ) : selectedFile.file_type === "video" ? (
                    <Video size={16} className="text-[var(--color-foreground)]" />
                  ) : (
                    <Square size={16} className="text-[var(--color-foreground)]" />
                  )}
                </div>
                <h3 className="text-lg font-semibold text-[var(--color-foreground)] break-words min-w-0">
                  {selectedFile.filename}
                </h3>
              </div>
              <button
                onClick={() => {
                  setDetailOpen(false);
                  setSelectedFile(null);
                }}
                className="text-[var(--color-muted)] hover:text-[var(--color-foreground)] px-2 py-1"
                aria-label="Close"
                title="Close"
              >
                <X size={18} />
              </button>
            </div>

            <div className="grid gap-6 min-h-0 overflow-y-auto md:grid-cols-[minmax(0,1fr)_minmax(320px,420px)] md:overflow-visible">
              <div className="min-w-0">
            {selectedFile.file_type === "image" && (
              <button
                type="button"
                onClick={() => setLightboxFile(selectedFile)}
                className="block w-full mb-3 rounded-lg overflow-hidden border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] hover:border-[color-mix(in_oklch,var(--color-accent)_50%,transparent)] transition-colors cursor-zoom-in"
                title="View full size"
              >
                <img
                  src={getOutputUrl(selectedFile.relative_path)}
                  alt={selectedFile.filename}
                  className="w-full max-h-[70vh] object-contain bg-[var(--color-background)]"
                />
              </button>
            )}

            {selectedFile.file_type === "3d" && (
              <div className="mb-3">
                <Suspense
                  fallback={
                    <div className="aspect-square rounded-lg border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] viz-glass flex items-center justify-center text-sm text-[var(--color-muted)]">
                      Loading 3D viewer…
                    </div>
                  }
                >
                  <ModelPreview url={getOutputUrl(selectedFile.relative_path)} />
                </Suspense>
              </div>
            )}

            {selectedFile.file_type !== "image" && selectedFile.file_type !== "3d" && (
              <div className="rounded-lg border border-[color-mix(in_oklch,var(--color-foreground)_10%,_transparent)] bg-[var(--color-background)] aspect-[4/3] flex flex-col items-center justify-center gap-3 p-6 text-center">
                {selectedFile.file_type === "audio" ? (
                  <Music size={48} className="text-[var(--color-muted)]" />
                ) : selectedFile.file_type === "video" ? (
                  <Video size={48} className="text-[var(--color-muted)]" />
                ) : (
                  <Square size={48} className="text-[var(--color-muted)]" />
                )}
                <p className="text-sm text-[var(--color-foreground)] break-all">
                  {selectedFile.filename}
                </p>
                <p className="text-xs uppercase tracking-wider text-[var(--color-muted)]">
                  {selectedFile.file_type}
                </p>
              </div>
            )}
              </div>
              <div className="min-w-0 md:max-h-[calc(90vh-7.5rem)] md:overflow-y-auto md:pr-2">
            <div className="flex items-center gap-2 mb-3">
              <input
                type="text"
                value={renameValue}
                onChange={(e) => setRenameValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void handleSaveRename();
                }}
                className="flex-1 text-sm viz-glass border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] rounded px-2 py-1.5 text-[var(--color-foreground)] focus:outline-none focus:border-[var(--color-accent)]"
                aria-label="Rename file"
              />
              <button
                onClick={() => void handleSaveRename()}
                disabled={!renameValue.trim() || renameValue.trim() === selectedFile.filename}
                className="px-3 py-1.5 text-xs viz-interactive viz-glass-accent disabled:opacity-40"
              >
                Rename
              </button>
            </div>
            {operationError && (
              <p className="text-xs text-[var(--color-danger)] mb-3" role="alert">
                {operationError}
              </p>
            )}

            <div className="space-y-2 text-sm text-[var(--color-foreground)]">
              <p>File Type: {selectedFile.file_type}</p>
              {selectedFile.width && selectedFile.height ? (
                <p>
                  Dimensions: {selectedFile.width} × {selectedFile.height}
                </p>
              ) : null}
              <p>Size: {formatFileSize(selectedFile.size_bytes)}</p>
              <p className="break-all">
                Path:{" "}
                <span className="text-[color-mix(in_oklch,var(--color-foreground)_75%,_transparent)]">
                  {selectedFile.relative_path}
                </span>
              </p>
              <p>
                Modified:{" "}
                {formatDateTime(selectedFile.modified_at ?? selectedFile.modified_time ?? "")}
              </p>
              {selectedFile.has_cover && selectedFile.cover_image && (
                <p className="text-[var(--color-success)]">Cover art extracted</p>
              )}
              {selectedFile.analysis && <p className="text-[var(--color-success)]">Analysis: Available</p>}
              <p>
                Favorited:{" "}
                {favorites.has(selectedFile.relative_path || selectedFile.filename) ? "Yes" : "No"}
              </p>

              {/* Generation metadata from the file's sidecar (T-PLT-207):
                  the model that made a picture, its prompt and seed belong
                  in the inspector, not only in the card row and the Model
                  filter. Renders only the keys the sidecar actually has. */}
              {(() => {
                const meta = selectedFile.metadata;
                const rows: [string, string][] = [];
                const pick = (label: string, ...keys: string[]) => {
                  for (const k of keys) {
                    const v = meta[k];
                    if (typeof v === "string" && v) return rows.push([label, v]);
                    if (typeof v === "number") return rows.push([label, String(v)]);
                  }
                };
                pick("Model", "model");
                pick("Seed", "seed");
                pick("Steps", "steps");
                pick("CFG", "cfg", "cfg_scale");
                pick("Sampler", "sampler");
                pick("CLIP skip", "clip_skip");
                pick("Prompt", "prompt");
                pick("Negative", "negative_prompt");
                if (rows.length === 0) return null;
                return (
                  <div className="border-t border-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] pt-2 space-y-1">
                    {rows.map(([label, value]) => (
                      <p key={label} className="break-words">
                        {label}:{" "}
                        <span className="text-[color-mix(in_oklch,var(--color-foreground)_75%,_transparent)]">
                          {value}
                        </span>
                      </p>
                    ))}
                  </div>
                );
              })()}

              {/* Per-item NSFW flag. Manual by design: no scanning, no
                  classification, no bulk edit. The flag is the `nsfw` tag,
                  written server-side, and it only changes visibility. */}
              <div className="flex items-center justify-between border-t border-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] pt-2">
                <div>
                  <p className="text-sm text-[var(--color-foreground)]">NSFW</p>
                  <p className="text-[13px] leading-snug text-[color-mix(in_oklch,var(--color-foreground)_75%,_transparent)]">
                    Kept out of the home feed and library until you turn on "Show NSFW content"
                    in Settings.
                  </p>
                </div>
                <label className="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    className="sr-only peer"
                    aria-label="NSFW"
                    checked={isNsfw(selectedFile)}
                    disabled={nsfwSaving}
                    onChange={(e) => void handleToggleNsfw(selectedFile, e.target.checked)}
                  />
                  <div className="w-11 h-6 bg-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-primary"></div>
                </label>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium text-[var(--color-muted)] uppercase tracking-wider">
                    Tags
                  </span>
                  {itemTags.get(selectedFile.relative_path || selectedFile.filename)?.length ===
                    0 && <span className="text-xs text-[var(--color-muted)]">none</span>}
                </div>
                <div className="flex flex-wrap gap-1">
                  {itemTags.get(selectedFile.relative_path || selectedFile.filename)?.map((tag) => (
                    <span
                      key={tag.id}
                      className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] text-xs text-[var(--color-muted)] border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)]"
                    >
                      <span className="font-medium">{tag.name}</span>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          void handleRemoveTag(selectedFile, tag.id);
                        }}
                        className="text-[var(--color-muted)] hover:text-[var(--color-foreground)] ml-1"
                        title="Remove tag"
                      >
                        ×
                      </button>
                    </span>
                  ))}
                  <div className="inline-flex items-center gap-2">
                    <input
                      id="new-tag-input"
                      type="text"
                      placeholder="Add tag…"
                      className="w-32 text-xs viz-glass border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] rounded px-2 py-1 text-[var(--color-foreground)] placeholder-[var(--color-muted)] focus:outline-none focus:border-[var(--color-accent)]"
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          const name = (e.target as HTMLInputElement).value.trim();
                          if (!name) return;
                          (e.target as HTMLInputElement).value = "";
                          void handleAddTagByName(selectedFile, name);
                        }
                      }}
                    />
                    <button
                      onClick={() => {
                        const input = document.getElementById(
                          "new-tag-input",
                        ) as HTMLInputElement | null;
                        const name = input?.value.trim();
                        if (!input || !name) return;
                        input.value = "";
                        void handleAddTagByName(selectedFile, name);
                      }}
                      className="px-2 py-1 text-xs rounded border border-[color-mix(in_oklch,var(--color-primary)_50%,_transparent)] text-[var(--color-primary)] hover:bg-[color-mix(in_oklch,var(--color-primary)_15%,_transparent)]"
                    >
                      Add
                    </button>
                  </div>
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium text-[var(--color-muted)] uppercase tracking-wider">
                    Collections
                  </span>
                  {itemCollections.get(selectedFile.relative_path || selectedFile.filename)
                    ?.length === 0 && <span className="text-xs text-[var(--color-muted)]">none</span>}
                </div>
                <div className="flex flex-wrap gap-1">
                  {itemCollections
                    .get(selectedFile.relative_path || selectedFile.filename)
                    ?.map((c) => (
                      <span
                        key={c.id}
                        className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-[color-mix(in_oklch,var(--color-primary)_30%,_transparent)] text-xs text-[var(--color-primary)] border border-[color-mix(in_oklch,var(--color-primary)_50%,_transparent)]"
                      >
                        <span className="font-medium">{c.name}</span>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            void handleRemoveFromCollection(selectedFile, c.id);
                          }}
                          className="text-[var(--color-primary)] hover:text-[color-mix(in_oklch,var(--color-primary)_80%,_transparent)] ml-1"
                          title="Remove from collection"
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  {collections.length > 0 && (
                    <select
                      id="add-to-collection"
                      className="w-32 text-xs viz-glass border border-[color-mix(in_oklch,var(--color-foreground)_20%,_transparent)] rounded px-2 py-1 text-[var(--color-foreground)] placeholder-[var(--color-muted)] focus:outline-none focus:border-[var(--color-accent)]"
                      onChange={(e) => {
                        const collectionId = e.target.value;
                        if (!collectionId) return;
                        e.target.value = "";
                        void handleAddToCollection(selectedFile, collectionId);
                      }}
                    >
                      <option value="">Add to collection</option>
                      {collections
                        .filter(
                          (c) =>
                            !itemCollections
                              .get(selectedFile.relative_path || selectedFile.filename)
                              ?.some((ic) => ic.id === c.id),
                        )
                        .map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name}
                          </option>
                        ))}
                    </select>
                  )}
                </div>
              </div>

              {/* Technical section — probe results from ffprobe */}
              <div className="mt-4 border-t border-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)] pt-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-medium text-[var(--color-muted)] uppercase tracking-wider">
                    Technical
                  </span>
                </div>
                {probeError && (
                  <p className="text-xs text-[var(--color-danger)]">{probeError}</p>
                )}
                {probeResult?.probe && (
                  <div className="space-y-1 text-xs text-[var(--color-muted)]">
                    {/* Cast probe to a shape we can safely traverse */}
                    {(() => {
                      const probe = probeResult.probe;
                      const format = probe.format as Record<string, unknown> | undefined;
                      const streams = probe.streams as unknown[];
                      const formatName =
                        (typeof format?.format_name === "string"
                          ? format.format_name
                          : undefined) ?? "—";
                      const duration = formatDuration(
                        typeof format?.duration === "string" || typeof format?.duration === "number"
                          ? format.duration
                          : undefined,
                      );

                      return (
                        <>
                          <p>
                            Container:{""}
                            <span className="text-[var(--color-foreground)]">{formatName}</span>
                          </p>
                          <p>
                            Duration:{""}
                            <span className="text-[var(--color-foreground)]">{duration}</span>
                          </p>
                              {streams.length > 0 && (
                                <>
                                  {streams.map((stream, i) => {
                                    const s = stream as Record<string, unknown>;
                                    const codecType = s.codec_type;
                                    if (codecType === "audio") {
                                      return (
                                        <p key={`stream-${i}`}>
                                          Audio:{""}
                                          <span className="text-[var(--color-foreground)]">
                                            {typeof s.codec_name === "string"
                                              ? s.codec_name
                                              : "—"}
                                          </span>
                                          {typeof s.bit_rate === "string" || typeof s.bit_rate === "number" ? (
                                            <>
                                              {" · "}
                                              <span className="text-[var(--color-foreground)]">
                                                {formatBitrate(s.bit_rate)}
                                              </span>
                                            </>
                                          ) : null}
                                          {typeof s.sample_rate === "string" || typeof s.sample_rate === "number" ? (
                                            <>
                                              {" · "}
                                              <span className="text-[var(--color-foreground)]">
                                                {s.sample_rate} Hz
                                              </span>
                                            </>
                                          ) : null}
                                          {typeof s.channels === "string" || typeof s.channels === "number" ? (
                                            <>
                                              {" · "}
                                              <span className="text-[var(--color-foreground)]">
                                                {channelsLabel(s.channels)}
                                              </span>
                                            </>
                                          ) : null}
                                        </p>
                                      );
                                    }
                                    if (codecType === "video") {
                                      return (
                                        <p key={`stream-${i}`}>
                                          Video:{""}
                                          <span className="text-[var(--color-foreground)]">
                                            {typeof s.codec_name === "string"
                                              ? s.codec_name
                                              : "—"}
                                          </span>
                                          {typeof s.width === "number" && typeof s.height === "number" ? (
                                            <>
                                              {" · "}
                                              <span className="text-[var(--color-foreground)]">
                                                {s.width} × {s.height}
                                              </span>
                                            </>
                                          ) : null}
                                          {typeof s.r_frame_rate === "string" ? (
                                            <>
                                              {" · "}
                                              <span className="text-[var(--color-foreground)]">
                                                {s.r_frame_rate} fps
                                              </span>
                                            </>
                                          ) : null}
                                        </p>
                                      );
                                    }
                                    return null;
                                  })}
                                </>
                              )}
                            </>
                          );
                        })()}
                  </div>
                )}
                {!probeResult?.probe && !probeError && (
                  <div className="space-y-1 text-xs text-[color-mix(in_oklch,var(--color-foreground)_80%,_transparent)]">
                    {selectedFile.width && selectedFile.height ? (
                      <p>
                        Dimensions: {selectedFile.width} × {selectedFile.height}
                      </p>
                    ) : null}
                    <p>Size: {formatFileSize(selectedFile.size_bytes)}</p>
                    <p>Probe Analysis adds container and codec details.</p>
                  </div>
                )}
              </div>

              {/* Upscale — the panel was built for this view but never
                  mounted (T-PLT-174). Images only; keyed by file so its
                  state resets per item, and a completed upscale refreshes
                  the grid so the new file appears. */}
              {selectedFile.file_type === "image" && (
                <UpscalePanel
                  key={selectedFile.relative_path || selectedFile.filename}
                  imagePath={selectedFile.relative_path || selectedFile.filename}
                  onComplete={() => void refetchFiles()}
                />
              )}

              <div className="mt-4 flex flex-wrap gap-2">
                {(selectedFile.file_type === "audio" ||
                  selectedFile.file_type === "video") && (
                  <button
                    onClick={() => {
                      handlePlay(selectedFile);
                      setDetailOpen(false);
                      setSelectedFile(null);
                    }}
                    className="px-3 py-1 text-sm bg-primary/20 text-primary rounded hover:bg-primary/30"
                  >
                    Play
                  </button>
                )}
                <button
                  onClick={() => {
                    void (async () => {
                      const res = await handleProbe(
                        selectedFile.relative_path || selectedFile.filename,
                      );
                      setProbeResult(res ?? null);
                      setProbeError(
                        res?.error ?? (res === null ? "Probe failed" : null),
                      );
                    })();
                  }}
                  className="px-3 py-1 text-sm viz-interactive viz-glass-accent rounded hover:bg-[color-mix(in_oklch,var(--color-primary)_20%,_transparent)]"
                >
                  Probe Analysis
                </button>
                <button
                  onClick={() => void handleToggleFavorite(selectedFile)}
                  className="px-3 py-1 text-sm viz-interactive viz-glass-accent rounded"
                >
                  {favorites.has(selectedFile.relative_path || selectedFile.filename)
                    ? "Unfavorite"
                    : "Favorite"}
                </button>
                <button
                  onClick={() => {
                    setDetailOpen(false);
                    setSelectedFile(null);
                    setDeleteConfirmTarget(selectedFile);
                  }}
                  className="px-3 py-1 text-sm rounded bg-[color-mix(in_oklch,var(--color-danger)_15%,_transparent)] text-[var(--color-danger)] hover:bg-[color-mix(in_oklch,var(--color-danger)_25%,_transparent)]"
                >
                  Move to trash
                </button>
              </div>
            </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {duplicatesOpen && (
        <DuplicatesPanel
          isOpen={duplicatesOpen}
          onClose={() => setDuplicatesOpen(false)}
          onRefetch={() => {
            void refetchFiles();
          }}
        />
      )}

      {bulkDeleteConfirm && (
        <ConfirmDialog
          title="Delete selected items"
          description={`Delete ${selectedPaths.size} selected item(s)? They will be moved to trash.`}
          onConfirm={() => void handleBulkDeleteConfirmed()}
          onCancel={() => setBulkDeleteConfirm(false)}
          confirmLabel="Delete"
          cancelLabel="Cancel"
          confirmVariant="destructive"
        />
      )}

      {deleteConfirmTarget && (
        <ConfirmDialog
          title={`Delete "${deleteConfirmTarget.filename}"?`}
          description="The file will be moved to trash and can be restored from there."
          onConfirm={() => {
            void handleDeleteConfirmed();
          }}
          onCancel={() => setDeleteConfirmTarget(null)}
          confirmLabel="Delete"
          cancelLabel="Cancel"
          confirmVariant="destructive"
        />
      )}

      {lightboxFile && (
        <div
          className="fixed inset-0 bg-black/80 z-[60] flex items-center justify-center p-6"
          onClick={() => setLightboxFile(null)}
          role="dialog"
          aria-modal="true"
          aria-label={`Full size: ${lightboxFile.filename}`}
        >
          <button
            type="button"
            onClick={() => setLightboxFile(null)}
            className="absolute top-4 right-4 text-[var(--color-foreground)]/70 hover:text-[var(--color-foreground)] leading-none px-2"
            aria-label="Close"
          >
            <X size={24} />
          </button>
          <img
            src={getOutputUrl(lightboxFile.relative_path)}
            alt={lightboxFile.filename}
            className="max-w-full max-h-full object-contain"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}

      {deleteCollectionTarget && (
        <ConfirmDialog
          title="Delete collection"
          description={`Delete collection "${deleteCollectionTarget.name}"? Items stay in the library.`}
          onConfirm={() => {
            void deleteCollection(deleteCollectionTarget.id);
            void refetchOrg();
            setDeleteCollectionTarget(null);
          }}
          onCancel={() => setDeleteCollectionTarget(null)}
          confirmLabel="Delete"
          cancelLabel="Cancel"
          confirmVariant="destructive"
        />
      )}
    </main>
  );
}
