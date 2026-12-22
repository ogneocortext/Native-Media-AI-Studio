"""
Media Library Repository -- favorites, collections, tags, trash.

Extracted from packages/backend/app/core/database.py (was 4121 lines).
"""

from __future__ import annotations

import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .connection import get_db


def toggle_media_favorite(relative_path: str) -> bool:
    """Toggle favorite status for a media item. Returns new status."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM media_favorites WHERE relative_path = ?",
            (relative_path,),
        ).fetchone()
        if row:
            conn.execute(
                "DELETE FROM media_favorites WHERE relative_path = ?",
                (relative_path,),
            )
            return False
        conn.execute(
            "INSERT INTO media_favorites (relative_path) VALUES (?)",
            (relative_path,),
        )
        return True


def is_media_favorite(relative_path: str) -> bool:
    """Return True if the item is favorited."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM media_favorites WHERE relative_path = ?",
            (relative_path,),
        ).fetchone()
        return row is not None


def list_media_favorites(limit: int = 200) -> list[str]:
    """Return favorited relative_paths, newest first."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT relative_path FROM media_favorites ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [r["relative_path"] for r in rows]


def create_collection(name: str, cover_path: str | None = None) -> dict:
    """Create a collection and return its stored record."""
    collection_id = str(uuid.uuid4())
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO media_collections (id, name, cover_path, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (collection_id, name, cover_path, now, now),
        )
        row = conn.execute(
            "SELECT * FROM media_collections WHERE id = ?", (collection_id,)
        ).fetchone()
    return _collection_row_to_dict(row)


def list_collections() -> list[dict]:
    """List all collections, newest first."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM media_collections ORDER BY updated_at DESC").fetchall()
        return [_collection_row_to_dict(r) for r in rows]


def get_collection(collection_id: str) -> dict | None:
    """Get one collection by ID."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM media_collections WHERE id = ?", (collection_id,)
        ).fetchone()
        return _collection_row_to_dict(row) if row else None


def update_collection(
    collection_id: str, name: str | None = None, cover_path: str | None = None
) -> bool:
    """Update a collection's name and/or cover. Returns True if updated."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM media_collections WHERE id = ?", (collection_id,)
        ).fetchone()
        if not row:
            return False
        fields = []
        params: list[Any] = []
        if name is not None:
            fields.append("name = ?")
            params.append(name)
        if cover_path is not None:
            fields.append("cover_path = ?")
            params.append(cover_path)
        fields.append("updated_at = ?")
        params.extend((datetime.now().isoformat(), collection_id))
        conn.execute(
            f"UPDATE media_collections SET {', '.join(fields)} WHERE id = ?",
            params,
        )
        return True


def delete_collection(collection_id: str) -> bool:
    """Delete a collection (items are NOT deleted). Returns True if removed."""
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM media_collections WHERE id = ?", (collection_id,))
        return cursor.rowcount > 0


def add_item_to_collection(collection_id: str, relative_path: str) -> bool:
    """Add a media item to a collection. Returns True if added (new membership)."""
    with get_db() as conn:
        existing = conn.execute(
            "SELECT 1 FROM media_collection_items WHERE collection_id = ? AND relative_path = ?",
            (collection_id, relative_path),
        ).fetchone()
        if existing:
            return False
        conn.execute(
            """
            INSERT INTO media_collection_items (collection_id, relative_path)
            VALUES (?, ?)
            """,
            (collection_id, relative_path),
        )
        conn.execute(
            "UPDATE media_collections SET updated_at = ? WHERE id = ?",
            (datetime.now().isoformat(), collection_id),
        )
        return True


def remove_item_from_collection(collection_id: str, relative_path: str) -> bool:
    """Remove a media item from a collection. Returns True if removed."""
    with get_db() as conn:
        cursor = conn.execute(
            "DELETE FROM media_collection_items WHERE collection_id = ? AND relative_path = ?",
            (collection_id, relative_path),
        )
        if cursor.rowcount:
            conn.execute(
                "UPDATE media_collections SET updated_at = ? WHERE id = ?",
                (datetime.now().isoformat(), collection_id),
            )
            return True
        return False


