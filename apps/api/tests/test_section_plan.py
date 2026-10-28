"""Which accepted topics share a script section (``domain.section_plan``) - pure rules."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from edutoon.domain.section_plan import group_sizes, plan_sections, round_robin_claims


def _ids(count: int) -> list[UUID]:
    return [uuid4() for _ in range(count)]


def _plan(count: int, *, target_ms: int = 600_000, max_sections: int = 60):
    ids = _ids(count)
    return ids, plan_sections(
        ids,
        claim_counts={topic_id: 3 for topic_id in ids},
        target_duration_ms=target_ms,
        standard_floor_ms=30_000,
        absolute_floor_ms=10_000,
        max_sections=max_sections,
    )


@pytest.mark.parametrize(
    ("count", "sections", "concise", "grouped"),
    [
        (10, 10, False, False),  # standard depth
        (20, 20, False, False),  # 20 x 30 s = exactly 10 min
        (25, 25, True, False),  # concise: one section each, under 30 s
        (40, 40, True, False),
        (60, 60, True, False),  # 60 x 10 s = exactly 10 min
        (61, 60, True, True),  # beyond: shared sections
        (150, 60, True, True),
        (400, 60, True, True),
    ],
)
def test_every_topic_count_is_planned_and_none_is_dropped(count, sections, concise, grouped):
    ids, plan = _plan(count)

    assert len(plan.sections) == sections
    assert (plan.concise, plan.grouped) == (concise, grouped)
    covered = [topic_id for section in plan.sections for topic_id in section.topic_ids]
    assert covered == ids  # every topic, once, in reading order
    assert sum(section.duration_ms for section in plan.sections) == 600_000
    assert all(section.duration_ms >= 10_000 for section in plan.sections)


def test_groups_are_contiguous_and_as_even_as_possible():
    assert group_sizes(61, 60) == [2] + [1] * 59
    assert group_sizes(150, 60) == [3] * 30 + [2] * 30


def test_the_section_ceiling_groups_even_when_the_target_has_room():
    _, plan = _plan(8, max_sections=3)
    assert [len(section.topic_ids) for section in plan.sections] == [3, 3, 2]
    assert plan.grouped


def test_a_target_shorter_than_one_section_is_a_caller_error():
    with pytest.raises(ValueError, match="shorter than one section"):
        _plan(3, target_ms=5_000)


def test_round_robin_gives_every_topic_a_claim_before_any_topic_a_second():
    claims = [["a1", "a2", "a3"], ["b1"], ["c1", "c2"]]
    assert round_robin_claims(claims, 3) == ["a1", "b1", "c1"]
    assert round_robin_claims(claims, 5) == ["a1", "b1", "c1", "a2", "c2"]
    assert round_robin_claims(claims, 99) == ["a1", "b1", "c1", "a2", "c2", "a3"]
