"""Tests for POST /api/integrations/config/test-connection.

The Settings page "Test" buttons call this endpoint with the URL typed into
the field (before it is saved). Any HTTP response - including an error status -
counts as reachable; only network-level failure reports unreachable.
"""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi import HTTPException

from app.api import integrations_config as ic
from app.api.integrations_config import TestConnectionRequest

# Alias so pytest doesn't collect the endpoint itself as a test (its name
# starts with ``test_``).
probe = ic.test_connection


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - stdlib naming
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):  # silence test output
        pass


@pytest.fixture
def local_server():
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


async def test_unknown_service_rejected():
    with pytest.raises(HTTPException) as exc:
        await probe(TestConnectionRequest(service="nope", url="http://x"))
    assert exc.value.status_code == 422


async def test_non_http_url_rejected():
    with pytest.raises(HTTPException) as exc:
        await probe(TestConnectionRequest(service="ollama", url="ftp://x"))
    assert exc.value.status_code == 422


async def test_unreachable_url_reports_not_reachable():
    # Port 1 is reserved and refuses connections on every platform.
    result = await probe(TestConnectionRequest(service="ollama", url="http://127.0.0.1:1"))
    assert result["reachable"] is False
    assert result["status_code"] is None


async def test_reachable_url_reports_status(local_server):
    result = await probe(TestConnectionRequest(service="ollama", url=local_server))
    assert result["reachable"] is True
    assert result["status_code"] == 200
    assert result["url"] == local_server


async def test_probe_path_is_service_specific(local_server):
    """The probe must hit the adapter's real endpoint, not the bare root."""
    seen = []

    class PathHandler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), PathHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}"
        await probe(TestConnectionRequest(service="comfyui", url=url))
        assert seen == ["/system_stats"]
    finally:
        server.shutdown()
        thread.join(timeout=5)
