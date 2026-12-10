"""
Request-size limit + request-ID middleware.

Extracted from main.py (T-PLT-120). request_size_limit is a plain
function here; main.py registers it with app.middleware("http").
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from typing import TYPE_CHECKING

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

if TYPE_CHECKING:
    from fastapi import Request

from ..core import traffic_log

logger = logging.getLogger(__name__)

# Request size limit - protects against oversized uploads/DoS.
# Default 100MB, configurable via NMA_MAX_REQUEST_SIZE_MB.
# Declared-length only: a request with no Content-Length (chunked) is not
# measured here; upload endpoints own their streaming limits.
_MAX_REQUEST_SIZE_MB = int(os.getenv("NMA_MAX_REQUEST_SIZE_MB", "100"))
_MAX_REQUEST_SIZE_BYTES = _MAX_REQUEST_SIZE_MB * 1024 * 1024


async def request_size_limit(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            size = int(content_length)
        except ValueError:
            size = -1
        if size < 0:
            # Malformed/negative Content-Length: reject outright instead of
            # treating it as size 0 (the old behaviour waved it through, so
            # the limit could be bypassed by sending garbage here).
            return JSONResponse(
                status_code=400,
                content={
                    "error": {
                        "code": "BAD_REQUEST",
                        "message": "Invalid Content-Length header",
                    }
                },
            )
        if size > _MAX_REQUEST_SIZE_BYTES:
            return JSONResponse(
                status_code=413,
                content={
                    "error": {
                        "code": "REQUEST_ENTITY_TOO_LARGE",
                        "message": f"Request body exceeds {_MAX_REQUEST_SIZE_MB} MB limit",
                    }
                },
            )
    return await call_next(request)


def _content_length(raw: str | None) -> int | None:
    """Parse a Content-Length header value; None when absent or malformed."""
    if raw is None:
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Inject X-Request-ID and X-Response-Time into every response."""

    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id
        try:
            from .core.logging_config import set_request_id

            set_request_id(request_id)
        except Exception:
            pass
        start = time.perf_counter()
        client_label = traffic_log.client_label_from(request)
        bytes_in = _content_length(request.headers.get("content-length"))
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "Request failed: %s %s (%.1fms, request_id=%s)",
                request.method,
                request.url.path,
                duration_ms,
                request_id,
            )
            # Record the failed request in the live traffic buffer too, so the
            # admin panel sees 5xx/unhandled calls that never reach the access log.
            traffic_log.record(
                method=request.method,
                path=request.url.path,
                status=500,
                duration_ms=duration_ms,
                client_ip=traffic_log.client_ip_from(request),
                request_id=request_id,
                query=str(request.url.query) if request.url.query else "",
                client_label=client_label,
                bytes_in=bytes_in,
            )
            raise
        duration_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{duration_ms:.2f}ms"
        # Record EVERY request in the live traffic ring buffer (independent of
        # the console log level) so the Admin "Live Traffic" panel shows all
        # traffic as it happens -- fast requests included.
        bytes_out = _content_length(response.headers.get("content-length"))
        traffic_log.record(
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
            client_ip=traffic_log.client_ip_from(request),
            request_id=request_id,
            query=str(request.url.query) if request.url.query else "",
            client_label=client_label,
            bytes_in=bytes_in,
            bytes_out=bytes_out,
        )
        # Access log: one line per request at INFO (slow) / DEBUG (fast) so
        # the app log shows traffic without flooding on health polls.
        # SSE/health polling is frequent -- keep those at DEBUG.
        msg = "%s %s -> %d (%.1fms, request_id=%s)"
        args = (request.method, request.url.path, response.status_code, duration_ms, request_id)
        if request.url.path in ("/api/health", "/api/events") or duration_ms < 500:
            logger.debug(msg, *args)
        else:
            logger.info(msg, *args)
        return response
