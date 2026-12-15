"""Live characterisation tests for ComfyUI image generation models.

Each image checkpoint installed on this host gets its own test, so an
installed but never-run checkpoint is visible as an explicit gap rather than
an implicit assumption. Modeled on ``test_ollama_live.py``:

* Marked ``@pytest.mark.integration`` — excluded from the default gate
  (``-m "not integration"``), so **nothing runs before a commit**.
* Skips automatically when ComfyUI isn't reachable — no hard dependency.
* One test per checkpoint; each submits a minimal txt2img workflow via
  ``ComfyUIAdapter._generate_image`` (which polls ComfyUI history until
  completion) and asserts an image output is returned. ``_generate_image``
  raises on failure (timeout, error), so a return means success.

Run explicitly: ``python -m pytest -m integration packages/backend/tests/test_comfyui_image_live.py``
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.request

import pytest

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")))

COMFYUI_URL = os.environ.get("NMA_COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
FORCE = os.environ.get("NMA_COMFYUI_TESTS") == "1"

# Image checkpoints on disk that lack per-model functional tests.
# SD1.5 (v1-5-pruned-emaonly) is excluded — it's the AnimateDiff base only
# and prompt-drifts on general txt2img (verified 2026-12 smoke test).
IMAGE_CHECKPOINTS = [
    "animagine-xl-4.0.safetensors",
    "Illustrious-XL-v2.0.safetensors",
]


def _comfyui_reachable() -> bool:
    try:
        with urllib.request.urlopen(f"{COMFYUI_URL}/system_stats", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (FORCE or _comfyui_reachable()),
        reason=f"no ComfyUI at {COMFYUI_URL} (set NMA_COMFYUI_TESTS=1 to require it)",
    ),
]


def _generate_image(ckpt_name: str) -> dict:
    """Submit a minimal txt2img workflow to live ComfyUI and wait for completion."""
    from app.adapters.comfyui import ComfyUIAdapter
    from app.core.comfyui_client import close_shared_session

    adapter = ComfyUIAdapter(base_url=COMFYUI_URL, mock_mode=False)
    try:
        return asyncio.run(adapter._generate_image({
            "prompt": "a simple red sphere on a white background, studio lighting",
            "ckpt_name": ckpt_name,
            "steps": 4,
            "cfg_scale": 1.0,
            "width": 512,
            "height": 512,
            "sampler_name": "euler",
            "seed": 42,
        }))
    finally:
        # Close the shared aiohttp session so the next asyncio.run() gets a
        # fresh event loop + session. Without this, the session cached in
        # core/http._sessions stays bound to the closed loop and the next
        # test raises "Event loop is closed".
        asyncio.run(close_shared_session())


@pytest.mark.parametrize("ckpt_name", IMAGE_CHECKPOINTS)
def test_image_checkpoint_generates(ckpt_name: str):
    """Each installed image checkpoint generates an image via ComfyUI."""
    result = _generate_image(ckpt_name)
    # _generate_image raises (TimeoutError / RuntimeError) on failure,
    # so reaching here means generation completed.
    image = result.get("image")
    assert isinstance(image, str) and len(image) > 0, (
        f"{ckpt_name} returned no image data: {result!r}"
    )


def test_all_installed_image_checkpoints_are_covered():
    """Guard: every installed SD-family checkpoint has a test in this file.

    If a new image checkpoint is installed, add it to IMAGE_CHECKPOINTS above
    so it gets per-model coverage instead of silently going untested.
    """
    try:
        with urllib.request.urlopen(
            f"{COMFYUI_URL}/object_info/CheckpointLoaderSimple", timeout=10
        ) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:
        pytest.skip("cannot reach ComfyUI /object_info")

    options = data.get("CheckpointLoaderSimple", {}).get("input", {}).get("required", {})
    ckpt_options = options.get("ckpt_name", [[], {}])[0] if isinstance(
        options.get("ckpt_name"), list
    ) else []
    if not ckpt_options:
        pytest.skip("ComfyUI did not list checkpoint options")

    # Only count actual SD-family image checkpoints: top-level .safetensors
    # or .ckpt files in the checkpoints directory. Exclude auxiliary files
    # for video/3D/CLIP models that ComfyUI also advertises (LatentSync,
    # point-e, shap-e, clip-vit-l14) and non-checkpoint extensions (.pt).
    non_image_keywords = (
        "latentsync", "point-e", "shap-e", "clip-vit", "hunyuan", "wan",
        "kandinsky", "triposr", "stable-fast", "ltx", "animate", "motion",
        "v1-5-pruned", "sd_v1-5", "sd1.5",
    )
    installed_image = [
        name for name in ckpt_options
        if isinstance(name, str)
        and name.endswith((".safetensors", ".ckpt"))
        and "/" not in name and "\\" not in name
        and not any(
            kw in name.lower() for kw in non_image_keywords
        )
    ]
    missing = [m for m in installed_image if m not in IMAGE_CHECKPOINTS]
    assert not missing, (
        f"installed image checkpoints without per-model tests: {missing}; "
        "add them to IMAGE_CHECKPOINTS"
    )
