"""A hard ceiling on how many words a script may hold - pure domain logic (rule 1).

The owner's rule (2026-11-06): **a complete Keywords Only script never exceeds ``MAX_SCRIPT_WORDS``
(500) words**, whatever the target length asks for. The limit applies to Keywords Mode alone (owner,
2026-11-12; :func:`word_limit_applies`): a PDF-based lesson (PDF Only, PDF + Keywords) is verified
against its document, has no fixed word limit and is bounded by the video-length ceiling instead.

A language model does not count words (measured on 2026-11-04: a keywords-only, 8-minute lesson
came back as 937 words in 77 one-sentence passages), so the limit is enforced by code, after the
writing and the checks and before anything is saved:

1. :func:`truncate_to_word_limit` keeps the **first** ``MAX_SCRIPT_WORDS`` words, in their original
   order, and removes everything after them (owner's rule, revised the same day: nothing is chosen,
   reordered, rewritten, summarised or added - no topic or passage is removed on its merits, and
   what the limit keeps is never traded for what it drops). The word the limit falls on is the last
   one kept; a word is never split;
2. :func:`check_word_limit` is the final gate, applied to the text about to be saved and again to
   the text read back from the database - a script over the limit is never presented as ready,
   approved, narrated, storyboarded or rendered (``services.script_word_limit``).

**One way of counting words** (:func:`count_words`): runs of non-whitespace characters, where
whitespace is exactly what JavaScript's ``\\s`` matches, so the web app's ``wordCount`` and this
function agree on every text (``apps/web/components/script/script-model.ts``; the shared cases are
in ``tests/test_script_words.py`` and ``script-model.test.ts``).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from edutoon.domain.general_knowledge import SOURCE_TYPE as KEYWORDS_SOURCE_TYPE

MAX_SCRIPT_WORDS: Final = 500
OVER_LIMIT_HEADLINE: Final = "Over the {limit}-word limit — regeneration required"
"""What the owner is told about a stored script that is over its limit (British English, one
sentence; the web app shows the same words)."""
"""The default (and the owner's) limit: the most words a complete script may hold."""

# JavaScript's ``\s``: [\t\n\v\f\r ], no-break and other Unicode spaces, line and paragraph
# separators, and the byte order mark. Python's own ``\s`` and ``str.split()`` also split on a few
# control characters (U+001C-U+001F, U+0085) that JavaScript does not, so the code points are listed
# here by number rather than with Python's own whitespace.
_WHITESPACE_CODE_POINTS: Final = (
    9, 10, 11, 12, 13, 32, 0xA0, 0x1680, *range(0x2000, 0x200B),
    0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF,
)  # fmt: skip
_WORD: Final = re.compile(
    "[^" + "".join(re.escape(chr(code)) for code in _WHITESPACE_CODE_POINTS) + "]+"
)


def count_words(text: str) -> int:
    """How many words ``text`` has: its runs of non-whitespace characters (module docstring)."""
    return len(_WORD.findall(text))


def count_script_words(texts: Sequence[str]) -> int:
    """The words of a whole script: the sum over its passages. Counted passage by passage, never
    over the joined text, so no two passages can ever merge into one word at a boundary."""
    return sum(count_words(text) for text in texts)


def word_limit_target_ms(max_words: int, words_per_minute: int) -> int:
    """The length a script of ``max_words`` words has at ``words_per_minute`` (whole
    milliseconds): the longest lesson the word limit allows, for planning against."""
    if max_words < 1 or words_per_minute < 1:
        raise ValueError("max_words and words_per_minute must be at least 1.")
    return max_words * 60_000 // words_per_minute


def effective_target_ms(target_ms: int, max_words: int, words_per_minute: int) -> int:
    """The length a script is planned for: the project's target, or the word limit's length when
    that is shorter (a long target cannot be filled with 500 words, and is never padded)."""
    return min(target_ms, word_limit_target_ms(max_words, words_per_minute))


def is_word_limited(target_ms: int, max_words: int, words_per_minute: int) -> bool:
    """Whether the word limit, not the target, is what bounds the lesson's length."""
    return target_ms > word_limit_target_ms(max_words, words_per_minute)


LIMITED_SOURCE_TYPE: Final = KEYWORDS_SOURCE_TYPE
"""The one ``projects.source_type`` the word limit applies to: Keywords Mode (keywords alone, no
document). Owner's clarification (2026-11-12): PDF projects - including PDF + keywords - are bounded
by their page and size limits and the claim checks, never by a word count."""


def word_limit_applies(source_type: str) -> bool:
    """Whether a project of ``source_type`` is bound by the script word limit. Decided from the
    project's own mode, never from a filename or from what was uploaded."""
    return source_type == LIMITED_SOURCE_TYPE


def word_limit_for(source_type: str, configured_limit: int) -> int | None:
    """The word limit a project's scripts are held to: ``configured_limit`` in Keywords Mode,
    ``None`` (no limit at all) in every other mode."""
    return configured_limit if word_limit_applies(source_type) else None


@dataclass(frozen=True, slots=True)
class WordLimitCheck:
    word_count: int
    limit: int | None
    """``None`` when the project's mode has no word limit."""
    within_limit: bool


def check_word_limit(texts: Sequence[str], limit: int | None) -> WordLimitCheck:
    """The final gate: ``within_limit`` is true only when the passages' words total at most
    ``limit`` (always true when ``limit`` is ``None``: no limit applies). Recomputed from the text
    every time - never from an earlier figure."""
    words = count_script_words(texts)
    return WordLimitCheck(
        word_count=words, limit=limit, within_limit=limit is None or words <= limit
    )


@dataclass(frozen=True, slots=True)
class WordTruncation:
    """What :func:`truncate_to_word_limit` kept of a script."""

    texts: tuple[str, ...]
    """The passages that remain, in their original order. Every one is the original text, except
    at most the last, which may have been cut after its final kept word."""
    words_before: int
    words_after: int
    passages_removed: int
    """Whole passages after the cut that are gone."""
    cut_passage: int | None
    """The index (in the input) of the passage that was cut part-way, or ``None``."""

    @property
    def truncated(self) -> bool:
        return self.words_after < self.words_before

    @property
    def words_removed(self) -> int:
        return self.words_before - self.words_after


def truncate_to_word_limit(texts: Sequence[str], limit: int) -> WordTruncation:
    """The first ``limit`` words of a script, in their original order - and nothing else.

    The owner's rule (2026-11-06): a script over the limit keeps its first ``limit`` words and
    loses everything after them. No topic, passage or sentence is chosen, reordered, rewritten or
    summarised, and nothing is written to fill the space. Words are counted exactly as
    :func:`count_words` counts them, passage by passage in order. A passage that fits is returned
    untouched; the passage the limit falls in is cut straight after its last kept word - so its
    punctuation, spacing and line breaks up to that word are exactly as written, a word is never
    split and nothing is left trailing; the passages after it are removed. A script already within
    the limit is returned unchanged.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1.")
    kept: list[str] = []
    remaining = limit
    words_before = 0
    words_after = 0
    cut_passage: int | None = None
    passages_removed = 0
    for index, text in enumerate(texts):
        spans = list(_WORD.finditer(text))
        words_before += len(spans)
        if remaining <= 0:
            if spans:
                passages_removed += 1
            continue
        if len(spans) <= remaining:
            kept.append(text)
            remaining -= len(spans)
            words_after += len(spans)
            continue
        kept.append(text[: spans[remaining - 1].end()])
        words_after += remaining
        cut_passage = index
        remaining = 0
    return WordTruncation(
        texts=tuple(kept),
        words_before=words_before,
        words_after=words_after,
        passages_removed=passages_removed,
        cut_passage=cut_passage,
    )


class ScriptTooLongError(ValueError):
    """A script about to be saved (or just read back) holds more than its word limit. Never shown
    as it stands: the service turns it into a failed generation with a message for the owner."""

    def __init__(self, words: int, limit: int) -> None:
        super().__init__(f"The script has {words} words; the limit is {limit}.")
        self.words = words
        self.limit = limit
