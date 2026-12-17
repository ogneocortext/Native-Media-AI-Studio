"""Tests for the media library organization API (``/api/media-library/*``).

Covers favorites, collections, tags and soft-delete trash, plus the migration
that creates the underlying SQLite tables (regression: the media tables were
previously created out-of-band and no migration ever created them, so a fresh
database failed every ``/api/media-library/*`` endpoint with ``no such table``).
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core import connection as connection_module  # noqa: E402
from app.core import database as database_module  # noqa: E402
from app.core import migrations as migrations_module  # noqa: E402
from app.core.config import config as app_config  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def media_db(monkeypatch, tmp_path):
    """Point every DB path reference at a throwaway file and initialize it.

    ``init_db`` reads ``migrations.DB_PATH`` (== ``connection.DB_PATH``) rather
    than its ``db_path`` argument once inside ``get_db``, so all three modules
    must point at the temp file for the migration and the endpoints to share one
    database. Ordered before ``client`` in tests so lifespan (if run) also uses
    the temp file.
    """
    db_path = tmp_path / "media_test.db"
    monkeypatch.setattr(connection_module, "DB_PATH", db_path)
    monkeypatch.setattr(database_module, "DB_PATH", db_path)
    monkeypatch.setattr(migrations_module, "DB_PATH", db_path)
    migrations_module.init_db(db_path)
    yield db_path
    connection_module.close_pooled_connections()


@pytest.fixture
async def client(media_db):
    """Async HTTP client against the FastAPI app (no real network)."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ---------------------------------------------------------------------------
# Migration regression: fresh DB gets the media tables
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_init_db_creates_media_tables(media_db):
    """A freshly initialized database contains all six media library tables."""
    with sqlite3.connect(media_db) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'media_%'"
            )
        }
    expected = {
        "media_favorites",
        "media_collections",
        "media_collection_items",
        "media_tags",
        "media_item_tags",
        "media_trash",
    }
    assert expected <= tables, f"missing media tables: {expected - tables}"
    with sqlite3.connect(media_db) as conn:
        assert migrations_module.get_schema_version(conn) == migrations_module.SCHEMA_VERSION


