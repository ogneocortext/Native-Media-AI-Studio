"""
Media Library organization API routes.

Layers user organization (favorites, collections, tags, soft-delete trash) on
top of the file-system media library served by ``/api/outputs``. All state is
keyed by ``relative_path`` (the canonical library identifier returned by
``GET /api/outputs``) and persisted in SQLite, so organization survives
rescans and never moves or copies files.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..api.outputs import get_file_type
from ..core.database import (
    add_item_to_collection,
    add_tag_to_item,
    create_collection,
    delete_collection,
    empty_trash,
    get_all_item_collections,
    get_all_item_tags,
    get_collection,
    get_collections_for_item,
    get_items_in_collection,
    get_items_with_tag,
    get_or_create_tag,
    get_tags_for_item,
    is_media_favorite,
    list_collections,
    list_media_favorites,
    list_tags,
    list_trash,
    move_to_trash,
    purge_expired_trash,
    purge_from_trash,
    remove_item_from_collection,
    remove_tag_from_item,
    restore_from_trash,
    set_item_tags,
    toggle_media_favorite,
    update_collection,
)
from ..core.media import _join_under, _output_base
from ..core.nsfw import NSFW_TAG_NAME, gate_enabled, hidden_paths

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/media-library", tags=["Media Library"])

# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------


class FavoriteToggleResponse(BaseModel):
    relative_path: str
    favorited: bool


class CollectionBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    cover_path: str | None = None


class CollectionResponse(BaseModel):
    id: str
    name: str
    cover_path: str | None = None
    created_at: str
    updated_at: str


class CollectionDetailResponse(CollectionResponse):
    item_count: int = 0


class CollectionItemAction(BaseModel):
    relative_path: str


class CollectionItemsResponse(BaseModel):
    items: list[str]
    hidden_count: int = 0


class TagBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    color: str = Field(default="#8b5cf6", pattern=r"^#[0-9a-fA-F]{6}$")


class TagResponse(BaseModel):
    id: str
    name: str
    color: str
    created_at: str


class TagItemAction(BaseModel):
    relative_path: str


class ItemTagsResponse(BaseModel):
    relative_path: str
    tags: list[TagResponse] = []


class ItemOrganizationResponse(BaseModel):
    """Bulk item -> tags/collections maps so the library can render
    badges and filters without one request per file."""

    tags: dict[str, list[TagResponse]] = {}
    collections: dict[str, list[CollectionResponse]] = {}


class BulkTagsRequest(BaseModel):
    relative_paths: list[str]
    tag_ids: list[str]


class BulkAddTagRequest(BaseModel):
    tag_id: str
    relative_paths: list[str] = Field(..., min_length=1)


class BulkAddTagResponse(BaseModel):
    tag_id: str
    added_count: int
    requested_count: int


class TrashItemResponse(BaseModel):
    relative_path: str
    file_type: str
    deleted_at: str
    expires_at: str


class TrashRestoreResponse(BaseModel):
    relative_path: str
    restored: bool


class TrashEmptyResponse(BaseModel):
    removed: int


# ---------------------------------------------------------------------------
# Favorites
# ---------------------------------------------------------------------------


def _visible_paths(paths: list[str]) -> list[str]:
    """Drop NSFW-flagged paths while the show_nsfw gate is off.

    These endpoints return library identifiers rather than media bytes, but a
    relative path is still the item's address: leaving flagged ones in the map
    would name media the gate is meant to keep off the client entirely.
    """
    hidden = hidden_paths()
    if not hidden:
        return paths
    return [p for p in paths if p not in hidden]


@router.get("/favorites", response_model=list[str])
async def list_favorites(limit: int = Query(200, ge=1, le=1000)) -> list[str]:
    """Return favorited relative_paths, newest first."""
    return _visible_paths(list_media_favorites(limit=limit))


@router.get("/favorites/{relative_path:path}/status", response_model=dict)
async def favorite_status(
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> dict:
    """Return whether the item is favorited."""
    return {"relative_path": relative_path, "favorited": is_media_favorite(relative_path)}


@router.post("/favorites/{relative_path:path}", response_model=FavoriteToggleResponse)
async def toggle_favorite(
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> FavoriteToggleResponse:
    """Toggle favorite status; returns the new status."""
    favorited = toggle_media_favorite(relative_path)
    return FavoriteToggleResponse(relative_path=relative_path, favorited=favorited)


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------


@router.get("/collections", response_model=list[CollectionResponse])
async def list_collections_endpoint() -> list[CollectionResponse]:
    """List all collections, newest first."""
    return [CollectionResponse(**c) for c in list_collections()]


@router.post("/collections", response_model=CollectionResponse, status_code=201)
async def create_collection_endpoint(body: CollectionBase) -> CollectionResponse:
    """Create a new collection."""
    created = create_collection(body.name, body.cover_path)
    return CollectionResponse(**created)


@router.get("/collections/{collection_id}", response_model=CollectionDetailResponse)
async def get_collection_endpoint(
    collection_id: str = PathParam(..., description="Collection ID"),
) -> CollectionDetailResponse:
    """Get one collection with its item count."""
    collection = get_collection(collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found")
    items = get_items_in_collection(collection_id)
    return CollectionDetailResponse(**collection, item_count=len(items))


@router.put("/collections/{collection_id}", response_model=CollectionResponse)
async def update_collection_endpoint(
    body: CollectionBase,
    collection_id: str = PathParam(..., description="Collection ID"),
) -> CollectionResponse:
    """Rename a collection and/or set its cover."""
    ok = update_collection(
        collection_id,
        name=body.name,
        cover_path=body.cover_path,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Collection not found")
    updated = get_collection(collection_id)
    return CollectionResponse(**updated)


@router.delete("/collections/{collection_id}", status_code=204)
async def delete_collection_endpoint(
    collection_id: str = PathParam(..., description="Collection ID"),
) -> None:
    """Delete a collection. Member items are untouched."""
    if not delete_collection(collection_id):
        raise HTTPException(status_code=404, detail="Collection not found")


@router.get("/collections/{collection_id}/items", response_model=CollectionItemsResponse)
async def list_collection_items(
    collection_id: str = PathParam(..., description="Collection ID"),
) -> CollectionItemsResponse:
    """Return a collection's visible relative_paths, newest added first.

    Members flagged NSFW are excluded from ``items`` — the gate's standing
    rule for general surfaces — but the exclusion is reported in
    ``hidden_count`` so a collection never silently looks emptier than it
    is. The flagged members themselves live in the dedicated NSFW section;
    their paths are never returned here.
    """
    if not get_collection(collection_id):
        raise HTTPException(status_code=404, detail="Collection not found")
    all_items = get_items_in_collection(collection_id)
    visible = _visible_paths(all_items)
    return CollectionItemsResponse(items=visible, hidden_count=len(all_items) - len(visible))


@router.post("/collections/{collection_id}/items", status_code=204)
async def add_collection_item(
    body: CollectionItemAction,
    collection_id: str = PathParam(..., description="Collection ID"),
) -> None:
    """Add a media item to a collection."""
    if not get_collection(collection_id):
        raise HTTPException(status_code=404, detail="Collection not found")
    add_item_to_collection(collection_id, body.relative_path)


@router.delete("/collections/{collection_id}/items/{relative_path:path}", status_code=204)
async def remove_collection_item(
    collection_id: str = PathParam(..., description="Collection ID"),
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> None:
    """Remove a media item from a collection."""
    if not get_collection(collection_id):
        raise HTTPException(status_code=404, detail="Collection not found")
    remove_item_from_collection(collection_id, relative_path)


@router.get("/items/{relative_path:path}/collections", response_model=list[CollectionResponse])
async def list_item_collections(
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> list[CollectionResponse]:
    """Return collections containing the given item."""
    return [CollectionResponse(**c) for c in get_collections_for_item(relative_path)]


@router.get("/items/organization", response_model=ItemOrganizationResponse)
async def item_organization() -> ItemOrganizationResponse:
    """Return every item's tags and collections in two bulk maps."""
    hidden = hidden_paths()
    tags = get_all_item_tags()
    collections = get_all_item_collections()
    if hidden:
        tags = {path: t for path, t in tags.items() if path not in hidden}
        collections = {path: c for path, c in collections.items() if path not in hidden}
    return ItemOrganizationResponse(
        tags={path: [TagResponse(**t) for t in item_tags] for path, item_tags in tags.items()},
        collections={
            path: [CollectionResponse(**c) for c in colls] for path, colls in collections.items()
        },
    )


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------


