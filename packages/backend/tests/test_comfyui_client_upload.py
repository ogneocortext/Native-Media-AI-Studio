"""ComfyUI client upload content type (T-PLT-135).

upload_image_bytes historically declared every upload as image/png in
the multipart body, whatever the actual bytes were. The declared type
now follows the filename extension; these tests pin the mapping and
the wiring through a recording FormData and a fake session (no
network).
"""

from __future__ import annotations

from typing import ClassVar

import aiohttp
import pytest

from app.core import comfyui_client
from app.core.comfyui_client import _image_content_type, upload_image_bytes


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("frame.png", "image/png"),
        ("photo.jpg", "image/jpeg"),
        ("photo.jpeg", "image/jpeg"),
        ("PHOTO.JPG", "image/jpeg"),
        ("anim.webp", "image/webp"),
        ("anim.gif", "image/gif"),
        ("scan.bmp", "image/bmp"),
        ("photo.avif", "image/avif"),
        ("no_extension", "image/png"),
        ("archive.tiff", "image/png"),
    ],
)
def test_image_content_type_mapping(filename, expected):
    assert _image_content_type(filename) == expected


class _FakeResponse:
    status = 200

    async def json(self):
        return {"name": "stored.png"}

    async def text(self):
        return ""


class _FakePost:
    async def __aenter__(self):
        return _FakeResponse()

    async def __aexit__(self, *exc):
        return False


class _FakeSession:
    def __init__(self):
        self.posts: list[str] = []

    def post(self, url, *, data, timeout):
        self.posts.append(url)
        return _FakePost()


class _RecordingFormData(aiohttp.FormData):
    recorded: ClassVar[list[tuple[str, dict]]] = []

    def add_field(self, name, value, **kwargs):
        type(self).recorded.append((name, kwargs))
        super().add_field(name, value, **kwargs)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("filename", "expected"),
    [("photo.jpg", "image/jpeg"), ("frame.png", "image/png"), ("anim.webp", "image/webp")],
)
async def test_upload_image_bytes_declares_type_from_filename(monkeypatch, filename, expected):
    _RecordingFormData.recorded = []
    monkeypatch.setattr(comfyui_client.aiohttp, "FormData", _RecordingFormData)
    session = _FakeSession()
    result = await upload_image_bytes(
        "http://127.0.0.1:9", b"\xff\xd8\xff", filename=filename, session=session
    )
    assert result == {"name": "stored.png"}
    assert session.posts == ["http://127.0.0.1:9/upload/image"]
    name, kwargs = _RecordingFormData.recorded[0]
    assert name == "image"
    assert kwargs["filename"] == filename
    assert kwargs["content_type"] == expected
