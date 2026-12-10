"""
Tests for the deterministic craft-translation mode (T-MUS-11).

POST /api/music-prompts/craft assembles a Suno v6 package from the
encoded house genre craft (app.services.craft_translation) -- no LLM.
These tests pin the contract the frontend is built against, the
vocabulary discipline (every emitted style tag comes from
docs/knowledge-library/suno-v6-style-tags.json), the genre article's
signatures (synthwave/outrun: tempo band, gated drums, sidechain pump,
sax solo slot), and that every scaffold passes the lyric-safety scan.
"""

from __future__ import annotations

import re

import pytest

from app.services.craft_translation import (
    FAMILIES,
    VOCABULARY,
    assemble_craft_prompt,
)
from app.services.lyric_safety import scan_lyrics

_BPM_TERM = re.compile(r"^\d+ BPM$")


def _style_terms(style: str) -> list[str]:
    return [p.strip() for p in style.split(",") if p.strip()]


# ---------------------------------------------------------------------------
# Assembler: coverage + contract shape
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_every_family_assembles(family: str):
    result = assemble_craft_prompt(family)
    assert result["platform"] == "suno_v6"
    assert result["title"]
    assert result["style"]
    assert result["exclude"]
    assert result["lyrics"]
    assert len(result["title"]) <= 100
    assert len(result["style"]) <= 1000


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_every_substyle_assembles(family: str):
    for substyle in FAMILIES[family].substyles:
        result = assemble_craft_prompt(family, substyle=substyle)
        assert result["style"]
        assert result["lyrics"]


def test_unknown_family_and_substyle_raise():
    with pytest.raises(ValueError, match="Unknown family"):
        assemble_craft_prompt("zydeco")
    with pytest.raises(ValueError, match="Unknown substyle"):
        assemble_craft_prompt("synthwave", substyle="vaporwave")
    with pytest.raises(ValueError, match="Unknown vocal"):
        assemble_craft_prompt("blues", vocal="barbershop")


# ---------------------------------------------------------------------------
# Vocabulary discipline + platform rules
# ---------------------------------------------------------------------------


def test_vocabulary_loaded():
    # The KB file must be reachable from the test run; an empty set would
    # silently disable the membership tests below.
    assert len(VOCABULARY) > 100


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_every_emitted_style_tag_is_in_vocabulary(family: str):
    fam = FAMILIES[family]
    for substyle in [None, *fam.substyles]:
        for vocal in [None, "female", "male", "duet", "none"]:
            style = assemble_craft_prompt(family, substyle=substyle, vocal=vocal)["style"]
            for term in _style_terms(style):
                assert _BPM_TERM.match(term) or term in VOCABULARY, (
                    family,
                    substyle,
                    vocal,
                    term,
                )


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_style_descriptor_count_within_platform_rules(family: str):
    # suno_v6 spec: 4-7 descriptors ideal, ~10 max (the BPM term counts).
    for substyle in [None, *FAMILIES[family].substyles]:
        style = assemble_craft_prompt(family, substyle=substyle)["style"]
        assert 4 <= len(_style_terms(style)) <= 10


def test_no_negatives_inline_in_style():
    # Platform rule: every negative belongs in Exclude Styles.
    for family in FAMILIES:
        result = assemble_craft_prompt(family)
        assert not any(t.lower().startswith("no ") for t in _style_terms(result["style"]))
        assert result["exclude"].startswith("no ")


# ---------------------------------------------------------------------------
# Genre-article fidelity
# ---------------------------------------------------------------------------


def test_synthwave_outrun_reflects_genre_article():
    fam = FAMILIES["synthwave"]
    outrun = fam.substyles["outrun"]
    result = assemble_craft_prompt("synthwave", substyle="outrun", vocal="female")
    # Default tempo inside the article's outrun band (100-118).
    assert outrun.tempo_band[0] <= result["tempo_bpm"] <= outrun.tempo_band[1]
    # Signatures: gated drums, sidechain pump, the driving grid.
    assert "gated drums" in result["style"]
    assert "sidechain-style pumping" in result["style"]
    assert "driving" in result["style"]
    # The solo slot is structural in the article (sax as co-lead).
    assert "[Sax Solo]" in result["lyrics"]
    # Failure modes land in Exclude Styles, not the style text.
    assert "no swing" in result["exclude"]


