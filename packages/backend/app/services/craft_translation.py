"""Deterministic craft translation: house songwriting craft -> Suno v6 prompt.

The LLM path (``music_prompt_generator``) drafts a prompt and filters the
result against a recognized-tag list. This module is the opposite shape:
no model in the loop. The genre craft documented in
``docs/knowledge-library/creative/genre-writing-craft-phonk-synthwave-dubstep-trance-blues-and-rnb-soul-2026.md``
(tempo bands, signature sounds, failure modes) is encoded as data, and a
brief (family / substyle / tempo / vocal / theme) is assembled into a
paste-ready Suno v6 package: title, style string, Exclude Styles, and a
bracketed lyrics scaffold with placeholder lines for the writer.

Vocabulary discipline: every style tag the assembler emits comes from
``docs/knowledge-library/suno-v6-style-tags.json`` -- the library the
knowledge base documents -- loaded at import and validated against the
family tables below (a data tag missing from the vocabulary fails fast).
Two honest limits of that vocabulary, recorded rather than papered over:

- It carries no plain genre names and no gendered vocal tags. Genre
  identity is expressed by each family's signature tag combination, and
  the ``female`` / ``male`` vocal keys resolve to the family's
  characteristic delivery tags (the vocabulary's axis is delivery).
- Its structure list has no plain ``[Verse]`` / ``[Chorus]``. The
  scaffold's core section tags come from ``PLATFORM_SPECS`` (the
  generator's canonical Suno set) and from the proven house package
  (``gunship-inspired-suno-package-2026-12-05.md`` -- "Outrun the Dawn"),
  which also grounds the two free-text conventions the assembler uses:
  tempo as a trailing ``NN BPM`` style term, and the title derived from
  the theme.

Style assembly follows the suno_v6 platform rules in
``music_prompt_generator.PLATFORM_SPECS``: genre + vocal front-loaded
(early tags weigh most), 4-7 descriptors ideal / ~10 max, title <= 100
chars, style <= 1000 chars, and every negative in Exclude Styles --
never inline in the style text.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_STYLE_TAGS_PATH = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "knowledge-library"
    / "suno-v6-style-tags.json"
)

# Core section tags the KB structure list does not carry; grounded in
# PLATFORM_SPECS["suno_v6"]["lyric_tags"] and the proven Gunship package.
_PLATFORM_SECTION_TAGS = {
    "[Intro]",
    "[Verse]",
    "[Verse 1]",
    "[Verse 2]",
    "[Verse 3]",
    "[Chorus]",
    "[Final Chorus]",
    "[Outro]",
}

_MAX_STYLE_TAGS = 9  # plus the trailing tempo term; platform max is ~10
_TITLE_LIMIT = 100
_STYLE_LIMIT = 1000


def load_style_vocabulary(path: Path | None = None) -> set[str]:
    """Literal tags from the KB style-tag library.

    Combined entries (``[Vocal Run] / [Melisma]``) split into their
    alternates; parameterized templates (``[Mood: ...]``) are not literal
    tags and are skipped. Returns an empty set on any load failure so a
    missing file degrades like the recognized-tags loader does.
    """
    try:
        data = json.loads((path or _STYLE_TAGS_PATH).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - degrade to empty, never break import
        logger.warning("Failed to load Suno style vocabulary: %s", exc)
        return set()
    tags: set[str] = set()
    for entry in data if isinstance(data, list) else []:
        raw = str(entry.get("tag", "") if isinstance(entry, dict) else "").strip()
        if not raw or "..." in raw:
            continue
        raw = raw.split(" (")[0]  # drop annotations, e.g. "(parameterized ...)"
        for part in raw.split(" / "):
            part = part.strip()
            if part:
                tags.add(part)
    return tags


VOCABULARY: set[str] = load_style_vocabulary()

# ---------------------------------------------------------------------------
# Placeholder lyric lines. Each is a writing hint in parentheses, meant to
# be replaced by the writer's own line before pasting. They are worded to
# pass lyric_safety: no instruction prefaces, no production-direction
# words, no take markers, no all-caps lines, no dotted abbreviations.
# ---------------------------------------------------------------------------

_HINTS: dict[str, tuple[str, ...]] = {
    "verse": (
        "(first line -- one concrete image)",
        "(second line -- a telling detail)",
        "(third line -- raise the stakes a little)",
        "(fourth line -- lean toward the hook)",
    ),
    "verse2": (
        "(first line -- one concrete image)",
        "(second line -- a telling detail)",
    ),
    "pre": (
        "(build line -- shorter and tenser)",
        "(build line -- one step higher)",
    ),
    "chorus": (
        "(hook line -- the title phrase, sung plain)",
        "(hook line -- say it again, one word changed)",
        "(hook line -- the answer to the verse)",
        "(hook line -- the title phrase once more)",
    ),
    "bridge": (
        "(bridge line -- say the quiet part)",
        "(bridge line -- name what it cost)",
    ),
    "hook": (
        "(hook line -- short, chanted, repeatable)",
        "(hook line -- same line again, harder)",
    ),
    "predrop": (
        "(pre-drop line -- one short line, said like a warning)",
    ),
    "breakdown": (
        "(breakdown line -- the fewest words, longest vowels)",
        "(breakdown line -- let the last word ring)",
    ),
    "hook_short": (
        "(hook line -- a short phrase, repeated)",
        "(hook line -- same phrase, answered by the lead)",
    ),
    "aab": (
        "(A line -- state the trouble as a picture)",
        "(A line -- same line, one word changed)",
        "(B line -- the answer, the twist, or the decision)",
    ),
}

# A scaffold is a sequence of (section tag, hint key) blocks; "{solo}"
# resolves to the family's (or substyle's) solo tag, or drops out when
# the family has no solo slot.
_Section = tuple[str, "str | None"]

_GENERIC_INSTRUMENTAL: tuple[_Section, ...] = (
    ("[Instrumental Intro]", None),
    ("[Hook]", None),
    ("[Build]", None),
    ("[Instrumental Break]", None),
    ("{solo}", None),
    ("[Big Finish]", None),
    ("[End]", None),
)

_SYNTHWAVE_VOCAL: tuple[_Section, ...] = (
    ("[Instrumental Intro]", None),
    ("[Verse 1]", "verse"),
    ("[Pre-Chorus]", "pre"),
    ("[Chorus]", "chorus"),
    ("[Verse 2]", "verse"),
    ("{solo}", None),
    ("[Bridge]", "bridge"),
    ("[Final Chorus]", "chorus"),
    ("[Outro]", None),
    ("[End]", None),
)

_SYNTHWAVE_DARKSYNTH_VOCAL: tuple[_Section, ...] = (
    ("[Instrumental Intro]", None),
    ("[Verse 1]", "verse"),
    ("[Pre-Chorus]", "pre"),
    ("[Chorus]", "chorus"),
    ("[Verse 2]", "verse"),
    ("{solo}", None),
    ("[Breakdown]", None),
    ("[Final Chorus]", "chorus"),
    ("[Outro]", None),
    ("[End]", None),
)


@dataclass(frozen=True)
class Substyle:
    """Per-substyle overrides. ``None`` fields inherit the family value."""

    tempo_band: tuple[int, int]
    default_tempo: int
    core_tags: tuple[str, ...] | None = None
    rhythm_tags: tuple[str, ...] | None = None
    extra_tags: tuple[str, ...] = ()
    exclude_extra: tuple[str, ...] = ()
    solo_tag: str | None = None
    sections_vocal: tuple[_Section, ...] | None = None
    sections_instrumental: tuple[_Section, ...] | None = None


@dataclass(frozen=True)
class Family:
    label: str
    tempo_band: tuple[int, int]
    default_tempo: int
    default_substyle: str
    substyles: dict[str, Substyle]
    core_tags: tuple[str, ...]
    instrument_tags: tuple[str, ...]
    rhythm_tags: tuple[str, ...]
    production_tags: tuple[str, ...]
    vocals: dict[str, tuple[str, ...]]  # always carries a "default" key
    default_vocal: str  # key into vocals, used when the brief omits vocal
    exclude: tuple[str, ...]
    default_title: str
    solo_tag: str | None
    sections_vocal: tuple[_Section, ...]
    sections_instrumental: tuple[_Section, ...]


FAMILIES: dict[str, Family] = {
    # Genre article SS1: the loop is the form; degradation is structural.
    # Drift is the house's working variant; Memphis is the half-time root.
    "phonk": Family(
        label="Phonk",
        tempo_band=(120, 145),
        default_tempo=130,
        default_substyle="drift",
        substyles={
            "drift": Substyle(tempo_band=(120, 145), default_tempo=130),
            "memphis": Substyle(
                tempo_band=(60, 80),
                default_tempo=70,
                rhythm_tags=("halftime groove",),
                extra_tags=("[Effect: Bitcrusher]",),
            ),
        },
        core_tags=("[Haunting]", "minor key"),
        instrument_tags=(),
        rhythm_tags=("double-time driving",),
        production_tags=(
            "lo-fi warmth",
            "distortion",
            "Punchy Kick and Bass Locked Together",
        ),
        vocals={
            "default": ("[Monotone]",),
            "female": ("[Monotone]",),
            "male": ("[Monotone]",),
            "duet": ("[Monotone]", "[Distorted Vocals]"),
            "none": (),
        },
        default_vocal="default",
        # Failure modes: clean 808, bright/neutral mood, clean lead vocal.
        exclude=("no clean sub bass", "no bright pop", "no clean lead vocal"),
        default_title="Tape Ghost",
        solo_tag=None,
        sections_vocal=(
            ("[Instrumental Intro]", None),
            ("[Hook]", "hook"),
            ("[Verse 1]", "verse"),
            ("[Hook]", "hook"),
            ("[Instrumental Break]", None),
            ("[Hook]", "hook"),
            ("[End]", None),
        ),
        sections_instrumental=_GENERIC_INSTRUMENTAL,
    ),
    # Genre article SS2: the bass never sits still; the grid never swings.
    # Outrun's default tempo is the proven package's 100 BPM (slow edge of
    # the 100-118 band); classic sits in the 108-118 sweet spot.
    "synthwave": Family(
        label="Synthwave",
        tempo_band=(95, 118),
        default_tempo=112,
        default_substyle="classic",
        substyles={
            "classic": Substyle(tempo_band=(95, 118), default_tempo=112),
            "outrun": Substyle(
                tempo_band=(100, 118),
                default_tempo=100,
                extra_tags=("wide stereo",),
            ),
            "darksynth": Substyle(
                tempo_band=(105, 135),
                default_tempo=115,
                core_tags=("minor key", "dissonance to resolution", "driving"),
                extra_tags=("down-tuned", "distortion"),
                solo_tag="[Synth Solo]",
                sections_vocal=_SYNTHWAVE_DARKSYNTH_VOCAL,
            ),
        },
        core_tags=("cinematic", "minor key", "driving"),
        instrument_tags=("gated drums",),
        rhythm_tags=(),
        production_tags=("sidechain-style pumping", "lush"),
        vocals={
            "default": ("[Crooning]",),
            "female": ("[Breathy]",),
            "male": ("[Crooning]",),
            "duet": ("[Duet]", "[Harmonies]"),
            "none": (),
        },
        default_vocal="default",
        # Failure modes: static bass (reads as ambient), swung drums, funk drift.
        exclude=("no swing", "no ambient pads", "no funk groove"),
        default_title="Neon Horizon",
        solo_tag="[Sax Solo]",
        sections_vocal=_SYNTHWAVE_VOCAL,
        sections_instrumental=_GENERIC_INSTRUMENTAL,
    ),
    # Genre article SS3: space after the beat-3 snare is where the bass
    # talks. Riddim first (the house's branch); reduction is its craft, so
    # the riddim core is deliberately shorter. Instrumental by default --
    # the vocal's one job is the pre-drop line.
    "dubstep": Family(
        label="Dubstep",
        tempo_band=(140, 150),
        default_tempo=145,
        default_substyle="riddim",
        substyles={
            "classic": Substyle(tempo_band=(138, 142), default_tempo=140),
            "brostep": Substyle(
                tempo_band=(140, 145),
                default_tempo=142,
                extra_tags=("[Energy: massive]",),
            ),
            "riddim": Substyle(
                tempo_band=(140, 150),
                default_tempo=145,
                core_tags=("minor key",),
                exclude_extra=("no busy fills",),
            ),
        },
        core_tags=("[Explosive]", "minor key"),
        instrument_tags=("[Bass Drop]", "crushing"),
        rhythm_tags=("halftime groove",),
        production_tags=("distortion", "punchy"),
        vocals={
            "default": (),
            "female": ("[Powerful]",),
            "male": ("[Powerful]",),
            "duet": ("[Powerful]", "[Backing Vocals]"),
            "none": (),
        },
        default_vocal="none",
        # Failure modes: filling the half-time pocket, a full progression
        # left running under the drop, swing against the triplet grid.
        exclude=("no swing", "no busy drum fills", "no chord progression"),
        default_title="The Drop",
        solo_tag=None,
        sections_vocal=(
            ("[Instrumental Intro]", None),
            ("[Build]", None),
            ("[Hook]", "predrop"),
            ("[Drop]", None),
            ("[Breakdown]", None),
            ("[Build]", None),
            ("[Hook]", "predrop"),
            ("[Drop]", None),
            ("[End]", None),
        ),
        sections_instrumental=(
            ("[Instrumental Intro]", None),
            ("[Build]", None),
            ("[Silence]", None),
            ("[Drop]", None),
            ("[Breakdown]", None),
            ("[Build]", None),
            ("[Silence]", None),
            ("[Drop]", None),
            ("[End]", None),
        ),
    ),
    # Genre article SS4: exactly one peak; the breakdown is the price of
    # the drop. Melodic = the uplifting pocket (138); progressive trades
    # the anthem for distributed motifs; melodic house runs cooler.
    "trance": Family(
        label="Trance",
        tempo_band=(136, 140),
        default_tempo=138,
        default_substyle="melodic",
        substyles={
            "melodic": Substyle(tempo_band=(136, 140), default_tempo=138),
            "progressive": Substyle(
                tempo_band=(128, 134),
                default_tempo=130,
                extra_tags=("atmospheric",),
                sections_vocal=(
                    ("[Instrumental Intro]", None),
                    ("[Build]", None),
                    ("[Breakdown]", "breakdown"),
                    ("[Interlude]", None),
                    ("[Build]", None),
                    ("[Chorus]", "hook_short"),
                    ("[End]", None),
                ),
            ),
            "melodic_house": Substyle(
                tempo_band=(118, 125),
                default_tempo=122,
                core_tags=("[Dreamy]", "minor key"),
                extra_tags=("airy",),
            ),
        },
        core_tags=("[Euphoric]", "minor key"),
        instrument_tags=("[Strings Rise]",),
        rhythm_tags=("driving",),
        production_tags=("wide stereo", "filter sweep", "lush"),
        vocals={
            "default": ("[Breathy]",),
            "female": ("[Breathy]",),
            "male": ("raw melodic singing",),
            "duet": ("[Breathy]", "[Harmonies]"),
            "none": (),
        },
        default_vocal="default",
        # Failure modes: faded (DJ-hostile) outro, the dense poem at 138,
        # a half-time drop breaking the four-floor grid.
        exclude=("no fade out", "no dense lyrics", "no half-time drop"),
        default_title="First Light",
        solo_tag=None,
        sections_vocal=(
            ("[Instrumental Intro]", None),
            ("[Verse 1]", "verse2"),
            ("[Build]", None),
            ("[Breakdown]", "breakdown"),
            ("[Build]", None),
            ("[Chorus]", "hook_short"),
            ("[Interlude]", None),
            ("[Chorus]", "hook_short"),
            ("[End]", None),
        ),
        sections_instrumental=_GENERIC_INSTRUMENTAL,
    ),
    # Genre article SS5 (blues): line, repeat, answer -- and leave the
    # gaps in. The chassis is major (dominant 7ths); the friction comes
    # from the minor-pentatonic vocal over it.
    "blues": Family(
        label="Blues",
        tempo_band=(90, 130),
        default_tempo=110,
        default_substyle="shuffle",
        substyles={
            "shuffle": Substyle(tempo_band=(90, 130), default_tempo=110),
            "slow": Substyle(
                tempo_band=(50, 70),
                default_tempo=60,
                extra_tags=("adagio",),
            ),
            "boogie": Substyle(
                tempo_band=(140, 150),
                default_tempo=145,
                extra_tags=("allegro",),
            ),
        },
        core_tags=("major key",),
        instrument_tags=(),
        rhythm_tags=("shuffle", "groove"),
        production_tags=("unpolished room sound",),
        vocals={
            "default": ("[Gritty]",),
            "female": ("[Gritty]",),
            "male": ("[Gritty]",),
            "duet": ("[Gritty]", "[Call and Response]"),
            "none": (),
        },
        default_vocal="default",
        # Failure modes: pop form pasted over the chassis, polish that
        # removes the room, runs spent on every line.
        exclude=("no pop chorus", "no polished production", "no over-singing"),
        default_title="Boiler Quit Blues",
        solo_tag="[Guitar Solo]",
        sections_vocal=(
            ("[Verse 1]", "aab"),
            ("[Verse 2]", "aab"),
            ("{solo}", None),
            ("[Final Verse]", "aab"),
            ("[Big Finish]", None),
            ("[End]", None),
        ),
        sections_instrumental=_GENERIC_INSTRUMENTAL,
    ),
    # Genre article SS5 (RnB/soul): extended harmony; runs rationed to
    # the words that matter. The bridge testifies; the climax modulates.
    "rnb_soul": Family(
        label="RnB / Soul",
        tempo_band=(60, 80),
        default_tempo=70,
        default_substyle="slow_jam",
        substyles={
            "slow_jam": Substyle(tempo_band=(60, 80), default_tempo=70),
            "mid_tempo": Substyle(tempo_band=(80, 100), default_tempo=90),
            "ballad": Substyle(tempo_band=(55, 80), default_tempo=65),
        },
        core_tags=("lush", "airy"),
        instrument_tags=("vintage Rhodes",),
        rhythm_tags=("groove",),
        production_tags=("wide stereo",),
        vocals={
            "default": ("[Melisma]",),
            "female": ("[Melisma]",),
            "male": ("[Crooning]",),
            "duet": ("[Melisma]", "[Stacked Harmonies]"),
            "none": (),
        },
        default_vocal="default",
        # Failure modes: form borrowed from rap/EDM shapes, plain pop
        # harmony, tuning artifacts on a testimony voice.
        exclude=("no rap verses", "no EDM drop", "no autotune"),
        default_title="Stay",
        solo_tag=None,
        sections_vocal=(
            ("[Verse 1]", "verse"),
            ("[Pre-Chorus]", "pre"),
            ("[Chorus]", "chorus"),
            ("[Verse 2]", "verse"),
            ("[Pre-Chorus]", "pre"),
            ("[Chorus]", "chorus"),
            ("[Bridge]", "bridge"),
            ("[Key Change]", None),
            ("[Chorus x2]", "chorus"),
            ("[End]", None),
        ),
        sections_instrumental=_GENERIC_INSTRUMENTAL,
    ),
}

SUPPORTED_FAMILIES = tuple(FAMILIES)
VOCAL_KEYS = ("female", "male", "duet", "instrumental", "none")


def _validate_family_data() -> None:
    """Fail fast at import if a data tag leaves the KB vocabulary.

    Skipped when the vocabulary failed to load (empty set): a missing KB
    file must degrade, not break the backend. Tests assert membership
    directly against the loaded vocabulary.
    """
    if not VOCABULARY:
        return
    scaffold_ok = VOCABULARY | _PLATFORM_SECTION_TAGS
    problems: list[str] = []
    for key, fam in FAMILIES.items():
        style_tags: set[str] = set()
        style_tags |= set(fam.core_tags)
        style_tags |= set(fam.instrument_tags)
        style_tags |= set(fam.rhythm_tags)
        style_tags |= set(fam.production_tags)
        for tags in fam.vocals.values():
            style_tags |= set(tags)
        for sub in fam.substyles.values():
            if sub.core_tags:
                style_tags |= set(sub.core_tags)
            if sub.rhythm_tags:
                style_tags |= set(sub.rhythm_tags)
            style_tags |= set(sub.extra_tags)
        for tag in sorted(style_tags - VOCABULARY):
            problems.append(f"{key}: style tag {tag!r} not in KB vocabulary")
        scaffold_tags = {tag for tag, _ in fam.sections_vocal + fam.sections_instrumental}
        for sub in fam.substyles.values():
            for sections in (sub.sections_vocal, sub.sections_instrumental):
                if sections:
                    scaffold_tags |= {tag for tag, _ in sections}
        if fam.solo_tag:
            scaffold_tags.add(fam.solo_tag)
        for sub in fam.substyles.values():
            if sub.solo_tag:
                scaffold_tags.add(sub.solo_tag)
        for tag in sorted(scaffold_tags - scaffold_ok - {"{solo}"}):
            problems.append(f"{key}: scaffold tag {tag!r} not recognized")
    if problems:
        raise ValueError("craft_translation data out of vocabulary: " + "; ".join(problems))


_validate_family_data()


def _resolve(family_key: str, substyle: str | None) -> tuple[Family, Substyle | None, str]:
    fam = FAMILIES.get(family_key)
    if fam is None:
        raise ValueError(
            f"Unknown family '{family_key}'. Use one of {list(SUPPORTED_FAMILIES)}"
        )
    sub_key = (substyle or fam.default_substyle).strip().lower()
    if sub_key == fam.default_substyle:
        return fam, fam.substyles.get(sub_key), sub_key
    sub = fam.substyles.get(sub_key)
    if sub is None:
        raise ValueError(
            f"Unknown substyle '{substyle}' for family '{family_key}'. "
            f"Use one of {sorted(fam.substyles)}"
        )
    return fam, sub, sub_key


def _title_from_theme(theme: str | None, fallback: str) -> str:
    cleaned = re.sub(r"\s+", " ", theme or "").strip().strip(".! ")
    if not cleaned:
        return fallback
    return cleaned.title()[:_TITLE_LIMIT]


def _render_scaffold(
    sections: tuple[_Section, ...], solo_tag: str | None
) -> str:
    blocks: list[str] = []
    for tag, hint_key in sections:
        if tag == "{solo}":
            if not solo_tag:
                continue
            tag = solo_tag
        lines = [tag]
        if hint_key:
            lines.extend(_HINTS[hint_key])
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def assemble_craft_prompt(
    family: str,
    substyle: str | None = None,
    tempo_bpm: int | None = None,
    vocal: str | None = None,
    theme: str | None = None,
) -> dict[str, Any]:
    """Assemble a Suno v6 package deterministically from a craft brief.

    Returns the contract fields (``platform``, ``title``, ``style``,
    ``exclude``, ``lyrics``) plus ``tempo_bpm`` -- the tempo actually
    used -- which the API layer pops before responding and feeds to the
    safety scan. An explicit ``tempo_bpm`` is respected as given (the
    proven "Outrun the Dawn" sits at 99 BPM, a hair under its band's
    floor; the writer's number wins). The default, used when the brief
    omits tempo, always sits inside the substyle band.
    Raises ``ValueError`` for an unknown family, substyle, or vocal key.
    """
    family_key = (family or "").strip().lower()
    fam, sub, _sub_key = _resolve(family_key, substyle)

    default_tempo = sub.default_tempo if sub else fam.default_tempo
    tempo = int(tempo_bpm) if tempo_bpm else default_tempo

    vocal_key = (vocal or "").strip().lower()
    if vocal_key == "instrumental":
        # The frontend's Instrumental option: the same no-vocal path as
        # "none" (empty vocal tags, instrumental scaffold).
        vocal_key = "none"
    if vocal_key and vocal_key not in fam.vocals:
        raise ValueError(
            f"Unknown vocal '{vocal}' for family '{family_key}'. "
            f"Use one of {list(VOCAL_KEYS)}"
        )
    vocal_tags = fam.vocals[vocal_key or fam.default_vocal]
    has_vocal = bool(vocal_tags)

    core = (sub.core_tags if sub and sub.core_tags else fam.core_tags)
    rhythm = (sub.rhythm_tags if sub and sub.rhythm_tags else fam.rhythm_tags)
    extra = sub.extra_tags if sub else ()
    ordered: list[str] = []
    for tag in (*core, *vocal_tags, *fam.instrument_tags, *rhythm, *fam.production_tags, *extra):
        if tag not in ordered:
            ordered.append(tag)
    style = ", ".join([*ordered[:_MAX_STYLE_TAGS], f"{tempo} BPM"])
    if len(style) > _STYLE_LIMIT:  # unreachable with the capped tag count
        style = style[:_STYLE_LIMIT].rsplit(", ", 1)[0]

    exclude_parts = list(fam.exclude)
    if sub:
        exclude_parts.extend(sub.exclude_extra)

    solo = (sub.solo_tag if sub and sub.solo_tag else fam.solo_tag)
    if has_vocal:
        sections = (sub.sections_vocal if sub and sub.sections_vocal else fam.sections_vocal)
    else:
        sections = (
            sub.sections_instrumental
            if sub and sub.sections_instrumental
            else fam.sections_instrumental
        )
    lyrics = _render_scaffold(sections, solo)

    return {
        "platform": "suno_v6",
        "title": _title_from_theme(theme, fam.default_title),
        "style": style,
        "exclude": ", ".join(exclude_parts),
        "lyrics": lyrics,
        "tempo_bpm": tempo,
    }
