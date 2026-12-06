"""A lesson begins by saying what it is about - pure domain logic (rule 1: no I/O, no imports of
repositories / providers / services).

The writer's own introduction is usually an overview that no single claim states, so the support
check rightly removes it - and the lesson then begins on whatever fact comes next. A real one began
"Solar power does not generate electricity at night." (2026-12-05).

So a script that does not already begin by naming its subject gets a short fixed opening, the
counterpart of the fixed closing (``domain.script_closing``): code's sentence, made only of the
topic titles the owner accepted. It states nothing about the subject, so there is nothing in it for
a claim to back.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from edutoon.domain.claim_dedupe import content_words, fit_stem
from edutoon.domain.narration_support import split_sentences
from edutoon.domain.script_openers import is_announcement

MAX_TITLES_NAMED: Final = 3
"""More main topics than this: the first ones are named, "and more"."""

BARE_OPENING: Final = "Welcome to this lesson."
"""The opening that names nothing, for titles that cannot be read out as they are."""

# A sentence that begins a lesson without being an announcement ("Welcome to ...").
_WELCOME: Final = re.compile(
    r"^(?:welcome|hello|in this (?:lesson|video)|this (?:lesson|video) (?:is about|covers|"
    r"explains|looks at|introduces))\b",
    re.IGNORECASE,
)

# Words of a title that do not by themselves name its subject.
_GENERIC: Final = frozenset(
    ["how", "what", "why", "work", "works", "introduction", "overview", "basics", "summary"]
)


def main_titles(topics: Sequence[tuple[str, bool]]) -> list[str]:
    """The titles that name the lesson's subject, from ``(title, is_main)`` pairs in lesson order:
    the main topics (those under no other topic of the lesson), or all of them when none is
    marked. Titles are cleaned of surrounding punctuation and not repeated."""
    chosen = [title for title, is_main in topics if is_main] or [title for title, _ in topics]
    seen: dict[str, None] = {}
    for title in chosen:
        cleaned = " ".join(title.split()).rstrip(" .,:;!?")
        if cleaned:
            seen.setdefault(cleaned, None)
    return list(seen)


def opening_text(titles: Sequence[str]) -> str:
    """The fixed opening: what the lesson is about, in the words of ``titles``."""
    names = list(titles)
    if not names:
        return BARE_OPENING
    if len(names) == 1:
        about = names[0]
    elif len(names) <= MAX_TITLES_NAMED:
        about = f"{', '.join(names[:-1])} and {names[-1]}"
    else:
        about = f"{', '.join(names[:MAX_TITLES_NAMED])} and more"
    return f"In this lesson, we will learn about {about}."


def _subject_stems(text: str) -> frozenset[str]:
    return frozenset(fit_stem(word) for word in content_words(text) if word not in _GENERIC)


def has_opening(text: str, titles: Sequence[str]) -> bool:
    """Whether ``text`` (the first passage) already begins the lesson: its first sentence is an
    announcement or a welcome, and names something of the lesson's subject (``titles``)."""
    sentences = split_sentences(text)
    if not sentences:
        return False
    first = sentences[0].strip()
    if not (is_announcement(first) or _WELCOME.match(first)):
        return False
    return bool(_subject_stems(first) & _subject_stems(" ".join(titles)))
