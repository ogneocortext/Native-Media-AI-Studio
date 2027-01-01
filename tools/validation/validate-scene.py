#!/usr/bin/env python3
"""validate-scene.py — validate a scene-spec/v0 file before any engine runs.

Usage:
    python tools/validation/validate-scene.py scene.json \
        [--config config/asset-budgets.json] \
        [--registries config/scene-registries.json] \
        [--analysis-features kick bar] \
        [--json]

Exit codes: 0 = valid (warnings allowed), 1 = violations, 2 = usage/IO error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "packages" / "backend"))

from app.services.scene_validation import (  # noqa: E402
    load_budget_config,
    validate_scene_file,
)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("scene", type=Path, help="scene-spec/v0 JSON file")
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "config" / "asset-budgets.json",
        help="asset/scene budget config (default: config/asset-budgets.json)",
    )
    parser.add_argument(
        "--registries",
        type=Path,
        default=None,
        help="optional JSON registry file (camera rigs, lenses, looks, primitives, materials, characters)",
    )
    parser.add_argument(
        "--analysis-features",
        nargs="+",
        default=None,
        help="feature names present in the measured analysis",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if not args.scene.is_file():
        print(f"error: scene file not found: {args.scene}", file=sys.stderr)
        return 2
    try:
        budgets = load_budget_config(args.config)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"error: cannot load budget config {args.config}: {exc}", file=sys.stderr)
        return 2
    registries = None
    if args.registries is not None:
        try:
            registries = json.loads(args.registries.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"error: cannot load registries {args.registries}: {exc}", file=sys.stderr)
            return 2
        if not isinstance(registries, dict):
            print("error: registries must be a JSON object", file=sys.stderr)
            return 2

    try:
        report = validate_scene_file(
            args.scene,
            budgets=budgets,
            registries=registries,
            analysis_features=set(args.analysis_features) if args.analysis_features else None,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"error: cannot validate scene {args.scene}: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(f"scene validation — {args.scene}")
        if report.ok:
            print("  OK")
        else:
            print("  FAIL")
        for violation in report.errors:
            print(f"  ERROR {violation.code} {violation.path}: {violation.message}")
        for violation in report.warnings:
            print(f"  WARN  {violation.code} {violation.path}: {violation.message}")
        if report.features_used:
            print(f"  features_used: {', '.join(report.features_used)}")

    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
