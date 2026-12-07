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

A shared section is also given enough time for every topic in it (``topic_floor_ms`` each, since
2026-10-29): the plan uses the largest number of sections for which every section can have
``max(absolute floor, topics in it x topic floor)`` within the target, and shares the rest of the
target out in proportion to each section's evidence. Measured before: a 15-topic,
2-minute lesson was planned as 12 sections of exactly 10 s, so each two-topic section gave its
topics 5 s each, and the writer's 8.4 s left them at 3.2 s and 4.5 s. When even one topic floor
each cannot fit the target, the plan is as before and ``topic_floor_met`` is false.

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
    topic_floor_ms: int = 0
    topic_floor_met: bool = True
    """Whether every section has at least ``topic_floor_ms`` for each topic it covers."""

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
    topic_floor_ms: int = 0,
) -> SectionPlan:
    """Plan the sections for ``topic_ids`` (accepted topics, in reading order).

    - One section per topic when there are at most ``max_sections`` topics and each can have
      ``absolute_floor_ms``; the floor is the standard one when it fits, else concise.
    - Otherwise ``min(max_sections, target // absolute_floor_ms)`` sections of consecutive topics.

    Section durations come from :func:`~edutoon.domain.script_duration.allocate_topic_budgets`
    (a floor each, the rest in proportion to evidence), so they always sum to the target. With
    ``topic_floor_ms``, a section's floor is at least that much per topic it covers, and fewer,
    larger sections are planned when that is what fits (module docstring).
    """
    count = len(topic_ids)
    if count < 1:
        raise ValueError("plan_sections requires at least one topic.")
    if max_sections < 1:
        raise ValueError("max_sections must be at least 1.")
    if target_duration_ms < absolute_floor_ms:
        raise ValueError("The target is shorter than one section's absolute floor.")

    def grouping(section_count: int) -> list[list[UUID]]:
        groups: list[list[UUID]] = []
        start = 0
        for size in group_sizes(count, section_count):
            groups.append(list(topic_ids[start : start + size]))
            start += size
        return groups

    def minimum(group: Sequence[UUID]) -> int:
        """The least a section may have: the absolute floor, or the topic floor for each topic
        it covers when that is more."""
        return max(absolute_floor_ms, len(group) * topic_floor_ms)

    fits_one_each = count <= max_sections and count * absolute_floor_ms <= target_duration_ms
    if fits_one_each:
        groups = [[topic_id] for topic_id in topic_ids]
    else:
        section_count = min(max_sections, target_duration_ms // absolute_floor_ms, count)
        groups = grouping(section_count)
        if topic_floor_ms > 0 and sum(minimum(g) for g in groups) > target_duration_ms:
            # Fewer, larger sections until each can give every topic in it the topic floor; if
            # none can, the plan stays as it was and says the floor is not met.
            for fewer in range(section_count - 1, 0, -1):
                if sum(minimum(g) for g in grouping(fewer)) <= target_duration_ms:
                    groups = grouping(fewer)
                    break
    grouped = any(len(group) > 1 for group in groups)
    per_topic = topic_floor_ms > 0 and grouped
    topic_floor_met = not per_topic or sum(minimum(g) for g in groups) <= target_duration_ms

    floor = effective_section_floor(
        topic_count=len(groups),
        target_duration_ms=target_duration_ms,
        standard_floor_ms=standard_floor_ms,
        absolute_floor_ms=absolute_floor_ms,
    )
    if per_topic and topic_floor_met:
        # Each section gets its own minimum and the rest of the target in proportion to its
        # evidence - not one even floor that would leave a shared section no more than a single.
        section_floor_ms = absolute_floor_ms
        minimums: dict[UUID, int] | None = {group[0]: minimum(group) for group in groups}
    else:
        section_floor_ms = floor.floor_ms
        minimums = None
    budgets = allocate_topic_budgets(
        topic_ids=[group[0] for group in groups],
        claim_counts={
            group[0]: sum(max(claim_counts.get(topic_id, 0), 1) for topic_id in group)
            for group in groups
        },
        target_duration_ms=target_duration_ms,
        min_section_duration_ms=section_floor_ms,
        min_durations_ms=minimums,
    )
    sections = tuple(
        PlannedSection(topic_ids=tuple(group), duration_ms=budget.duration_ms)
        for group, budget in zip(groups, budgets, strict=True)
    )
    # Per topic, a grouped plan always gives less than the standard floor (that is why it groups).
    concise = floor.concise or grouped
    return SectionPlan(
        sections=sections,
        floor_ms=section_floor_ms,
        concise=concise,
        grouped=grouped,
        topic_floor_ms=topic_floor_ms,
        topic_floor_met=topic_floor_met,
    )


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
