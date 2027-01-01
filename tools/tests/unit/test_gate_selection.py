"""Unit tests for gates.selection changed-file filtering.

Regression coverage for the deletion bug: ``changed_from_git`` lists
deleted files, and scoping ruff/eslint/vitest argv to a deleted path
failed the pre-push lane with an io-error (T-PLT-122's
comfyui_workflows.py deletion). ``gate_relevant_files`` must drop
paths that no longer exist; relevance (``gate_relevant``) must still
see deletions so a deletion-only change runs gates unscoped instead
of skipping them.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.gates.gates import ROOT, Gate
from tools.gates.selection import gate_relevant, gate_relevant_files

# A real tracked file that exists in the tree.
EXISTING_PY = "tools/gates/selection.py"
# Deleted by T-PLT-122; must not exist on disk for these tests to mean
# anything - if a future change resurrects it, the assertions below
# fail loudly rather than silently passing.
DELETED_PY = "packages/backend/app/adapters/comfyui_workflows.py"


@pytest.fixture(autouse=True)
def _deleted_fixture_really_absent():
    assert not (ROOT / DELETED_PY).exists(), DELETED_PY
    assert (ROOT / EXISTING_PY).is_file(), EXISTING_PY


def _ruff_gate() -> Gate:
    return Gate("ruff", [], ROOT)


def test_relevant_files_excludes_deleted_paths():
    changed = {EXISTING_PY, DELETED_PY}
    assert gate_relevant_files(_ruff_gate(), changed) == {EXISTING_PY}


def test_relevant_files_deletion_only_change_is_empty():
    # Empty result makes cli.py fall through to the unscoped command
    # (ruff on ".") rather than passing the deleted path as argv.
    assert gate_relevant_files(_ruff_gate(), {DELETED_PY}) == set()


def test_deletion_still_makes_gate_relevant():
    # Relevance sees the full changed set: a deletion-only batch must
    # run the gate (imports of the deleted module may now be broken),
    # not skip it as "nothing relevant changed".
    relevant, _reason = gate_relevant(_ruff_gate(), {DELETED_PY})
    assert relevant is True