@router.get("/tags", response_model=list[TagResponse])
async def list_tags_endpoint() -> list[TagResponse]:
    """List all tags, most recently created first.

    The ``nsfw`` tag is withheld while the gate is off: it exists only to mark
    items that are themselves withheld, so offering it as a filter chip would
    advertise the hidden section on a general surface. Flagged items keep the
    tag server-side -- only this listing hides it.
    """
    tags = list_tags()
    if not gate_enabled():
        tags = [t for t in tags if t["name"].lower() != NSFW_TAG_NAME]
    return [TagResponse(**t) for t in tags]


@router.post("/tags", response_model=TagResponse, status_code=201)
async def create_tag_endpoint(body: TagBase) -> TagResponse:
    """Create a tag (idempotent by name)."""
    created = get_or_create_tag(body.name, body.color)
    return TagResponse(**created)


@router.post("/items/bulk/tags", response_model=BulkAddTagResponse)
async def bulk_add_item_tag(body: BulkAddTagRequest) -> BulkAddTagResponse:
    """Assign one tag to many items in a single call.

    Backs the library bulk bar: the owner selects a page of items, types a
    tag name, and every selected item gets it, instead of opening each
    item's inspector. Items that already carry the tag are skipped, so a
    repeat call adds nothing. The ``nsfw`` tag is refused here on purpose
    (D79): it is a visibility flag the owner sets one item at a time in
    the inspector, never a bulk category.
    """
    tag = next((t for t in list_tags() if t["id"] == body.tag_id), None)
    if tag is None:
        raise HTTPException(status_code=404, detail="Tag not found")
    if tag["name"].lower() == NSFW_TAG_NAME:
        raise HTTPException(
            status_code=400,
            detail="The nsfw tag is a per-item visibility flag; set it from the inspector",
        )
    added = sum(1 for path in body.relative_paths if add_tag_to_item(path, body.tag_id))
    return BulkAddTagResponse(
        tag_id=body.tag_id, added_count=added, requested_count=len(body.relative_paths)
    )