def test_default_tempos_sit_inside_their_bands():
    for key, fam in FAMILIES.items():
        for sub_key, sub in fam.substyles.items():
            result = assemble_craft_prompt(key, substyle=sub_key)
            assert sub.tempo_band[0] <= result["tempo_bpm"] <= sub.tempo_band[1], (
                key,
                sub_key,
            )


def test_explicit_tempo_is_respected():
    # The proven "Outrun the Dawn" sits at 99 BPM, under the outrun
    # band's floor; the writer's number wins over the band.
    result = assemble_craft_prompt("synthwave", substyle="outrun", tempo_bpm=99)
    assert result["tempo_bpm"] == 99
    assert result["style"].endswith("99 BPM")


def test_theme_becomes_title():
    result = assemble_craft_prompt(
        "synthwave",
        substyle="outrun",
        tempo_bpm=99,
        vocal="female",
        theme="driving through the desert at dawn",
    )
    assert result["title"] == "Driving Through The Desert At Dawn"


# ---------------------------------------------------------------------------
# Scaffold safety
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_every_scaffold_passes_lyric_safety(family: str):
    fam = FAMILIES[family]
    for substyle in [None, *fam.substyles]:
        for vocal in [None, "female", "male", "duet", "none"]:
            result = assemble_craft_prompt(family, substyle=substyle, vocal=vocal)
            findings = scan_lyrics(result["lyrics"], "suno_v6", bpm=result["tempo_bpm"])
            assert findings == [], (family, substyle, vocal, findings)


def test_instrumental_scaffold_is_structure_only():
    result = assemble_craft_prompt("synthwave", vocal="none")
    for line in result["lyrics"].splitlines():
        if line.strip():
            assert line.startswith("["), line


@pytest.mark.parametrize("family", sorted(FAMILIES))
def test_instrumental_vocal_matches_none(family: str):
    """The frontend's "instrumental" key takes the same no-vocal path as
    "none": identical style and scaffold, no vocal delivery tags in the
    style, and the structure-only (instrumental) scaffold."""
    fam = FAMILIES[family]
    inst = assemble_craft_prompt(family, vocal="instrumental")
    none = assemble_craft_prompt(family, vocal="none")
    assert inst["style"] == none["style"]
    assert inst["lyrics"] == none["lyrics"]
    vocal_tags = {
        tag for key, tags in fam.vocals.items() if key != "none" for tag in tags
    }
    assert not vocal_tags.intersection(_style_terms(inst["style"]))
    for line in inst["lyrics"].splitlines():
        if line.strip():
            assert line.startswith("["), line


# ---------------------------------------------------------------------------
# Endpoint contract
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_craft_endpoint_contract_shape(client):
    resp = await client.post(
        "/api/music-prompts/craft",
        json={
            "family": "synthwave",
            "substyle": "outrun",
            "tempo_bpm": 99,
            "vocal": "female",
            "theme": "driving through the desert at dawn",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"platform", "title", "style", "exclude", "lyrics", "safety"}
    assert body["platform"] == "suno_v6"
    assert body["title"] == "Driving Through The Desert At Dawn"
    assert body["style"].endswith("99 BPM")
    assert body["safety"] == {"ok": True, "findings": []}


@pytest.mark.asyncio
async def test_craft_endpoint_minimal_brief(client):
    resp = await client.post("/api/music-prompts/craft", json={"family": "blues"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"]
    assert body["safety"]["ok"] is True


@pytest.mark.asyncio
async def test_craft_endpoint_instrumental_vocal(client):
    """The frontend sends vocal="instrumental" for its Instrumental
    option; the endpoint must accept it and return the no-vocal
    scaffold rather than a 400."""
    resp = await client.post(
        "/api/music-prompts/craft",
        json={"family": "synthwave", "vocal": "instrumental"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["safety"]["ok"] is True
    for line in body["lyrics"].splitlines():
        if line.strip():
            assert line.startswith("["), line


@pytest.mark.asyncio
async def test_craft_endpoint_unknown_family_is_400(client):
    resp = await client.post("/api/music-prompts/craft", json={"family": "zydeco"})
    assert resp.status_code == 400
