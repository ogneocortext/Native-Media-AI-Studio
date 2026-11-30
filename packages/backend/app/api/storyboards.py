"""Storyboard boards API: list, load, and save canonical boards.

The store lives in ``services/storyboard_boards.py``; this router is the
thin HTTP layer over it. Saved boards are runtime state under
``storage/storyboards/``; until a board is saved, GET serves the converted
seed (the repo's authored Markdown / sequences-JSON files), so the page
always has exactly one board shape to edit.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..services import storyboard_boards, storyboard_strips

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/storyboards", tags=["Storyboards"])


class SaveBoardRequest(BaseModel):
    """Body for saving a board: the full board object as edited."""

    board: dict[str, Any]


class CreateStripRequest(BaseModel):
    """Body for creating a frame strip: a title, optionally its board."""

    title: str
    board_slug: str | None = None


class SaveStripRequest(BaseModel):
    """Body for saving a frame strip: the full strip record as edited."""

    strip: dict[str, Any]


# --- Frame strips ---------------------------------------------------------
# Declared before the /{slug} board routes so "strips" is never captured
# as a board slug. Strips are owner-authored records in private runtime
# storage (services/storyboard_strips.py); frame serving is by explicit
# strip id + filename from the owner's own record.


@router.get("/strips")
async def list_strips() -> dict[str, Any]:
    """Summaries for every frame strip."""
    return {"strips": storyboard_strips.list_strips()}


@router.post("/strips")
async def create_strip(request: CreateStripRequest) -> dict[str, Any]:
    """Create an empty frame strip and return its record."""
    return storyboard_strips.create_strip(request.title, request.board_slug)


@router.get("/strips/{strip_id}")
async def get_strip(strip_id: str) -> dict[str, Any]:
    """One strip record; 404 when the id is unknown."""
    strip = storyboard_strips.load_strip(strip_id)
    if strip is None:
        raise HTTPException(status_code=404, detail=f"unknown strip: {strip_id}")
    return strip


@router.put("/strips/{strip_id}")
async def save_strip(strip_id: str, request: SaveStripRequest) -> dict[str, Any]:
    """Validate and store a strip record; 400 with the validation errors."""
    try:
        stored = storyboard_strips.save_strip(strip_id, request.strip)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"success": True, "strip": stored}


@router.post("/strips/{strip_id}/frames")
async def upload_strip_frames(
    strip_id: str, files: list[UploadFile] = File(...)
) -> dict[str, Any]:
    """Store uploaded frame images and attach them to the strip record."""
    if storyboard_strips.load_strip(strip_id) is None:
        raise HTTPException(status_code=404, detail=f"unknown strip: {strip_id}")
    try:
        stored_names = []
        for upload in files:
            data = await upload.read()
            stored_names.append(
                storyboard_strips.store_frame(strip_id, upload.filename or "", data)
            )
        record = storyboard_strips.register_uploaded_frames(strip_id, stored_names)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"success": True, "strip": record}


@router.get("/strips/{strip_id}/frame/{filename}")
async def get_strip_frame(strip_id: str, filename: str) -> FileResponse:
    """Serve one frame image from a strip's own frames directory."""
    path = storyboard_strips.frame_file_path(strip_id, filename)
    if path is None:
        raise HTTPException(status_code=404, detail="frame not found")
    return FileResponse(path)


@router.get("/strips/{strip_id}/preview")
async def get_strip_preview(strip_id: str) -> FileResponse:
    """The preview composite, built from the saved record's frame order."""
    try:
        path = storyboard_strips.build_preview(strip_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/png")


@router.get("")
async def list_storyboards() -> dict[str, Any]:
    """Summaries for every known board (saved boards shadow their seeds)."""
    return {"boards": storyboard_boards.list_boards()}


@router.get("/{slug}")
async def get_storyboard(slug: str) -> dict[str, Any]:
    """One board in canonical shape; 404 when the slug is unknown."""
    board = storyboard_boards.load_board(slug)
    if board is None:
        raise HTTPException(status_code=404, detail=f"unknown storyboard: {slug}")
    return board


@router.put("/{slug}")
async def save_storyboard(slug: str, request: SaveBoardRequest) -> dict[str, Any]:
    """Validate and store a board; 400 with the validation errors."""
    try:
        stored = storyboard_boards.save_board(slug, request.board)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "success": True,
        "slug": slug,
        "scene_count": len(stored.get("scenes") or []),
        "board": stored,
    }
