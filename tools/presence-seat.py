#!/usr/bin/env python3
"""Attest which model currently drives a presence seat (T-PLT-108).

The header presence pills show the Kilo seat's current model. Commit
trailers name the seat, never the model, so the label cannot be
derived from git: when the model in the seat rotates, run this once
from the Studio machine and the pill follows.

    python tools/presence-seat.py kilo "Nemotron 3.5 Super VL"
    python tools/presence-seat.py kilo --clear

It POSTs to the backend's /api/logs/presence/seat, which only accepts
loopback callers, so it must run on the machine the backend runs on.
The attestation expires on its own after the seat's configured window
(``seat_window_seconds`` in config/logging.json); past that, the pill
falls back to the seat name rather than showing a stale model. The
backend port is read from config/ports.json (``backend_port``).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def backend_port() -> int:
    try:
        ports = json.loads((REPO_ROOT / "config" / "ports.json").read_text(encoding="utf-8"))
        return int(ports.get("backend_port", 8004))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return 8004


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("person", help="seat id from config/logging.json (e.g. kilo)")
    parser.add_argument("model", nargs="?", help="the model now driving the seat")
    parser.add_argument("--clear", action="store_true", help="clear the attestation instead")
    args = parser.parse_args()

    if not args.clear and not (args.model or "").strip():
        parser.error("a model name is required unless --clear is given")

    payload: dict[str, object] = {"person": args.person, "end": bool(args.clear)}
    if not args.clear:
        payload["model"] = args.model.strip()
    url = f"http://127.0.0.1:{backend_port()}/api/logs/presence/seat"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"seat attestation refused: HTTP {exc.code} {detail}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"seat attestation failed: {exc}", file=sys.stderr)
        return 1

    if args.clear:
        print(f"seat {args.person}: attestation cleared (was set: {result.get('ok')})")
    else:
        seat = result.get("seat") or {}
        print(
            f"seat {seat.get('person')}: now showing {seat.get('model')!r} (attested {seat.get('updated_ts')})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
