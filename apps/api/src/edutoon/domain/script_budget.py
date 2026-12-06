"""How a script's word budget is spent before anything is written - pure domain logic (rule 1).

The hard 500-word limit (``domain.script_words``) is a safety guarantee: the first ``limit`` words
of a script are all that is ever saved. On its own it is a poor way to *produce* a lesson, because
the writer plans for the project's target length (8 minutes is about 1,080 words), is paid for
every word, and then loses everything after word 500 - the later topics and the closing with
it (owner's audit, 2026-11-06).

So the lesson is **planned inside the budget** and the cut stays as the last line of defence:

- the length the lesson is planned for is the target, or what the limit allows when that is shorter
  (:func:`planned_target_ms`);
- the opening and the closing are reserved first, from the words they really have
  (:func:`plan_word_budget`), and what is left is the body that topics share;
- nothing here chooses topics: ``domain.topic_selection`` does that, deterministically, against the
  planned length, and ``domain.script_ceiling.trim_to_ceiling`` removes whole passages (never a
  topic's last explanation, definition or the closing) when the written text is still over.

Integer arithmetic only (rule 5): a length is whole milliseconds, a budget whole words.
"""

from __future__ import annotations

from collections.abc import Collection, Hashable, Sequence
from dataclasses import dataclass
from typing import Final

from edutoon.domain.script_words import effective_target_ms, is_word_limited, word_limit_target_ms

MS_PER_MINUTE: Final = 60_000


def words_to_ms(words: int, words_per_minute: int) -> int:
    """The length of ``words`` words at ``words_per_minute`` (whole milliseconds, rounded half up -
    the way a passage's own estimate is rounded)."""
    if words < 0 or words_per_minute < 1:
        raise ValueError("words must not be negative and words_per_minute must be at least 1.")
    return (words * MS_PER_MINUTE + words_per_minute // 2) // words_per_minute


def ms_to_words(duration_ms: int, words_per_minute: int) -> int:
    """How many whole words fit in ``duration_ms`` at ``words_per_minute`` (rounded down)."""
    if duration_ms < 0 or words_per_minute < 1:
        raise ValueError("duration_ms must not be negative; words_per_minute must be at least 1.")
    return duration_ms * words_per_minute // MS_PER_MINUTE


@dataclass(frozen=True, slots=True)
class WordBudget:
    """Where a script's words go: the opening and closing first, the rest is the body."""

    limit: int
    opening_words: int
    closing_words: int

    @property
    def reserved_words(self) -> int:
        return self.opening_words + self.closing_words

    @property
    def body_words(self) -> int:
        """What the topics share. Never negative: a limit smaller than the reserve leaves none."""
        return max(0, self.limit - self.reserved_words)


def plan_word_budget(*, limit: int, opening_words: int, closing_words: int) -> WordBudget:
    """The budget for a script of at most ``limit`` words, with the words its opening and closing
    need set aside first."""
    if limit < 1 or opening_words < 0 or closing_words < 0:
        raise ValueError("limit must be at least 1 and the reserves must not be negative.")
    return WordBudget(limit=limit, opening_words=opening_words, closing_words=closing_words)


def planned_target_ms(target_ms: int, limit: int, words_per_minute: int) -> int:
    """The length a lesson is planned for: the project's target, or the length the word limit
    allows when that is shorter. A long target is never padded to fill a short limit."""
    return effective_target_ms(target_ms, limit, words_per_minute)


def planning_tolerance(
    target_ms: int, limit: int, words_per_minute: int, tolerance: float
) -> float:
    """The slack a plan may run over its length. None when the word limit bounds the plan: the
    limit is exact, so any slack would only be written and then cut."""
    return 0.0 if is_word_limited(target_ms, limit, words_per_minute) else tolerance


def budget_limit_ms(limit: int, words_per_minute: int) -> int:
    """The length of a script of exactly ``limit`` words (re-exported for the service)."""
    return word_limit_target_ms(limit, words_per_minute)


def topics_without_text(
    topics_before: Collection[Hashable], topics_after: Collection[Hashable]
) -> tuple[Hashable, ...]:
    """The topics that had narration before the final cut and have none after it, in the order
    ``topics_before`` gives them. These are the ones the cut took from the lesson entirely."""
    after = set(topics_after)
    return tuple(topic for topic in dict.fromkeys(topics_before) if topic not in after)


def topic_order(segment_topics: Sequence[Hashable | None]) -> list[Hashable]:
    """The topics a list of passages is filed under, first appearance first (no ``None``)."""
    return [topic for topic in dict.fromkeys(segment_topics) if topic is not None]
