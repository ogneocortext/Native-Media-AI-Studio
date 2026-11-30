"""Tests for GPU model residency on telemetry rows (T-PLT-96).

Each telemetry sample can carry the Ollama models resident at sample
time, stored as models_json (schema v31). These tests pin the storage
contract the GPU Monitor residency strip reads:

- a row logged with models returns them from get_gpu_history only when
  include_models is requested;
- a row logged without models (residency not sampled) reads back as an
  empty list under include_models, never as an error;
- an explicitly empty model list stays empty (sampled, card held no
  model), distinct in storage from the not-sampled NULL.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")))


def _database_module():
    """Import lazily, inside the test (house pattern: importing at
    module scope can hold the studio DB open on Windows)."""
    from app.core import database

    return database


def _fresh_db(tmp_path, monkeypatch):
    database = _database_module()
    db_file = tmp_path / "telemetry.db"
    monkeypatch.setattr(database, "DB_PATH", db_file, raising=False)
    database.init_db()
    return database, db_file


def _snapshot() -> dict:
    return {
        "available": True,
        "name": "GPU",
        "memory_total_mb": 8192,
        "memory_used_mb": 5000,
        "memory_free_mb": 3192,
        "memory_percent": 61.0,
        "gpu_utilization": 40,
        "memory_controller_utilization": 10,
        "temperature_c": 50,
        "power_draw_w": None,
        "power_limit_w": None,
        "processes": [],
    }


def test_models_round_trip_when_requested(tmp_path, monkeypatch):
    database, _ = _fresh_db(tmp_path, monkeypatch)
    models = [{"name": "bonsai-2:9b", "vram_mb": 4900}]
    database.log_gpu_telemetry(_snapshot(), [], models)

    with_models = database.get_gpu_history(include_models=True)
    assert with_models[0]["models"] == models

    without = database.get_gpu_history()
    assert "models" not in without[0]


def test_unsampled_and_empty_residency_read_back_empty(tmp_path, monkeypatch):
    database, _ = _fresh_db(tmp_path, monkeypatch)
    database.log_gpu_telemetry(_snapshot(), [])
    database.log_gpu_telemetry(_snapshot(), [], [])

    points = database.get_gpu_history(include_models=True)
    assert points[0]["models"] == []
    assert points[1]["models"] == []


def test_compact_models_drops_extra_fields_and_nameless(tmp_path, monkeypatch):
    database, _ = _fresh_db(tmp_path, monkeypatch)
    raw = [
        {"name": "qwen3.5:4b", "vram_mb": 5210, "digest": "abc", "expires_at": "x"},
        {"vram_mb": 100},
    ]
    database.log_gpu_telemetry(_snapshot(), [], raw)

    points = database.get_gpu_history(include_models=True)
    assert points[0]["models"] == [{"name": "qwen3.5:4b", "vram_mb": 5210}]
