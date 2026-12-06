"""Bringing a lesson topic back up to its minimum narration - pure domain logic.

Topic selection (``domain.topic_selection``) keeps only the topics that can each have
``MIN_TOPIC_EXPLANATION_MS`` of narration, and the plan reserves that much for each. The checks that
come after writing can still leave a topic shorter: every sentence no verified claim supports is
taken out, never kept (regression, 2026-10-30, the 46-page "law buddy" report: 8 of 18 topics
measured 10-21 s against a 23 s minimum - "AI Integration" kept 3 of its 7 verified claims).

A topic left under the minimum is given back what it is owed from its *own verified claims that are
not yet narrated*, read out as they stand - grounded by construction, never invented and never a
repeat - a claim that defines the topic first (a beginner needs what a thing *is* before the rest;
owner's decision, 2026-10-30), then in the order it was given them, only until the minimum is
reached. Claims come only from the topic's own list: never borrowed from another topic. A topic
with no such claim left stays short, and that is reported (``met`` is false); it is never padded.

Pure (rule 1): plain data in, plain data out.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FloorClaim:
    """A verified claim of a topic not yet narrated, and how long reading it out would take."""

    id: str
    spoken_ms: int
    defines: bool = False
    """Whether the claim reads as a definition (``domain.topic_coverage.is_definition``)."""


@dataclass(frozen=True, slots=True)
class TopUp:
    """What one topic under the minimum is given: the claims to read out, in order, and whether
    that brings it to the minimum."""

    topic_id: Hashable
    before_ms: int
    after_ms: int
    claim_ids: tuple[str, ...]
    met: bool


def plan_top_ups[K: Hashable](
    topic_order: Sequence[K],
    spoken_ms: Mapping[K, int],
    unused_claims: Mapping[K, Sequence[FloorClaim]],
    *,
    floor_ms: int,
) -> list[TopUp]:
    """One :class:`TopUp` for every topic in ``topic_order`` with less than ``floor_ms`` of
    ``spoken_ms``; topics at or above it are left alone. Claims are taken definitions first, then in
    their given order, and stop as soon as the topic reaches ``floor_ms``."""
    plans: list[TopUp] = []
    for topic_id in topic_order:
        before = spoken_ms.get(topic_id, 0)
        if before >= floor_ms:
            continue
        total = before
        taken: list[str] = []
        claims = unused_claims.get(topic_id, ())
        for claim in [c for c in claims if c.defines] + [c for c in claims if not c.defines]:
            if total >= floor_ms:
                break
            taken.append(claim.id)
            total += claim.spoken_ms
        plans.append(
            TopUp(
                topic_id=topic_id,
                before_ms=before,
                after_ms=total,
                claim_ids=tuple(taken),
                met=total >= floor_ms,
            )
        )
    return plans