@router.get("/tags/{tag_id}/items", response_model=list[str])
async def list_tag_items(
    tag_id: str = PathParam(..., description="Tag ID"),
) -> list[str]:
    """Return relative_paths tagged with the given tag."""
    return _visible_paths(get_items_with_tag(tag_id))


@router.get("/items/{relative_path:path}/tags", response_model=ItemTagsResponse)
async def list_item_tags(
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> ItemTagsResponse:
    """Return tags assigned to a media item."""
    tags = get_tags_for_item(relative_path)
    return ItemTagsResponse(relative_path=relative_path, tags=[TagResponse(**t) for t in tags])


@router.post("/items/{relative_path:path}/tags/{tag_id}", status_code=204)
async def add_item_tag(
    tag_id: str = PathParam(..., description="Tag ID"),
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> None:
    """Assign a tag to a media item."""
    add_tag_to_item(relative_path, tag_id)


@router.delete("/items/{relative_path:path}/tags/{tag_id}", status_code=204)
async def remove_item_tag(
    tag_id: str = PathParam(..., description="Tag ID"),
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> None:
    """Remove a tag from a media item."""
    remove_tag_from_item(relative_path, tag_id)


@router.put("/items/{relative_path:path}/tags", response_model=ItemTagsResponse)
async def set_item_tags_endpoint(
    body: BulkTagsRequest,
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> ItemTagsResponse:
    """Replace an item's tags with exactly the given tag IDs."""
    set_item_tags(relative_path, body.tag_ids)
    tags = get_tags_for_item(relative_path)
    return ItemTagsResponse(relative_path=relative_path, tags=[TagResponse(**t) for t in tags])


# ---------------------------------------------------------------------------
# Trash (soft delete)
# ---------------------------------------------------------------------------


@router.post("/trash", response_model=TrashItemResponse, status_code=201)
async def move_item_to_trash(
    body: CollectionItemAction,
    retention_days: int = Query(30, ge=1, le=365),
) -> TrashItemResponse:
    """Move a media item into the trash (its file is parked under
    output/trash/ until restored or purged)."""
    file_type = get_file_type(body.relative_path)
    ok = move_to_trash(body.relative_path, file_type, retention_days=retention_days)
    if not ok:
        raise HTTPException(status_code=400, detail="Could not trash item")
    item = next((t for t in list_trash() if t["relative_path"] == body.relative_path), None)
    return (
        TrashItemResponse(**item)
        if item
        else TrashItemResponse(
            relative_path=body.relative_path,
            file_type=file_type,
            deleted_at=datetime.now(UTC).isoformat(),
            expires_at=(datetime.now(UTC) + timedelta(days=retention_days)).isoformat(),
        )
    )


@router.get("/trash", response_model=list[TrashItemResponse])
async def list_trash_endpoint() -> list[TrashItemResponse]:
    """Return trashed items, newest deleted first.

    Expired records (past their retention window) are purged on read so the
    30-day retention is honored without a background job.
    """
    purge_expired_trash()
    hidden = hidden_paths()
    items = list_trash()
    if hidden:
        items = [t for t in items if t["relative_path"] not in hidden]
    return [TrashItemResponse(**t) for t in items]


@router.post("/trash/purge-expired", response_model=TrashEmptyResponse)
async def purge_expired_trash_endpoint() -> TrashEmptyResponse:
    """Purge every trash record whose retention period has expired."""
    removed = purge_expired_trash()
    return TrashEmptyResponse(removed=removed)


@router.post("/trash/{relative_path:path}/restore", response_model=TrashRestoreResponse)
async def restore_item(
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> TrashRestoreResponse:
    """Return a trashed item: its file moves back to the library."""
    restored = restore_from_trash(relative_path)
    return TrashRestoreResponse(relative_path=relative_path, restored=restored)


@router.delete("/trash/{relative_path:path}", status_code=204)
async def purge_item(
    relative_path: str = PathParam(..., description="Library relative_path"),
) -> None:
    """Permanently delete a trashed item, file included."""
    if not purge_from_trash(relative_path):
        raise HTTPException(status_code=404, detail="Item not in trash")


@router.delete("/trash", response_model=TrashEmptyResponse)
async def empty_trash_endpoint() -> TrashEmptyResponse:
    """Purge every trashed item, files included."""
    removed = empty_trash()
    return TrashEmptyResponse(removed=removed)


# ---------------------------------------------------------------------------
# Thumbnails
#
# Image cards used to load the full original file, so scrolling the grid
# decoded multi-megabyte PNGs for every card — the library's scroll jank.
# This endpoint serves a downscaled JPEG, generated once with Pillow and
# cached under ``<output>/thumbnails/`` (a scanner-excluded directory, so
# thumbnails never appear as library items). The frontend falls back to
# the original file whenever a thumbnail cannot be produced.
# ---------------------------------------------------------------------------

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def _thumbnail_source(relative_path: str) -> Path | None:
    if relative_path.startswith("comfyui/"):
        from ..core.paths import comfyui_output_dir

        return _join_under(comfyui_output_dir().resolve(), relative_path[len("comfyui/") :])
    return _join_under(_output_base(), relative_path)


def _cached_thumbnail(source: Path, width: int) -> Path | None:
    """Downscaled JPEG for ``source``, cached by path + mtime + size + width.

    Returns the source itself when it is already within ``width`` on both
    axes, and None when the image cannot be read.
    """
    try:
        stat = source.stat()
    except OSError:
        return None
    key = hashlib.sha1(f"{source}|{stat.st_mtime_ns}|{stat.st_size}|{width}".encode()).hexdigest()
    cache_path = _output_base() / "thumbnails" / f"{key}.jpg"
    if cache_path.exists():
        return cache_path
    try:
        from PIL import Image, ImageOps

        with Image.open(source) as img:
            img = ImageOps.exif_transpose(img)
            if img.width <= width and img.height <= width:
                return source
            img.thumbnail((width, width))
            if img.mode in ("RGBA", "LA") or "transparency" in img.info:
                # JPEG has no alpha; composite over the dark tile the
                # cards render on instead of convert("RGB") dropping
                # alpha and leaving the hidden RGB showing through.
                rgba = img.convert("RGBA")
                background = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
                img = Image.alpha_composite(background, rgba).convert("RGB")
            elif img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            # A first scroll fires many thumbnail requests at once, and
            # two can target the same image. Write to a per-thread temp
            # file and rename, so no reader ever sees a half-written
            # JPEG and concurrent writers cannot corrupt each other.
            tmp_path = cache_path.with_name(
                f"{cache_path.stem}.{os.getpid()}.{threading.get_ident()}.tmp.jpg"
            )
            try:
                img.save(tmp_path, "JPEG", quality=82)
                os.replace(tmp_path, cache_path)
            finally:
                tmp_path.unlink(missing_ok=True)
    except Exception:
        logger.debug("thumbnail generation failed for %s", source, exc_info=True)
        return None
    return cache_path


@router.get("/thumbnail/{relative_path:path}")
async def get_thumbnail(
    relative_path: str = PathParam(..., description="Library relative_path"),
    width: int = Query(480, ge=64, le=1024),
) -> FileResponse:
    """Serve a downscaled copy of an image for grid/list previews."""
    if relative_path in hidden_paths():
        raise HTTPException(status_code=404, detail="Not found")
    if Path(relative_path).suffix.lower() not in _IMAGE_SUFFIXES:
        raise HTTPException(status_code=404, detail="Not an image")
    source = _thumbnail_source(relative_path)
    if source is None or not source.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    # Pillow decode/resize is CPU work; keep it off the event loop so a
    # grid full of first-view thumbnails cannot stall every other
    # request the backend is serving.
    thumb = await asyncio.to_thread(_cached_thumbnail, source, width)
    if thumb is None:
        raise HTTPException(status_code=404, detail="Thumbnail unavailable")
    return FileResponse(thumb, headers={"Cache-Control": "private, max-age=86400"})
