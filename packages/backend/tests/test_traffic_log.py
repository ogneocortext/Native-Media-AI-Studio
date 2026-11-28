"""Traffic-log record enrichment: client label + byte counts.

The Live Traffic record used to say when a request happened and where it
went, but not who sent it (agent callers arrive as loopback, identical to
the operator) nor how much data moved. These tests pin the mechanism:
record() stores client_label / bytes_in / bytes_out when the middleware
supplies them, omits them when it does not (unlabeled callers keep the
record shape unchanged), and client_label_from() sanitizes the
self-reported X-Client-Label header.
"""

from collections import UserDict

from app.core import traffic_log


class _Headers(UserDict):
    def get(self, key, default=None):
        return super().get(key.lower(), default)


class _Request:
    def __init__(self, headers=None):
        self.headers = _Headers({k.lower(): v for k, v in (headers or {}).items()})


def _record_for(path):
    for rec in traffic_log.since(0, 1_000_000):
        if rec["path"] == path:
            return rec
    raise AssertionError(f"no traffic record for {path}")


def test_record_stores_label_and_byte_counts():
    traffic_log.record(
        method="POST",
        path="/api/test-traffic/enriched",
        status=200,
        duration_ms=12.5,
        client_ip="127.0.0.1",
        request_id="test-enriched",
        client_label="maya",
        bytes_in=7488102,
        bytes_out=512,
    )
    rec = _record_for("/api/test-traffic/enriched")
    assert rec["client_label"] == "maya"
    assert rec["bytes_in"] == 7488102
    assert rec["bytes_out"] == 512


def test_record_omits_label_and_bytes_when_absent():
    traffic_log.record(
        method="GET",
        path="/api/test-traffic/plain",
        status=200,
        duration_ms=1.0,
    )
    rec = _record_for("/api/test-traffic/plain")
    assert "client_label" not in rec
    assert "bytes_in" not in rec
    assert "bytes_out" not in rec


def test_client_label_from_header():
    req = _Request({"X-Client-Label": "maya"})
    assert traffic_log.client_label_from(req) == "maya"


def test_client_label_missing_header_is_empty():
    assert traffic_log.client_label_from(_Request()) == ""


def test_client_label_sanitizes_and_caps():
    req = _Request({"X-Client-Label": "  agent\x07-name  "})
    assert traffic_log.client_label_from(req) == "agent-name"
    long_req = _Request({"X-Client-Label": "x" * 200})
    assert len(traffic_log.client_label_from(long_req)) == traffic_log.MAX_CLIENT_LABEL_LEN


# --- Journal rotation -------------------------------------------------

import pytest

from app.core import logging_settings


@pytest.fixture
def _journal(tmp_path, monkeypatch):
    """Point the traffic journal at a tmp dir with a tiny rotation cap."""
    monkeypatch.setattr(traffic_log, "LOG_DIR", tmp_path)
    monkeypatch.setattr(
        logging_settings,
        "traffic",
        lambda: {
            "enabled": True,
            "buffer_size": 500,
            "capture_all": True,
            "excluded_paths": [],
            "log_file": "traffic.log",
        },
    )
    monkeypatch.setattr(
        logging_settings, "rotation", lambda: {"max_bytes": 300, "backup_count": 2}
    )
    traffic_log._file_fh = None
    traffic_log._file_path = None
    traffic_log._file_configured = False
    traffic_log._file_size = 0
    yield tmp_path
    if traffic_log._file_fh is not None:
        traffic_log._file_fh.close()
    traffic_log._file_fh = None
    traffic_log._file_configured = False


def test_journal_rotates_at_size_cap(_journal):
    for i in range(30):
        traffic_log.record(
            method="GET",
            path=f"/api/test-rotation/{i:02d}-padding-padding-padding",
            status=200,
            duration_ms=1.0,
        )
    if traffic_log._file_fh is not None:
        traffic_log._file_fh.flush()
    log = _journal / "traffic.log"
    assert (_journal / "traffic.log.1").exists()
    assert not (_journal / "traffic.log.3").exists()
    assert log.stat().st_size <= 300
    assert "/api/test-rotation/29" in log.read_text(encoding="utf-8")


def test_journal_counts_preexisting_bytes(_journal):
    """A journal that already exceeds the cap rotates on the next write."""
    (_journal / "traffic.log").write_bytes(b"x" * 400)
    traffic_log.record(
        method="GET", path="/api/test-rotation/fresh", status=200, duration_ms=1.0
    )
    if traffic_log._file_fh is not None:
        traffic_log._file_fh.flush()
    assert (_journal / "traffic.log.1").stat().st_size == 400
    assert "/api/test-rotation/fresh" in (_journal / "traffic.log").read_text(
        encoding="utf-8"
    )
