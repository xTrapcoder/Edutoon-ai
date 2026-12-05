"""One place that decides whether a stored script is within the word limit - and refuses to let one
that is not move on.

**The limit belongs to Keywords Mode only** (owner, 2026-11-12). Every function here takes the
project's ``source_type`` and asks ``domain.script_words.word_limit_for``: a keywords-only project
(``source_type == "topic"``) is held to ``MAX_SCRIPT_WORDS``; a PDF project - including PDF +
keywords - has *no* word limit, and its scripts are never refused here however long they are. The
mode is read from the project record, never from a filename or the uploaded content.

A Keywords Mode script saved before the limit existed (or under a larger one) is *historical data*:
it is never edited, deleted or shortened here. It is only measured, from the text actually stored -
never from a figure kept elsewhere - and, when it is over ``MAX_SCRIPT_WORDS``, kept out of every
stage that would build on it: approval, narration, the storyboard and rendering. The owner is told,
in one sentence, what is wrong and what to do (``OVER_LIMIT_HEADLINE``).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edutoon.core.config import get_settings
from edutoon.core.errors import ConflictError
from edutoon.domain.script_words import (
    OVER_LIMIT_HEADLINE,
    WordLimitCheck,
    check_word_limit,
    word_limit_for,
)
from edutoon.repositories import scripts as scripts_repo

OVER_LIMIT_REASON: Final = "script_over_word_limit"
"""``error.details.reason`` of every refusal below: the client keys on this, never on the text."""


def limit_for_project(source_type: str) -> int | None:
    """The word limit a project of ``source_type`` is held to: the configured ``MAX_SCRIPT_WORDS``
    in Keywords Mode, ``None`` (no limit) in every other mode."""
    return word_limit_for(source_type, get_settings().MAX_SCRIPT_WORDS)


def over_limit_message(check: WordLimitCheck, *, action: str) -> str:
    """The sentence shown to the owner: what it is, the numbers, what is blocked and what to do."""
    assert check.limit is not None  # only a limited (Keywords Mode) script can be over a limit
    return (
        f"{OVER_LIMIT_HEADLINE.format(limit=check.limit)}. This script has {check.word_count} "
        f"words, which is over the configured limit of {check.limit}, so it cannot be {action}. "
        "It is kept as it is; write a new version to continue."
    )


async def stored_word_check(
    session: AsyncSession, *, script_id: UUID, source_type: str
) -> WordLimitCheck:
    """The word count of the script's *stored* narration against the limit of its project's mode
    (no limit, hence always within it, outside Keywords Mode)."""
    return check_word_limit(
        await scripts_repo.narration_texts(session, script_id=script_id),
        limit_for_project(source_type),
    )


async def stored_word_checks(
    session: AsyncSession, *, project_id: UUID, source_type: str, script_ids: Sequence[UUID]
) -> dict[UUID, WordLimitCheck]:
    """:func:`stored_word_check` for several scripts of one project; a script with no stored text
    (pending, failed) is left out."""
    limit = limit_for_project(source_type)
    texts = await scripts_repo.narration_texts_by_script(
        session, project_id=project_id, script_ids=list(script_ids)
    )
    return {
        script_id: check_word_limit(parts, limit) for script_id, parts in texts.items() if parts
    }


def refusal(check: WordLimitCheck, *, action: str) -> ConflictError:
    return ConflictError(
        over_limit_message(check, action=action),
        details={
            "reason": OVER_LIMIT_REASON,
            "word_count": check.word_count,
            "word_limit": check.limit,
        },
    )


async def ensure_within_word_limit(
    session: AsyncSession, *, script_id: UUID, source_type: str, action: str
) -> None:
    """Raise a 409 (``details.reason = script_over_word_limit``) when the stored script is over the
    limit of its project's mode. ``action`` completes "it cannot be ...": "approved", "narrated",
    "storyboarded". Returns without reading anything outside Keywords Mode."""
    if limit_for_project(source_type) is None:
        return
    check = await stored_word_check(session, script_id=script_id, source_type=source_type)
    if not check.within_limit:
        raise refusal(check, action=action)
