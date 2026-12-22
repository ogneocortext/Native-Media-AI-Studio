"""Command-line parser and main entry point for the gate runner."""

import argparse
import json
import os
import re
import sys
import tempfile
import threading
import time as _time
from pathlib import Path

from . import cache
from .executor import _materialize, run_lane
from .gates import gates
from .interpreter import _describe, candidate_list, read_cache, resolve_pnpm, resolve_python
from .selection import (
    changed_from_git,
    gate_all_relevant_files,
    gate_relevant,
    gate_relevant_files,
    select_gates,
)

# Import test analytics for saving results
try:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "packages" / "backend"))
    from app.core.database import (
        get_app_version,
        save_test_results,
        save_test_run,
    )

    TEST_ANALYTICS_AVAILABLE = True
except Exception:
    TEST_ANALYTICS_AVAILABLE = False


def _build_parser() -> argparse.ArgumentParser:
    """Command-line parser.

    argparse rather than hand-rolled index scanning: a bare ``--only`` used to
    select nothing and then run *every* gate, ``--help`` ran the whole suite,
    and a typo'd flag was ignored - each of which reads as success to whoever
    ran it. argparse makes a missing value an error and prints usage on -h.
    """
    p = argparse.ArgumentParser(
        prog="run-gates.py",
        description="Run every quality gate for the repository in one command "
        "(cheapest first, two concurrent lanes: python | node). "
        "Exit 0 = all selected gates passed.",
    )
    p.add_argument(
        "--only",
        nargs="+",
        metavar="GATE",
        help="run only these gates; a substring matches "
        "(e.g. 'py' matches both pytest and tools-pytest)",
    )
    p.add_argument(
        "--group",
        nargs="+",
        metavar="GROUP",
        help="run a predefined group of gates: 'py', 'node', 'fast', 'full' (all except e2e)",
    )
    p.add_argument("--e2e", action="store_true", help="include the opt-in Playwright gate")
    p.add_argument(
        "--list",
        action="store_true",
        help="list the gates and the resolved tools, then exit "
        "(uses the cached interpreter; forces no probes)",
    )
    p.add_argument(
        "--which-python",
        action="store_true",
        help="explain the interpreter choice with FULL re-"
        "verification of every candidate, then exit",
    )
    p.add_argument("--json", action="store_true", help="machine-readable JSON report")
    p.add_argument("--save-json", metavar="PATH", help="write the JSON report to a file")
    p.add_argument(
        "--fail-fast",
        action="store_true",
        help="stop at the first failing gate (the other lane "
        "finishes its current gate, then stops)",
    )
    p.add_argument(
        "--retry",
        type=int,
        default=0,
        metavar="N",
        help="retry each failed gate up to N extra times",
    )
    p.add_argument(
        "--fix",
        action="store_true",
        help="auto-fix where supported: ruff --fix, eslint --fix "
        "(corrections are applied in place before reporting)",
    )
    p.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="also show the last lines of output for passing gates "
        "(and run check-all.py's report-only doc checks)",
    )
    p.add_argument(
        "--no-stream",
        action="store_true",
        help="buffer each gate's output and print it at the end "
        "instead of streaming it line by line",
    )
    p.add_argument(
        "--serial",
        action="store_true",
        help="run the lanes one after the other instead of in "
        "parallel (deterministic output, slower)",
    )
    p.add_argument(
        "--changed",
        nargs="*",
        metavar="FILE",
        help="only run gates that could be affected by these "
        "changed file names (e.g. the unpushed commit batch). "
        "Gates that cannot be affected are reported [SKIP]. "
        "Without this, every selected gate runs as before. "
        "When the list is long, paths are written to a temp "
        "file and passed via --changed-from-file to avoid the "
        "OS command-line length limit.",
    )
    p.add_argument(
        "--changed-from-file",
        metavar="PATH",
        help="read changed file names from a file, one per "
        "line (used instead of --changed when the list "
        "is long enough to exceed the OS command-line "
        "limit); can be combined with --changed",
    )
    return p


