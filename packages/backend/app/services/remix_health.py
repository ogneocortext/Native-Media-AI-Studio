"""
Remix system health.

Reports whether the remix output directory and its probe cache are present,
without rendering or probing anything. Kept in the services layer so the
health check can be unit-tested without FastAPI; the api layer calls into it.
"""

from __future__ import annotations

from typing import Any

from ..core.config import PROJECT_ROOT
from .remix_constants import PROBE_CACHE_DIR, REMIX_DIR

__all__ = ["remix_health_status"]


def remix_health_status() -> dict[str, Any]:
    """Return the remix system's health.

    Healthy when the remix output directory exists and the probe cache
    directory is present. Neither condition requires a rendered remix.
    """
    remix_dir_exists = REMIX_DIR.is_dir()
    probes_cached = PROBE_CACHE_DIR.is_dir()
    status = "healthy" if remix_dir_exists and probes_cached else "degraded"
    return {
        "status": status,
        "remix_dir": REMIX_DIR.relative_to(PROJECT_ROOT).as_posix(),
        "probes_cached": probes_cached,
    }
