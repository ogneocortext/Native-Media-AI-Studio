/**
 * Canonical naming rules for the audio media library.
 *
 * Every selector that lists audio files must agree on two things:
 *
 *  1. **Which files exist.** `GET /api/audio/files` already deduplicates by
 *     display name server-side, so all consumers share one filtered list.
 *  2. **What a file is called.** Uploads are named `<sha256[:8]>_<name>`, and
 *     files re-uploaded under the old uuid scheme accumulated *two or three*
 *     stacked prefixes (e.g. `1bc4ab02_3a2337e6_a19680f6_Learning.mp3`).
 *
 * These rules used to be re-implemented per page, and the copies had drifted:
 * some used `/^([0-9a-f]{8}_)+/` and stripped every prefix, others used
 * `/^[0-9a-f]{8}_[0-9a-f]{8}_/` and required exactly two. The second form
 * stripped *nothing* from a single-prefix name, so 12 of the 58 library rows
 * showed a raw hash in one selector and a clean name in another. One definition
 * here removes that class of inconsistency entirely.
 */

/** Audio container extensions the backend accepts and the UI lists. */
export const AUDIO_EXTENSIONS = ["mp3", "wav", "flac", "ogg", "m4a", "wma", "aac"] as const;

/** A single library entry, mirroring the backend's `/api/audio/files` payload. */
export interface AudioLibraryFile {
  filename: string;
  relative_path: string;
  folder: string;
  size_bytes: number;
  modified: number;
}

const EXTENSION_GROUP = `\\.(${AUDIO_EXTENSIONS.join("|")})$`;

/**
 * Strip *every* stacked content-hash prefix.
 *
 * The `+` is the important part: uploads under the legacy uuid scheme can carry
 * two or three prefixes, and a pattern that matches only one or two leaves the
 * rest visible in the UI.
 */
export function stripHashPrefixes(name: string): string {
  return name.replace(/^([0-9a-f]{8}_)+/i, "");
}

/** Strip a leading `hash_` chain from a path, keeping any folder segments. */
export function stripHashPrefixesFromPath(path: string): string {
  return path
    .split("/")
    .map((segment) => stripHashPrefixes(segment))
    .join("/");
}

/** Drop a trailing audio extension. Non-audio files are returned unchanged. */
export function stripAudioExtension(name: string): string {
  return name.replace(new RegExp(EXTENSION_GROUP, "i"), "");
}

/**
 * The human label for a library entry: no folder, no hash prefixes, no
 * extension. This is what every selector should render.
 *
 * Also strips technical prefixes (ace_, ace-step-) and replaces underscores
 * with spaces for readability. Dashes are preserved because they are part of
 * intentional names (e.g. "NeoCortext - I Won't Ride").
 */
export function audioDisplayName(file: AudioLibraryFile | string): string {
  const raw = typeof file === "string" ? file : file.filename;
  const base = raw.split("/").pop() ?? raw;
  const noExt = stripAudioExtension(base);
  const noHash = stripHashPrefixes(noExt);
  // Strip technical ACE-Step prefixes and replace underscores with spaces.
  // Dashes are preserved — they are part of intentional names like
  // "NeoCortext - I Won't Ride". Original casing is preserved so proper
  // names like "NeoCortext" are not destroyed.
  const friendly = noHash
    .replace(/^ace[-_]?(step[-_]?)?/i, "")
    .replace(/_/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!friendly) return noHash;
  return friendly;
}

/**
 * The reference to send to the backend for this entry.
 *
 * `relative_path` is authoritative and folder-aware; bare `filename` is only a
 * fallback because most of this library lives in subdirectories (e.g.
 * `Suno-V6-Mini/track.m4a`) and a bare name 404s on `/api/audio/file/*`.
 */
export function audioRefFor(file: AudioLibraryFile): string {
  return (file.relative_path || file.filename).replace(/\\/g, "/");
}

/** The leading 8-hex content hash, used to disambiguate same-named tracks. */
export function shortHashOf(file: AudioLibraryFile | string): string {
  const raw = typeof file === "string" ? file : file.filename;
  return /^[0-9a-f]{8}/i.exec(raw)?.[0] ?? "";
}

