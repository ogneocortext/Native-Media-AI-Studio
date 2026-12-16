/**
 * ImageLibrary -- dedicated view of image files in `output/`.
 *
 * Route: `/library/image`
 *
 * Pre-filtered to image files only. Reuses the full media library UI
 * (grid/list, filters, favorites, collections, tags, trash, duplicates)
 * but hides the file-type filter chips since the page is already
 * scoped to images.
 */
import { MediaLibraryView, type MediaLibraryViewProps } from "./MediaLibraryView";

const DEFAULT: MediaLibraryViewProps = { defaultFileType: "image" };

export function ImageLibrary() {
  return <MediaLibraryView {...DEFAULT} />;
}
