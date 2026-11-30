"""Tests for the nvidia-smi power-output parser (T-PLT-95).

NVML power reads fail on this host's WDDM consumer driver, so the GPU
snapshot falls back to parsing `nvidia-smi --query-gpu=power.draw,
power.limit --format=csv,noheader,nounits`. The parser is a pure
function in app.core.gpu; these tests pin its reading of the output
shapes nvidia-smi actually produces, including the "[N/A]" marker it
prints for a field the driver cannot report.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")))


def _parse():
    """Import lazily, inside the test (house pattern: importing backend
    modules at collection time can hold the studio DB open on Windows)."""
    from app.core.gpu import parse_smi_power

    return parse_smi_power


def test_parses_draw_and_limit():
    assert _parse()("72.4, 180.0\n") == (72.4, 180.0)


def test_na_fields_degrade_independently():
    parse = _parse()
    assert parse("[N/A], [N/A]") == (None, None)
    assert parse("[N/A], 180.0") == (None, 180.0)
    assert parse("65.0, [N/A]") == (65.0, None)


def test_missing_and_garbled_output():
    parse = _parse()
    assert parse("") == (None, None)
    assert parse("   \n") == (None, None)
    assert parse("garbage, x") == (None, None)
    assert parse("65.0") == (65.0, None)


def test_tolerates_units_suffix_and_extra_rows():
    parse = _parse()
    assert parse("72.4 W, 180.0 W") == (72.4, 180.0)
    assert parse("72.4, 180.0\n71.9, 180.0\n") == (72.4, 180.0)
