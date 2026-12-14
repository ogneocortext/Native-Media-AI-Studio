"""
Service for recording and querying ComfyUI generation run performance data.

Every ComfyUI generation (image, video, upscale, 3D) is recorded with:
- wall-clock duration from submission to result
- ComfyUI-reported execution_time from /history/{prompt_id}
- derived queue wait time (duration - execution_time)
- model, seed, steps, cfg, resolution metadata

This lets users compare generation performance across models, workflows,
and settings over time.

The table is created by migration v33 (comfyui_run_times); this service
also ensures it idempotently so a database that has not run migrations
cannot turn a bookkeeping write into a failed generation.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from ..core.connection import get_db

logger = logging.getLogger(__name__)

# Migration v33 owns this table in the app database, but this service is
# called inline from the generation path (adapters/comfyui.py) against
# whatever database get_db() points at. Against a database whose migrations
# have not run (a fresh install, a test database) the bookkeeping insert
# used to crash a completed generation with "no such table". The DDL below
# mirrors migration v33 exactly and is idempotent -- the same ensure-table
# pattern as services/retrieval_service.py -- so recording can never fail
# for a missing table.
_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS comfyui_run_times (
    id TEXT PRIMARY KEY,
    prompt_id TEXT NOT NULL,
    workflow_type TEXT NOT NULL DEFAULT 'image',
    model_name TEXT DEFAULT '',
    model_variant TEXT DEFAULT '',
    seed INTEGER DEFAULT 0,
    steps INTEGER DEFAULT 0,
    cfg REAL DEFAULT 0.0,
    width INTEGER DEFAULT 0,
    height INTEGER DEFAULT 0,
    num_frames INTEGER DEFAULT 0,
    fps INTEGER DEFAULT 0,
    duration_seconds REAL NOT NULL DEFAULT 0.0,
    comfyui_execution_time REAL DEFAULT 0.0,
    queue_time_seconds REAL DEFAULT 0.0,
    status TEXT DEFAULT 'completed',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_comfyui_run_times_prompt_id
    ON comfyui_run_times(prompt_id);
CREATE INDEX IF NOT EXISTS idx_comfyui_run_times_workflow_type
    ON comfyui_run_times(workflow_type);
CREATE INDEX IF NOT EXISTS idx_comfyui_run_times_model_name
    ON comfyui_run_times(model_name);
CREATE INDEX IF NOT EXISTS idx_comfyui_run_times_created_at
    ON comfyui_run_times(created_at);
"""


def _ensure_table(conn) -> None:
    conn.executescript(_CREATE_TABLE_SQL)


