"""
Pocket TTS management API routes.
Provides endpoints to start, stop, and check Pocket TTS status so Maya can
call from her VM via the frontend.

Endpoints:
  GET    /api/services/pocket/status
  POST   /api/services/pocket/start
  POST   /api/services/pocket/stop
"""

from fastapi import APIRouter

from ..services.pocket_manager import pocket_manager

router = APIRouter(prefix="/api/services/pocket", tags=["Pocket TTS"])


@router.get("/status")
async def get_status() -> dict:
    """Get Pocket TTS status (installed, running, host, port, health)."""
    return pocket_manager.get_status()


@router.post("/start")
async def start_pocket() -> dict:
    """Start Pocket TTS headlessly in the background.

    Generates a per-launch Bearer token, writes it to pocket-token.txt,
    and launches the Pocket Python server with TTS_TOKEN in its environment.
    Pocket binds to the Tailscale IP (${TAILSCALE_IPV4}:8811).
    """
    return await pocket_manager.start()


@router.post("/stop")
async def stop_pocket() -> dict:
    """Stop the running Pocket TTS process."""
    return pocket_manager.stop()
