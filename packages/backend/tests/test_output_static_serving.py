"""
T-PLT-177: the /output static mount must follow junctioned producer
dirs. Measured live 2026-12-14: the scanner listed 14 items under
output/video-editor/ and every one answered 404 from /output, because
StaticFiles refuses paths whose real location escapes the served
directory (a junction/symlink to elsewhere on disk). The library
already lists those files; serving them is the consistent half.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.staticfiles import StaticFiles
from starlette.routing import Mount

from app.main import app


def test_output_mount_follows_symlinks():
    mounts = [
        route
        for route in app.routes
        if isinstance(route, Mount) and route.path == "/output"
    ]
    assert len(mounts) == 1, f"expected one /output mount, found {len(mounts)}"
    static = mounts[0].app
    assert isinstance(static, StaticFiles)
    assert static.follow_symlink is True, (
        "/output must serve junctioned producer dirs (output/video-editor/* "
        "404'd while the scanner listed them, T-PLT-177)"
    )