# ---------------------------------------------------------------------------
# Favorites
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_favorite_toggle_round_trip(client):
    path = "audio/track.mp3"

    res = await client.post(f"/api/media-library/favorites/{path}")
    assert res.status_code == 200
    assert res.json()["favorited"] is True

    res = await client.get("/api/media-library/favorites")
    assert res.status_code == 200
    assert path in res.json()

    res = await client.get(f"/api/media-library/favorites/{path}/status")
    assert res.status_code == 200
    assert res.json()["favorited"] is True

    # Toggling again un-favorites.
    res = await client.post(f"/api/media-library/favorites/{path}")
    assert res.status_code == 200
    assert res.json()["favorited"] is False

    res = await client.get(f"/api/media-library/favorites/{path}/status")
    assert res.json()["favorited"] is False


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_collection_crud(client):
    res = await client.post(
        "/api/media-library/collections",
        json={"name": "Beats", "cover_path": None},
    )
    assert res.status_code == 201
    collection = res.json()
    collection_id = collection["id"]
    assert collection["name"] == "Beats"

    res = await client.get("/api/media-library/collections")
    assert res.status_code == 200
    assert any(c["id"] == collection_id for c in res.json())

    res = await client.get(f"/api/media-library/collections/{collection_id}")
    assert res.status_code == 200
    assert res.json()["item_count"] == 0

    # Add an item, then the detail count reflects it.
    await client.post(
        f"/api/media-library/collections/{collection_id}/items",
        json={"relative_path": "audio/track.mp3"},
    )
    res = await client.get(f"/api/media-library/collections/{collection_id}")
    assert res.json()["item_count"] == 1

    res = await client.get(f"/api/media-library/collections/{collection_id}/items")
    assert res.status_code == 200
    body = res.json()
    assert body["items"] == ["audio/track.mp3"]
    assert body["hidden_count"] == 0

    res = await client.put(
        f"/api/media-library/collections/{collection_id}",
        json={"name": "Beats 2", "cover_path": None},
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Beats 2"

    res = await client.delete(f"/api/media-library/collections/{collection_id}")
    assert res.status_code == 204

    res = await client.get(f"/api/media-library/collections/{collection_id}")
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_collection_items_report_hidden_nsfw_members(client):
    """A flagged member leaves the items list but is counted, not vanished.

    Regression (T-PLT-184): the items endpoint filtered NSFW-flagged members
    out silently, so a collection holding a flagged image read as empty and
    the owner's add looked broken even though the membership row existed.
    """
    from app.core import nsfw as nsfw_module

    res = await client.post(
        "/api/media-library/collections",
        json={"name": "Mixed", "cover_path": None},
    )
    assert res.status_code == 201
    collection_id = res.json()["id"]

    await client.post(
        f"/api/media-library/collections/{collection_id}/items",
        json={"relative_path": "images/visible.png"},
    )
    await client.post(
        f"/api/media-library/collections/{collection_id}/items",
        json={"relative_path": "images/flagged.png"},
    )
    nsfw_module.set_flagged("images/flagged.png", flagged=True)

    res = await client.get(f"/api/media-library/collections/{collection_id}/items")
    assert res.status_code == 200
    body = res.json()
    assert body["items"] == ["images/visible.png"]
    assert body["hidden_count"] == 1


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_tags_idempotent_and_per_item(client):
    path = "audio/track.mp3"

    res = await client.post(
        "/api/media-library/tags",
        json={"name": "favorite", "color": "#ef4444"},
    )
    assert res.status_code == 201
    tag = res.json()
    tag_id = tag["id"]
    assert tag["name"] == "favorite"

    # Creating the same name again is idempotent: returns the existing tag.
    res = await client.post(
        "/api/media-library/tags",
        json={"name": "favorite", "color": "#22c55e"},
    )
    assert res.status_code == 201
    assert res.json()["id"] == tag_id

    res = await client.get("/api/media-library/tags")
    assert res.status_code == 200
    assert any(t["id"] == tag_id for t in res.json())

    # Assign to an item.
    await client.post(
        f"/api/media-library/items/{path}/tags/{tag_id}",
    )
    res = await client.get(f"/api/media-library/items/{path}/tags")
    assert res.status_code == 200
    assert [t["id"] for t in res.json()["tags"]] == [tag_id]

    # Replace the item's tags with an empty set.
    res = await client.put(
        f"/api/media-library/items/{path}/tags",
        json={"relative_paths": [path], "tag_ids": []},
    )
    assert res.status_code == 200
    assert res.json()["tags"] == []

    # Remove tag via DELETE.
    await client.post(f"/api/media-library/items/{path}/tags/{tag_id}")
    res = await client.delete(f"/api/media-library/items/{path}/tags/{tag_id}")
    assert res.status_code == 204


@pytest.mark.asyncio
async def test_bulk_add_tag_covers_many_items_once(client):
    res = await client.post(
        "/api/media-library/tags",
        json={"name": "nudes", "color": "#8b5cf6"},
    )
    assert res.status_code == 201
    tag_id = res.json()["id"]

    paths = ["image/a.png", "image/b.png", "image/c.png"]
    res = await client.post(
        "/api/media-library/items/bulk/tags",
        json={"tag_id": tag_id, "relative_paths": paths},
    )
    assert res.status_code == 200
    body = res.json()
    assert body == {"tag_id": tag_id, "added_count": 3, "requested_count": 3}

    # Every item now carries the tag, and the tag lists all three items.
    for path in paths:
        res = await client.get(f"/api/media-library/items/{path}/tags")
        assert [t["id"] for t in res.json()["tags"]] == [tag_id]
    res = await client.get(f"/api/media-library/tags/{tag_id}/items")
    assert sorted(res.json()) == paths

    # A repeat call is a no-op: items that already carry the tag are skipped.
    res = await client.post(
        "/api/media-library/items/bulk/tags",
        json={"tag_id": tag_id, "relative_paths": paths},
    )
    assert res.status_code == 200
    assert res.json()["added_count"] == 0

    # Unknown tag IDs are refused, and an empty path list fails validation.
    res = await client.post(
        "/api/media-library/items/bulk/tags",
        json={"tag_id": "no-such-tag", "relative_paths": paths},
    )
    assert res.status_code == 404
    res = await client.post(
        "/api/media-library/items/bulk/tags",
        json={"tag_id": tag_id, "relative_paths": []},
    )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_bulk_add_tag_refuses_nsfw_flag(client):
    # The nsfw tag is a per-item visibility flag (D79), never a bulk
    # category: the bulk route refuses it even though the tag exists.
    res = await client.post(
        "/api/media-library/tags",
        json={"name": "nsfw", "color": "#ef4444"},
    )
    assert res.status_code == 201
    tag_id = res.json()["id"]

    res = await client.post(
        "/api/media-library/items/bulk/tags",
        json={"tag_id": tag_id, "relative_paths": ["image/a.png"]},
    )
    assert res.status_code == 400


# ---------------------------------------------------------------------------
# Trash (soft delete) + 30-day retention
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_trash_move_restore_purge(client):
    path = "video/clip.mp4"

    res = await client.post(
        "/api/media-library/trash",
        params={"retention_days": 30},
        json={"relative_path": path},
    )
    assert res.status_code == 201
    assert res.json()["file_type"] == "video"  # derived from extension
    assert res.json()["relative_path"] == path

    res = await client.get("/api/media-library/trash")
    assert res.status_code == 200
    assert any(t["relative_path"] == path for t in res.json())

    res = await client.post(f"/api/media-library/trash/{path}/restore")
    assert res.status_code == 200
    assert res.json()["restored"] is True

    res = await client.get("/api/media-library/trash")
    assert all(t["relative_path"] != path for t in res.json())

    # Purge on an item not in trash is 404.
    res = await client.delete(f"/api/media-library/trash/{path}")
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_trash_purge_expired(media_db, client):
    expired_path = "audio/expired.mp3"
    fresh_path = "audio/fresh.mp3"
    now = datetime.now(UTC)

    with connection_module.get_connection() as conn:
        conn.execute(
            "INSERT INTO media_trash (relative_path, file_type, deleted_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (
                expired_path,
                "audio",
                (now - timedelta(days=40)).isoformat(),
                (now - timedelta(days=10)).isoformat(),
            ),
        )
        conn.execute(
            "INSERT INTO media_trash (relative_path, file_type, deleted_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (fresh_path, "audio", now.isoformat(), (now + timedelta(days=20)).isoformat()),
        )

    res = await client.post("/api/media-library/trash/purge-expired")
    assert res.status_code == 200
    assert res.json()["removed"] == 1

    res = await client.get("/api/media-library/trash")
    paths = {t["relative_path"] for t in res.json()}
    assert fresh_path in paths
    assert expired_path not in paths


