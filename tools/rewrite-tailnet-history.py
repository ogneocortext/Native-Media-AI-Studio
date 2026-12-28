#!/usr/bin/env python3
"""Rewrite git history to remove concrete tailnet addresses (Decision C).

The working tree no longer contains any tailnet IP/hostname (see
tools/validation/check-no-tailnet.py), but old commits still do -- a stranger who
clones this repo could read them from history. This tool scrubs them
from history with git-filter-repo's --replace-text.

Safety posture:
  * Default is a DRY RUN: it clones the repo into a temp scratch dir,
    rewrites the clone, verifies no banned string survives in any
    commit, and reports how many commits changed. Nothing is pushed
    and the real repo is untouched.
  * --execute FIRST writes a full bundle backup (git bundle create)
    outside the repo, then rewrites this repo in place and REMOVES the
    origin remote (filter-repo's own safety behaviour). Pushing the
    rewritten refs is a separate, explicit step the operator performs
    in a coordinated window -- every other clone (fleet agents, the
    cloud sandbox) must re-clone or hard-reset afterwards.

The replacement literals are read from gitignored config/local.json at
runtime, so this tracked file never contains a real address itself.

Run:  python tools/rewrite-tailnet-history.py [--dry-run] | --execute
"""

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]


def build_replacements() -> list[tuple[str, str]]:
    local = json.loads((ROOT / "config" / "local.json").read_text(encoding="utf-8"))
    tailnet = local.get("tailscale", {})
    pairs: list[tuple[str, str]] = []
    hostname = tailnet.get("hostname", "")
    if hostname:
        parts = hostname.split(".")
        bare_alt = parts[0].capitalize() if parts[0].islower() else parts[0].upper()
        pairs.append((hostname, "<tailnet-hostname>"))
        if len(parts) > 1:
            pairs.append((".".join(parts[1:]), "<tailnet-domain>"))
        pairs.extend([(parts[0], "<this-rig>"), (bare_alt, "localhost")])
    if tailnet.get("ipv4"):
        pairs.append((tailnet["ipv4"], "${TAILSCALE_IPV4}"))
    if tailnet.get("maya_client_ipv4"):
        pairs.append((tailnet["maya_client_ipv4"], "${MAYA_CLIENT_IPV4}"))
    return pairs


def replace_file(pairs: list[tuple[str, str]]) -> pathlib.Path:
    fh = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    for old, new in pairs:
        fh.write(f"{old}==>{new}\n")
    fh.close()
    return pathlib.Path(fh.name)


def run(cmd: list[str], cwd: pathlib.Path | None = None) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, cwd=cwd, check=True)


def count_hits(repo: pathlib.Path, pairs: list[tuple[str, str]]) -> int:
    hits = 0
    needles = [p[0] for p in pairs]
    for needle in needles:
        out = subprocess.run(
            ["git", "log", "--all", "--oneline", "-S", needle],
            cwd=repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        hits += len([line for line in out.stdout.splitlines() if line.strip()])
    return hits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--execute", action="store_true", help="rewrite THIS repo in place (dry run is the default)"
    )
    args = ap.parse_args()

    pairs = build_replacements()
    if not pairs:
        print("config/local.json has no tailscale values; nothing to do")
        return 1
    rep = replace_file(pairs)
    print(f"{len(pairs)} replacements prepared (literals stay outside the repo)")

    if not args.execute:
        scratch = pathlib.Path(tempfile.mkdtemp(prefix="tailnet-rewrite-"))
        clone = scratch / "repo"
        print(f"dry run: cloning to {clone}")
        run(["git", "clone", "--quiet", str(ROOT), str(clone)])
        before = count_hits(clone, pairs)
        print(f"dry run: {before} commit-touches carry a tailnet string")
        run(["git", "filter-repo", "--force", "--replace-text", str(rep)], cwd=clone)
        after = count_hits(clone, pairs)
        total = subprocess.run(
            ["git", "rev-list", "--all", "--count"],
            cwd=clone,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout.strip()
        print(f"dry run: {total} commits total; tailnet touches after rewrite: {after}")
        print(f"dry run clone kept at {clone} for inspection (delete when satisfied)")
        return 0 if after == 0 else 1

    backup = ROOT.parent / f"{ROOT.name}-pre-tailnet-rewrite.bundle"
    print(f"execute: bundling full backup to {backup}")
    run(["git", "bundle", "create", str(backup), "--all"])
    run(["git", "filter-repo", "--force", "--replace-text", str(rep)], cwd=ROOT)
    after = count_hits(ROOT, pairs)
    print(f"execute: tailnet touches after rewrite: {after}")
    print("execute: origin remote was removed by filter-repo; re-add it and")
    print("execute: force-push --all in a coordinated window, then have every")
    print("execute: other clone re-clone (old clones still carry the strings).")
    return 0 if after == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
