"""
AI Generation API routes.

NOTE (2026-12-09): POST /api/ai/generate-scene was removed. It returned a
hardcoded placeholder scene (a red box, fixed lights and camera) while
claiming "Scene generated for: {prompt}", with zero frontend callers. The
scene-vocabulary plan (docs/plans/scene-vocabulary-material-library-2026-11.md
section 6, T-VID-18 step 4) decided removal: a route advertising AI
generation that returns static fiction is worse than no route. T-VID-05's
real spec-driven generator owns scene generation when it lands; until then
the honest surface is absence, and a call to the old path gets a 404.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ai", tags=["AI Generation"])


@router.get("/status", response_model=dict)
async def get_status():
    """Get AI generation service status."""
    return {
        "status": "ready",
        "message": "AI Generation service is ready"
    }
