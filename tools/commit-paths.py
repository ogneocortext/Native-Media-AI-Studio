#!/usr/bin/env python3
"""Commit exactly the files you name — nothing else can be swept in.

Several agent sessions share one working tree and one git index. A plain
``git add <paths> && git commit`` leaves a window where another agent's
``git commit`` (or ``git commit -a``) can land YOUR staged files under
THEIR message — observed 2026-11-30 when a parallel session committed
voice.json and gate changes under an unrelated Ollama fix message.

This helper narrows that window to milliseconds:

1. ``git add -- <paths>`` stages exactly your files.
2. ``git commit --only -- <paths> -F <msgfile>`` commits the working-tree
   content of those paths directly. ``--only`` means files other agents
   staged stay staged for THEIR commit; they are not included here.
3. Optionally pushes to origin, verifying via ``ls-remote`` that the remote
   ref advanced to the new HEAD (fast-forward only, never force).

Usage::

    python tools/commit-paths.py "subject line" path/one.py path/two.md
    python tools/commit-paths.py --message-file msg.txt path/one.py
    python tools/commit-paths.py --dry-run "subject" path/one.py
    python tools/commit-paths.py --push "subject" path/one.py   # commit + push

The commit message is used verbatim as the subject; add a body with
``--message-file``. The repo's commit-msg hook still enforces the
Co-authored-by trailer — include it in the message. This script also
pre-validates the trailer so a hook rejection fails fast with a clear
message instead of a raw hook stderr dump.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gitutil import UTF8_BOM, run_git  # noqa: E402

TRAILER_PREFIX = "Co-authored-by:"


def stream_command(cmd: list[str], timeout: float, cwd: str) -> int:
    """Run cmd, streaming merged stdout+stderr live. Return the exit code.

    Streaming (not capture) is the point: hook output is the only sign of
    life during a minutes-long pre-commit / pre-push gate run. Bytes are
    decoded explicitly as UTF-8 so this file passes check-subprocess-encoding.
    """
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Stage and commit exactly the named paths (atomic-ish "
        "under multi-agent sessions), with optional push."
    )
    parser.add_argument("paths", nargs="+", help="repo-relative files to commit")
    parser.add_argument(
        "-m",
        "--message",
        default=None,
        help="commit subject (used when --message-file absent)",
    )
    parser.add_argument(
        "--message-file", metavar="PATH", help="file containing the full commit message"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="show what would be committed, change nothing"
    )
    parser.add_argument("--push", action="store_true", help="push to origin after committing")
    parser.add_argument(
        "--no-push",
        action="store_true",
        help="commit only, do not push (default when --push absent)",
    )
    parser.add_argument("--branch", default=None, help="branch to push (default: current branch)")
    parser.add_argument(
        "--timeout",
        type=float,
        default=900,
        help="seconds to allow commit/push incl. hooks (default 900)",
    )
    args = parser.parse_args()

    if args.push and args.no_push:
        return fail("--push and --no-push are mutually exclusive")
    do_push = args.push  # explicit --push wins; default is no-push

    root = run_git("rev-parse", "--show-toplevel").strip()

    # Verify every path exists before touching git. A path missing from
    # the working tree is allowed when it is tracked in HEAD: that is a
    # deletion, which `git add` stages like any other change (T-PLT-122
    # hit this committing a deleted file's split).
    missing = []
    deletions: list[str] = []
    for p in args.paths:
        if (Path(root) / p).exists():
            continue
        tracked = subprocess.run(
            ["git", "cat-file", "-e", f"HEAD:{p}"],
            capture_output=True,
            cwd=root,
        )
        if tracked.returncode == 0:
            deletions.append(p)
        else:
            missing.append(p)
    if missing:
        print(f"error: path(s) do not exist: {', '.join(missing)}", file=sys.stderr)
        return 2

    if args.message_file:
        msg_args = ["-F", args.message_file]
        msg_err = check_message_file(Path(args.message_file))
        if msg_err:
            return fail(msg_err)
    elif args.message:
        msg_args = ["-m", args.message]
    else:
        print("error: provide -m/--message or --message-file", file=sys.stderr)
        return 2

    # Stage exactly these paths, then show what the commit will contain.
    # A deletion already staged (e.g. by an earlier --dry-run of this
    # tool) cannot be re-added by pathspec - git reports it does not
    # match any files - so exclude those from the add.
    pre_staged = set(run_git("diff", "--cached", "--name-only", "--", *args.paths).splitlines())
    staged_deletions = set(
        run_git(
            "diff",
            "--cached",
            "--name-only",
            "--diff-filter=D",
            "--",
            *args.paths,
        ).splitlines()
    )
    to_add = [p for p in args.paths if p not in staged_deletions and p not in deletions]
    if to_add:
        add = subprocess.run(
            ["git", "add", "--", *to_add],
            capture_output=True,
            cwd=root,
        )
        if add.returncode != 0:
            print(
                add.stderr.decode("utf-8", "replace") or add.stdout.decode("utf-8", "replace"),
                file=sys.stderr,
            )
            return add.returncode

    diff = run_git("diff", "--cached", "--name-only", "--", *args.paths)
    staged = [line for line in diff.splitlines() if line.strip()]
    if not staged and not deletions:
        print("nothing staged for the named paths (already committed?)")
        return 0

    print("will commit:")
    for p in sorted(set(staged) | set(deletions)):
        print(f"  {p}")
    other = run_git("diff", "--cached", "--name-only").splitlines()
    leftovers = [p for p in other if p not in staged]
    if leftovers:
        print("left staged for their owners (NOT included):")
        for p in leftovers:
            print(f"  {p}")

    if args.dry_run:
        # Undo only the staging this invocation added, so a dry run
        # changes nothing (paths staged before we ran stay staged).
        newly = [p for p in staged if p not in pre_staged]
        if newly:
            subprocess.run(
                ["git", "restore", "--staged", "--", *newly],
                capture_output=True,
                cwd=root,
            )
        print("\n(dry run - nothing committed)")
        return 0

    old_head = run_git("rev-parse", "HEAD").strip()

    # --only commits the working-tree content of the named paths and
    # leaves every other staged file untouched in the index. Deletions
    # work here once staged: git matches the pathspec against the
    # index entry for a staged deletion.
    proc = subprocess.Popen(
        ["git", "commit", "--only", *msg_args, "--", *args.paths],
        cwd=root,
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
        proc.wait(timeout=args.timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        print(f"TIMEOUT after {args.timeout:.0f}s: git commit", flush=True)
        return 124
    finally:
        thread.join(timeout=10)

    new_head = run_git("rev-parse", "HEAD").strip()
    if new_head == old_head:
        return fail("HEAD unchanged after commit; see hook output above")
    print(f"committed {new_head[:12]}", flush=True)

    if not do_push:
        return 0

    branch = args.branch or run_git("branch", "--show-current").strip()
    if not branch:
        return fail("could not determine current branch")

    print(f"--- pushing to origin/{branch} ---", flush=True)
    rc = stream_command(["git", "push", "origin", branch], args.timeout, root)
    if rc != 0:
        return fail(f"git push exited {rc}")

    remote = run_git("ls-remote", "origin", branch).split()
    remote_head = remote[0] if remote else ""
    if remote_head != new_head:
        return fail(
            f"push unverified: origin/{branch} is "
            f"{remote_head[:12] or 'unknown'}, local HEAD is {new_head[:12]}"
        )
    print(f"pushed: origin/{branch} == {new_head[:12]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
