"""T-PLT-48: ComfyUI image-prep helper + upload-seam wiring.

Covers:
- prepare_image_for_comfyui pass-through (no dims -> identical object),
  explicit resize, single-dim aspect preservation, invalid dims/input.
- CudaImageProcessor CPU fallback honoring channel_first and applying
  neg_one exactly once (the pre-fix CPU path ignored channel_first and
  double-applied neg_one around the PIL resize).
- Endpoint seam: optional width/height form fields prep the upload;
  absent dims the bytes pass through unchanged.
- Adapter seam: width/height declared in job params prep the I2V
  upload; undeclared params upload the original file.
"""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from app.services.cuda import processor as cuda_processor
from app.services.cuda.processor import CudaImageProcessor, prepare_image_for_comfyui


def _png_bytes(w: int, h: int, color=(200, 30, 30)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def _dims(data: bytes) -> tuple[int, int, str]:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img.size[0], img.size[1], img.format or ""


# ---------------------------------------------------------------------------
# Helper contract
# ---------------------------------------------------------------------------


def test_no_dims_is_exact_passthrough():
    data = _png_bytes(100, 50)
    assert prepare_image_for_comfyui(data) is data


def test_explicit_dims_resize_to_png():
    out = prepare_image_for_comfyui(_png_bytes(100, 50), width=40, height=20)
    w, h, fmt = _dims(out)
    assert (w, h) == (40, 20)
    assert fmt == "PNG"


def test_single_dim_preserves_aspect():
    out = prepare_image_for_comfyui(_png_bytes(100, 50), width=40)
    assert _dims(out)[:2] == (40, 20)
    out = prepare_image_for_comfyui(_png_bytes(100, 50), height=25)
    assert _dims(out)[:2] == (50, 25)


@pytest.mark.parametrize("kwargs", [{"width": 0}, {"width": -3}, {"height": 0}, {"width": "800"}])
def test_invalid_dims_raise(kwargs):
    with pytest.raises(ValueError):
        prepare_image_for_comfyui(_png_bytes(10, 10), **kwargs)


def test_undecodable_bytes_raise():
    with pytest.raises(ValueError):
        prepare_image_for_comfyui(b"not an image", width=10, height=10)


def test_helper_logs_when_prep_runs(caplog):
    prepare_image_for_comfyui(_png_bytes(100, 50), width=40, height=20)
    assert "ComfyUI image prep" in caplog.text


# ---------------------------------------------------------------------------
# CudaImageProcessor CPU fallback contract (forced)
# ---------------------------------------------------------------------------


@pytest.fixture
def cpu_only(monkeypatch):
    monkeypatch.setattr(cuda_processor, "_CUDA_AVAILABLE", False)


def test_cpu_preprocess_channel_first(cpu_only):
    img = np.full((50, 100, 3), 128, dtype=np.uint8)
    out = CudaImageProcessor().preprocess(img, target_size=(20, 40), channel_first=True)
    assert out.shape == (3, 20, 40)


def test_cpu_preprocess_hwc_when_not_channel_first(cpu_only):
    img = np.full((50, 100, 3), 128, dtype=np.uint8)
    out = CudaImageProcessor().preprocess(img, target_size=(20, 40), channel_first=False)
    assert out.shape == (20, 40, 3)


def test_cpu_preprocess_neg_one_applied_once(cpu_only):
    # Solid 128-gray: zero_one mean ~0.502 -> neg_one ~0.004. The old
    # double-apply (pre-resize + post-resize with clipping between)
    # produced ~-0.99; this pins single application.
    img = np.full((10, 10, 3), 128, dtype=np.uint8)
    out = CudaImageProcessor().preprocess(
        img, normalize="neg_one", channel_first=False, target_size=(10, 10)
    )
    assert out.min() >= -1.0 and out.max() <= 1.0
    assert abs(float(out.mean()) - (128 / 255 * 2 - 1)) < 0.02


def test_prep_cpu_fallback_same_dims_and_format(cpu_only):
    out = prepare_image_for_comfyui(_png_bytes(100, 50), width=40, height=20)
    w, h, fmt = _dims(out)
    assert (w, h) == (40, 20)
    assert fmt == "PNG"


# ---------------------------------------------------------------------------
# Endpoint seam (multipart width/height fields)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


class _CaptureUpload:
    """Fake for comfyui_client.upload_image_bytes (endpoint seam)."""

    def __init__(self):
        self.captured: list[tuple[bytes, str]] = []

    async def __call__(self, base_url, data, *, filename, **kwargs):
        self.captured.append((data, filename))
        return {"name": filename}


@pytest.fixture
def capture_upload(monkeypatch):
    from app.api import integrations_comfyui

    cap = _CaptureUpload()
    monkeypatch.setattr(integrations_comfyui._cu, "upload_image_bytes", cap)
    return cap


def test_endpoint_preps_when_dims_declared(client, capture_upload):
    src = _png_bytes(100, 50)
    r = client.post(
        "/api/integrations/comfyui/upload-image",
        files={"image": ("in.png", src, "image/png")},
        data={"width": "40", "height": "20"},
    )
    assert r.status_code == 200, r.text
    uploaded, stored_name = capture_upload.captured[0]
    assert _dims(uploaded)[:2] == (40, 20)
    assert stored_name == "in.png"


def test_endpoint_passthrough_without_dims(client, capture_upload):
    src = _png_bytes(100, 50)
    r = client.post(
        "/api/integrations/comfyui/upload-image",
        files={"image": ("in.png", src, "image/png")},
    )
    assert r.status_code == 200, r.text
    uploaded, stored_name = capture_upload.captured[0]
    assert uploaded == src
    # T-PLT-134: the stored name is the client's own filename, not the
    # random temp name the old temp-file round-trip produced.
    assert stored_name == "in.png"


def test_endpoint_rejects_invalid_dim(client, capture_upload):
    r = client.post(
        "/api/integrations/comfyui/upload-image",
        files={"image": ("in.png", _png_bytes(10, 10), "image/png")},
        data={"width": "0"},
    )
    assert r.status_code == 400
    assert capture_upload.captured == []


# ---------------------------------------------------------------------------
# Adapter seam (job-declared width/height prep the I2V upload)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_adapter_i2v_preps_upload_when_dims_declared(tmp_path, monkeypatch):
    from app.adapters import comfyui as adapter_mod

    src = tmp_path / "frame.png"
    src.write_bytes(_png_bytes(100, 50))

    captured: dict[str, tuple[bytes, str]] = {}

    async def fake_upload_bytes(base_url, data, *, filename, **kwargs):
        captured["data"] = (data, filename)
        return {"name": filename}

    monkeypatch.setattr(adapter_mod._cu, "upload_image_bytes", fake_upload_bytes)

    adapter = adapter_mod.ComfyUIAdapter(base_url="http://127.0.0.1:9")

    def _stop_after_upload(*args, **kwargs):
        raise RuntimeError("stop after upload")

    monkeypatch.setattr(adapter, "_build_i2v_workflow", _stop_after_upload)

    with pytest.raises(RuntimeError, match="stop after upload"):
        await adapter._generate_video(
            {
                "prompt": "x",
                "image_path": str(src),
                "width": 40,
                "height": 20,
                "num_frames": 8,
            }
        )

    uploaded, stored_name = captured["data"]
    assert _dims(uploaded)[:2] == (40, 20)
    assert stored_name == "frame.png"


@pytest.mark.asyncio
async def test_adapter_i2v_passthrough_without_declared_dims(tmp_path, monkeypatch):
    from app.adapters import comfyui as adapter_mod

    src = tmp_path / "frame.png"
    original = _png_bytes(100, 50)
    src.write_bytes(original)

    captured: dict[str, bytes] = {}

    async def fake_upload(base_url, path, **kwargs):
        from pathlib import Path

        captured["data"] = Path(path).read_bytes()
        return {"name": Path(path).name}

    monkeypatch.setattr(adapter_mod._cu, "upload_image", fake_upload)
    adapter = adapter_mod.ComfyUIAdapter(base_url="http://127.0.0.1:9")
    monkeypatch.setattr(
        adapter, "_build_i2v_workflow", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("stop"))
    )

    with pytest.raises(RuntimeError, match="stop"):
        await adapter._generate_video(
            {"prompt": "x", "image_path": str(src), "num_frames": 8}
        )

    assert captured["data"] == original
