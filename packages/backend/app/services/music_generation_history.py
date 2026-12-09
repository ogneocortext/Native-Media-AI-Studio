"""
Service for recording and querying music-generation history.

Every /api/music-gen/generate attempt (success or failure) is recorded
with its full request parameters — style, lyrics, instrumental flag,
model, duration, BPM/key/time-signature/language/steps/CFG/seed — so
the Music Gen page's history panel is backed by the server database
rather than browser-local storage alone. The table is created by
migration v35 (music_generation_history); completed rows link to the
registered audio file by ``filename``/``output_name``.

Recording is best-effort from the caller's perspective: the API wraps
these helpers so a history write can never fail an otherwise-successful
generation (see api/music_gen.py).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from ..core.connection import get_db

logger = logging.getLogger(__name__)


def record_music_generation(
    *,
    style: str,
    lyrics: str = "",
    instrumental: bool = False,
    engine: str = "ace",
    model: str = "",
    status: str = "completed",
    error_message: str = "",
    duration_seconds: float = 0.0,
    output_name: str = "",
    display_name: str = "",
    filename: str = "",
    audio_duration: float | None = None,
    bpm: int | None = None,
    key_scale: str = "",
    time_signature: str = "",
    vocal_language: str = "",
    inference_steps: int | None = None,
    cfg_scale: float | None = None,
    seed: int | None = None,
) -> str:
    """Insert one music-generation history row. Returns its id."""
    row_id = str(uuid.uuid4())
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO music_generation_history (
                id, output_name, display_name, filename, style, lyrics,
                instrumental, engine, model, status, error_message,
                duration_seconds, audio_duration, bpm, key_scale,
                time_signature, vocal_language, inference_steps,
                cfg_scale, seed, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row_id,
                output_name,
                display_name,
                filename,
                style,
                lyrics,
                1 if instrumental else 0,
                engine,
                model,
                status,
                error_message,
                duration_seconds,
                audio_duration,
                bpm,
                key_scale,
                time_signature,
                vocal_language,
                inference_steps,
                cfg_scale,
                seed,
                datetime.now(UTC).isoformat(),
            ),
        )
    return row_id


def list_music_generation_history(
    limit: int = 25, offset: int = 0
) -> tuple[list[dict[str, Any]], int]:
    """Newest-first history page plus the total row count."""
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    with get_db() as conn:
        total_row = conn.execute("SELECT COUNT(*) FROM music_generation_history").fetchone()
        total = int(total_row[0]) if total_row else 0
        rows = conn.execute(
            """
            SELECT * FROM music_generation_history
            ORDER BY created_at DESC, rowid DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
        return [_row_to_entry(row) for row in rows], total


def clear_music_generation_history() -> int:
    """Delete all history rows. Returns how many were removed."""
    with get_db() as conn:
        cur = conn.execute("DELETE FROM music_generation_history")
        return int(cur.rowcount or 0)


def _row_to_entry(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "output_name": row["output_name"],
        "display_name": row["display_name"],
        "filename": row["filename"],
        "style": row["style"],
        "lyrics": row["lyrics"],
        "instrumental": bool(row["instrumental"]),
        "engine": row["engine"],
        "model": row["model"],
        "status": row["status"],
        "error": row["error_message"],
        "duration_seconds": row["duration_seconds"],
        "audio_duration": row["audio_duration"],
        "bpm": row["bpm"],
        "key_scale": row["key_scale"],
        "time_signature": row["time_signature"],
        "vocal_language": row["vocal_language"],
        "inference_steps": row["inference_steps"],
        "cfg_scale": row["cfg_scale"],
        "seed": row["seed"],
        "created_at": row["created_at"],
    }
