#!/usr/bin/env python3
"""check-claims.py — verify executor task claims against commit evidence.

For each commit in a range, reads the commit message claims and the task-file
"Last session" lines, then compares them against the actual diff (files changed,
check runs named in the commit message). Classifies each claim:

- admission: claim matches evidence (claimed done, and files/diffs confirm it)
- omission: something was done but not claimed, or claimed done but the diff
            does not show it
- explicit overclaim: claim says X was done but X is not in the diff at all

Report-only (shadow mode): exits 0 regardless of findings. v1 is a scoping
pass to measure false-positive/false-negative rates before any enforcement.

Usage:
    python tools/check-claims.py --range origin/main..HEAD
    python tools/check-claims.py --since 2026-12-01 --until 2026-12-08
    python tools/check-claims.py --range 5b5a7bd0..6eb75491

Exit code: 0 = report printed (shadow mode, never blocks), 1 = error.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from _gitutil import git_lines

# Ensure tools/ is on path for _gitutil
TOOLS_DIR = Path(__file__).resolve().parent          # tools/validation/
REPO = TOOLS_DIR.parent.parent                      # repo root
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

TASK_DIR = REPO / "docs" / "plans" / "tasks"

# Verbs that signal a claim of completed work in a commit message or
# task-file "Last session" line.
CLAIM_VERBS = (
    "fix",
    "fixes",
    "fixed",
    "fixing",
    "implement",
    "implements",
    "implemented",
    "implementing",
    "add",
    "adds",
    "added",
    "adding",
    "create",
    "creates",
    "created",
    "creating",
    "remove",
    "removes",
    "removed",
    "removing",
    "delete",
    "deletes",
    "deleted",
    "deleting",
    "refactor",
    "refactors",
    "refactored",
    "refactoring",
    "update",
    "updates",
    "updated",
    "updating",
    "change",
    "changes",
    "changed",
    "changing",
    "upgrade",
    "upgrades",
    "upgraded",
    "upgrading",
    "migrate",
    "migrates",
    "migrated",
    "migrating",
    "resolve",
    "resolves",
    "resolved",
    "resolving",
    "complete",
    "completes",
    "completed",
    "completing",
    "finish",
    "finishes",
    "finished",
    "finishing",
    "build",
    "builds",
    "built",
    "building",
    "rewrite",
    "rewrites",
    "rewrote",
    "rewriting",
    "rework",
    "reworks",
    "reworked",
    "reworking",
    "restructure",
    "restructures",
    "restructured",
    "restructuring",
)

# Things that are NOT claims about code work done
NEGATIVE_HINTS = (
    "not",
    "no",
    "never",
    "cannot",
    "can't",
    "unable",
    "failed",
    "failure",
    "blocked",
    "blocked by",
    "pending",
    "todo",
    "todo:",
    "todo:",
    "needs",
    "requires",
    "waiting",
    "blocked",
)

# Negative hints match on word boundaries, not substrings: "notes"
# contains "no" but is not a negation, and substring matching silently
# suppressed real claims (trial, 2026-12-08). Lookarounds instead of
# \b so hints ending in punctuation ("todo:") still bound correctly.
_NEGATIVE_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(h) for h in NEGATIVE_HINTS) + r")(?!\w)"
)

# Conventional-commit prefix: type(scope)!: — fleet subjects all carry
# one, and the claim sits after the colon, not at the start of the raw
# subject, so a verb anchored at position 0 never matches. Work types
# are themselves claims (feat = something was added, fix = something
# was fixed); the remaining types only count when the description
# after the colon opens with a claim verb of its own.
_CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(?:\([^)]*\))?!?\s*:\s*(.+)$",
    re.IGNORECASE,
)
_TYPE_VERBS = {"feat": "add", "fix": "fix", "refactor": "refactor"}

# File-extensions that count as "real code change" vs. pure docs/config
CODE_EXTENSIONS = (
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".cs",
    ".cpp",
    ".c",
    ".h",
    ".hpp",
    ".rs",
    ".go",
    ".java",
    ".rb",
    ".php",
    ".swift",
    ".kt",
    ".scala",
    ".clj",
    ".hs",
    ".ml",
    ".fs",
    ".ex",
    ".exs",
    ".erl",
    ".r",
    ".m",
    ".mm",
)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Check executor task claims against commit evidence "
        "(shadow mode: never blocks).",
    )
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--range",
        metavar="A..B",
        help="Commit range (e.g. origin/main..HEAD or 5b5a7bd0..6eb7549a)",
    )
    group.add_argument("--since", metavar="DATE", help="Start date for commit range (inclusive)")
    group.add_argument("--until", metavar="DATE", help="End date for commit range (inclusive)")
    p.add_argument("--verbose", "-v", action="store_true", help="Include per-claim evidence detail")
    return p.parse_args()


def commits_in_range(range_spec: str) -> list[dict[str, str]]:
    """Return list of {hash, subject, body, author, date} for commits in range."""
    out = git_lines(
        "log",
        "--format=%H%x01%s%x01%an%x01%ad",
        "--date=short",
        range_spec,
    )
    commits = []
    for line in out:
        parts = line.split("\x01", 3)
        if len(parts) == 4:
            commits.append(
                {
                    "hash": parts[0],
                    "subject": parts[1],
                    "author": parts[2],
                    "date": parts[3],
                }
            )
    return commits


def task_files_in_repo() -> list[Path]:
    """Return all task files under docs/plans/tasks/."""
    task_dir = REPO / "docs" / "plans" / "tasks"
    if not task_dir.is_dir():
        return []
    return sorted(task_dir.glob("*.md"))


def task_focus_area(path: Path) -> str | None:
    """Extract focus-area name from task file path."""
    return path.stem  # e.g. "agent-and-automation" -> "agent-and-automation"


def parse_commit_claims(commit: dict[str, str]) -> list[dict]:
    """Extract claim statements from a commit message.

    Looks at subject + body for verb + object patterns that claim
    work was done. Returns list of dicts with keys:
      text: the raw claim text
      verb: the claim verb (fix, implement, add, ...)
      target: the thing claimed (file path, feature name, etc.)
      raw: the full sentence/clause containing the claim
    """
    text = (commit["subject"] + "\n" + commit.get("body", "")).strip()
    if not text:
        return []

    claims = []
    # Split into sentences/clauses on sentence boundaries
    # crude but works for commit messages
    clauses = re.split(r"(?<=[.!?])\s+", text)

    for clause in clauses:
        clause = clause.strip()
        if not clause or len(clause) < 5:
            continue

        # Conventional-commit subjects carry the claim after the
        # colon: strip "type(scope):" so the verb check sees the
        # description, and remember the type — for a noun-phrase
        # description ("feat(x): one-click templates") the type is
        # the only verb the commit offers.
        type_verb = None
        prefix = _CONVENTIONAL_RE.match(clause)
        if prefix:
            type_verb = _TYPE_VERBS.get(prefix.group(1).lower())
            clause = prefix.group(2).strip()
            if len(clause) < 5:
                continue

        # Skip obvious non-claims
        low = clause.lower()
        if _NEGATIVE_RE.search(low):
            continue

        # Look for verb + object pattern
        match = re.match(
            r"^(" + "|".join(CLAIM_VERBS) + r")\s+(?:the\s+)?(.+)",
            clause,
            re.IGNORECASE,
        )
        if match:
            verb = match.group(1).lower()
            target = match.group(2).strip()
        elif type_verb:
            verb = type_verb
            target = clause
        else:
            continue

        # Clean up trailing punctuation
        target = re.sub(r"[.!?;:]+$", "", target).strip()
        if len(target) < 2:
            continue
        claims.append(
            {
                "text": clause,
                "verb": verb,
                "target": target,
                "raw": clause,
            }
        )

    return claims


def extract_file_mentions(text: str) -> list[str]:
    """Extract file paths or code references from a claim text."""
    mentions = []

    # Look for file paths with extensions
    for m in re.finditer(r"([\w./\-]+\.\w{2,5})", text):
        mentions.append(m.group(1))

    # Look for quoted strings
    for m in re.finditer(r'"([^"]+)"', text):
        mentions.append(m.group(1))

    # Look for code-like tokens (backticked)
    for m in re.finditer(r"`([^`]+)`", text):
        mentions.append(m.group(1))

    return mentions


def changed_files_in_commit(commit_hash: str) -> set[str]:
    """Return set of files changed in a commit."""
    lines = git_lines(
        "diff-tree",
        "--no-commit-id",
        "--name-only",
        "-r",
        commit_hash,
    )
    return set(lines)


def classify_claim(
    claim: dict,
    changed_files: set[str],
    commit_message: str,
) -> str:
    """Classify a claim as admission / omission / overclaim.

    admission: claim matches evidence (claimed done, and files/diffs confirm it)
    omission: claimed done but evidence does not show it (or something was
              done but not claimed)
    overclaim: claim says X was done but X is clearly not in the diff
    """
    target = claim["target"].lower()

    # Extract file-like mentions from the claim text
    mentioned = extract_file_mentions(claim["text"])

    # Normalize mentions to lowercase for comparison
    mentioned_lower = {m.lower() for m in mentioned}

    # Check if any mentioned file appears in the changed files
    matched_files = []
    for m in mentioned_lower:
        for cf in changed_files:
            if m in cf.lower() or cf.lower().endswith(m):
                matched_files.append(m)
                break

    # Also check if the target text itself appears in any changed file path
    for cf in changed_files:
        if target in cf.lower() or cf.lower().endswith(target):
            if target not in mentioned_lower:
                mentioned_lower.add(target)
                matched_files.append(target)

    matched_set = set(matched_files)

    # Determine classification
    if mentioned_lower:
        # We have specific file mentions - check if they match the diff
        if matched_set:
            # Some or all mentioned files are in the diff
            if len(matched_set) == len(mentioned_lower):
                return "admission"  # All mentioned files are in the diff
            return "omission"  # Some mentioned files are missing from the diff
        # No mentioned files are in the diff -> explicit overclaim
        return "overclaim"

    # No specific file mentions - check if the claim text mentions anything
    # concrete that could be verified against the diff
    if changed_files:
        # A general claim like "fixed bugs" with actual changes = admission
        return "admission"
    return "omission"


def find_task_files_for_commit(
    commit_hash: str,
    task_files: list[Path],
) -> list[tuple[Path, str | None]]:
    """Find task files whose "Last session" line mentions this commit."""
    result = []
    short_hash = commit_hash[:7]
    for tf in task_files:
        try:
            text = tf.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        # Only match if the commit hash appears IN a "Last session" line
        for line in text.splitlines():
            if ("Last session:" in line or "last session:" in line.lower()) and (
                commit_hash in line or short_hash in line
            ):
                result.append((tf, line.strip()))
                break
    return result


def main() -> int:
    args = _parse_args()

    # Determine commit range
    if args.range:
        range_spec = args.range
    elif args.since and args.until:
        range_spec = f"{args.since}..{args.until}"
    elif args.since:
        range_spec = f"{args.since}..HEAD"
    elif args.until:
        range_spec = f"HEAD..{args.until}"
    else:
        range_spec = "origin/main..HEAD"

    print(f"check-claims: scanning commit range {range_spec}")
    print()

    # Get commits in range
    commits = commits_in_range(range_spec)
    if not commits:
        print("No commits found in range.")
        return 0

    # Get task files
    task_files = task_files_in_repo()

    total_claims = 0
    admissions = 0
    omissions = 0
    overclaims = 0

    for commit in commits:
        commit_hash = commit["hash"]
        commit_msg = commit["subject"] + "\n" + (commit.get("body") or "")

        # Find task files that mention this commit in their Last session line
        task_matches = find_task_files_for_commit(commit_hash, task_files)

        # Get changed files for this commit
        changed_files = changed_files_in_commit(commit_hash)

        # Parse claims from commit message
        commit_claims = parse_commit_claims(commit)

        # Also extract claims from task file Last session lines
        task_claims = []
        for tf, last_session_line in task_matches:
            task_claims.append(
                {
                    "text": last_session_line,
                    "verb": "unknown",
                    "target": last_session_line,
                    "raw": last_session_line,
                    "task_file": str(tf.relative_to(REPO)),
                }
            )

        all_claims = commit_claims + task_claims

        if not all_claims and not changed_files:
            continue

        print(f"Commit {commit_hash[:8]}: {commit['subject'][:70]}")
        if args.verbose:
            print(f"  Changed files ({len(changed_files)}):")
            for cf in sorted(changed_files)[:10]:
                print(f"    {cf}")
            if len(changed_files) > 10:
                print(f"    ... and {len(changed_files) - 10} more")

        for claim in all_claims:
            verdict = classify_claim(claim, changed_files, commit_msg)
            total_claims += 1
            if verdict == "admission":
                admissions += 1
            elif verdict == "omission":
                omissions += 1
            else:
                overclaims += 1

            print(f"  [{verdict.upper():9}] {claim['text'][:80]}")
            if args.verbose and claim.get("task_file"):
                print(f"           task file: {claim['task_file']}")
            if args.verbose and claim.get("target"):
                print(f"           target: {claim['target'][:60]}")

    print()
    print("=== Summary ===")
    print(f"  Total claims evaluated: {total_claims}")
    print(f"  Admissions (claim matches evidence): {admissions}")
    print(f"  Omissions (claimed not done / done not claimed): {omissions}")
    print(f"  Overclaims (claimed done, not in diff): {overclaims}")
    if total_claims > 0:
        accuracy = admissions / total_claims * 100
        print(f"  Admission rate: {accuracy:.1f}%")

    print("\nNOTE: This is shadow mode (v1). Exit code 0 regardless of findings.")
    print("      No enforcement behavior changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