/**
 * A display name plus a `[hash]` suffix **only when needed** — that is, when
 * two entries in `all` would otherwise render identically.
 *
 * Rendering the hash unconditionally makes every option noisy; never rendering it
 * makes two distinct tracks indistinguishable, which is exactly the duplicate
 * problem this library is trying to avoid. Comparing against the full set (not
 * just this entry's neighbours) is what keeps the label stable regardless of
 * which selector is asking.
 */
export function audioOptionLabel(file: AudioLibraryFile, all: readonly AudioLibraryFile[]): string {
  // Route through audioEntryLabel, not audioDisplayName: a file whose name is
  // only a hash must be labelled "Unnamed track …" here too, otherwise the
  // disambiguation suffix would be computed against the raw hex and every
  // selector would show a uuid instead of a usable label.
  const display = audioEntryLabel(file);
  const collisions = all.filter((other) => audioEntryLabel(other) === display);
  if (collisions.length < 2) return display;
  const short = shortHashOf(file);
  return short ? `${display} [${short}]` : display;
}

/**
 * Order entries the way the backend returned them (most recently modified
 * first) while guaranteeing no duplicate display names reach a selector.
 *
 * The backend already dedupes, so this is a defensive second gate rather than
 * the primary filter: if a stale backend or a future caller hands us raw rows,
 * the dropdown still shows one entry per track instead of a repeated name.
 */
export function dedupeAudioFiles(files: readonly AudioLibraryFile[]): AudioLibraryFile[] {
  const seen = new Set<string>();
  const out: AudioLibraryFile[] = [];
  for (const file of files) {
    const key = audioDisplayName(file).toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(file);
  }
  return out;
}

/**
 * A file reference is all these helpers need. The visualizer's `LibraryFile` is
 * a looser shape than the store's `AudioLibraryFile`, so both are accepted —
 * as an object with at least a `filename`, or as a bare string.
 */
export type NameableAudioFile = { filename: string } | string;

/**
 * True when a file's name is *nothing but* a hash — no track title at all.
 *
 * Uploads made before the library had real names are stored as a bare uuid
 * (`ec2c167538d44391af7d14d57fede26d.wav`). Rendering that verbatim shows the
 * user a wall of hex with nothing to choose by, so these get a stable
 * "Unnamed track" label instead.
 *
 * Detection is deliberately strict: it must be the whole basename, so a genuine
 * title that merely starts with 8 hex characters is not mislabelled.
 */
export function isUnnamedFile(file: NameableAudioFile): boolean {
  const raw = typeof file === "string" ? file : file.filename;
  const base = (raw.split("/").pop() ?? raw).replace(new RegExp(EXTENSION_GROUP, "i"), "");
  // Pure-hex basenames of any length (8-hex upload prefix, 16-hex truncations,
  // 32-hex MD5/uuid) carry no track title, so they are "unnamed". The minimum
  // of 8 keeps a short real title like "ace.wav" from being mislabelled.
  return /^[0-9a-f]{8,}$/i.test(base);
}

/** Short, stable identifier for an unnamed file so two such rows stay distinct. */
export function unnamedFileLabel(file: NameableAudioFile): string {
  const raw = typeof file === "string" ? file : file.filename;
  const base = (raw.split("/").pop() ?? raw).replace(new RegExp(EXTENSION_GROUP, "i"), "");
  return `Unnamed track ${base.slice(0, 6)}`;
}

