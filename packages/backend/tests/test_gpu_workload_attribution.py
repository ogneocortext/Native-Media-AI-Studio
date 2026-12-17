"""Tests for GPU strain attribution (T-PLT-81).

The telemetry history used to store only the NVML process list, whose
per-process memory is permission-denied on Windows, so a hot stretch in
the temperature history could not be matched to the workload that caused
it. These tests pin the three pure pieces of the fix: the workload
classifier, the merge that prefers the WDDM counter list, and the
telemetry compaction rule that keeps a hot low-memory process.
"""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


def _gpu_module():
    from app.core import gpu

    return gpu


def _database_module():
    """Lazy import: module-scope import opens a connection during
    collection and leaves studio.db locked on Windows (see
    test_gpu_telemetry_retention.py)."""
    from app.core import database

    return database


def _fresh_db(tmp_path, monkeypatch):
    database = _database_module()
    db_file = tmp_path / "telemetry.db"
    monkeypatch.setattr(database, "DB_PATH", db_file, raising=False)
    database.init_db()
    return database, db_file


def test_classify_workload_model_serving_and_generation():
    classify = _gpu_module().classify_workload

    assert classify("llama-server.exe") == "ollama"
    assert classify("ollama.exe") == "ollama"
    assert classify("ollama (model)") == "ollama"
    assert classify("Atomic Chat.exe") == "atomic-chat"
    assert (
        classify("python.exe", r"D:\py-envs\comfyui-cuda\Scripts\python.exe main.py --listen")
        == "comfyui"
    )
    assert classify("ComfyUI.exe") == "comfyui"


def test_classify_workload_python_tiebreak_by_cmdline():
    classify = _gpu_module().classify_workload

    assert (
        classify("python.exe", r"C:\env\python.exe -m uvicorn app.main:app --port 8004")
        == "studio-backend"
    )
    assert classify("python.exe", "python.exe train.py") == "python"
    assert classify("python.exe") == "python"


def test_classify_workload_agents_editors_system_other():
    classify = _gpu_module().classify_workload

    assert classify("Devin.exe") == "devin"
    assert classify("Kilo.exe") == "kilo"
    assert classify("Code.exe") == "vscode"
    assert classify("dwm.exe") == "system"
    assert classify("SearchHost.exe") == "system"
    assert classify("ffmpeg.exe") == "ffmpeg"
    assert classify("blender.exe") == "blender"
    assert classify("Unity.exe") == "unity"
    assert classify("something-else.exe") == "other"
    assert classify(None) == "other"


def test_merge_telemetry_processes_prefers_human_entries():
    gpu = _gpu_module()

    snapshot = [
        {"pid": 10, "used_mb": None, "name": "python.exe", "kind": "compute"},
        {"pid": 99, "used_mb": 700, "name": "game.exe", "kind": "compute"},
    ]
    human = [
        {"pid": 10, "name": "python.exe", "mem_mb": 5200, "util_pct": 97.0, "workload": "comfyui"},
        {
            "pid": 11,
            "name": "llama-server.exe",
            "mem_mb": 300,
            "util_pct": None,
            "workload": "ollama",
        },
    ]
    merged = gpu.merge_telemetry_processes(snapshot, human)

    by_pid = {p["pid"]: p for p in merged}
    # Human entry wins for pid 10 and carries the attribution fields.
    assert by_pid[10]["used_mb"] == 5200
    assert by_pid[10]["util_pct"] == 97.0
    assert by_pid[10]["workload"] == "comfyui"
    assert by_pid[11]["workload"] == "ollama"
    # Snapshot-only pid 99 survives, classified by name.
    assert by_pid[99]["used_mb"] == 700
    assert by_pid[99]["workload"] == "other"
    assert len(merged) == 3


def test_compaction_keeps_hot_low_memory_process(tmp_path, monkeypatch):
    """A process at high engine load with no measured memory must survive
    compaction; a permission stub with neither measurement must not."""
    import json

    database, db_file = _fresh_db(tmp_path, monkeypatch)

    procs = [
        {"pid": 1, "used_mb": None, "name": "denied", "kind": "compute"},
        {"pid": 2, "used_mb": None, "util_pct": 92.0, "name": "hot", "kind": "compute"},
        {"pid": 3, "used_mb": None, "util_pct": 2.0, "name": "warm", "kind": "compute"},
        {"pid": 4, "used_mb": 4000, "util_pct": None, "name": "big", "kind": "compute"},
    ]
    row_id = database.log_gpu_telemetry({"available": True, "name": "GPU"}, processes=procs)
    assert row_id

    conn = sqlite3.connect(db_file)
    try:
        stored = json.loads(
            conn.execute(
                "SELECT processes_json FROM gpu_telemetry WHERE id = ?", (row_id,)
            ).fetchone()[0]
        )
    finally:
        conn.close()

    # Hot process first (load-ranked), then the big-memory one; the stub
    # and the barely-warm unmeasured process are dropped.
    assert [p["pid"] for p in stored] == [2, 4]


def test_trim_cmdline_for_display():
    gpu = _gpu_module()

    assert gpu.trim_cmdline_for_display(None) is None
    assert gpu.trim_cmdline_for_display("") is None
    assert gpu.trim_cmdline_for_display("   ") is None
    # Whitespace runs collapse so the row shows one clean line.
    assert gpu.trim_cmdline_for_display("python.exe   -m  app.main") == "python.exe -m app.main"
    # Over the cap: truncated with an ellipsis at exactly the limit.
    long = "python.exe " + "x" * 400
    trimmed = gpu.trim_cmdline_for_display(long)
    assert trimmed is not None
    assert len(trimmed) == gpu.CMDLINE_DISPLAY_LIMIT
    assert trimmed.endswith("...")


def test_merge_telemetry_processes_never_stores_cmdline():
    """The live process list carries a display cmdline (T-PLT-93); the
    stored telemetry rows must not: history keeps attribution fields
    only, so command lines are never persisted to the database."""
    gpu = _gpu_module()

    human = [
        {
            "pid": 10,
            "name": "python.exe",
            "mem_mb": 2047,
            "util_pct": 66.0,
            "workload": "python",
            "cmdline": "python.exe tools/run_eval.py --model latentsync",
        },
    ]
    merged = gpu.merge_telemetry_processes([], human)
    assert len(merged) == 1
    assert "cmdline" not in merged[0]
    assert merged[0]["workload"] == "python"
