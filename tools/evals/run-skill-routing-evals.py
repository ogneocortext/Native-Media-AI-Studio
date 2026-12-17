#!/usr/bin/env python3
"""Run the skill-routing eval set against the local skill catalog.

Feeds each prompt from tools/evals/skills-routing.prompts.csv to a local
Ollama chat model together with the catalog exactly as an agent host sees
it (skill name + frontmatter description), and checks whether the model
picks the expected skill — or NONE for negative cases.

This measures DESCRIPTION quality and catalog routing, which is the layer
we control. It does not exercise each host's real loader (Kilo/Devin/Cline
have their own triggers and budgets); treat results as a routing-precision
proxy, per the 2026 eval guidance (negative cases matter most, grade the
outcome not the path, deterministic temperature).

Run:
  python tools/evals/run-skill-routing-evals.py                 # all cases, default model
  python tools/evals/run-skill-routing-evals.py --limit 8       # smoke run
  python tools/evals/run-skill-routing-evals.py --model llama3.1:8b
  python tools/evals/run-skill-routing-evals.py --fail-under 80 # exit 1 below N% pass

Every run writes per-case raw results (id, expected, predicted, pass,
prompt) to raw-results-<model>.csv beside this script (override with
--out), so a published score can be re-scored against the CSV labels.

Requires Ollama on http://127.0.0.1:11434 with the chosen model pulled.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANON = ROOT / ".claude" / "skills"
CSV_PATH = ROOT / "tools" / "evals" / "skills-routing.prompts.csv"
OLLAMA = "http://127.0.0.1:11434"

try:
    import yaml
except ImportError:  # pragma: no cover - fallback for envs without PyYAML
    yaml = None


def parse_frontmatter(path: Path) -> dict[str, str]:
    """Return {name, description} from a SKILL.md, yaml if available."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    block = text[3:end].strip("\n")
    if yaml is not None:
        try:
            data = yaml.safe_load(block) or {}
            return {k: str(v) for k, v in data.items() if isinstance(v, str)}
        except yaml.YAMLError:
            pass
    # Fallback: name: x / description: >- folded or plain scalar
    out: dict[str, str] = {}
    lines = block.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("name:") and "name" not in out:
            out["name"] = line.split(":", 1)[1].strip().strip('"').strip("'")
        elif line.startswith("description:") and "description" not in out:
            raw = line.split(":", 1)[1].strip()
            if raw in (">-", ">", "|-", "|"):
                buf = []
                i += 1
                while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                    buf.append(lines[i].strip())
                    i += 1
                out["description"] = " ".join(b for b in buf if b)
                continue
            out["description"] = raw.strip('"').strip("'")
        i += 1
    return out


def load_catalog() -> list[tuple[str, str]]:
    """(name, description) for every canonical skill, sorted by name."""
    catalog = []
    for d in sorted(CANON.iterdir()):
        if not d.is_dir():
            continue
        fm = parse_frontmatter(d / "SKILL.md")
        catalog.append((fm.get("name", d.name), fm.get("description", "")))
    return catalog


def load_cases() -> list[dict[str, str]]:
    with CSV_PATH.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ask_model(model: str, prompt: str) -> str:
    """One chat completion; returns the model's raw reply text."""
    body = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_predict": 32},
        }
    ).encode()
    req = urllib.request.Request(
        f"{OLLAMA}/api/chat", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)["message"]["content"].strip()


def normalize(reply: str, names: set[str]) -> str:
    """Map a free-text reply to a skill name or NONE."""
    low = reply.lower().strip().strip("`'\". ")
    for n in names:
        if low == n.lower() or low == f"/{n.lower()}":
            return n
    if "none" in low or "no skill" in low or "n/a" in low:
        return "NONE"
    # tolerate 'skill: name' or '**name**' wrappers
    for n in names:
        if n.lower() in low:
            return n
    return "NONE" if not low else f"?{low[:40]}"


SYSTEM_PROMPT = """You are the skill router of a coding agent. Given a catalog of \
available skills (name + description) and a user request, reply with ONLY \
the single best skill name to load, or NONE if no skill applies. No \
explanation, no punctuation."""


def build_user_prompt(catalog: list[tuple[str, str]], request: str) -> str:
    lines = ["SKILLS:"]
    lines += [f"- {n}: {d}" for n, d in catalog]
    lines += ["", f"USER REQUEST: {request}", "", "Answer with the skill name or NONE:"]
    return "\n".join(lines)


def main() -> int:
    global CSV_PATH
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3.5:4b")
    ap.add_argument("--limit", type=int, default=0, help="only run first N cases")
    ap.add_argument(
        "--fail-under", type=float, default=-1, help="exit 1 if pass rate %% is below this"
    )
    ap.add_argument("--csv", default=str(CSV_PATH))
    ap.add_argument(
        "--out",
        default="",
        help="raw per-case results CSV (default: raw-results-<model>.csv beside this script)",
    )
    args = ap.parse_args()

    CSV_PATH = Path(args.csv)

    catalog = load_catalog()
    names = {n for n, _ in catalog}
    cases = load_cases()
    if args.limit:
        cases = cases[: args.limit]

    print(f"model={args.model} catalog={len(catalog)} skills cases={len(cases)}")
    results = []
    for case in cases:
        reply = ask_model(args.model, build_user_prompt(catalog, case["prompt"]))
        pred = normalize(reply, names)
        expected = case["expected_skill"].strip()
        want_trigger = case["should_trigger"].strip().lower() == "true"
        if want_trigger:
            ok = pred == expected
        else:
            ok = pred == "NONE"
        results.append((case["id"], expected or "NONE", pred, ok, case["prompt"]))
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {case['id']}: want={expected or 'NONE'} got={pred}")

    passed = sum(1 for r in results if r[3])
    total = len(results)
    pct = 100.0 * passed / total if total else 0.0
    print(f"\n{passed}/{total} passed ({pct:.1f}%)")

    fails = [r for r in results if not r[3]]
    if fails:
        print("\nFailures:")
        for cid, want, got, _, prompt in fails:
            print(f"  {cid}: want={want} got={got} :: {prompt[:80]}")

    out_path = (
        Path(args.out)
        if args.out
        else Path(__file__).parent
        / f"raw-results-{args.model.replace('/', '_').replace(':', '_')}.csv"
    )
    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "expected", "predicted", "pass", "prompt"])
        for cid, want, got, ok, prompt in results:
            w.writerow([cid, want, got, "true" if ok else "false", prompt])
    print(f"raw results written to {out_path}")

    if args.fail_under >= 0 and pct < args.fail_under:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
