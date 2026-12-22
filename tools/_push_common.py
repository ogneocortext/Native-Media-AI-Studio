"""Shared helpers for push-path tools: commit-paths.py, commit-and-push.py.

Centralises the duplicated logic that previously lived in both scripts:

* ``stream_command()`` - run a git command, streaming merged stdout+stderr live
  (hook output is the only sign of life during a minutes-long pre-push gate run;
  bytes decoded explicitly as UTF-8).
* ``check_message_file()`` - validate a commit message file: UTF-8 BOM (PowerShell
  ``Set-Content -Encoding utf8`` trap), NUL bytes, emptiness, long lines, and the
  required ``Co-authored-by`` trailer.
* ``UTF8_BOM`` - the BOM bytes as they arrive from git before any decoding.
* ``TRAILER_PREFIX`` - the trailer prefix enforced by the commit-msg hook.

Any change to this shared behavior (BOM handling, trailer requirement,
streaming semantics) is made once here and both scripts pick it up.
"""

from __future__ import annotations

import subprocess
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

UTF8_BOM = b"\xef\xbb\xbf"
TRAILER_PREFIX = "Co-authored-by:"


def stream_command(cmd: list[str], timeout: float, cwd: str | Path | None = None) -> int:
    """Run ``cmd``, streaming merged stdout+stderr live. Return the exit code.

    Streaming (not capture) is the point: hook output is the only sign of
    life during a minutes-long pre-push gate run. Bytes are decoded
    explicitly as UTF-8 so this file passes check-subprocess-encoding.
    """
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    assert proc.stdout is not None

    def pump() -> None:
        for raw in proc.stdout:
            print(raw.decode("utf-8", "replace").rstrip("\n"), flush=True)

    thread = threading.Thread(target=pump, daemon=True)
    thread.start()
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        print(f"TIMEOUT after {timeout:.0f}s: {' '.join(cmd)}", flush=True)
        return 124
    finally:
        thread.join(timeout=10)


def fail(msg: str) -> int:
    print(f"FAILED: {msg}", flush=True)
    return 1


def check_message_file(path: Path) -> str | None:
    """Return an error string, or None when the message file is usable."""
    if not path.is_file():
        return f"message file not found: {path}"
    raw = path.read_bytes()
    if raw.startswith(UTF8_BOM):
        return (
            f"{path} starts with a UTF-8 BOM "
            "(PowerShell Set-Content wrote it; rewrite without utf-8-sig)"
        )
    if b"\x00" in raw:
        return f"{path} contains NUL bytes (UTF-16?); need plain UTF-8"
    text = raw.decode("utf-8", "replace")
    if not text.strip():
        return f"{path} is empty"
    lines = text.replace("\r\n", "\n").split("\n")
    if any(len(line) > 200 for line in lines):
        print("WARNING: a message line exceeds 200 chars", flush=True)
    if not any(line.startswith(TRAILER_PREFIX) for line in lines):
        print(
            f"WARNING: no '{TRAILER_PREFIX}' trailer; AGENTS.md requires one on every commit",
            flush=True,
        )
    return None
