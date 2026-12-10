"""
HTTP exception handlers (error envelope).

Extracted from main.py (T-PLT-120). Plain functions here;
main.py registers them with app.add_exception_handler.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

if TYPE_CHECKING:
    from fastapi import HTTPException, Request
    from fastapi.exceptions import RequestValidationError

logger = logging.getLogger(__name__)


def _error_response(status_code: int, code: str, message: str, details: object = None):
    payload = {
        "error": {
            "code": code,
            "message": message,
        }
    }
    if details is not None:
        payload["error"]["details"] = details
    return JSONResponse(status_code=status_code, content=payload)


async def http_exception_handler(request: Request, exc: HTTPException):
    code = "VALIDATION_ERROR" if exc.status_code == 422 else "BAD_REQUEST"
    if exc.status_code == 404:
        code = "NOT_FOUND"
    elif exc.status_code == 413:
        code = "PAYLOAD_TOO_LARGE"
    elif exc.status_code == 503:
        code = "SERVICE_UNAVAILABLE"
    elif exc.status_code == 504:
        code = "GATEWAY_TIMEOUT"
    elif exc.status_code >= 500:
        code = "INTERNAL_ERROR"
    return _error_response(
        exc.status_code, code, str(exc.detail) if exc.detail else "Request failed"
    )


async def request_validation_exception_handler(request: Request, exc: RequestValidationError):
    """Return validation failures through the same envelope as HTTP errors."""
    return _error_response(
        422,
        "VALIDATION_ERROR",
        "Request validation failed",
        jsonable_encoder(exc.errors()),
    )


async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "-")
    logger.error(
        "Unhandled exception on %s %s (request_id=%s)",
        request.method,
        request.url.path,
        request_id,
        exc_info=True,
    )
    return _error_response(500, "INTERNAL_ERROR", "An unexpected error occurred.")