def get_items_in_collection(collection_id: str) -> list[str]:
    """Return relative_paths in a collection, newest added first."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT relative_path FROM media_collection_items "
            "WHERE collection_id = ? ORDER BY added_at DESC",
            (collection_id,),
        ).fetchall()
        return [r["relative_path"] for r in rows]


def get_collections_for_item(relative_path: str) -> list[dict]:
    """Return collections containing the given item."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT c.* FROM media_collections c
            JOIN media_collection_items i ON i.collection_id = c.id
            WHERE i.relative_path = ?
            ORDER BY c.updated_at DESC
            """,
            (relative_path,),
        ).fetchall()
        return [_collection_row_to_dict(r) for r in rows]


def get_all_item_collections() -> dict[str, list[dict]]:
    """Return {relative_path: [collection,...]} for every organized item."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT i.relative_path, c.* FROM media_collections c
            JOIN media_collection_items i ON i.collection_id = c.id
            ORDER BY c.updated_at DESC
            """
        ).fetchall()
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["relative_path"], []).append(_collection_row_to_dict(r))
    return out


def create_tag(name: str, color: str = "#8b5cf6") -> dict:
    """Create a tag. Raises if name already exists (caller should catch)."""
    tag_id = str(uuid.uuid4())
    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO media_tags (id, name, color, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (tag_id, name, color, now),
        )
        row = conn.execute("SELECT * FROM media_tags WHERE id = ?", (tag_id,)).fetchone()
    return _tag_row_to_dict(row)


def get_or_create_tag(name: str, color: str = "#8b5cf6") -> dict:
    """Return existing tag or create it."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM media_tags WHERE name = ?", (name,)).fetchone()
        if row:
            return _tag_row_to_dict(row)
        tag_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        conn.execute(
            """
            INSERT INTO media_tags (id, name, color, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (tag_id, name, color, now),
        )
        row = conn.execute("SELECT * FROM media_tags WHERE id = ?", (tag_id,)).fetchone()
    return _tag_row_to_dict(row)


def list_tags() -> list[dict]:
    """List all tags, most recently created first."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM media_tags ORDER BY created_at DESC").fetchall()
        return [_tag_row_to_dict(r) for r in rows]


def add_tag_to_item(relative_path: str, tag_id: str) -> bool:
    """Assign a tag to a media item. Returns True if newly added."""
    with get_db() as conn:
        existing = conn.execute(
            "SELECT 1 FROM media_item_tags WHERE relative_path = ? AND tag_id = ?",
            (relative_path, tag_id),
        ).fetchone()
        if existing:
            return False
        conn.execute(
            "INSERT INTO media_item_tags (relative_path, tag_id) VALUES (?, ?)",
            (relative_path, tag_id),
        )
        return True


def remove_tag_from_item(relative_path: str, tag_id: str) -> bool:
    """Remove a tag from a media item. Returns True if removed."""
    with get_db() as conn:
        cursor = conn.execute(
            "DELETE FROM media_item_tags WHERE relative_path = ? AND tag_id = ?",
            (relative_path, tag_id),
        )
        return cursor.rowcount > 0


def set_item_tags(relative_path: str, tag_ids: list[str]) -> None:
    """Replace an item's tags with exactly the given tag IDs."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM media_item_tags WHERE relative_path = ?",
            (relative_path,),
        )
        for tag_id in tag_ids:
            conn.execute(
                "INSERT OR IGNORE INTO media_item_tags (relative_path, tag_id) VALUES (?, ?)",
                (relative_path, tag_id),
            )


def get_tags_for_item(relative_path: str) -> list[dict]:
    """Return tags assigned to a media item."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT t.* FROM media_tags t
            JOIN media_item_tags i ON i.tag_id = t.id
            WHERE i.relative_path = ?
            ORDER BY t.name
            """,
            (relative_path,),
        ).fetchall()
        return [_tag_row_to_dict(r) for r in rows]


def get_items_with_tag(tag_id: str) -> list[str]:
    """Return relative_paths tagged with the given tag."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT relative_path FROM media_item_tags WHERE tag_id = ?",
            (tag_id,),
        ).fetchall()
        return [r["relative_path"] for r in rows]


def get_all_item_tags() -> dict[str, list[dict]]:
    """Return {relative_path: [tag,...]} for every tagged item."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT i.relative_path, t.* FROM media_tags t
            JOIN media_item_tags i ON i.tag_id = t.id
            ORDER BY t.name
            """
        ).fetchall()
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["relative_path"], []).append(_tag_row_to_dict(r))
    return out


