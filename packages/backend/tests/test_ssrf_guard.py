"""Tests for the SSRF guard on the user-supplied audio URL fetch.

The guard lives in ``app.api.integrations_misc`` and protects
``POST /api/integrations/cuda/analyze-audio``. Resolution is faked via
monkeypatched ``socket.getaddrinfo`` so the tests need no network:
the fake resolver answers the way a real resolver would, including
normalizing non-canonical IPv4 spellings (127.1, 2130706433) to the
loopback address they actually mean.
"""

from __future__ import annotations

import email.message
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api import integrations_misc  # noqa: E402

PUBLIC = "93.184.216.34"
PRIVATE = "192.168.1.10"
LOOPBACK = "127.0.0.1"


def _fake_resolver(mapping: dict[str, list[str]]):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host not in mapping:
            raise OSError(f"name not known: {host}")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in mapping[host]]

    return fake_getaddrinfo


@pytest.fixture
def resolver(monkeypatch):
    def install(mapping: dict[str, list[str]]):
        monkeypatch.setattr(socket, "getaddrinfo", _fake_resolver(mapping))

    return install


def test_literal_loopback_rejected(resolver):
    resolver({"127.0.0.1": [LOOPBACK]})
    assert integrations_misc._is_ssrf_safe("http://127.0.0.1/audio.wav") is False


def test_noncanonical_loopback_spellings_rejected(resolver):
    # A real resolver normalizes both spellings to 127.0.0.1.
    resolver({"127.1": [LOOPBACK], "2130706433": [LOOPBACK]})
    assert integrations_misc._is_ssrf_safe("http://127.1/audio.wav") is False
    assert integrations_misc._is_ssrf_safe("http://2130706433/audio.wav") is False


def test_dns_name_resolving_private_rejected(resolver):
    resolver({"evil.example": [PRIVATE]})
    assert integrations_misc._is_ssrf_safe("http://evil.example/audio.wav") is False


def test_mixed_public_and_private_rejected(resolver):
    resolver({"mixed.example": [PUBLIC, PRIVATE]})
    assert integrations_misc._is_ssrf_safe("http://mixed.example/audio.wav") is False


def test_public_name_accepted(resolver):
    resolver({"audio.example": [PUBLIC]})
    assert integrations_misc._is_ssrf_safe("https://audio.example/audio.wav") is True


def test_unresolvable_host_rejected(resolver):
    resolver({})
    assert integrations_misc._is_ssrf_safe("http://gone.example/audio.wav") is False


def test_non_http_schemes_and_local_names_rejected(resolver):
    resolver({})
    assert integrations_misc._is_ssrf_safe("file:///etc/passwd") is False
    assert integrations_misc._is_ssrf_safe("http://localhost/audio.wav") is False
    assert integrations_misc._is_ssrf_safe("http://printer.local/audio.wav") is False


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _redirect_error(url: str, location: str) -> urllib.error.HTTPError:
    headers = email.message.Message()
    headers["Location"] = location
    return urllib.error.HTTPError(url, 302, "Found", headers, None)


class _FakeOpener:
    """Answers the public URL with a redirect, the target with bytes."""

    def __init__(self, redirect_to: str):
        self._redirect_to = redirect_to
        self.opened: list[str] = []

    def open(self, url, timeout=None):
        self.opened.append(url)
        if len(self.opened) == 1:
            raise _redirect_error(url, self._redirect_to)
        return _FakeResponse(b"audio-bytes")


def test_redirect_to_private_target_refused(monkeypatch, resolver):
    resolver({"audio.example": [PUBLIC], "169.254.169.254": ["169.254.169.254"]})
    opener = _FakeOpener("http://169.254.169.254/latest/meta-data")
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **k: opener)
    with pytest.raises(ValueError, match="SSRF"):
        integrations_misc._fetch_public_url_bytes("http://audio.example/audio.wav")
    # The private target was never fetched.
    assert opener.opened == ["http://audio.example/audio.wav"]


class _AlwaysRedirectOpener:
    """Redirects every request to the same Location, forever."""

    def __init__(self, location: str):
        self._location = location
        self.calls = 0

    def open(self, url, timeout=None):
        self.calls += 1
        raise _redirect_error(url, self._location)


def test_relative_redirect_is_joined_and_revalidated(monkeypatch, resolver):
    resolver({"audio.example": [PUBLIC]})
    opener = _FakeOpener("/cdn/audio.wav")
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **k: opener)
    assert (
        integrations_misc._fetch_public_url_bytes("http://audio.example/audio.wav")
        == b"audio-bytes"
    )
    # urljoin resolves the relative Location against the request URL, and
    # the joined target is re-validated before it is fetched.
    assert opener.opened == [
        "http://audio.example/audio.wav",
        "http://audio.example/cdn/audio.wav",
    ]


def test_redirect_loop_is_bounded(monkeypatch, resolver):
    resolver({"audio.example": [PUBLIC], "cdn.example": [PUBLIC]})
    opener = _AlwaysRedirectOpener("http://cdn.example/again")
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **k: opener)
    with pytest.raises(ValueError, match="too many redirects"):
        integrations_misc._fetch_public_url_bytes("http://audio.example/audio.wav")
    # max_redirects=5 allows 5 hops after the initial fetch: 6 opens total.
    assert opener.calls == 6


def test_redirect_to_public_target_followed(monkeypatch, resolver):
    resolver({"audio.example": [PUBLIC], "cdn.example": [PUBLIC]})
    opener = _FakeOpener("http://cdn.example/audio.wav")
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a, **k: opener)
    assert (
        integrations_misc._fetch_public_url_bytes("http://audio.example/audio.wav")
        == b"audio-bytes"
    )
    assert opener.opened == [
        "http://audio.example/audio.wav",
        "http://cdn.example/audio.wav",
    ]
