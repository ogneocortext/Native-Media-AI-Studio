"""
GPU Telemetry Repository.

Extracted from packages/backend/app/core/database.py (was 4121 lines).
"""

from __future__ import annotations

import json
import time as _time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .connection import get_db


@dataclass
class GpuTelemetryRow:
    id: int
    ts_ms: int
    ts_iso: str
    gpu_name: str | None
    memory_total: int | None
    memory_used: int | None
    memory_free: int | None
    memory_percent: float | None
    gpu_util: int | None
    mem_controller_util: int | None
    temperature_c: int | None
    processes: list[dict]


# History rows only need the processes that actually reported a measurement.
# On Windows most NVML-enumerated processes come back permission-denied with
# used_mb=None (~99.6% of stored entries measured 2026-11-06), so the
# unfiltered list was ~3.7 KB/row of names that answer nothing the live
# /api/health/gpu/processes endpoint doesn't already serve.
#
# A process also earns its row by load (T-PLT-81): the process heating the
# card may hold little memory (a small compute kernel at 99% engine load),
# and heat attribution is the point of storing processes at all. Ranking is
# load first, then memory, so the cause of a hot stretch survives the cap.
_TELEMETRY_PROCESS_LIMIT = 12
_TELEMETRY_UTIL_KEEP_PCT = 5.0


def _compact_processes(procs: list[dict] | None) -> list[dict]:
    """Keep measured processes only, hottest first, capped."""

    def measured(p: dict) -> bool:
        if p.get("used_mb") is not None:
            return True
        return (p.get("util_pct") or 0) >= _TELEMETRY_UTIL_KEEP_PCT

    kept = [p for p in procs or [] if measured(p)]
    kept.sort(
        key=lambda p: (p.get("util_pct") or 0, p.get("used_mb") or 0),
        reverse=True,
    )
    return kept[:_TELEMETRY_PROCESS_LIMIT]


# Workload keys are stable identifiers; the frontend owns the display labels.
_SYSTEM_PROCESS_NAMES = {
    "csrss.exe",
    "searchhost.exe",
    "textinputhost.exe",
    "applicationframehost.exe",
    "shellexperiencehost.exe",
    "fontdrvhost.exe",
    "ctfmon.exe",
    "system",
    "registry",
}


def classify_workload(name: str | None, cmdline: str | None = None) -> str:
    """Map a GPU process to a workload key for strain attribution.

    Substring matching on the lowercased exe name / path. The command line,
    when the caller could read it, breaks the tie between the many
    python.exe processes: ComfyUI, the Studio backend, and everything else
    python-shaped share one exe name.
    """
    n = (name or "").lower()
    c = (cmdline or "").lower()
    hay = n + " " + c
    if "llama-server" in hay or "ollama" in hay:
        return "ollama"
    if "atomic chat" in hay or "atomic-chat" in hay or "atomic_chat" in hay:
        return "atomic-chat"
    if "comfyui" in hay or "comfy-ui" in hay:
        return "comfyui"
    if "devin" in n:
        return "devin"
    if "kilo" in n:
        return "kilo"
    if n.endswith("code.exe") or "visual studio code" in hay:
        return "vscode"
    if "uvicorn" in c or "app.main" in c or "packages\\backend" in c or "packages/backend" in c:
        return "studio-backend"
    if "unity" in n:
        return "unity"
    if "blender" in n:
        return "blender"
    if "ffmpeg" in n:
        return "ffmpeg"
    if (
        n in _SYSTEM_PROCESS_NAMES
        or "dwm.exe" in n
        or "explorer.exe" in n
        or "startmenu" in n
        or "nvidia overlay" in n
    ):
        return "system"
    if "chrome" in n or "msedge" in n or "firefox" in n or "comet" in n or "brave" in n:
        return "browser"
    if "python" in n:
        return "python"
    if "node" in n:
        return "node"
    return "other"


CMDLINE_DISPLAY_LIMIT = 240


def trim_cmdline_for_display(cmdline: str | None) -> str | None:
    """Trim a command line for display in the GPU process list (T-PLT-93).

    The full command line is read for workload classification; the live
    list carries a whitespace-collapsed, capped copy so one long
    invocation cannot stretch the row, and a mystery python.exe can
    introduce itself. Returns None when there is nothing to show. The
    stored telemetry rows never carry this field: merge_telemetry_processes
    picks its fields explicitly.
    """
    if not cmdline:
        return None
    text = " ".join(cmdline.split())
    if not text:
        return None
    if len(text) <= CMDLINE_DISPLAY_LIMIT:
        return text
    return text[: CMDLINE_DISPLAY_LIMIT - 3].rstrip() + "..."


