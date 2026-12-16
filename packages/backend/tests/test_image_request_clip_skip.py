"""T-PLT-202: clip_skip on the image request model + sidecar sync helper.

The request model must carry clip_skip to the adapter only when it is an
actual skip (2+), and the output sync must bring a generated image's JSON
sidecar (which carries the model attribution) across with the image.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models.generation import ImageGenerationRequest  # noqa: E402


def test_clip_skip_defaults_off_and_stays_out_of_params():
    req = ImageGenerationRequest(prompt="x")
    assert req.clip_skip == 1
    assert "clip_skip" not in req.to_adapter_params()


def test_clip_skip_two_reaches_adapter_params():
    req = ImageGenerationRequest(prompt="x", clip_skip=2)
    assert req.to_adapter_params()["clip_skip"] == 2


def test_clip_skip_out_of_range_rejected():
    with pytest.raises(ValueError):
        ImageGenerationRequest(prompt="x", clip_skip=0)
    with pytest.raises(ValueError):
        ImageGenerationRequest(prompt="x", clip_skip=13)


def test_copy_sidecar_for_image(tmp_path):
    from app.core.background_tasks import _copy_sidecar_for_image

    src_dir = tmp_path / "comfy"
    dest_dir = tmp_path / "library"
    src_dir.mkdir()
    dest_dir.mkdir()
    img = src_dir / "NativeMediaAI_00001_.png"
    img.write_bytes(b"png")
    # No sidecar yet: nothing to copy.
    assert _copy_sidecar_for_image(img, dest_dir) is False
    sidecar = src_dir / "NativeMediaAI_00001_.json"
    sidecar.write_text(
        '{"model": "pony-diffusion-v6-xl.safetensors"}', encoding="utf-8"
    )
    assert _copy_sidecar_for_image(img, dest_dir) is True
    copied = dest_dir / sidecar.name
    assert copied.read_text(encoding="utf-8") == sidecar.read_text(encoding="utf-8")
    # A second pass with an identical sidecar already in place is a no-op.
    assert _copy_sidecar_for_image(img, dest_dir) is False
