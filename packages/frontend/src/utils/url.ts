/**
 * URL helpers.
 *
 * ``getOutputUrl`` is the only helper defined here because it is specific to
 * output/media routing. All other URL getters live in ``services/portConfig.ts``
 * and are re-exported below so callers can import from a single module.
 */
/**
 * Build a browser URL for a stored output file.
 *
 * Always same-origin and relative. The previous implementation built an
 * absolute URL from the cached ``backend_url`` (``http://127.0.0.1:8004``),
 * which silently breaks media playback whenever the app is opened through
 * any other hostname (tailnet, LAN): the page origin is that hostname while
 * the media URL points at loopback, and the browser refuses the
 * page-to-loopback media load even though the file serves fine directly.
 * Relative URLs ride the Vite proxy in dev/preview (``/output`` and
 * ``/api`` are both proxied to the backend) and the static host in
 * production, so they work from every origin the app itself works from.
 */
/** Percent-encode each path segment, keeping the slashes as separators.
 *  Filenames in the library carry spaces, parentheses and unicode
 *  apostrophes; a raw ``#`` or ``?`` in a name would truncate the URL at
 *  the fragment/query instead of reaching the server (T-PLT-177). */
function encodePathSegments(path: string): string {
  // Backslashes are separators too (Windows-shaped relative paths reach
  // here from the upscale picker); encoding them would name a file with
  // literal backslashes in it.
  return path.replace(/\\/g, "/").split("/").map(encodeURIComponent).join("/");
}

export function getThumbnailUrl(relativePath: string, width = 480): string {
  if (!relativePath) return "";
  return `/api/media-library/thumbnail/${encodePathSegments(relativePath)}?width=${width}`;
}

export function getOutputUrl(relativePath: string): string {
  if (!relativePath) return "";

  if (relativePath.startsWith("http://") || relativePath.startsWith("https://")) {
    return relativePath;
  }

  // ComfyUI files are served from a separate endpoint
  if (relativePath.startsWith("comfyui/")) {
    const filePart = relativePath.substring(8);
    return `/api/outputs/comfyui/${encodePathSegments(filePart)}`;
  }

  return `/output/${encodePathSegments(relativePath)}`;
}

// Re-export the canonical URL getters from portConfig so callers can use
// `import { getBackendUrl } from "../../utils/url"` OR from portConfig.
export {
  getBackendUrl,
  getApiBaseUrl,
  getEventsUrl,
  getVideoEditorUrl,
  getComfyuiUrl,
  getComfyuiWsUrl,
  getDashboardUrl,
  getCachedConfig,
  fetchPortConfig,
  getPortConfigFromEnv,
} from "../services/portConfig";
