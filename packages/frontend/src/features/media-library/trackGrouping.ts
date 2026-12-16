import type { MediaFile } from "./hooks/useMediaFiles";

/**
 * Track grouping for the Media Library.
 *
 * One song multiplies fast: Suno takes and stems, a master, then a lyrics
 * video, an interface video, a clamp-fix re-render — all with similar names,
 * scattered across the library by date. Grouping derives a track key from
 * each filename so everything belonging to one track sits under one header.
 *
 * Audio files define the canonical keys (a track exists because a song
 * exists). Any other file joins an audio track when its own token sequence
 * contains the track's tokens contiguously — "what-real-ones-do" inside
 * "what-real-ones-do-godot-interface-clampfix". Files that match no audio
 * track keep their own cleaned name as the key.
 */

export interface TrackGroupInfo {
  key: string;
  label: string;
  count: number;
}

export interface TrackGrouping {
  /** Files reordered so each track's files are contiguous. */
  ordered: MediaFile[];
  /** Group info per file (keyed by relative_path), only for groups of 2+. */
  byPath: Map<string, TrackGroupInfo>;
}

/** Tokens that describe how a file was made, not which track it belongs to. */
const DROP_TOKENS = new Set([
  "suno", "lyria", "comfyui", "nativemediaai", "output", "outputs",
  "reverb", "dereverb", "dereverbed", "hq", "foxjoy", "uvr", "mdx",
  "demucs", "stem", "stems", "vocal", "vocals", "instrumental", "inst",
  "master", "mastered", "remaster", "remastered", "mix", "mixed",
  "final", "rough", "demo", "preview", "gen", "generated", "thumb",
  "thumbnail", "cover", "video", "audio", "take", "version", "copy",
  "test", "v",
]);

const VERSION_TOKEN = /^v\d+(\.\d+)?$/;
const PURE_NUMBER = /^\d+$/;
const HEX_ID = /^[0-9a-f]{8,}$/;

/** Cleaned token sequence for a filename or title. Exported for tests. */
export function trackTokens(name: string): string[] {
  const stem = name.replace(/\.[a-z0-9]+$/i, "");
  return stem
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter(
      (token) =>
        token.length > 0 &&
        !DROP_TOKENS.has(token) &&
        !VERSION_TOKEN.test(token) &&
        !PURE_NUMBER.test(token) &&
        !HEX_ID.test(token),
    );
}

function tokensFor(file: MediaFile): string[] {
  const title = file.metadata?.title;
  if (typeof title === "string" && title.trim().length > 0) {
    const fromTitle = trackTokens(title);
    if (fromTitle.length > 0) return fromTitle;
  }
  return trackTokens(file.filename);
}

function containsContiguous(haystack: string[], needle: string[]): boolean {
  if (needle.length === 0 || needle.length > haystack.length) return false;
  for (let i = 0; i + needle.length <= haystack.length; i += 1) {
    if (needle.every((token, j) => haystack[i + j] === token)) return true;
  }
  return false;
}

function titleCase(tokens: string[]): string {
  return tokens.map((t) => t.charAt(0).toUpperCase() + t.slice(1)).join(" ");
}

function newestOf(files: MediaFile[]): string {
  return files.reduce(
    (max, f) => {
      const t = f.modified_at ?? f.created_at ?? "";
      return t > max ? t : max;
    },
    "",
  );
}

export function groupFilesByTrack(files: MediaFile[]): TrackGrouping {
  const tokensByPath = new Map<string, string[]>();
  for (const file of files) {
    tokensByPath.set(file.relative_path || file.filename, tokensFor(file));
  }

  // Canonical keys come from audio files; longest first so a specific
  // track wins over a shorter name that happens to sit inside it.
  const audioKeys = new Map<string, string[]>();
  for (const file of files) {
    if (file.file_type !== "audio") continue;
    const tokens = tokensByPath.get(file.relative_path || file.filename) ?? [];
    if (tokens.length > 0) audioKeys.set(tokens.join(" "), tokens);
  }
  const audioKeyList = [...audioKeys.values()].sort((a, b) => b.length - a.length);

  const keyFor = (file: MediaFile): string => {
    const tokens = tokensByPath.get(file.relative_path || file.filename) ?? [];
    if (file.file_type !== "audio") {
      for (const key of audioKeyList) {
        if (containsContiguous(tokens, key)) return key.join(" ");
      }
    }
    if (tokens.length > 0) return tokens.join(" ");
    // Nothing survived cleaning (e.g. "full.wav" after dropping "full"):
    // keep the file on its own rather than merging unrelated empties.
    return ` ${file.filename}`;
  };

  const groups = new Map<string, MediaFile[]>();
  for (const file of files) {
    const key = keyFor(file);
    const bucket = groups.get(key);
    if (bucket) bucket.push(file);
    else groups.set(key, [file]);
  }

  // Blocks (one per group, singletons included) sort by their newest item;
  // the incoming order is preserved inside each block.
  const blocks = [...groups.entries()]
    .map(([key, members]) => ({ key, members, newest: newestOf(members) }))
    .sort((a, b) => (a.newest < b.newest ? 1 : a.newest > b.newest ? -1 : 0));

  const ordered: MediaFile[] = [];
  const byPath = new Map<string, TrackGroupInfo>();
  for (const block of blocks) {
    ordered.push(...block.members);
    if (block.members.length < 2) continue;
    const info: TrackGroupInfo = {
      key: block.key,
      label: titleCase(block.key.trim().split(" ")),
      count: block.members.length,
    };
    for (const member of block.members) {
      byPath.set(member.relative_path || member.filename, info);
    }
  }
  return { ordered, byPath };
}
