/**
 * MediaLibrary — browser UI for all `output/` file operations.
 *
 * Docs: `docs/guides/FILE_MANAGEMENT.md` covers play, cover art, rename,
 * delete, duplicates, and the selection/bulk bar.
 *
 * Accepts an optional `defaultFileType` ("all" | "audio" | "video" |
 * "image") so dedicated pages can reuse the full library UI pre-filtered
 * to a single media type. When routed via `/library/:fileType`, the route
 * param takes precedence over the prop.
 */
import { useParams } from "react-router-dom";
import { MediaLibraryView, type MediaLibraryViewProps } from "./MediaLibraryView";

export function MediaLibrary({
  defaultFileType = "all",
}: { defaultFileType?: MediaLibraryViewProps["defaultFileType"] }) {
  const { fileType } = useParams<{ fileType?: MediaLibraryViewProps["defaultFileType"] }>();
  return <MediaLibraryView defaultFileType={fileType ?? defaultFileType} />;
}
