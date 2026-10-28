"""Which accepted topics share a script section - pure domain logic (rule 1).

A script has one section per accepted topic while every topic can have a section of at least the
*absolute* floor (``ABSOLUTE_MIN_SECTION_DURATION_MS``, 10 s by default) and there are no more
topics than ``MAX_SCRIPT_SECTIONS``: the standard floor first, then "concise coverage" between the
two floors (``script_duration.effective_section_floor``). Until 2026-10-27 anything beyond that was
*refused* - a 10-minute lesson could not cover a 61st topic, whatever the document held.

Beyond it, topics are now **grouped**: consecutive topics in reading order (so a parent and its
subtopics, which are contiguous, tend to share) are joined into as many sections as the floor and
the ceiling allow, each section covering every topic in its group. Nothing is dropped and nothing
is refused for its count: the target is shared out in proportion to each group's evidence, and the
coverage report (``domain.topic_coverage``) says, topic by topic, how much each one actually got.

Deterministic; integer arithmetic only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from edutoon.domain.script_duration import allocate_topic_budgets, effective_section_floor


@dataclass(frozen=True, slots=True)
class PlannedSection:
    """One section: the topics it covers (the first is the one its passages are filed under) and
    its share of the target."""

    topic_ids: tuple[UUID, ...]
    duration_ms: int

    @property
    def primary(self) -> UUID:
        return self.topic_ids[0]


@dataclass(frozen=True, slots=True)
class SectionPlan:
    """``concise``: the topics get less than the standard per-section floor each. ``grouped``: at
    least one section covers more than one topic. ``floor_ms``: the floor each *section* was given.
    """

    sections: tuple[PlannedSection, ...]
    floor_ms: int
    concise: bool
    grouped: bool

    @property
    def topic_count(self) -> int:
        return sum(len(section.topic_ids) for section in self.sections)


def group_sizes(topic_count: int, section_count: int) -> list[int]:
    """``topic_count`` split into ``section_count`` contiguous groups as evenly as possible, the
    larger groups first."""
    if section_count < 1 or topic_count < section_count:
        raise ValueError("Need at least one topic per section.")
    base, extra = divmod(topic_count, section_count)
    return [base + (1 if i < extra else 0) for i in range(section_count)]


def plan_sections(
    topic_ids: Sequence[UUID],
    *,
    claim_counts: Mapping[UUID, int],
    target_duration_ms: int,
    standard_floor_ms: int,
    absolute_floor_ms: int,
    max_sections: int,
) -> SectionPlan:
    """Plan the sections for ``topic_ids`` (accepted topics, in reading order).

    - One section per topic when there are at most ``max_sections`` topics and each can have
      ``absolute_floor_ms``; the floor is the standard one when it fits, else concise.
    - Otherwise ``min(max_sections, target // absolute_floor_ms)`` sections of consecutive topics.

    Section durations come from :func:`~edutoon.domain.script_duration.allocate_topic_budgets`
    (a floor each, the rest in proportion to evidence), so they always sum to the target.
    """
    count = len(topic_ids)
    if count < 1:
        raise ValueError("plan_sections requires at least one topic.")
    if max_sections < 1:
        raise ValueError("max_sections must be at least 1.")
    if target_duration_ms < absolute_floor_ms:
        raise ValueError("The target is shorter than one section's absolute floor.")

    fits_one_each = count <= max_sections and count * absolute_floor_ms <= target_duration_ms
    if fits_one_each:
        groups = [[topic_id] for topic_id in topic_ids]
    else:
        section_count = min(max_sections, target_duration_ms // absolute_floor_ms, count)
        groups = []
        start = 0
        for size in group_sizes(count, section_count):
            groups.append(list(topic_ids[start : start + size]))
            start += size

    floor = effective_section_floor(
        topic_count=len(groups),
        target_duration_ms=target_duration_ms,
        standard_floor_ms=standard_floor_ms,
        absolute_floor_ms=absolute_floor_ms,
    )
    budgets = allocate_topic_budgets(
        topic_ids=[group[0] for group in groups],
        claim_counts={
            group[0]: sum(max(claim_counts.get(topic_id, 0), 1) for topic_id in group)
            for group in groups
        },
        target_duration_ms=target_duration_ms,
        min_section_duration_ms=floor.floor_ms,
    )
    sections = tuple(
        PlannedSection(topic_ids=tuple(group), duration_ms=budget.duration_ms)
        for group, budget in zip(groups, budgets, strict=True)
    )
    grouped = any(len(group) > 1 for group in groups)
    # Per topic, a grouped plan always gives less than the standard floor (that is why it groups).
    concise = floor.concise or grouped
    return SectionPlan(sections=sections, floor_ms=floor.floor_ms, concise=concise, grouped=grouped)


def round_robin_claims[T](claims_by_topic: Sequence[Sequence[T]], cap: int) -> list[T]:
    """Claims for one section that covers several topics: one from each topic in turn (in topic
    order, each topic's own order), until ``cap`` - so when the cap is at least the number of topics
    every topic is represented, and no topic crowds out its neighbours."""
    picked: list[T] = []
    depth = 0
    while len(picked) < cap:
        added = False
        for claims in claims_by_topic:
            if depth < len(claims):
                picked.append(claims[depth])
                added = True
                if len(picked) == cap:
                    break
        if not added:
            break
        depth += 1
    return picked
