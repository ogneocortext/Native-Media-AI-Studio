"""
Output directory scanner.

Extracted from outputs.py. Contains the in-memory cache, directory
scanning, sidecar detection, and audio field extraction used by the
outputs listing endpoints.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from ..core.config import config
from ..core.nsfw import hidden_paths
from ..core.paths import comfyui_output_dir
from ..services.subprocess_runner import run_subprocess_thread as _run_subprocess_thread
from .outputs_models import OutputFile, get_file_type

logger = logging.getLogger(__name__)

# Sidecar extensions cleaned/renamed alongside a media file.
_SIDECAR_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")

# Top-level dirs under output/ that are internal state, caches, QA
# artifacts, or derivative assets — never library items. Anything else
# under output/ is scanned recursively so generated media is visible no
# matter which producer subdir it lands in (remotion, previews, videos,
# stems, packages-output, ...). Quarantine holding pens are excluded by
# prefix.
_SCAN_EXCLUDE_DIRS = frozenset(
    {
        "agent-state",
        "audio_analysis",
        "beat_data",
        "benchmarks",
        "cache",
        "fingerprints",
        "image-tests",
        "interaction-audit",
        "kb-context-cache",
        "kb-embed-cache",
        "logs",
        "metadata",
        "qa",
        "runtime",
        "scratch",
        "screenshots",
        "setup-env",
        "structure",
        "tests",
        "thumbnails",
        "trash",
        "uploads",
        "workflows",
    }
)

# Frame-sequence dumps (frame_0001.png, f000123.png) are pipeline
# intermediates, not library items — a 360-frame clip would flood the
# grid. Matches the T-VID-13 frame-package naming too.
_FRAME_SEQ_RE = re.compile(r"^(?:frame[_-]?|f)\d{3,6}$", re.IGNORECASE)

# Non-media suffixes still worth listing (classified "other"): subtitles
# and lyrics sidecars.
_EXTRA_LISTED_EXTS = frozenset({".lrc", ".srt", ".vtt"})


def _sidecar_candidates(full_path: Path) -> list[Path]:
    """Sidecar candidates for a media file.

    Covers the JSON sidecars (``file.ext.json`` + plain ``file.json``) and
    image sidecars (``with_suffix`` + stem-based). Consolidates the three
    hand-rolled variants previously in ``bulk_delete`` / ``delete_output`` /
    ``rename_output`` (which also drifted: bulk_delete checked an extra
    ``Path(str + ".json")`` form the others missed).
    """
    cands = [
        full_path.with_suffix(full_path.suffix + ".json"),
        full_path.with_suffix(".json"),
        Path(str(full_path) + ".json"),
    ]
    for ext in _SIDECAR_IMAGE_EXTS:
        cands.extend((full_path.with_suffix(ext), full_path.with_name(full_path.stem + ext)))
    return cands


def _sidecar_rename_pairs(full_path: Path, new_path: Path) -> list[tuple[Path, Path]]:
    """(old, new) sidecar pairs for a rename.

    Every candidate name starts with the old stem, so the new name swaps
    in the new stem and keeps the remainder (``clip.mp4.json`` ->
    ``clip2.mp4.json``).
    """
    pairs = []
    old_stem, new_stem = full_path.stem, new_path.stem
    for old_cand in _sidecar_candidates(full_path):
        if not old_cand.name.startswith(old_stem):
            continue
        new_cand = new_path.with_name(new_stem + old_cand.name[len(old_stem) :])
        pairs.append((old_cand, new_cand))
    return pairs


# =============================================================================
# In-memory cache for output directory listing
# =============================================================================
_output_cache: dict[str, Any] = {
    "files": [],
    "mtime": 0,
    "count": -1,
    "timestamp": 0,
}
_output_cache_lock = threading.Lock()
CACHE_TTL_SECONDS = 30  # Refresh cache every 30 seconds max

# _get_dir_signature does a full recursive stat walk of every scannable
# dir plus the ComfyUI output tree — expensive enough to matter on every
# /api/outputs poll. Cache the result briefly; worst case a change is
# noticed MTIME_CACHE_TTL seconds later, well inside the 30 s listing TTL.
_signature_cache: dict[str, Any] = {"mtime": 0.0, "count": -1, "time": 0.0}
MTIME_CACHE_TTL_SECONDS = 5.0


def _iter_scannable_dirs(output_base: Path):
    """Top-level dirs under output/ that the library scans.

    Yields ``(dir_path, top_name)`` for every non-excluded directory.
    Mirrors the filter used by ``_scan_with_cache`` so mtime watching and
    scanning always cover the same tree — a new producer subdir is picked
    up by both automatically.
    """
    try:
        entries = sorted(output_base.iterdir())
    except OSError:
        return
    for entry in entries:
        try:
            if not entry.is_dir():
                continue
        except OSError:
            continue
        if entry.name in _SCAN_EXCLUDE_DIRS or entry.name.startswith("quarantine"):
            continue
        yield entry, entry.name


def _get_dir_signature() -> tuple[float, int]:
    """(Latest mtime, file count) across all scannable output dirs.

    The count half is what makes deletions visible to the cache: removing
    a file never raises the max mtime (it can only lower it), so an
    mtime-only gate kept serving the pre-delete listing until the TTL
    expired and deleted files visibly came back.
    """
    now = time.time()
    if now - _signature_cache["time"] < MTIME_CACHE_TTL_SECONDS:
        return _signature_cache["mtime"], _signature_cache["count"]
    mtime, count = _compute_dir_signature()
    _signature_cache["mtime"] = mtime
    _signature_cache["count"] = count
    _signature_cache["time"] = now
    return mtime, count


def _compute_dir_signature() -> tuple[float, int]:
    output_base = Path(config.output_dir)
    latest = 0.0
    count = 0
    for dir_path, _name in _iter_scannable_dirs(output_base):
        try:
            latest = max(latest, dir_path.stat().st_mtime)
            for f in dir_path.rglob("*"):
                try:
                    if f.is_file():
                        latest = max(latest, f.stat().st_mtime)
                        count += 1
                except OSError:
                    continue
        except OSError:
            pass
    # Root-level files count too.
    try:
        for f in output_base.iterdir():
            try:
                if f.is_file():
                    latest = max(latest, f.stat().st_mtime)
                    count += 1
            except OSError:
                continue
    except OSError:
        pass
    # Also watch ComfyUI output dir for 3D asset changes
    comfyui_output = comfyui_output_dir()
    if comfyui_output.exists():
        try:
            latest = max(latest, comfyui_output.stat().st_mtime)
            for f in comfyui_output.rglob("*"):
                try:
                    if f.is_file():
                        latest = max(latest, f.stat().st_mtime)
                        count += 1
                except OSError:
                    continue
        except OSError:
            pass
    return latest, count


def _build_media_stem_set(dir_path: Path) -> dict[Path, set[str]]:
    """Pre-compute {parent_dir: set_of_media_stems} for O(1) sidecar lookups."""
    media_exts = {
        ".mp3",
        ".wav",
        ".flac",
        ".ogg",
        ".oga",
        ".opus",
        ".m4a",
        ".aac",
        ".wma",
        ".mp4",
        ".webm",
        ".mov",
        ".mkv",
        ".m4v",
        ".avi",
    }
    stems_by_dir: dict[Path, set[str]] = {}
    try:
        for f in dir_path.rglob("*"):
            try:
                if f.is_file() and f.suffix.lower() in media_exts:
                    stems_by_dir.setdefault(f.parent, set()).add(f.stem)
            except OSError:
                continue
    except OSError:
        pass
    return stems_by_dir


def _is_cover_sidecar(file_path: Path, media_stems: set[str] | None = None) -> bool:
    """True if an image file is a cover/thumbnail sidecar of a sibling media file.

    A sidecar shares its stem with a sibling audio/video file, e.g.
    ``track.mp3`` + ``track.jpg``. Standalone artwork (no matching media
    sibling) is NOT a sidecar and must be listed as an image.

    Pass ``media_stems`` (a set of sibling stems for ``file_path.parent``)
    to turn this into O(1) per file instead of iterating the directory.
    """
    if file_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        return False
    stem = file_path.stem
    if media_stems is not None:
        return stem in media_stems
    # Fallback: iterate siblings (slow, kept for backward compatibility)
    try:
        for sibling in file_path.parent.iterdir():
            try:
                if (
                    sibling.is_file()
                    and sibling.stem == stem
                    and sibling.suffix.lower()
                    in {
                        ".mp3",
                        ".wav",
                        ".flac",
                        ".ogg",
                        ".oga",
                        ".opus",
                        ".m4a",
                        ".aac",
                        ".wma",
                        ".mp4",
                        ".webm",
                        ".mov",
                        ".mkv",
                        ".m4v",
                        ".avi",
                    }
                ):
                    return True
            except OSError:
                continue
    except OSError:
        pass
    return False


def _extract_audio_fields(metadata: dict | None) -> dict:
    """Extract duration, loudness, and downsampled waveform from sidecar metadata.

    Sidecar JSON (written by go-worker or Python analysis) may contain:
      - duration_seconds: float
      - loudness_lufs or integrated_lufs: float
      - waveform: { amplitude_envelope: [...], rms_energy: [...], sample_rate: int }
      - or flattened: amplitude_envelope: [...], rms_energy: [...]

    The waveform is downsampled to ~50 points to keep the listing response small.
    Returns a dict with keys: duration_seconds, loudness_lufs, waveform.
    """
    result: dict = {}
    if not metadata:
        return result

    # Duration
    for key in ("duration_seconds", "duration"):
        if key in metadata and metadata[key] is not None:
            try:
                result["duration_seconds"] = float(metadata[key])
                break
            except (TypeError, ValueError):
                pass

    # Loudness (LUFS)  # noqa: ERA001
    for key in ("loudness_lufs", "integrated_lufs", "loudness"):
        if key in metadata and metadata[key] is not None:
            try:
                result["loudness_lufs"] = float(metadata[key])
                break
            except (TypeError, ValueError):
                pass

    # Waveform: try nested object first, then flattened
    envelope: list | None = None
    if metadata.get("waveform") and isinstance(metadata["waveform"], dict):
        wf = metadata["waveform"]
        for key in ("amplitude_envelope", "rms_energy", "envelope"):
            if key in wf and isinstance(wf[key], list):
                envelope = wf[key]
                break
    if envelope is None:
        for key in ("amplitude_envelope", "rms_energy", "envelope", "waveform"):
            if key in metadata and isinstance(metadata[key], list):
                envelope = metadata[key]
                break
    if envelope:
        n = len(envelope)
        if n > 50:
            indices = [int(i * n / 50) for i in range(50)]
            result["waveform"] = [float(envelope[i]) for i in indices]
        else:
            result["waveform"] = [float(v) for v in envelope]

    return result


def _iter_media_files(dir_path: Path):
    """Yield media files under dir_path, recursing into subdirectories."""
    try:
        for file_path in sorted(dir_path.rglob("*")):
            try:
                if not file_path.is_file():
                    continue
            except OSError:
                continue
            yield file_path
    except OSError:
        return


# Image dimensions cache keyed by (path, mtime_ns, size): a header read is
# cheap, but the scanner walks the whole library, so unchanged files are
# never re-opened (T-PLT-178).
_dimensions_cache: dict[tuple[str, int, int], tuple[int | None, int | None]] = {}
_dimensions_cache_lock = threading.Lock()


def _image_dimensions(file_path: Path, mtime_ns: int, size: int) -> tuple[int | None, int | None]:
    """Width/height from the image header only; (None, None) if unreadable."""
    key = (str(file_path), mtime_ns, size)
    with _dimensions_cache_lock:
        cached = _dimensions_cache.get(key)
    if cached is not None:
        return cached
    result: tuple[int | None, int | None] = (None, None)
    try:
        from PIL import Image

        with Image.open(file_path) as img:
            result = (int(img.width), int(img.height))
    except Exception:
        result = (None, None)
    with _dimensions_cache_lock:
        if len(_dimensions_cache) > 4096:
            _dimensions_cache.clear()
        _dimensions_cache[key] = result
    return result


def _scan_file(
    file_path: Path,
    top_name: str,
    media_stems: dict,
    output_base: Path,
) -> OutputFile | None:
    """Classify one file into an OutputFile, or None if it should be skipped."""
    if file_path.suffix.lower() == ".json":
        return None
    if _FRAME_SEQ_RE.match(file_path.stem):
        return None
    # Skip underscore-prefixed internal/test artifacts (e.g.
    # _engine_coreflux_thumb_A.jpg) — the leading underscore marks them as
    # pipeline intermediates, not user-facing library items.
    if file_path.name.startswith("_"):
        return None
    file_type = get_file_type(file_path.name)
    if file_type == "other" and file_path.suffix.lower() not in _EXTRA_LISTED_EXTS:
        return None
    # Skip cover/thumbnail sidecars in audio/video folders (they share
    # a stem with a sibling media file). Standalone artwork is kept.
    if top_name in ("audio", "video", "previews") and _is_cover_sidecar(
        file_path, media_stems.get(file_path.parent)
    ):
        return None

    try:
        stat = file_path.stat()
    except OSError:
        return None

    # Skip broken renders: 1x1 placeholder PNGs (70 bytes) and tiny files
    # These are failed ComfyUI outputs that clutter the library with red thumbnails
    if stat.st_size < 1024 and file_path.suffix.lower() in (
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
    ):
        return None
    if stat.st_size < 10240 and file_path.suffix.lower() in (
        ".gif",
        ".mp4",
        ".webm",
        ".mov",
    ):
        return None

    # Fast metadata load (no FFmpeg)
    metadata = load_sidecar_metadata(file_path)
    rel_path = file_path.relative_to(output_base).as_posix()
    cover_rel = _find_cover_cached(file_path, top_name, output_base)

    # Extract audio analysis fields from sidecar metadata. Videos count
    # too: their audio track yields duration/loudness/waveform, and the
    # watcher warm writes those keys for any file with an audio stream.
    audio_fields = _extract_audio_fields(metadata) if file_type in ("audio", "video") else {}
    width = height = None
    if file_type == "image":
        width, height = _image_dimensions(file_path, stat.st_mtime_ns, stat.st_size)

    return OutputFile(
        filename=file_path.name,
        path=str(file_path),
        relative_path=rel_path,
        file_type=file_type,
        size_bytes=stat.st_size,
        created_at=datetime.fromtimestamp(stat.st_ctime).isoformat(),
        modified_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
        cover_image=cover_rel,
        has_cover=cover_rel is not None,
        metadata=metadata,
        job_id=metadata.get("job_id") if metadata else None,
        width=width,
        height=height,
        **audio_fields,
    )


def _scan_with_cache() -> list[OutputFile]:
    """Scan outputs with in-memory caching."""
    import time

    now = time.time()
    current_mtime, current_count = _get_dir_signature()

    # Return cache if still valid (thread-safe read)
    with _output_cache_lock:
        cache = _output_cache
        if (
            cache["files"]
            and now - cache["timestamp"] < CACHE_TTL_SECONDS
            and cache["mtime"] >= current_mtime
            and cache["count"] == current_count
        ):
            return cache["files"]

    # Cache miss - scan directory
    all_outputs: list[OutputFile] = []
    output_base = Path(config.output_dir)

    # Scan standard directories
    all_outputs.extend(_scan_standard_dirs(output_base))

    # Scan root-level files
    all_outputs.extend(_scan_root_files(output_base))

    # Scan ComfyUI output directory for 3D assets
    all_outputs.extend(_scan_comfyui_dir())

    # Sort and cache
    all_outputs.sort(key=lambda x: x.created_at, reverse=True)

    with _output_cache_lock:
        _output_cache["files"] = all_outputs
        _output_cache["mtime"] = current_mtime
        _output_cache["count"] = current_count
        _output_cache["timestamp"] = now

    return all_outputs


def visible_outputs() -> list[OutputFile]:
    """Every scanned output the general list surfaces may show a client.

    ``_scan_with_cache`` is the unfiltered truth: the /nsfw section and the
    per-item flag editor both need to see flagged items. Every *general* list
    surface (all outputs, recent, by type) goes through here, so a flagged item
    -- and its cover/thumbnail path -- is dropped server-side and never reaches
    the client. The exclusion is permanent; ``show_nsfw`` only governs whether
    the dedicated /nsfw section is served.
    """
    items = _scan_with_cache()
    hidden = hidden_paths()
    if not hidden:
        return items
    return [item for item in items if item.relative_path not in hidden]


def _scan_standard_dirs(output_base: Path) -> list[OutputFile]:
    """Scan every non-excluded top-level dir under output/ recursively."""
    outputs: list[OutputFile] = []
    for dir_path, top_name in _iter_scannable_dirs(output_base):
        media_stems = _build_media_stem_set(dir_path)
        for file_path in _iter_media_files(dir_path):
            out = _scan_file(file_path, top_name, media_stems, output_base)
            if out is not None:
                outputs.append(out)
    return outputs


def _scan_root_files(output_base: Path) -> list[OutputFile]:
    """Scan root-level files in output directory."""
    outputs: list[OutputFile] = []
    try:
        root_files = [f for f in output_base.iterdir() if f.is_file()]
    except OSError:
        return outputs
    for file_path in root_files:
        out = _scan_file(file_path, "", {}, output_base)
        if out is not None:
            outputs.append(out)
    return outputs


def _scan_comfyui_dir() -> list[OutputFile]:
    """Scan ComfyUI output directory for 3D assets (.glb files)."""
    outputs: list[OutputFile] = []
    comfyui_output = comfyui_output_dir()
    if not comfyui_output.exists():
        return outputs
    for glb_file in comfyui_output.rglob("*.glb"):
        try:
            rel_parts = glb_file.relative_to(comfyui_output).parts[:-1]
            if any(
                part in _SCAN_EXCLUDE_DIRS or part.startswith("quarantine") for part in rel_parts
            ):
                continue
            stat = glb_file.stat()
            rel_path = f"comfyui/{glb_file.relative_to(comfyui_output).as_posix()}"
            outputs.append(
                OutputFile(
                    filename=glb_file.name,
                    path=str(glb_file),
                    relative_path=rel_path,
                    file_type="3d",
                    size_bytes=stat.st_size,
                    created_at=datetime.fromtimestamp(stat.st_ctime).isoformat(),
                    modified_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    cover_image=None,
                    has_cover=False,
                    metadata={},
                    job_id=None,
                )
            )
        except OSError:
            continue
    return outputs


def _invalidate_cache() -> None:
    """Clear the directory-listing cache (call after delete/rename/bulk ops)."""
    try:
        with _output_cache_lock:
            _output_cache["files"] = []
            _output_cache["mtime"] = 0
            _output_cache["timestamp"] = 0
    except Exception:
        pass


def _find_cover_cached(file_path: Path, subdir: str, output_base: Path) -> str | None:
    """Find an existing cover/thumbnail sidecar image path.

    Only top-level audio/video/previews files get cover detection here (see
    ``scan_output_directory``). Returns the relative path from output_base
    if a sidecar exists, else None.
    """
    if subdir not in ("audio", "video", "previews"):
        return None
    try:
        if file_path.parent.name != subdir:
            return None
    except Exception:
        return None
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        cand = file_path.with_suffix(ext)
        if cand.exists():
            try:
                return cand.relative_to(output_base).as_posix()
            except ValueError:
                pass
        cand2 = file_path.with_name(file_path.stem + ext)
        if cand2.exists():
            try:
                return cand2.relative_to(output_base).as_posix()
            except ValueError:
                pass
    return None


def _has_cover_cached(file_path: Path, subdir: str, output_base: Path) -> bool:
    """Check if a cover image exists (without FFmpeg)."""
    return _find_cover_cached(file_path, subdir, output_base) is not None


def load_sidecar_metadata(file_path: Path) -> dict | None:
    """Load JSON sidecar metadata if it exists.

    The convention is ``<stem>.json`` - the same directory, the filename without
    its media extension. `go-worker`'s `sidecarPath` does exactly that
    (`filepath.Join(outputDir, filename + ".json")`, where filename is the
    stem), and the Python fallback in `image_generator.save_output` does too.

    This previously looked for `<stem>.png.json`, which *nobody writes*.
    Measured against the real library: 0 files matching `*.png.json` against 38
    real sidecars, so no image ever showed its prompt, seed or model in the
    media library. The odd-looking images were unverifiable partly because the
    metadata beside them was unreachable.
    """
    candidates = [
        file_path.with_suffix(".json"),
        # Kept as a fallback in case an older writer used it.
        file_path.with_suffix(file_path.suffix + ".json"),
    ]
    for sidecar_path in candidates:
        if not sidecar_path.exists():
            continue
        try:
            with open(sidecar_path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            # A malformed sidecar should not hide the next candidate.
            logger.debug("unreadable sidecar %s", sidecar_path)
    return None


async def _is_video_corrupted(video_path: Path) -> bool:
    """Check if a video file is corrupted/incomplete (missing moov atom, etc.)."""

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False

    try:
        probe = await _run_subprocess_thread(
            [ffmpeg, "-hide_banner", "-i", str(video_path)],
            capture_output=True,
            text=True,
        )
        stderr = (probe.stderr or "") + (probe.stdout or "")
        error_indicators = [
            "moov atom not found",
            "invalid data found",
            "error reading header",
            "invalid argument",
            "end of file",
        ]
        return any(err in stderr.lower() for err in error_indicators)
    except Exception:
        return False


async def _go_media_thumbnail(
    video_path: Path, cover_path: Path, relative_base: Path
) -> str | None:
    """Poster frame via the go-media sidecar; None when unavailable/failed."""
    try:
        from ..services import ffmpeg_tools, go_media_client

        if not await go_media_client.media_available():
            return None
        probe = await ffmpeg_tools.probe_media(str(video_path))
        try:
            duration_sec = float((probe.get("format") or {}).get("duration") or 0)
        except (TypeError, ValueError):
            duration_sec = 0.0
        seek_time = max(1.0, duration_sec * 0.1) if duration_sec > 0 else 1.0
        await go_media_client.run(
            "thumbnail",
            input=str(video_path),
            output=str(cover_path),
            start=f"{seek_time:.3f}",
            width=480,
        )
    except Exception as exc:
        logger.debug("go-media thumbnail failed for %s, falling back: %s", video_path, exc)
        return None
    if not (cover_path.exists() and cover_path.stat().st_size > 1024):
        if cover_path.exists():
            try:
                cover_path.unlink()
            except Exception:
                pass
        return None
    try:
        return cover_path.relative_to(relative_base).as_posix()
    except ValueError:
        return None


async def extract_video_thumbnail(video_path: Path, relative_base: Path) -> str | None:
    """Extract a poster frame from a video file using FFmpeg.

    Checks for existing {stem}.jpg first (cached). If missing, probes video duration
    and extracts a frame at 10% of playback (or 1s, whichever is greater).
    Saves as sidecar .jpg. Returns relative cover path if successful, else None.
    """
    # 1) Check existing sidecar image
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        cand = video_path.with_suffix(ext)
        if cand.exists():
            try:
                return cand.relative_to(relative_base).as_posix()
            except ValueError:
                continue
        cand2 = video_path.with_name(video_path.stem + ext)
        if cand2.exists():
            try:
                return cand2.relative_to(relative_base).as_posix()
            except ValueError:
                continue

    cover_path = video_path.with_suffix(".jpg")

    # 2) Prefer the go-media sidecar (same ffmpeg underneath, keeps the
    # work off this process's subprocess pool); fall back to direct
    # ffmpeg below when it is unavailable or fails.
    go_result = await _go_media_thumbnail(video_path, cover_path, relative_base)
    if go_result is not None:
        return go_result

    # 3) Try FFmpeg frame extraction
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None

    try:
        # Probe duration first to pick a good frame time
        probe = await _run_subprocess_thread(
            [ffmpeg, "-hide_banner", "-i", str(video_path)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        stderr = (probe.stderr or "") + (probe.stdout or "")

        # Extract duration from FFmpeg output (e.g., "Duration: 00:05:23.45")
        duration_sec = 0.0
        if "Duration:" in stderr:
            try:
                dur_str = stderr.split("Duration:")[1].split(",")[0].strip()
                parts = dur_str.split(":")
                duration_sec = float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
            except (ValueError, IndexError):
                duration_sec = 0.0

        # Seek to 10% of duration or 1 second, whichever is greater
        seek_time = max(1.0, duration_sec * 0.1) if duration_sec > 0 else 1.0

        result = await _run_subprocess_thread(
            [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{seek_time:.1f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                "-vf",
                "scale=480:-2",
                str(cover_path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0 and cover_path.exists() and cover_path.stat().st_size > 1024:
            try:
                return cover_path.relative_to(relative_base).as_posix()
            except ValueError:
                return None
        # Cleanup failed/empty file
        if cover_path.exists() and cover_path.stat().st_size < 1024:
            try:
                cover_path.unlink()  # type: ignore
            except Exception:
                pass
    except Exception:
        pass
    return None
