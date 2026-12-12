"""Shared JSON parsing helper.

Consolidated from nine identical per-module copies (T-PLT-138):
audio, benchmark, gpu, ollama, presets, prompts, sessions, tracks,
visuals each defined their own ``_safe_json_loads``. All now import
the single implementation here; the name stays bound in each module,
so existing imports (e.g. database.py re-exporting it from prompts)
keep working.
"""

from __future__ import annotations

import json
from typing import Any

__all__ = ["_safe_json_loads"]


def _safe_json_loads(val: str | None, default: Any = None) -> Any:
    """Safely parse JSON string, returning default on error."""
    if not val:
        return default if default is not None else {}
    try:
        return json.loads(val)
    except (json.JSONDecodeError, TypeError):
        return default if default is not None else {}
