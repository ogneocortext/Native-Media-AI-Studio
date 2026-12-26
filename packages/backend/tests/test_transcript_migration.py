"""Regression test for the transcript relocation migration (08de279a).

That commit moved TRANSCRIPT_DIR from the project root to
output/transcriptions/ with no migration, orphaning every transcript
written before the move. The service module now migrates legacy files
at import. The migration runs at import time against the real
PROJECT_ROOT, so this test drives it in a subprocess with a prepared
legacy dir and cleans up after itself.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent.parent

PROBE_NAME = "migration_probe__t_plt_233.json"
LEGACY_DIR = REPO_ROOT / "transcriptions"
MOVED_PATH = REPO_ROOT / "output" / "transcriptions" / PROBE_NAME


def test_legacy_transcripts_migrate_on_import():
    assert not LEGACY_DIR.exists(), "legacy dir already present; refusing to disturb it"
    assert not MOVED_PATH.exists()
    LEGACY_DIR.mkdir(parents=True)
    (LEGACY_DIR / PROBE_NAME).write_text('{"probe": true}', encoding="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable, "-c", "import app.services.transcription"],
            cwd=BACKEND_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        assert proc.returncode == 0, proc.stderr[-2000:]
        assert MOVED_PATH.exists(), "legacy transcript was not migrated"
        assert MOVED_PATH.read_text(encoding="utf-8") == '{"probe": true}'
        assert not LEGACY_DIR.exists(), "emptied legacy dir was not removed"
    finally:
        MOVED_PATH.unlink(missing_ok=True)
        probe = LEGACY_DIR / PROBE_NAME
        if probe.exists():
            probe.unlink()
        if LEGACY_DIR.exists():
            LEGACY_DIR.rmdir()
