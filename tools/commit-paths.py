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

Usage::

    python tools/commit-paths.py "subject line" path/one.py path/two.md
    python tools/commit-paths.py --message-file msg.txt path/one.py
    python tools/commit-paths.py --dry-run "subject" path/one.py

The commit message is used verbatim as the subject; add a body with
``--message-file``. The repo's commit-msg hook still enforces the
Co-authored-by trailer — include it in the message.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Stage and commit exactly the named paths (atomic-ish "
                    "under multi-agent sessions).")
    parser.add_argument("paths", nargs="+", help="repo-relative files to commit")
    parser.add_argument("-m", "--message", default=None,
                        help="commit subject (used when --message-file absent)")
    parser.add_argument("--message-file", metavar="PATH",
                        help="file containing the full commit message")
    parser.add_argument("--dry-run", action="store_true",
                        help="show what would be committed, change nothing")
    args = parser.parse_args()

    root = git("rev-parse", "--show-toplevel").stdout.strip()

    # Verify every path exists before touching git. A path missing from
    # the working tree is allowed when it is tracked in HEAD: that is a
    # deletion, which `git add` stages like any other change (T-PLT-122
    # hit this committing a deleted file's split).
    missing = []
    deletions: list[str] = []
    for p in args.paths:
        if (Path(root) / p).exists():
            continue
        tracked = git("cat-file", "-e", f"HEAD:{p}", check=False)
        if tracked.returncode == 0:
            deletions.append(p)
        else:
            missing.append(p)
    if missing:
        print(f"error: path(s) do not exist: {', '.join(missing)}", file=sys.stderr)
        return 2

    if args.message_file:
        msg_args = ["-F", args.message_file]
    elif args.message:
        msg_args = ["-m", args.message]
    else:
        print("error: provide -m/--message or --message-file", file=sys.stderr)
        return 2

    # Stage exactly these paths, then show what the commit will contain.
    # A deletion already staged (e.g. by an earlier --dry-run of this
    # tool) cannot be re-added by pathspec - git reports it does not
    # match any files - so exclude those from the add.
    pre_staged = set(
        git("diff", "--cached", "--name-only", "--", *args.paths).stdout.splitlines()
    )
    staged_deletions = set(
        git("diff", "--cached", "--name-only", "--diff-filter=D",
            "--", *args.paths).stdout.splitlines()
    )
    to_add = [p for p in args.paths if p not in staged_deletions]
    if to_add:
        add = git("add", "--", *to_add, check=False)
        if add.returncode != 0:
            print(add.stderr or add.stdout, file=sys.stderr)
            return add.returncode

    diff = git("diff", "--cached", "--name-only", "--", *args.paths)
    staged = [line for line in diff.stdout.splitlines() if line.strip()]
    if not staged:
        print("nothing staged for the named paths (already committed?)")
        return 0

    print("will commit:")
    for p in staged:
        print(f"  {p}")
    other = git("diff", "--cached", "--name-only").stdout.splitlines()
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
            git("restore", "--staged", "--", *newly, check=False)
        print("\n(dry run - nothing committed)")
        return 0

    # --only commits the working-tree content of the named paths and
    # leaves every other staged file untouched in the index. Deletions
    # work here once staged: git matches the pathspec against the
    # index entry for a staged deletion.
    proc = git("commit", "--only", *msg_args, "--", *args.paths, check=False)
    out = (proc.stdout or "") + (proc.stderr or "")
    print(out, end="")
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
