#!/usr/bin/env python3
"""Fail when the backend's OpenAPI surface drifts from the committed snapshot.

Why this exists
---------------
Decorator losses during mechanical refactors are invisible to every
other check here: dropping a ``@router.get`` line still imports, still
type-checks, still passes arch/ruff, and only shows up as a route that
quietly stopped existing. It happened twice in one session (T-PLT-120
audio split, caught only by a hand-rolled before/after OpenAPI diff).
This gate makes that diff permanent and automatic: the sorted
``METHOD path`` list from ``app.openapi()`` must match
``tools/route-snapshot.txt`` exactly. Intentional route changes update
the snapshot in the same commit (``--write``), so the snapshot diff in
review IS the API-surface diff.

Usage:
    python tools/validation/check-route-snapshot.py          # compare (gate mode)
    python tools/validation/check-route-snapshot.py --write  # refresh snapshot
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "packages" / "backend"))
sys.path.insert(0, str(REPO))

SNAPSHOT = REPO / "tools" / "route-snapshot.txt"


def collect() -> list[str]:
    from app.main import app

    rows = []
    for path, operations in app.openapi()["paths"].items():
        for method in operations:
            rows.append(f"{method.upper()} {path}")
    return sorted(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--write", action="store_true", help="rewrite tools/route-snapshot.txt from the live app"
    )
    args = parser.parse_args()

    current = collect()

    if args.write:
        SNAPSHOT.write_text("\n".join(current) + "\n", encoding="utf-8", newline="")
        print(f"wrote {len(current)} operations -> {SNAPSHOT.relative_to(REPO)}")
        return 0

    if not SNAPSHOT.is_file():
        print(
            f"error: snapshot missing at {SNAPSHOT.relative_to(REPO)}; "
            "run with --write and commit the result",
            file=sys.stderr,
        )
        return 1

    expected = [line for line in SNAPSHOT.read_text(encoding="utf-8").splitlines() if line.strip()]
    if current == expected:
        print(f"route snapshot OK ({len(current)} operations)")
        return 0

    added = sorted(set(current) - set(expected))
    removed = sorted(set(expected) - set(current))
    print("route snapshot MISMATCH (API surface drift):", file=sys.stderr)
    for row in added:
        print(f"  + {row}", file=sys.stderr)
    for row in removed:
        print(f"  - {row}", file=sys.stderr)
    print(
        "If this change is intentional, run "
        "`python tools/validation/check-route-snapshot.py --write` and commit the "
        "updated snapshot in the same change.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
