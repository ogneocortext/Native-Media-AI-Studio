#!/usr/bin/env python3
"""
skill_evals.py — Skill eval harness for the Native Media AI Studio skill catalog.

Modes:
  lint   — Static checks (frontmatter, description length, mirror consistency,
           description overlap, query-bank coverage). Zero external deps.
  route  — Simulated skill routing via local Ollama chat model. Presents the
           name+description catalog plus one query, asks which skills (if any)
           it would load. 3 runs per query; reports trigger rate / FP rate.
  live   — Not implemented (no confirmed headless skill-invocation interface).

Usage:
  python tools/skill-evals/skill_evals.py lint
  python tools/skill-evals/skill_evals.py route [--skill <name>] [--model <name>]
  python tools/skill-evals/skill_evals.py route --all

Exit codes:
  0 — all hard checks passed (lint) or no hard failures (route)
  1 — hard failure (lint: missing frontmatter, mirror drift, missing query bank;
                     route: Ollama unreachable, bad response)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL_DIRS = [
    REPO_ROOT / ".claude" / "skills",
    REPO_ROOT / ".kilo" / "skills",
    REPO_ROOT / ".devin" / "skills",
    REPO_ROOT / ".agents" / "skills",
]
QUERY_FILE = REPO_ROOT / "tools" / "skill-evals" / "queries.json"
RESULT_DIR = REPO_ROOT / "tools" / "skill-evals" / "results"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _read_frontmatter(path: Path) -> dict[str, str] | None:
    """Parse YAML frontmatter --- ... --- from the top of a file."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return None
    lines = text.split("\n")
    end = None
    for i in range(1, min(len(lines), 50)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None
    front = {}
    for line in lines[1:end]:
        if ":" in line:
            key, _, val = line.partition(":")
            front[key.strip()] = val.strip()
    return front


def _find_skill_files() -> list[Path]:
    """Collect every SKILL.md under the canonical skill dirs."""
    found: list[Path] = []
    for d in SKILL_DIRS:
        if not d.is_dir():
            continue
        for f in d.rglob("SKILL.md"):
            found.append(f)
    return sorted(found)


# ---------------------------------------------------------------------------
# Mode 1 — lint (static, no LLM)
# ---------------------------------------------------------------------------

def lint() -> int:
    errors: list[str] = []
    warnings: list[str] = []

    skills = _find_skill_files()
    if not skills:
        print("lint: no SKILL.md files found under any skill dir")
        return 1

    # 1. frontmatter + description length
    for path in skills:
        fm = _read_frontmatter(path)
        if fm is None:
            errors.append(f"{path}: missing frontmatter")
            continue
        name = fm.get("name", "")
        desc = fm.get("description", "")
        if not name:
            errors.append(f"{path}: missing name in frontmatter")
        if not desc:
            errors.append(f"{path}: missing description in frontmatter")
        elif len(desc) > 600:
            warnings.append(f"{path}: description {len(desc)} chars (>600)")

    # 2. mirror consistency — byte-identical across trees
    by_name: dict[str, list[Path]] = {}
    for p in skills:
        fm = _read_frontmatter(p)
        name = fm.get("name") if fm else p.parent.name
        by_name.setdefault(name, []).append(p)
    for name, paths in sorted(by_name.items()):
        if len(paths) < 2:
            continue
        hashes = {_sha256(p) for p in paths}
        if len(hashes) > 1:
            errors.append(f"{name}: mirror drift across {len(paths)} copies")

    # 3. description overlap (token-Jaccard > 0.6)
    descs: dict[str, str] = {}
    for p in skills:
        fm = _read_frontmatter(p)
        if fm and fm.get("description"):
            descs[fm["name"]] = fm["description"]

    names = sorted(descs)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a = set(descs[names[i]].lower().split())
            b = set(descs[names[j]].lower().split())
            if not a or not b:
                continue
            jaccard = len(a & b) / len(a | b)
            if jaccard > 0.6:
                warnings.append(
                    f"description overlap {names[i]} vs {names[j]}: {jaccard:.2f}"
                )

    # 4. query-bank coverage
    try:
        qb = json.loads(QUERY_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        errors.append(f"{QUERY_FILE}: missing query bank")
        qb = {"skills": {}}

    qb_skills = qb.get("skills", {})
    for skill_name in sorted(descs):
        q = qb_skills.get(skill_name)
        if not q:
            warnings.append(f"{skill_name}: no query-bank entry")
            continue
        queries = q.get("queries", [])
        pos = sum(1 for qq in queries if qq.get("expect"))
        neg = sum(1 for qq in queries if not qq.get("expect"))
        if pos < 6:
            warnings.append(f"{skill_name}: only {pos} positive queries (< 6)")
        if neg < 6:
            warnings.append(f"{skill_name}: only {neg} negative queries (< 6)")

    # Report
    print(f"lint: {len(skills)} skill files across {len(SKILL_DIRS)} roots")
    if errors:
        print(f"  ERRORS ({len(errors)}):")
        for e in errors:
            print(f"    - {e}")
    if warnings:
        print(f"  warnings ({len(warnings)}):")
        for w in warnings:
            print(f"    - {w}")
    if not errors and not warnings:
        print("  all clean")
    return 1 if errors else 0


# ---------------------------------------------------------------------------
# Mode 2 — route (LLM-judged simulated routing)
# ---------------------------------------------------------------------------

def _ollama_chat(model: str, prompt: str) -> str | None:
    """Call Ollama /api/chat and return the raw response text, or None on failure."""
    import urllib.parse

    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0},
    }
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            if resp.status != 200:
                return None
            return resp.read().decode("utf-8")
    except (urllib.error.URLError, OSError, TimeoutError):
        return None


