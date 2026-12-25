"""Regression tests for the waveform series defects (2026-12-25 review).

Covers three defects in ``app.services.ffmpeg_tools``:

- ``_process_waveform_cpu`` divided by ``max(raw_rms)`` unguarded, so a
  spiky-but-RMS-zero input raised ZeroDivisionError (swallowed upstream
  into an empty error result).
- The decode timeout only started after ffmpeg's stdout hit EOF, so a
  hung ffmpeg that never closed stdout blocked forever.
- ``extract_waveform`` cached ffmpeg-failure results, serving a
  transient failure until the file's mtime/size changed.

The ffmpeg invocations are faked with small scripts on PATH; no real
media files are needed because the fakes ignore their arguments.
"""

from __future__ import annotations

import os
import struct
import sys
import time
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services import ffmpeg_tools  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_waveform_cache():
    ffmpeg_tools._WAVEFORM_CACHE.clear()
    ffmpeg_tools._WAVEFORM_CACHE_ORDER.clear()
    yield
    ffmpeg_tools._WAVEFORM_CACHE.clear()
    ffmpeg_tools._WAVEFORM_CACHE_ORDER.clear()


def test_cpu_rms_zero_division_on_spiky_input():
    # One loud spike in a single large bucket: the peak survives the
    # -40 dB silence threshold, the bucket RMS falls below it and is
    # zeroed, so max(raw_rms) == 0 while the peak is not.
    samples = [0.0] * 44100
    samples[100] = 0.9
    raw = struct.pack(f"{len(samples)}f", *samples)
    result = ffmpeg_tools._process_waveform_cpu(raw, 1, 1, 8000, -40.0, 4, 44100)
    assert result["error"] is None
    assert result["peaks"] == [1.0]
    assert result["rms"] == [0.0]


def _write_fake_ffmpeg(tmp_path: Path, name: str, body: str, counter: Path) -> Path:
    """Write a fake ffmpeg executable that runs the given Python body.

    On Windows, writes a .bat wrapper that invokes python.exe, since
    Windows cannot execute shebang scripts directly (WinError 193).
    On Unix, writes a shebang script made executable with chmod.
    The fake ignores all ffmpeg arguments and just runs ``body``.
    """
    counter_repr = str(counter)
    if sys.platform == "win32":
        # Separate implementation script + .bat launcher
        impl = tmp_path / f"{name}_impl.py"
        impl.write_text(
            f"import sys, time\nopen({counter_repr!r}, 'a').write('x\\n')\n" + body,
            encoding="utf-8",
        )
        script = tmp_path / f"{name}.bat"
        script.write_text(
            f'@echo off\n"{sys.executable}" "{impl}" %*\n',
            encoding="utf-8",
        )
    else:
        script = tmp_path / name
        script.write_text(
            "#!/usr/bin/env python3\n"
            "import sys, time\n"
            f"open({counter_repr!r}, 'a').write('x\\n')\n" + body,
            encoding="utf-8",
        )
        script.chmod(0o755)
    return script


def test_decode_timeout_fires_when_ffmpeg_hangs(tmp_path, monkeypatch):
    counter = tmp_path / "hang-count.txt"
    fake = _write_fake_ffmpeg(tmp_path, "ffmpeg-hang", "time.sleep(30)\n", counter)
    media = tmp_path / "song.wav"
    media.write_bytes(b"not real audio")
    monkeypatch.setattr(ffmpeg_tools, "_WAVEFORM_DECODE_TIMEOUT_S", 1)
    start = time.monotonic()
    result = ffmpeg_tools._decode_and_process_waveform(str(fake), media, 1, 8000, 240, -50.0)
    elapsed = time.monotonic() - start
    assert result["error"] is not None
    assert "timed out" in result["error"]
    assert elapsed < 20  # nowhere near the fake's 30 s sleep


async def _no_go_media():
    return False


async def test_ffmpeg_failure_is_not_cached(tmp_path, monkeypatch):
    counter = tmp_path / "fail-count.txt"
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _write_fake_ffmpeg(
        bindir,
        "ffmpeg",
        "sys.stderr.write('boom\\n')\nsys.exit(1)\n",
        counter,
    )
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setattr(ffmpeg_tools, "_go_media_ready", _no_go_media)
    media = tmp_path / "song.wav"
    media.write_bytes(b"not real audio")

    first = await ffmpeg_tools.extract_waveform(media)
    second = await ffmpeg_tools.extract_waveform(media)
    assert first["error"] is not None and "boom" in first["error"]
    assert second["error"] is not None
    # Both calls reached ffmpeg: the failure was not served from cache.
    assert counter.read_text(encoding="utf-8").count("x") == 2


async def test_successful_decode_is_cached(tmp_path, monkeypatch):
    counter = tmp_path / "ok-count.txt"
    bindir = tmp_path / "bin"
    bindir.mkdir()
    pcm = struct.pack(f"{8000}f", *([0.5] * 8000))
    _write_fake_ffmpeg(
        bindir,
        "ffmpeg",
        f"sys.stdout.buffer.write({pcm!r})\n",
        counter,
    )
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ["PATH"])
    monkeypatch.setattr(ffmpeg_tools, "_go_media_ready", _no_go_media)
    media = tmp_path / "song.wav"
    media.write_bytes(b"not real audio")

    first = await ffmpeg_tools.extract_waveform(media)
    second = await ffmpeg_tools.extract_waveform(media)
    assert first["error"] is None
    assert first["count"] > 0
    assert second == first
    # The second call came from the cache, not a second decode.
    assert counter.read_text(encoding="utf-8").count("x") == 1
