"""Tests for the MiniMax generator spec after the web-format correction (T-MUS-17).

The T-MUS-13 spec described the retired hosted-API surface: a
Structured Caption with official sub-fields. The owner's web-app
ruling (2026-12-29) and his Perplexity archive say the web surface
works differently: his own labelled style format at full density,
lyrics carrying only sung words, sheets filled toward the box. His
139-track library backs it: the only 4 caption tracks are the 4 he
judged terrible; none of his 21 liked tracks uses the caption.
"""

from __future__ import annotations

from app.services.music_prompt_generator import (
    PLATFORM_SPECS,
    build_system_prompt,
    validate_output,
)

SPEC = PLATFORM_SPECS["minimax_30"]


def test_minimax_spec_has_no_caption_schema():
    assert "caption_sections" not in SPEC
    assert "caption_subfields" not in SPEC
    assert SPEC["style_labels"] == [
        "Genre",
        "Mood",
        "Tempo",
        "Key",
        "Instruments",
        "Vocals",
        "Production",
    ]


def test_minimax_rules_ban_the_caption_and_carry_the_archive_rules():
    rules = " ".join(SPEC["rules"])
    assert "NEVER the API-era Structured Caption" in rules
    assert "ONLY words that get sung" in rules
    assert "1,750-2,000 characters" in rules


def test_minimax_system_prompt_uses_the_web_format():
    prompt = build_system_prompt("minimax_30", {"genre": "Memphis phonk"})
    assert "Structured Caption with the official" not in prompt
    assert "NEVER the API-era Structured Caption" in prompt
    assert "1,750-2,000 chars total" in prompt


def _data(style: str, lyrics: str) -> dict:
    return {"title": "T", "style": style, "lyrics": lyrics, "exclude": ""}


def test_validator_warns_on_thin_style_and_short_sheet():
    warnings = validate_output("minimax_30", _data("x" * 800, "y" * 1000))
    joined = " ".join(warnings)
    assert "thin" in joined
    assert "short sheets render short" in joined


def test_validator_quiet_on_full_density_pair():
    warnings = validate_output("minimax_30", _data("x" * 1850, "y" * 2900))
    joined = " ".join(warnings)
    assert "thin" not in joined
    assert "short sheets" not in joined