# Gates whose output is retained (bounded tail) for test-analytics parsing.
TEST_ANALYTICS_GATES = {"pytest", "pytest-integration", "tools-pytest", "unit"}


def _save_gate_results_to_db(results, shared) -> dict:
    """Parse gate output and save test run results to database.

    Returns a small status dict for the JSON report; analytics must never
    break the gate run, so all failures are captured, not raised.
    """
    outcome = {"saved": 0, "skipped": 0, "error": None}
    try:
        for r in results:
            gate_name = r["name"]
            if gate_name not in TEST_ANALYTICS_GATES:
                continue
            # Only record gates that actually executed — a scoped-out or
            # skipped gate has no counts and would write a bogus 0-test row.
            if r["status"] not in ("PASS", "FAIL", "TIME"):
                outcome["skipped"] += 1
                continue

            output = shared.get("gate_output", {}).get(gate_name) or shared.get(
                "failed_output", {}
            ).get(gate_name, "")
            individual_results, totals = _parse_gate_output(output, gate_name)

            run_id = save_test_run(
                gate_name=gate_name,
                suite_name=gate_name,
                total_tests=totals["total_tests"],
                passed=totals["passed"],
                failed=totals["failed"],
                skipped=totals["skipped"],
                errors=totals["errors"],
                duration_ms=int(r["elapsed"] * 1000),
                app_version=get_app_version(),
            )
            if individual_results:
                save_test_results(run_id, individual_results)
            outcome["saved"] += 1
    except Exception as e:
        outcome["error"] = str(e)
        print(f"[test-analytics] Failed to save results: {e}", file=sys.stderr)
    return outcome


# pytest -v emits "<nodeid> PASSED|FAILED|SKIPPED|ERROR [ NN%]"; the short
# test summary emits "FAILED <nodeid> - reason". vitest verbose emits
# "✓/✗ <file > suite > test>" lines plus a "Tests  N passed | M failed" tally.
_PYTEST_VERBOSE = re.compile(r"^(\S+::\S+)\s+(PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\b")
_PYTEST_SUMMARY = re.compile(r"^(PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\s+(\S+::\S+)\b")
_PYTEST_COUNT = re.compile(r"(\d+)\s+(passed|failed|skipped|errors?|xfailed|xpassed|deselected)\b")
_VITEST_MARK = re.compile(r"^([✓✔×✗✕])\s+(.+?)\s*$")
_VITEST_FAIL = re.compile(r"^FAIL\s+(.+?)\s*$")
_VITEST_COUNT = re.compile(r"(\d+)\s+(passed|failed|skipped|todo)\b")


def _empty_totals() -> dict:
    return {"total_tests": 0, "passed": 0, "failed": 0, "skipped": 0, "errors": 0}


def _result_entry(name: str, status: str) -> dict:
    return {
        "name": name,
        "file_path": "",
        "status": status.lower(),
        "duration_ms": 0,
        "error_message": None,
        "error_type": None,
        "traceback": None,
    }


