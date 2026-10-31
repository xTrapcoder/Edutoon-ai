"""Which accepted topics a lesson explains, when not all of them fit - pure domain logic (rule 1).

The owner's rule (2026-10-29): every topic in a lesson gets enough narration for a real explanation,
never a passing mention, and the chosen length is kept. When the accepted topics cannot all have
``min_topic_ms`` within the target (less ``overhead_ms`` for the opening and closing), the lesson
explains as many as fit and the rest are **omitted - and reported**, never silently dropped and
never squeezed in. Measured before: a 2-minute lesson of 15 topics gave most of them 5-9 s.

Which topics are kept, in order of preference:

1. topics the user typed (``origin == "user"``) - they asked for them;
2. then topics with at least :data:`MIN_CLAIMS_TO_EXPLAIN` verified claims - one claim cannot carry
   a real explanation however much time it is given;
3. then the document's own structure: a main section before its subtopics (``depth``), so that a
   lesson that cannot cover everything covers each main section rather than two subtopics of one
   (regression, 2026-10-29: "Budgeting basics" kept "Needs vs Wants" and "Building an Emergency
   Fund", each inside a kept parent, and left out the section "Types of Expenses");
4. then the topics with the most verified evidence (claims, counted up to :data:`EVIDENCE_CAP`);
5. then the earlier in reading order.

The kept topics are returned in reading order. Deterministic; integer arithmetic only.

The longest video that can be made is a second bound (``ceiling_ms``), counted the way the script's
ceiling check counts it - at a cautious speaking rate, so each topic's ``min_topic_ms`` (and the
overhead) cost ``pace_percent`` per cent of themselves (``domain.script_ceiling.pace_percent``).
Regression, 2026-10-30: a 46-page technical report at the 10-minute target kept 25 topics by the
target alone; its narration ran 23% slower than its words suggested, the script was trimmed to the
ceiling, and 14 of the 25 topics were left with 7-20 s each.

A topic's verified evidence can be shorter than ``min_topic_ms`` (``evidence_ms``: about how long
its claims take to say). Reserving the full minimum for it then omits other topics for time that
can never be used, since nothing is padded (regression, 2026-10-30, a 423-word mutual-funds source
at 180 s: 3 of 10 topics omitted "to fit the length", the video 103.6 s). With ``evidence_ms`` a
topic costs ``min(min_topic_ms, evidence_ms)``, the topics are taken in order of preference while
their costs fit, and one that does not fit does not stop a later, cheaper one from fitting. Such a
topic is explained with all it has and reported below the minimum (``domain.topic_coverage``) -
better than left out. Without ``evidence_ms`` every topic costs ``min_topic_ms``, as before.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

EVIDENCE_CAP: Final = 6
"""More verified claims than this do not make a topic more deserving of a place."""

MIN_CLAIMS_TO_EXPLAIN: Final = 2


@dataclass(frozen=True, slots=True)
class TopicCandidate:
    topic_id: UUID
    title: str
    user_typed: bool
    claim_count: int
    depth: int = 0
    evidence_ms: int | None = None
    """About how long its verified claims take to say; ``None`` when not known."""


@dataclass(frozen=True, slots=True)
class TopicSelection:
    selected: tuple[UUID, ...]  # reading order
    omitted: tuple[UUID, ...]  # reading order
    capacity: int
    """How many topics fit the target (and the ceiling) at ``min_topic_ms`` each."""
    needed_for_all_ms: int
    """The target that would let every accepted topic have ``min_topic_ms``."""


def selection_budget_ms(target_ms: int, tolerance: float) -> int:
    """The length topic selection plans against: the target plus the tolerance the script fitting
    already accepts (``services.scripts``, ``fit_limit_ms``).

    Selection and fitting must use one budget. Regression, 2026-10-31: nine topics estimated at
    181.8 s against a 180 s target lost "Diversification" to selection, although fitting accepts up
    to 207 s and the finished video was 133.65 s. The maximum video length stays a separate bound
    (``ceiling_ms``), so this never lets a lesson past it."""
    if tolerance < 0:
        raise ValueError("tolerance must not be negative.")
    return round(target_ms * (1 + tolerance))


def capacity(target_ms: int, *, min_topic_ms: int, overhead_ms: int) -> int:
    """How many topics can each have ``min_topic_ms`` within ``target_ms`` (at least 1)."""
    if min_topic_ms < 1:
        raise ValueError("min_topic_ms must be at least 1.")
    return max(1, (target_ms - overhead_ms) // min_topic_ms)


def select_topics(
    candidates: Sequence[TopicCandidate],
    *,
    target_ms: int,
    min_topic_ms: int,
    overhead_ms: int,
    max_topics: int,
    ceiling_ms: int | None = None,
    pace_percent: int = 100,
) -> TopicSelection:
    """The topics to explain (all of them when they fit) and the ones omitted (module docstring).
    ``candidates`` are in reading order."""
    if not candidates:
        raise ValueError("select_topics requires at least one topic.")
    if pace_percent < 100:
        raise ValueError("pace_percent must be at least 100.")
    fit = min(max_topics, capacity(target_ms, min_topic_ms=min_topic_ms, overhead_ms=overhead_ms))
    if ceiling_ms is not None:
        fit = min(
            fit,
            capacity(
                ceiling_ms,
                min_topic_ms=-(-min_topic_ms * pace_percent // 100),
                overhead_ms=-(-overhead_ms * pace_percent // 100),
            ),
        )
    order = {c.topic_id: i for i, c in enumerate(candidates)}

    def preference(c: TopicCandidate) -> tuple[bool, bool, int, int, int]:
        return (
            not c.user_typed,
            c.claim_count < MIN_CLAIMS_TO_EXPLAIN,
            c.depth,
            -min(c.claim_count, EVIDENCE_CAP),
            order[c.topic_id],
        )

    if any(c.evidence_ms is not None for c in candidates):
        return _select_by_evidence(
            candidates,
            sorted(candidates, key=preference),
            target_ms=target_ms,
            min_topic_ms=min_topic_ms,
            overhead_ms=overhead_ms,
            max_topics=max_topics,
            ceiling_ms=ceiling_ms,
            pace_percent=pace_percent,
        )
    needed = overhead_ms + len(candidates) * min_topic_ms
    if len(candidates) <= fit:
        kept = {c.topic_id for c in candidates}
    else:
        ranked = sorted(candidates, key=preference)
        kept = {c.topic_id for c in ranked[:fit]}
    return TopicSelection(
        selected=tuple(c.topic_id for c in candidates if c.topic_id in kept),
        omitted=tuple(c.topic_id for c in candidates if c.topic_id not in kept),
        capacity=fit,
        needed_for_all_ms=needed,
    )


def _select_by_evidence(
    candidates: Sequence[TopicCandidate],
    ranked: Sequence[TopicCandidate],
    *,
    target_ms: int,
    min_topic_ms: int,
    overhead_ms: int,
    max_topics: int,
    ceiling_ms: int | None,
    pace_percent: int,
) -> TopicSelection:
    """The selection when topics' evidence is known (module docstring): each costs
    ``min(min_topic_ms, evidence_ms)`` against the target and, at the cautious pace, the ceiling;
    taken in order of preference while they fit, the most preferred always kept."""

    def cost(c: TopicCandidate) -> int:
        return max(
            1, min(min_topic_ms, c.evidence_ms if c.evidence_ms is not None else min_topic_ms)
        )

    def cautious(ms: int) -> int:
        return -(-ms * pace_percent // 100)

    room = target_ms - overhead_ms
    ceiling_room = ceiling_ms - cautious(overhead_ms) if ceiling_ms is not None else None
    kept: set[UUID] = set()
    for c in ranked:
        if len(kept) >= max_topics:
            break
        fits = cost(c) <= room and (ceiling_room is None or cautious(cost(c)) <= ceiling_room)
        if fits or not kept:
            kept.add(c.topic_id)
            room -= cost(c)
            if ceiling_room is not None:
                ceiling_room -= cautious(cost(c))
    return TopicSelection(
        selected=tuple(c.topic_id for c in candidates if c.topic_id in kept),
        omitted=tuple(c.topic_id for c in candidates if c.topic_id not in kept),
        capacity=len(kept),
        needed_for_all_ms=overhead_ms + sum(cost(c) for c in candidates),
    )
