"""
Legacy WebSocket + SSE endpoints (/ws, /api/events).

Extracted from main.py (T-PLT-120) as a router; main.py includes
it. websocket_endpoint is re-exported from app.main for tests.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse
from sse_starlette.sse import EventSourceResponse

from ..core.cors import is_local_origin
from ..core.logging_config import structured_logger
from ..sse.handler import sse_manager
from ..websocket.handler import connection_manager

logger = logging.getLogger(__name__)

# No router-level tags: each operation carries only its own tag (see the
# decorators below). Tagging the router stamped ["WebSocket", "SSE"] on
# both the /ws fallback and the /api/events stream.
router = APIRouter()


# ---------------------------------------------------------------------------
# Legacy WebSocket endpoint -- kept for backward compatibility.
# New clients should use SSE at /api/events (see sseService.ts).
# Returns 426 for plain HTTP GET with a JSON hint.
# ---------------------------------------------------------------------------
@router.get("/ws", tags=["WebSocket"])
async def ws_http_fallback():
    return JSONResponse(
        status_code=426,
        content={
            "error": "Upgrade Required",
            "message": "This endpoint requires a WebSocket upgrade. Connect via ws://host:8000/ws or prefer SSE at /api/events.",
            "sse_endpoint": "/api/events",
            "ws_endpoint": "/ws",
        },
    )


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket shim that mirrors SSE broadcasts for legacy clients."""
    # Origin validation: only accept connections from trusted local origins.
    # Mirrors the CORS allowlist (app.core.cors) so dynamic backend/frontend
    # ports stay in sync. Non-browser clients send no Origin header and pass.
    origin = websocket.headers.get("origin", "")
    if origin and not is_local_origin(origin):
        await websocket.close(code=4001, reason="Origin not allowed")
        return
    if not await connection_manager.connect(websocket):
        return
    try:
        # Send initial hello so legacy clients know the protocol
        await websocket.send_text(
            json.dumps(
                {
                    "type": "connected",
                    "data": {
                        "message": "Connected to Native Media AI Studio (WS compat layer). Prefer SSE at /api/events."
                    },
                    "timestamp": datetime.now().isoformat(),
                }
            )
        )
        # Keep connection alive -- echo any client message and forward keepalives
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=10)
                # Echo back for diagnostics; ignore unknown payloads
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": "echo",
                            "data": {"received": msg[:500]},
                            "timestamp": datetime.now().isoformat(),
                        }
                    )
                )
            except TimeoutError:
                await websocket.send_text(
                    json.dumps({"type": "keepalive", "timestamp": datetime.now().isoformat()})
                )
    except WebSocketDisconnect:
        pass
    except Exception as e:
        structured_logger.debug("ws.connection_ended", error=str(e))
    finally:
        await connection_manager.disconnect(websocket)


@router.get("/api/events", tags=["SSE"])
async def sse_endpoint(request: Request):
    """SSE endpoint for real-time server-to-client updates.
    Provides health status, job progress, and resource warnings
    via Server-Sent Events (SSE). The browser's EventSource API
    handles automatic reconnection and event resumption.
    """
    queue = await sse_manager.connect()
    if queue is None:
        # At capacity. Return 200 text/event-stream with a jittered retry so
        # EventSource backs off and reconnects instead of failing permanently.
        # A non-200 (e.g. 503) would make EventSource stop retrying altogether.
        retry_ms = 5000 + int(time.time() * 1000) % 25000  # 5–30 s jitter
        return StreamingResponse(
            content=f"retry: {retry_ms}\n\n",
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    # Support Last-Event-ID replay: capture for use inside the generator
    last_event_id = request.headers.get("Last-Event-ID")
    last_id: int | None = None
    if last_event_id:
        try:
            last_id = int(last_event_id)
        except (ValueError, TypeError):
            pass

    async def event_generator():
        # Send replay events first if Last-Event-ID was provided
        if last_id is not None:
            try:
                replay_events = await sse_manager.get_replay_events(last_id)
                for event in replay_events:
                    yield {
                        "id": event["id"],
                        "data": event["data"],
                    }
            except Exception:
                # Malformed replay payload or bad Last-Event-ID: skip replay
                # rather than killing the stream after headers are sent.
                pass

        try:
            # Send initial connection event
            yield {
                "event": "connected",
                "data": json.dumps(
                    {
                        "type": "connected",
                        "timestamp": datetime.now().isoformat(),
                    }
                ),
            }

            while True:
                # Check if client disconnected
                if await request.is_disconnected():
                    break

                try:
                    # Wait for events from the queue (with timeout to send keepalive)
                    event_data = await asyncio.wait_for(queue.get(), timeout=5)
                    yield {
                        "id": event_data["id"],
                        "data": event_data["data"],
                    }
                except TimeoutError:
                    # Send keepalive comment to prevent connection timeout
                    yield {
                        "event": "keepalive",
                        "data": json.dumps(
                            {
                                "type": "keepalive",
                                "timestamp": datetime.now().isoformat(),
                            }
                        ),
                    }
        except asyncio.CancelledError:
            pass
        except Exception as e:
            structured_logger.error("sse.connection_error", error=str(e))
        finally:
            await sse_manager.disconnect(queue)

    return EventSourceResponse(event_generator())