// ─── Preset variants ─────────────────────────────────────────────────────────
//
// A *variant* is a processed rendering of an existing track: the same audio put
// through one mixing/mastering preset, written as its own file so two presets
// can be compared by measurement and auditioned back to back.
//
// The convention is `<source stem> [<preset>].<ext>`, for example:
//
//     Still I Rise.wav              <- the original, never renamed
//     Still I Rise [warm].wav        <- variant
//     Still I Rise [vocal focus].wav <- variant
//
// Three properties this buys, which is why the bracket form was chosen over a
// separator or a suffix:
//
//   - **The original name is untouched.** A variant is always a new file.
//   - **Provenance is readable without a lookup.** The source name is the whole
//     prefix, so a folder listing alone answers "what is this a version of?".
//   - **Sorting groups them.** `[` sorts after alphanumerics, so variants sit
//     immediately after their source in any alphabetical listing rather than
//     scattering to the end of the folder.
//
// Variants are stored under `output/audio-variants/<source stem>/`, which is
// deliberately *outside* `output/audio/`. `/api/audio/files` walks that tree
// with `rglob`, so anything written inside it would appear in every selector in
// the app — the main library would fill up with render artefacts.

/** Marker that opens and closes a variant's preset id in a filename. */
export const VARIANT_OPEN = "[";
export const VARIANT_CLOSE = "]";

/**
 * Build the filename for a preset variant of `sourceName`.
 *
 * `sourceName` may itself carry an extension and hash prefixes; both are handled
 * so callers can pass whatever the library gave them. The extension is
 * preserved from the source unless `extension` overrides it, which matters
 * because a 48 kHz WAV rendered from an .m4a should not silently become one.
 */
export function variantFileName(sourceName: string, presetId: string, extension?: string): string {
  const base = sourceName.split("/").pop() ?? sourceName;
  const stem = stripAudioExtension(stripHashPrefixes(base));
  const ext = extension ?? new RegExp(EXTENSION_GROUP, "i").exec(base)?.[1] ?? "wav";
  // Brackets inside a preset id would make the marker ambiguous, so they are
  // collapsed rather than silently producing a name that parses back wrong.
  const safePreset = presetId.replace(/[[\]]/g, "").trim();
  if (!safePreset) {
    throw new Error(`variantFileName: empty preset id for "${sourceName}"`);
  }
  return `${stem} ${VARIANT_OPEN}${safePreset}${VARIANT_CLOSE}.${ext}`;
}

/** The parsed pieces of a variant filename, or null when it is not one. */
export interface AudioVariant {
  /** Source track stem, with any hash prefixes and extension removed. */
  source: string;
  /** Preset id, e.g. `warm`. */
  preset: string;
}

/**
 * Recognise a variant filename.
 *
 * Matches the **last** bracket group, so a source that legitimately contains
 * brackets round-trips: `Track [Live] [warm].wav` parses as source
 * `Track [Live]`, preset `warm`. Requiring a non-empty source before the marker
 * means a file called `[warm].wav` is not treated as a variant of nothing.
 */
export function parseVariantName(name: string): AudioVariant | null {
  const base = name.split("/").pop() ?? name;
  const stem = stripAudioExtension(stripHashPrefixes(base));
  const match = /^(.+?)\s*\[([^[\]]+)\]$/.exec(stem);
  if (!match) return null;
  const [, source, preset] = match;
  const trimmedSource = source.trim();
  const trimmedPreset = preset.trim();
  if (!trimmedSource || !trimmedPreset) return null;
  return { source: trimmedSource, preset: trimmedPreset };
}

/** True when this filename is a preset variant of another track. */
export function isVariantFile(name: NameableAudioFile): boolean {
  const raw = typeof name === "string" ? name : name.filename;
  return parseVariantName(raw) !== null;
}

/**
 * The label for a variant in a selector: the preset id, qualified by its source
 * so two variants of different tracks never read as the same option.
 */
export function variantLabel(variant: AudioVariant): string {
  return `${variant.preset} — ${variant.source}`;
}

/**
 * How a variant should be shown next to its source in a picker that lists both.
 * The source is repeated even though the filename already contains it because
 * selectors truncate long names, and the part that gets cut is the suffix.
 */
export function variantOptionLabel(file: NameableAudioFile): string {
  const raw = typeof file === "string" ? file : file.filename;
  const variant = parseVariantName(raw);
  return variant ? variantLabel(variant) : audioEntryLabel(file);
}

// ─── Grouping ────────────────────────────────────────────────────────────────

