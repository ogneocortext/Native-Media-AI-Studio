"""Tests for durable music-generation history (migration v35).

Covers: fresh-DB table creation at the current schema version, the
record/list/clear service round-trip, the ace-step-* backfill from
audio_files (idempotent), and the GET/DELETE /api/music-gen/history
endpoints the Music Gen page merges over its localStorage cache.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core import connection as connection_module  # noqa: E402
from app.core import database as database_module  # noqa: E402
from app.core import migrations as migrations_module  # noqa: E402
from app.main import app  # noqa: E402
from app.services.music_generation_history import (  # noqa: E402
    clear_music_generation_history,
    list_music_generation_history,
    record_music_generation,
)


@pytest.fixture
def music_history_db(monkeypatch, tmp_path):
    """Throwaway initialized DB shared by migrations, service, endpoints."""
    db_path = tmp_path / "music_history_test.db"
    monkeypatch.setattr(connection_module, "DB_PATH", db_path)
    monkeypatch.setattr(database_module, "DB_PATH", db_path)
    monkeypatch.setattr(migrations_module, "DB_PATH", db_path)
    migrations_module.init_db(db_path)
    yield db_path
    connection_module.close_pooled_connections()


@pytest.fixture
async def client(music_history_db):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def test_fresh_db_has_history_table_at_current_version(music_history_db):
    with sqlite3.connect(music_history_db) as conn:
        assert migrations_module.get_schema_version(conn) == migrations_module.SCHEMA_VERSION
        assert migrations_module.SCHEMA_VERSION == 35
        cols = {r[1] for r in conn.execute("PRAGMA table_info(music_generation_history)")}
    assert {
        "id",
        "output_name",
        "style",
        "lyrics",
        "instrumental",
        "status",
        "error_message",
        "duration_seconds",
        "seed",
        "created_at",
    } <= cols


def test_record_list_clear_round_trip(music_history_db):
    record_music_generation(
        style="calm synthwave",
        instrumental=True,
        status="completed",
        output_name="my-track",
        display_name="my-track",
        filename="my-track.wav",
        model="acestep-v15-sft",
        duration_seconds=42.5,
        audio_duration=60,
        bpm=100,
        key_scale="Am",
        inference_steps=8,
        cfg_scale=7.0,
        seed=123,
    )
    record_music_generation(
        style="broken",
        status="failed",
        error_message="engine exploded",
        output_name="bad-track",
    )
    entries, total = list_music_generation_history(limit=25)
    assert total == 2
    assert (
        entries[0]["style"] == "broken"
    )  # newest first (insertion order tie-broken by rowid desc via later insert)
    ok = entries[1]
    assert ok["status"] == "completed"
    assert ok["instrumental"] is True
    assert ok["filename"] == "my-track.wav"
    assert ok["seed"] == 123
    assert ok["bpm"] == 100

    assert clear_music_generation_history() == 2
    entries, total = list_music_generation_history()
    assert (entries, total) == ([], 0)


def test_v35_backfill_only_ace_step_files_and_is_idempotent(music_history_db):
    """_migrate_v35 backfills auto-named ace-step-* audio_files only."""
    with sqlite3.connect(music_history_db) as conn:
        conn.execute(
            "INSERT INTO audio_files (id, filename, original_name, stored_path,"
            " display_name, duration, created_at)"
            " VALUES ('a1', 'ace-step-20260101-1200.wav', 'ace-step-20260101-1200.wav',"
            " 'output/audio/ace-step-20260101-1200.wav', 'ace-step-20260101-1200',"
            " 180.0, '2026-01-01T12:00:00')"
        )
        conn.execute(
            "INSERT INTO audio_files (id, filename, original_name, stored_path,"
            " display_name, duration, created_at)"
            " VALUES ('a2', 'user-upload.wav', 'user-upload.wav',"
            " 'output/audio/user-upload.wav', 'user-upload', 10.0, '2026-01-02T12:00:00')"
        )
        conn.execute("DELETE FROM music_generation_history")
        conn.commit()
        migrations_module._migrate_v35(conn)
        migrations_module._migrate_v35(conn)  # idempotent re-run
        conn.commit()
        rows = conn.execute(
            "SELECT output_name, filename, status FROM music_generation_history"
        ).fetchall()
    assert rows == [("ace-step-20260101-1200", "ace-step-20260101-1200.wav", "completed")]


@pytest.mark.asyncio
async def test_history_endpoints(client):
    record_music_generation(
        style="endpoint track",
        status="completed",
        output_name="ep-track",
        filename="ep-track.wav",
        model="acestep-v15-sft",
    )
    res = await client.get("/api/music-gen/history")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    assert body["entries"][0]["output_name"] == "ep-track"
    assert body["entries"][0]["style"] == "endpoint track"

    res = await client.delete("/api/music-gen/history")
    assert res.status_code == 200
    assert res.json()["cleared"] == 1

    res = await client.get("/api/music-gen/history")
    assert res.json() == {"entries": [], "total": 0}
