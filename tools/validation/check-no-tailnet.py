#!/usr/bin/env python3
"""Fail if a concrete tailnet (Tailscale) address lands in a tracked file.

The owner's tailnet IPv4/hostname (and the cloud agent's tailnet IP) are
machine-local secrets of identification: agents on this machine read them
from gitignored config/local.json, but a stranger cloning this repo must
never see them. Tracked code/docs use ${TAILSCALE_IPV4} /
<tailnet-hostname> placeholders instead.

How it stays honest without hardcoding the addresses: the exact strings
to ban are read from config/local.json at runtime (it is gitignored, so
this file can name them without containing them). A generic backstop --
any concrete <host>.<domain>.ts.net name, and any 100.x.y.z address other
than the 100.64.0.0 CIDR base used in SSRF range tables -- still fires on
a fresh clone that has no local.json.

Run:  python tools/validation/check-no-tailnet.py
Exit 0 = clean, 1 = at least one concrete tailnet address in a tracked file.
"""

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SELF = pathlib.Path(__file__).resolve()

TEXT_EXTENSIONS = (
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".py",
    ".md",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".ps1",
    ".sh",
    ".css",
    ".html",
    ".txt",
    ".cfg",
    ".ini",
    ".go",
    ".xml",
)

# Files allowed to mention a generic pattern on purpose.
ALLOWLIST_FILES = {
    "tools/validation/check-no-tailnet.py",  # this checker documents the patterns
}
# The CGNAT CIDR base is documentation of a range, not an address.
ALLOWLIST_STRINGS = {"100.64.0.0"}


def tracked_files() -> list[pathlib.Path]:
    out = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    files = []
    for rel in out.stdout.splitlines():
        p = ROOT / rel
        if p.is_file() and p.suffix.lower() in TEXT_EXTENSIONS and rel not in ALLOWLIST_FILES:
            files.append(p)
    # Also scan not-yet-tracked staged newcomers the example configs etc.
    for rel in ("config/local.example.json", "config/tailscale-acl-muse.example.json"):
        p = ROOT / rel
        if p.is_file() and p not in files:
            files.append(p)
    return files


def banned_strings() -> list[str]:
    """Exact addresses from gitignored config/local.json (never printed)."""
    banned: list[str] = []
    local = ROOT / "config" / "local.json"
    try:
        data = json.loads(local.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    tailnet = data.get("tailscale", {}) if isinstance(data, dict) else {}
    if isinstance(tailnet, dict):
        for value in tailnet.values():
            if isinstance(value, str) and value and "<" not in value:
                banned.append(value)
        hostname = tailnet.get("hostname", "")
        if isinstance(hostname, str) and hostname:
            banned.append(hostname.split(".")[0])  # bare device name
            parts = hostname.split(".")
            if len(parts) > 1:
                banned.append(".".join(parts[1:]))  # tailnet domain
    # Dedupe, longest first so FQDN wins over its bare label in reports.
    return sorted(set(banned), key=len, reverse=True)


GENERIC_PATTERNS = [
    re.compile(r"\b[a-z0-9-]+\.[a-z0-9-]+\.ts\.net\b", re.IGNORECASE),
    re.compile(r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"),
]


def main() -> int:
    banned = banned_strings()
    violations: list[str] = []
    for path in tracked_files():
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = path.relative_to(ROOT).as_posix()
        for lineno, line in enumerate(text.splitlines(), 1):
            for needle in banned:
                if needle in line:
                    violations.append(
                        f"{rel}:{lineno}: concrete tailnet address "
                        f"(matches local.json value) -- use a placeholder"
                    )
                    break
            else:
                for pat in GENERIC_PATTERNS:
                    for m in pat.finditer(line):
                        if m.group(0) in ALLOWLIST_STRINGS:
                            continue
                        violations.append(
                            f"{rel}:{lineno}: concrete tailnet-shaped "
                            f"address {m.group(0)!r} -- use a placeholder"
                        )
                        break
    if violations:
        print("check-no-tailnet: FAIL")
        for v in violations:
            print("  " + v)
        return 1
    print(f"check-no-tailnet: clean ({len(banned)} local values guarded)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