/**
 * One source track and the variants rendered from it.
 *
 * `source` is null when the library holds variants of a track whose original is
 * absent — deleted, or filtered out by the search box. The group is still shown,
 * because hiding it would silently make those variants unselectable.
 */
export interface AudioVariantGroup<T> {
  /** Display name of the source track. */
  name: string;
  /** The original entry, when the library contains one. */
  source: T | null;
  /** Variants belonging to this source, in library order. */
  variants: T[];
  /** Best label for the group heading: the source's own label if present. */
  label: string;
}

/** Anything with a filename can be grouped; the store's entry type satisfies it. */
export interface GroupableAudioFile {
  filename: string;
  optionLabel?: string;
}

/**
 * Group entries so a track and its preset variants render as one block.
 *
 * Without this, a library with variants becomes an undifferentiated list where
 * `Still I Rise`, `Still I Rise [warm]` and `Still I Rise [bright]` are three
 * unrelated rows, and the reader has to diff the suffixes to see that two of
 * them are renderings of the third.
 *
 * Grouping is derived, not stored: the backend and the store keep one flat,
 * deduplicated list, and every selector opts in by rendering groups. That keeps
 * existing consumers working untouched — this function has no effect until a
 * selector chooses to use it.
 *
 * Ordering: groups keep the order of their first appearance, so the library's
 * "most recently modified first" ordering is preserved. Within a group the
 * original comes first and variants follow in library order.
 */
export function groupAudioEntries<T extends GroupableAudioFile>(
  entries: readonly T[],
): AudioVariantGroup<T>[] {
  const groups = new Map<string, AudioVariantGroup<T>>();
  // Display name -> group, used to attach variants to their source.
  const byName = new Map<string, AudioVariantGroup<T>>();
  // First pass: sources, so a variant never creates a group that then has to be
  // merged with an earlier one and lose its position.
  for (const entry of entries) {
    if (parseVariantName(entry.filename)) continue;
    const name = audioEntryLabel(entry);
    // The store dedupes by display name, so in practice this runs once per name.
    // Keying the group on the *filename* rather than the name keeps two
    // same-named sources from silently merging, which would hide one of them
    // from the picker entirely.
    const key = `src:${entry.filename}`;
    if (groups.has(key)) continue;
    const group: AudioVariantGroup<T> = {
      name,
      source: entry,
      variants: [],
      label: entry.optionLabel ?? name,
    };
    groups.set(key, group);
    if (!byName.has(name)) byName.set(name, group);
  }
  // Second pass: variants, attaching to their source's group when it exists.
  for (const entry of entries) {
    const variant = parseVariantName(entry.filename);
    if (!variant) continue;
    let group = byName.get(variant.source);
    if (!group) {
      // The original is missing from the library; still surface its variants.
      group = {
        name: variant.source,
        source: null,
        variants: [],
        label: variant.source,
      };
      const key = `orphan:${variant.source}:${entry.filename}`;
      groups.set(key, group);
      byName.set(variant.source, group);
    }
    group.variants.push(entry);
  }
  return [...groups.values()];
}

/** Total number of entries across groups — for "N tracks" style summaries. */
export function countGroupedEntries<T extends GroupableAudioFile>(
  groups: readonly AudioVariantGroup<T>[],
): number {
  return groups.reduce((n, g) => n + (g.source ? 1 : 0) + g.variants.length, 0);
}

/**
 * The label a selector should render, covering the unnamed-file case.
 *
 * Note this does **not** remove duplicates: two byte-identical unnamed files
 * still have different uuids and therefore different labels. Collapsing those
 * requires comparing content, which is a data problem (`tools/`) rather than a
 * rendering one — the UI cannot know two same-sized files are the same audio.
 */