# ---------------------------------------------------------------------------
# Trash file operations (T-PLT-175)
#
# Trash is physical, not bookkeeping: a trashed item's file lives under
# ``<output_dir>/trash/<relative_path>`` (a scanner-excluded dir), restore
# moves it back, and purge deletes it. Rows written before T-PLT-175 never
# moved their file; every operation below therefore checks both the trash
# location and the live location, so legacy rows behave correctly too.
# ---------------------------------------------------------------------------


def _output_base() -> Path:
    from .config import config

    return Path(config.output_dir).resolve()


def _join_under(base: Path, relative_path: str) -> Path | None:
    """Join ``relative_path`` under ``base``; None on a lexical escape.

    Deliberately does NOT resolve links in the tail. ``resolve_within``
    resolves the whole path, so a library subdir that is a junction to a
    folder outside output/ (the owner's video-editor tree) fails its
    containment check even though the scanner lists the files there --
    the trash mover then saw "no source" and recorded deletes that moved
    nothing (T-PLT-200). Lexical containment keeps the traversal guard
    (no absolute paths, no ``..`` escapes) while the OS follows the
    owner's own links during the file operation itself.
    """
    rel = Path(str(relative_path).replace("\\", "/"))
    if rel.is_absolute() or ".." in rel.parts:
        return None
    base_resolved = base.resolve()
    full = Path(os.path.normpath(base_resolved / rel))
    if full != base_resolved and base_resolved not in full.parents:
        return None
    return full


def _live_file(relative_path: str) -> Path | None:
    """The item's file at its library location, or None on a bad path."""
    if relative_path.startswith("trash/"):
        return None
    return _join_under(_output_base(), relative_path)


def _trash_file(relative_path: str) -> Path | None:
    """Where a trashed item's file is parked, or None on a bad path."""
    return _join_under(_output_base() / "trash", relative_path)


# Sidecar pairing is pure path manipulation (no API concerns), so it lives
# in core. The API-layer outputs scanner imports these from here, which keeps
# core free of api-layer imports and avoids a core -> api import cycle
# (see check-import-cycles.py).
_SIDECAR_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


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


def _relocate(src: Path, dst: Path) -> None:
    """Move ``src`` to ``dst`` with its sidecars; an existing ``dst`` goes."""
    pairs = [(src, dst)]
    pairs.extend((old, new) for old, new in _sidecar_rename_pairs(src, dst) if old != src)
    for old, new in pairs:
        if not old.exists() or not old.is_file():
            continue
        new.parent.mkdir(parents=True, exist_ok=True)
        if new.exists():
            new.unlink()
        shutil.move(str(old), str(new))


def _delete_file_and_sidecars(full_path: Path) -> None:
    """Unlink a media file and its sidecars (best effort per sidecar)."""
    for cand in [full_path, *_sidecar_candidates(full_path)]:
        try:
            if cand.exists() and cand.is_file():
                cand.unlink()
        except OSError:
            pass


def _delete_item_files(relative_path: str) -> None:
    """Delete a trashed item's file wherever it currently sits.

    Checks the trash location first, then the live location (legacy rows).
    A generated image (``images/NativeMediaAI_*``) also loses its source
    copy in the ComfyUI output tree: the output sync would otherwise copy
    it straight back into the library, and purge would not be final.
    """
    for candidate in (_trash_file(relative_path), _live_file(relative_path)):
        if candidate is not None and candidate.exists() and candidate.is_file():
            _delete_file_and_sidecars(candidate)
            break
    if relative_path.startswith("images/"):
        name = Path(relative_path).name
        if name.startswith("NativeMediaAI_"):
            _delete_comfyui_output_copy(name)


def _delete_comfyui_output_copy(name: str) -> None:
    """Delete a generated image's source copy in the ComfyUI output tree.

    A generated image (``images/NativeMediaAI_*``) also loses its source
    copy in the ComfyUI output tree: the output sync would otherwise copy
    it straight back into the library, and purge would not be final.
    All errors are swallowed so a missing output tree never blocks trash.
    """
    from .paths import comfyui_output_dir

    try:
        src_dir = comfyui_output_dir()
        if not src_dir.exists():
            return
        for src in src_dir.rglob(name):
            if src.is_file():
                try:
                    src.unlink()
                except OSError:
                    pass
    except Exception:
        pass


