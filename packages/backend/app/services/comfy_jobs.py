"""Registry of in-flight ComfyUI prompts owned by blocking Studio endpoints.

Endpoints like /api/3d/generate and /api/integrations/upscale submit a
workflow and then block until it finishes, so they cannot return a prompt_id
up front for the frontend to poll. Services register the id here; the
frontend polls GET /api/integrations/comfyui/active-progress?kind=... which
resolves the oldest still-active registered prompt through the same queue /
history checks as the per-prompt progress endpoint.

Entries are pruned by age and capped per kind, so services do not need to
unregister on every exit path.
"""

from __future__ import annotations

import time
from typing import Any

_MAX_AGE_S = 7200.0
_MAX_PER_KIND = 8

_jobs: dict[str, list[dict[str, Any]]] = {}


def register(kind: str, prompt_id: str) -> None:
    """Record a newly submitted ComfyUI prompt for `kind`."""
    cutoff = time.time() - _MAX_AGE_S
    bucket = [j for j in _jobs.get(kind, []) if j["started_at"] >= cutoff]
    bucket.append({"prompt_id": prompt_id, "started_at": time.time()})
    _jobs[kind] = bucket[-_MAX_PER_KIND:]


def entries(kind: str) -> list[dict[str, Any]]:
    """Return live (non-expired) registrations for `kind`, oldest first."""
    cutoff = time.time() - _MAX_AGE_S
    bucket = [j for j in _jobs.get(kind, []) if j["started_at"] >= cutoff]
    _jobs[kind] = bucket
    return list(bucket)