export function audioEntryLabel(file: NameableAudioFile): string {
  if (isUnnamedFile(file)) return unnamedFileLabel(file);
  const displayed =
    typeof file === "string" ? audioDisplayName(file) : audioDisplayName(file as AudioLibraryFile);
  // A stacked hash prefix (e.g. `e75f3538_36a7f033...wav`) can strip down to a
  // bare content hash. The raw basename isn't pure hash, so isUnnamedFile misses
  // it, but rendering the stripped result would be a wall of hex with no track
  // title. Treat it as unnamed too.
  if (/^[0-9a-f]{8,}$/i.test(displayed)) {
    return `Unnamed track ${displayed.slice(0, 6)}`;
  }
  return displayed;
}

// ─── Song catalog filter ─────────────────────────────────────────────────────
//
// The library mixes finished songs with the debris of making them: mastered
// copies, treated vocal renders, voice-test clips, QC slices and experiment
// outputs all land in the same tree the selectors read. Nothing in the
// backend payload says what a file *is*, so a selector that wants "the
// songs" has to derive the distinction from the two signals every entry
// carries: the folder it lives in and the name it was written with.
//
// The rule is deliberately inspectable: the folder set and the name patterns
// are single exported constants, so when the filter hides something it
// should show (or shows something it should hide) the fix is one line in
// one list, not a hunt through call sites. There is no per-file allowlist:
// a rule naming individual files rots the moment a new track lands.

/**
 * Folders whose contents are processing byproducts, never catalog songs:
 * mastering outputs, treated vocal copies, the voice inbox, TTS spike
 * renders and the chorus-slice experiment bench. Songs that live in
 * `Suno-V6-Mini` or `video-extracted` are real catalog entries and are
 * deliberately absent here.
 */
export const CATALOG_DEBRIS_FOLDERS: ReadonlySet<string> = new Set([
  "mastered",
  "vocal-treated",
  "voice-inbox",
  "zonos3-spike",
  "chorus-slice-experiment",
]);

/**
 * Name patterns marking a file as debris. Matched against the basename with
 * hash prefixes and the extension stripped, lowercased, so every pattern is
 * written in lowercase with no flags.
 */
export const CATALOG_DEBRIS_NAME_PATTERNS: readonly RegExp[] = [
  // Test fixtures and rig checks, as a whole name segment so a title that
  // merely contains the letters (e.g. "Greatest") is not caught:
  // browser-hist-test, browser-histdb-test, browser-test-cm, Roland-Test-sc55.
  /(?:^|[^a-z0-9])test(?:[^a-z0-9]|$)/,
  // Voice-synthesis clips: voice_maya_<hash>, "voice maya ...".
  /^voice[ _]maya/,
  // Chorus-slice experiment artefacts, in any separator spelling.
  /chorus[-_ ]slice/,
  // Suno polish experiment outputs.
  /suno[-_ ]polish/,
  // Audio-chain experiment renders: exp-b-chain-out.
  /^exp-[a-z]-chain-out/,
  // Chiptune demo renders and ABA demo renders.
  /chiptune-demo/,
  /^aba-demo/,
  // Raw ACE-Step generation output, timestamped before it is ever named.
  /^ace-step-/,
];

/**
 * True when a library entry is a catalog song rather than production debris.
 *
 * Debris is, in order: anything filed under a byproduct folder (see
 * CATALOG_DEBRIS_FOLDERS), a bare `<hash>_track` generation dump, the
 * `fm-sweep` test tone, and anything matching CATALOG_DEBRIS_NAME_PATTERNS.
 * Everything else is a song. The generic-name check runs on the raw stem,
 * before hash stripping, because stripping would erase the very prefix that
 * marks the file as unnamed output.
 */
export function isCatalogSong(file: Pick<AudioLibraryFile, "filename" | "folder">): boolean {
  if (CATALOG_DEBRIS_FOLDERS.has((file.folder ?? "").trim().toLowerCase())) return false;
  const base = file.filename.split("/").pop() ?? file.filename;
  const rawStem = stripAudioExtension(base).toLowerCase();
  if (/^[0-9a-f]{8}_track$/.test(rawStem)) return false;
  const stem = stripHashPrefixes(rawStem);
  if (stem === "fm-sweep") return false;
  return !CATALOG_DEBRIS_NAME_PATTERNS.some((pattern) => pattern.test(stem));
}