def _parse_gate_output(output: str, gate_name: str) -> tuple[list[dict], dict]:
    """Parse a test gate's captured output into (individual results, totals).

    Aggregate counts come from the runner's own summary line (authoritative);
    individual entries come from verbose per-test lines when present.
    """
    results: list[dict] = []
    seen: set[tuple[str, str]] = set()
    totals = _empty_totals()
    if not output:
        return results, totals

    def _add(name: str, status: str) -> None:
        key = (name, status.lower())
        if key not in seen:
            seen.add(key)
            results.append(_result_entry(name, status))

    count_re = _VITEST_COUNT if gate_name == "unit" else _PYTEST_COUNT
    count_lines = []
    for line in output.splitlines():
        s = line.strip()
        if not s:
            continue
        if gate_name == "unit":
            m = _VITEST_MARK.match(s)
            if m:
                mark, name = m.group(1), m.group(2)
                name = re.sub(r"\s*\d+m?s$", "", name)
                status = "failed" if mark in "×✗✕" else "passed"
                _add(name, status)
                continue
            m = _VITEST_FAIL.match(s)
            if m:
                _add(m.group(1), "failed")
                continue
        else:
            m = _PYTEST_VERBOSE.match(s)
            if m:
                _add(m.group(1), m.group(2))
                continue
            m = _PYTEST_SUMMARY.match(s)
            if m:
                _add(m.group(2), m.group(1))
                continue
        if "passed" in s or "failed" in s:
            count_lines.append(s)

    # Last matching summary line wins — earlier lines can be per-file or
    # per-phase tallies; the final ===/Tests line is the run total.
    if count_lines:
        counts: dict[str, int] = {}
        for m in count_re.finditer(count_lines[-1]):
            counts[m.group(2)] = int(m.group(1))
        totals["passed"] = counts.get("passed", 0)
        totals["failed"] = counts.get("failed", 0)
        totals["skipped"] = counts.get("skipped", 0) + counts.get("todo", 0)
        totals["errors"] = counts.get("error", 0) + counts.get("errors", 0)
        totals["total_tests"] = (
            totals["passed"] + totals["failed"] + totals["skipped"] + totals["errors"]
        )

    # Individual entries are a bonus — if the summary gave no counts, fall
    # back to tallying what we parsed so the run isn't recorded as 0 tests.
    if totals["total_tests"] == 0 and results:
        for r in results:
            key = {"passed": "passed", "failed": "failed", "skipped": "skipped"}.get(
                r["status"], "errors"
            )
            totals[key] += 1
        totals["total_tests"] = len(results)
    return results, totals


