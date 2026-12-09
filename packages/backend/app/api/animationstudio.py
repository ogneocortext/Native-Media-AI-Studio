"""
Animation Studio API routes.
Handles Theatre.js animation clip creation and timeline management.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/animationstudio", tags=["Animation Studio"])


class KeyframeData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    track_id: str = Field(..., alias="trackId", description="Track identifier")
    time: float = Field(..., description="Time in seconds")
    value: float = Field(..., description="Keyframe value")


class CreateClipRequest(BaseModel):
    object_name: str = Field(..., description="Object to animate")
    clip_path: str = Field(..., description="Asset path for AnimationClip")
    keyframes: list[KeyframeData] = Field(..., description="Keyframe data")


@router.post("/clip", response_model=dict)
async def create_clip(request: CreateClipRequest):
    """
    Create an AnimationClip via Theatre.js timeline.

    Not implemented: there is no server-side Theatre.js core to create a
    clip in. The previous version of this handler returned success with
    the keyframe count while creating nothing, which let any caller
    believe a clip existed. Returning 501 rather than a fabricated
    success keeps the API honest, the same pattern as the Three.js frame
    export in threestudio.py. The request model still validates the
    payload, so malformed input gets a 422 before the 501.
    """
    logger.info(
        f"Animation clip requested for object: {request.object_name} "
        f"({len(request.keyframes)} keyframes) but no Theatre.js core exists"
    )
    raise HTTPException(
        status_code=501,
        detail=(
            "Theatre.js clip creation is not implemented. No clip was "
            "created; wire this route to a real Theatre.js project "
            "before calling it."
        ),
    )


@router.get("/status", response_model=dict)
async def get_status():
    """Get animation studio status."""
    return {
        "status": "ready",
        "message": "Animation Studio API is ready"
    }
