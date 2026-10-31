"""Keeping a script inside the longest video that can be made - pure domain logic (rule 1).

The writer is asked for a length, but a language model does not count words: measured on
2026-10-28, scripts came out 27-44% over a 2-minute target even after the correction pass. At a
short target that is a longer video; at a 10-minute target it is a script the renderer must refuse
(``MAX_RENDER_DURATION_MS``) - after its narration and storyboard were already made. So a script
whose estimate is over the ceiling (less a headroom for the narration's pauses and rounding) is
shortened here, deterministically, before anything is spent on it:

- only whole passages are removed - a sentence is never cut in half and nothing is rewritten;
- the passage removed is always the latest removable one of the section that is longest at that
  moment, so the cut is shared out and every section keeps its beginning (its introduction and first
  explanation);
- a passage is never removed if it is the last one in the script that explains (cites a claim of)
  its topic, the last one that narrates a topic's definition (a beginner needs what a thing *is*
  first), or the last passage of the script (the closing) - every topic keeps at least one
  explanation, so no topic disappears to make room;
- if nothing more can be removed under those rules, the script is returned as it is and the caller
  says so (the renderer's own ceiling still refuses a video that would be too long).

Every removal is returned, so the job's result can say exactly what was left out and why.

The same trimming fits a script to its *target* (:func:`trim_to_ceiling` with the target as the
ceiling) when the writer overshoots it by more than the tolerance: measured on 2026-10-28, a
2-minute, 15-topic lesson came out at 172 s, because a written section with its hand-off is longer
than the planned 10 s floor. Fitting removes depth (extra passages), never a topic.

Fitting a target also keeps every topic's share of the narration at or above a floor
(``topic_floor_ms``: the coverage report's "meaningful" minimum plus a margin) for as long as it
can: a passage whose removal would take any topic below the floor is passed over, and only if the
script is then still longer than ``relax_above_ms`` (the target's tolerance) is it trimmed further -
just enough to get within it - without the floor (``CeilingTrim.floor_relaxed``). Measured on
2026-10-29: the first fit left 5 of 15 topics with 3.1-4.6 s each.
"""

from __future__ import annotations

import re
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from edutoon.domain.narration_support import split_sentences

# How long text takes to say is counted in *speech units*, a quarter of an ordinary letter each:
# measured on 2026-10-30 against 479 passages of 14 scripts narrated by the production voice
# (``tests/data/measured_narration_2026-10-30.json``), a letter of an all-capital abbreviation
# ("NLP", "APIs") is spelled out and takes about 3.3 letters' time, a digit ("50/30/20", "2024") is
# read as a number word and takes about 4.8, and a space or punctuation mark about a quarter. Plain
# characters a second varied 13.9-16.3 between scripts (technical against plain wording); these
# weights bring every one of the 14 scripts within 5% of one rate.
LETTER_UNITS: Final = 4
ABBREVIATION_LETTER_UNITS: Final = 13
DIGIT_UNITS: Final = 19
OTHER_UNITS: Final = 1

CAUTIOUS_MS_PER_10_UNITS: Final = 205
"""The slow speaking rate the ceiling is checked at (20.5 ms a unit, pauses counted separately):
every one of the 14 measured scripts took at most 1/1.038 of what it gives. It replaced a flat 12
characters a second, which gave 1.15-1.32 times the real narration - a 600 s target held about 100 s
of its 10 minutes back (the 46-page "law buddy" report: 567 s estimated, 492 s narrated). It bounds
whole scripts, not single passages: a short passage can run up to a third longer than its
rate predicts."""

QUICK_MS_PER_10_UNITS: Final = 168
"""The quick speaking rate a topic's minimum is judged at (16.8 ms a unit): no measured topic of
15 s or more took less than this gives, so a topic counted as having its minimum of narration
really has it. Measured on 2026-10-30, a topic counted at the slow rate as reaching 23 s narrated
in 19.9-22.2 s."""

_SPACE = re.compile(r"\s+")
_LETTER = re.compile(r"[A-Za-z]")
_DIGIT = re.compile(r"\d")
_ABBREVIATION = re.compile(r"\b[A-Z]{2,}s?\b")


