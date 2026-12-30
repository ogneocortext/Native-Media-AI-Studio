"""Tests for the genre-profile lyric checks (T-MUS-15).

Fixtures are lines from the owner's own Let It Burn sheets, because the
checks exist to catch what he caught by ear: lyric set 2's bridge lines
run long against the phonk cell band, the set 3 draft grid is uniform
enough to read as machine-made, and its draft line "Cut it, two more
die" puts a human word on a machine (his correction: racks trip).
"""

from __future__ import annotations

import pytest

from app.services.lyric_checks import (
    check_lyrics,
    count_syllables_word,
    get_profile,
    load_profiles,
    parse_sections,
)

PHONK = "memphis_phonk"

SET_2_EXCERPT = """[Verse]
Night shift. Hall hums cold.
Rack nine red on the board.
Ninety-one. Ninety-four. Climbing.
Screen says throttle. Screen says shed.
One rack cooks so the rest stay cool.
Hand on the switch since the first alarm.
Hall full of machines. All calm.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Bridge]
Hand on the breaker. Red on red.
Every screen in the room says shed the dead.
I take my hand off the switch instead.
"""

SET_3_DRAFT = """[Verse]
Night shift. Hall cold.
Rack nine. Red light.
Ninety-one. Ninety-four.
Climbing. Climbing.
Screen says cut it.
Hand won't move.
One rack cooks.
Rest stay cool.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Verse]
Ninety-eight. One-oh-one.
Red line. Red line.
Rack nine's mine.
Built it. Named it.
Cut it, two more die.
Cut it, two more die.
Machine ran the numbers.
Numbers don't lie.
Hate that it's right.
Hand on the switch.
Heat says choose.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight
"""


SET_3_REVISED = """[Verse]
Night shift. Hall cold.
Rack nine. Red light.
Ninety-one. Ninety-four.
Climbing. Climbing.
Screen says cut it.
Hand won't move.
One rack cooks.
Rest stay cool.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Verse]
Ninety-eight. One-oh-one.
Red line. Red line.
Rack nine's mine.
Built it. Named it.
Cut it, load jumps wide.
Two racks trip.
Two racks trip.
Machine ran the numbers.
Numbers don't lie.
Hate that it's right.
Hand on the switch.
Heat says choose.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Bridge]
Hand on the breaker.
Red on red.
Screens say shed the load.
Screens say shed the load.
Hand comes off.
Hand comes off.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Outro]
Rack nine dark.
Hall holds.
Count stopped.
"""

# Lines lifted from the owner's Perplexity-era sheets (archive read
# 2026-12-29): the 2026-04-26 sheet whose parenthetical cues a MiniMax
# take sang out loud, and the 2026-07-26 sheet whose hook sang its own
# production vocabulary.
DIRECTION_LINES = """[Intro]
(hazy synth swell... sub bass pulses in)
(silence... then the 2-step kicks)

[Verse]
(MC - male, dry spoken-sung flow, half-time rhythm)
Two AM and the terminal's open wide
Stack trace bleeding red, nowhere left to hide
"""

LEAK_LINES = """[Verse]
hood rattling, 808s growl beneath the seat
cowbell cutting through the silence like a set of teeth
praying that the brakes fail so I don't have to leave

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
"""

FULL_SHEET = """[Verse]
Night shift. Hall hums cold.
Rack nine red on the board.
Ninety-one. Ninety-four. Climbing.
Screen says throttle. Screen says shed.
One rack cooks so the rest stay cool.
Hand on the switch since the first alarm.
Hall full of machines. All calm.
I built that frame with my own two hands.
Cabled it clean. Wrote my name on the rail.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Verse]
Ninety-eight. Hundred and one. Red line.
The count climbs whether I watch or not.
Cut it now and the load jumps wide.
Two more racks take the heat and trip.
The machine did the math before I came.
Cold little god. Clean little claim.
Hate that it's right. Hate that it's true.
Hand on the switch. The heat says choose.
Every screen in the room agrees with it.
I am the only thing here that doesn't.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Verse]
Third hour. The floor is cold through my shoes.
The coffee went cold before the first alarm.
Somewhere above me the city sleeps fine.
Down here the numbers decide who survives.
I keep one hand where the breaker waits.
The other holds the rail I bolted down.
Nine years of nights in this humming room.
And the room is asking me to end one.

[Bridge]
Hand on the breaker. Red on red.
Every screen in the room says shed the load.
I take my hand off the switch instead.
The hall holds its breath with me.
One rack glows. The rest stay dark and cool.
What I built burns so what I built survives.

[Chorus]
Let it burn (let it burn)
Screen says cut it, hand says wait
Let it burn (let it burn)
One goes dark so the rest hold weight

[Outro]
Rack nine dark. Hall holds. Count stopped.
"""


def _kinds(result: dict) -> list[str]:
    return [f["kind"] for f in result["findings"]]