def _prepare_console() -> None:
    """Reconfigure stdout/stderr to UTF-8 with replace errors.

    The console's code page on this machine is cp1252, which cannot encode
    the U+2713 check mark that vitest prints for every passing test. Without
    this, streaming the unit gate dies with UnicodeEncodeError the moment
    the first test passes - the exact failure the streaming feature exists
    to prevent. errors="replace" degrades an unencodable character instead
    of aborting the run.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass  # not a real file object (e.g. captured by a test harness)


def main(argv=None) -> int:
    # Prepare console encoding before anything else.
    _prepare_console()

    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.retry < 0:
        parser.error("--retry must be >= 0")

    if args.list:
        # Fast: uses the TTL cache when it is warm, but never probes. This is
        # the command an agent runs to check spelling of gate names, so it
        # must cost nothing.
        pnpm = resolve_pnpm()
        cached, ts = read_cache()
        if cached and Path(cached).exists():
            py_label = (
                f"{_describe(cached)} (cached, TTL-warm)"
                if ts
                else f"{_describe(cached)} (cached, pre-TTL schema)"
            )
        elif cached:
            py_label = f"{cached} (cached, missing on disk)"
        else:
            py_label = "(not yet verified; probed when a python gate runs)"
        all_gates = gates()
        pnpm_resolved = resolve_pnpm()
        for g in all_gates:
            argv_shown = _materialize(g.argv, "(python)", pnpm_resolved)
            tag = f"  [lane:{g.lane}]" + ("  (opt-in)" if g.optional else "")
            print(f"{g.name:<12} {' '.join(argv_shown[1:])}{tag}")
        print()
        print(f"python (cache): {py_label}")
        print(f"pnpm:           {pnpm_resolved}")
        return 0

    if args.which_python:
        # Diagnostic: show every candidate and why it was or was not chosen.
        # Full verification is forced (allow_cached=False): a diagnostic that
        # prints a TTL-warm cached value without probing would be reporting
        # yesterday's answer.
        probed = {}
        chosen = resolve_python(quiet=True, collect=probed, allow_cached=False)
        print(f"chosen: {_describe(chosen)}")
        print(f"pnpm:   {resolve_pnpm()}")
        print(f"override ($NMA_PYTHON): {os.environ.get('NMA_PYTHON') or '(unset)'}")
        print()
        print("candidates, in preference order:")
        for cand in candidate_list():
            ok = probed.get(cand)
            mark = "SELECTED" if cand == chosen else ("ok" if ok else "rejected")
            print(f"  {mark:<8} {_describe(cand)}")
        return 0

    all_gates = gates(fix=args.fix, verbose=args.verbose)

    # --group expands to a predefined set of gates, applied before --only.
    _groups = {
        "py": ["docs", "ruff", "arch", "routes", "pytest", "tools-pytest"],
        "node": ["type", "lint", "unit", "build"],
        "fast": ["docs", "ruff", "arch", "routes", "type", "lint", "unit"],
        "full": [
            "docs",
            "ruff",
            "arch",
            "routes",
            "type",
            "lint",
            "unit",
            "pytest",
            "tools-pytest",
            "build",
        ],
    }
    if args.group:
        expanded = []
        for gname in args.group:
            if gname not in _groups:
                available = ", ".join(sorted(_groups))
                print(f"unknown group '{gname}'; available: {available}")
                return 1
            expanded.extend(_groups[gname])
        # Dedupe while preserving order
        seen = set()
        expanded = [g for g in expanded if not (g in seen or seen.add(g))]
        args.only = expanded

    selected = select_gates(all_gates, args.only, include_e2e=args.e2e)
    if not selected:
        available = ", ".join(g.name for g in all_gates)
        print(f"no gate matched {args.only}; available: {available}")
        return 1

    # Changed-file scoping: skip gates that cannot be affected by the named
    # files. Pass --changed through to check-all.py (docs gate) so it scopes
    # its own internal checks too.
    changed_arg = args.changed
    if changed_arg is None:
        changed = None  # --changed not given: run every gate
    elif len(changed_arg) == 0:
        changed = changed_from_git()  # bare --changed: auto-detect from git
    else:
        changed = set(changed_arg)

    # --changed-from-file: read changed names from a temp file (used by the
    # pre-push hook when the batch is too long for the OS command line).
    if args.changed_from_file:
        try:
            from_file = {
                line.strip()
                for line in Path(args.changed_from_file).read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
        except OSError as e:
            print(
                f"could not read --changed-from-file {args.changed_from_file}: {e}",
                file=sys.stderr,
            )
            return 1
        changed = from_file if changed is None else changed | from_file

    run_selected = []
    skipped = []
    cached = []
    changed_temp_files: list[str] = []
    # Gate definition hashes computed once per gate, before argv mutation
    # for --changed scoping. Stored so the same hash is used at both
    # cache-check and cache-save time (the argv is mutated in place for
    # eslint/ruff/vitest scoping, so recomputing later would mismatch).
    def_hashes: dict[str, str] = {}
    for g in selected:
        relevant_files: set[str] | None = None
        if changed is not None:
            is_relevant, reason = gate_relevant(g, changed)
            if not is_relevant:
                skipped.append({"gate": g, "reason": reason})
                continue
            relevant_files = gate_relevant_files(g, changed)

        # Cache hit: a previous PASS with the same full relevant-file set
        # means this gate's output is already known. Hashing every tracked
        # file the gate cares about (not just the changed subset) ensures a
        # relevant file modified outside a gated run busts the cache on the
        # next push.
        if relevant_files is not None:
            all_relevant = gate_all_relevant_files(g)
            def_hashes[g.name] = cache.gate_def_hash(g)
            cached_status = cache.get_cached_result(
                g.name, sorted(all_relevant), def_hashes[g.name]
            )
            if cached_status == "PASS":
                cached.append(
                    {
                        "gate": g,
                        "reason": (
                            f"cached PASS "
                            f"({len(relevant_files)} changed relevant "
                            f"file(s); {len(all_relevant)} "
                            f"tracked relevant total)"
                        ),
                    }
                )
                continue

        run_selected.append(g)

        # Scope file-linting and test gates to the changed subset when
        # --changed is active, so eslint/ruff/vitest don't re-check the
        # whole tree for a one-file change.
        if changed is not None and relevant_files:
            if g.name == "ruff":
                new_argv = []
                for a in g.argv:
                    if a == ".":
                        new_argv.extend(sorted(relevant_files))
                    else:
                        new_argv.append(a)
                g.argv = new_argv
            elif g.name == "lint":
                new_argv = []
                for a in g.argv:
                    if a == "src":
                        # Gate cwd is packages/frontend/, so make repo-root-
                        # relative paths relative to it (e.g.
                        # packages/frontend/src/App.tsx -> src/App.tsx).
                        rel_files = [os.path.relpath(f, str(g.cwd)) for f in relevant_files]
                        new_argv.extend(sorted(rel_files))
                    else:
                        new_argv.append(a)
                g.argv = new_argv
            elif g.name == "unit":
                # Run only affected vitest test files. Non-test source
                # changes without changed test files fall through to
                # running all tests (kept safe by the cache above on
                # repeat pushes).
                test_files = sorted(
                    os.path.relpath(f, str(g.cwd))
                    for f in relevant_files
                    if f.lower().endswith((".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx"))
                )
                if test_files:
                    g.argv = g.argv + test_files

            elif g.name == "tools-pytest":
                # Run only affected tools unit test files. Non-test source
                # changes without changed test files fall through to running
                # the full suite (kept safe by the cache above on repeat
                # pushes). Replace the "tests/unit" directory argument with
                # the specific files so pytest doesn't collect them twice.
                test_files = sorted(
                    os.path.relpath(f, str(g.cwd))
                    for f in relevant_files
                    if f.startswith("tests/unit/") and f.endswith(".py")
                )
                if test_files:
                    g.argv = [a for a in g.argv if a != "tests/unit"] + test_files

            elif g.name == "pytest":
                # Scope backend pytest to changed test files. Non-test source
                # changes without changed test files fall through to running
                # the full suite (kept safe by the cache above on repeat
                # pushes).
                test_files = sorted(
                    os.path.relpath(f, str(g.cwd))
                    for f in relevant_files
                    if f.endswith(".py") and "test" in f.lower()
                )
                if test_files:
                    g.argv = g.argv + test_files

            if g.name in ("docs", "glsl"):
                # check-all.py / check-glsl-compile.py scope via --changed.
                # Write changed paths to a temp file and pass it via
                # --changed-from-file instead of as individual args: Windows'
                # CreateProcessW command-line limit (32,767 chars) is easily
                # exceeded by a large unpushed batch (e.g. a vendored package
                # removal lists hundreds of deleted files).
                fd, tmp_path = tempfile.mkstemp(prefix="nma-changed-", suffix=".txt", text=True)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    for fpath in sorted(relevant_files):
                        f.write(fpath + "\n")
                g.argv = g.argv + ["--changed-from-file", tmp_path]
                changed_temp_files.append(tmp_path)

    # In JSON mode stdout must stay pure JSON, so the streamed lines AND the
    # per-gate status lines go to stderr instead.
    json_mode = bool(args.json or args.save_json)
    stream_to = sys.stderr if json_mode else None

    shared = {
        "stop": threading.Event(),
        "print_lock": threading.Lock(),
        "results": {},
        "failed_output": {},
        "gate_output": {},
        "capture_gates": TEST_ANALYTICS_GATES,
        "stream": not args.no_stream,
        "out_file": stream_to,
        "fail_fast": bool(args.fail_fast),
        "retry": args.retry,
        "verbose": args.verbose,
        "changed": sorted(changed) if changed else None,
        "environment": {
            "python_version": None,  # filled after resolution
            "pnpm_version": None,
        },
    }

    if not run_selected:
        # All selected gates are either skipped (not relevant) or cached
        # (unchanged inputs). Report cached gates so the operator sees them
        # instead of a misleading "no gate matched" message.
        if cached:
            print(
                "All selected gates cached (unchanged inputs): "
                + ", ".join(c["gate"].name for c in cached)
            )
            for c in cached:
                shared["results"][c["gate"].name] = {
                    "name": c["gate"].name,
                    "status": "CACHED",
                    "elapsed": 0.0,
                    "attempts": 0,
                    "lane": c["gate"].lane,
                }
        elif skipped:
            available = ", ".join(g.name for g in all_gates)
            print(f"no gate matched {args.only}; available: {available}")
            print(
                "  (all selected gates skipped by --changed: "
                + ", ".join(s["gate"].name for s in skipped)
                + ")"
            )
        else:
            print("no gate matched " + str(args.only) + "; no gates selected")
        for tmp_path in changed_temp_files:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        return 0

    py_gates = [g for g in run_selected if g.lane == "py"]
    node_gates = [g for g in run_selected if g.lane == "node"]
    lane_count = (1 if py_gates else 0) + (1 if node_gates else 0)

    # Build a structured summary for AI agents
    summary = {
        "total_gates": len(selected),
        "ran_gates": len(run_selected),
        "skipped_gates": len(skipped),
        "cached_gates": len(cached),
        "lanes": lane_count,
        "changed_files": sorted(changed) if changed else None,
        "environment": {
            "python_version": None,  # filled after resolution
            "pnpm_version": None,
        },
    }

    print(
        f"Running {len(run_selected):d} gate(s) on {lane_count} lane(s): "
        + ", ".join(g.name for g in run_selected)
    )
    if skipped:
        print("  skipped by --changed: " + ", ".join(s["gate"].name for s in skipped))
        summary["skipped_details"] = [
            {"gate": s["gate"].name, "reason": s["reason"]} for s in skipped
        ]
    if cached:
        print("  cached (unchanged inputs): " + ", ".join(c["gate"].name for c in cached))
        summary["cached_details"] = [
            {"gate": c["gate"].name, "reason": c["reason"]} for c in cached
        ]
    print("=" * 68)
    sys.stdout.flush()

    # Lane-scoped tool resolution, applied ONLY when a lane that needs the
    # tool is about to run — so `--only unit` costs no interpreter probing
    # and `--only ruff` costs no pnpm lookup.
    setup_start = _time.time()
    python = pnpm = None
    if py_gates:
        t0 = _time.time()
        python = resolve_python()
        # Setup time is reported, not hidden: the probe cost used to precede
        # gate 1 and sat outside every timing number, which is exactly why a
        # run felt slower than its summary claimed.
        from .interpreter import _describe as _describe_py

        print(f"[setup] interpreter: {_describe_py(python)} ({_time.time() - t0:.1f} s)")
        # Extract Python version for summary
        try:
            import subprocess

            result = subprocess.run(
                [python, "-c", "import sys;print('.'.join(map(str,sys.version_info[:3])))"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=5,
            )
            if result.returncode == 0:
                summary["environment"]["python_version"] = result.stdout.strip()
        except Exception:
            pass
    else:
        print("[setup] no python gate selected - interpreter verification skipped")
    if node_gates:
        pnpm = resolve_pnpm()
        # Get pnpm version for summary
        try:
            import subprocess

            result = subprocess.run(
                [pnpm, "--version"], capture_output=True, text=True, encoding="utf-8", timeout=5
            )
            if result.returncode == 0:
                summary["environment"]["pnpm_version"] = result.stdout.strip()
        except Exception:
            pass
    setup_seconds = _time.time() - setup_start
    sys.stdout.flush()

    threads = []
    if args.serial:
        # Serial mode: both lanes in this thread, one after the other, so
        # output order is fully deterministic and identical to the old
        # single-lane runner.
        for lane_name, lane_gates_ in (("py", py_gates), ("node", node_gates)):
            if lane_gates_:
                run_lane(lane_name, lane_gates_, python, pnpm, shared)
    else:
        if py_gates:
            threads.append(
                threading.Thread(target=run_lane, args=("py", py_gates, python, pnpm, shared))
            )
        if node_gates:
            threads.append(
                threading.Thread(target=run_lane, args=("node", node_gates, python, pnpm, shared))
            )
        for t in threads:
            t.start()
        for t in threads:
            t.join()

    # Register cached gates in results so they appear as [CACHED] in output.
    if changed is not None:
        for c in cached:
            shared["results"][c["gate"].name] = {
                "name": c["gate"].name,
                "status": "CACHED",
                "elapsed": 0.0,
                "attempts": 0,
                "lane": c["gate"].lane,
            }

    results = [
        shared["results"].get(
            g.name,
            {
                "name": g.name,
                "status": "SKIP",
                "elapsed": 0.0,
                "attempts": 0,
                "lane": g.lane,
            },
        )
        for g in selected
    ]
    failed = [r["name"] for r in results if r["status"] not in ("PASS", "SKIP", "CACHED")]

    # Save test results to database for historical analytics
    analytics_outcome = {"saved": 0, "skipped": 0, "error": None}
    if TEST_ANALYTICS_AVAILABLE:
        analytics_outcome = _save_gate_results_to_db(results, shared)

    # Persist PASS results to the content-hash cache so repeated pushes with
    # unchanged relevant files skip re-execution. Only gates that actually
    # ran (not cached, not skipped) are eligible. The cache key is the gate's
    # full relevant file set in the tree, so out-of-band modifications bust it.
    if changed is not None:
        for g in run_selected:
            result = shared["results"].get(g.name)
            if result and result["status"] == "PASS":
                all_relevant = gate_all_relevant_files(g)
                cache.save_result(
                    g.name, sorted(all_relevant), "PASS", result["elapsed"], def_hashes.get(g.name)
                )

    # Build final summary for AI agents
    final_summary = {
        "gates_run": [r["name"] for r in results if r["status"] in ("PASS", "CACHED")],
        "gates_failed": failed,
        "gates_skipped": [s["gate"].name for s in skipped],
        "gates_cached": [c["gate"].name for c in cached],
        "total_time_seconds": round(sum(r["elapsed"] for r in results), 1),
        "setup_time_seconds": round(setup_seconds, 1),
        "environment": summary["environment"],
        "changed_files_count": len(changed) if changed else 0,
        "test_analytics": analytics_outcome,
    }

    if args.json or args.save_json:
        # Enhanced JSON report for AI agents
        report = {
            "results": results,
            "failed": failed,
            "setup_seconds": round(setup_seconds, 1),
            "total_seconds": round(sum(r["elapsed"] for r in results), 1),
            "all_passed": len(failed) == 0,
            "summary": summary,
            "final_summary": final_summary,
            "recommendations": [],
        }
        if shared["failed_output"]:
            report["failed_output"] = shared["failed_output"]

        # Add recommendations for common failure patterns
        if failed:
            recommendations = []
            for name in failed:
                gate = next((g for g in selected if g.name == name), None)
                if gate:
                    # Provide gate-specific recommendations
                    if name == "docs":
                        recommendations.append(
                            f"{name}: Run 'python tools/check-all.py -v' for detailed docs check output"
                        )
                    elif name == "ruff":
                        recommendations.append(
                            f"{name}: Run 'python -m ruff check . --fix' to auto-fix lint issues"
                        )
                    elif name == "ruff_format":
                        recommendations.append(
                            f"{name}: Run 'python -m ruff format .' to auto-format Python code"
                        )
                    elif name == "type":
                        recommendations.append(
                            f"{name}: Run 'cd packages/frontend && pnpm type-check' for detailed TypeScript errors"
                        )
                    elif name == "lint":
                        recommendations.append(
                            f"{name}: Run 'pnpm --filter=native-media-ai-studio-frontend lint' for detailed ESLint errors"
                        )
                    elif name == "unit":
                        recommendations.append(
                            f"{name}: Run 'pnpm --filter=native-media-ai-studio-frontend test' for detailed test failures"
                        )
                    elif name == "pytest":
                        recommendations.append(
                            f"{name}: Run 'cd packages/backend && python -m pytest -v' for detailed test output"
                        )
                    elif name == "build":
                        recommendations.append(
                            f"{name}: Run 'pnpm --filter=native-media-ai-studio-frontend build' for detailed build errors"
                        )
                    else:
                        recommendations.append(
                            f"{name}: Check the gate output above for specific error messages"
                        )
            report["recommendations"] = recommendations

        if args.save_json:
            try:
                Path(args.save_json).write_text(json.dumps(report, indent=2), encoding="utf-8")
            except OSError as e:
                print(f"could not write {args.save_json}: {e}", file=sys.stderr)
        if args.json:
            print(json.dumps(report, indent=2))
    else:
        print("=" * 68)
        summary_line = "  ".join(f"{r['name']} {r['status']}" for r in results)
        print(summary_line)
        total = sum(r["elapsed"] for r in results)
        print(f"{total:.1f} s gates + {setup_seconds:.1f} s setup")
        if failed:
            print("FAILED: {}".format(", ".join(failed)))
            print("\n--- Recommendations ---")
            for name in failed:
                gate = next((g for g in selected if g.name == name), None)
                if gate:
                    if name == "docs":
                        print(
                            f"  {name}: Run 'python tools/check-all.py -v' for detailed docs check output"
                        )
                    elif name == "ruff":
                        print(
                            f"  {name}: Run 'python -m ruff check . --fix' to auto-fix lint issues"
                        )
                    elif name == "ruff_format":
                        print(f"  {name}: Run 'python -m ruff format .' to auto-format Python code")
                    elif name == "type":
                        print(
                            f"  {name}: Run 'cd packages/frontend && pnpm type-check' for detailed TypeScript errors"
                        )
                    elif name == "lint":
                        print(
                            f"  {name}: Run 'pnpm --filter=native-media-ai-studio-frontend lint' for detailed ESLint errors"
                        )
                    elif name == "unit":
                        print(
                            f"  {name}: Run 'pnpm --filter=native-media-ai-studio-frontend test' for detailed test failures"
                        )
                    elif name == "pytest":
                        print(
                            f"  {name}: Run 'cd packages/backend && python -m pytest -v' for detailed test output"
                        )
                    elif name == "build":
                        print(
                            f"  {name}: Run 'pnpm --filter=native-media-ai-studio-frontend build' for detailed build errors"
                        )
                    else:
                        print(f"  {name}: Check the gate output above for specific error messages")
        else:
            print("all gates passed")
            if cached:
                print("  (cached: " + ", ".join(c["gate"].name for c in cached) + ")")

        # Add final summary for AI agents
        print("\n--- Summary for AI Agents ---")
        print(f"Gates passed: {len(final_summary['gates_run'])}")
        if final_summary["gates_cached"]:
            print(
                f"Gates cached (skipped re-run): "
                f"{len(final_summary['gates_cached'])} — "
                f"{', '.join(final_summary['gates_cached'])}"
            )
        print(f"Gates failed: {len(final_summary['gates_failed'])}")
        if final_summary["gates_failed"]:
            print(f"Failed gates: {', '.join(final_summary['gates_failed'])}")
        print(f"Gates skipped: {len(final_summary['gates_skipped'])}")
        if final_summary["gates_skipped"]:
            print(f"Skipped gates: {', '.join(final_summary['gates_skipped'])}")
        print(f"Total time: {final_summary['total_time_seconds']}s")
        print(f"Setup time: {final_summary['setup_time_seconds']}s")
        if final_summary["environment"].get("python_version"):
            print(f"Python: {final_summary['environment']['python_version']}")
        if final_summary["environment"].get("pnpm_version"):
            print(f"pnpm: {final_summary['environment']['pnpm_version']}")
        if final_summary["changed_files_count"] > 0:
            print(f"Changed files: {final_summary['changed_files_count']}")

    # Clean up temp files used for --changed-from-file.
    for tmp_path in changed_temp_files:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
