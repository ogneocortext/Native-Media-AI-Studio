"""
Regression tests for the app.api.audio re-export surface (T-PLT-120 grade, Fix 2).

The T-PLT-120 audio split dropped ``hidden_paths`` and
``path_is_flagged`` from the app.api.audio re-export surface (the
pre-split module imported them from ..core.nsfw at audio.py:26).
Code importing them from app.api.audio silently broke. Pin the
surface so a future split cannot drop a name again.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app.api.audio as audio_api  # noqa: E402
import app.core.nsfw as nsfw  # noqa: E402


def test_nsfw_helpers_reexported():
    """hidden_paths / path_is_flagged are the nsfw module's own objects."""
    assert audio_api.hidden_paths is nsfw.hidden_paths
    assert audio_api.path_is_flagged is nsfw.path_is_flagged
    assert "hidden_paths" in audio_api.__all__
    assert "path_is_flagged" in audio_api.__all__


def test_reexport_surface_self_consistent():
    """Every name __all__ promises is actually present on the module.

    A future split that drops a re-export without updating __all__
    (or vice versa) fails here instead of silently changing imports.
    """
    for name in audio_api.__all__:
        assert hasattr(audio_api, name), f"__all__ lists {name!r} but it is missing"


def test_core_audio_names_still_reexported():
    """The rest of the composition-root surface did not regress."""
    for name in (
        "router",
        "list_uploaded_audio",
        "cleanup_audio_files",
        "hash_prefix",
        "resolve_analysis",
        "ANALYSIS_SCHEMA_VERSION",
        "AUDIO_DIR",
    ):
        assert hasattr(audio_api, name), f"expected re-export {name!r} missing"
