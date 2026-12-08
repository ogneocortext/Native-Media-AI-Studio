"""Tests for tools/check-claims.py claim extraction.

The 2026-12-08 trial (T-AGT-08) found the extractor blind on real
fleet commits: recall on commit-message claims was 0 of 8 because the
verb anchor sat at the start of the raw subject while the fleet writes
conventional commits, and the negative-hint filter matched substrings
("notes" contains "no") and suppressed real claims. These tests pin
the fixed behavior on the trial's own subjects.

Run:  python -m pytest tools/tests/unit/test_check_claims.py -v
"""

import importlib.util
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
_spec = importlib.util.spec_from_file_location(
    "check_claims", TOOLS / "check-claims.py"
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)


def claims(subject):
    return mod.parse_commit_claims({"subject": subject, "body": ""})


def test_conventional_subject_with_verb_description():
    found = claims("fix(transcription): resolve subdirectory tracks "
                   "and emit word timestamps")
    assert len(found) == 1
    assert found[0]["verb"] == "resolve"


def test_feat_noun_phrase_description_claims_via_type():
    found = claims("feat(visualizer): one-click AI preset style templates")
    assert len(found) == 1
    assert found[0]["verb"] == "add"


def test_fix_noun_phrase_description_claims_via_type():
    found = claims("fix(visualizer): upsert AI presets on track_hash, "
                   "show track name")
    assert len(found) == 1
    assert found[0]["verb"] == "fix"


def test_non_work_type_still_claims_via_description_verb():
    found = claims("chore: resolve merge conflicts - AudioTransport "
                   "and MediaLibraryView")
    assert len(found) == 1
    assert found[0]["verb"] == "resolve"


def test_non_work_type_with_noun_phrase_is_not_a_claim():
    assert claims("docs: session notes for the trial") == []


def test_plain_verb_subject_without_prefix():
    found = claims("Add the export button to the toolbar")
    assert len(found) == 1
    assert found[0]["verb"] == "add"


def test_notes_does_not_trigger_the_no_hint():
    # Regression for the substring bug: "notes" contains "no" but is
    # not a negation, so this claim must survive the negative filter.
    found = claims("fix(ui): update notes panel and rename fields")
    assert len(found) == 1
    assert found[0]["verb"] == "update"


def test_real_negation_still_suppresses():
    assert claims("fix(ui): does not update the notes panel") == []


def test_scopeless_prefix_with_verb_description():
    found = claims("feat: add export button")
    assert len(found) == 1
    assert found[0]["verb"] == "add"
