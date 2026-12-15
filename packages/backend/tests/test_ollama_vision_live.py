"""Live characterisation tests for Ollama vision models.

Each vision model installed on this host gets its own test, so an installed
but never-run model is visible as an explicit gap rather than an implicit
assumption. Modeled on ``test_ollama_live.py``:

* Marked ``@pytest.mark.integration`` — excluded from the default gate
  (``-m "not integration"``), so **nothing runs before a commit**.
* Skips automatically when Ollama isn't reachable — no hard dependency.
* One test per model; each sends a *real* image from the media library and
  asserts a non-empty response, pinning that the model actually answers
  vision prompts.

Run explicitly: ``python -m pytest -m integration packages/backend/tests/test_ollama_vision_live.py``
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")))

OLLAMA_URL = os.environ.get("NMA_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
FORCE = os.environ.get("NMA_OLLAMA_TESTS") == "1"

# Vision models installed on this host that lack per-model functional tests.
# Includes bonsai-2:9b / bonsai-2:4b — listed as vision-capable
# (tools+thinking+vision) in docs/agents/local-model-inventory.md but never
# functionally tested for image input.
VISION_MODELS = [
    "gemma4:e2b-it-qat",
    "qwen3-vl:4b-instruct",
    "moondream:latest",
    "bonsai-2:9b",
    "bonsai-2:4b",
]

# Real images from the media library — one PNG, one WebP, one JPEG — so the
# tests exercise actual user content rather than a generated placeholder.
MEDIA_LIBRARY = Path(
    os.environ.get(
        "NMA_MEDIA_LIBRARY",
        os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "..", "output", "images"),
        ),
    )
)
_TEST_IMAGES = [
    MEDIA_LIBRARY / "NativeMediaAI_00006_.png",
    MEDIA_LIBRARY / "maya-avatar-canonical-2026-11-10.webp",
    MEDIA_LIBRARY / "maya-avatar-gemini-v3-avatar-cut-2026-11-10.jpg",
]


def _ollama_reachable() -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/version", timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (FORCE or _ollama_reachable()),
        reason=f"no Ollama at {OLLAMA_URL} (set NMA_OLLAMA_TESTS=1 to require it)",
    ),
]


def _image_b64(path: Path) -> str:
    """Read an image file and return its base64 data URI payload."""
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _vision_chat(model: str, image_b64: str) -> dict:
    """POST a vision chat request to the live server and return the parsed body."""
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": "What do you see in this image? Reply with a short phrase.",
                "images": [image_b64],
            }
        ],
        "stream": False,
        "think": False,
    }
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


@pytest.mark.parametrize("model", VISION_MODELS)
@pytest.mark.parametrize("image_path", _TEST_IMAGES, ids=lambda p: p.name)
def test_vision_model_answers(model: str, image_path: Path):
    """Each installed vision model answers a vision prompt with content."""
    if not image_path.exists():
        pytest.skip(f"media library image not found: {image_path}")
    body = _vision_chat(model, _image_b64(image_path))
    message = body.get("message", {}) or {}
    content = message.get("content", "")
    assert isinstance(content, str) and content.strip(), (
        f"{model} returned empty content for {image_path.name}: {body!r}"
    )
    assert body.get("model") == model, (
        f"expected model {model}, server echoed {body.get('model')!r}"
    )
    assert body.get("done") is True, f"{model} did not report done=True"


def test_all_installed_vision_models_are_covered():
    """Guard: every installed vision model has a test in this file.

    If a new vision model is installed, add it to VISION_MODELS above so it
    gets per-model coverage instead of silently going untested.
    """
    try:
        with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=10) as r:
            models = json.loads(r.read().decode("utf-8")).get("models", [])
    except Exception:
        pytest.skip("cannot reach Ollama /api/tags")

    local = [m for m in models
             if not (m.get("remote_host") or m.get("remote_model"))]
    installed_vision = [
        m["name"] for m in local
        if any(vm in m["name"] for vm in ("gemma4", "qwen3-vl", "moondream", "bonsai-2", "vision"))
    ]
    missing = [m for m in installed_vision if m not in VISION_MODELS]
    assert not missing, (
        f"installed vision models without per-model tests: {missing}; "
        "add them to VISION_MODELS"
    )
