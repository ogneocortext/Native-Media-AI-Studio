"""API seam tests for the local image-to-3D CLI pipeline endpoint.

These use FastAPI TestClient and stub the heavy service call. They cover route
wiring, query validation, backend mapping, and the request/response contract
without spending minutes in Hunyuan3D.
"""

import base64

import pytest
from fastapi.testclient import TestClient

from app.services.gen3d.gen3d_service import gen3d_service as service_instance

# 1x1 transparent PNG.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nK8AAAAASUVORK5CYII="
)


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


def _post(client, **params):
    return client.post(
        "/api/3d/generate-image-pipeline",
        files={"file": ("reference.png", PNG, "image/png")},
        params=params,
    )


def test_generate_image_pipeline_forwards_request(client, monkeypatch):
    calls = []

    async def fake_generate_image_pipeline(**kwargs):
        calls.append(kwargs)
        return {
            "success": True,
            "asset": "pipeline_test.glb",
            "budget": {"verdict": "PASS"},
            "pipeline": {"faces_requested": 10000, "model": "2mini"},
        }

    monkeypatch.setattr(
        service_instance,
        "generate_image_pipeline",
        fake_generate_image_pipeline,
    )

    response = _post(
        client,
        steps=5,
        seed=7,
        role="background",
        model="hunyuan3d_2mini",
        output_name="pipeline_test",
        timeout=900,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["asset"] == "pipeline_test.glb"
    assert len(calls) == 1
    call = calls[0]
    assert call["steps"] == 5
    assert call["seed"] == 7
    assert call["role"] == "background"
    assert call["backend"] == "hunyuan3d_2mini"
    assert call["output_name"] == "pipeline_test"
    assert call["timeout"] == 900
    assert call["image_path"].endswith(".png")


def test_generate_image_pipeline_rejects_unknown_role(client, monkeypatch):
    async def fail(**kwargs):
        raise AssertionError("service should not be called for an invalid role")

    monkeypatch.setattr(
        service_instance,
        "generate_image_pipeline",
        fail,
    )

    response = _post(client, role="nope")

    assert response.status_code == 400
    assert "role must be one of" in response.text


def test_generate_image_pipeline_rejects_non_image(client, monkeypatch):
    async def fail(**kwargs):
        raise AssertionError("service should not be called for non-image input")

    monkeypatch.setattr(
        service_instance,
        "generate_image_pipeline",
        fail,
    )

    response = client.post(
        "/api/3d/generate-image-pipeline",
        files={"file": ("notes.txt", b"not an image", "text/plain")},
    )

    assert response.status_code == 415
    assert "Unsupported image type" in response.text


def test_generate_image_pipeline_rejects_unknown_model(client, monkeypatch):
    async def fail(**kwargs):
        raise AssertionError("service should not be called for an unknown model")

    monkeypatch.setattr(
        service_instance,
        "generate_image_pipeline",
        fail,
    )

    response = _post(client, model="not-a-real-backend")

    assert response.status_code == 400
    assert "Unknown 3D backend" in response.text
