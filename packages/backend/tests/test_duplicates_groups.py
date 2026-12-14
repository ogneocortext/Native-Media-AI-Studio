"""Tests for the Media Library duplicates finder (T-PLT-176).

The panel called ``GET /api/outputs/duplicates/groups`` for a route that
did not exist, so FastAPI answered 405 and the finder could never work.
These tests pin the grouping rules (size-first, sha256 only over
same-size candidates, oldest first, wasted bytes) and the route order
that keeps the two-segment path from being captured by ``/{file_type}``
or the DELETE path shape.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api import outputs_endpoints  # noqa: E402
from app.api.outputs_endpoints import find_duplicate_groups, router  # noqa: E402
from app.api.outputs_models import OutputFile  # noqa: E402


def _output(tmp_path: Path, rel: str, content: bytes, created_at: str) -> OutputFile:
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return OutputFile(
        filename=path.name,
        path=str(path),
        relative_path=rel,
        file_type="image",
        size_bytes=len(content),
        created_at=created_at,
    )


def test_exact_duplicates_grouped_oldest_first_with_wasted_bytes(tmp_path):
    newer = _output(tmp_path, "images/copy.png", b"same-bytes", "2026-12-02T00:00:00")
    oldest = _output(tmp_path, "images/original.png", b"same-bytes", "2026-12-01T00:00:00")
    third = _output(tmp_path, "images/third.png", b"same-bytes", "2026-12-03T00:00:00")

    groups = find_duplicate_groups([newer, third, oldest])

    assert len(groups) == 1
    assert groups[0]["files"] == [
        "images/original.png",
        "images/copy.png",
        "images/third.png",
    ]
    assert groups[0]["wasted_bytes"] == len(b"same-bytes") * 2
    assert len(groups[0]["hash"]) == 64


def test_same_size_different_content_not_grouped(tmp_path):
    a = _output(tmp_path, "images/a.png", b"aaaaaaaaaa", "2026-12-01T00:00:00")
    b = _output(tmp_path, "images/b.png", b"bbbbbbbbbb", "2026-12-02T00:00:00")

    assert find_duplicate_groups([a, b]) == []


def test_unique_size_and_missing_files_are_skipped(tmp_path):
    unique = _output(tmp_path, "images/unique.png", b"only-one", "2026-12-01T00:00:00")
    missing = OutputFile(
        filename="gone.png",
        path=str(tmp_path / "images" / "gone.png"),
        relative_path="images/gone.png",
        file_type="image",
        size_bytes=len(b"only-one"),
        created_at="2026-12-02T00:00:00",
    )

    assert find_duplicate_groups([unique, missing]) == []


def test_duplicates_route_declared_before_file_type_route():
    paths = [route.path for route in router.routes]
    assert paths.index("/api/outputs/duplicates/groups") < paths.index(
        "/api/outputs/{file_type}"
    )


@pytest.mark.asyncio
async def test_endpoint_groups_visible_outputs(tmp_path, monkeypatch):
    oldest = _output(tmp_path, "audio.wav", b"riff-data", "2026-12-01T00:00:00")
    copy = _output(tmp_path, "audio-copy.wav", b"riff-data", "2026-12-02T00:00:00")
    monkeypatch.setattr(outputs_endpoints, "visible_outputs", lambda: [copy, oldest])

    groups = await outputs_endpoints.list_duplicate_groups()

    assert groups[0]["files"] == ["audio.wav", "audio-copy.wav"]
    assert groups[0]["wasted_bytes"] == len(b"riff-data")
