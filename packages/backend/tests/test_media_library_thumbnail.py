"""Tests for the media-library thumbnail endpoint (T-PLT-211).

Image cards used to load full originals; the endpoint serves a cached
downscaled JPEG instead. Covers generation, the small-image passthrough,
the cache, and the 404 paths.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import config as app_config  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def output_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(app_config, "output_dir", str(tmp_path))
    big = tmp_path / "images" / "big.png"
    big.parent.mkdir(parents=True)
    Image.new("RGB", (1600, 1200), (120, 40, 200)).save(big)
    small = tmp_path / "images" / "small.png"
    Image.new("RGB", (200, 150), (10, 200, 90)).save(small)
    return tmp_path


@pytest.fixture
async def client(output_dir):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_thumbnail_downscales_and_caches(client, output_dir):
    resp = await client.get("/api/media-library/thumbnail/images/big.png")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("image/jpeg")
    thumbs = list((output_dir / "thumbnails").glob("*.jpg"))
    assert len(thumbs) == 1
    with Image.open(thumbs[0]) as thumb:
        assert max(thumb.size) == 480
    # Second request serves the same single cache file.
    resp2 = await client.get("/api/media-library/thumbnail/images/big.png")
    assert resp2.status_code == 200
    assert len(list((output_dir / "thumbnails").glob("*.jpg"))) == 1


async def test_small_image_served_as_is(client, output_dir):
    resp = await client.get("/api/media-library/thumbnail/images/small.png")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("image/png")
    assert not (output_dir / "thumbnails").exists()


async def test_thumbnail_404s(client):
    assert (await client.get("/api/media-library/thumbnail/images/nope.png")).status_code == 404
    assert (await client.get("/api/media-library/thumbnail/images/big.wav")).status_code == 404
    assert (await client.get("/api/media-library/thumbnail/../secret.png")).status_code == 404


async def test_transparent_image_composites_over_black(client, output_dir):
    ghost = output_dir / "images" / "ghost.png"
    # Fully transparent red: dropping alpha would serve red, compositing
    # over the dark card tile serves black.
    Image.new("RGBA", (1200, 900), (255, 0, 0, 0)).save(ghost)
    resp = await client.get("/api/media-library/thumbnail/images/ghost.png")
    assert resp.status_code == 200
    thumbs = list((output_dir / "thumbnails").glob("*.jpg"))
    assert len(thumbs) == 1
    with Image.open(thumbs[0]) as thumb:
        assert thumb.convert("RGB").getpixel((5, 5))[0] < 16
    # No temp files survive a finished generation.
    assert not list((output_dir / "thumbnails").glob("*.tmp.jpg"))