@pytest.mark.asyncio
async def test_trash_purge_expired_on_list(media_db, client):
    """Listing trash also purges expired records (cleanup-on-read)."""
    expired_path = "audio/expired.mp3"
    now = datetime.now(UTC)

    with connection_module.get_connection() as conn:
        conn.execute(
            "INSERT INTO media_trash (relative_path, file_type, deleted_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (
                expired_path,
                "audio",
                (now - timedelta(days=40)).isoformat(),
                (now - timedelta(days=10)).isoformat(),
            ),
        )

    res = await client.get("/api/media-library/trash")
    assert all(t["relative_path"] != expired_path for t in res.json())


# ---------------------------------------------------------------------------
# T-PLT-175: trash is physical — the file moves, restore moves it back,
# purge deletes it. Before this, every verb only edited the trash table.
# ---------------------------------------------------------------------------


@pytest.fixture
def output_dir(monkeypatch, tmp_path):
    """Point the library's output dir at a throwaway tree."""
    out = tmp_path / "output"
    (out / "images").mkdir(parents=True)
    monkeypatch.setattr(app_config, "output_dir", str(out))
    return out


def _make_file(base: Path, rel: str, content: bytes = b"img") -> Path:
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)
    return p


@pytest.mark.asyncio
async def test_trash_moves_file_and_restore_brings_it_back(client, output_dir):
    live = _make_file(output_dir, "images/pic.png")
    _make_file(output_dir, "images/pic.png.json", b"{}")  # sidecar follows
    parked = output_dir / "trash" / "images" / "pic.png"

    res = await client.post("/api/media-library/trash", json={"relative_path": "images/pic.png"})
    assert res.status_code == 201
    assert not live.exists(), "trashing must move the file out of the library"
    assert parked.exists(), "the file is parked under output/trash/"
    assert (output_dir / "trash" / "images" / "pic.png.json").exists()

    res = await client.post("/api/media-library/trash/images/pic.png/restore")
    assert res.status_code == 200
    assert res.json()["restored"] is True
    assert live.exists(), "restore moves the file back"
    assert not parked.exists()