def parse_smi_power(text: str) -> tuple[float | None, float | None]:
    """Parse one row of nvidia-smi power output into (draw_w, limit_w).

    Input shape: the single CSV row printed by
    ``nvidia-smi --query-gpu=power.draw,power.limit --format=csv,noheader,nounits``.
    nvidia-smi prints "[N/A]" for a field the driver cannot report; each
    field degrades to None independently, so a readable value is never
    discarded because the other is missing. Empty or garbled output
    yields (None, None). Pure function (T-PLT-95): the caller owns the
    subprocess, this owns the reading of its output.
    """
    if not text or not text.strip():
        return None, None
    parts = [p.strip() for p in text.strip().splitlines()[0].split(",")]

    def _num(raw: str | None) -> float | None:
        if not raw or raw.upper().startswith("[N/A"):
            return None
        try:
            return round(float(raw.removesuffix("W").strip()), 1)
        except ValueError:
            return None

    draw = _num(parts[0]) if len(parts) > 0 else None
    limit = _num(parts[1]) if len(parts) > 1 else None
    return draw, limit


def merge_telemetry_processes(
    snapshot_processes: list[dict] | None,
    human_processes: list[dict] | None,
) -> list[dict]:
    """Build the process list stored on a telemetry row (T-PLT-81).

    The human (WDDM performance-counter) list is the attribution-grade
    source: real per-process memory without admin, per-process GPU engine
    load, and a workload label. Snapshot (NVML / nvidia-smi) entries for
    PIDs the counters did not report are kept after it, classified by name,
    so a process the counters miss still appears in the history.
    """
    merged: list[dict] = []
    seen: set[int] = set()
    for p in human_processes or []:
        pid = p.get("pid")
        if pid is not None:
            seen.add(pid)
        merged.append(
            {
                "pid": pid,
                "name": p.get("name") or "unknown",
                "used_mb": p.get("mem_mb"),
                "util_pct": p.get("util_pct"),
                "workload": p.get("workload") or classify_workload(p.get("name")),
                "kind": "compute",
            }
        )
    for p in snapshot_processes or []:
        pid = p.get("pid")
        if pid in seen:
            continue
        entry = dict(p)
        entry.setdefault("util_pct", None)
        entry.setdefault("workload", classify_workload(p.get("name")))
        merged.append(entry)
    return merged


def _compact_models(models: list[dict] | None) -> list[dict]:
    """Reduce resident-model entries to the stored shape (T-PLT-96).

    Only the name and VRAM footprint are kept: residency history answers
    "which model was on the card, and how much of it did it hold", and
    anything richer belongs to the live Ollama view, not to a telemetry
    row sampled every 30 seconds and kept for days.
    """
    out: list[dict] = []
    for m in models or []:
        name = m.get("name")
        if not name:
            continue
        out.append({"name": name, "vram_mb": int(m.get("vram_mb") or 0)})
    return out


def log_gpu_telemetry(
    snapshot: dict,
    processes: list[dict] | None = None,
    models: list[dict] | None = None,
) -> int:
    """Persist a GPU snapshot for trending. Returns row id. No-op if unavailable.

    `models` is the resident-model list sampled alongside the snapshot
    (T-PLT-96); None means residency was not sampled for this row and is
    stored as NULL (unknown), distinct from an empty list (sampled, and
    the card held no model).
    """
    if not snapshot.get("available"):
        return 0
    ts_ms = int(_time.time() * 1000)
    ts_iso = datetime.now().isoformat()
    procs = processes if processes is not None else snapshot.get("processes", [])
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO gpu_telemetry
            (ts_ms, ts_iso, gpu_name, memory_total, memory_used, memory_free,
             memory_percent, gpu_util, mem_controller_util, temperature_c,
             power_draw_w, power_limit_w, processes_json, models_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ts_ms,
                ts_iso,
                snapshot.get("name"),
                snapshot.get("memory_total_mb"),
                snapshot.get("memory_used_mb"),
                snapshot.get("memory_free_mb"),
                snapshot.get("memory_percent"),
                snapshot.get("gpu_utilization"),
                snapshot.get("memory_controller_utilization"),
                snapshot.get("temperature_c"),
                snapshot.get("power_draw_w"),
                snapshot.get("power_limit_w"),
                json.dumps(_compact_processes(procs)),
                json.dumps(_compact_models(models)) if models is not None else None,
            ),
        )
        return cur.lastrowid or 0


def get_gpu_history(
    since_ms: int | None = None,
    limit: int = 2000,
    *,
    include_processes: bool = False,
    include_models: bool = False,
) -> list[dict]:
    """Fetch GPU telemetry points. since_ms filters ts_ms >= value. Ordered asc for charting."""
    q = "SELECT * FROM gpu_telemetry"
    params: list[Any] = []
    if since_ms is not None:
        q += " WHERE ts_ms >= ?"
        params.append(since_ms)
    q += " ORDER BY ts_ms ASC LIMIT ?"
    params.append(limit)
    with get_db() as conn:
        rows = conn.execute(q, params).fetchall()
        out = []
        for r in rows:
            d: dict[str, Any] = {
                "ts_ms": r["ts_ms"],
                "ts_iso": r["ts_iso"],
                "gpu_name": r["gpu_name"],
                "memory_total": r["memory_total"],
                "memory_used": r["memory_used"],
                "memory_free": r["memory_free"],
                "memory_percent": r["memory_percent"],
                "gpu_util": r["gpu_util"],
                "mem_controller_util": r["mem_controller_util"],
                "temperature_c": r["temperature_c"],
                "power_draw_w": r["power_draw_w"],
                "power_limit_w": r["power_limit_w"],
            }
            if include_processes:
                d["processes"] = _safe_json_loads(r["processes_json"], [])
            if include_models:
                d["models"] = _safe_json_loads(r["models_json"], [])
            out.append(d)
        return out


