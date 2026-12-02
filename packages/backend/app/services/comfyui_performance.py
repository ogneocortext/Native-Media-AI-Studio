"""
Service for recording and querying ComfyUI generation run performance data.

Every ComfyUI generation (image, video, upscale, 3D) is recorded with:
- wall-clock duration from submission to result
- ComfyUI-reported execution_time from /history/{prompt_id}
- derived queue wait time (duration - execution_time)
- model, seed, steps, cfg, resolution metadata

This lets users compare generation performance across models, workflows,
and settings over time.

The table is created by migration v33 (comfyui_run_times).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from ..core.connection import get_db

logger = logging.getLogger(__name__)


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
    run_id = str(uuid.uuid4())
    queue_time = max(0.0, duration_seconds - comfyui_execution_time)

    with get_db() as conn:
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
        # Overall stats
        row = conn.execute(
            f"""
            SELECT
                COUNT(*) as count,
                AVG(duration_seconds) as avg_duration,
                MIN(duration_seconds) as min_duration,
                MAX(duration_seconds) as max_duration
            FROM comfyui_run_times
            WHERE {where_clause}
            """,
            params,
        ).fetchone()

        total_count = row[0] or 0
        avg_duration = row[1] or 0.0
        min_duration = row[2] or 0.0
        max_duration = row[3] or 0.0

        # p95 duration
        p95_row = conn.execute(
            f"""
            SELECT duration_seconds FROM comfyui_run_times
            WHERE {where_clause}
            ORDER BY duration_seconds
            LIMIT 1 OFFSET CAST(COUNT(*) * 0.95 AS INTEGER)
            """,
            params,
        ).fetchone()
        p95_duration = p95_row[0] if p95_row else 0.0

        # Per-model breakdown
        model_rows = conn.execute(
            f"""
            SELECT model_name, COUNT(*) as count,
                   AVG(duration_seconds) as avg_duration,
                   MIN(duration_seconds) as min_duration,
                   MAX(duration_seconds) as max_duration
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
                "avg_duration_seconds": round(r[2], 2),
                "min_duration_seconds": round(r[3], 2),
                "max_duration_seconds": round(r[4], 2),
            }
            for r in model_rows
        ]

        # Per-workflow-type breakdown
        type_rows = conn.execute(
            f"""
            SELECT workflow_type, COUNT(*) as count,
                   AVG(duration_seconds) as avg_duration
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
                "avg_duration_seconds": round(r[2], 2),
            }
            for r in type_rows
        ]

    return {
        "days": days,
        "total_count": total_count,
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