def record_comfyui_run(
    prompt_id: str,
    workflow_type: str,
    model_name: str = "",
    model_variant: str = "",
    seed: int = 0,
    steps: int = 0,
    cfg: float = 0.0,
    width: int = 0,
    height: int = 0,
    num_frames: int = 0,
    fps: int = 0,
    duration_seconds: float = 0.0,
    comfyui_execution_time: float = 0.0,
    status: str = "completed",
    error_message: str = "",
) -> str:
    """Insert a ComfyUI run performance record.

    Returns the generated row id.
    """
    # Reject placeholder/invalid prompt_ids that would break result lookup,
    # progress tracking, and preview endpoints. The adapter must pass the
    # real ComfyUI prompt_id from _submit_prompt(), never a hardcoded value.
    if not prompt_id or prompt_id in ("prompt-id", "unknown", "None"):
        logger.warning(
            "Rejecting ComfyUI run record with invalid prompt_id: %r", prompt_id
        )
        return ""

    run_id = str(uuid.uuid4())
    queue_time = max(0.0, duration_seconds - comfyui_execution_time)

    with get_db() as conn:
        _ensure_table(conn)
        conn.execute(
            """
            INSERT INTO comfyui_run_times (
                id, prompt_id, workflow_type, model_name, model_variant,
                seed, steps, cfg, width, height, num_frames, fps,
                duration_seconds, comfyui_execution_time, queue_time_seconds,
                status, error_message, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                prompt_id,
                workflow_type,
                model_name,
                model_variant,
                seed,
                steps,
                cfg,
                width,
                height,
                num_frames,
                fps,
                duration_seconds,
                comfyui_execution_time,
                queue_time,
                status,
                error_message,
                datetime.now(UTC).isoformat(),
            ),
        )

    logger.debug(
        "ComfyUI run recorded: prompt_id=%s type=%s model=%s duration=%.1fs",
        prompt_id,
        workflow_type,
        model_name or "(unknown)",
        duration_seconds,
    )
    return run_id


def get_comfyui_run_history(
    limit: int = 50,
    offset: int = 0,
    workflow_type: str | None = None,
    model_name: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Query historical ComfyUI run records with optional filters.

    Returns rows ordered by created_at descending (newest first).
    """
    conditions: list[str] = []
    params: list[Any] = []

    if workflow_type:
        conditions.append("workflow_type = ?")
        params.append(workflow_type)
    if model_name:
        conditions.append("model_name = ?")
        params.append(model_name)
    if status:
        conditions.append("status = ?")
        params.append(status)
    if start_date:
        conditions.append("created_at >= ?")
        params.append(start_date)
    if end_date:
        conditions.append("created_at <= ?")
        params.append(end_date)

    where_clause = ""
    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    with get_db() as conn:
        _ensure_table(conn)
        rows = conn.execute(
            f"""
            SELECT id, prompt_id, workflow_type, model_name, model_variant,
                   seed, steps, cfg, width, height, num_frames, fps,
                   duration_seconds, comfyui_execution_time, queue_time_seconds,
                   status, error_message, created_at
            FROM comfyui_run_times
            {where_clause}
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            (*params, limit, offset),
        ).fetchall()

    return [
        {
            "id": r[0],
            "prompt_id": r[1],
            "workflow_type": r[2],
            "model_name": r[3],
            "model_variant": r[4],
            "seed": r[5],
            "steps": r[6],
            "cfg": r[7],
            "width": r[8],
            "height": r[9],
            "num_frames": r[10],
            "fps": r[11],
            "duration_seconds": r[12],
            "comfyui_execution_time": r[13],
            "queue_time_seconds": r[14],
            "status": r[15],
            "error_message": r[16],
            "created_at": r[17],
        }
        for r in rows
    ]


def get_comfyui_performance_stats(
    days: int = 30,
    workflow_type: str | None = None,
    model_name: str | None = None,
) -> dict[str, Any]:
    """Compute aggregate performance statistics for ComfyUI runs.

    Returns average, min, max, p95 duration, count, and per-model breakdown.
    """
    cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()

    conditions: list[str] = ["created_at >= ?", "status = 'completed'"]
    params: list[Any] = [cutoff]

    if workflow_type:
        conditions.append("workflow_type = ?")
        params.append(workflow_type)
    if model_name:
        conditions.append("model_name = ?")
        params.append(model_name)

    where_clause = " AND ".join(conditions)

    with get_db() as conn:
        _ensure_table(conn)
        # Overall stats. Duration aggregates use NULLIF(duration_seconds, 0)
        # so untimed rows (test fixtures, callers that omit the field) do not
        # drag avg/min/max/p95 to zero; timed_count reports how many rows
        # actually carried a measurement.
        row = conn.execute(
            f"""
            SELECT
                COUNT(*) as count,
                COUNT(NULLIF(duration_seconds, 0)) as timed_count,
                AVG(NULLIF(duration_seconds, 0)) as avg_duration,
                MIN(NULLIF(duration_seconds, 0)) as min_duration,
                MAX(NULLIF(duration_seconds, 0)) as max_duration
            FROM comfyui_run_times
            WHERE {where_clause}
            """,
            params,
        ).fetchone()

        total_count = row[0] or 0
        timed_count = row[1] or 0
        avg_duration = row[2] or 0.0
        min_duration = row[3] or 0.0
        max_duration = row[4] or 0.0

        # p95 duration over timed rows only. SQLite rejects aggregate
        # functions inside LIMIT/OFFSET ("misuse of aggregate function
        # COUNT()"), so the offset comes from timed_count fetched above.
        # Nearest-rank p95: index ceil(0.95*n)-1 in the ascending sort.
        p95_offset = max(0, (timed_count * 95 + 99) // 100 - 1)
        p95_row = conn.execute(
            f"""
            SELECT duration_seconds FROM comfyui_run_times
            WHERE {where_clause} AND duration_seconds > 0
            ORDER BY duration_seconds
            LIMIT 1 OFFSET ?
            """,
            [*params, p95_offset],
        ).fetchone()
        p95_duration = p95_row[0] if p95_row else 0.0

        # Per-model breakdown
        model_rows = conn.execute(
            f"""
            SELECT model_name, COUNT(*) as count,
                   COUNT(NULLIF(duration_seconds, 0)) as timed_count,
                   AVG(NULLIF(duration_seconds, 0)) as avg_duration,
                   MIN(NULLIF(duration_seconds, 0)) as min_duration,
                   MAX(NULLIF(duration_seconds, 0)) as max_duration
            FROM comfyui_run_times
            WHERE {where_clause} AND model_name != ''
            GROUP BY model_name
            ORDER BY avg_duration ASC
            """,
            params,
        ).fetchall()

        per_model = [
            {
                "model_name": r[0],
                "count": r[1],
                "timed_count": r[2],
                "avg_duration_seconds": round(r[3] or 0.0, 2),
                "min_duration_seconds": round(r[4] or 0.0, 2),
                "max_duration_seconds": round(r[5] or 0.0, 2),
            }
            for r in model_rows
        ]

        # Per-workflow-type breakdown
        type_rows = conn.execute(
            f"""
            SELECT workflow_type, COUNT(*) as count,
                   COUNT(NULLIF(duration_seconds, 0)) as timed_count,
                   AVG(NULLIF(duration_seconds, 0)) as avg_duration
            FROM comfyui_run_times
            WHERE {where_clause}
            GROUP BY workflow_type
            ORDER BY workflow_type
            """,
            params,
        ).fetchall()

        per_type = [
            {
                "workflow_type": r[0],
                "count": r[1],
                "timed_count": r[2],
                "avg_duration_seconds": round(r[3] or 0.0, 2),
            }
            for r in type_rows
        ]

    return {
        "days": days,
        "total_count": total_count,
        "timed_count": timed_count,
        "avg_duration_seconds": round(avg_duration, 2),
        "min_duration_seconds": round(min_duration, 2),
        "max_duration_seconds": round(max_duration, 2),
        "p95_duration_seconds": round(p95_duration, 2),
        "per_model": per_model,
        "per_workflow_type": per_type,
    }


def get_recent_comfyui_runs(limit: int = 10) -> list[dict[str, Any]]:
    """Return the most recent ComfyUI runs, newest first."""
    return get_comfyui_run_history(limit=limit, offset=0)
