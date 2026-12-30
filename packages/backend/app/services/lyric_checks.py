"""Deterministic lyric checks against genre profiles (T-MUS-15).

The owner refines lyric sets over many rounds because the genre lessons
live in chat and reset every song. This service moves them into data:
``docs/knowledge-library/lyric-genre-profiles.json`` carries one profile
per target genre (form, syllable band, hook shape, review words, notes),
and :func:`check_lyrics` runs a lyric sheet against a profile and
returns per-line measurements plus findings. The checks encode the
owner's own catches, e.g. for Memphis phonk: verse lines outside the
3-8 syllable cell band, a hook longer than a stamp, abstract words doing
a machine's work ("die" for a rack), and the uniformity tell -- every
line the same length reads as machine-made, so a verse whose lines all
sit inside a narrow syllable window is flagged.

Syllable counts come from a dependency-free vowel-group estimator. It
is a relative instrument (spread, band, uniformity), not a pronunciation
engine; the KB pronunciation guide covers engine-facing fixes.

Three further checks come from the owner's Perplexity-era sessions
(archive read 2026-12-29) rather than the phonk research: a sheet far
below the lyrics-box limit renders short because the song ends when
the words run out (his working sheets run near the 3,500-character
MiniMax limit); the lyrics box holds only words that get sung, so a
long parenthetical is a stage direction the engine will sing out loud
(his 2026-04-26 correction, earned when a MiniMax take sang its
production cues); and production vocabulary (808, cowbell, sidechain)
belongs in the style text, never in a lyric line (his 2026-06-20
correction).

No LLM, no network: this module is pure text analysis, in the same
spirit as :mod:`app.services.craft_translation`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_PROFILES_PATH = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "knowledge-library"
    / "lyric-genre-profiles.json"
)

_VOWELS = "aeiouy"
_DIGIT_SYLLABLES = {0: 2, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 1, 7: 2, 8: 1, 9: 1}
_TAG_RE = re.compile(r"^\[([^\]]+)\]\s*(.*)$")
_PAREN_RE = re.compile(r"\(([^)]*)\)")
_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")
_KIND_ALIASES = {"hook": "chorus", "refrain": "chorus"}


def load_profiles() -> dict:
    """Return the profiles mapping from the knowledge-library JSON."""
    data = json.loads(_PROFILES_PATH.read_text(encoding="utf-8"))
    return data["profiles"]


def get_profile(profile_id: str) -> dict:
    profiles = load_profiles()
    if profile_id not in profiles:
        raise KeyError(
            f"unknown lyric genre profile {profile_id!r}; "
            f"known: {sorted(profiles)}"
        )
    return profiles[profile_id]


def _syllables_in_part(part: str) -> int:
    part = part.replace("'", "")
    if not part:
        return 0
    groups = 0
    prev_vowel = False
    for ch in part:
        is_vowel = ch in _VOWELS
        if is_vowel and not prev_vowel:
            groups += 1
        prev_vowel = is_vowel
    # Silent-e adjustments: word-final e (one, machine), e before a final
    # consonant (stopped), e before consonant + y (ninety, money). A
    # consonant + le ending keeps its syllable (throttle, little).
    if groups > 1 and part.endswith("e") and not re.search(r"[^aeiouy]le$", part):
        groups -= 1
    elif groups > 1 and re.search(r"e[^aeiouy]$", part):
        groups -= 1
    elif groups > 1 and re.search(r"e[^aeiouy]y$", part):
        groups -= 1
    return max(groups, 1)


def count_syllables_word(word: str) -> int:
    """Estimate the syllables in one token (hyphenated parts summed)."""
    w = re.sub(r"[^a-z0-9'\-]", "", word.lower()).strip("'-")
    if not w:
        return 0
    if w.isdigit():
        return sum(_DIGIT_SYLLABLES[int(d)] for d in w)
    return sum(_syllables_in_part(part) for part in w.split("-") if part)


def count_syllables_line(text: str) -> int:
    return sum(count_syllables_word(tok) for tok in _WORD_RE.findall(text))


def count_words_line(text: str) -> int:
    return len(_WORD_RE.findall(text))


def _section_kind(tag: str) -> str:
    first = re.split(r"[\s\-]", tag.strip().lower(), maxsplit=1)[0]
    return _KIND_ALIASES.get(first, first)


def parse_sections(text: str) -> list[dict]:
    """Split a lyric sheet into sections by its [Tag] lines.

    Returns a list of {"tag", "kind", "lines"} where each line is
    {"n", "text", "syllables", "words", "end_word"} and ``n`` is the
    1-based line number within the whole sheet. Text on the same line
    as a tag is kept as that section's first line.
    """
    sections: list[dict] = []
    current: dict | None = None
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        match = _TAG_RE.match(line)
        if match:
            tag = match.group(1).strip()
            current = {"tag": tag, "kind": _section_kind(tag), "lines": []}
            sections.append(current)
            line = match.group(2).strip()
            if not line:
                continue
        elif current is None:
            current = {"tag": "", "kind": "untagged", "lines": []}
            sections.append(current)
        if not line:
            continue
        tokens = _WORD_RE.findall(line)
        current["lines"].append(
            {
                "n": n,
                "text": line,
                "syllables": count_syllables_line(line),
                "words": len(tokens),
                "end_word": tokens[-1].lower() if tokens else "",
            }
        )
    return [s for s in sections if s["lines"] or s["tag"]]


def check_lyrics(text: str, profile_id: str) -> dict:
    """Run a lyric sheet against a genre profile.

    Returns {"profile", "sections", "findings"}; each finding is
    {"kind", "severity", "message", "lines"} with severity "flag"
    (breaks a profile rule) or "note" (worth the writer's eye).
    """
    profile = get_profile(profile_id)
    sections = parse_sections(text)
    findings: list[dict] = []

    def add(kind: str, severity: str, message: str, lines: list[int]) -> None:
        findings.append(
            {"kind": kind, "severity": severity, "message": message, "lines": lines}
        )

    verse_lines = [
        line for s in sections if s["kind"] == "verse" for line in s["lines"]
    ]
    # The cell band governs verses and the bridge; the chorus carries
    # its own hook rule and the outro is spoken/short by design.
    band_lines = [
        line
        for s in sections
        if s["kind"] in ("verse", "bridge")
        for line in s["lines"]
    ]
    chorus_sections = [s for s in sections if s["kind"] == "chorus"]

    # Structure: required section kinds present at all.
    present = {s["kind"] for s in sections}
    for required in profile.get("required_sections", []):
        if required not in present:
            add(
                "structure",
                "flag",
                f"profile requires a {required} section; none found",
                [],
            )

    # Band: verse/bridge lines outside the profile's syllable band.
    band = profile.get("verse_syllable_band")
    if band:
        lo, hi = band
        outside = [
            line
            for line in band_lines
            if line["syllables"] < lo or line["syllables"] > hi
        ]
        if outside:
            add(
                "band",
                "flag",
                f"{len(outside)} verse/bridge line(s) outside the "
                f"{lo}-{hi} syllable band: "
                + ", ".join(
                    f"line {line['n']} ({line['syllables']})" for line in outside
                ),
                [line["n"] for line in outside],
            )

    # Uniformity: every verse line inside a narrow window reads as
    # machine-made (owner catch, 2026-12-29).
    window = profile.get("uniformity_window")
    min_lines = profile.get("uniformity_min_lines", 6)
    if window is not None and len(verse_lines) >= min_lines:
        counts = [line["syllables"] for line in verse_lines]
        if max(counts) - min(counts) <= window:
            add(
                "uniformity",
                "flag",
                f"all {len(counts)} verse lines sit within a "
                f"{max(counts) - min(counts)}-syllable window "
                f"({min(counts)}-{max(counts)}); a real chant varies -- "
                "a line spills or stops short",
                [line["n"] for line in verse_lines],
            )

    # Hook: the chorus's first line must be a stamp, and the chorus
    # should land the expected number of passes.
    hook_max = profile.get("hook_max_words")
    if hook_max:
        for section in chorus_sections:
            if section["lines"] and section["lines"][0]["words"] > hook_max:
                first = section["lines"][0]
                add(
                    "hook",
                    "flag",
                    f"hook line {first['n']} is {first['words']} words; "
                    f"the profile's stamp is at most {hook_max}",
                    [first["n"]],
                )
    expected_passes = profile.get("expected_chorus_passes")
    if expected_passes and len(chorus_sections) < expected_passes:
        add(
            "hook",
            "note",
            f"chorus lands {len(chorus_sections)} time(s); the profile "
            f"expects {expected_passes} passes",
            [],
        )

    # Repetition: deliberate repeats are a genre device in some
    # profiles; their absence is worth a note there.
    occurrences: dict[str, list[int]] = {}
    for section in sections:
        for line in section["lines"]:
            key = re.sub(r"\s+", " ", line["text"].strip().lower())
            occurrences.setdefault(key, []).append(line["n"])
    repeated = {k: v for k, v in occurrences.items() if len(v) > 1}
    verse_repeats = [
        k
        for k, v in repeated.items()
        if any(
            line["n"] in v for line in verse_lines
        )
    ]
    if profile.get("expects_repetition") and not verse_repeats:
        add(
            "repetition",
            "note",
            "no verse line repeats; this genre uses deliberate "
            "repetition -- the lines that carry the decision get said "
            "twice",
            [],
        )

    # Sheet length: the song ends when the words run out, so a sheet
    # far below the lyrics-box limit renders short (owner's working
    # sheets run near the limit; his ~1,000-character set 3 came back
    # at 2:15-2:29). Over the limit does not fit the box at all.
    sheet_chars = profile.get("sheet_chars")
    total_chars = len(text)
    if sheet_chars:
        limit = sheet_chars["limit"]
        short_below = sheet_chars["short_below"]
        if total_chars > limit:
            add(
                "sheet_length",
                "flag",
                f"sheet runs {total_chars} characters; the lyrics box "
                f"holds {limit} -- trim to the strongest sections",
                [],
            )
        elif total_chars < short_below:
            add(
                "sheet_length",
                "flag",
                f"sheet runs {total_chars} characters against a "
                f"{limit}-character box; the song ends when the words "
                "run out, so a sheet this short renders short -- add "
                "the verse and hook passes that carry the song",
                [],
            )

    # Sung words only: parentheses are sung as ad-libs, so a long
    # parenthetical is a stage direction the engine will sing out
    # loud (owner correction, 2026-04-26). Short ad-libs pass.
    for section in sections:
        for line in section["lines"]:
            for span in _PAREN_RE.findall(line["text"]):
                span_words = count_words_line(span)
                if span_words > 4:
                    add(
                        "sung_words",
                        "flag",
                        f"line {line['n']}: ({span}) is {span_words} "
                        "words of direction, not a sung ad-lib; "
                        "engines sing parentheses -- move directions "
                        "into the style text",
                        [line["n"]],
                    )

    # Production leak: production vocabulary belongs in the style
    # text; sung as a lyric line it breaks the song's world (owner
    # correction, 2026-06-20).
    production_terms = profile.get("production_terms", [])
    if production_terms:
        for section in sections:
            for line in section["lines"]:
                lowered = f" {line['text'].lower()} "
                tokens = set(_WORD_RE.findall(line["text"].lower()))
                for term in production_terms:
                    hit = (
                        term in tokens
                        if " " not in term and "-" not in term
                        else term in lowered
                    )
                    if hit:
                        add(
                            "production_leak",
                            "flag",
                            f"line {line['n']}: '{term}' is production "
                            "vocabulary; it belongs in the style text, "
                            "not in a sung line",
                            [line["n"]],
                        )

    # Review words: profile-listed words that deserve the writer's eye,
    # each with the reason recorded in the profile.
    review_words = profile.get("review_words", {})
    if review_words:
        for section in sections:
            for line in section["lines"]:
                for tok in _WORD_RE.findall(line["text"]):
                    word = tok.lower()
                    if word in review_words:
                        add(
                            "review_word",
                            "note",
                            f"line {line['n']}: {review_words[word]}",
                            [line["n"]],
                        )

    return {
        "profile": profile_id,
        "chars": total_chars,
        "sections": sections,
        "findings": findings,
    }
