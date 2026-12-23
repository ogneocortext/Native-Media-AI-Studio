/**
 * MediaLibrary — browser UI for all `output/` file operations.
 *
 * Docs: `docs/guides/FILE_MANAGEMENT.md` covers play, cover art, rename,
 * delete, duplicates, and the selection/bulk bar.
 *
 * Accepts an optional `defaultFileType` ("all" | "audio" | "video" |
 * "image") so dedicated pages can reuse the full library UI pre-filtered
 * to a single media type. When routed via `/library/:fileType`, the route
 * param takes precedence over the prop. An unrecognized param renders the
 * NotFound page instead of an empty library, matching how unknown
 * `/library/*` paths behaved before the wrapper consolidation.
 */
import { useParams } from "react-router-dom";
import { MediaLibraryView, type MediaLibraryViewProps } from "./MediaLibraryView";
import { NotFound } from "../not-found/NotFound";

const VALID_FILE_TYPES: readonly MediaLibraryViewProps["defaultFileType"][] = [
  "all",
  "audio",
  "video",
  "image",
];

export function MediaLibrary({
  defaultFileType = "all",
}: { defaultFileType?: MediaLibraryViewProps["defaultFileType"] }) {
  const { fileType } = useParams<{ fileType?: MediaLibraryViewProps["defaultFileType"] }>();
  if (fileType !== undefined && !VALID_FILE_TYPES.includes(fileType)) {
    return <NotFound />;
  }
  return <MediaLibraryView defaultFileType={fileType ?? defaultFileType} />;
}
