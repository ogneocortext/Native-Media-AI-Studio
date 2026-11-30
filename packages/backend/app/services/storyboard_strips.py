"""Frame strip store: a scene's frames in a line, order held as data.

A strip is one small JSON record under ``storage/storyboards/strips/``
(gitignored runtime state, same pattern as the board store) holding an
ordered list of frame references plus a tray of frames that exist but are
not in the current order. The image files live beside the record under
``frames/`` and are never copied, merged, or renamed by arranging them:
rearranging a strip rewrites only the record. Any consumer (the preview
composite here, a render pipeline later) reads the record's order at run
time, so an iteration is a record edit, not a new folder of copies.

This exists because the alternative was measured, not hypothetical: the
2026-11-21 couch scene accumulated five merged story-cut folders, one per
rearrangement, and then sat untouched because no surface held it as a
living thing. See the frame strip brief (2026-11-29, T-VID-46).

Privacy posture matches the rest of the app: strips are owner-authored
records in private runtime storage, never committed, and frame serving is
by explicit strip id + filename from the owner's own record. The boundary
is the tailnet plus the never-commit discipline, not this module.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..core.config import PROJECT_ROOT

STRIPS_DIR = PROJECT_ROOT / "storage" / "storyboards" / "strips"

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_PREVIEW_HEIGHT = 180
_PREVIEW_GAP = 6
_PREVIEW_BG = (13, 13, 21)


def _is_strip_id(value: str) -> bool:
    return bool(_ID_RE.match(value or ""))


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or "strip"


def _strip_dir(strip_id: str) -> Path:
    return STRIPS_DIR / strip_id


def _record_path(strip_id: str) -> Path:
    return _strip_dir(strip_id) / "strip.json"


def _frames_dir(strip_id: str) -> Path:
    return _strip_dir(strip_id) / "frames"


def _preview_path(strip_id: str) -> Path:
    return _strip_dir(strip_id) / "preview.png"


def _default_label(filename: str) -> str:
    stem = Path(filename).stem
    return stem.replace("-", " ").replace("_", " ").strip() or filename


# --- Validation -----------------------------------------------------------


def _validate_entries(entries: Any, field: str, frames_dir: Path, errors: list[str]) -> list[str]:
    """Collect the filenames of one entry list, appending any errors."""
    files: list[str] = []
    if entries is None:
        return files
    if not isinstance(entries, list):
        errors.append(f"{field} must be a list")
        return files
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"{field}[{index}] must be an object")
            continue
        filename = entry.get("file")
        if not isinstance(filename, str) or not filename:
            errors.append(f"{field}[{index}] needs a file name")
            continue
        if Path(filename).name != filename or Path(filename).suffix.lower() not in _IMAGE_EXTS:
            errors.append(f"{field}[{index}] has an invalid file name: {filename!r}")
            continue
        if not (frames_dir / filename).is_file():
            errors.append(f"{field}[{index}] references a missing frame file: {filename}")
            continue
        hold = entry.get("hold", 1.0)
        if not isinstance(hold, (int, float)) or isinstance(hold, bool) or hold <= 0:
            errors.append(f"{field}[{index}] hold must be a positive number")
            continue
        files.append(filename)
    return files


def validate_strip(strip: Any, strip_id: str) -> list[str]:
    """Return validation errors for a candidate strip record."""
    if not isinstance(strip, dict):
        return ["strip must be an object"]
    frames_dir = _frames_dir(strip_id)
    errors: list[str] = []
    frame_files = _validate_entries(strip.get("frames"), "frames", frames_dir, errors)
    tray_files = _validate_entries(strip.get("tray"), "tray", frames_dir, errors)
    seen: set[str] = set()
    for filename in frame_files + tray_files:
        if filename in seen:
            errors.append(f"frame file listed more than once: {filename}")
        seen.add(filename)
    return errors


def _normalize_entries(entries: Any) -> list[dict[str, Any]]:
    """Shape raw entries into the stored form, filling defaults."""
    normalized: list[dict[str, Any]] = []
    if not isinstance(entries, list):
        return normalized
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        filename = entry.get("file")
        if not isinstance(filename, str) or not filename:
            continue
        label = entry.get("label")
        hold = entry.get("hold", 1.0)
        normalized.append(
            {
                "file": filename,
                "label": str(label) if label else _default_label(filename),
                "hold": float(hold) if isinstance(hold, (int, float)) else 1.0,
            }
        )
    return normalized


# --- Store ----------------------------------------------------------------


def create_strip(title: str, board_slug: str | None = None) -> dict[str, Any]:
    """Create an empty strip record; the id derives from the title."""
    base = _slugify(title)
    strip_id = base
    suffix = 2
    while _record_path(strip_id).exists():
        strip_id = f"{base}-{suffix}"
        suffix += 1
    record: dict[str, Any] = {
        "id": strip_id,
        "title": title or strip_id,
        "board_slug": board_slug or None,
        "frames": [],
        "tray": [],
        "revision": 0,
        "updated_at": None,
    }
    return _write_record(strip_id, record)


def list_strips() -> list[dict[str, Any]]:
    """Summaries for every strip on disk, newest edit first."""
    summaries: list[dict[str, Any]] = []
    if STRIPS_DIR.exists():
        for path in sorted(STRIPS_DIR.glob("*/strip.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                continue
            if isinstance(record, dict):
                summaries.append(_summary(record))
    summaries.sort(key=lambda s: str(s.get("updated_at") or ""), reverse=True)
    return summaries


def _summary(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(record.get("id") or ""),
        "title": str(record.get("title") or ""),
        "board_slug": record.get("board_slug"),
        "frame_count": len(record.get("frames") or []),
        "tray_count": len(record.get("tray") or []),
        "revision": record.get("revision") or 0,
        "updated_at": record.get("updated_at"),
    }


def load_strip(strip_id: str) -> dict[str, Any] | None:
    """The stored record for ``strip_id``, or None."""
    if not _is_strip_id(strip_id):
        return None
    path = _record_path(strip_id)
    if not path.exists():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    return record if isinstance(record, dict) else None


def _write_record(strip_id: str, record: dict[str, Any]) -> dict[str, Any]:
    stored = dict(record)
    stored["id"] = strip_id
    stored["revision"] = int(record.get("revision") or 0) + 1
    stored["updated_at"] = datetime.now(UTC).isoformat()
    strip_dir = _strip_dir(strip_id)
    strip_dir.mkdir(parents=True, exist_ok=True)
    path = _record_path(strip_id)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(stored, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return stored


def save_strip(strip_id: str, strip: dict[str, Any]) -> dict[str, Any]:
    """Validate and store ``strip`` under ``strip_id``.

    Raises ValueError with the joined validation errors when the record
    is not storable; a bad record is refused, never repaired silently.
    """
    if not _is_strip_id(strip_id):
        raise ValueError(f"invalid strip id: {strip_id!r}")
    if load_strip(strip_id) is None:
        raise ValueError(f"unknown strip: {strip_id}")
    candidate = dict(strip)
    candidate["frames"] = _normalize_entries(strip.get("frames"))
    candidate["tray"] = _normalize_entries(strip.get("tray"))
    errors = validate_strip(candidate, strip_id)
    if errors:
        raise ValueError("; ".join(errors))
    current = load_strip(strip_id) or {}
    candidate["title"] = str(strip.get("title") or current.get("title") or strip_id)
    candidate["board_slug"] = strip.get("board_slug", current.get("board_slug"))
    candidate["revision"] = current.get("revision") or 0
    return _write_record(strip_id, candidate)


# --- Frame files ----------------------------------------------------------


def store_frame(strip_id: str, filename: str, data: bytes) -> str:
    """Store one uploaded frame image; returns its stored filename.

    The name is slugified and deduplicated, so an upload can never
    overwrite or escape the strip's own frames directory.
    """
    if not _is_strip_id(strip_id):
        raise ValueError(f"invalid strip id: {strip_id!r}")
    if load_strip(strip_id) is None:
        raise ValueError(f"unknown strip: {strip_id}")
    ext = Path(filename or "").suffix.lower()
    if ext not in _IMAGE_EXTS:
        raise ValueError(f"unsupported frame image type: {ext or '(none)'}")
    stem = _slugify(Path(filename).stem)
    frames_dir = _frames_dir(strip_id)
    frames_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{stem}{ext}"
    suffix = 2
    while (frames_dir / stored_name).exists():
        stored_name = f"{stem}-{suffix}{ext}"
        suffix += 1
    (frames_dir / stored_name).write_bytes(data)
    return stored_name


def register_uploaded_frames(strip_id: str, stored_names: list[str]) -> dict[str, Any]:
    """Attach a batch of stored frame files to the record and save it.

    The batch lands in the strip itself while the strip is empty (the
    first-run case: the frames just uploaded are the scene, in upload
    order); once the strip holds frames, uploads land in the tray,
    present but not in the order, until the owner drags them in.
    """
    record = load_strip(strip_id)
    if record is None:
        raise ValueError(f"unknown strip: {strip_id}")
    entries = [
        {"file": name, "label": _default_label(name), "hold": 1.0} for name in stored_names
    ]
    if record.get("frames"):
        record.setdefault("tray", []).extend(entries)
    else:
        record.setdefault("frames", []).extend(entries)
    return save_strip(strip_id, record)


def frame_file_path(strip_id: str, filename: str) -> Path | None:
    """The on-disk path for one frame, or None when it is not servable."""
    if not _is_strip_id(strip_id):
        return None
    if Path(filename or "").name != filename:
        return None
    if Path(filename).suffix.lower() not in _IMAGE_EXTS:
        return None
    path = _frames_dir(strip_id) / filename
    return path if path.is_file() else None


# --- Preview composite ----------------------------------------------------


def _preview_is_stale(strip_id: str) -> bool:
    preview = _preview_path(strip_id)
    if not preview.exists():
        return True
    preview_mtime = preview.stat().st_mtime
    record = _record_path(strip_id)
    if record.exists() and record.stat().st_mtime > preview_mtime:
        return True
    frames_dir = _frames_dir(strip_id)
    if frames_dir.exists():
        for frame in frames_dir.iterdir():
            if frame.is_file() and frame.stat().st_mtime > preview_mtime:
                return True
    return False


def build_preview(strip_id: str) -> Path:
    """Composite the strip's frames, in record order, into one PNG.

    This is the pipeline consuming the record: the image is built from
    the saved order at request time, so a rearrangement shows up here
    without any frame file being touched. Raises ValueError when the
    strip is unknown or holds no frames.
    """
    record = load_strip(strip_id)
    if record is None:
        raise ValueError(f"unknown strip: {strip_id}")
    frames = record.get("frames") or []
    if not frames:
        raise ValueError("strip has no frames to preview")
    preview = _preview_path(strip_id)
    if not _preview_is_stale(strip_id):
        return preview
    from PIL import Image

    tiles: list[Image.Image] = []
    for entry in frames:
        path = frame_file_path(strip_id, str(entry.get("file") or ""))
        if path is None:
            continue
        with Image.open(path) as image:
            rgb = image.convert("RGB")
        width = max(1, round(rgb.width * _PREVIEW_HEIGHT / max(1, rgb.height)))
        tiles.append(rgb.resize((width, _PREVIEW_HEIGHT)))
    if not tiles:
        raise ValueError("strip frames could not be read")
    total_width = sum(tile.width for tile in tiles) + _PREVIEW_GAP * (len(tiles) + 1)
    canvas = Image.new("RGB", (total_width, _PREVIEW_HEIGHT + 2 * _PREVIEW_GAP), _PREVIEW_BG)
    x = _PREVIEW_GAP
    for tile in tiles:
        canvas.paste(tile, (x, _PREVIEW_GAP))
        x += tile.width + _PREVIEW_GAP
    canvas.save(preview, format="PNG")
    return preview