def get_gpu_stats(since_ms: int | None = None) -> dict:
    """Aggregate stats over window."""
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS count,
                MIN(ts_iso) AS since_iso,
                MAX(ts_iso) AS until_iso,
                AVG(temperature_c) AS temperature_c_avg,
                MIN(temperature_c) AS temperature_c_min,
                MAX(temperature_c) AS temperature_c_max,
                MAX(CASE WHEN temperature_c IS NOT NULL THEN temperature_c END) AS temperature_c_cur,
                AVG(memory_percent) AS memory_percent_avg,
                MIN(memory_percent) AS memory_percent_min,
                MAX(memory_percent) AS memory_percent_max,
                MAX(CASE WHEN memory_percent IS NOT NULL THEN memory_percent END) AS memory_percent_cur,
                AVG(gpu_util) AS gpu_util_avg,
                MIN(gpu_util) AS gpu_util_min,
                MAX(gpu_util) AS gpu_util_max,
                MAX(CASE WHEN gpu_util IS NOT NULL THEN gpu_util END) AS gpu_util_cur,
                AVG(power_draw_w) AS power_draw_w_avg,
                MIN(power_draw_w) AS power_draw_w_min,
                MAX(power_draw_w) AS power_draw_w_max,
                MAX(CASE WHEN power_draw_w IS NOT NULL THEN power_draw_w END) AS power_draw_w_cur
            FROM gpu_telemetry
            WHERE (? IS NULL OR ts_ms >= ?)
            """,
            (since_ms, since_ms),
        ).fetchone()
        if not row or row["count"] == 0:
            return {"count": 0}

        def _stats(col: str):
            avg = row[f"{col}_avg"] or 0
            mn = row[f"{col}_min"] or 0
            mx = row[f"{col}_max"] or 0
            cur = row[f"{col}_cur"] or 0
            sl = [
                r[0]
                for r in conn.execute(
                    f"SELECT {col} FROM gpu_telemetry WHERE (? IS NULL OR ts_ms >= ?) AND {col} IS NOT NULL ORDER BY ts_ms ASC LIMIT 40",
                    (since_ms, since_ms),
                ).fetchall()
            ]
            n = len(sl)
            if n < 2:
                return {"avg": avg, "min": mn, "max": mx, "cur": cur, "trend": "flat", "slope": 0}
            sx = sy = sxy = sx2 = 0
            for i, v in enumerate(sl):
                sx += i
                sy += v
                sxy += i * v
                sx2 += i * i
            slope = (n * sxy - sx * sy) / (n * sx2 - sx * sx or 1)
            trend = "up" if slope > 0.08 else "down" if slope < -0.08 else "flat"
            return {"avg": avg, "min": mn, "max": mx, "cur": cur, "trend": trend, "slope": slope}

        return {
            "count": row["count"],
            "since_ms": since_ms,
            "since_iso": row["since_iso"],
            "until_iso": row["until_iso"],
            "temperature_c": _stats("temperature_c"),
            "memory_percent": _stats("memory_percent"),
            "gpu_util": _stats("gpu_util"),
            "power_draw_w": _stats("power_draw_w"),
        }


def cleanup_old_gpu_telemetry(keep_days: int = 14, *, vacuum: bool = True) -> int:
    """Purge points older than keep_days. Returns deleted count."""
    cutoff_ms = int((_time.time() - keep_days * 86400) * 1000)
    deleted = 0
    with get_db() as conn:
        cur = conn.execute("DELETE FROM gpu_telemetry WHERE ts_ms < ?", (cutoff_ms,))
        deleted = cur.rowcount
        if deleted and vacuum and deleted >= 500:
            # VACUUM cannot run inside a transaction; commit first, then vacuum
            conn.commit()
            conn.execute("VACUUM")

    if deleted:
        import logging as _logging

        _logging.info("Cleaned up %d GPU telemetry rows older than %d days", deleted, keep_days)
    return deleted


def _safe_json_loads(val: str | None, default: Any = None) -> Any:
    """Safely parse JSON string, returning default on error."""
    if not val:
        return default if default is not None else {}
    try:
        return json.loads(val)
    except (json.JSONDecodeError, TypeError):
        return default if default is not None else {}