def speech_units(text: str) -> int:
    """How much speaking ``text`` takes, in quarter-letters (see :data:`LETTER_UNITS`)."""
    text = _SPACE.sub(" ", text).strip()
    abbreviation = sum(len(match) for match in _ABBREVIATION.findall(text))
    digits = len(_DIGIT.findall(text))
    letters = len(_LETTER.findall(text)) - abbreviation
    other = len(text) - letters - abbreviation - digits
    return (
        letters * LETTER_UNITS
        + abbreviation * ABBREVIATION_LETTER_UNITS
        + digits * DIGIT_UNITS
        + other * OTHER_UNITS
    )


def _spoken_ms(
    text: str,
    ms_per_10_units: int,
    sentence_pause_ms: int,
    end_pause_ms: int,
    voice_pace_percent: int = 100,
) -> int:
    sentences = max(1, len(split_sentences(text)))
    speech = -(-speech_units(text) * ms_per_10_units * voice_pace_percent // 1000)
    return speech + (sentences - 1) * sentence_pause_ms + end_pause_ms


def spoken_ms_upper_bound(
    text: str, *, sentence_pause_ms: int, end_pause_ms: int, voice_pace_percent: int = 100
) -> int:
    """A cautious estimate of how long ``text`` takes to narrate - at
    :data:`CAUTIOUS_MS_PER_10_UNITS`, plus the silences the narration inserts between its sentences
    and after it. Summed over a script, at least what it really takes. ``voice_pace_percent``: how
    much slower than the calibration voice the narrating voice speaks
    (``domain.tts_voice.voice_pace_percent``)."""
    if voice_pace_percent < 100:
        raise ValueError("voice_pace_percent must be at least 100.")
    return _spoken_ms(
        text, CAUTIOUS_MS_PER_10_UNITS, sentence_pause_ms, end_pause_ms, voice_pace_percent
    )


def spoken_ms_lower_bound(text: str, *, sentence_pause_ms: int, end_pause_ms: int) -> int:
    """A quick estimate of how long ``text`` takes to narrate (:data:`QUICK_MS_PER_10_UNITS`, with
    the same pauses). Summed over a topic, at most what it really takes."""
    return _spoken_ms(text, QUICK_MS_PER_10_UNITS, sentence_pause_ms, end_pause_ms)


def pace_percent(
    texts: Sequence[str], *, words_per_minute: int, voice_pace_percent: int = 100
) -> int:
    """How much longer ``texts`` take at :data:`CAUTIOUS_MS_PER_10_UNITS` than by words, as a
    whole percentage, at least 100 - before a script exists, the verified claims' wording predicts
    its narration's: technical wording (abbreviations, product names, figures) takes longer than
    its word count suggests."""
    units = sum(speech_units(text) for text in texts)
    words = sum(len(text.split()) for text in texts)
    if words == 0:
        return 100
    # (units * ms per unit) / (words / wpm * 60,000), rounded up, in integer arithmetic.
    numerator = units * CAUTIOUS_MS_PER_10_UNITS * voice_pace_percent * words_per_minute
    denominator = 10 * words * 60_000
    return max(100, -(-numerator // denominator))


@dataclass(frozen=True, slots=True)
class PassageCost:
    """One passage as the trimming sees it: its section, its estimated time, the topics it
    explains (topics owning a claim it cites) and whether it may ever be removed."""

    section: Hashable
    duration_ms: int
    explains: frozenset[Hashable]
    removable: bool = True
    defines: frozenset[Hashable] = frozenset()
    """The topics whose definition (``domain.topic_coverage.is_definition``) this passage
    narrates."""
    time_shares: tuple[tuple[Hashable, float], ...] = ()
    """How this passage's time counts for each topic, as shares that add up to 1 - the way the
    coverage report counts it (by the claims it cites, or wholly for the topic it is filed under
    when it cites none). Empty: shared equally between ``explains``."""
    floor_duration_ms: int | None = None
    """The time counted towards a topic's floor (``topic_floor_ms``) - the quick estimate
    (:func:`spoken_ms_lower_bound`), so a topic kept at the floor really has it. ``None``: the
    passage's ``duration_ms``."""


@dataclass(frozen=True, slots=True)
class CeilingTrim:
    kept: tuple[int, ...]  # indexes into the input, in order
    removed: tuple[int, ...]
    total_ms: int
    within_ceiling: bool
    floor_relaxed: bool = False
    """True when the topic floor had to be given up to get within ``relax_above_ms``."""


def _shares(passage: PassageCost) -> dict[Hashable, float]:
    if passage.time_shares:
        return dict(passage.time_shares)
    if not passage.explains:
        return {}
    return {topic: 1 / len(passage.explains) for topic in passage.explains}


def _floor_ms(passage: PassageCost) -> int:
    return passage.duration_ms if passage.floor_duration_ms is None else passage.floor_duration_ms


def trim_to_ceiling(
    passages: Sequence[PassageCost],
    ceiling_ms: int,
    *,
    topic_floor_ms: int = 0,
    relax_above_ms: int | None = None,
) -> CeilingTrim:
    """The passages to keep so that their total is at most ``ceiling_ms`` (see the module
    docstring for which passages may go). With ``topic_floor_ms``, no passage is removed that would
    take a topic's time below it, unless the script would otherwise stay over ``relax_above_ms``
    (default: ``ceiling_ms``). Deterministic."""
    alive = [True] * len(passages)
    total = sum(p.duration_ms for p in passages)
    removed: list[int] = []
    explained_by: dict[Hashable, int] = {}
    defined_by: dict[Hashable, int] = {}
    topic_time: dict[Hashable, float] = {}
    shares = [_shares(p) for p in passages]
    for p, share in zip(passages, shares, strict=True):
        for topic in p.explains:
            explained_by[topic] = explained_by.get(topic, 0) + 1
        for topic in p.defines:
            defined_by[topic] = defined_by.get(topic, 0) + 1
        for topic, fraction in share.items():
            topic_time[topic] = topic_time.get(topic, 0.0) + fraction * _floor_ms(p)
    last = len(passages) - 1

    def section_time() -> Mapping[Hashable, int]:
        times: dict[Hashable, int] = {}
        for i, p in enumerate(passages):
            if alive[i]:
                times[p.section] = times.get(p.section, 0) + p.duration_ms
        return times

    def trim(limit_ms: int, *, keep_floor: bool) -> int:
        nonlocal total
        count = 0
        while total > limit_ms:
            candidates: list[tuple[int, int, int]] = []  # (-section time, -position, index)
            times = section_time()
            for i, p in enumerate(passages):
                if not alive[i] or not p.removable or i == last:
                    continue
                if any(explained_by.get(topic, 0) <= 1 for topic in p.explains):
                    continue
                if any(defined_by.get(topic, 0) <= 1 for topic in p.defines):
                    continue
                if keep_floor and any(
                    topic_time[topic] - fraction * _floor_ms(p) < topic_floor_ms
                    for topic, fraction in shares[i].items()
                ):
                    continue
                # The longest section first, and within it the latest passage that may go.
                candidates.append((-times[p.section], -i, i))
            if not candidates:
                break
            _, _, victim = min(candidates)
            alive[victim] = False
            removed.append(victim)
            count += 1
            total -= passages[victim].duration_ms
            for topic in passages[victim].explains:
                explained_by[topic] -= 1
            for topic in passages[victim].defines:
                defined_by[topic] -= 1
            for topic, fraction in shares[victim].items():
                topic_time[topic] -= fraction * _floor_ms(passages[victim])
        return count

    relaxed = False
    if topic_floor_ms > 0:
        trim(ceiling_ms, keep_floor=True)
        relax_limit = ceiling_ms if relax_above_ms is None else relax_above_ms
        if total > relax_limit:
            relaxed = trim(relax_limit, keep_floor=False) > 0
    else:
        trim(ceiling_ms, keep_floor=False)
    return CeilingTrim(
        kept=tuple(i for i in range(len(passages)) if alive[i]),
        removed=tuple(removed),
        total_ms=total,
        within_ceiling=total <= ceiling_ms,
        floor_relaxed=relaxed,
    )