def _parse_skill_names(text: str) -> list[str]:
    """Extract skill names from a model's comma-separated answer."""
    # Try JSON array first
    text = text.strip()
    if text.startswith("["):
        try:
            arr = json.loads(text)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
        except json.JSONDecodeError:
            pass
    # Fallback: comma/semicolon/newline split
    parts = re.split(r"[,;\n]", text)
    return [p.strip().strip('"').strip("'") for p in parts if p.strip()]


def route(model: str, skills: list[str] | None = None) -> int:
    """Run route mode: simulate which skills an LLM would load per query."""
    skills = _find_skills_for_route(skills)
    if not skills:
        print("route: no skills found")
        return 1

    # Build catalog text
    catalog_lines = []
    for s in skills:
        fm = _read_frontmatter(s)
        name = fm.get("name", s.parent.name) if fm else s.parent.name
        desc = fm.get("description", "") if fm else ""
        catalog_lines.append(f"- {name}: {desc}")
    catalog = "\n".join(catalog_lines)

    # Load queries
    try:
        qb = json.loads(QUERY_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"route: {QUERY_FILE} not found")
        return 1
    qb_skills = qb.get("skills", {})

    results: dict[str, dict] = {}
    for s in skills:
        fm = _read_frontmatter(s)
        name = fm.get("name", s.parent.name) if fm else s.parent.name
        q_entries = qb_skills.get(name, {}).get("queries", [])
        results[name] = {
            "queries": q_entries,
            "trigger_hits": 0,
            "trigger_total": 0,
            "fp_hits": 0,
            "fp_total": 0,
        }

    for s in skills:
        fm = _read_frontmatter(s)
        name = fm.get("name", s.parent.name) if fm else s.parent.name
        entries = qb_skills.get(name, {}).get("queries", [])
        if not entries:
            continue
        for qentry in entries:
            q = qentry.get("q", "")
            expect = bool(qentry.get("expect"))
            prompt = (
                "You are a skill router for a coding agent. Given the following "
                "catalog of skills (name + description) and a single user query, "
                "reply with ONLY the skill names (comma-separated) that should be "
                "loaded for that query, or an empty list if none match.\n\n"
                f"Catalog:\n{catalog}\n\n"
                f"Query: {q}\n"
                "Answer:"
            )
            trigger_count = 0
            for _ in range(3):
                raw = _ollama_chat(model, prompt)
                if raw is None:
                    print(f"route: Ollama unreachable for '{name}:{q}'")
                    return 1
                try:
                    parsed = json.loads(raw)
                    msg = parsed.get("message", {}).get("content", "")
                except json.JSONDecodeError:
                    msg = raw
                matched = name in _parse_skill_names(msg)
                if matched:
                    trigger_count += 1
            total = 3
            results[name]["trigger_total"] += total
            results[name]["trigger_hits"] += trigger_count
            if expect:
                # For expect:true, we want the target skill to trigger
                pass  # counted above
            else:
                # For expect:false, any trigger is a false positive
                results[name]["fp_hits"] += trigger_count
                results[name]["fp_total"] += total

    # Report
    print("route results:")
    overall_trig = 0
    overall_trig_total = 0
    overall_fp = 0
    overall_fp_total = 0
    for name, r in sorted(results.items()):
        tr = r["trigger_hits"] / r["trigger_total"] if r["trigger_total"] else 0.0
        fp = r["fp_hits"] / r["fp_total"] if r["fp_total"] else 0.0
        overall_trig += r["trigger_hits"]
        overall_trig_total += r["trigger_total"]
        overall_fp += r["fp_hits"]
        overall_fp_total += r["fp_total"]
        status = "PASS" if (tr > 0.5 and fp <= 0.33) else "FAIL"
        print(
            f"  {name:28s} trigger={tr:.2f} ({r['trigger_hits']}/{r['trigger_total']}) "
            f"fp={fp:.2f} ({r['fp_hits']}/{r['fp_total']}) {status}"
        )
    print(
        f"  {'OVERALL':28s} trigger={overall_trig/overall_trig_total:.2f} "
        f"({overall_trig}/{overall_trig_total}) "
        f"fp={overall_fp/overall_fp_total:.2f} ({overall_fp}/{overall_fp_total})"
    )
    return 0


def _find_skills_for_route(skills: list[str] | None) -> list[str]:
    """Return the list of skill files to use for routing."""
    all_files = _find_skill_files()
    if not skills:
        return all_files
    name_set = set(skills)
    return [p for p in all_files if _read_frontmatter(p).get("name") in name_set]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Skill eval harness")
    parser.add_argument("mode", choices=["lint", "route", "live"], help="gate mode")
    parser.add_argument("--skill", help="run only this skill (route mode)")
    parser.add_argument("--model", default="qwen3.5:4b", help="Ollama model for route mode")
    args = parser.parse_args()

    if args.mode == "lint":
        return lint()
    if args.mode == "route":
        skills = [args.skill] if args.skill else None
        return route(model=args.model, skills=skills)
    if args.mode == "live":
        print("live mode: not implemented (see spec §Mode 3)")
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())