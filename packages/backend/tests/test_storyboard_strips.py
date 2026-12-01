"""Tests for the frame strip store and its API.

Hermetic: the strips dir is pointed at a tmp_path fixture, and frame
images are tiny PIL-generated PNGs, so order, tray, and preview behavior
are exercised without any real media.
"""

from __future__ import annotations

import io

import pytest
from PIL import Image


@pytest.fixture
def strip_storage(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """Point the strip store at a temp dir."""
    import app.services.storyboard_strips as strips_mod

    monkeypatch.setattr(strips_mod, "STRIPS_DIR", tmp_path / "strips")
    return strips_mod


@pytest.fixture
def client(strip_storage):
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(buffer, format="PNG")
    return buffer.getvalue()


def _add_frame(strips_mod, strip_id: str, name: str, color: tuple[int, int, int]) -> str:
    stored = strips_mod.store_frame(strip_id, name, _png_bytes(color))
    strips_mod.register_uploaded_frames(strip_id, [stored])
    return stored


def test_create_and_upload_first_frames_land_in_strip(strip_storage):
    strip = strip_storage.create_strip("Couch Scene")
    assert strip["frames"] == []
    assert strip["revision"] == 1
    first = strip_storage.store_frame(strip["id"], "01 The Room.png", _png_bytes((200, 30, 30)))
    second = strip_storage.store_frame(strip["id"], "02 The Look.png", _png_bytes((30, 30, 200)))
    strip_storage.register_uploaded_frames(strip["id"], [first, second])
    record = strip_storage.load_strip(strip["id"])
    assert [f["file"] for f in record["frames"]] == ["01-the-room.png", "02-the-look.png"]
    assert record["tray"] == []


def test_later_uploads_land_in_tray(strip_storage):
    strip = strip_storage.create_strip("Tray Rules")
    _add_frame(strip_storage, strip["id"], "a.png", (1, 2, 3))
    _add_frame(strip_storage, strip["id"], "b.png", (4, 5, 6))
    record = strip_storage.load_strip(strip["id"])
    assert [f["file"] for f in record["frames"]] == ["a.png"]
    assert [f["file"] for f in record["tray"]] == ["b.png"]


def test_reorder_is_a_record_edit_and_creates_no_files(strip_storage, tmp_path):
    strip = strip_storage.create_strip("Reorder")
    _add_frame(strip_storage, strip["id"], "a.png", (200, 0, 0))
    _add_frame(strip_storage, strip["id"], "b.png", (0, 0, 200))
    record = strip_storage.load_strip(strip["id"])
    # Move b from the tray into the strip, then swap the order.
    record["frames"].append(record["tray"].pop(0))
    record["frames"] = list(reversed(record["frames"]))
    frames_dir = tmp_path / "strips" / strip["id"] / "frames"
    before = sorted(p.name for p in frames_dir.iterdir())
    saved = strip_storage.save_strip(strip["id"], record)
    after = sorted(p.name for p in frames_dir.iterdir())
    assert before == after == ["a.png", "b.png"]
    assert [f["file"] for f in saved["frames"]] == ["b.png", "a.png"]
    assert saved["revision"] == record["revision"] + 1


def test_save_refuses_missing_and_duplicate_files(strip_storage):
    strip = strip_storage.create_strip("Refusals")
    _add_frame(strip_storage, strip["id"], "a.png", (9, 9, 9))
    record = strip_storage.load_strip(strip["id"])
    record["frames"] = [{"file": "ghost.png", "label": "Ghost", "hold": 1.0}]
    with pytest.raises(ValueError, match="missing frame file"):
        strip_storage.save_strip(strip["id"], record)
    record = strip_storage.load_strip(strip["id"])
    record["tray"] = [{"file": "a.png", "label": "Dupe", "hold": 1.0}]
    with pytest.raises(ValueError, match="more than once"):
        strip_storage.save_strip(strip["id"], record)


def test_store_frame_sanitizes_and_dedupes(strip_storage):
    strip = strip_storage.create_strip("Names")
    first = strip_storage.store_frame(strip["id"], "../../My Frame!.PNG", _png_bytes((1, 1, 1)))
    second = strip_storage.store_frame(strip["id"], "My Frame!.png", _png_bytes((2, 2, 2)))
    assert first == "my-frame.png"
    assert second == "my-frame-2.png"
    with pytest.raises(ValueError, match="unsupported"):
        strip_storage.store_frame(strip["id"], "notes.txt", b"nope")


def test_frame_file_path_guards_traversal(strip_storage):
    strip = strip_storage.create_strip("Guards")
    _add_frame(strip_storage, strip["id"], "a.png", (3, 3, 3))
    assert strip_storage.frame_file_path(strip["id"], "a.png") is not None
    assert strip_storage.frame_file_path(strip["id"], "../strip.json") is None
    assert strip_storage.frame_file_path(strip["id"], "missing.png") is None


def test_preview_follows_record_order(strip_storage):
    strip = strip_storage.create_strip("Preview Order")
    _add_frame(strip_storage, strip["id"], "red.png", (220, 20, 20))
    _add_frame(strip_storage, strip["id"], "blue.png", (20, 20, 220))
    record = strip_storage.load_strip(strip["id"])
    record["frames"].append(record["tray"].pop(0))
    strip_storage.save_strip(strip["id"], record)

    def edge_colors() -> tuple[tuple[int, ...], tuple[int, ...]]:
        path = strip_storage.build_preview(strip["id"])
        with Image.open(path) as preview:
            rgb = preview.convert("RGB")
            left = rgb.getpixel((12, rgb.height // 2))
            right = rgb.getpixel((rgb.width - 12, rgb.height // 2))
        return left, right

    left, right = edge_colors()
    assert left[0] > 150 and right[2] > 150  # red tile left, blue tile right
    record = strip_storage.load_strip(strip["id"])
    record["frames"] = list(reversed(record["frames"]))
    strip_storage.save_strip(strip["id"], record)
    left, right = edge_colors()
    assert left[2] > 150 and right[0] > 150  # swapped with the record


def test_api_round_trip(client):
    created = client.post("/api/storyboards/strips", json={"title": "API Strip"})
    assert created.status_code == 200
    strip_id = created.json()["id"]
    uploaded = client.post(
        f"/api/storyboards/strips/{strip_id}/frames",
        files=[("files", ("one.png", _png_bytes((10, 200, 10)), "image/png"))],
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["strip"]["frames"][0]["file"] == "one.png"
    frame = client.get(f"/api/storyboards/strips/{strip_id}/frame/one.png")
    assert frame.status_code == 200
    preview = client.get(f"/api/storyboards/strips/{strip_id}/preview")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/png"
    missing = client.get("/api/storyboards/strips/nope")
    assert missing.status_code == 404
