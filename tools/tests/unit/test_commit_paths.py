"""Regression tests for tools/ci/commit-paths.py deletion handling.

The tool originally rejected any path missing from the working tree,
so committing a file deletion through it was impossible (T-PLT-122).
It must: accept a tracked deletion, stage it (including when a prior
--dry-run already staged it), commit it via --only, leave a dry run
with the index unchanged, and still reject genuinely missing paths.

Uses its own TemporaryDirectory instead of pytest's tmp_path: a nested
git repo under pytest's basetemp breaks pytest's numbered-dir cleanup
on Windows (PermissionError on pytest-current at teardown).
"""

from __future__ import annotations

import contextlib
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "ci" / "commit-paths.py"


def _force_remove(func, path, _exc_info):
    os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    func(path)


@contextlib.contextmanager
def _repo():
    """A throwaway git repo with one file deleted in the worktree."""
    tmp = Path(tempfile.mkdtemp(prefix="commit-paths-test-"))
    try:

        def git(*args):
            return subprocess.run(
                ["git", *args],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=True,
            )

        git("init", "-q")
        git("config", "user.email", "t@t.local")
        git("config", "user.name", "T")
        (tmp / "keep.py").write_text("x=1\n", encoding="utf-8")
        (tmp / "gone.py").write_text("y=2\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "init")
        (tmp / "gone.py").unlink()
        (tmp / "keep.py").write_text("x=2\n", encoding="utf-8")
        yield tmp, git
    finally:
        shutil.rmtree(tmp, ignore_errors=True, onerror=_force_remove)


def _tool(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_commit_paths_handles_deletion_after_dry_run():
    with _repo() as (repo, git):
        dry = _tool(repo, "--dry-run", "-m", "subject", "gone.py", "keep.py")
        assert dry.returncode == 0, dry.stdout + dry.stderr
        assert "gone.py" in dry.stdout
        # A dry run changes nothing: the deletion is not left staged.
        staged = git("diff", "--cached", "--name-only").stdout.strip()
        assert staged == "", staged

        msg = "subject line\n\nCo-authored-by: T <t@t.local>"
        real = _tool(repo, "-m", msg, "gone.py", "keep.py")
        assert real.returncode == 0, real.stdout + real.stderr
        names = git("show", "--name-status", "--format=", "HEAD").stdout
        assert "D\tgone.py" in names
        assert "M\tkeep.py" in names


def test_commit_paths_rejects_missing_untracked_path():
    with _repo() as (repo, _git):
        r = _tool(repo, "-m", "x", "nope/missing.py")
        assert r.returncode == 2
        assert "do not exist" in r.stderr
