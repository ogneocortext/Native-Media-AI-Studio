"""
ZONOS3-Mini TTS management API routes.

Provides endpoints to start, stop, and check the ZONOS3 sidecar status,
mirroring the Pocket TTS surface (api/pocket.py) so the Health page can
start either voice service from the frontend.

Endpoints:
  GET    /api/services/zonos/status
  POST   /api/services/zonos/start
  POST   /api/services/zonos/stop
"""

from fastapi import APIRouter

from ..services.zonos_manager import zonos_manager

router = APIRouter(prefix="/api/services/zonos", tags=["ZONOS3 TTS"])


@router.get("/status")
async def get_status() -> dict:
    """Get ZONOS3 status (installed, running, host, port, health)."""
    return zonos_manager.get_status()


@router.post("/start")
async def start_zonos() -> dict:
    """Start the ZONOS3 sidecar via manage-servers.ps1.

    The sidecar answers /health as soon as it binds; its engine field
    keeps reporting "starting" until the weights finish loading on CPU.
    """
    return await zonos_manager.start()


@router.post("/stop")
async def stop_zonos() -> dict:
    """Stop the running ZONOS3 sidecar via manage-servers.ps1."""
    return await zonos_manager.stop()
