"""
Logging API routes.
Provides endpoints to view and manage application logs from the frontend.
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from ..core import traffic_log
from ..core.logging_config import clear_log_files, get_log_files, get_log_stats, read_log_tail

router = APIRouter(prefix="/api/logs", tags=["Logs"])


class FrontendLogRequest(BaseModel):
    """Request body for frontend log entries."""

    entries: list[dict]


class PresenceCheckInRequest(BaseModel):
    """Request body for the presence workshop check-in."""

    activity: str | None = None
    model: str | None = None
    end: bool = False


class PresenceSeatRequest(BaseModel):
    """Request body for the presence seat attestation."""

    person: str
    model: str | None = None
    end: bool = False


_VALID_FRONTEND_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_MAX_FRONTEND_ENTRIES = 100
_MAX_FRONTEND_MESSAGE = 2000


@router.get("/", response_model=dict)
def get_log_info() -> dict:
    """Get log file information and statistics."""
    return {
        "log_directory": str(get_log_stats().get("app", {}).get("path", "")),
        "files": get_log_stats(),
    }


@router.get("/traffic", response_model=dict)
def get_traffic(
    since: int = Query(0, ge=0, description="Only records with seq greater than this"),
    limit: int = Query(200, ge=1, le=1000),
) -> dict:
    """Live request traffic (every HTTP request, independent of log level).

    Returns records with ``seq`` > ``since`` so the Admin "Live Traffic"
    panel can poll incrementally (``since=last_seq``) and render requests as
    they happen. Declared before ``/{log_name}`` so it is not shadowed by the
    catch-all log-file route.
    """
    entries = traffic_log.since(since, limit)
    return {"entries": entries, "latest_seq": traffic_log.latest_seq()}


@router.get("/presence", response_model=dict)
def get_presence() -> dict:
    """Presence snapshot for the configured identity (logging.json -> presence).

    Computed from the live traffic ring buffer: state active/recent/away,
    last_seen_ts, seconds_since, session_started_ts. The presence and traffic
    polling paths are excluded for every client so polling cannot self-trigger
    presence. Declared before ``/{log_name}`` so the catch-all cannot shadow it.
    """
    from ..core.presence import compute_presence

    return compute_presence()


@router.get("/presence/journal", response_model=dict)
def get_presence_journal(
    limit: int = Query(5, ge=1, le=50),
) -> dict:
    """Newest presence-journal entries first (visits of traffic-source people)."""
    from ..core.presence import read_journal

    return {"entries": read_journal(limit)}


@router.post("/presence/check-in", response_model=dict)
def presence_check_in(body: PresenceCheckInRequest, request: Request) -> dict:
    """Workshop check-in for direct (non-backend) work, e.g. via Ollama.

    Traffic presence only sees requests to this backend; work done
    through the Ollama door is invisible to it, so the configured
    traffic identity checks in for that work instead. The caller IP
    must own a configured presence identity (the same client_ip the
    traffic log records, derived the same way); the state expires
    on its own, and POSTing with ``end=true`` clears it at once.
    Declared before ``/{log_name}`` so the catch-all cannot shadow it.
    """
    from datetime import UTC, datetime

    from ..core.presence import clear_workshop_checkin, set_workshop_checkin

    client_ip = traffic_log.client_ip_from(request)
    if body.end:
        return {"ok": clear_workshop_checkin(client_ip), "workshop": None}
    record = set_workshop_checkin(
        client_ip,
        activity=(body.activity or "")[:80] or None,
        model=(body.model or "")[:80] or None,
    )
    if record is None:
        raise HTTPException(
            status_code=403,
            detail="Caller does not own a configured presence identity.",
        )
    return {
        "ok": True,
        "workshop": {
            "name": record["name"],
            "activity": record["activity"],
            "model": record["model"],
            "since_ts": datetime.fromtimestamp(record["started_ts"], tz=UTC).isoformat(),
        },
    }


@router.post("/presence/seat", response_model=dict)
def presence_seat(body: PresenceSeatRequest, request: Request) -> dict:
    """Attest which model currently drives a presence seat (T-PLT-108).

    Commit trailers name the seat, never the model, so the seat pill's
    label cannot be derived from git; the seat attests from the machine
    it runs on instead. Only loopback callers are accepted: the seat
    and the backend share the machine, and remote callers arrive with
    their real peer IP (the tailscale serve proxy overwrites
    X-Forwarded-For), so they cannot claim to be local. The attestation
    expires on its own after the seat's configured window, and POSTing
    with ``end=true`` clears it at once. Declared before ``/{log_name}``
    so the catch-all cannot shadow it.
    """
    from datetime import UTC, datetime

    from ..core.presence import clear_seat_model, set_seat_model

    client_ip = traffic_log.client_ip_from(request)
    if client_ip not in ("127.0.0.1", "::1"):
        raise HTTPException(
            status_code=403,
            detail="Seat attestation is accepted from the local machine only.",
        )
    if body.end:
        return {"ok": clear_seat_model(body.person), "seat": None}
    record = set_seat_model(body.person, (body.model or "")[:80] or None)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="No configured presence seat with that id.",
        )
    return {
        "ok": True,
        "seat": {
            "person": record["person"],
            "model": record["model"],
            "updated_ts": datetime.fromtimestamp(record["updated_ts"], tz=UTC).isoformat(),
        },
    }


@router.get("/{log_name}", response_model=dict)
def get_log_content(
    log_name: str,
    lines: int = Query(default=100, ge=1, le=1000),
) -> dict:
    """Get the last N lines from a log file.

    Args:
        log_name: Name of the log file (app, error, queue, comfyui, ollama, comfyui_native, ...)
        lines: Number of lines to return (1-1000)
    """
    available = get_log_files()
    if log_name not in available:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown log: {log_name}. Available: {sorted(available.keys())}",
        )

    log_file = available[log_name]
    content = read_log_tail(log_file, lines)

    return {
        "log": log_name,
        "lines": len(content),
        "content": content,
    }


@router.post("/clear")
def clear_logs() -> dict:
    """Clear all log files (handler-safe truncation, no restart needed)."""
    cleared = clear_log_files()

    return {"cleared": cleared, "message": f"Cleared {len(cleared)} log files"}


@router.post("/frontend")
def receive_frontend_logs(body: FrontendLogRequest) -> dict:
    """Receive log entries from the frontend and write them to the app log."""
    entries = body.entries[:_MAX_FRONTEND_ENTRIES]
    dropped = len(body.entries) - len(entries)
    logger = logging.getLogger("frontend")

    for entry in entries:
        level = str(entry.get("level", "INFO")).upper()
        if level not in _VALID_FRONTEND_LEVELS:
            level = "INFO"
        message = str(entry.get("message", ""))[:_MAX_FRONTEND_MESSAGE]
        data = entry.get("data")
        trace_id = entry.get("trace_id", "")

        # Attribute every entry to the originating frontend module so the logs
        # UI and analytics can filter frontend noise by component. The entry's
        # own `timestamp` is intentionally ignored -- the app log formatter adds
        # the authoritative receive-time prefix.
        source = entry.get("source", "unknown")
        message = f"[{source}] {message}"

        # Build a flat message. The app log formatter adds its own
        # timestamp / level / logger / funcName prefix, so we only pass the
        # payload here. trace_id is appended as metadata that the log parser
        # can extract later for correlation.
        if data:
            message = f"{message} | data={json.dumps(data, ensure_ascii=False)}"
        if trace_id:
            message = f"{message} [trace_id={trace_id}]"

        log_level = getattr(logging, level.upper(), logging.INFO)
        logger.log(log_level, message)

    result: dict = {"received": len(entries)}
    if dropped:
        logger.warning(
            "Dropped %d frontend log entries (batch cap %d)", dropped, _MAX_FRONTEND_ENTRIES
        )
        result["dropped"] = dropped
    return result