def trashed_paths() -> set[str]:
    """Every relative_path currently in the trash (the output sync's skip set)."""
    with get_db() as conn:
        rows = conn.execute("SELECT relative_path FROM media_trash").fetchall()
        return {r["relative_path"] for r in rows}


def move_to_trash(relative_path: str, file_type: str, retention_days: int = 30) -> bool:
    """Move a media item to trash: its file is parked under output/trash/.

    Returns True once the trash record is written. A missing file (a row
    for an item whose file already vanished) still records, as before.
    """
    src = _live_file(relative_path)
    dst = _trash_file(relative_path)
    if src is not None and dst is not None and src.exists() and src.is_file():
        try:
            _relocate(src, dst)
        except OSError:
            return False
        if src.exists():
            # The move did not happen (the source sits somewhere the OS
            # would not move it from). Fail loudly: a trash record for a
            # file still sitting in the library is a delete that lies.
            return False
    now = datetime.now()
    expires_at = (now.timestamp() + retention_days * 86400) * 1000
    expires_iso = datetime.fromtimestamp(expires_at / 1000).isoformat()
    with get_db() as conn:
        existing = conn.execute(
            "SELECT 1 FROM media_trash WHERE relative_path = ?",
            (relative_path,),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE media_trash SET deleted_at = ?, expires_at = ? WHERE relative_path = ?",
                (now.isoformat(), expires_iso, relative_path),
            )
            return True
        conn.execute(
            """
            INSERT INTO media_trash (relative_path, file_type, deleted_at, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (relative_path, file_type, now.isoformat(), expires_iso),
        )
        return True


def list_trash() -> list[dict]:
    """Return trashed items, newest deleted first."""
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM media_trash ORDER BY deleted_at DESC").fetchall()
        return [_trash_row_to_dict(r) for r in rows]


def restore_from_trash(relative_path: str) -> bool:
    """Return a trashed item: its file moves back to the library location.

    Returns False when the item is not in trash, or when a different file
    now sits at the library location (restoring would overwrite it).
    Legacy rows (file never moved) simply lose their record.
    """
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM media_trash WHERE relative_path = ?", (relative_path,)
        ).fetchone()
    if row is None:
        return False
    src = _trash_file(relative_path)
    dst = _live_file(relative_path)
    if src is not None and dst is not None and src.exists() and src.is_file():
        if dst.exists():
            return False
        try:
            _relocate(src, dst)
        except OSError:
            return False
        if src.exists():
            return False
    with get_db() as conn:
        conn.execute("DELETE FROM media_trash WHERE relative_path = ?", (relative_path,))
    return True


def purge_from_trash(relative_path: str) -> bool:
    """Permanently delete a trashed item: its file is unlinked, then the
    record is dropped. Returns False when the item is not in trash."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM media_trash WHERE relative_path = ?", (relative_path,)
        ).fetchone()
    if row is None:
        return False
    _delete_item_files(relative_path)
    with get_db() as conn:
        conn.execute("DELETE FROM media_trash WHERE relative_path = ?", (relative_path,))
    return True


def empty_trash() -> int:
    """Purge every trashed item, files included. Returns count removed."""
    paths = trashed_paths()
    for relative_path in paths:
        _delete_item_files(relative_path)
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM media_trash")
        return int(cursor.rowcount or 0)


def purge_expired_trash() -> int:
    """Purge trash records whose retention period has expired.

    Returns the count removed. Honors the 30-day (or configured) retention:
    once ``expires_at`` is reached the item's file is deleted along with
    its record (T-PLT-175: expiry is a real purge, not just bookkeeping).
    """
    now = datetime.now().isoformat()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT relative_path FROM media_trash WHERE expires_at <= ?", (now,)
        ).fetchall()
    for row in rows:
        _delete_item_files(row["relative_path"])
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM media_trash WHERE expires_at <= ?", (now,))
        return int(cursor.rowcount or 0)


def _collection_row_to_dict(row: Any) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "cover_path": row["cover_path"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _tag_row_to_dict(row: Any) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "color": row["color"],
        "created_at": row["created_at"],
    }


def _trash_row_to_dict(row: Any) -> dict:
    return {
        "relative_path": row["relative_path"],
        "file_type": row["file_type"],
        "deleted_at": row["deleted_at"],
        "expires_at": row["expires_at"],
    }