@pytest.mark.asyncio
async def test_trash_moves_file_behind_a_symlinked_subdir(client, output_dir, tmp_path):
    """T-PLT-200: a library subdir linked to a folder outside output/
    (the owner's video-editor tree is a junction) must still trash
    physically. Path resolution used to reject those paths, so the
    delete recorded success and moved nothing."""
    external = tmp_path / "elsewhere"
    external.mkdir()
    target = external / "clip.mp4"
    target.write_bytes(b"vid")
    link = output_dir / "linked"
    try:
        link.symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable on this platform")

    res = await client.post("/api/media-library/trash", json={"relative_path": "linked/clip.mp4"})
    assert res.status_code == 201
    assert not target.exists(), "trashing must move the file out through the link"
    parked = output_dir / "trash" / "linked" / "clip.mp4"
    assert parked.exists(), "the file is parked under output/trash/"

    res = await client.post("/api/media-library/trash/linked/clip.mp4/restore")
    assert res.status_code == 200
    assert res.json()["restored"] is True
    assert target.exists(), "restore moves the file back through the link"
    assert not parked.exists()


def test_join_under_rejects_traversal(output_dir):
    """The lenient join still refuses paths that escape the base."""
    from app.core.media import _join_under

    assert _join_under(output_dir, "../outside.mp4") is None
    assert _join_under(output_dir, "a/../../outside.mp4") is None
    assert _join_under(output_dir, "video/clip.mp4") == output_dir.resolve() / "video" / "clip.mp4"


@pytest.mark.asyncio
async def test_trash_purge_deletes_the_parked_file(client, output_dir):
    _make_file(output_dir, "images/gone.png")
    await client.post("/api/media-library/trash", json={"relative_path": "images/gone.png"})
    parked = output_dir / "trash" / "images" / "gone.png"
    assert parked.exists()

    res = await client.delete("/api/media-library/trash/images/gone.png")
    assert res.status_code == 204
    assert not parked.exists(), "purge unlinks the parked file"


@pytest.mark.asyncio
async def test_trash_purge_legacy_row_deletes_live_file(client, output_dir, media_db):
    """Rows written before T-PLT-175 never moved their file; purging one
    must still delete the file where it sits."""
    live = _make_file(output_dir, "images/legacy.png")
    now = datetime.now(UTC)
    with connection_module.get_connection() as conn:
        conn.execute(
            "INSERT INTO media_trash (relative_path, file_type, deleted_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            ("images/legacy.png", "image", now.isoformat(), (now + timedelta(days=30)).isoformat()),
        )

    res = await client.delete("/api/media-library/trash/images/legacy.png")
    assert res.status_code == 204
    assert not live.exists()


@pytest.mark.asyncio
async def test_trash_expired_purge_deletes_the_file(client, output_dir, media_db):
    _make_file(output_dir, "images/old.png")
    await client.post("/api/media-library/trash", json={"relative_path": "images/old.png"})
    parked = output_dir / "trash" / "images" / "old.png"
    assert parked.exists()
    now = datetime.now(UTC)
    with connection_module.get_connection() as conn:
        conn.execute(
            "UPDATE media_trash SET expires_at = ? WHERE relative_path = ?",
            ((now - timedelta(days=1)).isoformat(), "images/old.png"),
        )

    res = await client.post("/api/media-library/trash/purge-expired")
    assert res.status_code == 200
    assert res.json()["removed"] == 1
    assert not parked.exists(), "expiry is a real purge, not just bookkeeping"


@pytest.mark.asyncio
async def test_restore_refuses_to_clobber_a_new_file(client, output_dir):
    _make_file(output_dir, "images/clash.png", b"old")
    await client.post("/api/media-library/trash", json={"relative_path": "images/clash.png"})
    _make_file(output_dir, "images/clash.png", b"new")  # regenerated meanwhile

    res = await client.post("/api/media-library/trash/images/clash.png/restore")
    assert res.status_code == 200
    assert res.json()["restored"] is False
    assert (output_dir / "images" / "clash.png").read_bytes() == b"new"
    res = await client.get("/api/media-library/trash")
    assert any(t["relative_path"] == "images/clash.png" for t in res.json())