# ---------------------------------------------------------------------------
# Syllable estimator
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "word,expected",
    [
        ("cold", 1),
        ("climbing", 2),
        ("ninety-one", 3),
        ("one-oh-one", 3),
        ("machine", 2),
        ("throttle", 2),
        ("stopped", 1),
        ("numbers", 2),
        ("every", 2),
        ("shed", 1),
    ],
)
def test_syllable_estimator(word: str, expected: int):
    assert count_syllables_word(word) == expected


# ---------------------------------------------------------------------------
# Profiles and parsing
# ---------------------------------------------------------------------------


def test_phonk_profile_loads():
    profiles = load_profiles()
    assert PHONK in profiles
    profile = get_profile(PHONK)
    assert profile["verse_syllable_band"] == [3, 8]
    assert "die" in profile["review_words"]


def test_unknown_profile_raises():
    with pytest.raises(KeyError):
        get_profile("no_such_genre")


def test_parse_sections_kinds_and_lines():
    sections = parse_sections(SET_2_EXCERPT)
    assert [s["kind"] for s in sections] == ["verse", "chorus", "bridge"]
    assert len(sections[0]["lines"]) == 7
    assert sections[1]["lines"][0]["text"].startswith("Let it burn")


# ---------------------------------------------------------------------------
# The owner's catches, encoded
# ---------------------------------------------------------------------------


def test_band_flags_set_2_long_lines():
    result = check_lyrics(SET_2_EXCERPT, PHONK)
    band = [f for f in result["findings"] if f["kind"] == "band"]
    assert band, "set 2's long lines must trip the band check"
    flagged_text = " ".join(
        line["text"]
        for s in result["sections"]
        for line in s["lines"]
        if line["n"] in band[0]["lines"]
    )
    # The 10-syllable bridge line is the clearest offender.
    assert "Every screen in the room" in flagged_text


def test_uniformity_flags_set_3_grid():
    result = check_lyrics(SET_3_DRAFT, PHONK)
    assert "uniformity" in _kinds(result)


def test_uniformity_quiet_on_set_2_spread():
    result = check_lyrics(SET_2_EXCERPT, PHONK)
    assert "uniformity" not in _kinds(result)


def test_review_word_flags_die_for_a_rack():
    result = check_lyrics(SET_3_DRAFT, PHONK)
    review = [f for f in result["findings"] if f["kind"] == "review_word"]
    assert review
    assert any("trip" in f["message"] for f in review)


def test_hook_stamp_passes_and_long_hook_flags():
    ok = check_lyrics(SET_3_DRAFT, PHONK)
    assert "hook" not in [
        f["kind"] for f in ok["findings"] if f["severity"] == "flag"
    ]
    long_hook = check_lyrics(
        "[Verse]\nNight shift. Hall cold.\n\n"
        "[Chorus]\nWe are going to ride until the morning light comes\n",
        PHONK,
    )
    assert "hook" in _kinds(long_hook)


def test_structure_flags_missing_chorus():
    result = check_lyrics("[Verse]\nNight shift. Hall cold.\n", PHONK)
    structure = [f for f in result["findings"] if f["kind"] == "structure"]
    assert structure and structure[0]["severity"] == "flag"


def test_repetition_note_when_no_verse_line_repeats():
    result = check_lyrics(SET_2_EXCERPT, PHONK)
    assert "repetition" in _kinds(result)
    result3 = check_lyrics(SET_3_DRAFT, PHONK)
    assert "repetition" not in _kinds(result3)


# ---------------------------------------------------------------------------
# The archive checks (T-MUS-16): length, sung words only, production leak
# ---------------------------------------------------------------------------


def test_sheet_length_flags_short_set_3():
    result = check_lyrics(SET_3_REVISED, PHONK)
    length = [f for f in result["findings"] if f["kind"] == "sheet_length"]
    assert length and length[0]["severity"] == "flag"
    assert result["chars"] == len(SET_3_REVISED)
    assert result["chars"] < 1800


def test_sheet_length_flags_over_limit():
    result = check_lyrics(FULL_SHEET * 2, PHONK)
    length = [f for f in result["findings"] if f["kind"] == "sheet_length"]
    assert length and "trim" in length[0]["message"]


def test_sung_words_flags_stage_directions():
    result = check_lyrics(DIRECTION_LINES, PHONK)
    sung = [f for f in result["findings"] if f["kind"] == "sung_words"]
    # All three parenthetical cues trip (synth swell, the 2-step
    # kick cue, the MC direction); the plain sung lines stay clean.
    assert len(sung) == 3


def test_sung_words_allows_short_adlibs():
    result = check_lyrics(SET_3_REVISED, PHONK)
    assert "sung_words" not in _kinds(result)


def test_production_leak_flags_archive_lines():
    result = check_lyrics(LEAK_LINES, PHONK)
    leaks = [f for f in result["findings"] if f["kind"] == "production_leak"]
    terms = " ".join(f["message"] for f in leaks)
    assert "808s" in terms and "cowbell" in terms
    # The plain chorus lines around them stay clean.
    assert len(leaks) == 2


def test_full_sheet_passes_the_archive_checks():
    result = check_lyrics(FULL_SHEET, PHONK)
    for kind in ("sheet_length", "sung_words", "production_leak"):
        assert kind not in _kinds(result), kind
    assert result["chars"] >= 1800
