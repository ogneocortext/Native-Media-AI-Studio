"""
Regression tests for the request-ID middleware (T-PLT-120 grade, Fix 1).

The T-PLT-120 split moved RequestIDMiddleware into
app/core/request_middleware.py with a wrong relative import
(``from .core.logging_config import set_request_id`` -- there is no
app.core.core package). The import failed inside dispatch()'s
try/except on every request, so set_request_id() never ran and
get_request_id() stayed at its "-" default for the whole request:
logs, traffic records and any handler reading the correlation ID saw
"-" instead of the request's ID.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import traffic_log  # noqa: E402
from app.core.logging_config import get_request_id, set_request_id  # noqa: E402
from app.core.request_middleware import RequestIDMiddleware  # noqa: E402


def _scope(request_id: str) -> dict:
    return {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/health",
        "raw_path": b"/api/health",
        "query_string": b"",
        "headers": [
            (b"host", b"testserver"),
            (b"x-request-id", request_id.encode()),
        ],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
    }


@pytest.mark.asyncio
async def test_request_id_visible_inside_call_next(monkeypatch):
    """get_request_id() inside the handler sees the X-Request-ID header.

    Fails on the broken import: dispatch() swallows the ImportError and
    the contextvar keeps the sentinel set before the request.
    """
    seen: dict[str, str] = {}

    async def call_next(request):
        seen["request_id"] = get_request_id()
        return JSONResponse({"ok": True})

    # The traffic journal is not the subject here; keep the dispatch
    # hermetic (record() would append to output/logs/traffic.log).
    monkeypatch.setattr(traffic_log, "record", lambda **kwargs: None)

    middleware = RequestIDMiddleware(app=None)
    set_request_id("unset-before-dispatch")
    try:
        response = await middleware.dispatch(Request(_scope("test-123")), call_next)
    finally:
        set_request_id("-")
    assert seen["request_id"] == "test-123"
    assert response.headers["X-Request-ID"] == "test-123"


@pytest.mark.asyncio
async def test_request_id_generated_when_header_absent(monkeypatch):
    """Without X-Request-ID the middleware mints one and it is visible too."""
    seen: dict[str, str] = {}

    async def call_next(request):
        seen["request_id"] = get_request_id()
        return JSONResponse({"ok": True})

    monkeypatch.setattr(traffic_log, "record", lambda **kwargs: None)

    scope = _scope("test-123")
    scope["headers"] = [(b"host", b"testserver")]
    middleware = RequestIDMiddleware(app=None)
    set_request_id("unset-before-dispatch")
    try:
        response = await middleware.dispatch(Request(scope), call_next)
    finally:
        set_request_id("-")
    assert seen["request_id"] not in ("-", "unset-before-dispatch")
    assert seen["request_id"] == response.headers["X-Request-ID"]
