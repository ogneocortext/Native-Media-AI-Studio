"""
Log Analytics API routes.

Provides trend-analysis endpoints backed by the SQLite log_events store.
"""

import threading
import time
from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel

from ..core.database import (
    cleanup_old_log_events,
    get_db,
    get_error_patterns,
    get_log_analytics_last_cleanup,
    get_log_analytics_sources,
    get_log_patterns,
    get_log_trends,
    ingest_log_file,
)
from ..core.logging_config import LOG_DIR, get_log_files

router = APIRouter(prefix="/api/logs/analytics", tags=["Log Analytics"])

# ---------------------------------------------------------------------------
# Lightweight in-memory cache for /summary (TTL-based, process-local).
# /summary is the heaviest endpoint because it runs multiple GROUP BY queries
# against a potentially large log_events table.  A 10s TTL cuts redundant
# work when the frontend polls repeatedly during active investigation.
# Thread-safe: /summary is a `def` endpoint running in the threadpool, so
# concurrent threads can read/write the cache.
_summary_cache: dict[str, tuple[float, dict]] = {}
_summary_cache_lock = threading.Lock()
_SUMMARY_TTL_SECONDS = 10


def _cached_summary() -> dict:
    now = time.time()
    with _summary_cache_lock:
        hit = _summary_cache.get("data")
        if hit and (now - hit[0]) < _SUMMARY_TTL_SECONDS:
            return hit[1]
    data = _build_summary()
    with _summary_cache_lock:
        _summary_cache["data"] = (now, data)
    return data


def _build_summary() -> dict:
    # Newest event's timestamp. NOTE: get_log_trends() is ORDER BY ts_ms ASC (for
    # charting), so requesting it with limit=1 returned the OLDEST event and made
    # the "Last Event" card show a stale date. Query the max directly instead.
    with get_db() as conn:
        _row = conn.execute("SELECT ts_iso FROM log_events ORDER BY ts_ms DESC LIMIT 1").fetchone()
    last_ts = _row["ts_iso"] if _row else None
    patterns = get_log_patterns(limit=5)
    total = sum(p["count"] for p in patterns.get("levels", []))
    return {
        "total_events": total,
        "last_event_at": last_ts,
        "last_cleanup_at": get_log_analytics_last_cleanup(),
        "levels": patterns.get("levels", []),
        "top_loggers": patterns.get("loggers", [])[:5],
        "top_messages": patterns.get("messages", [])[:5],
        "sources": get_log_analytics_sources(limit=20),
    }


class IngestResponse(BaseModel):
    inserted: int
    source: str
    path: str


@router.post("/ingest")
def ingest_logs(
    source: str = Query("app", description="Log source label"),
    log_name: str = Query("app", description="Log file key: app, error, queue, comfyui"),
    limit: int = Query(20000, ge=100, le=100000),
) -> IngestResponse:
    """Parse a log file and store structured events for trend analysis."""
    log_files = get_log_files()
    path = log_files.get(log_name, log_files.get("app", LOG_DIR / "app.log"))
    # Default source to log_name so ingested files are labeled accurately.
    effective_source = source if source != "app" else log_name
    inserted = ingest_log_file(path, source=effective_source, limit=limit)
    return IngestResponse(inserted=inserted, source=effective_source, path=str(path))


# reload trigger


@router.get("/trends")
def get_trends(
    since_ms: int | None = Query(None, description="Only events after this Unix ms timestamp"),
    limit: int = Query(5000, ge=100, le=50000),
) -> dict:
    """Time-series log events for trend charts."""
    points = get_log_trends(since_ms=since_ms, limit=limit)
    return {"count": len(points), "points": points}


@router.get("/patterns")
def get_patterns(limit: int = Query(20, ge=1, le=100)) -> dict:
    """Aggregated patterns: levels, top loggers, top messages."""
    return get_log_patterns(limit=limit)


@router.get("/events")
def get_events(
    level: str | None = Query(
        None, description="Filter by level (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
    ),
    source: str | None = Query(None, description="Filter by source label"),
    limit: int = Query(200, ge=1, le=2000),
) -> dict:
    """Return recent log events with optional level/source filters."""
    with get_db() as conn:
        q = "SELECT ts_iso, ts_ms, level, logger, message, source FROM log_events WHERE 1=1"
        params: list[Any] = []
        if level:
            q += " AND level = ?"
            params.append(level.upper())
        if source:
            q += " AND source = ?"
            params.append(source)
        q += " ORDER BY ts_ms DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(q, params).fetchall()
    return {
        "count": len(rows),
        "events": [
            {
                "ts_iso": r["ts_iso"],
                "ts_ms": r["ts_ms"],
                "level": r["level"],
                "logger": r["logger"],
                "message": r["message"],
                "source": r["source"],
            }
            for r in rows
        ],
    }


@router.get("/errors")
def get_errors(
    limit: int = Query(20, ge=1, le=100),
    window_days: int = Query(7, ge=1, le=30),
) -> dict:
    """Recurring ERROR/CRITICAL patterns with normalized messages.

    UUIDs, Windows paths, and line numbers are normalized so job-specific
    errors collapse into countable recurring patterns. Only patterns seen
    within the trailing ``window_days`` are returned, so stale one-offs
    drop off on their own instead of lingering for the full retention.
    """
    return get_error_patterns(limit=limit, window_days=window_days)


@router.get("/summary")
def get_summary() -> dict:
    """Roll-up summary of ingested log analytics data (cached for 10s)."""
    return _cached_summary()


@router.post("/cleanup")
def cleanup_log_analytics(
    keep_days: int = Query(30, ge=1, le=365),
    level: str | None = Query(
        None,
        description=(
            "Delete ALL events at this level regardless of age "
            "(e.g. ERROR, CRITICAL); keep_days is ignored when level is set"
        ),
    ),
) -> dict:
    """Remove old log analytics rows.

    When ``level`` is provided, ALL events at that level are deleted
    regardless of age and ``keep_days`` is ignored, allowing targeted
    cleanup of error rows without touching the rest of the store. This
    matches the Log Analytics page's "Cleanup Errors" confirmation,
    which promises deleting all ERROR and CRITICAL events.
    """
    deleted = cleanup_old_log_events(keep_days=keep_days, level=level)
    return {"deleted": deleted, "keep_days": keep_days, "level": level}
